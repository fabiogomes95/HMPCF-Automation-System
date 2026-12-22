"""A sessão da TI dura no máximo 12 horas, mesmo com "manter conectado" -- é o
login que vê tudo, e é fácil esquecer de sair."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import UnauthorizedError
from app.models.sessao import Sessao
from app.models.usuario import Usuario
from app.services.auth_service import AuthService, gerar_hash_senha, ttl_sessao_horas

SENHA = "senha-de-teste"


async def _entrar(session: AsyncSession, role: str, tipo: str) -> tuple[AuthService, Usuario, str]:
    u = Usuario(username=f"sessao_{role}_{tipo}", password_hash=await gerar_hash_senha(SENHA),
                role=role, tipo=tipo)
    session.add(u)
    await session.flush()
    svc = AuthService(session)
    _, token = await svc.autenticar(u.username, SENHA, lembrar=True)
    return svc, u, token


async def _envelhecer(session: AsyncSession, usuario: Usuario, horas: int) -> None:
    """Como uma sessão de 1 ano aberta há `horas` (as que já existem hoje)."""
    agora = datetime.now(timezone.utc)
    await session.execute(update(Sessao).where(Sessao.usuario_id == usuario.id).values(
        criado_em=agora - timedelta(hours=horas), expira_em=agora + timedelta(days=365)))


@pytest.mark.parametrize("tipo", ["pessoa", "pc"])
def test_ti_nunca_passa_de_12_horas(tipo):
    assert ttl_sessao_horas(Usuario(role="ti", tipo=tipo), True) == 12


@pytest.mark.asyncio
async def test_sessao_antiga_da_ti_cai_depois_de_12_horas(session: AsyncSession):
    svc, u, token = await _entrar(session, "ti", "pessoa")
    await _envelhecer(session, u, 11)
    assert (await svc.validar_sessao(token)).id == u.id
    await _envelhecer(session, u, 13)
    with pytest.raises(UnauthorizedError):
        await svc.validar_sessao(token)


@pytest.mark.asyncio
@pytest.mark.parametrize("role,tipo", [("recepcao", "pc"), ("psicologia", "pessoa"), ("faturamento", "pessoa")])
async def test_os_outros_logins_continuam_conectados(session: AsyncSession, role, tipo):
    svc, u, token = await _entrar(session, role, tipo)
    await _envelhecer(session, u, 13)
    assert (await svc.validar_sessao(token)).id == u.id
