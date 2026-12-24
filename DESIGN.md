# Design do HMPCF

Ferramenta de trabalho do hospital: clara, densa e discreta, para quem digita o
dia todo num notebook. A fonte de verdade dos valores é `frontend/src/tokens.css`;
este arquivo diz como usá-los.

## Base

- Usar `tokens.css`, `estilos/padrao.css` (classes `.pg-*`) e `components/ui`
  (`confirmar`, `avisar`, `EstadoVazio`, `CampoNumero`, `CampoSenha`).
- Nunca `alert()`, `confirm()`, `prompt()` nem `<input type="file">` nativo sem
  estilo.
- Fonte do sistema (`--fonte`); `--fonte-mono` só em dado técnico.

## Cor (60/30/10)

- **60%:** `--cor-fundo` e `--cor-superficie`, no fundo das telas e nos cards.
- **30%:** `--cor-estrutura`, `--cor-borda` e `--cor-texto-2`, em menu, cabeçalho de
  tabela, bordas e rótulos.
- **10%:** `--cor-marca`, azul-petróleo, acento único: botão principal, item ativo,
  checkbox e foco. Nunca deixar o azul padrão do navegador.
- `--cor-texto-3` só sobre superfície branca: no fundo cinza o contraste não chega
  a AA.

## Destaque por exceção

- Estado normal (`Normal`, `✓ confere`, consultas de leitura) fica neutro.
- Âmbar e vermelho só para exceção, alerta e pendência (`SAMU`, `UBS`, `Troca`,
  `Guarda`, `faltam X`).
- `Excluir`, `Remover`, `Desativar` e `Sair` têm vermelho sutil, ou no hover.

## Dados e texto

- `tabular-nums` em datas, horários, CPF, CNS e contadores.
- CPF (`000.000.000-00`) e CNS sempre formatados.
- Plural de verdade (`1 entrada` / `2 entradas`), com `plural()` de `utils.js`.
- Rótulos em formato de frase; caixa alta só em sigla (`SAMU`, `UBS`, `CPF`, `SUS`).
- Lista longa no celular pagina com `Carregar mais`.

## Impressão e PDF

- Boletim A4: não alterar sem pedido.
- Relatórios e planilhas: cabeçalho institucional (brasão, nome do hospital, título
  e período) e rodapé único (`Gerado em...` e `Página X de Y`), sem duplicar data.
- `break-after: avoid` em título de plantão ou seção, `break-inside: avoid` em `tr`
  e `A4 landscape` para tabela larga.
