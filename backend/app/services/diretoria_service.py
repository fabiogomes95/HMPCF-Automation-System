"""Telas da diretoria (celular, dentro e fora do hospital): só consulta.

- painel: os mesmos números do Painel da TI, sem o que é técnico (backup,
  lotes do BPA, qualidade do cadastro).
- pacientes: a mesma busca da aba Entradas (sistema + planilhas desde 2021),
  com CPF/SUS mascarados e TODA consulta registrada na auditoria (LGPD).
"""
import re
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.usuario import Usuario
from app.services import entradas_service
from app.services.auditoria_service import BUSCAR_DOC, CONSULTAR, AuditoriaService
from app.services.painel_service import Periodo, montar_painel

# Coisa de TI: a diretoria não precisa e não deve ver.
CHAVES_SO_TI = ("backup", "lotes_bpa", "qualidade")


async def painel(session: AsyncSession, periodo: Periodo) -> dict:
    dados = await montar_painel(session, periodo)
    for chave in CHAVES_SO_TI:
        dados.pop(chave, None)
    return dados


def mascarar_cpf(cpf: Optional[str]) -> Optional[str]:
    """12345678901 -> ***.456.789-** (padrão de mascaramento usado no governo)."""
    d = re.sub(r"\D", "", cpf or "")
    return f"***.{d[3:6]}.{d[6:9]}-**" if len(d) == 11 else None


def mascarar_cns(cns: Optional[str]) -> Optional[str]:
    """Só os 4 últimos números."""
    d = re.sub(r"\D", "", cns or "")
    return f"*** **** **** {d[-4:]}" if len(d) == 15 else None


def _para_diretoria(pessoa: dict) -> dict:
    return {
        "nome": pessoa["nome"],
        "outros_nomes": pessoa["outros_nomes"],
        "cpf": mascarar_cpf(pessoa["cpf"]),
        "cns": mascarar_cns(pessoa["cns"]),
        "nascimento": pessoa["nascimento"],
        "total": pessoa["total"],
        "primeira": pessoa["primeira"],
        "ultima": pessoa["ultima"],
        # sem "origens" (arquivo/aba/linha da planilha): serve pra achar o
        # boletim impresso, não pra diretoria
        "entradas": [
            {"data": e["data"], "hora": e["hora"], "fontes": e["fontes"], "pelo_nome": e["pelo_nome"]}
            for e in pessoa["entradas"]
        ],
    }


async def buscar_pacientes(session: AsyncSession, usuario: Usuario, q: str) -> dict:
    resultado = await entradas_service.buscar(session, q, "ambos")

    # A resposta já traz as entradas de cada pessoa, então toda pessoa listada
    # conta como consultada. Quem só está nas planilhas (sem cadastro no
    # sistema) não tem id pra registrar.
    acao = BUSCAR_DOC if resultado["criterio"] in ("cpf", "cns") else CONSULTAR
    auditoria = AuditoriaService(session)
    for paciente_id in sorted({pid for p in resultado["pessoas"] for pid in p["paciente_ids"]}):
        await auditoria.registrar_consulta(usuario, paciente_id, acao)

    return {
        "criterio": resultado["criterio"],
        "pessoas": [_para_diretoria(p) for p in resultado["pessoas"]],
        "total_pessoas": resultado["total_pessoas"],
        "limitado": resultado["limitado"],
    }
