"""Consulta da auditoria. Só a TI acessa."""
from datetime import date, datetime, time, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

import re

from fastapi import APIRouter, Query
from sqlalchemy import and_, or_, select

from app.api.deps import TIUser, DBSession
from app.models.atendimento_psicologia import AtendimentoPsicologia
from app.models.log_auditoria import LogAuditoria
from app.models.recepcao_atendimento import RecepcaoAtendimento
from app.models.usuario import Usuario
from app.repositories.log_auditoria_repository import LogAuditoriaRepository
from app.repositories.paciente_repository import PacienteRepository
from app.schemas.common import PaginatedResponse
from app.schemas.log_auditoria import LogAuditoriaResponse

router = APIRouter()

_FUSO = ZoneInfo("America/Sao_Paulo")


@router.get("/", response_model=PaginatedResponse[LogAuditoriaResponse])
async def listar_auditoria(
    session: DBSession,
    usuario: TIUser,
    recurso: Optional[str] = Query(None, description="Filtra por 'paciente' ou 'atendimento'"),
    recurso_id: Optional[int] = Query(None),
    acao: Optional[str] = Query(None, description="'criar', 'atualizar', 'remover', 'consultar' ou 'buscar_doc'"),
    paciente_documento: Optional[str] = Query(
        None, description="CPF ou CNS: tudo sobre esse paciente (consultas, cadastro e atendimentos dele)",
    ),
    usuario_username: Optional[str] = Query(None, description="Parte do login de quem fez"),
    desde: Optional[date] = Query(None, description="Data inicial (inclusive), horário de Brasília"),
    ate: Optional[date] = Query(None, description="Data final (inclusive), horário de Brasília"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> PaginatedResponse[LogAuditoriaResponse]:
    repo = LogAuditoriaRepository(session)
    filtros = []
    if recurso:
        filtros.append(LogAuditoria.recurso == recurso)
    if recurso_id is not None:
        filtros.append(LogAuditoria.recurso_id == recurso_id)
    if acao:
        filtros.append(LogAuditoria.acao == acao)
    documento = re.sub(r"\D", "", paciente_documento or "")
    if documento:
        paciente = await PacienteRepository(session).get_by_documento(documento)
        if paciente is None:
            return PaginatedResponse(items=[], total=0, page=page, page_size=page_size, pages=1)
        atendimentos_dele = select(RecepcaoAtendimento.id).where(RecepcaoAtendimento.paciente_id == paciente.id)
        psicologia_dele = select(AtendimentoPsicologia.id).where(AtendimentoPsicologia.paciente_id == paciente.id)
        filtros.append(or_(
            and_(LogAuditoria.recurso == "psicologia", LogAuditoria.recurso_id.in_(psicologia_dele)),
            and_(LogAuditoria.recurso == "psicologia_paciente", LogAuditoria.recurso_id == paciente.id),
            and_(LogAuditoria.recurso == "paciente", LogAuditoria.recurso_id == paciente.id),
            and_(LogAuditoria.recurso == "atendimento", LogAuditoria.recurso_id.in_(atendimentos_dele)),
        ))
    if usuario_username and usuario_username.strip():
        filtros.append(LogAuditoria.usuario_username.ilike(f"%{usuario_username.strip()}%"))
    if desde:
        filtros.append(LogAuditoria.criado_em >= datetime.combine(desde, time.min, tzinfo=_FUSO))
    if ate:
        filtros.append(LogAuditoria.criado_em < datetime.combine(ate + timedelta(days=1), time.min, tzinfo=_FUSO))

    offset = (page - 1) * page_size
    items = await repo.list(
        *filtros, limit=page_size, offset=offset, order_by=LogAuditoria.criado_em.desc()
    )
    total = await repo.count(*filtros)
    pages = max(1, (total + page_size - 1) // page_size)
    # tipo do login (pc/pessoa) -- uma consulta só pros logins da página
    ids = {log.usuario_id for log in items if log.usuario_id is not None}
    tipos = dict((await session.execute(select(Usuario.id, Usuario.tipo).where(Usuario.id.in_(ids)))).all()) if ids else {}
    respostas = []
    for log in items:
        r = LogAuditoriaResponse.model_validate(log)
        r.usuario_tipo = tipos.get(log.usuario_id)
        respostas.append(r)
    return PaginatedResponse(
        items=respostas,
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )
