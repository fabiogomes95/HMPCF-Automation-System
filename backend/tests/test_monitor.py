"""O monitor também vigia o HTTPS do celular da diretoria (scripts/servidor/monitor.py)."""
import importlib.util
import sys
from datetime import datetime
from pathlib import Path

import pytest

_ARQUIVO = Path(__file__).resolve().parents[2] / "scripts" / "servidor" / "monitor.py"


@pytest.fixture
def monitor_real():
    spec = importlib.util.spec_from_file_location("monitor_hmpcf", _ARQUIVO)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def monitor(monitor_real, monkeypatch, tmp_path):
    m = monitor_real
    monkeypatch.setattr(m, "disco_livre_gb", lambda: 100.0)
    monkeypatch.setattr(m, "memoria_livre_mb", lambda: 2000)
    monkeypatch.setattr(m, "https_celular", lambda: (True, 60))  # nunca o servidor de verdade
    cert = tmp_path / "hmpcf.crt"
    cert.write_text("x")
    m.CERT_TLS = cert
    m.avisos = []
    monkeypatch.setattr(m, "enviar", lambda texto: m.avisos.append(texto) or True)
    monkeypatch.setattr(m, "sistema_no_ar", lambda: True)
    monkeypatch.setattr(m, "banco_no_ar", lambda: True)
    monkeypatch.setattr(m, "problema_backup", lambda agora: "")
    monkeypatch.setattr(m, "HORA_RESUMO", (24, 0))  # sem o "bom dia" nestes testes
    m.SIASUS = tmp_path / "siasus.json"
    monkeypatch.setattr(m.siasus_service, "atualizar", lambda arquivo, agora: None)  # nunca a internet
    return m


def test_avisa_versao_nova_do_bpa_e_insiste_se_o_telegram_falhar(monitor, monkeypatch):
    estado = {}
    monkeypatch.setattr(monitor.siasus_service, "atualizar", lambda arquivo, agora: "saiu a 05.02")
    monkeypatch.setattr(monitor, "enviar", lambda texto: False)
    monitor.ciclo(estado)
    monkeypatch.setattr(monitor, "enviar", lambda texto: monitor.avisos.append(texto) or True)
    monitor.ciclo(estado)  # menos de 1 hora depois: não consulta, só reenvia
    monitor.ciclo(estado)
    assert monitor.avisos == ["saiu a 05.02"]


def test_github_fora_nao_atrapalha_o_resto_do_monitor(monitor, monkeypatch):
    def falha(arquivo, agora):
        raise OSError
    monkeypatch.setattr(monitor.siasus_service, "atualizar", falha)
    monkeypatch.setattr(monitor, "HORA_RESUMO", (0, 0))
    monitor.SIASUS.write_text('{"conferido_em": "2026-01-01T08:00:00-03:00"}')
    monitor.ciclo({})
    assert len(monitor.avisos) == 1 and "sem conferir" in monitor.avisos[0]


def test_avisa_quando_o_https_cai_e_quando_volta(monitor, monkeypatch):
    estado = {}
    monkeypatch.setattr(monitor, "https_celular", lambda: (False, None))
    monitor.ciclo(estado)
    assert monitor.avisos == []  # uma falha só pode ser reinício
    monitor.ciclo(estado)
    assert len(monitor.avisos) == 1 and "celular" in monitor.avisos[0]
    monkeypatch.setattr(monitor, "https_celular", lambda: (True, 60))
    monitor.ciclo(estado)
    assert len(monitor.avisos) == 2 and "voltou" in monitor.avisos[1]


def test_avisa_uma_vez_por_dia_perto_do_certificado_vencer(monitor, monkeypatch):
    estado = {}
    monkeypatch.setattr(monitor, "https_celular", lambda: (True, 10))
    monitor.ciclo(estado)
    monitor.ciclo(estado)
    assert len(monitor.avisos) == 1 and "certificado" in monitor.avisos[0]


def test_sem_https_instalado_nao_avisa(monitor, monkeypatch):
    monitor.CERT_TLS = monitor.CERT_TLS.parent / "nao_existe.crt"
    monkeypatch.setattr(monitor, "https_celular", lambda: (False, None))
    estado = {}
    monitor.ciclo(estado)
    monitor.ciclo(estado)
    assert monitor.avisos == []


def test_avisa_disco_quase_cheio_uma_vez_por_dia(monitor, monkeypatch):
    estado = {}
    monkeypatch.setattr(monitor, "disco_livre_gb", lambda: 9.0)
    monitor.ciclo(estado)
    monitor.ciclo(estado)
    assert len(monitor.avisos) == 1 and "disco" in monitor.avisos[0]
    monkeypatch.setattr(monitor, "disco_livre_gb", lambda: 80.0)
    monitor.ciclo(estado)
    assert len(monitor.avisos) == 2 and "normal" in monitor.avisos[1]


def test_memoria_so_avisa_se_continuar_baixa(monitor, monkeypatch):
    estado = {}
    monkeypatch.setattr(monitor, "memoria_livre_mb", lambda: 200)
    monitor.ciclo(estado)
    monitor.ciclo(estado)
    assert monitor.avisos == []  # um pico não é problema
    monitor.ciclo(estado)
    monitor.ciclo(estado)
    assert len(monitor.avisos) == 1 and "memória" in monitor.avisos[0]


@pytest.mark.skipif(sys.platform != "win32", reason="o monitor só roda no Windows do servidor")
def test_le_disco_e_memoria_desta_maquina(monitor_real):
    assert monitor_real.disco_livre_gb() > 0
    assert monitor_real.memoria_livre_mb() > 0
