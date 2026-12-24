"""O que as rotas recebem prontas: sessão do banco, usuário logado e permissões."""
from typing import Annotated, Optional

from fastapi import Cookie, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.rede import veio_pelo_tailscale
from app.database.session import get_db
from app.models.usuario import PERFIS, Usuario
from app.services.auth_service import AuthService

# Tipo anotado para injeção de sessão nos endpoints.
# Uso: async def endpoint(session: DBSession) -> ...
# scope="function": o commit do get_db roda ANTES de a resposta sair. No padrão
# do FastAPI ele rodaria depois, e a tela receberia "salvo" mesmo com o commit
# falhando.
DBSession = Annotated[AsyncSession, Depends(get_db, scope="function")]

# Auto-login do terminal da recepção: só pedido que nasce NESTE PC (loopback).
# Por isso nada de proxy local na frente do backend (nginx, `tailscale serve`/
# `funnel`): o pedido de fora chegaria como 127.0.0.1 e entraria sem senha. O
# HTTPS do Tailscale é o próprio uvicorn com certificado (HMPCF-Backend-TLS).
_HOSTS_LOOPBACK = {"127.0.0.1", "::1", "::ffff:127.0.0.1"}
# Sec-Fetch-Site que o navegador manda em toda fetch/XHR moderna: "same-origin"
# quando quem chamou é a própria aplicação, ausente/"none" quando não é
# navegador (script local, curl). "cross-site" é uma aba de OUTRO site
# chamando a API local -- isso não deve entrar pelo bypass.
_SEC_FETCH_SITE_CONFIAVEIS = {None, "same-origin", "none"}


# Pedido vindo de fora do hospital (Tailscale) -- usado pra mascarar CPF/SUS.
PeloTailscale = Annotated[bool, Depends(veio_pelo_tailscale)]


def barrar_de_fora(usuario: Usuario, request: Request) -> None:
    """Pelo Tailscale só entra o login do CELULAR da diretoria (tipo pessoa).
    O login do PC da direção, a TI e os demais só dentro do hospital."""
    if not veio_pelo_tailscale(request):
        return
    if usuario.role == "diretoria" and usuario.tipo != "pc":
        return
    raise ForbiddenError("Fora do hospital só entra o login do celular da diretoria")


def _auto_login_elegivel(request: Request) -> bool:
    if not settings.AUTO_LOGIN_LOCAL:
        return False
    if request.client is None or request.client.host not in _HOSTS_LOOPBACK:
        return False
    return request.headers.get("sec-fetch-site") in _SEC_FETCH_SITE_CONFIAVEIS


async def get_current_user(
    request: Request,
    session: DBSession,
    session_token: Annotated[Optional[str], Cookie(alias=settings.SESSION_COOKIE_NAME)] = None,
) -> Usuario:
    """Lê o cookie de sessão e valida contra a tabela `sessoes`.
    Levanta UnauthorizedError (→ 401) se ausente/expirada/inválida.

    Exceção: acesso elegível pro auto-login local (loopback, AUTO_LOGIN_LOCAL
    ligado, chamada não veio de outra página via fetch/XHR cross-site) usa
    AUTO_LOGIN_USERNAME sempre que não há sessão válida -- cookie ausente OU
    expirado/inválido -- é assim que o terminal fixo da recepção nunca trava
    na tela de login, mesmo depois do cookie expirar. Quem acessa de outra
    máquina pela rede sempre tem um IP de origem diferente de loopback, então
    cai no fluxo de login normal."""
    auth = AuthService(session)
    try:
        usuario = await auth.validar_sessao(session_token)
    except UnauthorizedError:
        if not _auto_login_elegivel(request):
            raise
        usuario = await auth.usuario_para_auto_login(settings.AUTO_LOGIN_USERNAME)
        if usuario is None:
            raise
    if usuario.role not in PERFIS:
        raise ForbiddenError("Perfil do usuário não reconhecido — peça à TI para corrigir")
    barrar_de_fora(usuario, request)
    barrar_fora_da_area(usuario, request.url.path, request.method)
    return usuario


