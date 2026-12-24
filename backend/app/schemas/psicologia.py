"""Dados da Psicologia."""
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator

from app.schemas.common import BaseSchema

_FUSO = ZoneInfo("America/Sao_Paulo")


def _hora_do_hospital(v: Optional[datetime]) -> Optional[datetime]:
    # Hora sem fuso vinda da tela é sempre a do hospital (igual à Recepção).
    return v.replace(tzinfo=_FUSO) if v is not None and v.tzinfo is None else v


def _texto(v: Optional[str]) -> Optional[str]:
    v = (v or "").strip()
    return v or None


class PacientePsicologia(BaseSchema):
    """Só o que a Psicologia usa no BPA-I dela: nome, CPF, nascimento, Cartão
    SUS e endereço (o perfil só é usado dentro do hospital). A busca por
    documento e cada atendimento ficam na Auditoria."""
    id: int
    nome: Optional[str] = None
    num_cpf: Optional[str] = None
    cns: Optional[str] = None
    dtnasc: Optional[str] = None  # AAAAMMDD, como no cadastro
    logpcn: Optional[str] = None
    numpcn: Optional[str] = None
    bairro_pcnte: Optional[str] = None
    cidade: Optional[str] = None
    estado: Optional[str] = None
    ceppcn: Optional[str] = None


class AtendimentoPsicologiaCreate(BaseSchema):
    paciente_id: int
    data_atendimento: Optional[datetime] = None  # vazio = agora
    tipo: Optional[str] = Field(None, max_length=60)
    observacao: Optional[str] = Field(None, max_length=300)

    @field_validator("data_atendimento")
    @classmethod
    def _fuso(cls, v):
        return _hora_do_hospital(v)

    @field_validator("tipo", "observacao")
    @classmethod
    def _limpa(cls, v):
        return _texto(v)


class AtendimentoPsicologiaUpdate(BaseSchema):
    data_atendimento: Optional[datetime] = None
    tipo: Optional[str] = Field(None, max_length=60)
    observacao: Optional[str] = Field(None, max_length=300)

    @field_validator("data_atendimento")
    @classmethod
    def _fuso(cls, v):
        return _hora_do_hospital(v)


class AtendimentoPsicologiaOut(BaseSchema):
    id: int
    paciente: PacientePsicologia
    data_atendimento: datetime
    tipo: Optional[str] = None
    observacao: Optional[str] = None
    registrado_por: Optional[str] = None
