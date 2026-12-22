"""Os dois processos do backend gravam o mesmo arquivo de ajustes da Planilha:
um não pode apagar o que o outro acabou de salvar."""
import multiprocessing as mp
from datetime import date

from app.services import planilha_ajustes_service as ajustes


def _gravar_varios(arquivo: str, turno: str) -> None:
    from app.core.config import settings
    settings.PLANILHA_AJUSTES_FILE = arquivo
    for dia in range(1, 26):
        ajustes.salvar(date(date.today().year, date.today().month, dia), turno, [dia], {})


def test_dois_processos_nao_perdem_ajustes(tmp_path, monkeypatch):
    arquivo = str(tmp_path / "ajustes.json")
    monkeypatch.setattr(ajustes.settings, "PLANILHA_AJUSTES_FILE", arquivo)
    processos = [mp.Process(target=_gravar_varios, args=(arquivo, t)) for t in ("DIURNO", "NOTURNO")]
    for p in processos:
        p.start()
    for p in processos:
        p.join(60)
    assert [p.exitcode for p in processos] == [0, 0]
    assert len(ajustes.do_mes(date.today().year, date.today().month)) == 50
