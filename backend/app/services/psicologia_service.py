"""Atendimentos da Psicologia: tabela própria, paciente da base da recepção.

Toda escrita vai pra Auditoria (recurso "psicologia"). Leitura também: a busca
registra cada paciente mostrado e abrir a lista registra o mês ("psicologia_mes",
AAAAMM). A TI entra pra suporte: consulta e registra, mas não edita, não exclui e não vê
a observação. A lista por nome vem sem endereço/SUS e com o CPF mascarado."""
import re
from datetime import date, datetime, time
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError, ForbiddenError, NotFoundError
from app.models.atendimento_psicologia import AtendimentoPsicologia
from app.models.paciente import Paciente
from app.models.usuario import Usuario
from app.schemas.psicologia import (
    AtendimentoPsicologiaCreate, AtendimentoPsicologiaOut, AtendimentoPsicologiaUpdate,
    PacientePsicologia,
)
from app.services.auditoria_service import CONSULTAR, AuditoriaService
from app.services.diretoria_service import mascarar_cpf

_FUSO = ZoneInfo("America/Sao_Paulo")
RECURSO = "psicologia"
LIMITE_BUSCA = 20


def paciente_out(p: Paciente) -> PacientePsicologia:
    return PacientePsicologia.model_validate(p)


def atendimento_out(a: AtendimentoPsicologia) -> AtendimentoPsicologiaOut:
    quem = a.usuario.nome_exibicao or a.usuario.username if a.usuario else None
    return AtendimentoPsicologiaOut(id=a.id, paciente=paciente_out(a.paciente),
                                    data_atendimento=a.data_atendimento, tipo=a.tipo,
                                    observacao=a.observacao, registrado_por=quem)


def limites_do_mes(ano: int, mes: int) -> tuple[datetime, datetime]:
    if not (2000 <= ano <= 2100 and 1 <= mes <= 12):
        raise BusinessRuleError("Mês inválido")
    inicio = datetime.combine(date(ano, mes, 1), time.min, tzinfo=_FUSO)
    fim = datetime.combine(date(ano + (mes == 12), mes % 12 + 1, 1), time.min, tzinfo=_FUSO)
    return inicio, fim


