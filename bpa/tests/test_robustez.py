"""Falhas no meio do caminho: lote editado à mão, queda de energia, data que não
existe, banco que cai durante a migração."""
import threading
from pathlib import Path

import pytest

import bpa_gerador as bpa
from bpa_local.cache import CacheFirebird
from bpa_local.services import backup_lotes, digitacao, migracao, producao

CAB = "PROFISSIONAL: DR MEDICO | CNS: 111111111111111 | DATA: 05/09/2026\n"
LOTE = "05-09-2026.txt"


@pytest.fixture
def pasta(monkeypatch, tmp_path):
    monkeypatch.setattr(bpa, "BPA_LOTES_DIR", str(tmp_path))
    return tmp_path


# ── Lotes ────────────────────────────────────────────────────────────────────
def test_lote_sem_quebra_no_fim_nao_gruda_o_cpf(pasta):
    (pasta / LOTE).write_text(CAB + "12345678909", encoding="utf-8")
    bpa.adicionar_documento_lote(LOTE, "98765432100")
    bpa.criar_cabecalho_lote(LOTE, "outro", "05/09/2026")
    grupos = bpa.ler_arquivo_lote(str(pasta / LOTE))
    assert grupos[0]["documentos"] == ["12345678909", "98765432100"] and len(grupos) == 2


def test_paciente_sem_profissional_no_lote_e_recusado(pasta):
    r = digitacao.gravar({"arquivo": LOTE, "cpf": "12345678909"})
    assert not r["ok"] and "profissional" in r["erro"]
    assert not (pasta / LOTE).exists()


@pytest.mark.parametrize("codificacao", ["utf-8-sig", "cp1252"])
def test_lote_salvo_no_bloco_de_notas(pasta, codificacao):
    (pasta / LOTE).write_bytes("PROFISSIONAL: JOSÉ | DATA: 05/09/2026\r\n12345678909\r\n".encode(codificacao))
    grupo = bpa.ler_arquivo_lote(str(pasta / LOTE))[0]
    assert (grupo["medico_raw"], grupo["documentos"]) == ("JOSÉ", ["12345678909"])
    bpa.adicionar_documento_lote(LOTE, "98765432100")
    assert digitacao.desfazer_ultimo({"arquivo": LOTE, "cpf": "98765432100"})["ok"]
    assert bpa.ler_arquivo_lote(str(pasta / LOTE))[0]["documentos"] == ["12345678909"]


def test_falha_ao_regravar_mantem_o_lote_antigo(pasta, monkeypatch):
    (pasta / LOTE).write_text(CAB + "12345678909\n", encoding="utf-8")
    monkeypatch.setattr(bpa.time, "sleep", lambda s: None)

    def travado(*a):
        raise PermissionError

    monkeypatch.setattr(bpa.os, "replace", travado)
    r = digitacao.desfazer_ultimo({"arquivo": LOTE, "cpf": "12345678909"})
    assert not r["ok"] and "aberto" in r["erro"]
    assert "12345678909" in (pasta / LOTE).read_text(encoding="utf-8")
    assert [p.name for p in pasta.iterdir()] == [LOTE]


def test_gravacoes_ao_mesmo_tempo_nao_se_perdem(pasta):
    bpa.criar_cabecalho_lote(LOTE, "dr", "05/09/2026")
    docs = [f"{n:011d}" for n in range(1, 41)]
    linhas = [threading.Thread(target=bpa.adicionar_documento_lote, args=(LOTE, d)) for d in docs]
    [t.start() for t in linhas]
    [t.join() for t in linhas]
    assert sorted(bpa.ler_arquivo_lote(str(pasta / LOTE))[0]["documentos"]) == docs


@pytest.mark.parametrize("data", ["99/99/9999", "31/02/2026", "05/09/0026", "05-09-2026"])
def test_data_que_nao_existe_nao_cria_lote(pasta, data):
    assert not digitacao.cabecalho({"medico": "DR", "data": data})["ok"]
    assert not digitacao.enfermeiros_dividir({"data": data, "enfermeiros": [{"cns": "1", "nome": "A"}]})["ok"]
    assert list(pasta.iterdir()) == []


def test_arquivo_com_data_impossivel_nao_derruba_a_lista(pasta):
    (pasta / LOTE).write_text(CAB + "1\n", encoding="utf-8")
    (pasta / "99-99-9999.txt").write_text(CAB, encoding="utf-8")
    assert [c.name for c in bpa.listar_arquivos_lote_dia()] == [LOTE]


