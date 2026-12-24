"""
Núcleo da geração do arquivo BPA-I (CNES 2409283) — layout DATASUS,
350 caracteres por linha de detalhe, 130 no cabeçalho, encoding latin-1, CRLF.

Validado em 2026-06-18 byte a byte contra o layout oficial DATASUS
(C:/BPA/Layout_Exportacao_BPA.pdf) e um arquivo .MAR já exportado pelo BPA
Magnético em produção (checksum do cabeçalho reproduzido com sucesso).

Processo 100% independente — não importa nada do backend/ (Recepção) nem
do frontend/. Credenciais do Firebird no bpa/.env (ver bpa/bpa_local/config.py).
"""

from __future__ import annotations

import os
import random
import re
import threading
import time
from datetime import date, datetime
from pathlib import Path

import firebirdsql
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

FIREBIRD_PATH     = os.getenv("FIREBIRD_PATH", r"C:\BPA\BPAMAG.GDB")
FIREBIRD_USER     = os.getenv("FIREBIRD_USER", "SYSDBA")
FIREBIRD_PASSWORD = os.getenv("FIREBIRD_PASSWORD", "masterkey")
BPA_LOTES_DIR     = os.getenv("BPA_LOTES_DIR", str(BASE_DIR / "bpa_lotes"))
BPA_SAIDA_DIR      = os.getenv("BPA_SAIDA_DIR")  # se vazio, usa ~/Downloads

# ── Configurações fixas da unidade ──────────────────────────────────────────
# ORGAO_RESP, SIGLA_ORGAO, CNPJ_PRESTADOR, ORGAO_DEST e DESTINO_INDICADOR
# copiados literalmente do cabeçalho de um export real já aceito em produção,
# para garantir compatibilidade exata.
CNES               = "2409283"
MUNICIPIO          = "240360"
LOGRADOURO_COD     = "081"
CEP_PADRAO         = "59575000"
RACA_PADRAO        = "03"    # parda
NACIONALIDADE      = "010"   # brasileira — sempre fixo, nao le da CADCNS
CARATER            = "02"    # urgência
CID                = "    "  # 4 espaços — não preenchido
ORGAO_RESP         = "sms extremoz"
SIGLA_ORGAO        = "sms"
CNPJ_PRESTADOR     = "08204497000171"
ORGAO_DEST         = "secretaria municipal de saude"
DESTINO_INDICADOR  = "M"     # M = Municipal, E = Estadual
VERSAO_SIST        = "3.10.00"

PROCEDIMENTOS = {
    "medico":     {"codigo": "0301060029", "cbo": "225125"},
    "enfermeiro": {"codigo": "0301010048", "cbo": "223505"},
}
CBO_PARA_CATEGORIA = {info["cbo"]: categoria for categoria, info in PROCEDIMENTOS.items()}


# Paciente SEM CPF entra no lote pelo número do cadastro no Firebird
# (ID_CADCNS), já que não tem documento: linha "ID:12345".
PREFIXO_ID = "ID:"


def doc_por_id(id_cadcns) -> str:
    return f"{PREFIXO_ID}{int(id_cadcns)}"


# Gravar, desfazer, dividir e abrir cabeçalho rodam em threads diferentes e
# mexem no mesmo arquivo: um de cada vez. RLock porque uma função chama a outra.
TRAVA_LOTES = threading.RLock()


class LoteError(Exception):
    """Erro de domínio ao processar um lote BPA (arquivo ausente/vazio/inválido)."""


# ── Triagem: validação de CNS/CPF (dígito verificador real) ─────────────────
def valida_cns(cns: str) -> bool:
    if not cns or len(cns) != 15 or cns[0] not in "12789":
        return False
    if cns[0] in "789":
        return sum(int(cns[i]) * (15 - i) for i in range(15)) % 11 == 0
    pis = cns[:11]
    soma = sum(int(pis[i]) * (15 - i) for i in range(11))
    resto = soma % 11
    dv = 11 - resto
    if dv == 11:
        dv = 0
    if dv == 10:
        soma += 2
        resto = soma % 11
        dv = 11 - resto
        resultado = pis + "001" + str(dv)
    else:
        resultado = pis + "000" + str(dv)
    return cns == resultado


def valida_cpf(cpf: str) -> bool:
    if not cpf or len(cpf) != 11 or len(set(cpf)) == 1:
        return False
    soma_1 = sum(int(cpf[i]) * (10 - i) for i in range(9))
    digito_1 = (soma_1 * 10 % 11) % 10
    soma_2 = sum(int(cpf[i]) * (11 - i) for i in range(10))
    digito_2 = (soma_2 * 10 % 11) % 10
    return str(digito_1) == cpf[9] and str(digito_2) == cpf[10]


def extrair_documentos_validos(texto_sujo: str) -> list[str]:
    """
    Varre um texto "sujo" linha a linha, extrai o primeiro CPF válido de
    cada linha e remove repetições consecutivas (digitação dupla acidental).

    Desde a atualização do BPA, o paciente é identificado APENAS por CPF;
    números de SUS/CNS são ignorados na triagem (ver valida_cns, mantida
    só para uso histórico).
    """
    resultado = []
    ultimo = None
    for linha in (texto_sujo or "").splitlines():
        if not linha.strip():
            continue
        cpf_encontrado = ""
        for token in linha.split():
            num = "".join(c for c in token if c.isdigit())
            if len(num) == 11 and valida_cpf(num):
                cpf_encontrado = num
        if cpf_encontrado and cpf_encontrado != ultimo:
            ultimo = cpf_encontrado
            resultado.append(cpf_encontrado)
    return resultado


def dividir_em_lotes(documentos: list[str], profissionais: list[str], data_br: str) -> str:
    """
    Divide a lista de documentos em blocos de até 99 (limite do BPA por
    folha), distribuindo entre os profissionais informados em rodízio
    (round-robin), no formato "PROFISSIONAL: X | DATA: Y".
    """
    nomes = [p.strip().upper() for p in profissionais if p.strip()] or ["PROFISSIONAL SEM NOME"]
    TAMANHO_LOTE = 99
    blocos = []
    idx_prof = 0
    for i in range(0, len(documentos), TAMANHO_LOTE):
        chunk = documentos[i:i + TAMANHO_LOTE]
        prof_atual = nomes[idx_prof % len(nomes)]
        idx_prof += 1
        blocos.append(f"PROFISSIONAL: {prof_atual} | DATA: {data_br}")
        blocos.extend(chunk)
        blocos.append("")
    return "\n".join(blocos)


