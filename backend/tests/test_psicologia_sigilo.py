"""Sigilo da Psicologia: leitura fica na Auditoria e a TI, que entra pra
suporte, não vê nem apaga a observação."""
from datetime import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.log_auditoria import LogAuditoria
from app.models.paciente import Paciente
from app.models.usuario import Usuario
from app.schemas.psicologia import AtendimentoPsicologiaCreate, AtendimentoPsicologiaUpdate
from app.services.psicologia_service import PsicologiaService


async def _svc(session: AsyncSession, role: str) -> tuple[PsicologiaService, Usuario]:
    u = Usuario(username=f"sigilo_{role}", password_hash="x", role=role)
    session.add(u)
    await session.flush()
    return PsicologiaService(session, u), u


async def _logs(session: AsyncSession, usuario: Usuario) -> list[tuple]:
    r = await session.execute(select(LogAuditoria).where(LogAuditoria.usuario_id == usuario.id)
                              .order_by(LogAuditoria.id))
    return [(l.acao, l.recurso, l.recurso_id) for l in r.scalars().all()]


@pytest.mark.asyncio
async def test_abrir_o_mes_e_buscar_por_nome_ficam_na_auditoria(session: AsyncSession, paciente: Paciente):
    svc, u = await _svc(session, "psicologia")
    await svc.listar_mes(2026, 12)
    await svc.buscar_pacientes("maria sil")
    assert await _logs(session, u) == [
        ("consultar", "psicologia_mes", 202612), ("consultar", "paciente", paciente.id)]


@pytest.mark.asyncio
async def test_ti_nao_ve_nem_apaga_a_observacao(session: AsyncSession, paciente: Paciente):
    psi, _ = await _svc(session, "psicologia")
    ti, _ = await _svc(session, "ti")
    a = await psi.criar(AtendimentoPsicologiaCreate(
        paciente_id=paciente.id, data_atendimento=datetime(2026, 12, 10, 9, 0), observacao="Reservado"))

    assert (await ti.listar_mes(2026, 12))[0].observacao is None
    # a tela da TI manda o campo vazio ao editar: não pode apagar o que existe
    editado = await ti.atualizar(a.id, AtendimentoPsicologiaUpdate(tipo="Retorno", observacao=""))
    assert editado.tipo == "Retorno" and editado.observacao is None
    assert (await psi.listar_mes(2026, 12))[0].observacao == "Reservado"
