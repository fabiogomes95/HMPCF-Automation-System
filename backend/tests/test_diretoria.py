"""Perfil diretoria: só consulta, só as rotas dela, CPF/SUS mascarados e
toda busca de paciente registrada na auditoria."""
import json
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import barrar_diretoria_fora_da_area, get_diretoria_user
from app.core.exceptions import ForbiddenError
from app.importacao.planilhas_recepcao import nome_busca
from app.models.atendimento_planilha import AtendimentoPlanilha
from app.models.log_auditoria import LogAuditoria
from app.models.paciente import Paciente
from app.models.recepcao_atendimento import RecepcaoAtendimento
from app.models.usuario import Usuario
from app.services import diretoria_service
from app.services.diretoria_service import mascarar_cns, mascarar_cpf

FUSO = ZoneInfo("America/Sao_Paulo")
CPF = "52998224725"
CNS = "898001234567812"


def _usuario(role: str, username: str = "diretor") -> Usuario:
    return Usuario(id=1, username=username, password_hash="x", role=role)


# ── Acesso ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("caminho", [
    "/api/v1/auth/me", "/api/v1/auth/logout", "/api/v1/auth/change-password",
    "/api/v1/diretoria/painel", "/api/v1/diretoria/pacientes",
])
def test_diretoria_entra_nas_rotas_dela(caminho):
    barrar_diretoria_fora_da_area(_usuario("diretoria"), caminho)  # não levanta


@pytest.mark.parametrize("caminho", [
    "/api/v1/pacientes/", "/api/v1/pacientes/1", "/api/v1/recepcao/", "/api/v1/recepcao/1",
    "/api/v1/ti/painel", "/api/v1/ti/usuarios", "/api/v1/auditoria/", "/api/v1/psicologia/atendimentos",
    "/api/v1/diretoriaX/painel",  # prefixo parecido não engana
])
def test_diretoria_barrada_no_resto_do_sistema(caminho):
    with pytest.raises(ForbiddenError):
        barrar_diretoria_fora_da_area(_usuario("diretoria"), caminho)


@pytest.mark.parametrize("caminho", [
    "/api/v1/recepcao/planilha", "/api/v1/recepcao/planilha/plantao", "/api/v1/recepcao/planilha/ajustes",
    "/api/v1/entradas", "/api/v1/entradas/planilhas",
])
def test_diretoria_consulta_planilha_e_historico(caminho):
    barrar_diretoria_fora_da_area(_usuario("diretoria"), caminho, "GET")  # não levanta


@pytest.mark.parametrize("metodo,caminho", [
    ("PUT", "/api/v1/recepcao/planilha/ajustes"), ("POST", "/api/v1/entradas/planilhas/importacao"),
    ("POST", "/api/v1/recepcao/"), ("DELETE", "/api/v1/recepcao/1"),
])
def test_diretoria_nao_grava_nada_fora_da_area(metodo, caminho):
    with pytest.raises(ForbiddenError):
        barrar_diretoria_fora_da_area(_usuario("diretoria"), caminho, metodo)


@pytest.mark.parametrize("role", ["recepcao", "faturamento", "ti"])
def test_outros_perfis_nao_mudam(role):
    barrar_diretoria_fora_da_area(_usuario(role), "/api/v1/recepcao/")  # não levanta


@pytest.mark.asyncio
@pytest.mark.parametrize("role,pode", [("diretoria", True), ("ti", True), ("recepcao", False), ("faturamento", False)])
async def test_quem_abre_as_telas_da_diretoria(role, pode):
    usuario = _usuario(role)
    if pode:
        assert await get_diretoria_user(usuario) is usuario
    else:
        with pytest.raises(ForbiddenError):
            await get_diretoria_user(usuario)


# ── Máscaras ─────────────────────────────────────────────────────────────────

def test_mascaras():
    assert mascarar_cpf("529.982.247-25") == "***.982.247-**"
    assert mascarar_cns(CNS) == "*** **** **** 7812"
    assert mascarar_cpf(None) is None and mascarar_cpf("123") is None
    assert mascarar_cns("") is None


# ── Painel ───────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_painel_sem_o_que_e_da_ti(session: AsyncSession, paciente: Paciente):
    session.add(RecepcaoAtendimento(paciente_id=paciente.id, data_atendimento=datetime.now(FUSO)))
    await session.flush()
    dados = await diretoria_service.painel(session, "hoje")
    assert dados["destaques"]["hoje"] == 1
    for chave in ("serie", "horas", "faixas", "bairros", "procedencias"):
        assert chave in dados
    for chave in ("backup", "lotes_bpa", "qualidade"):
        assert chave not in dados