def nome_arquivo_lote(data_br: str) -> str:
    """'16/04/2026' → '16-04-2026.txt' — mesmo arquivo do dia para Digitação/Triagem/Geração."""
    return f"{(data_br or '').replace('/', '-')}.txt"


# ── Conexão Firebird ─────────────────────────────────────────────────────────
def conectar():
    return firebirdsql.connect(
        host="localhost",
        database=FIREBIRD_PATH,
        user=FIREBIRD_USER,
        password=FIREBIRD_PASSWORD,
        charset="WIN1252",
    )


# ── Cache de pacientes (CADCNS) para busca em tempo real na Digitação ──────
def carregar_profissionais_cadmed() -> list[dict]:
    """Carrega todos os profissionais do CADMED com categoria e CBO para uso em RAM."""
    con = conectar()
    try:
        profs = listar_profissionais(con)
        mapa  = mapa_categorias_por_profissional(con)
        result = []
        for cns, nome in profs:
            categorias = mapa.get(cns, set())
            if "medico" in categorias:
                categoria, cbo = "medico",     PROCEDIMENTOS["medico"]["cbo"]
            elif "enfermeiro" in categorias:
                categoria, cbo = "enfermeiro", PROCEDIMENTOS["enfermeiro"]["cbo"]
            else:
                categoria, cbo = "", ""
            result.append({"cns": cns, "nome": nome, "categoria": categoria, "cbo": cbo})
        return sorted(result, key=lambda p: p["nome"])
    finally:
        con.close()


def _pacientes_do_cursor(cur) -> list[dict]:
    pacientes = []
    for cns, nome, dtnasc, cpf, id_cadcns in cur.fetchall():
        dn_raw = str(dtnasc or "").strip()
        dtnasc_fmt = f"{dn_raw[6:8]}/{dn_raw[4:6]}/{dn_raw[0:4]}" if len(dn_raw) == 8 else ""
        pacientes.append({
            "sus": str(cns or "").strip(),
            "nome": str(nome or "").strip().upper(),
            "dtnasc": dtnasc_fmt,
            "cpf": str(cpf or "").strip(),
            "id": id_cadcns,
        })
    return pacientes


def carregar_pacientes_cadcns(limite: int | None = None) -> list[dict]:
    """Carrega CNS/NOME/DTNASC/CPF da CADCNS — usado pela busca instantânea.

    Com `limite`, traz só os cadastros mais recentes (maior ID_CADCNS) — usado
    pra carga inicial rápida do BPA; sem `limite`, traz a CADCNS inteira."""
    con = conectar()
    try:
        cur = con.cursor()
        if limite:
            cur.execute(
                "SELECT FIRST ? CNS, NOME, DTNASC, NUM_CPF, ID_CADCNS FROM CADCNS ORDER BY ID_CADCNS DESC",
                (limite,),
            )
        else:
            cur.execute("SELECT CNS, NOME, DTNASC, NUM_CPF, ID_CADCNS FROM CADCNS")
        return _pacientes_do_cursor(cur)
    finally:
        con.close()


def buscar_paciente_cadcns_live(con, termo: str, limite: int = 30) -> list[dict]:
    """Busca ao vivo na CADCNS (não usa o cache em RAM) por nome, CPF ou SUS —
    usado pela busca de prontuário, que precisa confirmar que o paciente
    ESTÁ REALMENTE cadastrado no Firebird agora antes de cruzar com o CPF
    digitado nos arquivos de lote (ver `buscar_documentos_nos_lotes`)."""
    termo = (termo or "").strip()
    doc = "".join(c for c in termo if c.isdigit())
    cur = con.cursor()
    if len(doc) == 11:
        cur.execute("SELECT FIRST ? CNS, NOME, DTNASC, NUM_CPF, ID_CADCNS FROM CADCNS WHERE NUM_CPF = ?", (limite, doc))
    elif len(doc) == 15:
        cur.execute("SELECT FIRST ? CNS, NOME, DTNASC, NUM_CPF, ID_CADCNS FROM CADCNS WHERE CNS = ?", (limite, doc))
    else:
        cur.execute(
            "SELECT FIRST ? CNS, NOME, DTNASC, NUM_CPF, ID_CADCNS FROM CADCNS WHERE UPPER(NOME) LIKE ?",
            (limite, f"%{termo.upper()}%"),
        )

    resultado = []
    for cns, nome, dtnasc, cpf, id_cadcns in cur.fetchall():
        dn_raw = str(dtnasc or "").strip()
        resultado.append({
            "sus": str(cns or "").strip(),
            "nome": str(nome or "").strip().upper(),
            "dtnasc": f"{dn_raw[6:8]}/{dn_raw[4:6]}/{dn_raw[0:4]}" if len(dn_raw) == 8 else "",
            "cpf": str(cpf or "").strip(),
            "id": id_cadcns,
        })
    return resultado


def buscar_pacientes_memoria(
    termo: str, base_pacientes: list[dict], limite: int = 50, incluir_sus: bool = True,
) -> list[dict]:
    """Busca por nome, SUS (opcional) ou CPF na lista já carregada na memória
    (instantâneo). O documento gravado no lote deve ser sempre o CPF
    (responsabilidade do chamador).

    `incluir_sus=False` — usado pela aba Digitação a partir de 10/07/2026
    (SUS deixado de lado, decisão do usuário): busca só por nome/CPF. A aba
    "Sem CPF" continua usando `incluir_sus=True` (precisa achar paciente
    que só tem SUS pra completar o CPF).
    """
    if not termo:
        return base_pacientes[:limite]
    termo = termo.upper().strip()
    resultados = []
    for p in base_pacientes:
        if termo in p["nome"] or termo in p["cpf"] or (incluir_sus and termo in p["sus"]):
            resultados.append(p)
            if len(resultados) == limite:
                break
    return resultados


# ── Leitura do arquivo de lote ───────────────────────────────────────────────
def ler_texto_lote(caminho: str) -> str:
    """Texto do lote, mesmo salvo à mão no Bloco de Notas (UTF-8 com marca no
    começo ou ANSI). Os NUL que uma queda de energia deixa no fim são ignorados."""
    dados = Path(caminho).read_bytes().replace(b"\x00", b"")
    try:
        texto = dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = dados.decode("cp1252", errors="replace")
    return texto.replace("\r\n", "\n").replace("\r", "\n")


