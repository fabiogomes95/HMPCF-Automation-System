// Versão destas telas e o histórico, embutidos na montagem (arquivos VERSAO e
// CHANGELOG.md da raiz): sempre batem com o que o computador está rodando.
import numero from "../../VERSAO?raw";
import historico from "../../CHANGELOG.md?raw";

export const VERSAO = numero.trim();

export const VERSOES = historico.split(/^## /m).slice(1).map((bloco) => {
  const [titulo, ...linhas] = bloco.split(/\r?\n/);
  const [numeroDaVersao, , data] = titulo.split(" ");
  const secoes = [];
  for (const l of linhas) {
    if (l.startsWith("### ")) secoes.push({ titulo: l.slice(4).trim(), itens: [] });
    else if (l.startsWith("- ") && secoes.length) secoes[secoes.length - 1].itens.push(l.slice(2));
  }
  return { numero: numeroDaVersao, data, secoes };
});
