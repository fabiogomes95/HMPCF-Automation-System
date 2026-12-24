"""Migração de pacientes PostgreSQL (servidor) → Firebird CADCNS (este notebook),
necessária pro BPA Magnético aceitar a importação. Portado sem mudança do
antigo app Flask."""
import json
import re
import threading
import unicodedata
from datetime import date, datetime
from typing import Iterator

import bpa_gerador as bpa

from bpa_local import postgres
from bpa_local.cache import cache
from bpa_local.config import BASE
from bpa_local.services import limpar


def _win1252(texto: str) -> str:
    """Troca por "?" o que o Firebird (WIN1252) não guarda, como emoji. Vale para
    a gravação e para a comparação: sem isto o paciente era recusado, ou
    "atualizado" de novo a cada migração."""
    return unicodedata.normalize("NFC", texto).encode("cp1252", errors="replace").decode("cp1252")


def _texto(valor, max_len=9999) -> str:
    """Maiúsculo, cortado no tamanho da coluna do Firebird -- e sem espaço no
    fim DEPOIS do corte: "FULANO BELTRANO CICRANO TESTE DE MELO" cortado em 30
    termina em "DE ". Lido de volta do Firebird o espaço some, a comparação com
    o Postgres nunca batia e o mesmo paciente era "atualizado" toda migração."""
    return _win1252(str(valor).strip().upper())[:max_len].rstrip() if valor is not None else ""


def _sexo(valor) -> str:
    s = _texto(valor, 1)
    return s if s in ("M", "F") else "I"


def _dtnasc(valor) -> str | None:
    if not valor:
        return None
    v = re.sub(r"\D", "", str(valor))
    return v if len(v) == 8 else None


def chave_nome_nasc(nome, dtnasc) -> tuple[str, str]:
    """Identidade de paciente SEM CPF: nome (como vai pro Firebird, 30 letras) + nascimento.

    Corta em 30 ANTES de juntar espaços repetidos -- é o que `_texto` grava no
    Firebird. Ao contrário, nome com espaço duplo e mais de 30 letras dava
    chave diferente do lado Postgres ("...NETO") e do Firebird ("...NET"), e o
    paciente era inserido de novo a cada migração."""
    return (re.sub(r"\s+", " ", _win1252(str(nome or "").strip().upper())[:30]).strip(), _dtnasc(dtnasc) or "")


def _carregar_existentes_fb(cur) -> tuple[set, set, dict, dict]:
    """Carrega de uma vez (1 consulta) o que já está no Firebird, pra checar em
    memória em vez de 1 SELECT por paciente (CADCNS não tem índice em NUM_CPF).

    Retorna (cpf_set, nome_nasc, cpf_dados, sem_cpf_ids):
      cpf_set     — CPFs já gravados.
      nome_nasc   — (nome, nascimento) de todos os cadastros: paciente SEM CPF
                    só entra se ninguém com o mesmo nome e nascimento existir.
      cpf_dados   — CPF -> dados atuais no Firebird (mesma ordem/normalização de
                    _DADOS_ATUALIZAVEIS), pra comparar com o Postgres e detectar
                    nome/endereço/telefone etc. que mudaram desde a última migração.
      sem_cpf_ids — (nome, nascimento) -> ID_CADCNS do cadastro SEM CPF (o mais
                    antigo). Quando o paciente ganha CPF na recepção, a migração
                    COMPLETA esse cadastro em vez de criar outro (até 11/11/2026
                    criava: 46 pacientes ficaram em dobro, um sem e um com CPF).

    Desde 24/09/2026 não existe mais "completar CPF" em cadastro antigo só com
    SUS: o Firebird foi migrado de novo só com CPF (ninguém tem SUS lá)."""
    cur.execute(
        "SELECT NUM_CPF, NOME, DTNASC, SEXO, RACA, MAEPCN, LOGPCN, NUMPCN, "
        "BAIRRO_PCNTE, CEPPCN, IBGE, NACIONALIDADE, DDTEL_PCNTE, TEL_PCNTE, ID_CADCNS FROM CADCNS"
    )
    cpf_set: set = set()
    nome_nasc: set = set()
    cpf_dados: dict = {}
    sem_cpf_ids: dict = {}
    for cpf, nome, dtnasc, sexo, raca, mae, log, num, bairro, cep, ibge, nac, ddd, tel, id_cad in cur.fetchall():
        chave = chave_nome_nasc(nome, dtnasc)
        nome_nasc.add(chave)
        cpf = (cpf or "").strip()
        if not cpf and chave[0] and chave[1] and (chave not in sem_cpf_ids or id_cad < sem_cpf_ids[chave]):
            sem_cpf_ids[chave] = id_cad
        if cpf:
            cpf_set.add(cpf)
            cpf_dados[cpf] = (
                _texto(nome, 30), _sexo(sexo), _texto(raca, 2), _texto(mae, 30),
                _texto(log, 30), _texto(num, 5), _texto(bairro, 30),
                (cep or "").strip(), (ibge or "").strip(), _texto(nac, 3),
                (ddd or "").strip(), (tel or "").strip(),
            )
    return cpf_set, nome_nasc, cpf_dados, sem_cpf_ids