def gravar_texto_lote(caminho: str, texto: str) -> None:
    """Troca o lote inteiro de uma vez: se a energia cair no meio, o arquivo
    antigo continua lá. O Windows recusa a troca enquanto o antivírus ou outro
    programa lê o arquivo, por isso insiste um pouco."""
    temporario = f"{caminho}.tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        f.write(texto)
        f.flush()
        os.fsync(f.fileno())
    for tentativa in range(10):
        try:
            os.replace(temporario, caminho)
            return
        except PermissionError:
            if tentativa == 9:
                os.unlink(temporario)
                raise LoteError("O lote está aberto em outro programa. Feche-o e tente de novo.") from None
            time.sleep(0.1)


def _acrescentar_ao_lote(caminho: str, texto: str) -> None:
    # Arquivo editado à mão pode não terminar em quebra de linha: sem isto o
    # documento novo gruda no anterior e os dois se perdem.
    if os.path.exists(caminho):
        atual = ler_texto_lote(caminho)
        if atual and not atual.endswith("\n"):
            texto = "\n" + texto
    try:
        with open(caminho, "a", encoding="utf-8") as f:
            f.write(texto)
    except PermissionError:
        raise LoteError("O lote está aberto em outro programa. Feche-o e tente de novo.") from None


def ler_arquivo_lote(caminho_arquivo: str) -> list[dict]:
    """
    Lê um arquivo no formato:
        PROFISSIONAL: <nome> | DATA: DD/MM/AAAA
        <CNS ou CPF>
        <CNS ou CPF>
        PROFISSIONAL: <outro nome> | DATA: DD/MM/AAAA
        ...

    O mesmo profissional pode aparecer em mais de um bloco no mesmo dia —
    os documentos são agrupados por (nome, data), preservando ordem e
    repetições (o mesmo paciente pode ter mais de um atendimento no dia).

    Documentos IDÊNTICOS digitados em SEQUÊNCIA (duas linhas seguidas com o
    mesmo CPF, sem nenhum outro paciente no meio) são tratados como
    digitação dupla acidental e descartados — se o mesmo paciente voltar
    de fato mais tarde no bloco, com outros pacientes entre as duas
    ocorrências, ambas contam normalmente.

    Retorna: [{"medico_raw": str, "data": "DD/MM/AAAA", "documentos": [...]}]
    """
    if not os.path.exists(caminho_arquivo):
        raise LoteError(f"Arquivo não encontrado: {caminho_arquivo}")

    linhas_arquivo = ler_texto_lote(caminho_arquivo).splitlines()

    grupos: dict[tuple[str, str], dict] = {}
    ordem: list[tuple[str, str]] = []
    grupo_atual = None

    for linha in linhas_arquivo:
        linha = linha.strip()
        if not linha:
            continue

        if "PROFISSIONAL:" in linha.upper():
            partes     = linha.split("|")
            medico_raw = partes[0].split(":", 1)[1].strip() if ":" in partes[0] else partes[0].strip()
            cns_raw    = ""
            data_raw   = ""
            for parte in partes[1:]:
                p = parte.strip()
                if p.upper().startswith("CNS:"):
                    cns_raw  = p.split(":", 1)[1].strip()
                elif p.upper().startswith("DATA:"):
                    data_raw = p.split(":", 1)[1].strip()
            chave = (medico_raw.upper(), data_raw)
            if chave not in grupos:
                grupos[chave] = {"medico_raw": medico_raw, "cns": cns_raw, "data": data_raw, "documentos": []}
                ordem.append(chave)
            grupo_atual = grupos[chave]
        elif grupo_atual is not None:
            doc = linha.replace(".", "").replace("-", "").replace(" ", "")
            docs = grupo_atual["documentos"]
            if doc and (not docs or docs[-1] != doc):
                docs.append(doc)

    if not ordem:
        raise LoteError(
            f"Nenhum bloco 'PROFISSIONAL: ... | DATA: ...' encontrado em '{caminho_arquivo}'."
        )

    return [grupos[chave] for chave in ordem]


# ── Profissionais ────────────────────────────────────────────────────────────
def listar_profissionais(con) -> list[tuple[str, str]]:
    """Retorna [(cns_raw, nome), ...] de todos os profissionais cadastrados."""
    cur = con.cursor()
    cur.execute("SELECT CADMED_CNS, CADMED_NOME FROM CADMED ORDER BY CADMED_NOME")
    rows = cur.fetchall()
    return [(str(cns).strip(), str(nome).strip()) for cns, nome in rows]


def mapa_categorias_por_profissional(con) -> dict[str, set[str]]:
    """Retorna {cns_raw: {"medico", "enfermeiro", ...}} via CADMED_CBO_CNES."""
    cur = con.cursor()
    cur.execute("SELECT MED_CNS, MED_CBO FROM CADMED_CBO_CNES")
    mapa: dict[str, set[str]] = {}
    for cns, cbo in cur.fetchall():
        categoria = CBO_PARA_CATEGORIA.get(str(cbo).strip())
        if categoria:
            mapa.setdefault(str(cns).strip(), set()).add(categoria)
    return mapa


def detectar_categoria(con, cns_prof_raw: str) -> tuple[str | list[str], bool]:
    """
    Detecta médico/enfermeiro via CADMED_CBO_CNES.
    Retorna (categoria, automatico=True) se exatamente 1 CBO conhecido.
    Caso contrário, (lista_de_categorias_possiveis, False) — lista vazia
    se nenhum CBO conhecido estiver cadastrado.
    """
    cur = con.cursor()
    cur.execute("SELECT MED_CBO FROM CADMED_CBO_CNES WHERE MED_CNS = ?", (cns_prof_raw,))
    cbos_cadastrados   = {str(r[0]).strip() for r in cur.fetchall()}
    categorias_validas = sorted({CBO_PARA_CATEGORIA[c] for c in cbos_cadastrados if c in CBO_PARA_CATEGORIA})

    if len(categorias_validas) == 1:
        return categorias_validas[0], True
    return categorias_validas, False


