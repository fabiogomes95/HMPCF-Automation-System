// Testes da digitação do BPA: Enter rápido não pode gravar outro paciente.
import { expect, it, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

vi.mock("../src/services/bpaLocal", async (original) => ({
  ...(await original()),
  bpaLocal: {
    lotes: vi.fn(async () => []), buscar: vi.fn(), gravar: vi.fn(async () => ({ ok: true })),
    cabecalho: vi.fn(async () => ({ ok: true, arquivo: "05-09-2026.txt" })),
    lote: vi.fn(async () => ({ ok: true, blocos: [] })),
    situacaoDia: vi.fn(async () => ({ ok: true, digitados: 0, no_bpa: 0, faltando: 0 })),
  },
}));

import { bpaLocal } from "../src/services/bpaLocal";
import Digitacao from "../src/pages/bpa/Digitacao";

it("Enter antes de a lista atualizar não grava o paciente da busca anterior", async () => {
  sessionStorage.setItem("hmpcf_bpa_digitacao", JSON.stringify({ nome: "DR", cns: "1", data: "05/09/2026" }));
  bpaLocal.buscar.mockImplementation(async (termo) => [{ nome: `PACIENTE ${termo}`, cpf: "11144477735", sus: "", dtnasc: "" }]);
  render(<Digitacao profissionais={[]} migracoes={0} aoMigrar={() => {}} />);
  await waitFor(() => expect(bpaLocal.situacaoDia).toHaveBeenCalled());
  const busca = [...document.querySelectorAll("input")].find((i) => !i.disabled && /paciente|cpf|nome/i.test(i.placeholder + i.id));

  fireEvent.change(busca, { target: { value: "MARIA" } });
  await screen.findByText(/PACIENTE MARIA/);
  fireEvent.change(busca, { target: { value: "MARIA J" } });
  fireEvent.keyDown(busca, { key: "Enter" });
  expect(bpaLocal.gravar).not.toHaveBeenCalled();

  await screen.findByText(/PACIENTE MARIA J/);
  fireEvent.keyDown(busca, { key: "Enter" });
  await waitFor(() => expect(bpaLocal.gravar).toHaveBeenCalledWith("05-09-2026.txt", "11144477735", "PACIENTE MARIA J"));
});
