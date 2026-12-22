"""Rotas novas do BPA local (usadas pela aba BPA do sistema) e a migração
automática do dia. Firebird e PostgreSQL simulados."""
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import bpa_gerador as bpa
from bpa_local import config
from bpa_local.cache import cache
from bpa_local.services import migracao, migracao_auto


@pytest.fixture
def cliente(monkeypatch, tmp_path):
    monkeypatch.setattr(bpa, "BPA_LOTES_DIR", str(tmp_path))
    monkeypatch.setattr(bpa, "carregar_pacientes_cadcns", lambda limite=None: [
        {"sus": "700000000000001", "nome": "MARIA DA SILVA", "dtnasc": "15/01/1990", "cpf": "12345678909"},
        {"sus": "", "nome": "JOSE SANTOS", "dtnasc": "01/02/1980", "cpf": "98765432100"},
    ])
    monkeypatch.setattr(bpa, "carregar_profissionais_cadmed", lambda: [
        {"cns": "111111111111111", "nome": "DR MEDICO", "categoria": "medico", "cbo": "225125"},
        {"cns": "222222222222222", "nome": "ENF A", "categoria": "enfermeiro", "cbo": "223505"},
    ])
    monkeypatch.setattr(migracao_auto, "ARQUIVO", tmp_path / "migracao_auto.json")
    monkeypatch.setattr(migracao_auto, "_estado", {"situacao": "nunca"})
    from bpa_local.main import app
    with TestClient(app, base_url=f"http://127.0.0.1:{config.PORTA}") as c:
        yield c


def test_lote_com_nomes_e_categorias(cliente):
    Path(bpa.BPA_LOTES_DIR, "05-09-2026.txt").write_text(
        "PROFISSIONAL: DR MEDICO | CNS: 111111111111111 | DATA: 05/09/2026\n12345678909\n00000000191\n"
        "PROFISSIONAL: ENF A | CNS: 222222222222222 | DATA: 05/09/2026\n98765432100\n",
        encoding="utf-8",
    )
    r = cliente.get("/api/lote", params={"arquivo": "05-09-2026.txt"}).json()
    assert r["ok"]
    assert [b["categoria"] for b in r["blocos"]] == ["medico", "enfermeiro"]
    assert r["blocos"][0]["pacientes"] == [
        {"doc": "12345678909", "nome": "MARIA DA SILVA"},
        {"doc": "00000000191", "nome": ""},          # não está no Firebird: sem nome
    ]
    assert cliente.get("/api/lote", params={"arquivo": "01-01-2020.txt"}).json()["ok"] is False


def test_profissionais_e_status(cliente):
    assert [p["categoria"] for p in cliente.get("/api/profissionais").json()] == ["medico", "enfermeiro"]
    st = cliente.get("/api/status").json()
    assert st["ok"] and st["pacientes"] == 2 and st["migracao_auto"]["situacao"] == "nunca"


# ── Migração automática ──────────────────────────────────────────────────────
def _estado(**kw):
    migracao_auto._estado.clear()
    migracao_auto._estado.update(kw)


def test_precisa_rodar(cliente):
    agora = datetime(2026, 9, 24, 8, 0)
    _estado(situacao="nunca")
    assert migracao_auto.precisa_rodar(agora)
    _estado(situacao="ok", data="2026-09-24")
    assert not migracao_auto.precisa_rodar(agora)                 # já rodou hoje
    _estado(situacao="ok", data="2026-09-23")
    assert migracao_auto.precisa_rodar(agora)                     # virou o dia
    _estado(situacao="rodando", data="2026-09-24")
    assert not migracao_auto.precisa_rodar(agora)
    _estado(situacao="erro", data="2026-09-24", fim=(agora - timedelta(minutes=3)).isoformat())
    assert not migracao_auto.precisa_rodar(agora)                 # erro recente: espera
    _estado(situacao="erro", data="2026-09-24", fim=(agora - timedelta(minutes=30)).isoformat())
    assert migracao_auto.precisa_rodar(agora)