def resolver_profissional_por_nome(profissionais: list[tuple[str, str]], nome_raw: str) -> dict:
    """
    Tenta achar o profissional pelo nome (como vem do arquivo de lote, ex.
    "RAFHAELA LOPES" ou só "STELA") comparando tokens contra o nome cadastrado.
    Todo token do nome_raw precisa aparecer como palavra inteira no nome
    cadastrado (evita falso-positivo tipo "STELA" casar com "ESTELA").

    Retorna dict:
      {"status": "auto", "cns": ..., "nome": ...}                         — achou exatamente 1
      {"status": "ambiguo", "candidatos": [(cns, nome), ...]}             — achou mais de 1
      {"status": "nao_encontrado", "candidatos": <profissionais inteiro>} — não achou nenhum
    """
    tokens = nome_raw.upper().split()
    candidatos = [
        (cns, nome) for cns, nome in profissionais
        if all(tok in nome.upper().split() for tok in tokens)
    ]

    if len(candidatos) == 1:
        cns_raw, nome = candidatos[0]
        return {"status": "auto", "cns": cns_raw, "nome": nome}
    if candidatos:
        return {"status": "ambiguo", "candidatos": candidatos}
    return {"status": "nao_encontrado", "candidatos": profissionais}


# ── Busca de pacientes (geração) ─────────────────────────────────────────────
def _normalizar_dtnasc(valor) -> str:
    """Normaliza DTNASC para string AAAAMMDD (CADCNS já guarda nesse formato)."""
    if valor is None:
        return "19000101"
    if isinstance(valor, (date, datetime)):
        return valor.strftime("%Y%m%d")
    s = str(valor).strip().replace("/", "").replace("-", "")
    return s[:8] if len(s) >= 8 else "19000101"


BLOCO_IN = 1400


def _buscar_dados_pacientes(con, cns_list: list[str], cpf_list: list[str], id_list: list[str] = ()) -> dict[str, dict]:
    """Consulta a CADCNS e retorna {documento: dados} para CNS, CPF e "ID:n" buscados.
    Paciente sem CPF sai com "sem_doc" = True: SUS em branco e "s" no campo
    prd_possui_cpf_cns do BPA-I (SUS não é mais usado)."""
    cns_unicos = list(set(cns_list))
    cpf_unicos = list(set(cpf_list))
    ids_unicos = list({int(v[len(PREFIXO_ID):]) for v in id_list})

    # o Firebird recusa IN (...) com mais de 1.500 itens: lote grande vai em blocos
    filtros = [("(CNS IN ({}) AND CNS <> '')", cns_unicos),
               ("(NUM_CPF IN ({}) AND NUM_CPF <> '')", cpf_unicos),
               ("(ID_CADCNS IN ({}))", ids_unicos)]
    consultas = []  # [(condições, parâmetros)]
    condicoes, params = [], []
    for modelo, valores in filtros:
        for ini in range(0, len(valores), BLOCO_IN):
            bloco = valores[ini:ini + BLOCO_IN]
            if len(params) + len(bloco) > BLOCO_IN:
                consultas.append((condicoes, params))
                condicoes, params = [], []
            condicoes.append(modelo.format(",".join("?" * len(bloco))))
            params.extend(bloco)
    if condicoes:
        consultas.append((condicoes, params))

    if not consultas:
        return {}

    cur = con.cursor()
    linhas = []
    for condicoes, params in consultas:
        cur.execute(f"""
            SELECT CNS, NOME, DTNASC, SEXO, IBGE, RACA, ETNIA, NACIONALIDADE,
                   CO_LOGRAD, CEPPCN, LOGPCN, NUMPCN, CPLPCN, BAIRRO_PCNTE,
                   DDTEL_PCNTE, TEL_PCNTE, EMAIL_PCNTE, NUM_CPF, ID_CADCNS
            FROM CADCNS
            WHERE {' OR '.join(condicoes)}
        """, params)
        linhas.extend(cur.fetchall())

    por_documento: dict[str, dict] = {}
    for row in linhas:
        cns_raw = str(row[0]).strip() if row[0] else ""
        cns     = cns_raw.zfill(15) if cns_raw else " " * 15
        nome   = str(row[1]).strip()[:30].ljust(30).upper() if row[1] else " " * 30
        nasc   = _normalizar_dtnasc(row[2])
        sexo   = str(row[3]).strip()[0].upper() if row[3] else "M"
        ibge   = str(row[4]).strip().zfill(6)    if row[4]  else MUNICIPIO
        raca   = str(row[5]).strip().zfill(2)    if row[5]  else RACA_PADRAO
        # prd-etnia só é preenchido quando raça/cor = 05 (indígena); nos
        # demais casos o layout oficial exige o campo em branco (espaços).
        etnia  = str(row[6]).strip().zfill(4)    if row[6] and raca == "05" else "    "
        # Nacionalidade sempre fixa em 010 (brasileira) — não confia no valor
        # gravado na CADCNS, já apareceu registro com lixo nesse campo.
        nac    = NACIONALIDADE
        lograd = str(row[8]).strip().zfill(3)    if row[8]  else LOGRADOURO_COD
        cep    = str(row[9]).strip().replace("-", "").zfill(8) if row[9] else CEP_PADRAO
        end_   = str(row[10]).strip()[:30].ljust(30) if row[10] else " " * 30
        num    = str(row[11]).strip()[:5].ljust(5)   if row[11] else " " * 5
        compl  = str(row[12]).strip()[:10].ljust(10) if row[12] else " " * 10
        bairro = str(row[13]).strip()[:30].ljust(30) if row[13] else " " * 30
        ddd    = str(row[14]).strip()[:2].ljust(2)   if row[14] else "  "
        tel    = str(row[15]).strip()[:9].ljust(9)   if row[15] else " " * 9
        email  = str(row[16]).strip()[:40].ljust(40) if row[16] else " " * 40
        cpf    = str(row[17]).strip() if row[17] else ""

        # SUS não vai mais pro BPA (com SUS o BPA Magnético dá erro): o campo
        # prd-cnspac sai sempre em branco. Sem CPF = sem documento ("s").
        sem_doc = not cpf
        cns = " " * 15

        dados = {
            "cns": cns, "nome": nome, "nasc": nasc, "sexo": sexo,
            "ibge": ibge, "raca": raca, "etnia": etnia, "nac": nac,
            "lograd": lograd, "cep": cep, "end": end_,
            "compl": compl, "num": num, "bairro": bairro,
            "ddd": ddd, "tel": tel, "email": email, "cpf": cpf,
            "sem_doc": sem_doc,
        }
        if cns_raw:
            por_documento[cns_raw] = dados
        if cpf:
            por_documento[cpf] = dados
        if row[18] is not None:
            por_documento[doc_por_id(row[18])] = dados

    return por_documento