def test_backup_do_lote_sem_nul(pasta, monkeypatch):
    (pasta / LOTE).write_bytes(CAB.encode() + b"12345678909\n\x00\x00")
    enviados = []

    class Con:
        def cursor(self): return self
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def execute(self, sql, p): enviados.append(p[2])
        def commit(self): pass
        def close(self): pass

    monkeypatch.setattr(backup_lotes, "_conectar", Con)
    monkeypatch.setattr(backup_lotes, "ARQUIVO_ESTADO", pasta / "estado.json")
    monkeypatch.setattr(backup_lotes, "_estado", {"enviados": {}})
    backup_lotes.sincronizar()
    assert enviados == [CAB + "12345678909\n"]
    assert bpa.ler_arquivo_lote(str(pasta / LOTE))[0]["documentos"] == ["12345678909"]


# ── Migração ─────────────────────────────────────────────────────────────────
class _Banco:
    """PostgreSQL ou Firebird de mentira; falha no commit ou na consulta pedida."""

    def __init__(self, linhas=(), falha_em="", falha_commit=False):
        self.linhas, self.falha_em, self.falha_commit = list(linhas), falha_em, falha_commit
        self.fechado, self.gravados, self._sql = False, [], ""

    def cursor(self): return self
    def close(self): self.fechado = True
    def fetchone(self): return (10,)
    def fetchall(self): return self.linhas if "FROM CADCNS" not in self._sql else []

    def execute(self, sql, params=None):
        self._sql = sql
        if self.falha_em and self.falha_em in sql:
            raise RuntimeError("caiu")
        if sql.startswith("INSERT"):
            self.gravados.append(params)

    def commit(self):
        if self.falha_commit:
            raise RuntimeError("caiu")


def _paciente(nome):
    return ("", "12345678909", nome, "19900101", "F", "03", "", "RUA A", "1", "CENTRO", "59575000",
            "240360", "010", "84", "999999999")


def _migrar(monkeypatch, tmp_path, fb, nome="ANA"):
    pg = _Banco([_paciente(nome)])
    monkeypatch.setattr(migracao.postgres, "conectar", lambda: pg)
    monkeypatch.setattr(bpa, "conectar", lambda: fb)
    monkeypatch.setattr(migracao.cache, "carregar_pacientes", lambda: None)
    monkeypatch.setattr(migracao, "BASE", tmp_path)
    eventos = list(migracao.migrar("SELECT"))
    assert pg.fechado and fb.fechado
    return eventos[-1]


@pytest.mark.parametrize("fb", [_Banco(falha_em="MAX(ID"), _Banco(falha_em="FROM CADCNS"), _Banco(falha_commit=True)])
def test_firebird_que_cai_vira_erro_e_nao_concluido(monkeypatch, tmp_path, fb):
    assert _migrar(monkeypatch, tmp_path, fb)["tipo"] == "erro"


def test_nome_com_caractere_fora_do_firebird(monkeypatch, tmp_path):
    fb = _Banco()
    fim = _migrar(monkeypatch, tmp_path, fb, nome="Jose\u0301 D\u2019Ávila 🙂")
    assert (fim["tipo"], fim["inseridos"], fim["erros"]) == ("fim", 1, 0)
    gravado = fb.gravados[0][3]
    assert gravado == "JOSÉ D’ÁVILA ?"
    # lido de volta, compara igual: não "atualiza" o mesmo paciente todo dia
    assert migracao._texto(gravado, 30) == gravado


# ── Produção e cache ─────────────────────────────────────────────────────────
def test_reenvio_um_de_cada_vez(monkeypatch):
    dentro, maximo = [], []

    def falso(d):
        dentro.append(1)
        maximo.append(len(dentro))
        threading.Event().wait(0.02)
        dentro.pop()
        return {"ok": True}

    monkeypatch.setattr(producao, "_reenviar", falso)
    linhas = [threading.Thread(target=producao.reenviar_faltantes, args=({},)) for _ in range(4)]
    [t.start() for t in linhas]
    [t.join() for t in linhas]
    assert maximo == [1, 1, 1, 1]


def test_so_os_profissionais_falharam_tenta_de_novo(monkeypatch):
    def cai():
        raise RuntimeError("Firebird subindo")

    monkeypatch.setattr(bpa, "carregar_pacientes_cadcns", lambda limite=None: [])
    monkeypatch.setattr(bpa, "carregar_profissionais_cadmed", cai)
    chamadas = []
    c = CacheFirebird()
    monkeypatch.setattr(c, "_tentar_de_novo_em_segundo_plano", lambda: chamadas.append(1))
    c.recarregar_tudo()
    assert chamadas == [1]


def test_nome_estranho_nao_derruba_a_geracao(tmp_path):
    caminho = bpa.gerar_arquivo(["ANA D’ÁVILA"], "CAB", "202609", pasta=str(tmp_path))
    assert Path(caminho).read_bytes() == "CAB\r\nANA D?ÁVILA\r\n".encode("latin-1")
