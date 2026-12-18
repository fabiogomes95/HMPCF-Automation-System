"""Gera o par de chaves VAPID das notificações da diretoria (Web Push).

Uso (uma vez só, no servidor):
    cd backend
    .venv\\Scripts\\python scripts\\gerar_chaves_push.py

Copie as duas linhas pro backend/.env e reinicie o serviço. Trocar as chaves
depois desliga as notificações já ativadas: o diretor precisa ativar de novo.
A chave privada fica só no .env do servidor (nunca no Git).
"""
import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).decode().rstrip("=")


def gerar() -> tuple[str, str]:
    chave = ec.generate_private_key(ec.SECP256R1())
    privada = chave.private_numbers().private_value.to_bytes(32, "big")
    publica = chave.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return _b64(publica), _b64(privada)


if __name__ == "__main__":
    publica, privada = gerar()
    print(f"VAPID_PUBLIC_KEY={publica}")
    print(f"VAPID_PRIVATE_KEY={privada}")