def buscar_pacientes(con, lista_valores: list[str]) -> tuple[list[dict], list[str], list[str]]:
    """
    Busca os pacientes cujo CNS (15 dígitos) ou CPF (11 dígitos, coluna
    NUM_CPF) está na lista de entrada.

    Retorna (pacientes, nao_encontrados, invalidos):
      - pacientes na MESMA ORDEM e com as MESMAS REPETIÇÕES da entrada
        (cada ocorrência representa um atendimento distinto — o mesmo
        paciente pode ter mais de um atendimento no dia, não é deduplicado).
      - nao_encontrados: documentos válidos (CNS-15/CPF-11) não achados na CADCNS.
      - invalidos: valores com tamanho que não é nem CNS nem CPF.
    """
    id_list   = [v for v in lista_valores if v.startswith(PREFIXO_ID) and v[len(PREFIXO_ID):].isdigit()]
    cns_list  = [v for v in lista_valores if len(v) == 15 and v.isdigit()]
    cpf_list  = [v for v in lista_valores if len(v) == 11 and v.isdigit()]
    invalidos = [v for v in lista_valores if v not in cns_list and v not in cpf_list and v not in id_list]

    por_documento = _buscar_dados_pacientes(con, cns_list, cpf_list, id_list)

    pacientes       = []
    nao_encontrados = []
    for v in lista_valores:
        if v in invalidos:
            continue
        dados = por_documento.get(v)
        if dados:
            pacientes.append(dados)
        elif v not in nao_encontrados:
            nao_encontrados.append(v)

    return pacientes, nao_encontrados, invalidos


# ── Montagem do layout BPA-I ─────────────────────────────────────────────────
def _calcular_idade(nasc_str: str, ref: date) -> int:
    try:
        d = date(int(nasc_str[:4]), int(nasc_str[4:6]), int(nasc_str[6:8]))
        return ref.year - d.year - ((ref.month, ref.day) < (d.month, d.day))
    except Exception:
        return 0


def _linha_detalhe(pac, proc, cbo, cns_prof, data_aten, competencia, folha, seq) -> str:
    """Layout BPA-I oficial (351 chars) — ver docstring do módulo."""
    ref   = date(int(data_aten[:4]), int(data_aten[4:6]), int(data_aten[6:8]))
    idade = _calcular_idade(pac["nasc"], ref)
    cpf   = pac["cpf"].zfill(11) if pac["cpf"] else " " * 11
    
    return (
        "03"                                       # 002 | prd-ident
        + CNES.zfill(7)                             # 007 | prd-cnes
        + competencia                               # 006 | prd-cmp
        + cns_prof.zfill(15)                        # 015 | prd_cnsmed
        + cbo.ljust(6)                               # 006 | prd_cbo
        + data_aten                                 # 008 | prd_dtaten
        + str(folha).zfill(3)                       # 003 | prd-flh
        + str(seq).zfill(2)                         # 002 | prd-seq
        + proc.zfill(10)                            # 010 | prd-pa
        + pac["cns"]                                   # 015 | prd-cnspac
        + pac["sexo"][0]                            # 001 | prd-sexo
        + pac["ibge"].zfill(6)                      # 006 | prd-ibge
        + CID                                       # 004 | prd-cid
        + str(idade).zfill(3)                       # 003 | prd-ldade
        + "000001"                                  # 006 | prd-qt
        + CARATER                                   # 002 | prd-caten
        + " " * 13                                  # 013 | prd-naut
        + "BPA"                                     # 003 | prd-org
        + pac["nome"]                                # 030 | prd-nmpac
        + pac["nasc"]                                # 008 | prd-dtnasc
        + pac["raca"].zfill(2)                       # 002 | prd-raca
        + pac["etnia"].zfill(4)                      # 004 | prd-etnia
        + pac["nac"].zfill(3)                        # 003 | prd-nac
        + "   "                                      # 003 | prd_srv
        + "   "                                      # 003 | prd_clf
        + " " * 8                                    # 008 | prd_equipe_seq
        + " " * 4                                    # 004 | prd_equipe_area
        + " " * 14                                   # 014 | prd_cnpj
        + pac["cep"].zfill(8)                        # 008 | prd_cep_pcnte
        + pac["lograd"].zfill(3)                     # 003 | prd_lograd_pcnte
        + pac["end"]                                  # 030 | prd_end_pcnte
        + pac["compl"]                                # 010 | prd_compl_pcnte
        + pac["num"]                                  # 005 | prd_num_pcnte
        + pac["bairro"]                               # 030 | prd_bairro_pcnte
        + pac["ddd"] + pac["tel"]                      # 011 | prd_ddtel_pcnte (DDD+telefone)
        + pac["email"]                                 # 040 | prd_email_pcnte
        + " " * 10                                   # 010 | prd_ine
        + cpf                                        # 011 | prd_cpf_pcnte
        + "n"                                        # 001 | prd_situacao_rua
        + ("s" if pac.get("sem_doc") else "n")       # 001 | prd_possui_cpf_cns (s = sem CPF/CNS)
    )


def posicao_folha_seq(folha, seq) -> int:
    """Posição de um lançamento na produção do mês (folha 2, seq 01 = 100)."""
    try:
        return (int(folha) - 1) * 99 + int(seq)
    except (TypeError, ValueError):
        return 0


