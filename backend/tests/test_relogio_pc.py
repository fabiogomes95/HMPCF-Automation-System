"""Opção A: relógio do PC errado só vira aviso na Auditoria; o atendimento grava igual."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.log_auditoria import LogAuditoria
from app.models.paciente import Paciente
from app.models.usuario import Usuario
from app.schemas.recepcao import RecepcaoCreate
from app.services.recepcao_service import ACAO_RELOGIO, RecepcaoService, aviso_relogio

AGORA = datetime(2026, 12, 18, 15, 0, tzinfo=timezone.utc)


def test_dentro_da_tolerancia_nao_avisa():
    assert aviso_relogio(AGORA + timedelta(minutes=9), AGORA) is None
    assert aviso_relogio(AGORA - timedelta(minutes=10), AGORA) is None


def test_sem_relogio_nao_avisa():
    assert aviso_relogio(None, AGORA) is None  # lançamento manual / importação


def test_atrasado_e_adiantado():
    assert aviso_relogio(AGORA - timedelta(minutes=25), AGORA) == "PC atrasado 25 min"
    assert aviso_relogio(AGORA + timedelta(hours=1), AGORA) == "PC adiantado 60 min"


async def _base(session: AsyncSession) -> tuple[Usuario, Paciente]:
    u = Usuario(username="teste_relogio", password_hash="hash-nao-importa-aqui", role="recepcao")
    p = Paciente(nome="TESTE RELOGIO", num_cpf="15094095307", dtnasc="19900101", sexo="F")
    session.add_all([u, p])
    await session.flush()
    return u, p


async def _avisos(session: AsyncSession) -> list[LogAuditoria]:
    r = await session.execute(select(LogAuditoria).where(LogAuditoria.acao == ACAO_RELOGIO))
    return list(r.scalars().all())


@pytest.mark.asyncio
async def test_relogio_errado_grava_atendimento_e_avisa(session: AsyncSession):
    u, p = await _base(session)
    errado = datetime.now(timezone.utc) - timedelta(minutes=40)
    resp = await RecepcaoService(session, u).criar(
        RecepcaoCreate(paciente_id=p.id, data_atendimento=errado, relogio_pc=errado)
    )
    assert resp.id
    avisos = await _avisos(session)
    assert len(avisos) == 1
    assert avisos[0].recurso_id == resp.id
    assert avisos[0].campos_alterados == ["PC atrasado 40 min"]


@pytest.mark.asyncio
async def test_relogio_certo_nao_avisa(session: AsyncSession):
    u, p = await _base(session)
    await RecepcaoService(session, u).criar(
        RecepcaoCreate(paciente_id=p.id, relogio_pc=datetime.now(timezone.utc))
    )
    assert await _avisos(session) == []
