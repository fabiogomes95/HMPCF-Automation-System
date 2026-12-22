"""Aba Histórico (antes "Entradas"; recepção, faturamento, TI e, só consultando, a diretoria): em que dias o paciente deu entrada, no
sistema e/ou nas planilhas manuais — ver app/services/entradas_service.py."""
from fastapi import APIRouter, Query

from app.api.deps import ConsultaUser, DBSession, PeloTailscale, TIUser
from app.services import diretoria_service, entradas_service, importacao_planilhas_service
from app.services.entradas_service import Fonte

router = APIRouter()


@router.get("")
async def buscar_entradas(
    session: DBSession,
    usuario: ConsultaUser,
    externo: PeloTailscale,
    q: str = Query(..., description="CPF, SUS ou nome"),
    fonte: Fonte = Query("ambos"),
) -> dict:
    """Registra na auditoria quem foi consultado."""
    resultado = await entradas_service.buscar(session, q, fonte)
    await entradas_service.registrar_consultas(session, usuario, resultado)
    return diretoria_service.mascarar_historico(resultado) if externo else resultado


@router.get("/planilhas")
async def resumo_planilhas(session: DBSession, _: ConsultaUser) -> dict:
    """Quantas entradas das planilhas estão carregadas, de quando a quando."""
    return await entradas_service.resumo_planilhas(session)


@router.get("/planilhas/importacao")
async def situacao_importacao(_: TIUser) -> dict:
    """Se a reimportação está rodando, e o log dela."""
    return importacao_planilhas_service.situacao()


@router.post("/planilhas/importacao")
async def reimportar_planilhas(usuario: TIUser) -> dict:
    """Relê todas as planilhas da pasta (planilha nova ou corrigida). Só TI."""
    return importacao_planilhas_service.iniciar(usuario.username)
