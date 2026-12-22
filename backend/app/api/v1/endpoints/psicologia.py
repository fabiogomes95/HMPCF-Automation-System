"""Tela da Psicologia (/psicologia). Perfil psicologia só entra aqui e na troca
de senha (ver deps.AREAS_FECHADAS); a TI entra pra suporte."""
from fastapi import APIRouter, Query

from app.api.deps import DBSession, PsicologiaUser
from app.schemas.psicologia import (
    AtendimentoPsicologiaCreate, AtendimentoPsicologiaOut, AtendimentoPsicologiaUpdate, PacientePsicologia,
)
from app.services.psicologia_service import PsicologiaService

router = APIRouter()


@router.get("/pacientes", response_model=list[PacientePsicologia])
async def buscar_pacientes(session: DBSession, usuario: PsicologiaUser,
                           q: str = Query(..., min_length=1, max_length=80)) -> list[PacientePsicologia]:
    """Nome (3+ letras) ou CPF/Cartão SUS completo. Só os pacientes que a recepção já cadastrou."""
    return await PsicologiaService(session, usuario).buscar_pacientes(q)


@router.get("/pacientes/{paciente_id}", response_model=PacientePsicologia)
async def obter_paciente(paciente_id: int, session: DBSession, usuario: PsicologiaUser) -> PacientePsicologia:
    """CPF, Cartão SUS e endereço do paciente escolhido na lista por nome."""
    return await PsicologiaService(session, usuario).obter_paciente(paciente_id)


@router.get("/atendimentos", response_model=list[AtendimentoPsicologiaOut])
async def listar(session: DBSession, usuario: PsicologiaUser,
                 ano: int = Query(...), mes: int = Query(...)) -> list[AtendimentoPsicologiaOut]:
    return await PsicologiaService(session, usuario).listar_mes(ano, mes)


@router.post("/atendimentos", response_model=AtendimentoPsicologiaOut, status_code=201)
async def criar(dados: AtendimentoPsicologiaCreate, session: DBSession, usuario: PsicologiaUser) -> AtendimentoPsicologiaOut:
    return await PsicologiaService(session, usuario).criar(dados)


@router.put("/atendimentos/{atendimento_id}", response_model=AtendimentoPsicologiaOut)
async def atualizar(atendimento_id: int, dados: AtendimentoPsicologiaUpdate, session: DBSession,
                    usuario: PsicologiaUser) -> AtendimentoPsicologiaOut:
    return await PsicologiaService(session, usuario).atualizar(atendimento_id, dados)


@router.delete("/atendimentos/{atendimento_id}", status_code=204)
async def remover(atendimento_id: int, session: DBSession, usuario: PsicologiaUser) -> None:
    await PsicologiaService(session, usuario).remover(atendimento_id)