def test_rodar_grava_resultado(cliente, monkeypatch):
    consultas = []

    def falso_migrar(query):
        consultas.append(query)
        yield {"tipo": "log", "msg": "x", "total": 120}
        yield {"tipo": "progresso", "i": 50, "total": 120, "msg": ""}
        yield {"tipo": "fim", "inseridos": 7, "duplicatas": 113, "erros": 0, "cpf_invalidos": 0}

    monkeypatch.setattr(migracao, "migrar", falso_migrar)
    _estado(situacao="rodando")
    migracao_auto._rodar()
    e = migracao_auto.estado()
    assert e["situacao"] == "ok" and e["inseridos"] == 7 and e["duplicatas"] == 113 and e["total"] == 120
    assert "INNER JOIN recepcao_atendimentos" in consultas[0]
    assert migracao_auto.ARQUIVO.exists()                         # sobrevive a reinício do BPA
    assert not migracao.TRAVA.locked()


def test_rodar_com_erro(cliente, monkeypatch):
    monkeypatch.setattr(migracao, "migrar", lambda q: iter([{"tipo": "erro", "msg": "PostgreSQL indisponível: x"}]))
    _estado(situacao="rodando")
    migracao_auto._rodar()
    e = migracao_auto.estado()
    assert e["situacao"] == "erro" and "PostgreSQL" in e["erro"]


def test_migrar_agora(cliente, monkeypatch):
    # Botão da aba BPA: roda na hora mesmo já tendo rodado hoje (folha A4 lançada agora).
    disparos = []
    monkeypatch.setattr(migracao_auto, "_disparar", lambda agora: disparos.append(agora) or True)
    _estado(situacao="ok", data=datetime.now().date().isoformat())
    assert cliente.post("/api/migracao/agora").json()["ok"] and len(disparos) == 1
    _estado(situacao="rodando")
    assert cliente.post("/api/migracao/agora").json()["ok"] and len(disparos) == 1   # não dispara 2x


def test_migrar_agora_com_manual_rodando(cliente):
    _estado(situacao="ok")
    migracao.TRAVA.acquire()
    try:
        r = cliente.post("/api/migracao/agora").json()
        assert r["ok"] is False and "manual" in r["erro"]
    finally:
        migracao.TRAVA.release()


def test_sem_cpf_com_espaco_duplo_e_nome_longo_nao_duplica():
    # Postgres: espaço duplo + mais de 30 letras. Firebird guarda os 30 primeiros
    # caracteres do jeito que vieram (_texto). As duas chaves têm que bater.
    for nome in ("JOAQUIM JULIAO  CAVALCANTE NETO", "MARIA DAS GRACAS   QUINO   NDINIZ"):
        gravado = migracao._texto(nome, 30)
        assert migracao.chave_nome_nasc(nome, "19410207") == migracao.chave_nome_nasc(gravado, "19410207")
    assert migracao.chave_nome_nasc(" maria  da silva ", "1990-01-15") == ("MARIA DA SILVA", "19900115")


def test_corte_terminando_em_espaco_nao_atualiza_todo_dia():
    # Casos reais: corte em 30/5 letras parava num espaço ("...DE ", "82 - ").
    # O Firebird devolve sem o espaço; a comparação tem que dar igual.
    pg = ("FULANO BELTRANO CICRANO TESTE DE MELO", "M", "03", "MARIA DE TESTE DA SILVA SAURO DE MELO",
          "RUA DOS TESTES DA SILVA SAURO JUNIOR", "12 - 09", "CENTRO", "59575000", "240360", "010", "84", "999999999")
    gravado = migracao._dados_atualizaveis(*pg)
    lido_do_firebird = tuple(migracao._texto(v) for v in gravado)
    assert migracao._dados_atualizaveis(*pg) == lido_do_firebird
    assert migracao._texto("FULANO BELTRANO CICRANO TESTE DE MELO", 30) == "FULANO BELTRANO CICRANO TESTE"


