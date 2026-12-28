// Testes do aviso de versão nova do BPA e das tabelas.
import { afterEach, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import AvisoSiasus from "../src/pages/bpa/AvisoSiasus";

const item = (arquivo, rotulo) => ({ arquivo, rotulo, link: `https://exemplo/${arquivo}`, desde: "2027-01-08T10:00:00-03:00" });
const responde = (...itens) => vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => ({ itens }) }));

afterEach(() => { localStorage.clear(); vi.unstubAllGlobals(); });

it("some depois de Já atualizei e volta quando sai outra revisão", async () => {
  responde(item("BDSIA202612a.exe", "Tabelas BDSIA 12/2026 (revisão a)"));
  const { unmount } = render(<AvisoSiasus />);
  expect((await screen.findByText("baixar")).getAttribute("href")).toBe("https://exemplo/BDSIA202612a.exe");
  fireEvent.click(screen.getByText("Já atualizei"));
  expect(screen.queryByRole("status")).toBeNull();
  unmount();

  const de_novo = render(<AvisoSiasus />);
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
  await Promise.resolve();
  expect(screen.queryByRole("status")).toBeNull();
  de_novo.unmount();

  responde(item("BDSIA202612b.exe", "Tabelas BDSIA 12/2026 (revisão b)"));
  render(<AvisoSiasus />);
  expect((await screen.findByRole("status")).textContent).toContain("revisão b");
});

it("sem servidor não mostra nada", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  render(<AvisoSiasus />);
  await waitFor(() => expect(fetch).toHaveBeenCalled());
  expect(screen.queryByRole("status")).toBeNull();
});
