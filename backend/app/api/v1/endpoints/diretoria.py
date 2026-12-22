"""Telas da diretoria (celular) -- só leitura. Ver app/services/diretoria_service.py.

O perfil diretoria acessa /auth e /diretoria, e só LÊ Planilha e Histórico (ver deps.AREAS_FECHADAS);
a TI também entra aqui, pra conferir."""
from fastapi import APIRouter, Body, Query

from app.api.deps import DBSession, DiretoriaUser
from app.core.config import settings
from app.services import diretoria_service, push_service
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


# ── Notificações (Web Push) ──────────────────────────────────────────────────

@router.get("/push/chave")
async def push_chave(_: DiretoriaUser) -> dict:
    """Chave pública VAPID. `ativo` falso: o servidor não tem as chaves e a tela esconde o botão."""
    return {"ativo": push_service.ativo(), "chave": settings.VAPID_PUBLIC_KEY or None}


@router.post("/push/inscricao")
async def push_inscrever(session: DBSession, usuario: DiretoriaUser, sub: dict = Body(...)) -> dict:
    await push_service.inscrever(session, usuario, sub)
    return {"status": "ok"}


@router.post("/push/cancelar")
async def push_cancelar(session: DBSession, usuario: DiretoriaUser, endpoint: str = Body(..., embed=True)) -> dict:
    await push_service.remover(session, usuario, endpoint)
    return {"status": "ok"}


@router.post("/push/teste")
async def push_teste(session: DBSession, usuario: DiretoriaUser) -> dict:
    enviados = await push_service.enviar(
        session, "HMPCF", "Notificações ligadas. Você será avisado quando o movimento passar do normal.",
        usuario_id=usuario.id,
    )
    return {"enviados": enviados}