# Perfis de área fechada -- lista do que PODEM, não do que não podem: rota nova
# do sistema já nasce fechada pra eles.
#   diretoria: telas dela (celular e computador) + SÓ LEITURA da Planilha e do
#     Histórico. Acessada também de fora do hospital (Tailscale).
#   psicologia: só a tela dela (sigilo), mais login/troca de senha.
AREAS_FECHADAS: dict[str, tuple[tuple[str, ...], tuple[str, ...], str]] = {
    # papel: (prefixos com qualquer método, prefixos só GET, mensagem)
    "diretoria": (
        ("/api/v1/auth/", "/api/v1/diretoria/"),
        ("/api/v1/recepcao/planilha", "/api/v1/entradas"),
        "A diretoria só consulta: Painel, Planilha e Histórico",
    ),
    "psicologia": (
        ("/api/v1/auth/", "/api/v1/psicologia/"),
        (),
        "A psicologia acessa só a tela da Psicologia",
    ),
}
# compatibilidade com quem importava o nome antigo
PREFIXOS_DIRETORIA = AREAS_FECHADAS["diretoria"][0]


def barrar_fora_da_area(usuario: Usuario, caminho: str, metodo: str = "GET") -> None:
    area = AREAS_FECHADAS.get(usuario.role)
    if area is None:
        return
    livres, so_leitura, mensagem = area
    if caminho.startswith(livres):
        return
    if metodo in ("GET", "HEAD") and so_leitura and caminho.startswith(so_leitura):
        return
    raise ForbiddenError(mensagem)


def barrar_diretoria_fora_da_area(usuario: Usuario, caminho: str, metodo: str = "GET") -> None:
    barrar_fora_da_area(usuario, caminho, metodo)


# Tipo anotado para exigir sessão válida num endpoint.
# Uso: async def endpoint(session: DBSession, usuario: CurrentUser) -> ...
CurrentUser = Annotated[Usuario, Depends(get_current_user)]


async def get_ti_user(usuario: CurrentUser) -> Usuario:
    if usuario.role != "ti":
        raise ForbiddenError("Acesso restrito ao perfil TI")
    return usuario


TIUser = Annotated[Usuario, Depends(get_ti_user)]


async def get_faturamento_user(usuario: CurrentUser) -> Usuario:
    if usuario.role not in ("faturamento", "ti"):
        raise ForbiddenError("Acesso restrito ao faturamento e à TI")
    return usuario


FaturamentoUser = Annotated[Usuario, Depends(get_faturamento_user)]


async def get_equipe_user(usuario: CurrentUser) -> Usuario:
    """Quem trabalha no sistema: recepção, faturamento e TI (a diretoria tem o app dela)."""
    if usuario.role not in ("recepcao", "faturamento", "ti"):
        raise ForbiddenError("Acesso restrito à recepção, ao faturamento e à TI")
    return usuario


EquipeUser = Annotated[Usuario, Depends(get_equipe_user)]


async def get_consulta_user(usuario: CurrentUser) -> Usuario:
    """Quem CONSULTA o Histórico: a equipe e a diretoria (só leitura, ver AREAS_FECHADAS)."""
    if usuario.role not in ("recepcao", "faturamento", "ti", "diretoria"):
        raise ForbiddenError("Acesso restrito à equipe e à diretoria")
    return usuario


ConsultaUser = Annotated[Usuario, Depends(get_consulta_user)]


async def get_recepcao_ou_ti_user(usuario: CurrentUser) -> Usuario:
    """Quem monta a planilha do mês: recepção e TI (faturamento e diretoria só olham)."""
    if usuario.role not in ("recepcao", "ti"):
        raise ForbiddenError("Só a recepção e a TI ajustam a planilha")
    return usuario


RecepcaoOuTIUser = Annotated[Usuario, Depends(get_recepcao_ou_ti_user)]


async def get_diretoria_user(usuario: CurrentUser) -> Usuario:
    # TI entra também, pra conferir as telas da diretoria.
    if usuario.role not in ("diretoria", "ti"):
        raise ForbiddenError("Acesso restrito à diretoria e à TI")
    return usuario


DiretoriaUser = Annotated[Usuario, Depends(get_diretoria_user)]


async def get_psicologia_user(usuario: CurrentUser) -> Usuario:
    # TI entra também, pra suporte e administração.
    if usuario.role not in ("psicologia", "ti"):
        raise ForbiddenError("Acesso restrito à psicologia e à TI")
    return usuario


PsicologiaUser = Annotated[Usuario, Depends(get_psicologia_user)]
