"""App FastAPI do BPA local (porta 8503, só 127.0.0.1)."""
import os
from contextlib import asynccontextmanager

from fastapi import Body, FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

import bpa_gerador as bpa
from bpa_local import config
from bpa_local.api.rotas import router
from bpa_local.cache import cache
from bpa_local.services import atualizacao, backup_lotes, migracao_auto


@asynccontextmanager
async def lifespan(app: FastAPI):
    cache.carregar_tudo()
    migracao_auto.executar_se_preciso()  # 1ª abertura do dia: migra em segundo plano
    backup_lotes.iniciar()               # lotes de digitação -> servidor (e dali pro Google Drive)
    yield


app = FastAPI(
    title="BPA local HMPCF",
    lifespan=lifespan,
    docs_url=None, redoc_url=None, openapi_url=None,
)


# ── Quem pode chamar ──────────────────────────────────────────────────────────
@app.middleware("http")
async def origem_autorizada(request: Request, call_next):
    """Aceita só o sistema do hospital e a própria página local; responde o
    preflight do navegador e devolve os cabeçalhos de CORS / Private Network
    Access que o Chrome exige pra uma página da rede chamar o próprio PC."""
    # Contra DNS rebinding: um site que aponta o próprio nome pra 127.0.0.1 é
    # "same-origin" pro navegador, mas chega com o nome dele no Host.
    if request.headers.get("host", "").lower() not in config.ENDERECOS_LOCAIS:
        return JSONResponse({"ok": False, "erro": "Endereço não autorizado"}, status_code=403)
    origem = (request.headers.get("origin") or "").rstrip("/")
    local = origem in config.ORIGENS_LOCAIS
    do_sistema = bool(origem) and not local and await run_in_threadpool(config.origem_do_sistema, origem)
    if origem and not do_sistema and not local:
        return JSONResponse({"ok": False, "erro": "Origem não autorizada"}, status_code=403)
    # Sem Origin: o navegador ainda diz de onde veio. "cross-site"/"same-site" é
    # outra página (ex.: <img src=".../api/migracao/stream"> num site qualquer,
    # que gravaria no Firebird). Sistema e /ui mandam Origin ou "same-origin";
    # endereço digitado manda "none"; scripts locais não mandam o cabeçalho.
    if not origem and request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
        return JSONResponse({"ok": False, "erro": "Origem não autorizada"}, status_code=403)

    resp = Response(status_code=204) if request.method == "OPTIONS" else await call_next(request)
    if do_sistema:
        resp.headers["Access-Control-Allow-Origin"] = origem
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
        resp.headers["Access-Control-Allow-Private-Network"] = "true"
        resp.headers["Access-Control-Max-Age"] = "600"
        resp.headers["Vary"] = "Origin"
    return resp


app.include_router(router)


@app.exception_handler(bpa.LoteError)
def lote_invalido(request: Request, erro: bpa.LoteError):
    return JSONResponse({"ok": False, "erro": str(erro)})


# ── Estado (pra aba BPA do sistema saber se o BPA local está vivo) ────────────
@app.get("/api/status")
def status():
    # A aba BPA consulta isto ao abrir e a cada 30 s -- também é o gatilho da
    # migração automática quando o BPA ficou ligado de um dia pro outro.
    migracao_auto.executar_se_preciso()
    return {
        "ok": not cache.erro,
        "pacientes": len(cache.pacientes),
        "profissionais": len(cache.profissionais),
        "erro_firebird": cache.erro,
        "migracao_auto": migracao_auto.estado(),
        "backup_lotes": backup_lotes.estado(),
        "pasta_lotes": os.environ.get("BPA_LOTES_DIR", ""),
        "versao": atualizacao.VERSAO,
        "numero": atualizacao.NUMERO,
        "computador": backup_lotes.NOTEBOOK,
        "inicio": atualizacao.INICIO,
        "aviso_atualizacao": atualizacao.ultimo_aviso(),
    }


# ── Botão "Atualizar" da aba BPA ──────────────────────────────────────────────
@app.get("/api/atualizacao")
def atualizacao_disponivel():
    return atualizacao.verificar()


@app.post("/api/atualizacao")
def atualizar_bpa(instalar: bool = Body(False, embed=True)):
    if migracao_auto.estado().get("situacao") == "rodando":
        return {"ok": False, "erro": "A migração está rodando. Espere terminar e tente de novo."}
    atualizacao.aplicar(instalar)
    return {"ok": True}


# ── Telas novas servidas pelo próprio BPA (sem o servidor do hospital) ────────
# Mesmas telas da aba BPA do sistema, montadas em bpa/ui/ por "npm run build:bpa".
# Modo offline: se a rede do hospital cair, o faturamento continua por aqui.
_UI = config.BASE / "ui"
if (_UI / "assets").exists():
    app.mount("/ui/assets", StaticFiles(directory=_UI / "assets"), name="ui-assets")


@app.get("/ui", include_in_schema=False)
def ui_sem_barra():
    return RedirectResponse("/ui/")


@app.get("/ui/", include_in_schema=False)
def ui():
    return FileResponse(_UI / "bpa-local.html", headers={"Cache-Control": "no-cache"})


@app.get("/", include_in_schema=False)
def raiz():
    return RedirectResponse("/ui/")
