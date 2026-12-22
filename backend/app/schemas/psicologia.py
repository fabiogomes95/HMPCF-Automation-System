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


def mascarar_cpf(cpf: Optional[str]) -> Optional[str]:
    """Só o meio do CPF aparece (***.456.789-**): dá pra conferir com o
    documento na mão sem expor o número inteiro na tela da Psicologia."""
    if not cpf or len(cpf) != 11:
        return None
    return f"***.{cpf[3:6]}.{cpf[6:9]}-**"


class PacientePsicologia(BaseSchema):
    """O mínimo pra reconhecer o paciente -- nada de endereço ou telefone."""
    id: int
    nome: Optional[str] = None
    dtnasc: Optional[str] = None  # AAAAMMDD, como no cadastro
    maepcn: Optional[str] = None
    cpf_mascarado: Optional[str] = None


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