def contar_producao_real(con, cns_prof: str, competencia: str, excluir_data: str | None = None) -> int:
    """Conta quantos atendimentos esse profissional JÁ TEM REALMENTE IMPORTADOS
    no Firebird (S_PRD) para a competência — consulta a produção de verdade
    em vez de inferir pelos arquivos BPA_MEDICOS_*/BPA_ENFERMEIROS_* já
    escritos em BPA_LOTES_DIR.

    A folha/sequência do BPA-I acumula por profissional ao longo do mês —
    um dia novo não recomeça do zero, continua de onde a produção do
    profissional realmente parou. Usar a contagem de arquivos em vez da
    contagem real causava colisão de folha/sequência quando os dias eram
    gerados fora de ordem cronológica (ex: dia 10 gerado antes do dia 08):
    o dia gerado por último "herdava" um intervalo já usado por outro dia
    que só tinha sido gerado depois, dia esse cuja importação no BPA
    Magnético então era rejeitada por folha/sequência duplicada — produção
    inteira sumindo sem erro visível na Digitação.

    `excluir_data` — PRD_DTATEN (AAAAMMDD) do próprio dia sendo (re)gerado
    agora, pra não contar a produção que esse dia já tem importada e
    duplicar a contagem ao regerar o mesmo dia.

    Devolve a maior posição já ocupada quando ela passa da contagem: depois de
    uma exclusão no BPA Magnético, contar repetiria a folha/sequência do último.
    """
    cur = con.cursor()
    if excluir_data:
        cur.execute(
            "SELECT COUNT(*), MAX(PRD_FLH || PRD_SEQ) FROM S_PRD "
            "WHERE PRD_CNSMED = ? AND PRD_CMP = ? AND PRD_DTATEN <> ?",
            (cns_prof, competencia, excluir_data),
        )
    else:
        cur.execute(
            "SELECT COUNT(*), MAX(PRD_FLH || PRD_SEQ) FROM S_PRD WHERE PRD_CNSMED = ? AND PRD_CMP = ?",
            (cns_prof, competencia),
        )
    total, maior = cur.fetchone()
    maior = str(maior or "").strip()
    return max(total, posicao_folha_seq(maior[:3], maior[3:]))


# ── Lançamento direto em produção (S_PRD) — corrige pendências sem depender
#    de reimportar arquivo no BPA Magnético ──────────────────────────────────
_COLS_S_PRD = [
    "PRD_UID", "PRD_CMP", "PRD_CNSMED", "PRD_CBO", "PRD_FLH", "PRD_SEQ", "PRD_PA",
    "PRD_CNSPAC", "PRD_NMPAC", "PRD_DTNASC", "PRD_SEXO", "PRD_IBGE", "PRD_DTATEN",
    "PRD_CID", "PRD_IDADE", "PRD_QT_P", "PRD_CATEN", "PRD_NAUT", "PRD_ORG", "PRD_MVM",
    "PRD_FLPA", "PRD_FLCBO", "PRD_FLCA", "PRD_FLIDA", "PRD_FLQT", "PRD_FLER",
    "PRD_FLMUN", "PRD_FLCID", "PRD_RACA", "PRD_SERVICO", "PRD_CLASSIFICACAO",
    "PRD_EQUIPE", "PRD_ETNIA", "PRD_NAC", "PRD_ADVQT", "PRD_CNPJ", "PRD_EQP_AREA",
    "PRD_EQP_SEQ", "PRD_LOGRAD_PCNTE", "PRD_CEP_PCNTE", "PRD_END_PCNTE",
    "PRD_COMPL_PCNTE", "PRD_NUM_PCNTE", "PRD_BAIRRO_PCNTE", "PRD_DDTEL_PCNTE",
    "PRD_TEL_PCNTE", "PRD_EMAIL_PCNTE", "PRD_INE", "CHK_SUM", "PRD_CPF_PCNTE",
    "PRD_SITUACAO_RUA",
]
_SQL_INSERT_S_PRD = (
    f"INSERT INTO S_PRD ({', '.join(_COLS_S_PRD)}) VALUES ({', '.join(['?'] * len(_COLS_S_PRD))})"
)


def montar_row_prd(pac, proc, cbo, cns_prof, data_aten, competencia, folha, seq) -> list:
    """Monta uma linha de S_PRD nos mesmos moldes de uma linha já importada
    pelo BPA Magnético (campos/flags conferidos byte a byte contra um
    registro real em produção) — usado para lançar atendimento direto no
    banco sem passar pela importação do arquivo BPA-I."""
    ref   = date(int(data_aten[:4]), int(data_aten[4:6]), int(data_aten[6:8]))
    idade = _calcular_idade(pac["nasc"], ref)
    etnia = pac["etnia"].strip() if pac["raca"] == "05" else ""
    return [
        CNES, competencia, cns_prof.zfill(15), cbo, str(folha).zfill(3), str(seq).zfill(2),
        proc.zfill(10), pac["cns"], pac["nome"], pac["nasc"], pac["sexo"][0], pac["ibge"],
        data_aten, "", str(idade).zfill(3), 1.0, CARATER, "", "BPI", competencia,
        "0", "0", "0", "0", "0", "0", "0", "0",
        pac["raca"], "   ", "   ", None, etnia, pac["nac"], "0", "", "", "",
        pac["lograd"], pac["cep"], pac["end"], pac["compl"], pac["num"], pac["bairro"],
        pac["ddd"], pac["tel"], pac["email"], "", None,
        pac["cpf"].zfill(11) if pac["cpf"] else "", "s" if pac.get("sem_doc") else "n",
    ]


def calcular_atendimentos_producao(
    con, cns_prof: str, categoria: str, data_aten: str, pacientes: list[dict], gravar: bool = True,
) -> list[dict]:
    """Calcula (e, se `gravar=True`, grava) o folha/sequência de cada paciente
    em `pacientes` como atendimento desse profissional/dia, continuando de
    onde a produção REAL desse profissional na competência já está (ver
    `contar_producao_real`) — não colide com o que já foi importado antes,
    não precisa reimportar arquivo no BPA Magnético.

    NÃO exclui `data_aten` da contagem anterior — diferente de `/api/gerar`
    (que regera o dia inteiro do zero e por isso precisa excluir o próprio
    dia pra não se contar em dobro), esta função sempre ACRESCENTA
    atendimento(s) a um dia que pode já ter produção (do próprio dia sendo
    complementado). Excluir o dia aqui foi a causa raiz da colisão de
    folha/sequência achada na auditoria de 06/2026 (achado 2) e reproduzida
    de novo em 10/07/2026 durante a reconstrução de emergência de S_PRD —
    ver `docs/historico/AUDITORIA_BPA_2026-06.md`.

    Retorna [{"folha": int, "seq": int}, ...] na mesma ordem de `pacientes`.
    Quem chama é responsável por dar `con.commit()` (ou rollback em caso de
    erro) depois de chamar esta função — não comita sozinha, pra permitir
    agrupar vários profissionais/dias numa única transação.
    """
    competencia = data_aten[:6]
    proc = PROCEDIMENTOS[categoria]["codigo"]
    cbo  = PROCEDIMENTOS[categoria]["cbo"]
    producao_anterior = contar_producao_real(con, cns_prof, competencia)
    folha = producao_anterior // 99 + 1
    seq   = producao_anterior % 99 + 1

    cur = con.cursor()
    resultados = []
    for pac in pacientes:
        if seq > 99:
            seq = 1
            folha += 1
        if gravar:
            row = montar_row_prd(pac, proc, cbo, cns_prof, data_aten, competencia, folha, seq)
            cur.execute(_SQL_INSERT_S_PRD, row)
        resultados.append({"folha": folha, "seq": seq})
        seq += 1
    return resultados


