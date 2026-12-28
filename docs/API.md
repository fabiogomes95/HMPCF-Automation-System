# API

Prefixo `/api/v1`; documentação interativa só fora de produção
(`/docs`). Tudo exige sessão, menos `/health` e `/auth/login`; **TI** = só
perfil TI (403 para os outros).

| Grupo | Rotas |
|---|---|
| `auth` | `POST /auth/login` · `POST /auth/logout` · `GET /auth/me` · `POST /auth/change-password` |
| `pacientes` | `GET /pacientes` (`q`) · `GET /pacientes/busca` · `GET/PUT /pacientes/{id}` · `POST /pacientes` · `DELETE /pacientes/{id}` **TI** |
| `recepcao` | `GET /recepcao` · `/recentes` · `/pacientes/agrupado` · `/paciente/{id}` · `/planilha` · `/planilha/plantao` · `GET/PUT /planilha/ajustes` (ordem e hora da planilha) · `GET/PUT /recepcao/{id}` · `POST /recepcao` · `DELETE /recepcao/{id}/repetido` (duplicata real: até 15 min, ou até 1 h sem outro paciente no meio) · `POST /conferencia-planilha` (BPA › Migração) |
| `ti` | `GET/POST /ti/usuarios` · `PATCH /ti/usuarios/{id}` · `PATCH /ti/usuarios/{id}/senha` · `PATCH /ti/usuarios/{id}/ativo` · `DELETE /ti/atendimentos/{id}` · `GET /ti/painel` — **TI** |
| `entradas` | `GET /entradas?q=&fonte=ambos\|sistema\|planilhas` · `GET /entradas/planilhas` — todos os perfis do sistema · `GET/POST /entradas/planilhas/importacao` (reimportar) **TI** |
| `diretoria` | `GET /diretoria/painel?periodo=` (painel sem backup/BPA/qualidade) · `GET /diretoria/pacientes?q=` (registra consulta na auditoria) · `/diretoria/push/*` (avisos no celular) — diretoria e TI |
| `psicologia` | `GET /psicologia/pacientes?q=` · `/pacientes/{id}` · `GET/POST /psicologia/atendimentos` · `PUT/DELETE /psicologia/atendimentos/{id}` — psicologia e TI (a TI não edita nem exclui) |
| `auditoria` | `GET /auditoria` (`paciente_documento=` CPF/CNS: todos os acessos a esse paciente) **TI** |
| `sistema` | `POST /sistema/notebooks` (versão de cada notebook) faturamento · `GET /sistema/notebooks` **TI** · `GET /sistema/siasus` (versões novas do BPA e das tabelas) faturamento e TI · `POST /sistema/erros` (erro de tela) |
| infra | `GET /health` |

O BPA local (`localhost:8503/api/...`) tem a própria API, usada só pelas telas
do BPA — rotas em `bpa/bpa_local/api/rotas.py`.
