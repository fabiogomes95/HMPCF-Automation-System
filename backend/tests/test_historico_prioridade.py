"""Histórico: quando o paciente está no sistema e na planilha, o sistema manda."""
from datetime import date, time

from app.services.entradas_service import _agrupar


def _linha(fonte, hora, nome, cns=None, nascimento=None):
    return {"data": date(2026, 3, 10), "hora": hora, "nome": nome, "cpf": "90000000001", "cns": cns,
            "nascimento": nascimento, "fonte": fonte, "origem": "Sistema" if fonte == "sistema" else "plan · aba · linha 2",
            "pelo_nome": False, "chave_sem_cpf": ("N", nome, nascimento),
            "paciente_id": 1 if fonte == "sistema" else None}


def test_hora_nome_e_cadastro_vem_do_sistema():
    [pessoa] = _agrupar([
        _linha("planilha", time(8, 0), "JOAO EXEMPLO", cns="700000000000001", nascimento=date(1990, 1, 2)),
        _linha("planilha", time(8, 0), "JOAO EXEMPLO", cns="700000000000001", nascimento=date(1990, 1, 2)),
        _linha("sistema", time(8, 40), "JOÃO EXEMPLO", cns="700000000000002", nascimento=date(1990, 2, 1)),
    ])
    assert (pessoa["nome"], pessoa["cns"], pessoa["nascimento"]) == ("JOÃO EXEMPLO", "700000000000002", "1990-02-01")
    assert pessoa["outros_nomes"] == ["JOAO EXEMPLO"]
    junta = next(e for e in pessoa["entradas"] if "sistema" in e["fontes"])
    assert junta["hora"] == "08:40"


def test_planilha_preenche_o_que_o_sistema_nao_tem():
    [pessoa] = _agrupar([
        _linha("planilha", time(8, 0), "ANA MODELO", nascimento=date(1980, 5, 5)),
        _linha("sistema", time(8, 5), "ANA MODELO"),
    ])
    assert pessoa["nascimento"] == "1980-05-05" and pessoa["total"] == 1