def montar_linhas(
    pacientes, proc, cbo, cns_prof, data_aten, competencia,
    folha_inicial: int = 1, seq_inicial: int = 1,
) -> tuple[list[str], int]:
    """Monta as linhas de detalhe a partir de (folha_inicial, seq_inicial) —
    a folha/sequência é relativa ao PRÓPRIO profissional na competência
    (prd-flh/prd-seq contam a produção daquele cns_prof no mês, não do
    arquivo do dia isolado), então quem chama decide de onde continuar:
    1/1 se é a primeira vez que esse profissional aparece na competência,
    ou o ponto onde a produção de dias anteriores parou (ver
    `contar_producao_real`) — completando a folha em aberto antes
    de abrir uma nova.
    """
    linhas = []
    folha  = folha_inicial
    seq    = seq_inicial
    for pac in pacientes:
        if seq > 99:
            seq = 1
            folha += 1
        linhas.append(_linha_detalhe(pac, proc, cbo, cns_prof, data_aten, competencia, folha, seq))
        seq += 1
    return linhas, folha


def _calcular_checksum(linhas: list[str]) -> str:
    """
    cbc-smt-vrf: soma do código do procedimento (prd-pa) + quantidade
    (prd-qt) de cada linha, resto da divisão por 1111, + 1111. Lê os valores
    direto das linhas já montadas (posições 49-59 e 88-94), então funciona
    mesmo com procedimentos diferentes misturados (médico + enfermeiro).
    """
    total = sum(int(l[49:59]) + int(l[88:94]) for l in linhas)
    return str(total % 1111 + 1111).zfill(4)


def montar_cabecalho(competencia: str, n_linhas: int, n_folhas: int, linhas: list[str]) -> str:
    checksum = _calcular_checksum(linhas)
    return (
        "01"                                  # 002 | cbc-hdr
        + "#BPA#"                             # 005 | cbc-hdr2
        + competencia                         # 006 | cbc-mvm
        + str(n_linhas).zfill(6)              # 006 | cbc-lin
        + str(n_folhas).zfill(6)              # 006 | cbc-flh
        + checksum                            # 004 | cbc-smt-vrf
        + ORGAO_RESP[:30].ljust(30)           # 030 | cbc-rsp
        + SIGLA_ORGAO[:6].ljust(6)            # 006 | cbc-sgl
        + CNPJ_PRESTADOR.zfill(14)            # 014 | cbc-cgccpf
        + ORGAO_DEST[:40].ljust(40)           # 040 | cbc-dst
        + DESTINO_INDICADOR                   # 001 | cbc-dst-in
        + VERSAO_SIST[:10].ljust(10)          # 010 | cbc_versao
    )                                         # Total: 130 chars


def validar(linhas: list[str]) -> tuple[bool, int]:
    if not linhas:
        return True, 0
    tam   = len(linhas[0])
    erros = any(len(l) != tam for l in linhas)
    return not erros, tam


def gerar_arquivo(linhas: list[str], cabecalho: str, competencia: str, pasta: str | None = None) -> str:
    pasta = pasta or BPA_SAIDA_DIR or os.path.join(os.path.expanduser("~"), "Downloads")
    os.makedirs(pasta, exist_ok=True)
    nome  = os.path.join(pasta, f"BPAI_{CNES}_{competencia}.txt")
    # newline="" garante CRLF real sem duplicação em qualquer plataforma
    with open(nome, "w", encoding="latin-1", errors="replace", newline="") as f:
        f.write(cabecalho + "\r\n")
        for linha in linhas:
            f.write(linha + "\r\n")
    return nome


# ── Lotes (.txt) ──────────────────────────────────────────────────────────────
def garantir_pasta_lotes() -> str:
    os.makedirs(BPA_LOTES_DIR, exist_ok=True)
    return BPA_LOTES_DIR


def caminho_lote(nome_arquivo: str) -> str:
    # O nome vem da tela: só um .txt dentro da pasta de lotes.
    if not re.fullmatch(r"[^\\/:*?\"<>|]+\.txt", nome_arquivo or "", re.IGNORECASE):
        raise LoteError("Nome de lote inválido.")
    pasta = garantir_pasta_lotes()
    return os.path.join(pasta, nome_arquivo)


def listar_lotes() -> list[dict]:
    pasta = garantir_pasta_lotes()
    arquivos = []
    for nome in os.listdir(pasta):
        if not nome.lower().endswith(".txt"):
            continue
        caminho = os.path.join(pasta, nome)
        stat = os.stat(caminho)
        arquivos.append({
            "nome": nome,
            "tamanho": stat.st_size,
            "modificado_em": datetime.fromtimestamp(stat.st_mtime),
        })
    arquivos.sort(key=lambda a: a["nome"], reverse=True)
    return arquivos


def criar_cabecalho_lote(nome_arquivo: str, medico: str, data: str, cns: str = "") -> None:
    caminho   = caminho_lote(nome_arquivo)
    cns_part  = f" | CNS: {cns.strip()}" if cns and cns.strip() else ""
    with TRAVA_LOTES:
        _acrescentar_ao_lote(caminho, f"PROFISSIONAL: {medico.upper()}{cns_part} | DATA: {data}\n")


