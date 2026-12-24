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


def test_backup_que_falhou_tenta_mais_duas_vezes(agendador, monkeypatch):
    monkeypatch.setattr(agendador.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1))
    relogio = {"agora": datetime(2026, 1, 10, 23, 0)}

    class Relogio(datetime):
        @classmethod
        def now(cls, tz=None):
            return relogio["agora"]

    monkeypatch.setattr(agendador, "datetime", Relogio)
    rodadas = []
    for minuto in range(60):
        relogio["agora"] = datetime(2026, 1, 10, 23, minuto)
        if agendador.na_hora_do_backup(relogio["agora"]):
            agendador.rodar_backup("teste")
            rodadas.append(minuto)
    assert rodadas == [0, 10, 20]
    assert agendador.na_hora_do_backup(datetime(2026, 1, 11, 23, 0))


def test_backup_que_deu_certo_nao_repete(agendador, monkeypatch):
    _rodar_as(agendador, monkeypatch, 23)
    assert not agendador.na_hora_do_backup(datetime(2026, 1, 10, 23, 59))
