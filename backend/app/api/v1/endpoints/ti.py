"""Endpoints exclusivos do perfil TI — gerenciamento de usuários e atendimentos."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from app.api.deps import TIUser, DBSession
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.models.usuario import PERFIS, Usuario
from app.repositories.sessao_repository import SessaoRepository
from app.repositories.usuario_repository import UsuarioRepository
from app.services.auditoria_service import AuditoriaService
from app.services.auth_service import checar_senha_nova, gerar_hash_senha
from app.services.recepcao_service import RecepcaoService
from app.services.painel_service import Periodo, montar_painel

router = APIRouter()

ROLES_VALIDOS = PERFIS
TIPOS_VALIDOS = ("pessoa", "pc")


class CriarUsuarioInput(BaseModel):
    username: str
    password: str
    role: str  # "recepcao" | "faturamento" | "ti" | "diretoria" | "psicologia"
    tipo: str = "pessoa"  # "pessoa" | "pc"
    nome_exibicao: Optional[str] = None


class DadosUsuarioInput(BaseModel):
    """Só o que dá pra mudar sem afetar o login: tipo e nome de exibição.
    O login (username) não muda -- pra padronizar, cria o novo e desativa o antigo."""
    tipo: Optional[str] = None
    nome_exibicao: Optional[str] = None


def _checar_tipo(tipo: str) -> str:
    if tipo not in TIPOS_VALIDOS:
        raise BusinessRuleError("Tipo inválido: use pessoa ou pc")
    return tipo


def _limpar_nome(nome: Optional[str]) -> Optional[str]:
    nome = (nome or "").strip()
    if len(nome) > 80:
        raise BusinessRuleError("Nome de exibição: no máximo 80 letras")
    return nome or None


class ResetarSenhaInput(BaseModel):
    nova_senha: str


class AtivoInput(BaseModel):
    ativo: bool


class UsuarioOut(BaseModel):
    id: int
    username: str
    role: str
    tipo: str = "pessoa"
    nome_exibicao: Optional[str] = None
    ativo: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


@router.get("/usuarios", response_model=list[UsuarioOut])
async def listar_usuarios(session: DBSession, _: TIUser) -> list[UsuarioOut]:
    repo = UsuarioRepository(session)
    users = await repo.list(order_by=Usuario.username, limit=1000)  # padrão do repo é 20
    return [UsuarioOut.model_validate(u) for u in users]


@router.post("/usuarios", response_model=UsuarioOut, status_code=201)
async def criar_usuario(dados: CriarUsuarioInput, session: DBSession, usuario: TIUser) -> UsuarioOut:
    username = dados.username.strip()
    if not username:
        raise BusinessRuleError("Login é obrigatório")
    if dados.role not in ROLES_VALIDOS:
        raise BusinessRuleError(f"Perfil inválido: use {' ou '.join(ROLES_VALIDOS)}")
    if len(username) > 50 or not all(c.isalnum() or c in "-_." for c in username):
        raise BusinessRuleError("Login: até 50 letras, números, hífen, ponto ou sublinhado (sem espaço)")
    tipo = _checar_tipo(dados.tipo)
    nome = _limpar_nome(dados.nome_exibicao)
    checar_senha_nova(dados.password)
    repo = UsuarioRepository(session)
    if await repo.get_by_username(username):
        raise ConflictError(f"Usuário '{username}' já existe")
    pw_hash = await gerar_hash_senha(dados.password)
    try:
        async with session.begin_nested():
            user = await repo.add(Usuario(username=username, password_hash=pw_hash, role=dados.role,
                                          tipo=tipo, nome_exibicao=nome))
    except IntegrityError as e:  # dois cliques em "Criar" ao mesmo tempo
        raise ConflictError(f"Usuário '{username}' já existe") from e
    await AuditoriaService(session).registrar(usuario, "criar", "usuario", user.id, campos_alterados=["role", "tipo"])
    return UsuarioOut.model_validate(user)


@router.patch("/usuarios/{usuario_id}", response_model=UsuarioOut)
async def atualizar_dados_usuario(usuario_id: int, dados: DadosUsuarioInput, session: DBSession, usuario: TIUser) -> UsuarioOut:
    """Muda tipo (pc/pessoa) e nome de exibição. Não mexe em senha nem perfil;
    mudar o tipo derruba as sessões abertas do login."""
    repo = UsuarioRepository(session)
    user = await repo.get(usuario_id)
    if not user:
        raise NotFoundError("Usuário", usuario_id)
    campos = []
    if dados.tipo is not None and dados.tipo != user.tipo:
        user.tipo = _checar_tipo(dados.tipo)
        campos.append("tipo")
    if dados.nome_exibicao is not None:
        nome = _limpar_nome(dados.nome_exibicao)
        if nome != user.nome_exibicao:
            user.nome_exibicao = nome
            campos.append("nome_exibicao")
    if campos:
        await session.flush()
        # A duração da sessão e o acesso de fora dependem do tipo: entra de novo.
        if "tipo" in campos and usuario_id != usuario.id:
            await SessaoRepository(session).delete_do_usuario(usuario_id)
        await AuditoriaService(session).registrar(usuario, "atualizar", "usuario", usuario_id, campos_alterados=campos)
    return UsuarioOut.model_validate(user)


@router.patch("/usuarios/{usuario_id}/senha")
async def resetar_senha(usuario_id: int, dados: ResetarSenhaInput, session: DBSession, usuario: TIUser) -> dict:
    checar_senha_nova(dados.nova_senha)
    repo = UsuarioRepository(session)
    user = await repo.get(usuario_id)
    if not user:
        raise NotFoundError("Usuário", usuario_id)
    user.password_hash = await gerar_hash_senha(dados.nova_senha)
    # Senha resetada = quem estava logado com a senha antiga precisa entrar de novo.
    await SessaoRepository(session).delete_do_usuario(usuario_id)
    await session.flush()
    await AuditoriaService(session).registrar(usuario, "atualizar", "usuario", usuario_id, campos_alterados=["senha"])
    return {"status": "ok"}


@router.patch("/usuarios/{usuario_id}/ativo")
async def toggle_ativo(usuario_id: int, dados: AtivoInput, session: DBSession, usuario: TIUser) -> dict:
    if usuario_id == usuario.id and not dados.ativo:
        raise BusinessRuleError("Você não pode desativar a própria conta")
    repo = UsuarioRepository(session)
    user = await repo.get(usuario_id)
    if not user:
        raise NotFoundError("Usuário", usuario_id)
    user.ativo = dados.ativo
    if not dados.ativo:
        await SessaoRepository(session).delete_do_usuario(usuario_id)
    await session.flush()
    await AuditoriaService(session).registrar(usuario, "atualizar", "usuario", usuario_id, campos_alterados=["ativo"])
    return {"status": "ok"}


# ── Atendimentos ─────────────────────────────────────────────────────────────

@router.delete("/atendimentos/{atendimento_id}", status_code=200)
async def excluir_atendimento(atendimento_id: int, session: DBSession, usuario: TIUser) -> dict:
    """Exclui um atendimento pelo ID (somente TI) -- registrado na auditoria."""
    await RecepcaoService(session, usuario).remover(atendimento_id)
    return {"status": "ok"}


# ── Painel gerencial ─────────────────────────────────────────────────────────

@router.get("/painel")
async def painel(session: DBSession, _: TIUser, periodo: Periodo = Query("30d")) -> dict:
    """Agregados da recepção (substitui o antigo dashboard Streamlit) -- só números, nenhum dado pessoal."""
    return await montar_painel(session, periodo)
