"""Tabela de atendimentos da Psicologia."""
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class AtendimentoPsicologia(Base):
    """Atendimento da Psicologia: QUEM foi atendido e QUANDO, com um tipo e uma
    observação breve opcionais. Não é prontuário -- nada de evolução clínica
    aqui. Paciente é o mesmo cadastro da recepção (nunca duplica)."""

    __tablename__ = "atendimentos_psicologia"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    paciente_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("pacientes.id", ondelete="RESTRICT", onupdate="CASCADE"),
        nullable=False, index=True,
    )
    data_atendimento: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    tipo: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    observacao: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    paciente = relationship("Paciente", lazy="joined")
    usuario = relationship("Usuario", lazy="joined")
