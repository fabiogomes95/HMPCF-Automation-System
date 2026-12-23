"""O Firebird aceita no máximo 1.500 itens num IN (...): consulta grande vai em blocos."""
import re

from bpa_gerador import _buscar_dados_pacientes


class _Cursor:
    def __init__(self, con):
        self.con = con

    def execute(self, sql, params):
        for lista in re.findall(r"IN \(([?,]+)\)", sql):
            assert lista.count("?") <= 1500, "o Firebird recusaria"
        self.con.pedidos.append(list(params))

    def fetchall(self):
        return []


class _Con:
    def __init__(self):
        self.pedidos = []

    def cursor(self):
        return _Cursor(self)


def test_mais_de_1500_pacientes_vao_em_blocos():
    con = _Con()
    cpfs = [f"{i:011d}" for i in range(3200)]
    assert _buscar_dados_pacientes(con, [], cpfs) == {}
    pedidos = [p for bloco in con.pedidos for p in bloco]
    assert sorted(pedidos) == cpfs and len(con.pedidos) == 3


def test_poucos_pacientes_continuam_numa_consulta_so():
    con = _Con()
    _buscar_dados_pacientes(con, ["1" * 15], ["2" * 11], ["ID:7"])
    assert len(con.pedidos) == 1 and len(con.pedidos[0]) == 3