def _dados_atualizaveis(nome, sexo, raca, mae, log, num, bairro, cep, ibge, nac, ddd, tel) -> tuple:
    """Monta a tupla no mesmo formato gravado/lido do Firebird, pra comparar
    paciente já existente (por CPF) com o que vem agora do Postgres e saber se
    precisa de UPDATE. DTNASC e CNS ficam de fora de propósito (não é pra
    nascimento "mudar", e CNS nunca é migrado -- ver comentário no INSERT)."""
    return (
        _texto(nome, 30) or "SEM NOME", _sexo(sexo), _texto(raca, 2) or "03",
        _texto(mae, 30), _texto(log, 30) or "PRINCIPAL", _texto(num, 5) or "S/N",
        _texto(bairro, 30) or "CENTRO", limpar(cep)[:8] or "59575000",
        limpar(ibge)[:6] or "240360", _texto(nac, 3) or "010",
        _texto(ddd, 2), _texto(tel, 9),
    )


_COLUNAS = [
    "ID_CADCNS", "CNS", "NUM_CPF", "NOME", "DTNASC", "SEXO", "RACA", "MAEPCN",
    "LOGPCN", "NUMPCN", "BAIRRO_PCNTE", "CEPPCN", "IBGE", "CO_LOGRAD",
    "ETNIA", "NACIONALIDADE", "DDTEL_PCNTE", "TEL_PCNTE",
]
_SQL_INSERT = f"INSERT INTO CADCNS ({', '.join(_COLUNAS)}) VALUES ({', '.join(['?'] * len(_COLUNAS))})"

_COLUNAS_ATUALIZAVEIS = [
    "NOME", "SEXO", "RACA", "MAEPCN", "LOGPCN", "NUMPCN", "BAIRRO_PCNTE",
    "CEPPCN", "IBGE", "NACIONALIDADE", "DDTEL_PCNTE", "TEL_PCNTE",
]
_SQL_UPDATE = f"UPDATE CADCNS SET {', '.join(c + ' = ?' for c in _COLUNAS_ATUALIZAVEIS)} WHERE NUM_CPF = ?"
# Paciente que estava sem CPF e ganhou CPF: completa o mesmo cadastro (mantém o
# ID_CADCNS, que pode estar num lote como "ID:nnn").
_SQL_COMPLETAR_CPF = (
    f"UPDATE CADCNS SET NUM_CPF = ?, {', '.join(c + ' = ?' for c in _COLUNAS_ATUALIZAVEIS)} "
    "WHERE ID_CADCNS = ? AND (NUM_CPF IS NULL OR NUM_CPF = '')"
)