class PsicologiaService:
    def __init__(self, session: AsyncSession, usuario: Optional[Usuario]):
        self.session = session
        self.usuario = usuario
        self._auditoria = AuditoriaService(session)

    async def buscar_pacientes(self, q: str) -> list[PacientePsicologia]:
        q = (q or "").strip()
        sem_pontuacao = re.sub(r"[\s.\-/]", "", q)
        if sem_pontuacao.isdigit():
            digitos = sem_pontuacao
            if len(digitos) not in (11, 15):
                raise BusinessRuleError("CPF tem 11 números e Cartão SUS tem 15")
            p = (await self.session.execute(
                select(Paciente).where(or_(Paciente.num_cpf == digitos, Paciente.cns == digitos))
            )).scalars().first()
            if p is None:
                return []
            await self._auditoria.registrar_consulta(self.usuario, p.id, "buscar_doc")
            return [paciente_out(p)]
        if len(q) < 3:
            raise BusinessRuleError("Digite pelo menos 3 letras do nome, ou o CPF / Cartão SUS completo")
        termo = f"%{q.upper()}%"
        pacientes = (await self.session.execute(
            select(Paciente).where(func.upper(Paciente.nome).like(termo))
            .order_by(Paciente.nome).limit(LIMITE_BUSCA)
        )).scalars().all()
        for p in pacientes:
            await self._auditoria.registrar_consulta(self.usuario, p.id)
        # Pra escolher basta nome, nascimento e CPF parcial; o resto só do escolhido.
        return [PacientePsicologia(id=p.id, nome=p.nome, dtnasc=p.dtnasc, num_cpf=mascarar_cpf(p.num_cpf))
                for p in pacientes]

    async def obter_paciente(self, paciente_id: int) -> PacientePsicologia:
        p = await self.session.get(Paciente, paciente_id)
        if p is None:
            raise NotFoundError("Paciente", paciente_id)
        await self._auditoria.registrar_consulta(self.usuario, p.id)
        return paciente_out(p)

    async def listar_mes(self, ano: int, mes: int) -> list[AtendimentoPsicologiaOut]:
        inicio, fim = limites_do_mes(ano, mes)
        rows = (await self.session.execute(
            select(AtendimentoPsicologia)
            .where(AtendimentoPsicologia.data_atendimento >= inicio, AtendimentoPsicologia.data_atendimento < fim)
            .order_by(AtendimentoPsicologia.data_atendimento.desc(), AtendimentoPsicologia.id.desc())
        )).scalars().unique().all()
        await self._auditoria.registrar(self.usuario, CONSULTAR, f"{RECURSO}_mes", ano * 100 + mes)
        return [self._saida(a) for a in rows]

    def _eh_suporte(self) -> bool:
        return self.usuario is not None and self.usuario.role == "ti"

    def _so_psicologia(self) -> None:
        if self._eh_suporte():
            raise ForbiddenError("Só a Psicologia edita ou exclui os atendimentos dela")

    def _saida(self, a: AtendimentoPsicologia) -> AtendimentoPsicologiaOut:
        saida = atendimento_out(a)
        if self._eh_suporte():
            saida.observacao = None
        return saida

    async def _obter(self, atendimento_id: int) -> AtendimentoPsicologia:
        a = await self.session.get(AtendimentoPsicologia, atendimento_id)
        if a is None:
            raise NotFoundError("Atendimento da psicologia", atendimento_id)
        return a

    async def criar(self, dados: AtendimentoPsicologiaCreate) -> AtendimentoPsicologiaOut:
        paciente = await self.session.get(Paciente, dados.paciente_id)
        if paciente is None:
            raise NotFoundError("Paciente", dados.paciente_id)
        a = AtendimentoPsicologia(
            paciente_id=paciente.id,
            data_atendimento=dados.data_atendimento or datetime.now(_FUSO),
            tipo=dados.tipo, observacao=dados.observacao,
            usuario_id=self.usuario.id if self.usuario else None,
        )
        self.session.add(a)
        await self.session.flush()
        await self.session.refresh(a, ["paciente", "usuario"])
        await self._auditoria.registrar(self.usuario, "criar", RECURSO, a.id)
        return self._saida(a)

    async def atualizar(self, atendimento_id: int, dados: AtendimentoPsicologiaUpdate) -> AtendimentoPsicologiaOut:
        self._so_psicologia()
        a = await self._obter(atendimento_id)
        campos = []
        enviados = dados.model_dump(exclude_unset=True)
        if enviados.get("data_atendimento") is not None and enviados["data_atendimento"] != a.data_atendimento:
            a.data_atendimento = enviados["data_atendimento"]
            campos.append("data_atendimento")
        for campo in ("tipo", "observacao"):
            if campo in enviados:
                valor = (enviados[campo] or "").strip() or None
                if valor != getattr(a, campo):
                    setattr(a, campo, valor)
                    campos.append(campo)
        if campos:
            await self.session.flush()
            await self._auditoria.registrar(self.usuario, "atualizar", RECURSO, a.id, campos_alterados=campos)
        return self._saida(a)

    async def remover(self, atendimento_id: int) -> None:
        self._so_psicologia()
        a = await self._obter(atendimento_id)
        paciente_id = a.paciente_id
        await self.session.delete(a)
        await self.session.flush()
        await self._auditoria.registrar(self.usuario, "remover", RECURSO, atendimento_id)
        # com o atendimento apagado, é este registro que o filtro por paciente acha
        await self._auditoria.registrar(self.usuario, "remover", f"{RECURSO}_paciente", paciente_id)
