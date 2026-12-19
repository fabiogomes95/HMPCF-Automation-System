"""Dois PCs cadastrando o mesmo CPF no mesmo instante.

A conferência do service (get_by_cpf) roda antes do INSERT; se o outro PC grava
entre uma coisa e outra, quem recusa é o banco (unique). Isso tem que virar 409
("já existe") e não erro 500, e a sessão tem que continuar usável.
"""
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.models.paciente import Paciente
from app.models.usuario import Usuario
from app.schemas.paciente import PacienteCreate
from app.services.paciente_service import PacienteService


CPF = "15094095307"  # válido, inventado


async def _ja_cadastrado(session: AsyncSession) -> Paciente:
    p = Paciente(nome="MARIA SILVA", num_cpf=CPF, dtnasc="19900101", sexo="F")
    session.add(p)
    await session.flush()
    return p


async def _usuario(session: AsyncSession) -> Usuario:
    u = Usuario(username="teste_corrida", password_hash="hash-nao-importa-aqui", role="recepcao")
    session.add(u)
    await session.flush()
    return u


@pytest.mark.asyncio
async def test_cpf_gravado_por_outro_pc_no_meio_vira_409(session: AsyncSession, monkeypatch):
    paciente = await _ja_cadastrado(session)
    svc = PacienteService(session, await _usuario(session))

    # simula a corrida: a conferência não vê o cadastro (o outro PC ainda não tinha gravado)
    async def nao_achou(_doc):
        return None
    monkeypatch.setattr(svc._repo, "get_by_cpf", nao_achou)
    monkeypatch.setattr(svc._repo, "get_by_cns", nao_achou)

    with pytest.raises(ConflictError) as erro:
        await svc.criar(PacienteCreate(nome="MARIA SILVA", num_cpf=paciente.num_cpf, sexo="F", dtnasc="19900101"))
    assert CPF not in erro.value.message  # resposta sem o CPF

    # a sessão continua usável e não ficou paciente duplicado
    total = (await session.execute(select(Paciente).where(Paciente.num_cpf == paciente.num_cpf))).scalars().all()
    assert len(total) == 1


@pytest.mark.asyncio
async def test_conferencia_normal_continua_409_sem_cpf_na_mensagem(session: AsyncSession):
    paciente = await _ja_cadastrado(session)
    svc = PacienteService(session, await _usuario(session))
    with pytest.raises(ConflictError) as erro:
        await svc.criar(PacienteCreate(nome="OUTRA", num_cpf=paciente.num_cpf, sexo="F", dtnasc="19900101"))
    assert paciente.num_cpf not in erro.value.message
