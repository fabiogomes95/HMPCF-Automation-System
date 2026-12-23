"""De onde veio o pedido. O Tailscale dá a cada aparelho um endereço de uma faixa
própria; é assim que o servidor sabe que alguém está acessando de fora do
hospital. (Vale porque nada fica na frente do backend: com um proxy local, todo
pedido pareceria vir daqui -- ver app/api/deps.py.)"""
from contextvars import ContextVar
from ipaddress import ip_address, ip_network
from typing import Optional

from fastapi import Request

_REDES_TAILSCALE = (ip_network("100.64.0.0/10"), ip_network("fd7a:115c:a1e0::/48"))


def veio_pelo_tailscale(request: Request) -> bool:
    if request.client is None:
        return False
    try:
        ip = ip_address(request.client.host)
    except ValueError:
        return False
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return any(ip in rede for rede in _REDES_TAILSCALE)


# Endereço de quem fez o pedido em andamento, pra Auditoria gravar de onde veio
ip_cliente: ContextVar[Optional[str]] = ContextVar("ip_cliente", default=None)


class IpCliente:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or not scope.get("client"):
            return await self.app(scope, receive, send)
        marca = ip_cliente.set(scope["client"][0][:45])
        try:
            await self.app(scope, receive, send)
        finally:
            ip_cliente.reset(marca)
