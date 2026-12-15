"""Perfil diretoria: só consulta, só as rotas dela, CPF/SUS mascarados e
toda busca de paciente registrada na auditoria."""
import json
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import barrar_diretoria_fora_da_area, get_diretoria_user
from app.core.exceptions import ForbiddenError
from app.importacao.planilhas_recepcao import nome_busca
from app.models.atendimento_planilha import AtendimentoPlanilha
from app.models.log_auditoria import LogAuditoria
from app.models.paciente import Paciente
from app.models.recepcao_atendimento import RecepcaoAtendimento
from app.models.usuario import Usuario
from app.services import diretoria_service
from app.services.diretoria_service import mascarar_cns, mascarar_cpf

FUSO = ZoneInfo("America/Sao_Paulo")
CPF = "52998224725"
CNS = "898001234567812"


def _usuario(role: str, username: str = "diretor") -> Usuario:
    return Usuario(id=1, username=username, password_hash="x", role=role)


# ── Acesso ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("caminho", [
    "/api/v1/auth/me", "/api/v1/auth/logout", "/api/v1/auth/change-password",
    "/api/v1/diretoria/painel", "/api/v1/diretoria/pacientes",
])
def test_diretoria_entra_nas_rotas_dela(caminho):
    barrar_diretoria_fora_da_area(_usuario("diretoria"), caminho)  # não levanta


@pytest.mark.parametrize("caminho", [
    "/api/v1/pacientes/", "/api/v1/pacientes/1", "/api/v1/recepcao/", "/api/v1/recepcao/1",
    "/api/v1/entradas", "/api/v1/ti/painel", "/api/v1/ti/usuarios", "/api/v1/auditoria/",
    "/api/v1/diretoriaX/painel",  # prefixo parecido não engana
])
def test_diretoria_barrada_no_resto_do_sistema(caminho):
    with pytest.raises(ForbiddenError):
        barrar_diretoria_fora_da_area(_usuario("diretoria"), caminho)


@pytest.mark.parametrize("role", ["recepcao", "faturamento", "ti"])
def test_outros_perfis_nao_mudam(role):
    barrar_diretoria_fora_da_area(_usuario(role), "/api/v1/recepcao/")  # não levanta


@pytest.mark.asyncio
@pytest.mark.parametrize("role,pode", [("diretoria", True), ("ti", True), ("recepcao", False), ("faturamento", False)])
async def test_quem_abre_as_telas_da_diretoria(role, pode):
    usuario = _usuario(role)
    if pode:
        assert await get_diretoria_user(usuario) is usuario
    else:
        with pytest.raises(ForbiddenError):
            await get_diretoria_user(usuario)


# ── Máscaras ─────────────────────────────────────────────────────────────────

def test_mascaras():
    assert mascarar_cpf("529.982.247-25") == "***.982.247-**"
    assert mascarar_cns(CNS) == "*** **** **** 7812"
    assert mascarar_cpf(None) is None and mascarar_cpf("123") is None
    assert mascarar_cns("") is None


# ── Painel ───────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_painel_sem_o_que_e_da_ti(session: AsyncSession, paciente: Paciente):
    session.add(RecepcaoAtendimento(paciente_id=paciente.id, data_atendimento=datetime.now(FUSO)))
    await session.flush()
    dados = await diretoria_service.painel(session, "hoje")
    assert dados["destaques"]["hoje"] == 1
    for chave in ("serie", "horas", "faixas", "bairros", "procedencias"):
        assert chave in dados
    for chave in ("backup", "lotes_bpa", "qualidade"):
        assert chave not in dados


# ── Busca de paciente ────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def dados(session: AsyncSession):
    diretor = Usuario(username="diretor_teste", password_hash="x", role="diretoria")
    p = Paciente(nome="JOSÉ DA CONCEIÇÃO", num_cpf=CPF, cns=CNS, dtnasc="19800101")
    session.add_all([diretor, p])
    await session.flush()
    session.add(RecepcaoAtendimento(paciente_id=p.id, data_atendimento=datetime(2026, 9, 10, 8, 0, tzinfo=FUSO)))
    session.add_all([
        AtendimentoPlanilha(data=date(2022, 5, 3), hora=time(7, 30), nome="JOSE DA CONCEICAO",
                            nome_busca=nome_busca("JOSE DA CONCEICAO"), cpf=CPF,
                            arquivo="PLANILHA.xlsx", aba="MAIO 2022", linha=20),
        # só na planilha, sem cadastro no sistema
        AtendimentoPlanilha(data=date(2023, 1, 5), hora=time(9, 0), nome="JOSEFA DA CONCEICAO",
                            nome_busca=nome_busca("JOSEFA DA CONCEICAO"), cpf="11144477735",
                            arquivo="PLANILHA.xlsx", aba="JAN 2023", linha=40),
    ])
    await session.flush()
    return diretor, p


async def _consultas(session: AsyncSession, diretor: Usuario) -> list[LogAuditoria]:
    r = await session.execute(select(LogAuditoria).where(LogAuditoria.usuario_id == diretor.id))
    return list(r.scalars().all())


@pytest.mark.asyncio
async def test_busca_por_cpf_mascara_e_audita(session: AsyncSession, dados):
    diretor, p = dados
    r = await diretoria_service.buscar_pacientes(session, diretor, "529.982.247-25")
    assert r["criterio"] == "cpf" and len(r["pessoas"]) == 1
    pessoa = r["pessoas"][0]
    assert pessoa["cpf"] == "***.982.247-**" and pessoa["cns"] == "*** **** **** 7812"
    assert pessoa["total"] == 2 and [e["data"] for e in pessoa["entradas"]] == ["2026-09-10", "2022-05-03"]

    texto = json.dumps(r, ensure_ascii=False)
    for proibido in (CPF, CNS, "PLANILHA.xlsx", "paciente_ids", "origens"):
        assert proibido not in texto

    logs = await _consultas(session, diretor)
    assert [(l.acao, l.recurso, l.recurso_id) for l in logs] == [("buscar_doc", "paciente", p.id)]


@pytest.mark.asyncio
async def test_busca_por_nome_audita_cada_paciente_do_sistema(session: AsyncSession, dados):
    diretor, p = dados
    r = await diretoria_service.buscar_pacientes(session, diretor, "jose conceicao")
    nomes = sorted(x["nome"] for x in r["pessoas"])
    assert nomes == ["JOSEFA DA CONCEICAO", "JOSÉ DA CONCEIÇÃO"]
    # a JOSEFA só está na planilha: não tem cadastro pra registrar
    logs = await _consultas(session, diretor)
    assert [(l.acao, l.recurso_id) for l in logs] == [("consultar", p.id)]