def _campos_alterados(antigo: tuple | None, novo: tuple) -> list[str]:
    """Quais colunas mudaram entre o que estava no Firebird e o que chegou do
    Postgres -- pra dizer exatamente o que foi corrigido em cada atualização."""
    if antigo is None:
        return list(_COLUNAS_ATUALIZAVEIS)
    return [c for c, a, n in zip(_COLUNAS_ATUALIZAVEIS, antigo, novo) if a != n]


def mes_padrao() -> str:
    return date.today().strftime("%Y%m")


# Sentinel pro seletor de competência: migra/corrige TODOS os pacientes já
# atendidos, de qualquer época -- não só o mês escolhido. Usado pela opção
# "Corrigir tudo de uma vez" (pega cadastro antigo com dados corrigidos na
# recepção bem depois da migração original, que o mês sozinho não alcança).
TODOS = "TODOS"


def _query(mes: str) -> str:
    return postgres.query_pacientes_todos() if mes == TODOS else postgres.query_pacientes_mes(mes)


def preview(d: dict) -> dict:
    mes = d.get("mes", mes_padrao())
    try:
        pg = postgres.conectar()
    except Exception as e:
        return {"ok": False, "erro": f"PostgreSQL: {e}"}
    try:
        cur = pg.cursor()
        cur.execute(_query(mes))
        rows = cur.fetchall()
        total = len(rows)

        sem_doc = [r for r in rows if not limpar(r[1])]
        validos = [r for r in rows if bpa.valida_cpf(limpar(r[1]))]
        cpf_invalido = total - len(validos) - len(sem_doc)

        fb = bpa.conectar()
        try:
            cpf_set, nome_nasc, cpf_dados, sem_cpf_ids = _carregar_existentes_fb(fb.cursor())
        finally:
            fb.close()

        novos = ja_existem = novos_sem_doc = atualizar = 0
        for r in sem_doc:
            if chave_nome_nasc(r[2], r[3]) in nome_nasc:
                ja_existem += 1
            elif _dtnasc(r[3]) and str(r[2] or "").strip():
                novos_sem_doc += 1
        for r in validos:
            cpf = limpar(r[1])
            if cpf not in cpf_set and sem_cpf_ids.pop(chave_nome_nasc(r[2], r[3]), None) is not None:
                atualizar += 1  # vai completar o CPF do cadastro que estava sem
                cpf_set.add(cpf)
            elif cpf not in cpf_set:
                novos += 1
                cpf_set.add(cpf)
            elif _dados_atualizaveis(r[2], *r[4:]) != cpf_dados.get(cpf):
                atualizar += 1
            else:
                ja_existem += 1

        return {
            "ok": True, "total": total, "novos": novos + novos_sem_doc, "atualizar": atualizar,
            "ja_existem": ja_existem, "cpf_invalido": cpf_invalido, "sem_documento": novos_sem_doc,
        }
    except Exception as e:
        return {"ok": False, "erro": str(e)}
    finally:
        pg.close()


# Uma migração por vez (manual ou automática): as duas numeram cadastro novo
# com MAX(ID_CADCNS)+1 -- rodando juntas repetiriam o mesmo ID.
TRAVA = threading.Lock()


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def stream(mes: str) -> Iterator[str]:
    """Migração manual de uma competência (ou de TODAS, com mes=TODOS), com
    progresso ao vivo (Server-Sent Events)."""
    if not TRAVA.acquire(blocking=False):
        yield _sse({"tipo": "erro", "msg": "Já existe uma migração em andamento (a automática do dia). Aguarde terminar."})
        return
    try:
        for evento in migrar(_query(mes)):
            yield _sse(evento)
    finally:
        TRAVA.release()


