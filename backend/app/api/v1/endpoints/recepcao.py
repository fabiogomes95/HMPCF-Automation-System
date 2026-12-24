"""Rotas dos atendimentos da recepção. As regras ficam em RecepcaoService."""
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field

from app.api.deps import CurrentUser, DBSession, FaturamentoUser, PeloTailscale, RecepcaoOuTIUser, TIUser
from app.core.exceptions import ValidationError
from app.models.usuario import Usuario
from app.schemas.common import PaginatedResponse
from app.schemas.recepcao import (
    PacienteAgrupadoResponse,
    PlanilhaMensalResponse,
    RecepcaoCreate,
    RecepcaoListResponse,
    RecepcaoResponse,
    RecepcaoUpdate,
)
from app.services import planilha_ajustes_service
from app.services import diretoria_service
from app.services.auditoria_service import AuditoriaService
from app.services.conferencia_planilha_service import TAMANHO_MAXIMO, ConferenciaPlanilhaService
from app.services.recepcao_service import RecepcaoService

router = APIRouter()


def _svc(session: DBSession, usuario: Usuario) -> RecepcaoService:
    return RecepcaoService(session, usuario)


@router.get(
    "/",
    response_model=PaginatedResponse[RecepcaoListResponse],
    summary="Listar atendimentos (recentes primeiro, com busca opcional)",
)
async def listar_atendimentos(
    session: DBSession,
    usuario: CurrentUser,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: Optional[str] = Query(None, description="Busca por nome ou CPF do paciente"),
) -> PaginatedResponse[RecepcaoListResponse]:
    return await _svc(session, usuario).listar(page=page, page_size=page_size, q=q)


