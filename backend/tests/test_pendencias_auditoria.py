"""Itens médios e baixos da auditoria de 22/12/2026."""
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.v1.endpoints.auditoria import listar_auditoria
from app.api.v1.endpoints.pacientes import listar_pacientes
from app.api.v1.endpoints.ti import DadosUsuarioInput, atualizar_dados_usuario
from app.core.config import settings
from app.core.exceptions import BusinessRuleError, ForbiddenError
from app.models.log_auditoria import LogAuditoria
from app.models.paciente import Paciente
from app.models.sessao import Sessao
from app.models.usuario import Usuario
from app.schemas.psicologia import AtendimentoPsicologiaCreate, AtendimentoPsicologiaUpdate
from app.schemas.recepcao import RecepcaoCreate, RecepcaoUpdate
from app.services import push_service
from app.services.auth_service import AuthService, gerar_hash_senha
from app.services.paciente_service import PacienteService
from app.services.psicologia_service import PsicologiaService
from app.services.recepcao_service import RecepcaoService
from tests.test_acesso_tailscale import DENTRO, _pedido

SENHA = "senha-de-teste"


async def _usuario(session: AsyncSession, role: str, tipo: str = "pessoa") -> Usuario:
    u = Usuario(username=f"pend_{role}_{tipo}", password_hash=await gerar_hash_senha(SENHA), role=role, tipo=tipo)
    session.add(u)
    await session.flush()
    return u


async def _logs(session: AsyncSession, usuario: Usuario) -> list[tuple]:
    r = await session.execute(select(LogAuditoria).where(LogAuditoria.usuario_id == usuario.id)
                              .order_by(LogAuditoria.id))
    return [(l.acao, l.recurso, l.recurso_id) for l in r.scalars().all()]


# ── Perfis e sessões ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_perfil_desconhecido_nao_acessa_nada(session: AsyncSession):
    u = await _usuario(session, "psicologa")  # digitado errado
    _, token = await AuthService(session).autenticar(u.username, SENHA)
    with pytest.raises(ForbiddenError):
        await get_current_user(_pedido(DENTRO), session, token)


@pytest.mark.asyncio
async def test_mudar_o_tipo_do_login_derruba_as_sessoes(session: AsyncSession):
    ti = await _usuario(session, "ti")
    alvo = await _usuario(session, "diretoria", "pc")
    await AuthService(session).autenticar(alvo.username, SENHA, lembrar=True)
    await atualizar_dados_usuario(alvo.id, DadosUsuarioInput(tipo="pessoa"), session, ti)
    restantes = (await session.execute(select(Sessao).where(Sessao.usuario_id == alvo.id))).scalars().all()
    assert restantes == []


# ── Auditoria ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_buscar_por_documento_na_lista_fica_na_auditoria(session: AsyncSession, paciente: Paciente):
    u = await _usuario(session, "recepcao")
    await listar_pacientes(session, u, q="maria", page=1, page_size=20)
    assert await _logs(session, u) == []  # lista por nome segue sem registro
    await listar_pacientes(session, u, q="123.456.789-01", page=1, page_size=20)
    await listar_pacientes(session, u, q=paciente.num_cpf, page=1, page_size=20)
    assert await _logs(session, u) == [("buscar_doc", "paciente", paciente.id)] * 2


@pytest.mark.asyncio
async def test_filtro_por_paciente_mostra_a_psicologia(session: AsyncSession, paciente: Paciente):
    psi = await _usuario(session, "psicologia")
    ti = await _usuario(session, "ti")
    svc = PsicologiaService(session, psi)
    fica = await svc.criar(AtendimentoPsicologiaCreate(paciente_id=paciente.id))
    sai = await svc.criar(AtendimentoPsicologiaCreate(paciente_id=paciente.id))
    await svc.remover(sai.id)
    r = await listar_auditoria(session, ti, recurso=None, recurso_id=None, acao=None,
                               paciente_documento=paciente.num_cpf, usuario_username=None,
                               desde=None, ate=None, page=1, page_size=100)
    vistos = {(l.acao, l.recurso, l.recurso_id) for l in r.items}
    assert ("criar", "psicologia", fica.id) in vistos
    assert ("remover", "psicologia_paciente", paciente.id) in vistos


# ── Psicologia ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_ti_nao_edita_nem_apaga_atendimento_da_psicologia(session: AsyncSession, paciente: Paciente):
    psi = PsicologiaService(session, await _usuario(session, "psicologia"))
    ti = PsicologiaService(session, await _usuario(session, "ti"))
    a = await psi.criar(AtendimentoPsicologiaCreate(paciente_id=paciente.id))
    with pytest.raises(ForbiddenError):
        await ti.atualizar(a.id, AtendimentoPsicologiaUpdate(tipo="Retorno"))
    with pytest.raises(ForbiddenError):
        await ti.remover(a.id)


