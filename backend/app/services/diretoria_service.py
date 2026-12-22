"""Telas da diretoria (celular, dentro e fora do hospital): só consulta.

- painel: os mesmos números do Painel da TI, sem o que é técnico (backup,
  lotes do BPA, qualidade do cadastro).
- pacientes: a mesma busca da aba Entradas (sistema + planilhas desde 2021),
  com CPF/SUS mascarados e TODA consulta registrada na auditoria (LGPD).
"""
import re
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.usuario import Usuario
from app.schemas.recepcao import PlanilhaMensalResponse
from app.services import entradas_service
from app.services.painel_service import _FUSO, Periodo, _contar, _meia_noite, montar_painel

# Coisa de TI: a diretoria não precisa e não deve ver.
CHAVES_SO_TI = ("backup", "lotes_bpa", "qualidade")


SEMANAS_BASE = 4  # média do mesmo dia da semana: últimas 4 semanas


async def painel(session: AsyncSession, periodo: Periodo) -> dict:
    dados = await montar_painel(session, periodo)
    for chave in CHAVES_SO_TI:
        dados.pop(chave, None)

    agora = datetime.fromisoformat(dados["gerado_em"])
    d = dados["destaques"]
    d["dia_semana"] = await media_mesmo_dia_semana(session, agora)

    # 12 meses: soma as planilhas manuais (antes do sistema) e traz o mesmo
    # mês do ano anterior. Assim o gráfico tem histórico desde o 1º dia.
    meses = await serie_mensal_com_ano_anterior(session, agora)
    d["mes_ano_anterior_parcial"] = meses[-1]["ano_anterior"]
    if periodo == "12m":
        dados["serie"] = meses
        total = sum(m["total"] for m in meses)
        dias = (agora.date() - date.fromisoformat(meses[0]["chave"] + "-01")).days + 1
        # pacientes_unicos continua só do sistema (planilha não tem cadastro)
        dados["resumo"].update(total=total, dias=dias, media_dia=round(total / dias, 1))
        dados["resumo"]["pacientes_unicos_so_sistema"] = True
    return dados


async def media_mesmo_dia_semana(session: AsyncSession, agora: datetime) -> dict:
    """Média de atendimentos até esta hora nas últimas semanas, no mesmo dia da
    semana -- comparar segunda com segunda (ontem engana: domingo é sempre mais
    calmo). Semana sem nenhum atendimento no dia inteiro (sistema ainda não
    existia, queda de luz) fica fora da média."""
    totais = []
    for n in range(1, SEMANAS_BASE + 1):
        dia = agora.date() - timedelta(days=7 * n)
        if not await _contar(session, _meia_noite(dia), _meia_noite(dia + timedelta(days=1))):
            continue
        totais.append(await _contar(session, _meia_noite(dia), agora - timedelta(days=7 * n)))
    return {
        "media": round(sum(totais) / len(totais), 1) if totais else None,
        "semanas": len(totais),
    }


def _ano_antes(dt: datetime) -> datetime:
    try:
        return dt.replace(year=dt.year - 1)
    except ValueError:  # 29/02
        return dt.replace(year=dt.year - 1, day=28)


async def _inicio_sistema(session: AsyncSession) -> date:
    """Primeiro dia com atendimento no sistema; antes dele contam as planilhas
    manuais. Sem nenhum atendimento ainda, só as planilhas contam."""
    primeiro = (await session.execute(text(
        "SELECT min(data_atendimento) FROM recepcao_atendimentos"
    ))).scalar_one()
    return primeiro.astimezone(_FUSO).date() if primeiro else date.max


async def _por_mes(session: AsyncSession, inicio: datetime, fim: datetime, corte: date) -> Counter:
    """Atendimentos por mês (AAAA-MM) em [inicio, fim): sistema a partir de
    `corte`, planilhas antes dele -- nunca as duas no mesmo dia (sem contar 2x)."""
    meses = Counter()
    sistema = await session.execute(text("""
        SELECT to_char(data_atendimento AT TIME ZONE 'America/Sao_Paulo', 'YYYY-MM') AS mes, count(*)
        FROM recepcao_atendimentos
        WHERE data_atendimento >= :i AND data_atendimento < :f
        GROUP BY 1
    """), {"i": inicio, "f": fim})
    for mes, total in sistema.all():
        meses[mes] += total
    planilha = await session.execute(text("""
        SELECT to_char(data, 'YYYY-MM') AS mes, count(*)
        FROM atendimentos_planilha
        WHERE data >= :di AND data < :corte
          AND (data < :df OR (data = :df AND hora IS NOT NULL AND hora < :hf))
        GROUP BY 1
    """), {"di": inicio.date(), "df": fim.date(), "hf": fim.time().replace(tzinfo=None), "corte": corte})
    for mes, total in planilha.all():
        meses[mes] += total
    return meses


async def serie_mensal_com_ano_anterior(session: AsyncSession, agora: datetime) -> list[dict]:
    """Últimos 12 meses (o atual até agora) e o mesmo mês um ano antes. O mês
    atual do ano anterior vai só até o mesmo dia/hora, pra comparar igual."""
    agora = agora.astimezone(_FUSO)
    corte = await _inicio_sistema(session)
    primeiro_mes = agora.date().replace(day=1)
    for _ in range(11):
        primeiro_mes = (primeiro_mes - timedelta(days=1)).replace(day=1)
    inicio = _meia_noite(primeiro_mes)
    fim = agora + timedelta(minutes=1)

    atual = await _por_mes(session, inicio, fim, corte)
    anterior = await _por_mes(session, _ano_antes(inicio), _ano_antes(fim), corte)

    serie = []
    m = primeiro_mes
    for _ in range(12):
        chave = m.strftime("%Y-%m")
        chave_ant = f"{m.year - 1}-{m.month:02d}"
        serie.append({"chave": chave, "total": atual.get(chave, 0), "ano_anterior": anterior.get(chave_ant, 0)})
        m = (m + timedelta(days=32)).replace(day=1)
    return serie


def mascarar_cpf(cpf: Optional[str]) -> Optional[str]:
    """12345678901 -> ***.456.789-** (padrão de mascaramento usado no governo)."""
    d = re.sub(r"\D", "", cpf or "")
    return f"***.{d[3:6]}.{d[6:9]}-**" if len(d) == 11 else None


def mascarar_cns(cns: Optional[str]) -> Optional[str]:
    """Só os 4 últimos números."""
    d = re.sub(r"\D", "", cns or "")
    return f"*** **** **** {d[-4:]}" if len(d) == 15 else None


# Planilha e Histórico vistos de fora do hospital (Tailscale). Dentro dele a
# diretoria vê completo.

def mascarar_planilha(planilha: PlanilhaMensalResponse) -> PlanilhaMensalResponse:
    for linha in planilha.items:
        linha.num_cpf = mascarar_cpf(linha.num_cpf)
        linha.cns = mascarar_cns(linha.cns)
        linha.endereco = linha.telefone = None
    return planilha


def mascarar_historico(resultado: dict) -> dict:
    for p in resultado["pessoas"]:
        p["cpf"] = mascarar_cpf(p["cpf"])
        p["cns"] = mascarar_cns(p["cns"])
    return resultado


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

    await entradas_service.registrar_consultas(session, usuario, resultado)

    return {
        "criterio": resultado["criterio"],
        "pessoas": [_para_diretoria(p) for p in resultado["pessoas"]],
        "total_pessoas": resultado["total_pessoas"],
        "limitado": resultado["limitado"],
    }
