"""Entradas que antes viravam erro 500: texto maior que a coluna, campo vazio em
coluna obrigatória, senha enorme, corrida entre dois PCs e arquivo ocupado."""
import json
from datetime import datetime, timezone

import pytest
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError as ErroPydantic
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints import ti
from app.core.exceptions import BusinessRuleError, ConflictError, UnauthorizedError, ValidationError
from app.main import _pydantic_validation
from app.models.paciente import Paciente
from app.models.recepcao_atendimento import RecepcaoAtendimento
from app.models.usuario import Usuario
from app.schemas.paciente import PacienteCreate, PacienteUpdate
from app.schemas.recepcao import RecepcaoCreate, RecepcaoUpdate
from app.services import auth_service, push_service
from app.services import planilha_ajustes_service as ajustes
from app.services.auth_service import AuthService, checar_senha_nova, conferir_senha, gerar_hash_senha
from app.services.paciente_service import PacienteService
from app.services.recepcao_service import RecepcaoService

CPF_1, CPF_2 = "15094095307", "52998224725"  # válidos, inventados


async def _usuario(session: AsyncSession, role: str = "recepcao", **campos) -> Usuario:
    u = Usuario(username=f"teste_{role}", role=role, **{"password_hash": "x", **campos})
    session.add(u)
    await session.flush()
    return u


async def _paciente(session: AsyncSession, cpf: str = CPF_1) -> Paciente:
    p = Paciente(nome="MARIA TESTE", num_cpf=cpf, dtnasc="19900101", sexo="F")
    session.add(p)
    await session.flush()
    await session.refresh(p)
    return p


def test_os_limites_do_cadastro_cabem_nas_colunas():
    for schema in (PacienteCreate, PacienteUpdate):
        for nome, campo in schema.model_fields.items():
            coluna = Paciente.__table__.columns[nome]
            limites = [m.max_length for m in campo.metadata if hasattr(m, "max_length")]
            if limites:
                assert limites == [coluna.type.length], f"{schema.__name__}.{nome}"
            else:  # documento, data, sexo e UF têm conferência própria
                assert nome in {"cns", "num_cpf", "dtnasc", "sexo", "estado", "sem_documento"}, nome


@pytest.mark.asyncio
async def test_texto_longo_e_recusado_com_mensagem_em_portugues():
    with pytest.raises(ErroPydantic) as e:
        PacienteUpdate(logpcn="R" * 101)
    resposta = await _pydantic_validation(None, RequestValidationError(e.value.errors()))
    assert resposta.status_code == 422
    assert json.loads(resposta.body)["detail"].startswith("Texto longo demais: até 100 caracteres")


@pytest.mark.parametrize("schema, extra", [(RecepcaoCreate, {"paciente_id": 1}), (RecepcaoUpdate, {})])
def test_registro_maior_que_a_coluna_e_recusado(schema, extra):
    assert schema(registro=32767, **extra).registro == 32767
    with pytest.raises(ErroPydantic):
        schema(registro=32768, **extra)


@pytest.mark.asyncio
async def test_vazio_em_campo_obrigatorio_nao_mexe(session: AsyncSession):
    u, p = await _usuario(session), await _paciente(session)
    novo = await PacienteService(session, u).atualizar(
        p.id, PacienteUpdate(ibge=None, ceppcn=None, co_lograd=None, nacionalidade=None, cidade="NATAL"))
    assert (novo.ibge, novo.ceppcn, novo.nacionalidade, novo.cidade) == ("240360", "59575000", "010", "NATAL")

    quando = datetime.now(timezone.utc)
    a = RecepcaoAtendimento(paciente_id=p.id, data_atendimento=quando)
    session.add(a)
    await session.flush()
    r = await RecepcaoService(session, u).atualizar(a.id, RecepcaoUpdate(data_atendimento=None, registro=7))
    assert (r.data_atendimento, r.registro) == (quando, 7)


@pytest.mark.asyncio
async def test_cpf_gravado_por_outro_pc_durante_a_edicao_vira_conflito(session: AsyncSession, monkeypatch):
    u = await _usuario(session)
    await _paciente(session, CPF_1)
    p = await _paciente(session, CPF_2)
    svc = PacienteService(session, u)

    async def nao_achou(_doc):
        return None
    monkeypatch.setattr(svc._repo, "get_by_cpf", nao_achou)
    with pytest.raises(ConflictError):
        await svc.atualizar(p.id, PacienteUpdate(num_cpf=CPF_1))
    await session.refresh(p)
    assert p.num_cpf == CPF_2


@pytest.mark.asyncio
async def test_senha_enorme_e_so_senha_errada(session: AsyncSession):
    hash_certo = await gerar_hash_senha("segredo1")
    assert not await conferir_senha("á" * 100, hash_certo)
    with pytest.raises(BusinessRuleError):
        checar_senha_nova("á" * 37)  # 74 bytes
    checar_senha_nova("a" * 72)
    await _usuario(session, password_hash=hash_certo)
    with pytest.raises(UnauthorizedError):
        await AuthService(session).autenticar("teste_recepcao", "x" * 200)


@pytest.mark.asyncio
async def test_login_inexistente_tambem_confere_uma_senha(session: AsyncSession, monkeypatch):
    conferidas = []

    async def espia(senha, hash_):
        conferidas.append(hash_)
        return False
    monkeypatch.setattr(auth_service, "conferir_senha", espia)
    with pytest.raises(UnauthorizedError):
        await AuthService(session).autenticar("ninguem", "qualquer")
    assert len(conferidas) == 1


@pytest.mark.asyncio
async def test_criar_o_mesmo_login_duas_vezes_ao_mesmo_tempo(session: AsyncSession, monkeypatch):
    admin = await _usuario(session, "ti")

    async def nao_achou(self, _nome):
        return None
    monkeypatch.setattr(ti.UsuarioRepository, "get_by_username", nao_achou)
    with pytest.raises(ConflictError):
        await ti.criar_usuario(ti.CriarUsuarioInput(username="teste_ti", password="segredo1", role="ti"), session, admin)


@pytest.mark.asyncio
@pytest.mark.parametrize("sub", [
    {"endpoint": 5, "keys": {"p256dh": "a", "auth": "b"}},
    {"endpoint": "https://x", "keys": "texto"},
    {"endpoint": "https://x", "keys": {"p256dh": ["a"], "auth": "b"}},
    {"endpoint": "https://x", "keys": {"p256dh": "a" * 201, "auth": "b"}},
])
async def test_inscricao_de_aviso_malformada_e_recusada(session: AsyncSession, sub):
    with pytest.raises(ValidationError):
        await push_service.inscrever(session, await _usuario(session, "diretoria"), sub)


def test_sem_internet_o_aviso_de_um_aparelho_nao_derruba_os_outros(monkeypatch):
    pywebpush = pytest.importorskip("pywebpush")

    def sem_rede(**_):
        raise ConnectionError("sem internet")
    monkeypatch.setattr(pywebpush, "webpush", sem_rede)
    from app.models.push_inscricao import PushInscricao
    assert push_service._enviar_um(PushInscricao(endpoint="https://x", p256dh="a", auth="b"), "{}") == 0


def test_arquivo_ocupado_pelo_outro_processo_tenta_de_novo(monkeypatch):
    monkeypatch.setattr(ajustes.time, "sleep", lambda _s: None)
    tentativas = []

    def ocupado_duas_vezes():
        tentativas.append(1)
        if len(tentativas) < 3:
            raise PermissionError
        return "ok"
    assert ajustes.insistir(ocupado_duas_vezes) == "ok"
