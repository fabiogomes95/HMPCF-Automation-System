"""Ajustes da planilha: só recepção e TI gravam, e cada mudança vai pra Auditoria."""
from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_recepcao_ou_ti_user
from app.api.v1.endpoints.recepcao import AjustesPlantao, salvar_planilha_ajustes
from app.core.config import settings
from app.core.exceptions import ForbiddenError
from app.models.log_auditoria import LogAuditoria
from app.models.usuario import Usuario
from app.services import planilha_ajustes_service as svc

DIA = date.today()


@pytest.fixture(autouse=True)
def arquivo_temp(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PLANILHA_AJUSTES_FILE", str(tmp_path / "ajustes.json"))


async def _usuario(session: AsyncSession, role: str) -> Usuario:
    u = Usuario(username=f"teste_{role}", password_hash="hash-nao-importa-aqui", role=role)
    session.add(u)
    await session.flush()
    return u


async def _logs(session: AsyncSession) -> list[LogAuditoria]:
    r = await session.execute(select(LogAuditoria).where(LogAuditoria.recurso == "planilha").order_by(LogAuditoria.id))
    return list(r.scalars().all())


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["faturamento", "diretoria"])
async def test_so_recepcao_e_ti_ajustam(session: AsyncSession, role):
    with pytest.raises(ForbiddenError):
        await get_recepcao_ou_ti_user(await _usuario(session, role))


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["recepcao", "ti"])
async def test_recepcao_e_ti_passam(session: AsyncSession, role):
    u = await _usuario(session, role)
    assert await get_recepcao_ou_ti_user(u) is u


@pytest.mark.asyncio
async def test_ajuste_vai_pra_auditoria(session: AsyncSession):
    u = await _usuario(session, "recepcao")
    await salvar_planilha_ajustes(AjustesPlantao(ordem=[3, 1, 2], horas={"1": "08:15"}), session, u, DIA, "DIURNO")
    await salvar_planilha_ajustes(AjustesPlantao(ordem=[], horas={}), session, u, DIA, "DIURNO")

    logs = await _logs(session)
    assert len(logs) == 2
    assert logs[0].acao == "atualizar"
    assert logs[0].recurso_id == int(DIA.strftime("%Y%m%d"))
    assert logs[0].campos_alterados == ["plantao_diurno", "ordem_planilha", "hora_planilha"]
    assert logs[1].campos_alterados == ["plantao_diurno", "ordem_automatica", "hora_planilha"]
    assert svc.do_plantao(DIA, "DIURNO") == {"ordem": [], "horas": {}}


@pytest.mark.asyncio
async def test_salvar_igual_nao_gera_registro(session: AsyncSession):
    u = await _usuario(session, "ti")
    corpo = AjustesPlantao(ordem=[2, 1], horas={})
    await salvar_planilha_ajustes(corpo, session, u, DIA, "NOTURNO")
    await salvar_planilha_ajustes(corpo, session, u, DIA, "NOTURNO")
    assert len(await _logs(session)) == 1
