"""O backup das 23h roda mesmo que já tenha havido outro mais cedo no dia
(scripts/servidor/agendador_backup.py)."""
import importlib.util
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

ARQUIVO = Path(__file__).resolve().parents[2] / "scripts" / "servidor" / "agendador_backup.py"


@pytest.fixture
def agendador(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("agendador_backup", ARQUIVO)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "PASTA", tmp_path)
    monkeypatch.setattr(m, "ESTADO", tmp_path / "agendador_backup.json")
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0))
    return m


def _rodar_as(m, monkeypatch, hora):
    class Relogio(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 1, 10, hora, 0)

    monkeypatch.setattr(m, "datetime", Relogio)
    m.rodar_backup("teste")


def test_backup_antes_das_23h_nao_cancela_o_da_noite(agendador, monkeypatch):
    _rodar_as(agendador, monkeypatch, 15)
    assert agendador.ultimo_dia_feito() != "2026-01-10"


def test_backup_das_23h_conta_uma_vez_no_dia(agendador, monkeypatch):
    _rodar_as(agendador, monkeypatch, 23)
    assert agendador.ultimo_dia_feito() == "2026-01-10"
