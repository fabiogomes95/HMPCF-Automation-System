"""Configuração do BPA local.

Carrega os .env ANTES de qualquer módulo de domínio ser importado — o
bpa_gerador lê FIREBIRD_* e BPA_LOTES_DIR do ambiente na importação.
Prioridade (o primeiro valor encontrado vale):
  1. bpa/.env        — este notebook (Firebird, bpa_leitura, pastas)
  2. backend/.env    — fallback do servidor (desenvolvimento)
"""
import os
import re
import socket
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent  # bpa/
RAIZ = BASE.parent

load_dotenv(BASE / ".env")
load_dotenv(RAIZ / "backend" / ".env", override=False)

# Pasta dos lotes: nos 2 notebooks é C:\BPA\bpa_lotes (ao lado do BPA Magnético).
# Sem BPA_LOTES_DIR em nenhum .env, usa ela se o C:\BPA existir -- nunca a pasta do
# sistema por engano.
if not os.getenv("BPA_LOTES_DIR"):
    _padrao = Path(r"C:\BPA\bpa_lotes")
    os.environ["BPA_LOTES_DIR"] = str(_padrao if _padrao.parent.is_dir() else BASE / "bpa_lotes")

PORTA = int(os.getenv("BPA_DIGITACAO_PORT", "8503"))

# Quem pode chamar este BPA pelo navegador: o sistema do hospital e a própria
# página local. Qualquer outro site aberto no notebook é recusado — sem isso,
# uma página qualquer poderia mandar gravar/gerar no Firebird deste PC.
# O sistema mora no mesmo servidor do banco, então o endereço sai do POSTGRES_HOST:
# o repositório é público e não guarda o IP do hospital.
SERVIDOR = os.getenv("POSTGRES_HOST", "").strip() or "localhost"
PORTA_SISTEMA = 8001
_ORIGENS_ENV = os.getenv("BPA_ORIGENS_PERMITIDAS", "").strip()
ORIGENS_SISTEMA = {
    o.strip().rstrip("/")
    for o in (_ORIGENS_ENV or f"http://{SERVIDOR.lower()}:{PORTA_SISTEMA}").split(",")
    if o.strip()
}
ENDERECOS_LOCAIS = {f"localhost:{PORTA}", f"127.0.0.1:{PORTA}"}
ORIGENS_LOCAIS = {f"http://{e}" for e in ENDERECOS_LOCAIS}

# IPv4 ou nome de máquina sem ponto: domínio da internet nunca entra aqui.
_ORIGEM_DA_REDE = re.compile(rf"http://([a-z0-9-]+|\d{{1,3}}(?:\.\d{{1,3}}){{3}}):{PORTA_SISTEMA}")
_confirmadas: set[str] = set()


def origem_do_sistema(origem: str) -> bool:
    """A página veio do sistema do hospital?

    Sem lista em BPA_ORIGENS_PERMITIDAS, vale também o outro jeito de escrever o
    mesmo servidor (nome da máquina em vez do IP, ou o contrário). Pode consultar
    a rede: chamar fora do laço async."""
    if origem in ORIGENS_SISTEMA or origem in _confirmadas:
        return True
    achado = _ORIGEM_DA_REDE.fullmatch(origem)
    if _ORIGENS_ENV or not achado:
        return False
    try:
        if socket.gethostbyname(achado[1]) != socket.gethostbyname(SERVIDOR):
            return False
    except OSError:
        return False
    _confirmadas.add(origem)
    return True


POSTGRES = {
    "host": SERVIDOR,
    "port": int(os.getenv("POSTGRES_PORT", "5432")),
    "dbname": os.getenv("POSTGRES_DB", "hmpcf"),
    "user": os.getenv("POSTGRES_USER", "postgres"),
    "password": os.getenv("POSTGRES_PASSWORD", ""),
}

# Bootstrap offline da página atual (reaproveitado do sistema antigo)
