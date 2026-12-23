"""Popula o banco do Dev com pacientes INVENTADOS e logins de teste.

Só roda contra o banco hmpcf_dev. Uso: backend\\.venv\\Scripts\\python scripts\\dev\\popular_dev.py
"""
import random
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "backend"))

import bcrypt  # noqa: E402
from sqlalchemy import create_engine, func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.models.paciente import Paciente  # noqa: E402
from app.models.recepcao_atendimento import RecepcaoAtendimento  # noqa: E402
from app.models.usuario import Usuario  # noqa: E402

if settings.POSTGRES_DB != "hmpcf_dev" or settings.ENVIRONMENT != "development":
    sys.exit("Só roda no ambiente Dev (banco hmpcf_dev).")

NOMES = ["ANA", "BRUNO", "CARLA", "DANIEL", "ELISA", "FABRICIO", "GABRIELA", "HEITOR", "IRENE", "JONAS"]
SOBRENOMES = ["EXEMPLO", "MODELO", "FICTICIO", "AMOSTRA"]


def cpf_inventado(n: int) -> str:
    base = [int(d) for d in f"{900000000 + n * 137:09d}"]
    for peso in (10, 11):
        base.append(sum(d * (peso - i) for i, d in enumerate(base)) * 10 % 11 % 10)
    return "".join(map(str, base))


def main() -> None:
    random.seed(1)
    with Session(create_engine(settings.database_url_sync)) as s:
        if s.scalar(select(func.count()).select_from(Paciente)):
            sys.exit("O banco do Dev já tem pacientes; nada foi feito.")
        senha = secrets.token_urlsafe(9)
        resumo = bcrypt.hashpw(senha.encode(), bcrypt.gensalt()).decode()
        logins = [("ti", "ti", "pessoa"), ("recepcao", "recepcao", "pc"), ("faturamento", "faturamento", "pc"),
                  ("psicologia", "psicologia", "pessoa"), ("diretor", "diretoria", "pessoa")]
        s.add_all(Usuario(username=u, role=r, tipo=t, password_hash=resumo, nome_exibicao=f"{u} (dev)")
                  for u, r, t in logins)
        pacientes = [Paciente(nome=f"{n} {sn} DA SILVA", num_cpf=cpf_inventado(i), sexo=random.choice("MF"),
                              raca="03", dtnasc=f"{random.randint(1945, 2020)}{random.randint(1, 12):02d}{random.randint(1, 28):02d}",
                              logpcn="RUA DE TESTE", numpcn=str(i + 1), bairro_pcnte="CENTRO", cidade="EXTREMOZ", estado="RN")
                     for i, (sn, n) in enumerate((sn, n) for sn in SOBRENOMES for n in NOMES)]
        s.add_all(pacientes)
        s.flush()
        agora = datetime.now(timezone.utc)
        procedencias = ["NORMAL"] * 8 + ["SAMU", "OBS", "TROCA", "GUARDA"]
        s.add_all(RecepcaoAtendimento(paciente_id=random.choice(pacientes).id, registro=(i % 120) + 1,
                                      procedencia=random.choice(procedencias),
                                      data_atendimento=agora - timedelta(minutes=random.randint(1, 60 * 24 * 60)))
                  for i in range(600))
        s.commit()
    arquivo = RAIZ / "dados" / "logins-dev.txt"
    arquivo.parent.mkdir(exist_ok=True)
    arquivo.write_text("Logins do ambiente DEV (não valem na produção)\n"
                       + "".join(f"{u}\n" for u, _, _ in logins) + f"senha de todos: {senha}\n", encoding="utf-8")
    print(f"40 pacientes, 600 atendimentos e 5 logins criados. Senha em {arquivo}")


if __name__ == "__main__":
    main()
