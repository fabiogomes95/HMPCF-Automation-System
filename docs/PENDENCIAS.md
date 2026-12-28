# Pendências — backlog técnico

Lista viva de melhorias identificadas na auditoria de 04/09/2026 (ver
`docs/HISTORICO.md`). Diferente de `docs/historico/PENDENCIAS_2026-07-03.md`
(um retrato de uma data específica), este arquivo é atualizado conforme
os itens vão sendo feitos ou entrando na lista.

---

## Feito

| # | Item | Onde |
|---|------|------|
| 1 | Autenticação na recepção (login por papel, sessão em cookie) | `backend/app/services/auth_service.py` |
| 2 | Log de auditoria (quem criou/editou/apagou o quê) | `backend/app/services/auditoria_service.py` |
| 3 | Testes do layout DATASUS + rollover de folha/sequência do BPA | `bpa/tests/test_bpa_gerador.py` |
| 4 | Backup criptografado com cópia fora da máquina — Google Drive desde 23/09/2026 (estava parado desde 17/06), com log por execução; restauração testada | `scripts/servidor/copiar_backup_nuvem.ps1`, `backup_postgres.bat` |
| 5 | CI no GitHub Actions (roda os testes automaticamente a cada push) | `.github/workflows/ci.yml` |
| 6 | Login automático no acesso local (terminal fixo da recepção não vê tela de login; acesso remoto continua exigindo) | `backend/app/api/deps.py`, `AUTO_LOGIN_LOCAL`/`AUTO_LOGIN_USERNAME` no `.env` |
| 7 | Nova aba "Planilha" — relatório mensal estilo planilha manual, separado por plantão diurno/noturno (07h-18h59 / 19h-06h59), com filtro de mês/turno/dia | `frontend/src/pages/PlanilhaAtendimentos.jsx`, `GET /api/v1/recepcao/planilha` |
| 8 | Botão "Imprimir" registra o atendimento sozinho se a recepção esquecer de clicar "Registrar Atendimento" antes | `frontend/src/pages/Recepcao.jsx` (`handleImprimir`) |
| 9 | Paciente sem CPF/CNS — os dois viram opcionais pra salvar; `sem_documento` é marcado sozinho no banco quando falta CPF (usado futuramente na exportação BPA/Firebird) | `backend/app/services/paciente_service.py`, coluna `pacientes.sem_documento` |
| 13 | Copiar linha da Planilha pro clipboard — botão por linha, cola direto nas colunas do Excel; aba também passou a abrir já filtrada no plantão vigente (evita travar a página com ~6mil atendimentos/mês) | `frontend/src/pages/PlanilhaAtendimentos.jsx` |
| 15 | Remoção de atendimento REPETIDO pela própria recepção — o servidor só aceita duplicata real (mesmo paciente, mesmo plantão, até 15 min) e mantém o registro mais novo; tudo na auditoria | `RecepcaoService.remover_repetido`, `DELETE /recepcao/{id}/repetido` |
| 16 | Bloqueio de login por tentativas erradas é por computador (IP), não por conta — por conta travava o terminal fixo (auto-login usa a mesma conta) | `backend/app/services/auth_service.py` |
| 17 | Postgres fechado pra rede: `postgres` só local; pela rede só o usuário `bpa_leitura` (SELECT em `pacientes` e `recepcao_atendimentos`, tudo que o BPA lê). Senha antiga removida do histórico do git | `pg_hba.conf` do servidor, `docs/RECUPERACAO_SERVIDOR.md` |
| 18 | Fuso do Postgres `America/Sao_Paulo` (era `America/Cayenne` — mesmo horário hoje, mas erraria se voltar o horário de verão) | `postgresql.auto.conf` do servidor |
| 19 | Log do backend troca de arquivo a cada 10 MB (nssm); arquivos com mais de 90 dias são apagados pelo backup diário | serviço `HMPCF-Backend-Svc`, `backup_postgres.bat` |
| 20 | Auditoria também registra gestão de usuários (criar, redefinir senha, ativar/desativar, trocar a própria senha) — nunca a senha em si | `endpoints/ti.py`, `endpoints/auth.py` |
| 14 | Lançadores redundantes resolvidos: produção sobe só pelo serviço `HMPCF-Backend-Svc` (nssm); `INICIAR.bat`, `ABRIR_HMPCF.bat`, `iniciar_sistema.vbs`, watchdog e as tarefas `HMPCF-Backend`/`Watchdog`/`Dashboard` (já desativadas) foram para `legado/lancadores_antigos/` (23/09/2026) | `scripts/servidor/`, `legado/` |
| 21 | Organização das pastas: `scripts/servidor/` (só o que roda no servidor), `bpa/ferramentas/`, `legado/scripts_uso_unico/`; README em português vira a documentação única | `README.pt-BR.md` |
| 22 | Perfil faturamento + BPA etapa 1 (instalador, liga com o Windows, só aceita o sistema do hospital) | `frontend/src/App.jsx`, `bpa/instalar.ps1` |
| 23 | BPA em FastAPI (mesmo padrão do backend, paridade byte a byte com o antigo) + aba BPA no sistema (Digitação, Enfermeiros, Migração, Conferência com reenviar, Prontuário) + migração automática do dia | `bpa/bpa_local/`, `frontend/src/pages/bpa/` |
| 24 | Paciente sem documento no BPA (sem CPF/SUS, `prd_possui_cpf_cns = s`); SUS nunca vai no BPA-I; backup dos lotes de digitação no servidor; situação do dia na Digitação | `bpa/bpa_gerador.py`, `bpa/bpa_local/services/backup_lotes.py` |
| 10 | BPA refeito em camadas (FastAPI, mesmo padrão do backend) — o `bpa/app.py` Flask foi pro legado depois de validado nos notebooks (24/09/2026) | `bpa/bpa_local/`, `legado/bpa_antigo/` |
| 11 | Alembic: versão `0001` = esquema de produção (banco só marcado); modelos alinhados com a produção | `backend/migrations/` |
| 12 | Paciente sem documento lido e validado no BPA (vai por ID do cadastro, `s` no BPA-I) | `bpa/bpa_gerador.py` |
| 25 | Aba **Nutrição do mês**: lê a planilha por bloco (linha em branco separa os dias), acha a nutricionista pelo 1º nome, corrige CPF por nome+nascimento e gera um BPA-I único do mês | `bpa/nutricao.py`, `bpa/bpa_local/services/nutricao.py` |
| 26 | Backup pelo serviço `HMPCF-Backup-Svc` (o Agendador de Tarefas do servidor parou de executar); cópia na nuvem pela pasta `C:\HMPCF\backups_nuvem` sincronizada pelo Google Drive; faixa de saúde do backup no Painel | `scripts/servidor/agendador_backup.py`, `backend/app/services/backup_status.py` |
| 27 | Faturamento abre direto na aba BPA; instalador do BPA cria o atalho "HMPCF - BPA" e fixa a pasta dos lotes (`C:\BPA\bpa_lotes`) | `frontend/src/App.jsx`, `bpa/instalar.ps1` |
| 28 | Limpeza: BPA Flask, "completar CPF", fechamento do mês, conferência semanal, ferramentas de montagem do BPA e guias antigos → `legado/` e `docs/historico/`; dumps `.sql` sem criptografia e bancos/senhas antigos apagados do servidor | `legado/`, `docs/historico/` |
| 30 | Pasta `dashboard` apagada de todos os PCs; o BPA não lê mais o `dashboard\.env` | `bpa/bpa_local/config.py`, `bpa/instalar.ps1` |
| 31 | Senha de criptografia do backup guardada fora do servidor; `C:\HMPCF\backups_nuvem` sincronizada no Google Drive (24/09/2026) | `docs/RECUPERACAO_SERVIDOR.md` |
| 32 | Firewall do servidor só com o necessário: 8001 (sistema) e 5432 (BPA); WinRM (5985) e a regra do Streamlit (8502) fechados | firewall do Windows |
| 33 | Aba **Entradas** (faturamento/TI): dias e quantidade de entradas do paciente no sistema e nas planilhas manuais desde ago/2021 (311 mil entradas, tabela `atendimentos_planilha`, Alembic `0002`) | `backend/app/services/entradas_service.py`, `backend/scripts/importar_planilhas_recepcao.py` |
| 35 | App da diretoria v2: média do mesmo dia da semana, mesmo mês do ano anterior (com planilhas), de fora de Extremoz, resumo do mês em PDF, sessão de 30 dias, aviso de sem conexão, puxar pra atualizar, gesto de voltar, notificações (Web Push) e HTTPS pelo Tailscale (18/12/2026) | `backend/app/services/diretoria_service.py`, `backend/app/services/push_service.py`, `scripts/servidor/instalar_https_tailscale.ps1`, `docs/DIRETORIA.md` |
| 34 | Perfil **diretoria** + app mobile (Hoje, Pacientes, Volume): só consulta, só as rotas `/auth` e `/diretoria`, CPF/SUS mascarados, busca registrada na auditoria; acesso de fora pelo Tailscale (15/12/2026) | `backend/app/services/diretoria_service.py`, `frontend/src/pages/diretoria/`, `docs/DIRETORIA.md` |
| 29 | Guia de recuperação do servidor (montar tudo do zero a partir do backup) | `docs/RECUPERACAO_SERVIDOR.md` |
| 36 | O commit passa a acontecer antes da resposta: se a gravação no banco falhar, a tela mostra erro em vez de "salvo" (22/12/2026) | `backend/app/api/deps.py`, `backend/tests/test_commit_antes_da_resposta.py` |
| 37 | A busca do Histórico (computador) passa a ficar na Auditoria, como a do celular da diretoria (22/12/2026) | `backend/app/services/entradas_service.py`, `backend/tests/test_historico_auditoria.py` |
| 38 | Pelo Tailscale só entra o login do celular da diretoria; de fora, Planilha e Histórico com CPF/SUS mascarados (22/12/2026) | `backend/app/core/rede.py`, `backend/app/api/deps.py`, `backend/tests/test_acesso_tailscale.py` |
| 39 | "Repetido" em linhas seguidas passa a valer só até 1 hora (antes não tinha limite e podia apagar um retorno real) (22/12/2026) | `backend/app/services/recepcao_service.py`, `backend/tests/test_recepcao_service.py` |
| 40 | Sessão da TI cai em 12 horas, mesmo com "manter conectado" (22/12/2026) | `backend/app/services/auth_service.py` |
| 41 | Psicologia: busca e lista do mês na Auditoria; TI não vê a observação (22/12/2026) | `backend/app/services/psicologia_service.py` |
| 42 | `atualizar.ps1` reinicia e confere também o `HMPCF-Backend-TLS` (antes ficava com o código antigo) (22/12/2026) | `scripts/servidor/atualizar.ps1` |
| 43 | Perfil desconhecido não acessa nada; mudar o tipo do login derruba as sessões dele (22/12/2026) | `backend/app/api/deps.py`, `endpoints/ti.py` |
| 44 | Busca por CPF/SUS nas listas vai para a Auditoria; o filtro por paciente inclui a Psicologia | `services/auditoria_service.py`, `endpoints/auditoria.py` |
| 45 | Psicologia: só ela edita/exclui; lista por nome resumida; data e hora do momento do atendimento | `services/psicologia_service.py`, `pages/psicologia/` |
| 46 | Recepção e faturamento só mudam data ou paciente até 48 h depois | `services/recepcao_service.py` |
| 47 | Um aviso de movimento por dia (antes um por processo); trava nos ajustes da Planilha e na reimportação | `services/push_service.py`, `services/planilha_ajustes_service.py` |
| 48 | Backup não deixa `.sql` aberto no disco quando falha; guia de recuperação corrigido | `scripts/servidor/backup_postgres.bat`, `docs/RECUPERACAO_SERVIDOR.md` |
| 49 | `decrypt_backup.ps1` gastava vários GB de memória num backup de 100 MB; agora abre em segundos (22/12/2026) | `scripts/servidor/decrypt_backup.ps1` |
| 50 | O monitor vigia o HTTPS do celular e avisa antes de o certificado vencer (22/12/2026) | `scripts/servidor/monitor.py` |
| 51 | BPA local só atende por localhost/127.0.0.1 e só abre `.txt` da pasta de lotes (22/12/2026) | `bpa/bpa_local/main.py`, `bpa/bpa_gerador.py` |
| 52 | Endereço do botão Família some ao sair ou fechar o navegador (22/12/2026) | `frontend/src/pages/Recepcao.jsx` |
| 53 | Backup feito antes das 23h não cancela mais o da noite (23/12/2026) | `scripts/servidor/agendador_backup.py` |
| 54 | Recepção: outro CPF/SUS completo digitado depois de registrar começa uma ficha nova (23/12/2026) | `frontend/src/pages/Recepcao.jsx` |
| 55 | BPA: exclusão no BPA Magnético não faz repetir folha/sequência (23/12/2026) | `bpa/bpa_gerador.py`, `bpa/bpa_local/services/nutricao.py` |
| 56 | Impressão do Histórico no padrão: cabeçalho, rodapé, tabela e destaque por exceção (23/12/2026) | `frontend/src/pages/Historico.jsx` |

