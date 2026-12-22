"""Psicologia: área fechada, busca na base da recepção, CRUD com Auditoria."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import barrar_fora_da_area, get_psicologia_user
from app.core.exceptions import BusinessRuleError, ForbiddenError
from app.models.log_auditoria import LogAuditoria
from app.models.paciente import Paciente
from app.models.usuario import Usuario
from app.schemas.psicologia import AtendimentoPsicologiaCreate, AtendimentoPsicologiaUpdate
from app.services.auth_service import ttl_sessao_horas
from app.core.config import settings
from app.services.psicologia_service import PsicologiaService

FUSO = ZoneInfo("America/Sao_Paulo")


def _u(role: str, tipo: str = "pessoa") -> Usuario:
    return Usuario(id=1, username=f"x_{role}", password_hash="x", role=role, tipo=tipo)


async def _usuario(session: AsyncSession, role: str) -> Usuario:
    u = Usuario(username=f"teste_{role}", password_hash="hash", role=role)
    session.add(u)
    await session.flush()
    return u


# ── Área fechada ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("metodo,caminho", [
    ("GET", "/api/v1/psicologia/pacientes"), ("POST", "/api/v1/psicologia/atendimentos"),
    ("DELETE", "/api/v1/psicologia/atendimentos/3"), ("GET", "/api/v1/auth/me"),
    ("POST", "/api/v1/auth/change-password"),
])
def test_psicologia_entra_na_area_dela(metodo, caminho):
    barrar_fora_da_area(_u("psicologia"), caminho, metodo)


@pytest.mark.parametrize("caminho", [
    "/api/v1/pacientes/", "/api/v1/pacientes/busca", "/api/v1/recepcao/planilha", "/api/v1/entradas",
    "/api/v1/auditoria/", "/api/v1/ti/usuarios", "/api/v1/diretoria/painel", "/api/v1/psicologiaX/a",
])
def test_psicologia_barrada_no_resto(caminho):
    with pytest.raises(ForbiddenError):
        barrar_fora_da_area(_u("psicologia"), caminho, "GET")


@pytest.mark.asyncio
@pytest.mark.parametrize("role,pode", [("psicologia", True), ("ti", True), ("recepcao", False),
                                       ("faturamento", False), ("diretoria", False)])
async def test_quem_abre_a_psicologia(role, pode):
    if pode:
        assert await get_psicologia_user(_u(role))
    else:
        with pytest.raises(ForbiddenError):
            await get_psicologia_user(_u(role))


def test_sessao_curta_so_para_diretor_pessoa():
    assert ttl_sessao_horas(_u("diretoria", "pessoa"), True) == settings.SESSION_TTL_DIRETORIA_HORAS
    assert ttl_sessao_horas(_u("diretoria", "pc"), True) == settings.SESSION_TTL_LEMBRAR_HORAS
    assert ttl_sessao_horas(_u("recepcao", "pc"), True) == settings.SESSION_TTL_LEMBRAR_HORAS


# ── Busca e CRUD ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_busca_por_nome_documento_e_regras(session: AsyncSession, paciente: Paciente):
    u = await _usuario(session, "psicologia")
    svc = PsicologiaService(session, u)
    achados = await svc.buscar_pacientes("maria sil")
    assert [p.id for p in achados] == [paciente.id]
    # só nome, CPF, nascimento, SUS e endereço -- nada de mãe, sexo, telefone
    assert (achados[0].num_cpf, achados[0].cns, achados[0].dtnasc) == (paciente.num_cpf, paciente.cns, paciente.dtnasc)
    campos = set(achados[0].model_dump())
    assert campos == {"id", "nome", "num_cpf", "cns", "dtnasc", "logpcn", "numpcn", "bairro_pcnte", "cidade", "estado", "ceppcn"}
    por_doc = await svc.buscar_pacientes("123.456.789-01")
    assert [p.id for p in por_doc] == [paciente.id]
    assert (await svc.buscar_pacientes(paciente.cns))[0].id == paciente.id
    assert await svc.buscar_pacientes("00000000000") == []
    with pytest.raises(BusinessRuleError):
        await svc.buscar_pacientes("ma")
    with pytest.raises(BusinessRuleError):
        await svc.buscar_pacientes("12345")
    consultas = (await session.execute(select(LogAuditoria).where(LogAuditoria.acao == "buscar_doc"))).scalars().all()
    assert len(consultas) == 2 and all(c.recurso_id == paciente.id for c in consultas)


@pytest.mark.asyncio
async def test_criar_listar_editar_excluir_com_auditoria(session: AsyncSession, paciente: Paciente):
    u = await _usuario(session, "psicologia")
    svc = PsicologiaService(session, u)
    quando = datetime(2026, 12, 10, 9, 30)
    a = await svc.criar(AtendimentoPsicologiaCreate(paciente_id=paciente.id, data_atendimento=quando,
                                                    tipo=" Acolhimento ", observacao=""))
    assert a.tipo == "Acolhimento" and a.observacao is None and a.registrado_por == "teste_psicologia"
    assert a.data_atendimento.astimezone(FUSO).hour == 9
    # fora do mês não aparece; dentro aparece
    assert await svc.listar_mes(2026, 11) == []
    assert [x.id for x in await svc.listar_mes(2026, 12)] == [a.id]
    # editar só o que mudou
    e = await svc.atualizar(a.id, AtendimentoPsicologiaUpdate(tipo="Retorno", observacao="Breve"))
    assert e.tipo == "Retorno" and e.observacao == "Breve"
    await svc.atualizar(a.id, AtendimentoPsicologiaUpdate(tipo="Retorno"))  # nada mudou: sem log
    await svc.remover(a.id)
    assert await svc.listar_mes(2026, 12) == []
    logs = (await session.execute(select(LogAuditoria).where(LogAuditoria.recurso == "psicologia")
                                  .order_by(LogAuditoria.id))).scalars().all()
    assert [(l.acao, l.campos_alterados) for l in logs] == [
        ("criar", None), ("atualizar", ["tipo", "observacao"]), ("remover", None)]


@pytest.mark.asyncio
async def test_virada_de_mes_no_fuso_do_hospital(session: AsyncSession, paciente: Paciente):
    svc = PsicologiaService(session, await _usuario(session, "psicologia"))
    # 30/11 às 23:30 em Brasília já é 01/12 em UTC: tem que contar em novembro
    await svc.criar(AtendimentoPsicologiaCreate(paciente_id=paciente.id, data_atendimento=datetime(2026, 11, 30, 23, 30)))
    assert len(await svc.listar_mes(2026, 11)) == 1
    assert await svc.listar_mes(2026, 12) == []