@router.get(
    "/pacientes/agrupado",
    response_model=PaginatedResponse[PacienteAgrupadoResponse],
    summary="Buscar pacientes únicos agrupados com total de entradas",
)
async def buscar_pacientes_agrupados(
    session: DBSession,
    usuario: CurrentUser,
    q: str = Query(..., min_length=3, description="Busca por nome, CPF ou CNS"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> PaginatedResponse[PacienteAgrupadoResponse]:
    return await _svc(session, usuario).listar_agrupado(page=page, page_size=page_size, q=q)


@router.get(
    "/recentes",
    response_model=PaginatedResponse[RecepcaoListResponse],
    summary="Últimos atendimentos registrados",
)
async def atendimentos_recentes(
    session: DBSession,
    usuario: CurrentUser,
    page_size: int = Query(10, ge=1, le=50),
) -> PaginatedResponse[RecepcaoListResponse]:
    return await _svc(session, usuario).listar_recentes(page=1, page_size=page_size)


@router.get(
    "/paciente/{paciente_id}",
    response_model=PaginatedResponse[RecepcaoListResponse],
    summary="Histórico de atendimentos de um paciente",
)
async def atendimentos_do_paciente(
    paciente_id: int,
    session: DBSession,
    usuario: CurrentUser,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> PaginatedResponse[RecepcaoListResponse]:
    return await _svc(session, usuario).listar_por_paciente(
        paciente_id=paciente_id, page=page, page_size=page_size
    )


@router.get(
    "/planilha",
    response_model=PlanilhaMensalResponse,
    summary="Relatório mensal estilo planilha, separado por turno (diurno/noturno)",
)
async def planilha_mensal(
    session: DBSession,
    usuario: CurrentUser,
    externo: PeloTailscale,
    ano: int = Query(..., ge=2020, le=2100),
    mes: int = Query(..., ge=1, le=12),
) -> PlanilhaMensalResponse:
    planilha = await _svc(session, usuario).planilha_mensal(ano=ano, mes=mes)
    return diretoria_service.mascarar_planilha(planilha) if externo else planilha


@router.get(
    "/planilha/plantao",
    response_model=PlanilhaMensalResponse,
    summary="Planilha de um único plantão (refresh rápido da tela)",
)
async def planilha_plantao(
    session: DBSession,
    usuario: CurrentUser,
    externo: PeloTailscale,
    dia: date = Query(..., description="Dia de referência do plantão (YYYY-MM-DD)"),
    turno: Literal["DIURNO", "NOTURNO"] = Query(...),
) -> PlanilhaMensalResponse:
    planilha = await _svc(session, usuario).planilha_plantao(dia=dia, turno=turno)
    return diretoria_service.mascarar_planilha(planilha) if externo else planilha


class AjustesPlantao(BaseModel):
    ordem: list[int] = Field(default_factory=list, max_length=2000)
    horas: dict[str, str] = Field(default_factory=dict)


@router.get(
    "/planilha/ajustes",
    summary="Ordem/hora ajustadas à mão na planilha do mês (só visual, fora do banco)",
)
async def planilha_ajustes(
    _: CurrentUser,
    ano: int = Query(..., ge=2020, le=2100),
    mes: int = Query(..., ge=1, le=12),
) -> dict:
    return planilha_ajustes_service.do_mes(ano, mes)


@router.put(
    "/planilha/ajustes",
    summary="Grava a ordem/hora ajustadas de um plantão (vazio = volta ao automático)",
)
async def salvar_planilha_ajustes(
    body: AjustesPlantao,
    session: DBSession,
    usuario: RecepcaoOuTIUser,
    dia: date = Query(...),
    turno: Literal["DIURNO", "NOTURNO"] = Query(...),
) -> dict:
    antes = planilha_ajustes_service.do_plantao(dia, turno)
    depois = planilha_ajustes_service.salvar(dia, turno, body.ordem, body.horas)
    campos = planilha_ajustes_service.campos_mudados(antes, depois)
    if campos:
        # recurso_id = o dia do plantão (AAAAMMDD); o turno vai junto nos campos
        await AuditoriaService(session).registrar(
            usuario, "atualizar", "planilha", int(dia.strftime("%Y%m%d")),
            [f"plantao_{turno.lower()}", *campos],
        )
    return depois


@router.get(
    "/{atendimento_id}",
    response_model=RecepcaoResponse,
    summary="Detalhe completo da ficha de atendimento",
)
async def obter_atendimento(
    atendimento_id: int,
    session: DBSession,
    usuario: CurrentUser,
) -> RecepcaoResponse:
    return await _svc(session, usuario).obter(atendimento_id)


@router.post(
    "/",
    response_model=RecepcaoResponse,
    status_code=201,
    summary="Registrar novo atendimento",
)
async def criar_atendimento(
    data: RecepcaoCreate,
    session: DBSession,
    usuario: CurrentUser,
) -> RecepcaoResponse:
    return await _svc(session, usuario).criar(data)


@router.put(
    "/{atendimento_id}",
    response_model=RecepcaoResponse,
    summary="Atualizar ficha de atendimento",
)
async def atualizar_atendimento(
    atendimento_id: int,
    data: RecepcaoUpdate,
    session: DBSession,
    usuario: CurrentUser,
) -> RecepcaoResponse:
    return await _svc(session, usuario).atualizar(atendimento_id, data)


@router.delete(
    "/{atendimento_id}/repetido",
    status_code=204,
    summary="Remover atendimento repetido (recepção e TI; só aceita duplicata)",
)
async def remover_atendimento_repetido(
    atendimento_id: int,
    session: DBSession,
    usuario: CurrentUser,
) -> None:
    await _svc(session, usuario).remover_repetido(atendimento_id)


@router.post(
    "/conferencia-planilha",
    summary="Confere a planilha da recepção (.xlsx no corpo) e lança o que faltou no sistema",
)
async def conferencia_planilha(
    request: Request,
    session: DBSession,
    usuario: FaturamentoUser,
    abas: Optional[list[str]] = Query(None, description="Abas de mês a conferir (padrão: as duas últimas)"),
    aplicar: bool = Query(False, description="False = só confere; True = cadastra e lança"),
) -> dict:
    """O arquivo vai cru no corpo (application/octet-stream) -- evita depender
    de python-multipart só pra isso. Ver ConferenciaPlanilhaService."""
    # Recusa antes de ler: o limite do service só vale depois do arquivo inteiro na memória
    if int(request.headers.get("content-length") or 0) > TAMANHO_MAXIMO:
        raise ValidationError("Planilha grande demais (máx. 60 MB).")
    conteudo = await request.body()
    return await ConferenciaPlanilhaService(session, usuario).executar(conteudo, abas, aplicar)