| 57 | Monitor avisa disco quase cheio e memória baixa; atualizar.ps1 reinicia o monitor quando ele muda (23/12/2026) | `scripts/servidor/monitor.py` |

| 58 | Registro de erros do sistema e das telas (`C:/HMPCF/logs/erros-AAAA-MM.log`) e computador de origem na Auditoria (23/12/2026, migração 0006) | `backend/app/core/erros.py` |

| 59 | Recepção pergunta se é outro paciente quando o nome muda depois de registrar; "Migrar agora" na barra do BPA; aviso de atendimentos não enviados; Painel imprime e abre o resumo do mês; procedência em destaque; lote grande no BPA (23/12/2026) | `frontend/src/pages`, `bpa/bpa_gerador.py` |

## Pendente

### Janela de 07/01/2027: versão 2.2.0

O que está no `dev`: o IP do servidor saiu do código (o atalho e o BPA usam o
`POSTGRES_HOST` do `bpa\.env`), as telas leem os dois formatos do histórico, e a
documentação e os comentários foram padronizados. Da auditoria de 24/12/2026 entraram
as correções das notas abaixo. Também entra o aviso de versão nova do BPA e das tabelas. Não tem migração do banco; a única biblioteca que muda é o
`axios` das telas (1.23.0).

Notas para o `CHANGELOG.md`, no formato antigo:

