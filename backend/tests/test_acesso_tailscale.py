"""Pelo Tailscale (de fora do hospital) só entra o login do celular da
diretoria (perfil diretoria, tipo pessoa), e sempre com CPF/SUS mascarados.
Dentro do hospital nada muda."""
from datetime import date

import pytest
from fastapi import Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.v1.endpoints.auth import login
from app.api.v1.endpoints.entradas import buscar_entradas
from app.api.v1.endpoints.recepcao import planilha_mensal, planilha_plantao
from app.core.exceptions import ForbiddenError
from app.core.rede import veio_pelo_tailscale
from app.models.usuario import Usuario
from app.schemas.auth import LoginRequest
from app.services.auth_service import AuthService, gerar_hash_senha
from tests.test_diretoria import CNS, CPF, dados  # noqa: F401  (fixture)

FORA = "100.101.102.103"
DENTRO = "192.0.2.10"  # endereço de documentação: qualquer um fora da faixa do Tailscale
SENHA = "senha-de-teste"

BARRADOS = [("ti", "pessoa"), ("recepcao", "pc"), ("faturamento", "pessoa"),
            ("psicologia", "pessoa"), ("diretoria", "pc")]


def _pedido(ip: str, caminho: str = "/api/v1/auth/me") -> Request:
    return Request({"type": "http", "method": "GET", "scheme": "http", "path": caminho,
                    "query_string": b"", "headers": [], "client": (ip, 50000), "server": ("teste", 80)})


async def _login_novo(session: AsyncSession, role: str, tipo: str) -> Usuario:
    u = Usuario(username=f"rede_{role}_{tipo}", password_hash=await gerar_hash_senha(SENHA),
                role=role, tipo=tipo)
    session.add(u)
    await session.flush()
    return u


@pytest.mark.parametrize("ip,fora", [
    (FORA, True), ("100.64.0.1", True), ("100.127.255.254", True), ("::ffff:100.64.0.1", True),
    ("fd7a:115c:a1e0::1", True), ("100.128.0.1", False), ("100.63.0.1", False),
    ("127.0.0.1", False), ("::1", False), (DENTRO, False), ("testclient", False),
])
def test_reconhece_o_endereco_do_tailscale(ip, fora):
    assert veio_pelo_tailscale(_pedido(ip)) is fora


@pytest.mark.asyncio
@pytest.mark.parametrize("role,tipo", BARRADOS)
async def test_de_fora_nao_faz_login_nem_usa_sessao(session: AsyncSession, role, tipo):
    u = await _login_novo(session, role, tipo)
    dados_login = LoginRequest(username=u.username, password=SENHA)
    with pytest.raises(ForbiddenError):
        await login(dados_login, _pedido(FORA), Response(), session)

    # sessão aberta dentro do hospital também não vale de fora
    _, token = await AuthService(session).autenticar(u.username, SENHA)
    with pytest.raises(ForbiddenError):
        await get_current_user(_pedido(FORA), session, token)
    assert (await get_current_user(_pedido(DENTRO), session, token)).id == u.id


@pytest.mark.asyncio
async def test_celular_da_diretoria_entra_de_fora(session: AsyncSession):
    u = await _login_novo(session, "diretoria", "pessoa")
    await login(LoginRequest(username=u.username, password=SENHA), _pedido(FORA), Response(), session)
    _, token = await AuthService(session).autenticar(u.username, SENHA)
    assert (await get_current_user(_pedido(FORA), session, token)).id == u.id


@pytest.mark.asyncio
async def test_historico_mascara_so_de_fora(session: AsyncSession, dados):
    usuario, _ = dados
    dentro = (await buscar_entradas(session, usuario, externo=False, q=CPF, fonte="ambos"))["pessoas"][0]
    assert dentro["cpf"] == CPF and dentro["cns"] == CNS
    fora = (await buscar_entradas(session, usuario, externo=True, q=CPF, fonte="ambos"))["pessoas"][0]
    assert fora["cpf"] == "***.982.247-**" and fora["cns"] == "*** **** **** 7812"
    assert fora["total"] == dentro["total"]


@pytest.mark.asyncio
async def test_planilha_mascara_so_de_fora(session: AsyncSession, dados):
    usuario, p = dados
    p.logpcn, p.ddtel_pcnte, p.tel_pcnte = "RUA DE TESTE", "84", "900000000"
    await session.flush()

    mes = await planilha_mensal(session, usuario, externo=False, ano=2026, mes=9)
    linha = mes.items[0]
    assert (linha.num_cpf, linha.cns) == (CPF, CNS) and linha.endereco and linha.telefone

    for resposta in (
        await planilha_mensal(session, usuario, externo=True, ano=2026, mes=9),
        await planilha_plantao(session, usuario, externo=True, dia=date(2026, 9, 10), turno="DIURNO"),
    ):
        linha = resposta.items[0]
        assert linha.num_cpf == "***.982.247-**" and linha.cns == "*** **** **** 7812"
        assert linha.endereco is None and linha.telefone is None
        assert linha.nome == "JOSÉ DA CONCEIÇÃO"
