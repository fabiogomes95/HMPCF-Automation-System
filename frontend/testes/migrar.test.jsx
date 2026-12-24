// Testes do botão Migrar agora.
import { describe, expect, it, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

vi.mock("../src/services/bpaLocal", () => ({ bpaLocal: { migrarAgora: vi.fn(), status: vi.fn() } }));
vi.mock("../src/components/ui/Avisos", () => ({ avisar: vi.fn() }));

import { bpaLocal } from "../src/services/bpaLocal";
import { avisar } from "../src/components/ui/Avisos";
import MigrarAgora from "../src/pages/bpa/MigrarAgora";

describe("Migrar agora", () => {
  it("mostra o erro do BPA", async () => {
    bpaLocal.migrarAgora.mockResolvedValue({ ok: false, erro: "Sem Firebird" });
    render(<MigrarAgora aoTerminar={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Migrar agora" }));
    await waitFor(() => expect(avisar).toHaveBeenCalledWith("Sem Firebird", "erro"));
  });

  it("fica desligado enquanto a migração da abertura está rodando", () => {
    render(<MigrarAgora ocupado aoTerminar={() => {}} />);
    expect(screen.getByRole("button").disabled).toBe(true);
  });
});
