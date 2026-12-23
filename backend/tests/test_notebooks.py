"""Lista de versões dos notebooks do BPA (área da TI)."""
import pytest
from pydantic import ValidationError

from app.api.v1.endpoints.sistema import NotebookInput
from app.core.config import settings
from app.services import notebooks_service


def test_guarda_a_ultima_versao_de_cada_notebook(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PLANILHA_AJUSTES_FILE", str(tmp_path / "ajustes.json"))
    assert notebooks_service.listar() == []
    notebooks_service.registrar("NOTE-2", "2.0.0")
    notebooks_service.registrar("NOTE-1", "2.0.0")
    notebooks_service.registrar("NOTE-1", "2.1.0")
    assert [(n["computador"], n["versao"]) for n in notebooks_service.listar()] == [("NOTE-1", "2.1.0"), ("NOTE-2", "2.0.0")]


def test_lista_nao_cresce_sem_limite(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PLANILHA_AJUSTES_FILE", str(tmp_path / "ajustes.json"))
    for i in range(notebooks_service.MAXIMO + 5):
        notebooks_service.registrar(f"PC-{i}", "2.0.0")
    assert len(notebooks_service.listar()) == notebooks_service.MAXIMO


@pytest.mark.parametrize("computador,versao", [("<script>", "2.0.0"), ("x" * 61, "2.0.0"), ("PC", "qualquer")])
def test_recusa_dado_estranho(computador, versao):
    with pytest.raises(ValidationError):
        NotebookInput(computador=computador, versao=versao)
