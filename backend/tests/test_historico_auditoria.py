"""Toda busca do Histórico (/entradas) fica na Auditoria (LGPD): quem viu as
entradas de qual paciente. Vale pra qualquer perfil que consulta."""
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.entradas import buscar_entradas
from app.models.log_auditoria import LogAuditoria
from tests.test_diretoria import CPF, dados  # noqa: F401  (fixture: 1 paciente no sistema + planilhas)


async def _registros(session: AsyncSession, usuario_id: int) -> list[tuple]:
    r = await session.execute(select(LogAuditoria).where(LogAuditoria.usuario_id == usuario_id))
    return [(l.acao, l.recurso, l.recurso_id) for l in r.scalars().all()]


@pytest.mark.asyncio
@pytest.mark.parametrize("fonte", ["ambos", "sistema", "planilhas"])
async def test_busca_por_cpf_fica_na_auditoria_em_qualquer_fonte(session: AsyncSession, dados, fonte):
    usuario, paciente = dados
    await buscar_entradas(session, usuario, externo=False, q=CPF, fonte=fonte)
    assert await _registros(session, usuario.id) == [("buscar_doc", "paciente", paciente.id)]


@pytest.mark.asyncio
async def test_busca_por_nome_registra_so_quem_tem_cadastro(session: AsyncSession, dados):
    usuario, paciente = dados
    await buscar_entradas(session, usuario, externo=False, q="jose conceicao", fonte="ambos")
    assert await _registros(session, usuario.id) == [("consultar", "paciente", paciente.id)]


@pytest.mark.asyncio
async def test_busca_sem_resultado_nao_registra(session: AsyncSession, dados):
    usuario, _ = dados
    await buscar_entradas(session, usuario, externo=False, q="ninguem com esse nome", fonte="ambos")
    assert await _registros(session, usuario.id) == []
