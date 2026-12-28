# Histórico de versões

O número no topo é o mesmo do arquivo `VERSAO`. Escrever para quem usa o
sistema, sem nome de arquivo. Estas notas aparecem na tela e no botão
Atualizar do BPA.

## 2.2.0 — 28/12/2026

### Novidades
- A TI é avisada no Telegram quando sai versão nova do BPA Magnético ou das tabelas da competência (BDSIA)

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

## 2.1.1 — 23/12/2026

### Correções
- BPA: a aba Nutrição fica junto de Digitação e Enfermeiros

## 2.1.0 — 23/12/2026

### Novidades
- BPA: aviso quando um dia já importado ficou com atendimento sem enviar
- Painel pode ser impresso e abre o resumo do mês
- Auditoria mostra de qual computador veio cada ação
- A TI é avisada quando o disco do servidor está enchendo ou falta memória

### Correções
- BPA: topo menor, para a digitação caber na tela do notebook
- Recepção pergunta se é outro paciente quando o nome muda depois de registrar
- Histórico: o que está no sistema vale mais que o que está na planilha
- Procedência diferente de Normal aparece em destaque
- BPA: lote com muitos pacientes não dá mais erro
- O número da versão foi para o rodapé

## 2.0.0 — 23/12/2026

### Novidades
- O sistema agora tem número de versão, com a lista do que mudou
- Botão Atualizar na aba BPA, avisando o que vai mudar
- Impressão do Histórico com o cabeçalho do hospital e em tabela
- Fora do hospital só entra o celular da diretoria, com CPF e SUS mascarados

### Correções
- Excluir no BPA Magnético não repete mais a folha e a sequência
- Recepção: digitar outro CPF ou SUS completo começa uma ficha nova
- Planilha: atendimento repetido vale só até 1 hora depois
