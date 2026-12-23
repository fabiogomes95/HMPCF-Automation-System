"""Registro de erros em arquivo: quando, em que rota ou tela e o que quebrou.

NUNCA grava a mensagem do erro do servidor nem o endereço com os parâmetros:
os dois podem trazer dado de paciente (o SQLAlchemy, por exemplo, repete os
valores da consulta). Só o tipo do erro e as linhas do código."""
import logging
import re
import traceback
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.core.config import settings

log = logging.getLogger("uvicorn.error")
_FUSO = ZoneInfo("America/Sao_Paulo")


def sem_numeros(texto: str) -> str:
    """Tira CPF, SUS, telefone e afins (5 dígitos ou mais, com ou sem pontuação)."""
    return re.sub(r"\d(?:[.\-/ ]?\d){4,}", "#", texto)


def onde(e: BaseException) -> str:
    """'arquivo:linha função' das últimas chamadas, do código do sistema."""
    linhas = traceback.extract_tb(e.__traceback__)
    nossas = [f for f in linhas if "site-packages" not in f.filename] or linhas
    return " < ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in reversed(nossas[-4:]))


def registrar(origem: str, texto: str) -> None:
    """Um arquivo por mês. Falhar aqui nunca pode atrapalhar quem está usando."""
    try:
        agora = datetime.now(_FUSO)
        pasta = Path(settings.ERROS_DIR)
        pasta.mkdir(parents=True, exist_ok=True)
        linha = " ".join(texto.split())[:500]
        with (pasta / f"erros-{agora:%Y-%m}.log").open("a", encoding="utf-8") as f:
            f.write(f"{agora:%d/%m/%Y %H:%M:%S} | {origem} | {linha}\n")
    except OSError:
        log.warning("Não consegui gravar o registro de erros")
