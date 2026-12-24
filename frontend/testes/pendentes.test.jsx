// Testes do aviso de atendimentos não enviados.
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";

vi.mock("../src/services/bpaLocal", () => ({ bpaLocal: { conferencia: vi.fn() } }));

import { bpaLocal } from "../src/services/bpaLocal";
import AvisoPendentes, { diasIncompletos, periodoAberto } from "../src/pages/bpa/AvisoPendentes";

const dia = (data, banco, faltam) => ({
  data, total_banco: banco, profissionais: [{ faltando_no_banco: Array(faltam).fill("x") }],
});

describe("atendimentos não enviados", () => {
  it("conta só os dias que já foram importados", () => {
    const dias = [dia("10/12/2026", 40, 2), dia("11/12/2026", 0, 30), dia("12/12/2026", 25, 0)];
    expect(diasIncompletos(dias)).toEqual([{ data: "10/12/2026", faltam: 2 }]);
  });

  it("no começo do mês olha também o mês anterior", () => {
    expect(periodoAberto(new Date(2027, 0, 5))).toEqual(["01/12/2026", "05/01/2027"]);
    expect(periodoAberto(new Date(2026, 11, 23))).toEqual(["01/12/2026", "23/12/2026"]);
  });

  it("mostra o aviso com o dia", async () => {
    bpaLocal.conferencia.mockResolvedValue({ sucesso: true, dias: [dia("10/12/2026", 40, 1)] });
    render(<AvisoPendentes aoAbrir={() => {}} />);
    expect(await screen.findByText("1 atendimento ainda não enviado")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toContain("10/12 (1)");
  });
});
