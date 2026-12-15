"""Telas da diretoria (celular) -- só leitura. Ver app/services/diretoria_service.py.

O perfil diretoria só acessa /auth e /diretoria (ver deps.barrar_diretoria_fora_da_area);
a TI também entra aqui, pra conferir."""
from fastapi import APIRouter, Query

from app.api.deps import DBSession, DiretoriaUser
from app.services import diretoria_service
from app.services.painel_service import Periodo

router = APIRouter()


@router.get("/painel")
async def painel(session: DBSession, _: DiretoriaUser, periodo: Periodo = Query("hoje")) -> dict:
    """Atendimentos do dia/plantão/mês, movimento por hora, faixa etária, bairros, procedência."""
    return await diretoria_service.painel(session, periodo)


@router.get("/pacientes")
async def buscar_pacientes(
    session: DBSession,
    usuario: DiretoriaUser,
    q: str = Query(..., description="CPF (11 números), SUS (15) ou pelo menos 3 letras do nome"),
) -> dict:
    """Quando o paciente deu entrada (sistema + planilhas desde 2021). Registra na auditoria."""
    return await diretoria_service.buscar_pacientes(session, usuario, q)
