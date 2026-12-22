"""O monitor também vigia o HTTPS do celular da diretoria (scripts/servidor/monitor.py)."""
import importlib.util
from datetime import datetime
from pathlib import Path

import pytest

_ARQUIVO = Path(__file__).resolve().parents[2] / "scripts" / "servidor" / "monitor.py"


@pytest.fixture
def monitor(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("monitor_hmpcf", _ARQUIVO)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    cert = tmp_path / "hmpcf.crt"
    cert.write_text("x")
    m.CERT_TLS = cert
    m.avisos = []
    monkeypatch.setattr(m, "enviar", lambda texto: m.avisos.append(texto) or True)
    monkeypatch.setattr(m, "sistema_no_ar", lambda: True)
    monkeypatch.setattr(m, "banco_no_ar", lambda: True)
    monkeypatch.setattr(m, "problema_backup", lambda agora: "")
    monkeypatch.setattr(m, "HORA_RESUMO", (24, 0))  # sem o "bom dia" nestes testes
    return m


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
