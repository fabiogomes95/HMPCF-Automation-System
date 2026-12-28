"""Avisa quando sai versão nova do BPA Magnético ou das tabelas (BDSIA).

A fonte é o espelho do DATASUS mantido por Renato no GitHub (RenatoKR/SIASUS),
atualizado uma vez por dia. Quem consulta é o monitor (scripts/servidor/monitor.py,
um processo só), de hora em hora; o resultado fica em SIASUS_FILE e a aba BPA lê
dali. Só biblioteca padrão no que o monitor usa.

Das tabelas valem as duas competências mais novas: no começo do mês sai a nova
enquanto a anterior ainda está sendo fechada.
"""
import json
import os
import re
import time
import urllib.request
from datetime import datetime
from pathlib import Path

REPOSITORIO = "https://github.com/RenatoKR/SIASUS"
API = "https://api.github.com/repos/RenatoKR/SIASUS/git/trees/main?recursive=1"
# Só entra nome neste formato: ele vira link na tela do faturamento.
_RE_BPA = re.compile(r"^bpa/(BPAMAG(\d{2})(\d{2})\.exe)$", re.IGNORECASE)
_RE_BDSIA = re.compile(r"^bdsia/(BDSIA(20\d{2})(0[1-9]|1[0-2])([a-z]?)\.exe)$", re.IGNORECASE)
COMPETENCIAS = 2


def consultar() -> list[str]:
    """Caminhos dos arquivos do espelho. Levanta exceção sem internet."""
    pedido = urllib.request.Request(API, headers={"User-Agent": "HMPCF", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(pedido, timeout=20) as r:
        return [str(i.get("path", "")) for i in json.load(r)["tree"]]


def interpretar(caminhos: list[str]) -> dict[str, dict]:
    """{chave: item}: "bpa" com a versão mais nova e uma chave "AAAAMM" por
    competência, com a revisão mais nova. Nome fora do formato é ignorado."""
    itens: dict[str, dict] = {}
    for caminho in caminhos:
        if m := _RE_BPA.match(caminho):
            chave, ordem = "bpa", m[2] + m[3]
            rotulo = f"BPA Magnético versão {m[2]}.{m[3]}"
        elif m := _RE_BDSIA.match(caminho):
            chave, ordem = m[2] + m[3], m[4].lower()
            rotulo = f"Tabelas BDSIA {m[3]}/{m[2]}" + (f" (revisão {ordem})" if ordem else "")
        else:
            continue
        if chave not in itens or ordem > itens[chave]["ordem"]:
            itens[chave] = {"arquivo": m[1], "ordem": ordem, "rotulo": rotulo,
                            "link": f"{REPOSITORIO}/raw/main/{caminho}"}
    return itens


def comparar(antes: dict[str, dict], agora: dict[str, dict], quando: str) -> tuple[dict[str, dict], list[dict]]:
    """(situação nova, itens que saíram). Nunca anda para trás: o espelho às
    vezes perde um arquivo por um dia, e a volta dele não é novidade."""
    recentes = sorted((c for c in {*antes, *agora} if c != "bpa"), reverse=True)[:COMPETENCIAS]
    situacao, novos = {}, []
    for chave in ["bpa", *recentes]:
        velho, atual = antes.get(chave), agora.get(chave)
        if atual and (velho is None or atual["ordem"] > velho["ordem"]):
            # Na primeira vez a competência anterior entra só como ponto de partida
            avisar = bool(antes) or chave in ("bpa", recentes[0])
            situacao[chave] = {**atual, "desde": quando, "avisar": avisar}
            novos.append(situacao[chave])
        elif velho:
            situacao[chave] = velho
    return situacao, novos


def ler(arquivo: str | Path) -> dict:
    for espera in (0.05, 0.2, None):
        try:
            dados = json.loads(Path(arquivo).read_text(encoding="utf-8"))
            return dados if isinstance(dados, dict) else {}
        except PermissionError:  # o Windows recusa enquanto o outro processo troca o arquivo
            if espera is None:
                raise
            time.sleep(espera)
        except (FileNotFoundError, ValueError):
            return {}
    return {}


def _gravar(arquivo: Path, dados: dict) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    tmp = arquivo.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, arquivo)


def atualizar(arquivo: str | Path, agora: datetime) -> str | None:
    """Consulta, grava e devolve o texto do aviso (None se nada mudou)."""
    achados = interpretar(consultar())
    if "bpa" not in achados or len(achados) < 2:
        raise ValueError("o espelho do SIASUS não tem os arquivos esperados")
    antes = ler(arquivo).get("itens") or {}
    quando = agora.isoformat(timespec="seconds")
    situacao, novos = comparar(antes, achados, quando)
    _gravar(Path(arquivo), {"itens": situacao, "conferido_em": quando})
    if not novos:
        return None
    lista = "\n".join(f"• {i['rotulo']}: {i['arquivo']}" for i in novos)
    if not antes:
        return f"👀 HMPCF: vigiando as versões do BPA e das tabelas. Hoje as mais novas são:\n{lista}"
    return f"🆕 HMPCF: saiu versão nova para o faturamento:\n{lista}\nBaixar: {REPOSITORIO}"


def dias_sem_conferir(arquivo: str | Path, agora: datetime) -> int | None:
    """Dias desde a última consulta que deu certo (None se nunca deu)."""
    try:
        return (agora - datetime.fromisoformat(ler(arquivo)["conferido_em"])).days
    except (KeyError, ValueError, TypeError):
        return None


def para_a_tela(arquivo: str | Path) -> dict:
    dados = ler(arquivo)
    return {
        "conferido_em": dados.get("conferido_em"),
        "itens": [{k: i[k] for k in ("arquivo", "rotulo", "link", "desde")}
                  for i in (dados.get("itens") or {}).values() if i.get("avisar")],
    }
