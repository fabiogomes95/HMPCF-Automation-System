"""O BPA local só atende pelo próprio endereço e só mexe em arquivo da pasta de lotes."""
import re
import socket
import subprocess

import pytest
from fastapi.testclient import TestClient

import bpa_gerador as bpa
from bpa_local import config
from bpa_local.main import app


def test_recusa_chamada_por_outro_nome_de_endereco():
    """DNS rebinding: um site aponta o próprio nome pra 127.0.0.1 e lê a busca."""
    for endereco in (f"http://site-qualquer.example:{config.PORTA}", "http://site-qualquer.example"):
        r = TestClient(app, base_url=endereco).get("/api/buscar?q=maria", headers={"sec-fetch-site": "same-origin"})
        assert r.status_code == 403
    for nome in ("localhost", "127.0.0.1"):
        assert TestClient(app, base_url=f"http://{nome}:{config.PORTA}").get("/api/buscar?q=m").status_code == 200


@pytest.mark.parametrize("nome", ["../fora.txt", "..\\fora.txt", "C:\\fora.txt", "/fora.txt", "sub/x.txt", "segredo.env", "..", ""])
def test_nome_de_lote_nao_sai_da_pasta(monkeypatch, tmp_path, nome):
    monkeypatch.setattr(bpa, "BPA_LOTES_DIR", str(tmp_path))
    with pytest.raises(bpa.LoteError):
        bpa.caminho_lote(nome)


def test_nome_normal_de_lote_continua_valendo(monkeypatch, tmp_path):
    monkeypatch.setattr(bpa, "BPA_LOTES_DIR", str(tmp_path))
    nome = bpa.nome_arquivo_lote("22/12/2026")
    assert bpa.caminho_lote(nome).endswith("22-12-2026.txt")


# ── Endereço do servidor: vem do POSTGRES_HOST, nunca do código ───────────────
@pytest.fixture
def servidor(monkeypatch):
    """Notebook com POSTGRES_HOST=192.0.2.10; na rede, "servidor" é esse IP."""
    nomes = {"servidor": "192.0.2.10", "outro-pc": "192.0.2.99", "site.example": "192.0.2.10"}

    def resolver(nome):
        if re.fullmatch(r"[0-9.]+", nome):
            return nome
        if nome not in nomes:
            raise socket.gaierror(nome)
        return nomes[nome]

    monkeypatch.setattr(config, "SERVIDOR", "192.0.2.10")
    monkeypatch.setattr(config, "ORIGENS_SISTEMA", {"http://192.0.2.10:8001"})
    monkeypatch.setattr(config, "_ORIGENS_ENV", "")
    monkeypatch.setattr(config, "_confirmadas", set())
    monkeypatch.setattr(config.socket, "gethostbyname", resolver)
    return TestClient(app, base_url=f"http://localhost:{config.PORTA}")


@pytest.mark.parametrize("origem, codigo", [
    ("http://192.0.2.10:8001", 200),
    ("http://servidor:8001", 200),        # mesmo servidor, pelo nome
    ("http://outro-pc:8001", 403),
    ("http://nao-existe:8001", 403),
    ("http://192.0.2.99:8001", 403),
    ("http://servidor:9000", 403),
    ("http://site.example:8001", 403),    # domínio apontado para o IP do servidor
])
def test_so_o_servidor_configurado_entra(servidor, origem, codigo):
    r = servidor.options("/api/status", headers={"Origin": origem})
    assert (r.status_code == 204) if codigo == 200 else (r.status_code == 403)
    assert r.headers.get("access-control-allow-origin") == (origem if codigo == 200 else None)


def test_lista_do_env_continua_mandando(servidor, monkeypatch):
    monkeypatch.setattr(config, "_ORIGENS_ENV", "http://192.0.2.10:8001")
    assert servidor.options("/api/status", headers={"Origin": "http://servidor:8001"}).status_code == 403


def test_ip_da_rede_do_hospital_fora_do_repositorio():
    r = subprocess.run(["git", "grep", "-nIE", r"192\.168\.[0-9]+\.[0-9]+"], cwd=config.RAIZ, capture_output=True, text=True)
    if r.returncode not in (0, 1):
        pytest.skip("sem git nesta pasta")
    assert r.stdout == ""
