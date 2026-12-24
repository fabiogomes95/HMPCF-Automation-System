"""Notificações no celular da diretoria (Web Push).

Só funciona com o sistema aberto por HTTPS e, no iPhone, pelo ícone da tela
inicial (iOS 16.4+). Sem as chaves VAPID no .env tudo aqui fica desligado:
`ativo()` é falso, a tela não oferece o botão e o alerta não roda.

O alerta automático compara o dia com a média do mesmo dia da semana na mesma
hora (diretoria_service.media_mesmo_dia_semana) e avisa uma vez por dia.
"""
import json
import logging
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.exceptions import ValidationError
from app.models.push_inscricao import PushInscricao
from app.models.usuario import Usuario
from app.services.painel_service import _FUSO, _contar, _meia_noite

log = logging.getLogger("uvicorn.error")

DIAS_SEMANA = ["segundas", "terças", "quartas", "quintas", "sextas", "sábados", "domingos"]


def ativo() -> bool:
    return bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY)


async def inscrever(session: AsyncSession, usuario: Usuario, sub: dict) -> None:
    endpoint = str(sub.get("endpoint") or "").strip()
    keys = sub.get("keys") if isinstance(sub.get("keys"), dict) else {}
    chaves_ok = all(isinstance(keys.get(nome), str) and 0 < len(keys[nome]) <= limite
                    for nome, limite in (("p256dh", 200), ("auth", 100)))  # tamanhos das colunas
    if not endpoint.startswith("https://") or not chaves_ok:
        raise ValidationError("Inscrição de notificação inválida")
    existente = (await session.execute(
        select(PushInscricao).where(PushInscricao.endpoint == endpoint)
    )).scalar_one_or_none()
    if existente:  # o mesmo aparelho pode trocar de login: fica com o atual
        existente.usuario_id, existente.p256dh, existente.auth = usuario.id, keys["p256dh"], keys["auth"]
    else:
        session.add(PushInscricao(usuario_id=usuario.id, endpoint=endpoint,
                                  p256dh=keys["p256dh"], auth=keys["auth"]))
    await session.flush()


async def remover(session: AsyncSession, usuario: Usuario, endpoint: str) -> None:
    await session.execute(delete(PushInscricao).where(
        PushInscricao.endpoint == endpoint, PushInscricao.usuario_id == usuario.id))


def _enviar_um(inscricao: PushInscricao, payload: str) -> Optional[int]:
    """Manda pra um aparelho. Devolve o status HTTP quando o serviço recusa."""
    from pywebpush import WebPushException, webpush  # só carrega quando usado

    try:
        webpush(
            subscription_info={"endpoint": inscricao.endpoint,
                               "keys": {"p256dh": inscricao.p256dh, "auth": inscricao.auth}},
            data=payload,
            vapid_private_key=settings.VAPID_PRIVATE_KEY,
            vapid_claims={"sub": settings.VAPID_CONTATO},
            ttl=6 * 60 * 60,
            timeout=10,
        )
        return None
    except WebPushException as exc:
        return exc.response.status_code if exc.response is not None else 0
    except Exception as exc:  # sem internet, prazo esgotado: os outros aparelhos ainda recebem
        log.warning("Push: falha ao enviar (%s)", type(exc).__name__)
        return 0


async def enviar(session: AsyncSession, titulo: str, corpo: str,
                 usuario_id: Optional[int] = None) -> int:
    """Manda pra todos os aparelhos inscritos (ou só os de um usuário).
    Aparelho que o serviço diz não existir mais (404/410) sai da tabela.
    Devolve quantos receberam."""
    if not ativo():
        return 0
    consulta = select(PushInscricao)
    if usuario_id is not None:
        consulta = consulta.where(PushInscricao.usuario_id == usuario_id)
    inscricoes = list((await session.execute(consulta)).scalars().all())
    payload = json.dumps({"title": titulo, "body": corpo, "url": "/"}, ensure_ascii=False)
    enviados = 0
    for i in inscricoes:
        status = await run_in_threadpool(_enviar_um, i, payload)
        if status in (404, 410):
            await session.delete(i)
        elif status is None:
            enviados += 1
        else:
            log.warning("Push: serviço recusou (HTTP %s) pro usuário %s", status, i.usuario_id)
    await session.flush()
    return enviados


# ── Alerta de movimento ──────────────────────────────────────────────────────

def _marca(dia: date) -> Path:
    pasta = settings.ALERTA_MARCA_DIR or Path(settings.PLANILHA_AJUSTES_FILE).parent
    return Path(pasta) / f"alerta_movimento_{dia.isoformat()}"


def _reservar(dia: date) -> bool:
    """Um aviso por dia. Criar o arquivo é atômico: dos dois processos do
    backend (8001 e 8443), só um consegue."""
    marca = _marca(dia)
    marca.parent.mkdir(parents=True, exist_ok=True)
    for velha in marca.parent.glob("alerta_movimento_*"):
        if velha.name != marca.name:
            velha.unlink(missing_ok=True)
    try:
        marca.touch(exist_ok=False)
    except FileExistsError:
        return False
    return True


def mensagem_alerta(hoje: int, media: Optional[float], semanas: int, agora: datetime) -> Optional[str]:
    """Texto do alerta, ou None se o movimento está normal."""
    if media is None or semanas < 2 or hoje < settings.ALERTA_MOVIMENTO_MIN:
        return None
    if not (settings.ALERTA_HORA_INICIO <= agora.hour < settings.ALERTA_HORA_FIM):
        return None
    if media > 0 and hoje < media * (1 + settings.ALERTA_MOVIMENTO_PCT / 100):
        return None
    acima = f"{round((hoje - media) / media * 100):d}% acima" if media > 0 else "acima"
    media_txt = f"{media:.1f}".rstrip("0").rstrip(".").replace(".", ",")
    return (f"{hoje} atendimentos até {agora:%H:%M}, {acima} da média das últimas "
            f"{DIAS_SEMANA[agora.weekday()]} ({media_txt}).")


async def checar_movimento(session: AsyncSession) -> bool:
    """Roda a cada 15 min (main.py). True se mandou o alerta."""
    from app.services.diretoria_service import media_mesmo_dia_semana  # evita import circular

    agora = datetime.now(_FUSO)
    if not ativo() or _marca(agora.date()).exists():
        return False
    hoje = await _contar(session, _meia_noite(agora.date()), agora)
    base = await media_mesmo_dia_semana(session, agora)
    texto = mensagem_alerta(hoje, base["media"], base["semanas"], agora)
    if not texto or not _reservar(agora.date()):
        return False
    await enviar(session, "Movimento acima do normal", texto)
    return True