```
## 2.2.0 — 07/01/2027

### Novidades
- BPA: aviso quando sai versão nova do BPA Magnético ou das tabelas da competência (BDSIA)
- A TI recebe o mesmo aviso no Telegram

### Correções
- Recepção: digitar o cartão SUS não cancela mais a busca do CPF, e o paciente anterior não volta depois de Limpar
- Recepção: data de nascimento que não existe e hora incompleta são recusadas antes de gravar
- Salvar um cadastro com CPF de outra pessoa ou texto longo demais mostra o motivo
- Trocar de mês, de período ou de paciente rápido não mostra mais os dados da escolha anterior
- BPA: Enter rápido na busca não grava mais o paciente da lista anterior
- BPA: o lote do dia não se perde se a energia cair, e aceita arquivo salvo no Bloco de Notas
- BPA: data que não existe é recusada na Digitação
- BPA: a migração avisa quando para no meio e aceita nome com caractere especial
- BPA: dois cliques em Reenviar faltantes não lançam em dobro
- BPA: se o endereço do servidor mudar, basta trocar no arquivo de configuração do notebook
- Backup das 23h tenta de novo quando falha
```

**Antes de enviar ao `main`**

1. Em **cada** notebook, abrir o `bpa\.env` e conferir se `POSTGRES_HOST` tem o IP atual
   do servidor. Se existir a linha `BPA_ORIGENS_PERMITIDAS`, conferir também.
