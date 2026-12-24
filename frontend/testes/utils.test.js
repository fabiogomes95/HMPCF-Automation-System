// Testes das validações e formatações.
import { describe, expect, it } from "vitest";
import { formatCPF, plural, validarCNS, validarCPF } from "../src/utils";

describe("documentos e textos", () => {
  it("confere o CPF pelos dígitos", () => {
    expect(validarCPF("11144477735")).toBe(true);
    expect(validarCPF("11144477700")).toBe(false);
    expect(validarCPF("11111111111")).toBe(false);
  });

  it("recusa cartão SUS que não fecha a conta", () => {
    expect(validarCNS("123456789012345")).toBe(false);
  });

  it("mostra o CPF com pontos e traço", () => {
    expect(formatCPF("11144477735")).toBe("111.444.777-35");
  });

  it("nunca escreve paciente(s)", () => {
    expect(plural(1, "entrada", "entradas")).toBe("1 entrada");
    expect(plural(2, "entrada", "entradas")).toBe("2 entradas");
    expect(plural(0, "entrada", "entradas")).toBe("0 entradas");
  });
});
