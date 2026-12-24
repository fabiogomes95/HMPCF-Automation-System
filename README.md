# HMPCF Automation System

English · [Português](README.pt-BR.md)

System for Hospital Municipal Pres. Café Filho (Extremoz, Brazil): digital
reception, management dashboard and billing to SUS, the public health system
(BPA files). It replaces intake forms and spreadsheets filled in by hand. In
production.

![Management dashboard with visits per day and per hour](docs/img/painel.webp)

![Reception screen with the A4 intake form](docs/img/recepcao.webp)

The screenshots use made-up data. The interface and the linked docs are in
Portuguese.

## What it does

- **Reception:** patient registration and A4 intake form; printing also records the visit.
- **Sheet:** the month's visits by shift, with duplicates flagged.
- **History:** a patient's visits in the system and in the manual spreadsheets since 2021.
- **Dashboard:** visits by day, shift and hour, plus backup health.
- **Director:** read-only mobile app, with masked document numbers.
- **Psychology:** a record of who was seen and when, in a restricted area.
- **BPA:** entry for doctors and nurses, nutrition and reconciliation, producing
  the BPA-I file for the official BPA Magnético app.
- **IT:** visit corrections, audit log and users.

Each role (`recepcao`, `faturamento`, `ti`, `diretoria`, `psicologia`) only
reaches its own screens, and the server enforces it.

## Technical decisions

- BPA runs on each billing laptop, next to BPA Magnético's Firebird database, and
  keeps working without the network.
- The BPA-I layout (DATASUS) is validated byte by byte in the tests.
- Every write and every look at a patient's record goes to the audit log (LGPD,
  Brazil's data protection law).
- Over the network, the database only accepts a read-only user, which can also
  store the copy of the BPA batches.
- The daily backup is encrypted and copied off the server.
- The update script rolls back to the previous version if anything fails.

## Run locally

You need Python 3.12+, Node.js 20 and PostgreSQL 16. The commands are for
PowerShell, because the system runs on Windows.

1. Create the `hmpcf_dev` database and copy `backend\.env.example` to
   `backend\.env`. In it, fill in `POSTGRES_PASSWORD` and set `POSTGRES_DB=hmpcf_dev`.
2. Install, create the tables and generate made-up data:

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

3. Start the system at `http://127.0.0.1:8002`:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\dev\iniciar-dev.ps1
   ```

The logins are in `dados\logins-dev.txt`. To work on the screens with hot
reload, also run `npm run dev` in `frontend\` (port 5174).

## Tests

```powershell
cd backend;  .venv\Scripts\python -m pytest -q   # uses the hmpcf_test database and drops its tables
cd bpa;      .venv\Scripts\python -m pytest -q   # simulated Firebird; its own .venv
cd frontend; npm test
```

They run on GitHub Actions on every push to `main` and `dev`.

## Stack

- **Backend:** Python, FastAPI, SQLAlchemy 2 (async), Alembic, PostgreSQL 16
- **Screens:** React 18, Vite 5
- **Local BPA:** FastAPI, Firebird
- **Production:** Windows, with services managed by nssm

## Documentation

- [Architecture](docs/ARQUITETURA.md) · [API](docs/API.md) · [Design](DESIGN.md)
- [Operations](docs/OPERACAO.md) · [Server recovery](docs/RECUPERACAO_SERVIDOR.md)
- [BPA on the laptops](bpa/README.md) · [Director app](docs/DIRETORIA.md)
- [Versions](CHANGELOG.md) · [Backlog](docs/PENDENCIAS.md)

The old Streamlit system is under the `legado-streamlit` tag.

## License

Copyright (c) 2026 Fabio Gomes. All rights reserved. The code is public for study,
technical demonstration and portfolio purposes; commercial, institutional or
production use requires the author's permission. See [LICENSE](LICENSE).
