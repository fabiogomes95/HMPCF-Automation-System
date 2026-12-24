// Versão destas telas e o histórico, embutidos na montagem (arquivos VERSAO e
// CHANGELOG.md da raiz): sempre batem com o que o computador está rodando.
import numero from "../../VERSAO?raw";
import historico from "../../CHANGELOG.md?raw";

export const VERSAO = numero.trim();

// Aceita "## 2.1.1 — 23/12/2026" e "## [2.1.1] - 2026-12-23". O bloco
// "Não publicado" fica de fora: quem usa só vê o que já saiu.
export function lerVersoes(texto) {
  return texto.split(/^## /m).slice(1).flatMap((bloco) => {
    const [titulo, ...linhas] = bloco.split(/\r?\n/);
    const achou = titulo.match(/^\[?(\d+\.\d+\.\d+)\]?(?:\s+[—-]\s+(\S+))?/);
    if (!achou) return [];
    const secoes = [];
    for (const l of linhas) {
      if (l.startsWith("### ")) secoes.push({ titulo: l.slice(4).trim(), itens: [] });
      else if (l.startsWith("- ") && secoes.length) secoes[secoes.length - 1].itens.push(l.slice(2));
    }
    const data = (achou[2] ?? "").replace(/^(\d{4})-(\d{2})-(\d{2})$/, "$3/$2/$1");
    return [{ numero: achou[1], data, secoes }];
  });
}

export const VERSOES = lerVersoes(historico);