def test_paciente_que_ganhou_cpf_completa_o_cadastro_sem_cpf(monkeypatch, tmp_path):
    """Estava no Firebird sem CPF (ID 50); na recepção ganhou CPF. A migração
    tem que completar o ID 50 -- antes criava um 2º cadastro (com CPF)."""
    executados = []
    cadcns = [  # NUM_CPF, NOME, DTNASC, SEXO, RACA, MAE, LOG, NUM, BAIRRO, CEP, IBGE, NAC, DDD, TEL, ID
        ("", "JOANA SEM CPF", "19900101", "F", "03", "", "RUA A", "1", "CENTRO", "59575000", "240360", "010", "84", "999999999", 50),
    ]

    class FbCur:
        def execute(self, sql, params=None):
            executados.append((sql, params))
            self._sql = sql
        def fetchone(self): return (50,)
        def fetchall(self): return cadcns if "FROM CADCNS" in self._sql else []

    class Fb:
        def cursor(self): return FbCur()
        def commit(self): pass
        def close(self): pass

    pg_rows = [  # cns, cpf, nome, dtnasc, sexo, raca, mae, log, num, bairro, cep, ibge, nac, ddd, tel
        ("", "12345678909", "JOANA SEM CPF", "19900101", "F", "03", "", "RUA A", "1", "CENTRO", "59575000", "240360", "010", "84", "999999999"),
    ]

    class PgCur:
        def execute(self, sql, params=None): pass
        def fetchall(self): return pg_rows

    class Pg:
        def cursor(self): return PgCur()
        def close(self): pass

    monkeypatch.setattr(migracao.postgres, "conectar", lambda: Pg())
    monkeypatch.setattr(bpa, "conectar", lambda: Fb())
    monkeypatch.setattr(migracao.cache, "carregar_pacientes", lambda: None)
    monkeypatch.setattr(migracao, "BASE", tmp_path)

    fim = list(migracao.migrar("SELECT ..."))[-1]
    assert fim["tipo"] == "fim", fim
    assert fim["inseridos"] == 0 and fim["atualizados"] == 1
    assert not any(sql.startswith("INSERT") for sql, _ in executados)
    sql, params = next((s, p) for s, p in executados if s.startswith("UPDATE"))
    assert "WHERE ID_CADCNS = ?" in sql and params[0] == "12345678909" and params[-1] == 50


def test_unificar_planejamento():
    from bpa_local.services import unificar

    def cad(id_, cpf, nome, nasc="19900101", tel=""):
        return {"ID_CADCNS": id_, "NUM_CPF": cpf, "NOME": nome, "DTNASC": nasc, "TEL_PCNTE": tel,
                **{c: "" for c in unificar.COLUNAS if c not in ("NOME", "TEL_PCNTE")}}

    linhas = [
        cad(10, "", "ANA SEM E COM"), cad(90, "12345678909", "ANA SEM E COM", tel="999999999"),  # unifica
        cad(11, "", "BIA PRESA"), cad(91, "98765432100", "BIA PRESA"),                         # 91 em lote
        cad(12, "11111111111", "CARLA DOIS CPFS"), cad(92, "22222222222", "CARLA DOIS CPFS"),  # à mão
        cad(13, "", "DORA SO SEM"), cad(14, "33333333333", "EVA SO COM"),                      # nada
    ]
    acoes, avisos, difs = unificar.planejar(linhas, usados={91})
    assert [(a["fica"], a["sai"], a["cpf"], a["dados"]["TEL_PCNTE"]) for a in acoes] == \
        [(10, [90], "12345678909", "999999999")]
    assert len(avisos) == 1 and "BIA PRESA" in avisos[0]
    assert [d["nome"] for d in difs] == ["CARLA DOIS CPFS"]

    # CPFs diferentes: vale o que o servidor tem hoje; o outro sai
    acoes, _, difs = unificar.planejar(linhas, usados=set(), no_servidor={"22222222222"})
    carla = next(a for a in acoes if a["nome"] == "CARLA DOIS CPFS")
    assert (carla["fica"], carla["sai"], carla["dados"]) == (92, [12], None) and difs == []

    # mesmo nome + mãe, nascimento diferente: sai o sem CPF se ele não existe mais no servidor
    sem = cad(20, "", "PACIENTE TESTE NASC", nasc="19820402") | {"MAEPCN": "MAE DE TESTE"}
    com = cad(21, "52998224725", "PACIENTE TESTE NASC", nasc="19820404") | {"MAEPCN": "MAE DE TESTE"}
    pares = unificar.candidatos_nasc_errado([sem, com, cad(22, "", "OUTRO")])
    assert pares == [(sem, com)]
    acoes, avisos = unificar.planejar_nasc_errado(pares, set(), existe=lambda s: False)
    assert [(a["fica"], a["sai"]) for a in acoes] == [(21, [20])]
    acoes, avisos = unificar.planejar_nasc_errado(pares, set(), existe=lambda s: True)
    assert acoes == [] and "conferir à mão" in avisos[0]