2. No Dev: subir o número (`VERSAO`, `frontend/package.json` e `package-lock.json`),
   colar as notas, rodar os testes e `npm run build:bpa`, commitar e enviar o `dev`.
3. Esperar o CI ficar verde. Ver no Painel se o backup da noite saiu.

**Na janela** (faturamento avisado e sem migração do BPA rodando)

1. `git push origin dev:main` e a tag `v2.2.0`.
2. No servidor, rodar o `atualizar.ps1` e esperar `[OK] Atualizado`. As outras
   mensagens estão no `RECUPERACAO_SERVIDOR.md`.
3. Abrir a Recepção e o Painel e ver `2.2.0` no rodapé.
4. Em **um** notebook, clicar em Atualizar. O instalador roda uma vez e reinicia o BPA.
   Fechar o navegador, abrir pelo atalho **HMPCF - BPA** e ver "BPA ligado" na aba BPA.
   O `abrir_bpa.vbs` só foi conferido por leitura, então este é o teste de verdade.
5. Reiniciar o serviço `HMPCF-Backup-Svc` no servidor, para valer a nova tentativa do
   backup (o `atualizar.ps1` não reinicia esse serviço).
6. Em até 5 minutos deve chegar no grupo do Telegram a mensagem "vigiando as versões do
   BPA". Se não chegar, reiniciar o `HMPCF-Monitor-Svc` e conferir se o servidor abre
   `api.github.com`.
