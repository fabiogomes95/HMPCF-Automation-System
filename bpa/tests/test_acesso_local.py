"""O BPA local só atende pelo próprio endereço e só mexe em arquivo da pasta de lotes."""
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
