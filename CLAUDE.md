# CLAUDE.md

HMPCF: sistema do hospital **em produção, com dados reais de pacientes**.
O repositório é **público**: nada de senha, chave, IP ou dado de paciente.
Responder em português.

Ler antes de mexer: `README.pt-BR.md` (operação), `docs/ARQUITETURA.md`,
`docs/PENDENCIAS.md`, `docs/DIRETORIA.md`, `bpa/README.md`.
`docs/HISTORICO.md` só quando precisar.

## Peças

- `backend/`: FastAPI async, SQLAlchemy 2, PostgreSQL 16
- `frontend/`: React 18 + Vite
- `bpa/`: FastAPI local nos notebooks, com Firebird
- `scripts/servidor/`: Windows, serviços via nssm

## Fluxo de trabalho

`Dev (C:\HMPCF-Dev, ramo dev) -> testar -> janela -> main -> atualizar.ps1`

- **Ramo `dev`:** é onde se trabalha. Enviar `dev` ao GitHub serve de cópia de
  segurança (ninguém é atualizado por ele): pode sem pedir.
- **Ramo `main`:** é o que o servidor e os notebooks recebem. Só com ok:
  `git push origin dev:main`, depois o `atualizar.ps1` e o botão Atualizar.
- **Janela de atualização:** quinta-feira à tarde, a cada 15 dias, a partir de
  07/01/2027. Sem nada acumulado, não atualiza. Antes da janela só vai o que for
  crítico (sistema parado, dado errado ou perdido, segurança, faturamento
  travado) ou o que o Fabio pedir.
- O número em `VERSAO` e o bloco no `CHANGELOG.md` são feitos no envio ao
  `main`, juntando os `feat`/`fix` acumulados.

- Nada se edita na pasta de produção. O Dev tem banco `hmpcf_dev` (só dados
  inventados), porta 8002 (`-NaRede` para abrir na rede do hospital):
  `powershell -ExecutionPolicy Bypass -File scripts\dev\iniciar-dev.ps1`.
- Logins do Dev em `dados\logins-dev.txt`; recriar dados: `scripts\dev\popular_dev.py`.
- O `atualizar.ps1` não aplica migração: essa continua à mão, com backup.
- Os notebooks do faturamento atualizam pelo botão **Atualizar** da aba BPA
  (ver `bpa/README.md`), depois do servidor.

## Comandos

A pasta do sistema **no servidor é a própria produção**. Lá:

- `npm run build` publica as telas na hora (o backend serve `frontend/dist`).
- Só para conferir se compila: `npx vite build --outDir <pasta temporária>`.

Testes (dentro de `backend/` e de `bpa/`, cada um com o seu `.venv`):

```
.venv\Scripts\python -m pytest -q
```

- O backend usa o banco `hmpcf_test` e **apaga as tabelas dele** no fim.
- O nome do banco de teste vem da variável de ambiente `TEST_POSTGRES_DB`
  (a linha no `.env` não vale). Nunca apontar para `hmpcf`.
- Dependências de teste do backend: `requirements-dev.txt`.
- Telas: `npm test` dentro de `frontend/` (vitest, em `frontend/testes/`).

Build (em `frontend/`):

```
npm run build        # telas do sistema -> frontend/dist
npm run build:bpa    # modo offline do BPA -> bpa/ui (versionado)
```

Migração (em `backend/`):

```
.venv\Scripts\python -m alembic revision --autogenerate -m "o que mudou"
.venv\Scripts\python -m alembic upgrade head    # só com ok e backup feito
.venv\Scripts\python -m alembic check           # banco == modelos?
```

## Arquitetura

- Service lança exceção de domínio (`core/exceptions.py`), nunca `HTTPException`.
- Repository nunca faz commit: quem faz é o `get_db()`, no fim da requisição.
- Mudou modelo: Alembic, revisar o arquivo gerado, backup, upgrade. Nunca
  `ALTER TABLE` à mão.
- Horário do hospital: `America/Sao_Paulo`. Plantão: 07h00-18h59 e
  19h00-06h59 (o noturno pertence ao dia em que começou).
- Produção roda **dois processos** do backend no mesmo banco (8001 HTTP e
  8443 HTTPS). Estado em memória e tarefas de fundo não são compartilhados.

## Segurança e LGPD

- Toda rota nova exige login e perfil **no servidor** (`api/deps.py`).
  Esconder na tela não é segurança.
