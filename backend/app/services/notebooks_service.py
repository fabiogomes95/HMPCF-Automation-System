"""Em que versão está cada notebook do BPA. A aba BPA avisa quando abre; fica num
arquivo ao lado dos ajustes da Planilha, sem tabela (não há dado de paciente)."""
import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.services.planilha_ajustes_service import insistir

MAXIMO = 30  # nome de computador vem do navegador: a lista não cresce sem limite


def _arquivo() -> Path:
    return Path(settings.PLANILHA_AJUSTES_FILE).parent / "notebooks_bpa.json"


def _ler() -> dict:
    try:
        dados = json.loads(insistir(lambda: _arquivo().read_text(encoding="utf-8")))
        return dados if isinstance(dados, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def registrar(computador: str, versao: str) -> None:
    dados = _ler()
    dados[computador] = {"versao": versao,
                         "visto_em": datetime.now(ZoneInfo("America/Sao_Paulo")).isoformat(timespec="seconds")}
    recentes = sorted(dados.items(), key=lambda i: i[1]["visto_em"], reverse=True)[:MAXIMO]
    arq = _arquivo()
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_name(f"notebooks_bpa.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(dict(recentes), ensure_ascii=False), encoding="utf-8")
    insistir(lambda: os.replace(tmp, arq))


def listar() -> list[dict]:
    return [{"computador": nome, **info} for nome, info in sorted(_ler().items())]
