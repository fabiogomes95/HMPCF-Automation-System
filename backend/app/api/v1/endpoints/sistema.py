"""Versão do sistema em cada notebook do BPA."""
from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import FaturamentoUser, TIUser
from app.services import notebooks_service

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
