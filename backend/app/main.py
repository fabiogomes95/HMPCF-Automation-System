"""Entrada do backend: rotas, erros, tarefas de fundo e as telas compiladas."""
import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import router as v1_router
from app.core import erros
from app.core.config import settings
from app.core.rede import IpCliente
from app.core.exceptions import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    HMPCFError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)
from app.database.session import AsyncSessionLocal, engine
from app.services import push_service
from app.services.auditoria_service import AuditoriaService

RAIZ = Path(__file__).resolve().parent.parent.parent
DIST = RAIZ / "frontend" / "dist"
VERSAO = (RAIZ / "VERSAO").read_text(encoding="utf-8").strip() if (RAIZ / "VERSAO").exists() else "?"


log = logging.getLogger("uvicorn.error")  # o logger que o uvicorn já manda pro nssm_backend.log


async def _limpar_consultas_antigas() -> None:
    """Registros de CONSULTA da auditoria com mais de 1 ano saem sozinhos:
    na subida do sistema e depois 1x por dia."""
    while True:
        try:
            async with AsyncSessionLocal() as session:
                apagados = await AuditoriaService(session).apagar_consultas_antigas()
                await session.commit()
            if apagados:
                log.info("Auditoria: %d registros de consulta com mais de 1 ano apagados", apagados)
        except Exception:
            log.exception("Auditoria: falha ao apagar consultas antigas (tenta de novo amanhã)")
        await asyncio.sleep(24 * 60 * 60)


async def _alerta_movimento() -> None:
    """Avisa no celular da diretoria quando o dia passa do normal (ver
    push_service.checar_movimento). Sem chaves VAPID no .env, só dorme."""
    while True:
        await asyncio.sleep(15 * 60)
        if not push_service.ativo():
            continue
        try:
            async with AsyncSessionLocal() as session:
                if await push_service.checar_movimento(session):
                    log.info("Push: alerta de movimento enviado")
                await session.commit()
        except Exception:
            log.exception("Push: falha ao checar o movimento (tenta de novo em 15 min)")


@asynccontextmanager
async def lifespan(app: FastAPI):
    limpeza = asyncio.create_task(_limpar_consultas_antigas())
    alerta = asyncio.create_task(_alerta_movimento())
    yield
    limpeza.cancel()
    alerta.cancel()
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    version=VERSAO,
    description="Plataforma hospitalar HMPCF — backend modular PostgreSQL",
    lifespan=lifespan,
    # Oculta documentação em produção
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

# GZip comprime respostas JSON e arquivos de texto >= 1 KB
app.add_middleware(GZipMiddleware, minimum_size=1000)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(IpCliente)

app.include_router(v1_router, prefix="/api/v1")


# ── Exception handlers ────────────────────────────────────────────────────────

@app.exception_handler(UnauthorizedError)
async def _unauthorized(request, exc: UnauthorizedError):
    return JSONResponse(status_code=401, content={"error": exc.code, "message": exc.message})


@app.exception_handler(ForbiddenError)
async def _forbidden(request, exc: ForbiddenError):
    return JSONResponse(status_code=403, content={"error": exc.code, "message": exc.message})


@app.exception_handler(NotFoundError)
async def _not_found(request, exc: NotFoundError):
    return JSONResponse(status_code=404, content={"error": exc.code, "message": exc.message})


@app.exception_handler(ConflictError)
async def _conflict(request, exc: ConflictError):
    return JSONResponse(status_code=409, content={"error": exc.code, "message": exc.message})


@app.exception_handler(BusinessRuleError)
async def _business_rule(request, exc: BusinessRuleError):
    return JSONResponse(status_code=422, content={"error": exc.code, "message": exc.message})


@app.exception_handler(ValidationError)
async def _validation(request, exc: ValidationError):
    return JSONResponse(status_code=422, content={"error": exc.code, "message": exc.message})


@app.exception_handler(HMPCFError)
async def _hmpcf_generic(request, exc: HMPCFError):
    return JSONResponse(status_code=500, content={"error": exc.code, "message": exc.message})


@app.exception_handler(RequestValidationError)
async def _pydantic_validation(request: Request, exc: RequestValidationError):
    """Converte erros de validação Pydantic em mensagem legível."""
    erros = exc.errors()
    if erros:
        primeiro = erros[0]
        campo = " → ".join(str(p) for p in primeiro.get("loc", []) if p != "body")
        msg = primeiro.get("msg", "Dados inválidos")
        msg = msg.removeprefix("Value error, ")
        limite = primeiro.get("ctx") or {}
        if primeiro.get("type") == "string_too_long":
            msg = f"Texto longo demais: até {limite.get('max_length')} caracteres"
        elif primeiro.get("type") == "less_than_equal":
            msg = f"Número alto demais: até {limite.get('le')}"
        elif primeiro.get("type") == "greater_than_equal":
            msg = f"Número baixo demais: a partir de {limite.get('ge')}"
        detail = f"{msg} (campo: {campo})" if campo else msg
    else:
        detail = "Dados inválidos"
    return JSONResponse(status_code=422, content={"detail": detail})


@app.exception_handler(Exception)
async def _inesperado(request: Request, exc: Exception):
    """Erro que ninguém previu: anota no registro e responde sem detalhe."""
    rota = getattr(request.scope.get("route"), "path", "?")  # o modelo da rota, sem parâmetros
    erros.registrar("servidor", f"{request.method} {rota} | {type(exc).__name__} em {erros.onde(exc)}")
    return JSONResponse(status_code=500, content={"error": "ERRO_INTERNO", "message": "Erro no sistema. Tente de novo; se repetir, avise a TI."})


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health", tags=["infra"])
async def health():
    return {"status": "ok", "app": settings.APP_NAME, "env": settings.ENVIRONMENT}



# ── Frontend estático (produção) ──────────────────────────────────────────────
# Montado APÓS as rotas de API para não conflitar.
# Só ativa se o build Vite existir (frontend/dist/).

if DIST.exists():
    # /assets/ → bundles JS/CSS com hash (cache longo)
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="static-assets")

    # /img/ → imagens públicas copiadas do public/
    if (DIST / "img").exists():
        app.mount("/img", StaticFiles(directory=DIST / "img"), name="static-img")

    _NO_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"}
    _DIST_REAL = DIST.resolve()

    @app.get("/", include_in_schema=False)
    async def serve_index():
        return FileResponse(DIST / "index.html", headers=_NO_CACHE)

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        """Serve arquivos estáticos existentes ou index.html para rotas React."""
        # Rota de API inexistente devolve 404 de verdade -- se caísse no
        # index.html, a tela receberia HTML no lugar de JSON e ficaria em branco.
        if full_path == "api" or full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"error": "NOT_FOUND", "message": "Rota da API não encontrada"})
        # resolve() + is_relative_to: "../../backend/.env" (ou %2e%2e) nunca sai de frontend/dist
        p = (DIST / full_path).resolve()
        if p.is_relative_to(_DIST_REAL) and p.is_file():
            return FileResponse(p)
        return FileResponse(DIST / "index.html", headers=_NO_CACHE)
