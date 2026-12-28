# Operação

O dia a dia do sistema no servidor e nos notebooks do faturamento. Servidor novo
ou pane: [`RECUPERACAO_SERVIDOR.md`](RECUPERACAO_SERVIDOR.md).

`IP-DO-SERVIDOR` é o endereço do servidor na rede do hospital. Ele não fica
escrito aqui porque o repositório é público.

## Servidor

| O quê | Como |
|---|---|
| Sistema (porta 8001) | serviço `HMPCF-Backend-Svc` — liga com o Windows e religa se cair |
| HTTPS pelo Tailscale (porta 8443) | serviço `HMPCF-Backend-TLS` — o mesmo sistema com certificado do Tailscale, pro app da diretoria no celular; renovação automática a cada 4 semanas ([`DIRETORIA.md`](DIRETORIA.md)) |
| Banco | serviço `postgresql-x64-16` |
| Backup | serviço `HMPCF-Backup-Svc`: todo dia às 23:00 (ou na hora, criando `C:\HMPCF\backups\RODAR_AGORA`) → `pg_dump` → criptografia AES → `C:\HMPCF\backups` (30 dias) + `C:\HMPCF\backups_nuvem`, que o Google Drive sincroniza |
| Avisos no Telegram | serviço `HMPCF-Monitor-Svc`: confere a cada 5 minutos sistema, banco, backup e máquina; avisa quando algo cai e quando volta, e manda um resumo às 07:30 |
| Versão nova do BPA | o monitor olha de hora em hora o espelho [RenatoKR/SIASUS](https://github.com/RenatoKR/SIASUS) (que copia o DATASUS uma vez por dia) e avisa no Telegram e na aba BPA quando sai o programa `BPAMAG` ou a tabela `BDSIA` das duas competências mais novas. Nada é baixado nem instalado sozinho; **Já atualizei** some com o aviso só naquele notebook |
| Conferir o backup | faixa no topo da aba **Painel** (vermelha se atrasar ou não chegar na nuvem) |

Acesso: `http://IP-DO-SERVIDOR:8001`. O terminal da recepção entra sozinho
(auto-login local); os outros PCs usam login e senha.

**Atualizar o servidor** (PowerShell como administrador):

```powershell
powershell -ExecutionPolicy Bypass -File C:\HMPCF-Automation-System\scripts\servidor\atualizar.ps1
```

Se algo der errado, ele volta sozinho para a versão anterior. Mudança no banco
ele não aplica: é à mão, com backup antes. Mensagens e o que fazer em cada uma:
[`RECUPERACAO_SERVIDOR.md`](RECUPERACAO_SERVIDOR.md).

> Reiniciar o backend às vezes trava em *StopPending* (nssm). Nesse caso:
> finalizar o processo do nssm do serviço e `Start-Service HMPCF-Backend-Svc`.

## Notebooks do BPA

Atualizar: botão **Atualizar**, na barra de estado da aba BPA. Instalar, ou
atualizar um notebook que ainda não tem o botão:

```powershell
cd C:\HMPCF-Automation-System
git pull
powershell -ExecutionPolicy Bypass -File bpa\instalar.ps1
```

Instala/atualiza o BPA, confere o `bpa\.env`, liga com o Windows e cria o
atalho **HMPCF - BPA**. Detalhes: [`bpa/README.md`](../bpa/README.md).

- Lotes de digitação: `C:\BPA\bpa_lotes\DD-MM-AAAA.txt` (cópia no servidor;
  restaurar: `bpa\ferramentas\restaurar_lotes.py`).
- Arquivos pra importar no BPA Magnético: `BPA_MEDICOS_<data>.txt`,
  `BPA_ENFERMEIROS_<data>.txt`, `BPA_NUTRICAO_<AAAAMM>.txt`.
- O **SUS/CNS nunca vai no BPA-I**; paciente sem CPF vai como *sem documento*.

## Planilhas manuais (aba Histórico)

As planilhas da recepção de antes do sistema (ago/2021 em diante) ficam em
`C:\HMPCF\planilhas_manuais\` no servidor — **fora do repositório** (têm dados
de pacientes; `*.xlsx` está no `.gitignore`). Chegou planilha nova ou corrigida:
copie pra essa pasta e rode, na pasta `backend`:

```
.venv\Scripts\python scripts\importar_planilhas_recepcao.py            # recarrega tudo
.venv\Scripts\python scripts\importar_planilhas_recepcao.py --simular  # só confere a leitura
```

Regras de leitura (dia pelas linhas de plantão, CPF em qualquer coluna, erros de
digitação, cópias): `backend/app/importacao/planilhas_recepcao.py`.

## Configuração

Segredos só em `.env` (fora do git). Modelos: `backend/.env.example` e
`bpa/.env.example`.

| Arquivo | Principais variáveis |
|---|---|
| `backend/.env` | `POSTGRES_*`, `ENVIRONMENT=production` (esconde `/docs`), `AUTO_LOGIN_LOCAL` (só no terminal da recepção), `BACKUP_DIR` (opcional; padrão `C:/HMPCF/backups`) |
| `bpa/.env` | `FIREBIRD_*`, `POSTGRES_*` (usuário `bpa_leitura`), `BPA_LOTES_DIR=C:\BPA\bpa_lotes`, `BPA_SAIDA_DIR` |
| `scripts/servidor/.backup_passphrase` | senha de criptografia do backup — **guardar também fora do servidor** |

## Banco de dados

PostgreSQL 16, banco `hmpcf`, fuso `America/Sao_Paulo`. O esquema é versionado
com **Alembic** (`backend/migrations/`; a versão `0001` é o esquema de
produção de 24/09/2026). Na pasta `backend`:

```
.venv\Scripts\python -m alembic revision --autogenerate -m "o que mudou"   # depois de mudar um modelo
.venv\Scripts\python -m alembic upgrade head                              # aplica (faça backup antes)
.venv\Scripts\python -m alembic check                                     # banco == modelos?
```

## Segurança

- Rede local do hospital, não exposto à internet. De fora, só pelo Tailscale
  (VPN), só os aparelhos autorizados e só o login do celular da diretoria — ver [`DIRETORIA.md`](DIRETORIA.md).
- Sessão por cookie httpOnly e perfis; ações de TI barradas no servidor; toda
  escrita vai pra auditoria.
- O terminal da recepção entra sozinho só porque o pedido nasce nele mesmo
  (loopback). Por isso **nunca** um proxy local na frente do backend (nginx,
  `tailscale serve`/`funnel`): o pedido de fora pareceria local e entraria sem senha.
- PostgreSQL: `postgres` só local; pela rede só `bpa_leitura` (leitura +
  gravar a cópia dos lotes).
- O BPA local só aceita chamadas do sistema do hospital (origem conferida).
- Backups criptografados (AES) antes de sair da máquina.
- CPF/CNS nunca vão pro git (lotes e planilhas ficam fora do repositório, que
  é público).
