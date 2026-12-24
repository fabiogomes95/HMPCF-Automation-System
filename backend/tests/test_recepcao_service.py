"""Testes das regras da recepção."""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError, NotFoundError
from app.models.paciente import Paciente
from app.models.recepcao_atendimento import RecepcaoAtendimento
from app.repositories.recepcao_repository import RecepcaoRepository
from app.services.recepcao_service import RecepcaoService


@pytest.mark.asyncio
async def test_listar_agrupado(session: AsyncSession, paciente: Paciente, paciente2: Paciente):
    svc = RecepcaoService(session)

    for p in [paciente, paciente2]:
        for _ in range(3):
            atd = RecepcaoAtendimento(
                paciente_id=p.id,
                data_atendimento=datetime.now(timezone.utc),
            )
            session.add(atd)
    await session.flush()

    result = await svc.listar_agrupado(page=1, page_size=20, q="MARIA")
    assert result.total == 1
    assert len(result.items) == 1
    assert result.items[0].nome == "MARIA SILVA"
    assert result.items[0].total_entradas >= 3
    assert result.items[0].paciente_id == paciente.id


@pytest.mark.asyncio
async def test_listar_agrupado_sem_resultados(session: AsyncSession):
    svc = RecepcaoService(session)
    result = await svc.listar_agrupado(page=1, page_size=20, q="ZZZZZZ")
    assert result.total == 0
    assert len(result.items) == 0


@pytest.mark.asyncio
async def test_listar_agrupado_sem_query(session: AsyncSession):
    svc = RecepcaoService(session)
    result = await svc.listar_agrupado(page=1, page_size=20, q=None)
    assert result.total == 0


@pytest.mark.asyncio
async def test_listar_por_paciente(session: AsyncSession, paciente: Paciente):
    svc = RecepcaoService(session)

    for _ in range(2):
        atd = RecepcaoAtendimento(
            paciente_id=paciente.id,
            data_atendimento=datetime.now(timezone.utc),
        )
        session.add(atd)
    await session.flush()

    result = await svc.listar_por_paciente(paciente.id, page=1, page_size=10)
    assert result.total == 2
    assert len(result.items) == 2


@pytest.mark.asyncio
async def test_listar_por_paciente_not_found(session: AsyncSession):
    svc = RecepcaoService(session)
    with pytest.raises(NotFoundError):
        await svc.listar_por_paciente(99999, page=1, page_size=10)


@pytest.mark.asyncio
async def test_planilha_mensal_classifica_turno_e_dia_referencia(
    session: AsyncSession, paciente: Paciente, paciente2: Paciente
):
    svc = RecepcaoService(session)

    fuso = ZoneInfo("America/Sao_Paulo")
    diurno = RecepcaoAtendimento(
        paciente_id=paciente.id,
        data_atendimento=datetime(2026, 9, 15, 8, 0, tzinfo=fuso),
    )
    noturno_mesmo_dia = RecepcaoAtendimento(
        paciente_id=paciente.id,
        data_atendimento=datetime(2026, 9, 15, 20, 0, tzinfo=fuso),
    )
    # 03h do dia 16 pertence ao plantao noturno que comecou no dia 15
    madrugada_noturno_anterior = RecepcaoAtendimento(
        paciente_id=paciente2.id,
        data_atendimento=datetime(2026, 9, 16, 3, 0, tzinfo=fuso),
    )
    session.add_all([diurno, noturno_mesmo_dia, madrugada_noturno_anterior])
    await session.flush()

    result = await svc.planilha_mensal(ano=2026, mes=9)
    por_id = {item.atendimento_id: item for item in result.items}

    assert por_id[diurno.id].turno == "DIURNO"
    assert por_id[diurno.id].dia_referencia == date(2026, 9, 15)

    assert por_id[noturno_mesmo_dia.id].turno == "NOTURNO"
    assert por_id[noturno_mesmo_dia.id].dia_referencia == date(2026, 9, 15)

    assert por_id[madrugada_noturno_anterior.id].turno == "NOTURNO"
    assert por_id[madrugada_noturno_anterior.id].dia_referencia == date(2026, 9, 15)