- `diretoria` e `psicologia` são áreas fechadas (`AREAS_FECHADAS`): é uma lista
  do que **podem**. A diretoria também lê (só GET) Planilha e Histórico.
- Consulta a paciente vai para a Auditoria conforme a regra do
  `docs/ARQUITETURA.md`.
- Pelo Tailscale só entra o login do celular da diretoria (tipo pessoa), com
  CPF/SUS mascarados. Rota que devolva dado de paciente à diretoria trata isso.
- **Nunca** proxy local na frente do backend (nginx, `tailscale serve`/`funnel`):
  quebra o auto-login por loopback e libera acesso sem senha.
- Nunca dado real de paciente em teste, log, print, commit ou doc.

## BPA

- CNS/SUS **nunca** vai no BPA-I. Paciente sem CPF sai com
  `prd_possui_cpf_cns = "s"`.
- Layout do BPA-I validado byte a byte: não mudar sem teste.
- Processo em lote nunca escreve nos lotes de digitação.
- Mudou tela do BPA (ou algo que ela importa: `components/`, `services/`,
  `tokens.css`, `utils.js`): rodar `npm run build:bpa` e commitar `bpa/ui`.

## Frontend e UI/Design

Vale para código novo e telas que forem mexidas. O que já existe fora do padrão
não se corrige sem pedido.

- **Base e tokens:** usar `tokens.css`, `estilos/padrao.css` e `components/ui`
  (`confirmar`, `avisar`, `EstadoVazio`, `CampoNumero`). Nunca usar `alert()`,
  `confirm()`, `prompt()` ou `<input type="file">` nativo sem estilização.
- **Paleta 60/30/10:** manter o azul-petróleo do tema como acento único em
  botões principais, checkboxes e foco (nunca deixar azul padrão do navegador).
- **Destaque por exceção:** estados normais (`Normal`, `✓ confere`, consultas
  de leitura) ficam em tom neutro discreto; reservar âmbar/vermelho apenas para
  exceções, alertas e pendências (`SAMU`, `UBS`, `Troca`, `Guarda`, `faltam X`).
- **Ações destrutivas:** `Excluir`, `Remover`, `Desativar` e `Sair` devem ter
  destaque vermelho sutil (ou hover vermelho) para diferenciar de ações neutras.
  Nunca permitir auto-desativação do usuário logado.
- **Dados e microcopy:**
  - `tabular-nums` em todas as datas, horários, CPFs, CNS e contadores.
  - Sempre formatar CPF (`000.000.000-00`) e CNS com máscara; evitar vazamento
    de dados em listas/resumos (mascarar quando aplicável).
  - Pluralização dinâmica obrigatória (`1 entrada` / `2 entradas`, nunca
    `paciente(s)` ou `1 lançamento(s)`).
  - Rótulos em formato de frase (`Normal`, `Troca`, `Guarda`), mantendo caixa
    alta apenas para siglas reais (`SAMU`, `UBS`, `CPF`, `SUS`).
  - Listas longas no mobile devem paginar (`Carregar mais`) em vez de gerar
    rolagem infinita.
- **Impressão e PDFs:**
  - Boletim A4: não alterar a impressão sem pedido.
  - Relatórios e planilhas: usar o cabeçalho institucional padrão (brasão, nome
    do hospital, título e período), rodapé único (`Gerado em...` + `Página X de
    Y`, sem duplicar data), `break-after: avoid` em títulos de plantão/seção,
    `break-inside: avoid` em linhas (`tr`) e `A4 landscape` para tabelas largas.

## Forma de trabalhar

- Commits em português, `tipo(escopo): texto` (feat, fix, chore). O texto de
  `feat` e `fix` em linguagem de quem usa.
- **Versão:** a cada envio ao `main` que muda o sistema, subir o número em `VERSAO` e
  escrever o bloco no `CHANGELOG.md` (último número: correção; do meio: função
  nova; primeiro: mudança grande).
  **Nunca** `Co-Authored-By`, "Generated with Claude Code" ou qualquer
  assinatura de IA.
- Rodar testes e build antes de commitar. Bug corrigido ganha teste.
- **Pedir ok antes de:** push, migração, reiniciar serviço, apagar dados ou
  mexer no servidor.
- Mudança pequena e focada, sem refatorar o que não foi pedido.
- Mudou comportamento: atualizar o doc correspondente e `docs/PENDENCIAS.md`.