7. Abrir a Digitação e a Conferência. Só depois, atualizar os outros notebooks.
8. Na tela Notebooks do BPA, conferir se todos estão na 2.2.0. Aí a troca do formato do
   `CHANGELOG.md`, abaixo, fica liberada para a janela seguinte.

**Se o notebook de teste falhar**

- O atalho abriu `127.0.0.1:8503`: falta o `POSTGRES_HOST` no `bpa\.env`. Preencher e
  abrir de novo.
- "Origem não autorizada": o `POSTGRES_HOST` não é o endereço aberto no navegador, ou
  `BPA_ORIGENS_PERMITIDAS` está com o endereço antigo. Corrigir e rodar o `instalar.ps1`.
- Outro erro: voltar **só esse notebook** e não atualizar os demais. Não mexe em `.env`,
  lotes nem Firebird:

  ```powershell
  cd C:\HMPCF-Automation-System
  git reset --hard v2.1.1
  powershell -ExecutionPolicy Bypass -File bpa\instalar.ps1
  ```

### Reiniciar o servidor numa janela calma

O Agendador de Tarefas do Windows travou (24/09/2026). Nada do sistema depende
mais dele, mas o próprio Windows usa (atualizações, manutenção). Um reinício
resolve.

### Passar o `CHANGELOG.md` para o formato padrão

O sistema e o BPA já leem os dois formatos. Falta trocar o arquivo, e só depois
que **todos** os notebooks estiverem com essa versão (tela Notebooks do BPA):
antes disso, o botão Atualizar do notebook antigo não mostra a lista do que mudou.
O formato está no `CLAUDE.md`, em "Forma de trabalhar". Depois de trocar, rodar
`npm run build:bpa`.

### Testar uma restauração a cada 2–3 meses

Seguir `docs/RECUPERACAO_SERVIDOR.md` passo 3 num banco de teste
(`hmpcf_restauracao`), conferir contagens e apagar. Última: 22/12/2026
(restaurou sem erro em 9 s; contagens conferidas).

### Testes das telas: ampliar

Há testes da Recepção, do botão Migrar agora e das funções de documento
(`frontend/testes/`, `npm test`, também no CI). Faltam as demais telas.

---

## Como usar este arquivo

Quando um item da lista "Pendente" for feito, mover pra "Feito" com a data e
o arquivo principal.
