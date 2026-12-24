"""Botão "Atualizar" da aba BPA: diz se há versão nova e dispara a atualização.

Quem troca o código é o reiniciar_bpa.ps1, num processo à parte e sem janela,
porque ele precisa fechar este BPA antes."""
import hashlib
import os
import subprocess
import sys
from datetime import datetime

from bpa_local import config

RAIZ = config.BASE.parent
_SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _git(*args, timeout=10) -> str:
    r = subprocess.run(["git", "-C", str(RAIZ), *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout,
                       creationflags=_SEM_JANELA, check=True)
    return r.stdout.strip()


def _versao() -> str:
    try:
        return _git("log", "-1", "--format=%h")
    except Exception:
        return ""


# Do processo que está no ar: a tela sabe que o BPA voltou quando "inicio" muda
VERSAO = _versao()
INICIO = datetime.now().isoformat()
_ARQ = RAIZ / "VERSAO"
NUMERO = _ARQ.read_text(encoding="utf-8").strip() if _ARQ.exists() else ""


def _instalador_pendente() -> bool:
    """O instalar.ps1 anota em instalado.log qual versão dele já rodou neste PC."""
    instalar, marca = config.BASE / "instalar.ps1", config.BASE / "instalado.log"
    if not instalar.exists():
        return False
    feito = marca.read_text(encoding="utf-8-sig", errors="ignore").strip() if marca.exists() else ""
    return feito.upper() != hashlib.sha256(instalar.read_bytes()).hexdigest().upper()


def _numero(texto: str) -> tuple:
    try:
        return tuple(int(p) for p in texto.strip().split("."))
    except ValueError:
        return (0,)


# Títulos do changelog -> lista mostrada no botão. Os do Keep a Changelog
# convivem com os antigos: cada notebook lê o changelog novo com o código velho.
_SECOES = {"Novidades": "novidades", "Correções": "correcoes",
           "Adicionado": "novidades", "Alterado": "novidades", "Removido": "novidades",
           "Corrigido": "correcoes"}


def notas(changelog: str, depois_de: str) -> dict:
    """Junta as novidades e correções das versões mais novas que `depois_de`."""
    saida = {"novidades": [], "correcoes": []}
    nova, lista = False, None
    for linha in changelog.splitlines():
        if linha.startswith("## "):
            nova, lista = _numero(linha[3:].split()[0].strip("[]")) > _numero(depois_de), None
        elif linha.startswith("### "):
            lista = _SECOES.get(linha[4:].strip())
        elif nova and lista and linha.startswith("- "):
            saida[lista].append(linha[2:].strip())
    return saida


def verificar() -> dict:
    try:
        # sem capturar a saída: com rede ruim o prazo vale mesmo
        subprocess.run(["git", "-C", str(RAIZ), "fetch", "--quiet", "origin", "main"], timeout=20, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=_SEM_JANELA,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"})
        novas = int(_git("rev-list", "--count", "HEAD..origin/main"))
        mudou = bool(novas) and bool(_git("diff", "--name-only", "HEAD", "origin/main", "--", "bpa/instalar.ps1"))
        novidades, numero = {"novidades": [], "correcoes": []}, NUMERO
        if novas:
            novidades = notas(_git("show", "origin/main:CHANGELOG.md"), NUMERO)
            numero = _git("show", "origin/main:VERSAO")
    except Exception:
        return {"ok": False, "erro": "Não consegui falar com o GitHub. Confira a internet deste notebook."}
    return {"ok": True, "novas": novas, "instalar": mudou or _instalador_pendente(), "notas": novidades,
            "numero": NUMERO, "numero_novo": numero}


def aplicar(instalar: bool, extras: tuple = ()) -> None:
    if sys.platform != "win32":
        return
    with open(config.BASE / "atualizacao_botao.log", "w", encoding="utf-8") as log:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(config.BASE / "reiniciar_bpa.ps1"),
             *(["-Instalar"] if instalar else []), *extras],
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            creationflags=_SEM_JANELA | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))


def ultimo_aviso() -> str:
    """Última linha de hoje do atualizacao.log (por que não atualizou)."""
    log = config.BASE / "atualizacao.log"
    if not log.exists():
        return ""
    linhas = log.read_text(encoding="utf-8-sig", errors="ignore").splitlines()
    hoje = datetime.now().strftime("%Y-%m-%d")
    return linhas[-1][21:] if linhas and linhas[-1].startswith(hoje) else ""