# ── Busca de paciente ────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def dados(session: AsyncSession):
    diretor = Usuario(username="diretor_teste", password_hash="x", role="diretoria")
    p = Paciente(nome="JOSÉ DA CONCEIÇÃO", num_cpf=CPF, cns=CNS, dtnasc="19800101")
    session.add_all([diretor, p])
    await session.flush()
    session.add(RecepcaoAtendimento(paciente_id=p.id, data_atendimento=datetime(2026, 9, 10, 8, 0, tzinfo=FUSO)))
    session.add_all([
        AtendimentoPlanilha(data=date(2022, 5, 3), hora=time(7, 30), nome="JOSE DA CONCEICAO",
                            nome_busca=nome_busca("JOSE DA CONCEICAO"), cpf=CPF,
                            arquivo="PLANILHA.xlsx", aba="MAIO 2022", linha=20),
        # só na planilha, sem cadastro no sistema
        AtendimentoPlanilha(data=date(2023, 1, 5), hora=time(9, 0), nome="JOSEFA DA CONCEICAO",
                            nome_busca=nome_busca("JOSEFA DA CONCEICAO"), cpf="11144477735",
                            arquivo="PLANILHA.xlsx", aba="JAN 2023", linha=40),
    ])
    await session.flush()
    return diretor, p


async def _consultas(session: AsyncSession, diretor: Usuario) -> list[LogAuditoria]:
    r = await session.execute(select(LogAuditoria).where(LogAuditoria.usuario_id == diretor.id))
    return list(r.scalars().all())


@pytest.mark.asyncio
async def test_busca_por_cpf_mascara_e_audita(session: AsyncSession, dados):
    diretor, p = dados
    r = await diretoria_service.buscar_pacientes(session, diretor, "529.982.247-25")
    assert r["criterio"] == "cpf" and len(r["pessoas"]) == 1
    pessoa = r["pessoas"][0]
    assert pessoa["cpf"] == "***.982.247-**" and pessoa["cns"] == "*** **** **** 7812"
    assert pessoa["total"] == 2 and [e["data"] for e in pessoa["entradas"]] == ["2026-09-10", "2022-05-03"]

    texto = json.dumps(r, ensure_ascii=False)
    for proibido in (CPF, CNS, "PLANILHA.xlsx", "paciente_ids", "origens"):
        assert proibido not in texto

    logs = await _consultas(session, diretor)
    assert [(l.acao, l.recurso, l.recurso_id) for l in logs] == [("buscar_doc", "paciente", p.id)]


@pytest.mark.asyncio
async def test_busca_por_nome_audita_cada_paciente_do_sistema(session: AsyncSession, dados):
    diretor, p = dados
    r = await diretoria_service.buscar_pacientes(session, diretor, "jose conceicao")
    nomes = sorted(x["nome"] for x in r["pessoas"])
    assert nomes == ["JOSEFA DA CONCEICAO", "JOSÉ DA CONCEIÇÃO"]
    # a JOSEFA só está na planilha: não tem cadastro pra registrar
    logs = await _consultas(session, diretor)
    assert [(l.acao, l.recurso_id) for l in logs] == [("consultar", p.id)]


# ── Comparações justas e histórico ───────────────────────────────────────────

def _em(dia: date, h: int, m: int = 0) -> datetime:
    return datetime.combine(dia, time(h, m), tzinfo=FUSO)


@pytest.mark.asyncio
async def test_media_do_mesmo_dia_da_semana_ate_a_mesma_hora(session: AsyncSession, paciente: Paciente):
    agora = _em(date(2026, 12, 14), 10)  # segunda, 10h
    # segunda passada: 2 até as 10h e 1 depois; há 2 semanas: 4 até as 10h;
    # há 3 e 4 semanas: nada no dia inteiro (fica fora da média)
    for dt in (_em(date(2026, 12, 7), 8), _em(date(2026, 12, 7), 9), _em(date(2026, 12, 7), 15),
               *[_em(date(2026, 11, 30), 6 + n) for n in range(4)]):
        session.add(RecepcaoAtendimento(paciente_id=paciente.id, data_atendimento=dt))
    await session.flush()
    r = await diretoria_service.media_mesmo_dia_semana(session, agora)
    assert r == {"media": 3.0, "semanas": 2}


@pytest.mark.asyncio
async def test_serie_mensal_soma_planilhas_antes_do_sistema_sem_contar_2x(session: AsyncSession, paciente: Paciente):
    agora = _em(date(2026, 3, 10), 12)
    # sistema começou em 01/02/2026
    for dt in (_em(date(2026, 2, 1), 8), _em(date(2026, 3, 5), 8), _em(date(2026, 3, 10), 11)):
        session.add(RecepcaoAtendimento(paciente_id=paciente.id, data_atendimento=dt))

    def planilha(d: date, h: time | None = time(8, 0)) -> AtendimentoPlanilha:
        return AtendimentoPlanilha(data=d, hora=h, nome="X", nome_busca="X", arquivo="P.xlsx", aba="A", linha=1)

    session.add_all([
        planilha(date(2026, 1, 20)),                      # antes do sistema: conta
        planilha(date(2026, 2, 3)),                       # sistema já existia: não conta 2x
        planilha(date(2025, 3, 2)),                       # mesmo mês do ano anterior, antes do dia 10
        planilha(date(2025, 3, 10), time(11, 0)),         # dia 10 antes do meio-dia: conta
        planilha(date(2025, 3, 10), time(13, 0)),         # depois da hora de agora: não conta
        planilha(date(2025, 3, 20)),                      # depois do dia 10: não conta no parcial
        planilha(date(2025, 1, 15)),
    ])
    await session.flush()

    serie = await diretoria_service.serie_mensal_com_ano_anterior(session, agora)
    assert len(serie) == 12 and serie[0]["chave"] == "2025-04" and serie[-1]["chave"] == "2026-03"
    por_chave = {s["chave"]: s for s in serie}
    assert por_chave["2026-01"] == {"chave": "2026-01", "total": 1, "ano_anterior": 1}
    assert por_chave["2026-02"]["total"] == 1
    assert por_chave["2026-03"] == {"chave": "2026-03", "total": 2, "ano_anterior": 2}