def test_rota_unificar_so_mostra(cliente, monkeypatch):
    from bpa_local.services import unificar
    chamadas = []
    monkeypatch.setattr(unificar, "executar", lambda aplicar=False: chamadas.append(aplicar) or {"ok": True})
    assert cliente.post("/api/unificar", json={}).json() == {"ok": True}
    cliente.post("/api/unificar", json={"aplicar": True})
    assert chamadas == [False, True]


def test_manual_e_automatica_nunca_juntas(cliente, monkeypatch):
    monkeypatch.setenv("BPA_MIGRACAO_AUTO", "1")
    migracao.TRAVA.acquire()
    try:
        # automática não dispara enquanto a manual roda...
        assert migracao_auto.executar_se_preciso() is False
        # ...e a manual recusa se a automática estiver rodando
        eventos = list(migracao.stream("202609"))
        assert "migração em andamento" in eventos[0]
    finally:
        migracao.TRAVA.release()


def test_desfazer_so_o_ultimo(cliente):
    arq = Path(bpa.BPA_LOTES_DIR, "06-09-2026.txt")
    arq.write_text("PROFISSIONAL: DR MEDICO | CNS: 111111111111111 | DATA: 06/09/2026\n"
                   "12345678909\n98765432100\n", encoding="utf-8")
    # não é o último: recusa e não mexe no arquivo
    r = cliente.post("/api/desfazer", json={"arquivo": "06-09-2026.txt", "cpf": "12345678909"}).json()
    assert r["ok"] is False
    assert arq.read_text(encoding="utf-8").count("12345678909") == 1
    # o último sai
    assert cliente.post("/api/desfazer", json={"arquivo": "06-09-2026.txt", "cpf": "987.654.321-00"}).json() == {"ok": True}
    assert arq.read_text(encoding="utf-8").endswith("12345678909\n")
    # depois de um cabeçalho novo (outro médico), o último registro não é paciente: recusa
    cliente.post("/api/cabecalho", json={"medico": "OUTRO", "cns": "", "data": "06/09/2026"})
    r = cliente.post("/api/desfazer", json={"arquivo": "06-09-2026.txt", "cpf": "12345678909"}).json()
    assert r["ok"] is False and "12345678909" in arq.read_text(encoding="utf-8")


def test_gerar_com_arquivo_aberto_da_mensagem_clara(cliente, monkeypatch):
    # Simula o Windows recusando sobrescrever (arquivo aberto no BPA Magnético etc.)
    Path(bpa.BPA_LOTES_DIR, "07-09-2026.txt").write_text(
        "PROFISSIONAL: DR MEDICO | CNS: 111111111111111 | DATA: 07/09/2026\n12345678909\n", encoding="utf-8")

    class Con:
        def close(self): pass
    monkeypatch.setattr(bpa, "conectar", lambda: Con())
    monkeypatch.setattr(bpa, "detectar_categoria", lambda con, cns: ("medico", True))
    monkeypatch.setattr(bpa, "buscar_pacientes", lambda con, docs: ([{"cpf": d} for d in docs], [], []))
    monkeypatch.setattr(bpa, "contar_producao_real", lambda *a, **k: 0)
    monkeypatch.setattr(bpa, "montar_linhas", lambda *a: (["X" * 350], 1))
    monkeypatch.setattr(bpa, "montar_cabecalho", lambda *a: "C" * 130)
    import builtins
    abrir_original = builtins.open

    def abrir(caminho, modo="r", *a, **k):
        if "BPA_MEDICOS_" in str(caminho) and "w" in modo:
            raise PermissionError(13, "Permission denied")
        return abrir_original(caminho, modo, *a, **k)
    monkeypatch.setattr(builtins, "open", abrir)

    r = cliente.post("/api/gerar", json={"arquivo": "07-09-2026.txt", "categoria": "medico"}).json()
    assert r["ok"] is False
    assert "BPA_MEDICOS_07092026.txt" in r["erro"] and "aberto em outro programa" in r["erro"]


