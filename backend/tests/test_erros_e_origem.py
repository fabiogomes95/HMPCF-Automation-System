"""Registro de erros em arquivo e o computador de origem na auditoria."""
import pytest

from app.core import erros
from app.core.config import settings
from app.core.rede import IpCliente, ip_cliente


def test_registro_de_erro_nao_leva_mensagem_nem_dado(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ERROS_DIR", str(tmp_path))

    def quebra():
        raise ValueError("CPF 111.444.777-35 de PESSOA TESTE")

    try:
        quebra()
    except ValueError as e:
        erros.registrar("servidor", f"GET /api/v1/pacientes/{{id}} | {type(e).__name__} em {erros.onde(e)}")
    texto = next(tmp_path.glob("erros-*.log")).read_text(encoding="utf-8")
    assert "ValueError" in texto and "quebra" in texto
    assert "111" not in texto and "PESSOA" not in texto


def test_numeros_longos_somem_do_erro_de_tela():
    assert erros.sem_numeros("falhou 11144477735 e 111.444.777-35 linha 42") == "falhou # e # linha 42"


@pytest.mark.asyncio
async def test_o_endereco_de_quem_pediu_fica_disponivel():
    visto = []

    async def app(scope, receive, send):
        visto.append(ip_cliente.get())

    await IpCliente(app)({"type": "http", "client": ("192.168.1.50", 5000)}, None, None)
    assert visto == ["192.168.1.50"]
    assert ip_cliente.get() is None
