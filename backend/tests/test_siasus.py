"""Aviso de versão nova do BPA Magnético e das tabelas (BDSIA)."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.services import siasus_service as s

AGORA = datetime(2026, 12, 28, 10, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
HOJE = ["README.md", "bpa/BPAMAG0501.exe", "bpa/BPA_LEIAME.txt", "bdsia/BDNOTAS.TXT",
        "bdsia/BDSIA202609c.exe", "bdsia/BDSIA202610b.exe", "bdsia/BDSIA202611c.exe"]


@pytest.fixture
def rodar(tmp_path, monkeypatch):
    arq = tmp_path / "siasus.json"

    def _rodar(*caminhos):
        monkeypatch.setattr(s, "consultar", lambda: list(caminhos))
        return s.atualizar(arq, AGORA)
    _rodar.arquivo = arq
    return _rodar


def test_primeira_vez_diz_o_que_esta_valendo(rodar):
    texto = rodar(*HOJE)
    assert "vigiando" in texto and "05.01" in texto and "11/2026 (revisão c)" in texto
    assert rodar(*HOJE) is None


def test_avisa_versao_competencia_e_revisao(rodar):
    rodar(*HOJE)
    assert "05.02" in rodar(*HOJE, "bpa/BPAMAG0502.exe")
    texto = rodar(*HOJE, "bdsia/BDSIA202612a.exe")
    assert "12/2026 (revisão a)" in texto and "11/2026" not in texto
    # a competência anterior ainda pode estar sendo fechada
    assert "11/2026 (revisão d)" in rodar(*HOJE, "bdsia/BDSIA202611d.exe", "bdsia/BDSIA202612a.exe")


def test_nao_avisa_competencia_antiga_nem_arquivo_que_sumiu_e_voltou(rodar):
    rodar(*HOJE)
    assert rodar(*HOJE, "bdsia/BDSIA202608d.exe") is None
    assert rodar("bpa/BPAMAG0500.exe", "bdsia/BDSIA202609c.exe", "bdsia/BDSIA202610b.exe") is None
    assert rodar(*HOJE) is None


def test_ignora_nome_fora_do_formato():
    assert s.interpretar(["bpa/BPAMAG0501.exe.bat", "bdsia/BDSIA202613a.exe", "bpa/../BPAMAG0501.exe"]) == {}


def test_espelho_vazio_e_erro_e_nao_conta_como_conferido(rodar):
    rodar(*HOJE)
    with pytest.raises(ValueError):
        rodar("README.md")
    assert s.dias_sem_conferir(rodar.arquivo, AGORA + timedelta(days=4)) == 4
