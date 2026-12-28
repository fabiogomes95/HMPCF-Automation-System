"""Configurações do backend, lidas do .env."""
import os
from typing import Literal
from urllib.parse import quote_plus
from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

# .env fica em backend/ — dois níveis acima de app/core/
_ENV_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    ".env",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "HMPCF"
    ENVIRONMENT: Literal["development", "staging", "production"] = "development"

    # CORS — em produção LAN pode ficar ["*"] pois frontend e backend são mesma origem
    CORS_ORIGINS: list[str] = ["*"]

    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str = "hmpcf"

    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20
    DATABASE_POOL_PRE_PING: bool = True

    # Pasta do backup diário (scripts/servidor/backup_postgres.bat) -- o Painel mostra se está em dia
    BACKUP_DIR: str = "C:/HMPCF/backups"

    # Versões do BPA Magnético e das tabelas (BDSIA) achadas pelo monitor -- a aba
    # BPA avisa quando sai uma nova (app/services/siasus_service.py)
    SIASUS_FILE: str = "C:/HMPCF/siasus.json"

    # Registro de erros do sistema e das telas (app/core/erros.py), um arquivo por mês
    ERROS_DIR: str = "C:/HMPCF/logs"

    # Ordem/hora ajustadas à mão na Planilha de Atendimentos -- só visual,
    # fica neste arquivo e não no banco (ver app/services/planilha_ajustes_service.py)
    PLANILHA_AJUSTES_FILE: str = "C:/HMPCF/planilha_ajustes.json"

    # Planilhas manuais da recepção (dados reais). O ambiente Dev aponta pra uma
    # pasta própria, pra "Reimportar" nunca trazer paciente real.
    PLANILHAS_DIR: str = r"C:\HMPCF\planilhas_manuais"

    # Autenticação (sessão por cookie httpOnly — ver app/services/auth_service.py)
    SESSION_COOKIE_NAME: str = "hmpcf_session"
    SESSION_TTL_HOURS: int = 12
    # Usado quando o login marca "manter conectado neste computador" — terminal
    # de recepção fica logado o tempo todo, só desloga se o navegador/PC for
    # reiniciado e o cookie expirar de fato (365 dias cobre isso na prática).
    SESSION_TTL_LEMBRAR_HORAS: int = 24 * 365
    # Perfil diretoria entra pelo celular, que pode ser perdido: mesmo com
    # "manter conectado", a sessão vence em 30 dias e pede a senha de novo.
    SESSION_TTL_DIRETORIA_HORAS: int = 24 * 30
    # A TI vê tudo e é fácil esquecer de sair: nunca passa disto.
    SESSION_TTL_TI_HORAS: int = 12

    # Município do hospital -- o resto entra como "de fora" nas telas da diretoria.
    MUNICIPIO_SEDE: str = "EXTREMOZ"

    # Notificações no celular da diretoria (Web Push). Só ligam com as duas
    # chaves preenchidas -- gerar com scripts/gerar_chaves_push.py -- e com o
    # sistema aberto por HTTPS (ver docs/DIRETORIA.md).
    VAPID_PUBLIC_KEY: str = ""
    VAPID_PRIVATE_KEY: str = ""
    VAPID_CONTATO: str = "mailto:ti@extremoz.rn.gov.br"
    # Avisa quando o dia passa X% da média do mesmo dia da semana (mesma hora),
    # com pelo menos N atendimentos, uma vez por dia e só neste horário.
    ALERTA_MOVIMENTO_PCT: int = 30
    ALERTA_MOVIMENTO_MIN: int = 15
    ALERTA_HORA_INICIO: int = 7
    ALERTA_HORA_FIM: int = 22
    # Pasta da marca "já avisou hoje" (vale pros dois processos). Vazio = a mesma
    # dos ajustes da Planilha.
    ALERTA_MARCA_DIR: str = ""

    # Acesso feito na própria máquina (loopback, ex.: terminal fixo da
    # recepção abrindo http://localhost:8001) pula a tela de login e usa
    # direto este usuário. Acesso de outra máquina pela rede (ex.:
    # http://IP-DO-SERVIDOR:8001) continua exigindo login normalmente —
    # ver app/api/deps.py. Desligado por padrão -- precisa ser ligado
    # explicitamente no .env de cada máquina que deve ter esse
    # comportamento (ex.: só o terminal fixo da recepção).
    AUTO_LOGIN_LOCAL: bool = False
    AUTO_LOGIN_USERNAME: str = "recepcao"

    @computed_field
    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{quote_plus(self.POSTGRES_PASSWORD)}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @computed_field
    @property
    def database_url_sync(self) -> str:
        """URL síncrona usada exclusivamente pelo Alembic."""
        return (
            f"postgresql+psycopg2://{self.POSTGRES_USER}:{quote_plus(self.POSTGRES_PASSWORD)}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"


settings = Settings()