@pytest.mark.asyncio
async def test_lista_por_nome_vem_sem_endereco_e_com_cpf_mascarado(session: AsyncSession, paciente: Paciente):
    u = await _usuario(session, "psicologia")
    paciente.logpcn = "RUA DE TESTE"
    await session.flush()
    svc = PsicologiaService(session, u)
    achado = (await svc.buscar_pacientes("maria sil"))[0]
    assert achado.num_cpf == "***.456.789-**" and achado.cns is None and achado.logpcn is None
    completo = await svc.obter_paciente(paciente.id)
    assert completo.num_cpf == paciente.num_cpf and completo.logpcn == "RUA DE TESTE"
    assert (await _logs(session, u))[-1] == ("consultar", "paciente", paciente.id)


@pytest.mark.asyncio
async def test_excluir_paciente_com_psicologia_explica_o_motivo(session: AsyncSession, paciente: Paciente):
    psi = await _usuario(session, "psicologia")
    await PsicologiaService(session, psi).criar(AtendimentoPsicologiaCreate(paciente_id=paciente.id))
    with pytest.raises(BusinessRuleError):
        await PacienteService(session).remover(paciente.id)


# ── Correção de atendimento antigo ───────────────────────────────────────────

async def _atendimento(session: AsyncSession, paciente: Paciente, horas_atras: int):
    quando = datetime.now(timezone.utc) - timedelta(hours=horas_atras)
    return await RecepcaoService(session).criar(RecepcaoCreate(paciente_id=paciente.id, data_atendimento=quando))


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["recepcao", "faturamento"])
async def test_data_e_paciente_so_mudam_ate_48h(session: AsyncSession, paciente: Paciente, paciente2: Paciente, role):
    svc = RecepcaoService(session, await _usuario(session, role))
    recente = await _atendimento(session, paciente, 47)
    antigo = await _atendimento(session, paciente, 49)

    await svc.atualizar(recente.id, RecepcaoUpdate(paciente_id=paciente2.id))
    for mudanca in (RecepcaoUpdate(paciente_id=paciente2.id),
                    RecepcaoUpdate(data_atendimento=datetime.now(timezone.utc))):
        with pytest.raises(ForbiddenError):
            await svc.atualizar(antigo.id, mudanca)
    with pytest.raises(ForbiddenError):  # nem empurrar um recente pra trás
        await svc.atualizar(recente.id, RecepcaoUpdate(
            data_atendimento=datetime.now(timezone.utc) - timedelta(days=10)))
    # o resto continua: a tela reenvia a mesma data (sem os segundos) e o mesmo paciente
    await svc.atualizar(antigo.id, RecepcaoUpdate(
        paciente_id=paciente.id, data_atendimento=antigo.data_atendimento.replace(second=0, microsecond=0),
        procedencia="SAMU"))


@pytest.mark.asyncio
async def test_ti_corrige_atendimento_antigo(session: AsyncSession, paciente: Paciente, paciente2: Paciente):
    svc = RecepcaoService(session, await _usuario(session, "ti"))
    antigo = await _atendimento(session, paciente, 500)
    assert (await svc.atualizar(antigo.id, RecepcaoUpdate(paciente_id=paciente2.id))).paciente_id == paciente2.id


# ── Alerta de movimento em um processo só ────────────────────────────────────

@pytest_asyncio.fixture
async def alerta(monkeypatch, tmp_path):
    enviados = []

    async def enviar(*args, **kwargs):
        enviados.append(args[1])
        return 1

    async def contar(*args):
        return 100

    async def media(*args):
        return {"media": 10.0, "semanas": 4}

    monkeypatch.setattr(settings, "ALERTA_MARCA_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "ALERTA_HORA_INICIO", 0)
    monkeypatch.setattr(settings, "ALERTA_HORA_FIM", 24)
    monkeypatch.setattr(push_service, "ativo", lambda: True)
    monkeypatch.setattr(push_service, "enviar", enviar)
    monkeypatch.setattr(push_service, "_contar", contar)
    monkeypatch.setattr("app.services.diretoria_service.media_mesmo_dia_semana", media)
    return enviados


@pytest.mark.asyncio
async def test_so_um_processo_avisa_por_dia(session: AsyncSession, alerta):
    assert await push_service.checar_movimento(session) is True
    assert await push_service.checar_movimento(session) is False  # o outro processo, ou após reiniciar
    assert len(alerta) == 1
