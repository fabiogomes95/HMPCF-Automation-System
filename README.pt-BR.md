# HMPCF Automation System

Português · [English](README.md)

Sistema do Hospital Municipal Pres. Café Filho (Extremoz/RN): recepção digital,
painel gerencial e faturamento SUS (BPA). Substitui o boletim e as planilhas
preenchidos à mão. Em produção.

![Painel gerencial com atendimentos por dia e por hora](docs/img/painel.webp)

![Recepção com o boletim de atendimento A4](docs/img/recepcao.webp)

Os prints usam dados inventados.

## O que faz

- **Recepção:** cadastro do paciente e boletim A4; imprimir já registra o atendimento.
- **Planilha:** atendimentos do mês por plantão, com os repetidos marcados.
- **Histórico:** entradas do paciente no sistema e nas planilhas manuais desde 2021.
- **Painel:** movimento por dia, plantão e hora, e a saúde do backup.
- **Diretoria:** app de consulta no celular, com CPF e SUS mascarados.
- **Psicologia:** registro de quem foi atendido e quando, em área fechada.
- **BPA:** digitação, enfermeiros, nutrição e conferência, com o arquivo BPA-I
  pronto para o BPA Magnético.
- **TI:** correção de atendimentos, auditoria e usuários.

Cada perfil (`recepcao`, `faturamento`, `ti`, `diretoria`, `psicologia`) só
acessa as telas dele, e a regra é conferida no servidor.

## Decisões técnicas

- O BPA roda em cada notebook do faturamento, ao lado do Firebird do BPA
  Magnético, e continua funcionando sem rede.
- O layout BPA-I (DATASUS) é validado byte a byte nos testes.
- Toda escrita e toda consulta à ficha de um paciente vão para a auditoria (LGPD).
- Pela rede, o banco só aceita um usuário de leitura, que também grava a cópia
  dos lotes do BPA.
- O backup diário é criptografado e copiado para fora do servidor.
- O script de atualização volta sozinho para a versão anterior se algo falhar.

## Rodar localmente

Precisa de Python 3.12+, Node.js 20 e PostgreSQL 16. Os comandos são para o
PowerShell, porque o sistema roda em Windows.

1. Crie o banco `hmpcf_dev` e copie `backend\.env.example` para `backend\.env`.
   Nele, preencha `POSTGRES_PASSWORD` e troque para `POSTGRES_DB=hmpcf_dev`.
2. Instale, crie as tabelas e gere os dados inventados:

   ```powershell
   cd backend
   python -m venv .venv
   .venv\Scripts\pip install -r requirements-dev.txt
   .venv\Scripts\python -m alembic upgrade head
   .venv\Scripts\python ..\scripts\dev\popular_dev.py
   cd ..\frontend
   npm ci
   cd ..
   ```

3. Suba o sistema em `http://127.0.0.1:8002`:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\dev\iniciar-dev.ps1
   ```

Os logins ficam em `dados\logins-dev.txt`. Para mexer nas telas com recarga
automática, rode também `npm run dev` em `frontend\` (porta 5174).

## Testes

```powershell
cd backend;  .venv\Scripts\python -m pytest -q   # usa o banco hmpcf_test e apaga as tabelas dele
cd bpa;      .venv\Scripts\python -m pytest -q   # Firebird simulado; .venv próprio
cd frontend; npm test
```

Rodam no GitHub Actions a cada envio para `main` e `dev`.

## Stack

- **Backend:** Python, FastAPI, SQLAlchemy 2 (async), Alembic, PostgreSQL 16
- **Telas:** React 18, Vite 5
- **BPA local:** FastAPI, Firebird
- **Produção:** Windows, com serviços via nssm

## Documentação

- [Arquitetura](docs/ARQUITETURA.md) · [API](docs/API.md) · [Design](DESIGN.md)
- [Operação](docs/OPERACAO.md) · [Recuperação do servidor](docs/RECUPERACAO_SERVIDOR.md)
- [BPA nos notebooks](bpa/README.md) · [App da diretoria](docs/DIRETORIA.md)
- [Versões](CHANGELOG.md) · [Pendências](docs/PENDENCIAS.md)

O sistema antigo em Streamlit está na tag `legado-streamlit`.

## Licença

Copyright (c) 2026 Fabio Gomes. Todos os direitos reservados. O código é público
para estudo, demonstração técnica e portfólio; uso comercial, institucional ou em
produção depende de autorização do autor. Ver [LICENSE](LICENSE).