def test_gerar_arquivo_com_paciente_sem_documento(cliente, monkeypatch):
    """Ponta a ponta com a geração REAL (só o Firebird simulado): paciente com
    CPF sai com 'n'; paciente digitado pelo cadastro sem CPF/SUS sai em branco e com 's'."""
    Path(bpa.BPA_LOTES_DIR, "10-09-2026.txt").write_text(
        "PROFISSIONAL: DR MEDICO | CNS: 111111111111111 | DATA: 10/09/2026\n12345678909\nID:777\n", encoding="utf-8")
    cadcns = [
        ("", "TESTE COM CPF", "19900101", "F", "240360", "03", "", "010", "081", "59575000",
         "RUA A", "1", "", "CENTRO", "84", "999999999", "", "12345678909", 776),
        ("", "TESTE SEM DOCUMENTO", "19850505", "M", "240360", "03", "", "010", "081", "59575000",
         "RUA B", "2", "", "CENTRO", "84", "988888888", "", "", 777),
    ]

    class Cur:
        def execute(self, sql, params=None):
            self._r = cadcns if "FROM CADCNS" in sql else []

        def fetchall(self):
            return self._r

    class Con:
        def cursor(self): return Cur()
        def close(self): pass

    monkeypatch.setattr(bpa, "conectar", lambda: Con())
    monkeypatch.setattr(bpa, "detectar_categoria", lambda con, cns: ("medico", True))
    monkeypatch.setattr(bpa, "contar_producao_real", lambda *a, **k: 0)

    r = cliente.post("/api/gerar", json={"arquivo": "10-09-2026.txt", "categoria": "medico"}).json()
    assert r["ok"], r
    assert r["arquivos"]["medico"]["registros"] == 2
    linhas = Path(r["arquivos"]["medico"]["caminho"]).read_bytes().decode("latin-1").split("\r\n")
    com_cpf, sem_doc = linhas[1], linhas[2]
    assert com_cpf.endswith("12345678909nn")                   # CPF, rua "n", possui "n"
    assert sem_doc.endswith(" " * 11 + "ns")                    # CPF em branco, rua "n", sem documento "s"
    assert "TESTE SEM DOCUMENTO" in sem_doc
    # prd-cnspac: logo depois de ident(2)+cnes(7)+cmp(6)+cnsmed(15)+cbo(6)+dtaten(8)+flh(3)+seq(2)+pa(10)
    assert sem_doc[59:74] == " " * 15                           # sem CNS


def test_busca_sem_doc_lista_quem_nao_tem_cpf(cliente, monkeypatch):
    monkeypatch.setattr(cache, "pacientes", [
        {"sus": "", "nome": "ZULMIRA SEM", "dtnasc": "", "cpf": "", "id": 2},
        {"sus": "", "nome": "MARIA COM", "dtnasc": "", "cpf": "12345678909", "id": 3},
        {"sus": "", "nome": "ANA SEM", "dtnasc": "", "cpf": "", "id": 1},
    ])
    for termo in ("sem doc", "SEM DOC", "semdoc", "Sem  Documento", "sem cpf"):
        r = cliente.get("/api/buscar", params={"q": termo, "incluir_sus": "0"}).json()
        assert [p["nome"] for p in r] == ["ANA SEM", "ZULMIRA SEM"], termo   # só sem CPF, por nome
    # busca normal não muda
    assert [p["nome"] for p in cliente.get("/api/buscar", params={"q": "MARIA"}).json()] == ["MARIA COM"]


# ── Quem pode chamar o BPA local ─────────────────────────────────────────────
def test_pagina_de_outro_site_sem_origin_e_recusada(cliente, monkeypatch):
    """<img src="http://localhost:8503/api/migracao/stream"> num site qualquer:
    sem Origin, mas o navegador manda Sec-Fetch-Site: cross-site."""
    chamou = []
    monkeypatch.setattr(migracao, "stream", lambda mes: chamou.append(mes) or iter(["x"]))
    for site in ("cross-site", "same-site"):
        r = cliente.get("/api/migracao/stream", params={"mes": "2026-09"}, headers={"Sec-Fetch-Site": site})
        assert r.status_code == 403
    assert chamou == []


def test_origem_desconhecida_continua_recusada(cliente):
    r = cliente.get("/api/status", headers={"Origin": "http://site-qualquer.com"})
    assert r.status_code == 403


def test_quem_deve_entrar_continua_entrando(cliente):
    from bpa_local import config

    sistema = sorted(config.ORIGENS_SISTEMA)[0]
    assert cliente.get("/api/status", headers={"Origin": sistema, "Sec-Fetch-Site": "cross-site"}).status_code == 200
    assert cliente.get("/api/status", headers={"Sec-Fetch-Site": "same-origin"}).status_code == 200  # tela /ui
    assert cliente.get("/api/status", headers={"Sec-Fetch-Site": "none"}).status_code == 200         # endereço digitado
    assert cliente.get("/api/status").status_code == 200                                              # script local
