"""Versão de cada notebook do BPA, versões novas do SIASUS e erros das telas."""
from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import CurrentUser, FaturamentoUser, TIUser
from app.core import erros
from app.core.config import settings
from app.services import notebooks_service, siasus_service

router = APIRouter()


class NotebookInput(BaseModel):
    computador: str = Field(pattern=r"^[A-Za-z0-9 _.-]{1,60}$")
    versao: str = Field(pattern=r"^\d{1,4}\.\d{1,4}\.\d{1,4}$")


@router.post("/notebooks", status_code=204)
async def avisar_versao(dados: NotebookInput, usuario: FaturamentoUser) -> None:
    notebooks_service.registrar(dados.computador, dados.versao)


@router.get("/notebooks")
async def listar_notebooks(usuario: TIUser) -> list[dict]:
    return notebooks_service.listar()


@router.get("/siasus")
def versoes_siasus(usuario: FaturamentoUser) -> dict:
    """BPA Magnético e tabelas mais novos, para o aviso da aba BPA."""
    return siasus_service.para_a_tela(settings.SIASUS_FILE)


class ErroDeTela(BaseModel):
    tela: str = Field(max_length=40, pattern=r"^[A-Za-z0-9_-]*$")
    erro: str = Field(max_length=300)


@router.post("/erros", status_code=204)
async def erro_de_tela(dados: ErroDeTela, usuario: CurrentUser) -> None:
    erros.registrar("tela", f"{dados.tela or '?'} | perfil {usuario.role} | {erros.sem_numeros(dados.erro)}")