@pytest.mark.asyncio
async def test_planilha_mensal_classifica_pelo_horario_de_brasilia_no_utc(
    session: AsyncSession, paciente: Paciente
):
    """data_atendimento fica salvo em UTC -- 16:24 em Brasília (horário real
    do atendimento) é 19:24Z. Classificar pela hora UTC crua bateria como
    NOTURNO (>= 19:00); precisa converter pro fuso de Brasília antes."""
    svc = RecepcaoService(session)

    atd = RecepcaoAtendimento(
        paciente_id=paciente.id,
        data_atendimento=datetime(2026, 9, 9, 19, 24, tzinfo=timezone.utc),
    )
    session.add(atd)
    await session.flush()

    result = await svc.planilha_mensal(ano=2026, mes=9)
    item = next(i for i in result.items if i.atendimento_id == atd.id)

    assert item.turno == "DIURNO"
    assert item.dia_referencia == date(2026, 9, 9)


@pytest.mark.asyncio
async def test_planilha_mensal_vira_mes_no_plantao_noturno(session: AsyncSession, paciente: Paciente):
    """01h do dia 01/10 pertence ao noturno do dia 30/09 -- deve aparecer no
    relatorio de SETEMBRO, não no de OUTUBRO."""
    svc = RecepcaoService(session)

    virada = RecepcaoAtendimento(
        paciente_id=paciente.id,
        data_atendimento=datetime(2026, 10, 1, 1, 0, tzinfo=ZoneInfo("America/Sao_Paulo")),
    )
    session.add(virada)
    await session.flush()

    setembro = await svc.planilha_mensal(ano=2026, mes=9)
    outubro = await svc.planilha_mensal(ano=2026, mes=10)

    ids_setembro = {item.atendimento_id for item in setembro.items}
    ids_outubro = {item.atendimento_id for item in outubro.items}

    assert virada.id in ids_setembro
    assert virada.id not in ids_outubro

    item = next(i for i in setembro.items if i.atendimento_id == virada.id)
    assert item.turno == "NOTURNO"
    assert item.dia_referencia == date(2026, 9, 30)


@pytest.mark.asyncio
async def test_planilha_mensal_monta_endereco_e_campos_extra(session: AsyncSession):
    svc = RecepcaoService(session)

    paciente_endereco = Paciente(
        nome="JOSE ENDERECO TESTE",
        num_cpf="11122233344",
        cns="111111111111111",
        dtnasc="19800101",
        sexo="M",
        raca="01",
        cidade="EXTREMOZ",
        logpcn="R. DAS FLORES",
        numpcn="123",
        bairro_pcnte="CENTRO",
        ddtel_pcnte="84",
        tel_pcnte="999998888",
    )
    session.add(paciente_endereco)
    await session.flush()
    await session.refresh(paciente_endereco)

    atd = RecepcaoAtendimento(
        paciente_id=paciente_endereco.id,
        registro=42,
        procedencia="SAMU",
        data_atendimento=datetime(2026, 9, 10, 9, 0, tzinfo=ZoneInfo("America/Sao_Paulo")),
    )
    session.add(atd)
    await session.flush()

    result = await svc.planilha_mensal(ano=2026, mes=9)
    item = next(i for i in result.items if i.atendimento_id == atd.id)

    assert item.registro == 42
    assert item.procedencia == "SAMU"
    assert item.endereco == "R. DAS FLORES, 123 - CENTRO"
    assert item.telefone == "84999998888"


@pytest.mark.asyncio
async def test_criar_atendimento(session: AsyncSession, paciente: Paciente):
    svc = RecepcaoService(session)
    from app.schemas.recepcao import RecepcaoCreate

    data = RecepcaoCreate(
        paciente_id=paciente.id,
        procedencia="SAMU",
    )
    result = await svc.criar(data)
    assert result.id is not None
    assert result.paciente_id == paciente.id
    assert result.procedencia == "SAMU"
    assert result.paciente is not None
    assert result.paciente.nome == "MARIA SILVA"


# ── Atendimento repetido (regra única: RecepcaoService._repetidos) ──────────

_SP = ZoneInfo("America/Sao_Paulo")


async def _registrar(session, paciente_id, hora, minuto, dia=10):
    a = RecepcaoAtendimento(
        paciente_id=paciente_id, data_atendimento=datetime(2026, 9, dia, hora, minuto, tzinfo=_SP),
    )
    session.add(a)
    await session.flush()
    return a