def migrar(query: str) -> Iterator[dict]:
    """Núcleo da migração (manual e automática): gera eventos
    {"tipo": log | progresso | erro | fim, ...}. Quem chama segura a TRAVA.

    Termina sempre com "fim" ou "erro" e fecha as conexões, mesmo se o banco cair
    no meio ou a tela for fechada."""
    conexoes: list = []
    try:
        yield from _migrar(query, conexoes)
    except Exception as e:
        yield {"tipo": "erro", "msg": f"A migração parou no meio: {e}. O que já tinha entrado foi mantido; rode de novo."}
    finally:
        for con in conexoes:
            try:
                con.close()
            except Exception:
                pass  # conexão que já caiu


def _migrar(query: str, conexoes: list) -> Iterator[dict]:
    try:
        pg = postgres.conectar()
        conexoes.append(pg)
    except Exception as e:
        yield {"tipo": "erro", "msg": f"PostgreSQL indisponível: {e}"}
        return

    yield {"tipo": "log", "msg": "Conectado ao PostgreSQL."}

    try:
        cur = pg.cursor()
        cur.execute(query)
        rows = cur.fetchall()
    except Exception as e:
        yield {"tipo": "erro", "msg": f"Consulta falhou: {e}"}
        return

    total = len(rows)
    yield {"tipo": "log", "msg": f"{total} paciente(s) atendido(s) no período.", "total": total}

    if total == 0:
        yield {
            "tipo": "fim", "inseridos": 0, "duplicatas": 0, "atualizados": 0,
            "erros": 0, "cpf_invalidos": 0, "sem_documento": 0,
            "detalhes": {"novos": [], "atualizados": [], "erros": []}, "relatorio": None,
        }
        return

    try:
        fb = bpa.conectar()
        conexoes.append(fb)
        fb_cur = fb.cursor()
    except Exception as e:
        yield {"tipo": "erro", "msg": f"Firebird indisponível: {e}"}
        return

    yield {"tipo": "log", "msg": "Conectado ao Firebird."}

    fb_cur.execute("SELECT MAX(ID_CADCNS) FROM CADCNS")
    max_id = fb_cur.fetchone()[0] or 0

    cpf_set, nome_nasc, cpf_dados, sem_cpf_ids = _carregar_existentes_fb(fb_cur)
    yield {"tipo": "log", "msg": f"{len(cpf_set)} CPF(s) já cadastrados carregados em memória."}

    inseridos = duplicatas = atualizados = erros = cpf_invalidos = sem_documento = 0
    LOTE = 50
    # Quem especificamente entrou/mudou/deu erro -- a tela mostra ao vivo no log
    # (cada linha abaixo também vira um evento "log") e fica salvo em disco no
    # fim, pra não depender de manter a aba aberta pra conferir depois.
    detalhes_novos: list[dict] = []
    detalhes_atualizados: list[dict] = []
    detalhes_erros: list[dict] = []

    for i, row in enumerate(rows, 1):
        cns_r, cpf_r, nome_r, dn_r, sexo_r, raca_r, mae_r, \
            log_r, num_r, bairro_r, cep_r, ibge_r, nac_r, ddd_r, tel_r = row
        cpf = limpar(cpf_r)

        if not cpf:
            # Paciente SEM documento (cadastrado sem CPF na recepção): entra sem
            # CPF e sem CNS -- no BPA-I sai com prd_possui_cpf_cns = "s".
            chave = chave_nome_nasc(nome_r, dn_r)
            if not chave[0] or not chave[1]:
                erros += 1
                detalhes_erros.append({"cpf": "", "nome": str(nome_r or ""), "erro": "sem nome/nascimento completos"})
                yield {"tipo": "log", "msg": f"Sem CPF e sem nome/nascimento completos, pulado: {nome_r!r}"}
            elif chave in nome_nasc:
                duplicatas += 1
            else:
                max_id += 1
                nome_fmt = _texto(nome_r, 30) or "SEM NOME"
                try:
                    fb_cur.execute(_SQL_INSERT, [
                        max_id, "", "",
                        nome_fmt,
                        _dtnasc(dn_r),
                        _sexo(sexo_r),
                        _texto(raca_r, 2) or "03",
                        _texto(mae_r, 30),
                        _texto(log_r, 30) or "PRINCIPAL",
                        _texto(num_r, 5) or "S/N",
                        _texto(bairro_r, 30) or "CENTRO",
                        limpar(cep_r)[:8] or "59575000",
                        limpar(ibge_r)[:6] or "240360",
                        "081", "",
                        _texto(nac_r, 3) or "010",
                        _texto(ddd_r, 2),
                        _texto(tel_r, 9),
                    ])
                    inseridos += 1
                    sem_documento += 1
                    nome_nasc.add(chave)
                    sem_cpf_ids[chave] = max_id
                    detalhes_novos.append({"cpf": "", "nome": nome_fmt})
                    yield {"tipo": "log", "msg": f"Novo (sem documento): {nome_fmt}"}
                except Exception as e:
                    erros += 1
                    detalhes_erros.append({"cpf": "", "nome": nome_fmt, "erro": str(e)})
                    yield {"tipo": "log", "msg": f"Erro ao inserir {nome_r} (sem CPF): {e}"}
            if i % LOTE == 0:
                fb.commit()
            continue

        if not bpa.valida_cpf(cpf):
            cpf_invalidos += 1
            yield {"tipo": "log", "msg": f"CPF ausente/inválido, paciente pulado: {nome_r} ({cpf_r!r})"}
            continue

        if cpf in cpf_set:
            # Já está no Firebird -- mas os dados cadastrais podem ter sido
            # corrigidos na recepção depois da última migração (ex: nome com
            # telefone no lugar, endereço errado). Sem isto, a correção nunca
            # chegava ao Firebird: o CPF batendo sempre contava como duplicata
            # e pulava, pra sempre.
            dados_novos = _dados_atualizaveis(
                nome_r, sexo_r, raca_r, mae_r, log_r, num_r, bairro_r, cep_r, ibge_r, nac_r, ddd_r, tel_r,
            )
            if dados_novos != cpf_dados.get(cpf):
                campos = _campos_alterados(cpf_dados.get(cpf), dados_novos)
                try:
                    fb_cur.execute(_SQL_UPDATE, [*dados_novos, cpf])
                    atualizados += 1
                    cpf_dados[cpf] = dados_novos
                    detalhes_atualizados.append({"cpf": cpf, "nome": dados_novos[0], "campos": campos})
                    yield {"tipo": "log", "msg": f"Atualizado {dados_novos[0]} ({cpf}): {', '.join(campos)}"}
                except Exception as e:
                    erros += 1
                    detalhes_erros.append({"cpf": cpf, "nome": nome_r, "erro": str(e)})
                    yield {"tipo": "log", "msg": f"Erro ao atualizar CPF {cpf}: {e}"}
            else:
                duplicatas += 1

        elif (id_sem_cpf := sem_cpf_ids.get(chave_nome_nasc(nome_r, dn_r))) is not None:
            # Estava no Firebird SEM CPF (mesmo nome e nascimento) e agora tem
            # CPF: completa aquele cadastro em vez de criar um segundo.
            dados_novos = _dados_atualizaveis(
                nome_r, sexo_r, raca_r, mae_r, log_r, num_r, bairro_r, cep_r, ibge_r, nac_r, ddd_r, tel_r,
            )
            try:
                fb_cur.execute(_SQL_COMPLETAR_CPF, [cpf, *dados_novos, id_sem_cpf])
                atualizados += 1
                del sem_cpf_ids[chave_nome_nasc(nome_r, dn_r)]
                cpf_set.add(cpf)
                cpf_dados[cpf] = dados_novos
                detalhes_atualizados.append({"cpf": cpf, "nome": dados_novos[0], "campos": ["NUM_CPF"]})
                yield {"tipo": "log", "msg": f"CPF completado no cadastro sem CPF (ID {id_sem_cpf}): {dados_novos[0]} ({cpf})"}
            except Exception as e:
                erros += 1
                detalhes_erros.append({"cpf": cpf, "nome": nome_r, "erro": str(e)})
                yield {"tipo": "log", "msg": f"Erro ao completar CPF {cpf} no ID {id_sem_cpf}: {e}"}

        else:  # novo
            max_id += 1
            try:
                # SUS deixado de lado a partir de 10/07/2026 (decisão do
                # usuário) — cadastro novo migra CPF e todos os outros dados
                # normalmente, mas nunca grava o CNS vindo do Postgres.
                nome, sexo, raca, mae, log, num, bairro, cep, ibge, nac, ddd, tel = _dados_atualizaveis(
                    nome_r, sexo_r, raca_r, mae_r, log_r, num_r, bairro_r, cep_r, ibge_r, nac_r, ddd_r, tel_r,
                )
                fb_cur.execute(_SQL_INSERT, [
                    max_id, "", cpf, nome, _dtnasc(dn_r), sexo, raca, mae,
                    log, num, bairro, cep, ibge, "081", "", nac, ddd, tel,
                ])
                inseridos += 1
                # Atualiza o cache em memória — sem isso, dois registros do mesmo
                # paciente no mesmo lote (ex: endereço mudou entre atendimentos)
                # seriam inseridos duas vezes no Firebird. Cadastro novo não
                # grava CNS (ver acima), então só o CPF entra no cache.
                cpf_set.add(cpf)
                nome_nasc.add(chave_nome_nasc(nome_r, dn_r))
                detalhes_novos.append({"cpf": cpf, "nome": nome})
                yield {"tipo": "log", "msg": f"Novo: {nome} ({cpf})"}
            except Exception as e:
                erros += 1
                detalhes_erros.append({"cpf": cpf, "nome": nome_r, "erro": str(e)})
                yield {"tipo": "log", "msg": f"Erro CPF {cpf}: {e}"}

        if i % LOTE == 0:
            fb.commit()
            yield {
                "tipo": "progresso",
                "msg": f"{i}/{total} — inseridos: {inseridos} | atualizados: {atualizados} | duplicatas: {duplicatas}",
                "i": i, "total": total,
                "inseridos": inseridos, "atualizados": atualizados, "duplicatas": duplicatas,
            }

    try:
        fb.commit()
    except Exception as e:
        yield {"tipo": "erro", "msg": f"O Firebird não confirmou os últimos pacientes ({e}). Rode a migração de novo."}
        return

    cache.carregar_pacientes()

    pasta_rel = BASE / "migracao_relatorios"
    arquivo_rel = pasta_rel / f"{datetime.now():%Y%m%d_%H%M%S}.json"
    try:
        pasta_rel.mkdir(exist_ok=True)
        arquivo_rel.write_text(json.dumps({
            "quando": datetime.now().isoformat(timespec="seconds"),
            "novos": detalhes_novos, "atualizados": detalhes_atualizados, "erros": detalhes_erros,
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        yield {"tipo": "log", "msg": f"Relatório detalhado (quem entrou/mudou/deu erro) salvo em {arquivo_rel}"}
    except Exception as e:
        arquivo_rel = None
        yield {"tipo": "log", "msg": f"Não consegui salvar o relatório detalhado: {e}"}

    yield {
        "tipo": "fim",
        "msg": f"Concluído! Inseridos: {inseridos} (sem CPF: {sem_documento}) | "
               f"Atualizados: {atualizados} | Duplicatas: {duplicatas} | "
               f"CPF inválido: {cpf_invalidos} | Erros: {erros}",
        "inseridos": inseridos, "atualizados": atualizados, "duplicatas": duplicatas, "erros": erros,
        "cpf_invalidos": cpf_invalidos, "sem_documento": sem_documento,
        "detalhes": {"novos": detalhes_novos, "atualizados": detalhes_atualizados, "erros": detalhes_erros},
        "relatorio": str(arquivo_rel) if arquivo_rel else None,
    }
