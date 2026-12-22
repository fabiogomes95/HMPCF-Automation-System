"""O commit tem que acontecer ANTES da resposta sair (app/api/deps.DBSession).

Sem isso a tela recebia "salvo" e, se o commit falhasse depois, o dado se
perdia sem ninguém saber."""
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import DBSession
from app.database import session as banco


class _SessaoFalsa:
    """Só o que o get_db usa; `falha` faz o commit estourar."""

    def __init__(self, falha: bool) -> None:
        self.falha = falha
        self.desfez = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def commit(self):
        if self.falha:
            raise RuntimeError("banco caiu na hora de gravar")

    async def rollback(self):
        self.desfez = True

    async def close(self):
        pass


def _gravar(monkeypatch, falha: bool):
    sessao = _SessaoFalsa(falha)
    monkeypatch.setattr(banco, "AsyncSessionLocal", lambda: sessao)
    app = FastAPI()

    @app.post("/gravar", status_code=201)
    async def gravar(session: DBSession):
        return {"ok": True}

    resposta = TestClient(app, raise_server_exceptions=False).post("/gravar")
    return resposta, sessao


def test_commit_que_falha_nao_responde_sucesso(monkeypatch):
    resposta, sessao = _gravar(monkeypatch, falha=True)
    assert resposta.status_code == 500
    assert sessao.desfez


def test_commit_que_funciona_responde_normal(monkeypatch):
    resposta, sessao = _gravar(monkeypatch, falha=False)
    assert resposta.status_code == 201
    assert not sessao.desfez
