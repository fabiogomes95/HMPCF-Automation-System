// Testes da leitura do changelog nos dois formatos.
import { describe, expect, it } from "vitest";
import { VERSAO, VERSOES, lerVersoes } from "../src/versao";

const secoes = [{ titulo: "Corrigido", itens: ["Folha certa"] }];

describe("histórico de versões", () => {
  it("lê o formato antigo", () => {
    expect(lerVersoes("# H\n## 2.1.1 — 23/12/2026\n\n### Corrigido\n- Folha certa\n")).toEqual([
      { numero: "2.1.1", data: "23/12/2026", secoes },
    ]);
  });

  it("lê o formato novo, com a data do jeito brasileiro e sem o que não saiu", () => {
    const texto =
      "# H\n## [Não publicado]\n### Adicionado\n- Ainda não\n" +
      "## [2.2.0] - 2027-01-07\n### Corrigido\n- Folha certa\n\n[2.2.0]: https://exemplo.invalid\n";
    expect(lerVersoes(texto)).toEqual([{ numero: "2.2.0", data: "07/01/2027", secoes }]);
  });

  it("a versão do topo do histórico é a do sistema", () => {
    expect(VERSOES[0].numero).toBe(VERSAO);
    expect(VERSOES.every((v) => v.data && v.secoes.length)).toBe(true);
  });
});