@pytest.mark.asyncio
async def test_repetido_marca_o_anterior_e_aponta_o_que_fica(
    session: AsyncSession, paciente: Paciente, paciente2: Paciente,
):
    """Dentro de 15 min (mesmo com outro paciente no meio) é repetido; o mais
    novo fica. Horas depois, no mesmo plantão, é retorno -- não é repetido."""
    primeiro = await _registrar(session, paciente.id, 10, 0)
    await _registrar(session, paciente2.id, 10, 5)
    corrigido = await _registrar(session, paciente.id, 10, 12)
    await _registrar(session, paciente2.id, 13, 0)
    retorno = await _registrar(session, paciente.id, 15, 0)

    itens = {i.atendimento_id: i for i in (await RecepcaoService(session).planilha_mensal(2026, 9)).items}
    assert itens[primeiro.id].repetido.atendimento_id == corrigido.id
    assert itens[corrigido.id].repetido is None
    assert itens[retorno.id].repetido is None


@pytest.mark.asyncio
async def test_repetido_logo_em_seguida_vale_mesmo_passando_de_15_min(session: AsyncSession, paciente: Paciente):
    a = await _registrar(session, paciente.id, 10, 0)
    b = await _registrar(session, paciente.id, 10, 40)  # ninguém no meio

    plantao = await RecepcaoService(session).planilha_plantao(date(2026, 9, 10), "DIURNO")
    assert {i.atendimento_id: i.repetido and i.repetido.atendimento_id for i in plantao.items} == {a.id: b.id, b.id: None}


@pytest.mark.asyncio
async def test_retorno_horas_depois_nao_e_repetido_mesmo_em_linhas_seguidas(session: AsyncSession, paciente: Paciente):
    """Madrugada vazia: veio às 20h e voltou às 3h sem ninguém no meio. São
    duas idas de verdade -- nenhuma é marcada nem pode ser removida."""
    ida = await _registrar(session, paciente.id, 20, 0)
    volta = await _registrar(session, paciente.id, 3, 0, dia=11)  # mesmo plantão noturno

    svc = RecepcaoService(session)
    plantao = await svc.planilha_plantao(date(2026, 9, 10), "NOTURNO")
    assert [i.repetido for i in plantao.items] == [None, None]
    for atendimento in (ida, volta):
        with pytest.raises(BusinessRuleError):
            await svc.remover_repetido(atendimento.id)


@pytest.mark.asyncio
@pytest.mark.parametrize("minutos,repetido", [(60, True), (61, False)])
async def test_linhas_seguidas_valem_ate_1_hora(session: AsyncSession, paciente: Paciente, minutos, repetido):
    a = await _registrar(session, paciente.id, 10, 0)
    await _registrar(session, paciente.id, 10 + minutos // 60, minutos % 60)

    itens = (await RecepcaoService(session).planilha_plantao(date(2026, 9, 10), "DIURNO")).items
    assert (next(i for i in itens if i.atendimento_id == a.id).repetido is not None) is repetido


@pytest.mark.asyncio
async def test_repetido_nao_atravessa_plantao(session: AsyncSession, paciente: Paciente):
    await _registrar(session, paciente.id, 18, 55)   # diurno
    await _registrar(session, paciente.id, 19, 2)    # noturno

    itens = (await RecepcaoService(session).planilha_mensal(2026, 9)).items
    assert all(i.repetido is None for i in itens)


@pytest.mark.asyncio
async def test_remover_repetido_usa_a_mesma_regra_da_planilha(
    session: AsyncSession, paciente: Paciente, paciente2: Paciente,
):
    svc = RecepcaoService(session)
    primeiro = await _registrar(session, paciente.id, 10, 0)
    await _registrar(session, paciente2.id, 10, 5)
    await _registrar(session, paciente.id, 10, 12)
    retorno_ida = await _registrar(session, paciente2.id, 14, 0)
    await _registrar(session, paciente.id, 14, 30)
    await _registrar(session, paciente2.id, 17, 0)

    with pytest.raises(BusinessRuleError):
        await svc.remover_repetido(retorno_ida.id)       # 3 h depois: retorno, fica
    await svc.remover_repetido(primeiro.id)
    assert await RecepcaoRepository(session).get_by_id(primeiro.id) is None
    assert await RecepcaoRepository(session).get_by_id(retorno_ida.id) is not None
