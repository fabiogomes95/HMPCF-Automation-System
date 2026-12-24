"""Tabela de pacientes, com os campos no padrão do BPA/SUS."""
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import CHAR, Boolean, DateTime, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.recepcao_atendimento import RecepcaoAtendimento


class Paciente(Base):
    __tablename__ = "pacientes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Padrão CADCNS / BPA-SUS
    cns:          Mapped[Optional[str]] = mapped_column(String(15), nullable=True, unique=True)
    num_cpf:      Mapped[Optional[str]] = mapped_column(String(11), nullable=True)
    nome:         Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    dtnasc:       Mapped[Optional[str]] = mapped_column(String(8),   nullable=True)
    sexo:         Mapped[Optional[str]] = mapped_column(CHAR(1),     nullable=True)
    raca:         Mapped[Optional[str]] = mapped_column(String(2),   nullable=True)
    maepcn:       Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    logpcn:       Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    numpcn:       Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    bairro_pcnte: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    ddtel_pcnte:  Mapped[Optional[str]] = mapped_column(String(2),  nullable=True)
    tel_pcnte:    Mapped[Optional[str]] = mapped_column(String(9),  nullable=True)
    ibge:         Mapped[str]           = mapped_column(String(6),  nullable=False, server_default="240360")
    ceppcn:       Mapped[str]           = mapped_column(String(8),  nullable=False, server_default="59575000")
    co_lograd:    Mapped[str]           = mapped_column(String(3),  nullable=False, server_default="081")

    # Campos extras HMPCF
    nome_social:   Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    idade:         Mapped[Optional[str]] = mapped_column(String(50),  nullable=True)
    civil:         Mapped[Optional[str]] = mapped_column(String(50),  nullable=True)
    ocupacao:      Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    responsavel:   Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    cidade:        Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    estado:        Mapped[Optional[str]] = mapped_column(String(2),   nullable=True)
    nacionalidade: Mapped[str]           = mapped_column(String(50),  nullable=False, server_default="010")
    naturalidade:  Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Paciente sem CPF nem CNS -- BPA/SUS agora tem uma opção própria pra
    # esse caso (validação fica a cargo de quem gera o arquivo BPA). Sem
    # isso marcado, CPF ou CNS continuam obrigatórios (ver schemas/paciente.py).
    sem_documento: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")

    migrated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    atendimentos: Mapped[list["RecepcaoAtendimento"]] = relationship(
        "RecepcaoAtendimento",
        back_populates="paciente",
        lazy="noload",
    )

    __table_args__ = (
        # Nomes iguais aos do banco de produção (conferido com o Alembic em 24/09/2026).
        # CPF e CNS já têm índice pelo unique (pacientes_num_cpf_key/pacientes_cns_key);
        # os idx_pac_cpf/idx_pac_cns repetidos saíram na migração 0003.
        UniqueConstraint("num_cpf", name="pacientes_num_cpf_key"),
        Index("idx_pac_nome", "nome"),
    )

    def __repr__(self) -> str:
        return f"<Paciente id={self.id} cpf={self.num_cpf} nome={self.nome!r}>"