@pytest.mark.asyncio
async def test_painel_traz_dia_da_semana_ano_anterior_e_fora_do_municipio(session: AsyncSession):
    de_fora = Paciente(nome="ANA", num_cpf="11144477735", cidade="Natal-RN")
    daqui = Paciente(nome="BIA", num_cpf="52998224725", cidade="Extremoz")
    sem = Paciente(nome="CAU", num_cpf="39053344705")
    session.add_all([de_fora, daqui, sem])
    await session.flush()
    for p in (de_fora, daqui, sem):
        session.add(RecepcaoAtendimento(paciente_id=p.id, data_atendimento=datetime.now(FUSO)))
    await session.flush()

    dados = await diretoria_service.painel(session, "12m")
    assert dados["fora_municipio"]["total"] == 1
    assert dados["fora_municipio"]["cidades"] == [{"rotulo": "NATAL", "total": 1}]
    assert dados["fora_municipio"]["cidade_nao_informada"] == 1
    assert "dia_semana" in dados["destaques"] and "mes_ano_anterior_parcial" in dados["destaques"]
    assert dados["serie"][-1]["total"] == 3 and "ano_anterior" in dados["serie"][-1]
    assert dados["resumo"]["total"] == 3


# ── Sessão e notificações ────────────────────────────────────────────────────

@pytest.mark.parametrize("role,lembrar,horas", [
    ("diretoria", True, 24 * 30), ("diretoria", False, 12), ("recepcao", True, 24 * 365),
])
def test_sessao_da_diretoria_vence_em_30_dias_mesmo_lembrando(role, lembrar, horas):
    from app.services.auth_service import ttl_sessao_horas
    assert ttl_sessao_horas(_usuario(role), lembrar) == horas


def test_mensagem_do_alerta_de_movimento():
    from app.services.push_service import mensagem_alerta
    seg_10h = _em(date(2026, 12, 14), 10)
    assert mensagem_alerta(40, 20.0, 4, seg_10h) == \
        "40 atendimentos até 10:00, 100% acima da média das últimas segundas (20)."
    assert mensagem_alerta(25, 20.0, 4, seg_10h) is None       # só 25% acima
    assert mensagem_alerta(10, 2.0, 4, seg_10h) is None        # poucos atendimentos
    assert mensagem_alerta(40, 20.0, 1, seg_10h) is None       # base fraca
    assert mensagem_alerta(40, 20.0, 4, _em(date(2026, 12, 14), 3)) is None  # madrugada


@pytest.mark.asyncio
async def test_inscricao_de_push(session: AsyncSession):
    from app.core.exceptions import ValidationError
    from app.models.push_inscricao import PushInscricao
    from app.services import push_service

    diretor = Usuario(username="diretor_push", password_hash="x", role="diretoria")
    session.add(diretor)
    await session.flush()
    sub = {"endpoint": "https://web.push.apple.com/abc", "keys": {"p256dh": "k", "auth": "a"}}
    await push_service.inscrever(session, diretor, sub)
    await push_service.inscrever(session, diretor, sub)  # repetir não duplica
    linhas = (await session.execute(select(PushInscricao))).scalars().all()
    assert len(linhas) == 1
    with pytest.raises(ValidationError):
        await push_service.inscrever(session, diretor, {"endpoint": "http://x", "keys": {}})
    await push_service.remover(session, diretor, sub["endpoint"])
    assert (await session.execute(select(PushInscricao))).scalars().all() == []


def test_chaves_vapid_geradas_servem_pro_pywebpush():
    from py_vapid import Vapid
    from scripts.gerar_chaves_push import gerar
    publica, privada = gerar()
    assert len(publica) == 87 and Vapid.from_string(privada)


@pytest.mark.asyncio
@pytest.mark.parametrize("role,pode", [("diretoria", True), ("recepcao", True), ("faturamento", True),
                                       ("ti", True), ("psicologia", False)])
async def test_quem_consulta_o_historico(role, pode):
    from app.api.deps import get_consulta_user
    if pode:
        assert await get_consulta_user(_usuario(role))
    else:
        with pytest.raises(ForbiddenError):
            await get_consulta_user(_usuario(role))
