"""De onde veio o pedido. O Tailscale dá a cada aparelho um endereço de uma faixa
própria; é assim que o servidor sabe que alguém está acessando de fora do
hospital. (Vale porque nada fica na frente do backend: com um proxy local, todo
pedido pareceria vir daqui -- ver app/api/deps.py.)"""
from ipaddress import ip_address, ip_network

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
