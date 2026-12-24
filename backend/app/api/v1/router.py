"""Junta as rotas da API v1."""
from fastapi import APIRouter

from app.api.v1.endpoints import auditoria, auth, diretoria, entradas, pacientes, psicologia, recepcao, sistema, ti

router = APIRouter()

router.include_router(auth.router,      prefix="/auth",      tags=["auth"])
router.include_router(pacientes.router, prefix="/pacientes", tags=["pacientes"])
router.include_router(recepcao.router,  prefix="/recepcao",  tags=["recepcao"])
router.include_router(auditoria.router, prefix="/auditoria", tags=["auditoria"])
router.include_router(ti.router,        prefix="/ti",        tags=["ti"])
router.include_router(entradas.router,  prefix="/entradas",  tags=["entradas"])
router.include_router(diretoria.router, prefix="/diretoria", tags=["diretoria"])
router.include_router(psicologia.router, prefix="/psicologia", tags=["psicologia"])
router.include_router(sistema.router,   prefix="/sistema",   tags=["sistema"])