def dividir_por_profissionais(documentos: list[str], profissionais: list[dict],
                              rng: random.Random | None = None) -> dict[str, list[str]]:
    """Reparte os documentos do dia entre TODOS os profissionais marcados, em
    partes iguais e por sorteio (quem fica com cada paciente e quem leva a sobra
    da divisão). 180 pacientes / 4 enfermeiros = 45 pra cada.

    Até 11/11/2026 era em blocos de 99 por rodízio: com 180 pacientes e 4
    enfermeiros dava 99 / 81 / 0 / 0. O limite de 99 é por FOLHA, e a geração
    já abre folha nova sozinha (calcular_atendimentos_producao/montar_linhas).

    profissionais: [{"cns": ..., "nome": ...}, ...]
    Retorna {cns: [documentos]} (cada lista na ordem original de digitação).
    """
    if not profissionais:
        return {}
    rng = rng or random.Random()
    ordem = [p["cns"] for p in profissionais]
    por_cns: dict[str, list[str]] = {c: [] for c in ordem}
    base, sobra = divmod(len(documentos), len(ordem))
    tamanhos = [base + 1] * sobra + [base] * (len(ordem) - sobra)
    rng.shuffle(tamanhos)                         # quem leva +1 é sorteado
    posicoes = list(range(len(documentos)))
    rng.shuffle(posicoes)                         # qual paciente vai pra quem
    inicio = 0
    for cns, n in zip(ordem, tamanhos):
        for pos in sorted(posicoes[inicio:inicio + n]):
            por_cns[cns].append(documentos[pos])
        inicio += n
    return por_cns


def regravar_lote(nome_arquivo: str, grupos: list[dict]) -> None:
    """Reescreve o arquivo de lote do zero com os grupos informados (substitui
    o conteúdo inteiro) — usado para trocar só os blocos de um profissional/
    categoria (ex: refazer a divisão de enfermeiros) sem duplicar ao rodar de
    novo. `grupos` no mesmo formato retornado por `ler_arquivo_lote`.
    """
    caminho = caminho_lote(nome_arquivo)
    linhas = []
    for g in grupos:
        cns_part = f" | CNS: {g['cns'].strip()}" if (g.get("cns") or "").strip() else ""
        linhas.append(f"PROFISSIONAL: {g['medico_raw'].upper()}{cns_part} | DATA: {g['data']}\n")
        linhas.extend(f"{doc}\n" for doc in g["documentos"])
    with TRAVA_LOTES:
        gravar_texto_lote(caminho, "".join(linhas))


def adicionar_documento_lote(nome_arquivo: str, documento: str) -> None:
    """Adiciona um CNS/CPF ao bloco atual, com rollover automático de 99 por folha."""
    caminho = caminho_lote(nome_arquivo)
    doc_limpo = documento.strip().replace(".", "").replace("-", "").replace(" ", "")
    if not doc_limpo:
        raise LoteError("Documento inválido.")

    with TRAVA_LOTES:
        pacientes_no_lote = 0
        ultimo_cabecalho = ""
        linhas = ler_texto_lote(caminho).splitlines() if os.path.exists(caminho) else []
        for linha in reversed(linhas):
            linha_limpa = linha.strip()
            if not linha_limpa:
                continue
            if "PROFISSIONAL:" in linha_limpa.upper():
                ultimo_cabecalho = linha_limpa
                break
            pacientes_no_lote += 1
        if not ultimo_cabecalho:
            # Sem profissional a leitura do lote ignora o paciente, sem avisar
            raise LoteError("O lote deste dia não tem profissional. Escolha o profissional de novo antes de gravar.")

        cabecalho = f"\n{ultimo_cabecalho}\n" if pacientes_no_lote >= 99 else ""
        _acrescentar_ao_lote(caminho, f"{cabecalho}{doc_limpo}\n")


# ── Busca de prontuário nos lotes diários (localizar dia/profissional) ──────
_RE_ARQUIVO_LOTE_DIA = re.compile(r"^\d{2}-\d{2}-\d{4}\.txt$")


def listar_arquivos_lote_dia() -> list[Path]:
    """Lista os arquivos de lote diário (DD-MM-AAAA.txt) na raiz de
    BPA_LOTES_DIR e em qualquer subpasta dela — a raiz sempre tem a produção
    do mês corrente sendo digitado; subpastas guardam arquivo morto de meses
    já fechados (ex: 'junho/', 'julho/', renomeadas/movidas manualmente ao
    virar o mês). Ignora os arquivos de exportação
    BPA_MEDICOS_*/BPA_ENFERMEIROS_* (essa é a saída pro BPA Magnético, não a
    digitação em si). Ordenado do mais recente pro mais antigo.
    """
    pasta = Path(garantir_pasta_lotes())
    achados = []
    for c in pasta.rglob("*.txt"):
        if not _RE_ARQUIVO_LOTE_DIA.match(c.name):
            continue
        try:
            achados.append((datetime.strptime(c.stem, "%d-%m-%Y"), c))
        except ValueError:
            continue  # nome parecido, mas a data não existe (99-99-2026.txt)
    return [c for _, c in sorted(achados, key=lambda a: a[0], reverse=True)]


def buscar_documentos_nos_lotes(documentos: set[str]) -> dict[str, list[dict]]:
    """Varre todos os arquivos de lote diário (raiz + subpastas de arquivo
    morto) procurando por algum dos CPFs em `documentos` e retorna em quais
    dias/profissionais cada um foi digitado — usado pra localizar prontuário
    no arquivo sem abrir cada dia na mão.

    Faz uma única passada por todos os arquivos (independente de quantos
    documentos estão sendo procurados), então é seguro chamar mesmo com
    vários candidatos de uma busca por nome ambígua.

    Retorna {cpf: [{"arquivo", "subpasta", "data", "medico_raw", "cns", "qtd"}, ...]},
    cada lista ordenada do lote mais recente pro mais antigo. `subpasta` vem
    vazia ("") quando o arquivo está na raiz (mês corrente).
    """
    resultado: dict[str, list[dict]] = {d: [] for d in documentos}
    if not documentos:
        return resultado

    pasta_raiz = Path(garantir_pasta_lotes())
    for caminho in listar_arquivos_lote_dia():
        try:
            grupos = ler_arquivo_lote(str(caminho))
        except LoteError:
            continue
        subpasta = "" if caminho.parent == pasta_raiz else caminho.parent.name
        for g in grupos:
            contagem: dict[str, int] = {}
            for d in g["documentos"]:
                if d in documentos:
                    contagem[d] = contagem.get(d, 0) + 1
            for doc, qtd in contagem.items():
                resultado[doc].append({
                    "arquivo": caminho.name, "subpasta": subpasta, "data": g["data"],
                    "medico_raw": g["medico_raw"], "cns": g["cns"], "qtd": qtd,
                })
    return resultado