// Testes da tela da recepção, com o servidor simulado.
import { describe, expect, it, vi, beforeEach } from "vitest";
import { act, render, screen, fireEvent, waitFor } from "@testing-library/react";

vi.mock("../src/services/api", () => ({
  buscarPaciente: vi.fn(),
  criarPaciente: vi.fn(),
  atualizarPaciente: vi.fn(),
  criarAtendimento: vi.fn(),
  atualizarAtendimento: vi.fn(),
}));

import * as api from "../src/services/api";
import Recepcao, { outroPaciente } from "../src/pages/Recepcao";
import { ConfirmacaoHost } from "../src/components/ui/Confirmar";

const campo = (nome) => document.querySelector(`input[name="${nome}"]`);
const digitar = (el, value) => fireEvent.change(el, { target: { value } });
const sairDoCampo = (el) => fireEvent.blur(el);
const botao = () => document.querySelector(".btn-atendimento");

async function registrarPaciente(nome) {
  render(<><Recepcao /><ConfirmacaoHost /></>);
  digitar(campo("nome"), nome);
  digitar(screen.getAllByPlaceholderText("DD/MM/AAAA")[0], "01/01/1990");
  fireEvent.click(document.querySelector('input[name="bol-sexo"][value="M"]'));
  fireEvent.click(botao());
  await waitFor(() => expect(botao().textContent).toContain("Registrado"));
}

beforeEach(() => {
  vi.clearAllMocks();
  api.criarPaciente.mockResolvedValue({ data: { id: 1 } });
  api.criarAtendimento.mockResolvedValue({ data: { id: 10 } });
  api.buscarPaciente.mockRejectedValue({ response: { status: 404 } });
});

describe("Recepção depois de registrar", () => {
  it("pergunta quando outro nome é escrito por cima e começa a ficha nova", async () => {
    await registrarPaciente("PESSOA TESTE");
    digitar(campo("nome"), "OUTRA PACIENTE");
    sairDoCampo(campo("nome"));
    fireEvent.click(await screen.findByText("Começar ficha nova"));
    await waitFor(() => expect(botao().textContent).toBe("Registrar Atendimento"));
    expect(campo("nome").value).toBe("OUTRA PACIENTE");
    expect(screen.getAllByPlaceholderText("DD/MM/AAAA")[0].value).toBe("");
  });

  it("não pergunta quando só completa o sobrenome", async () => {
    await registrarPaciente("PESSOA TESTE");
    digitar(campo("nome"), "PESSOA TESTE DA SILVA");
    sairDoCampo(campo("nome"));
    expect(screen.queryByText("Começar ficha nova")).toBeNull();
  });

  it("limpa quando outro CPF completo é digitado, não quando apagam um número", async () => {
    await registrarPaciente("PESSOA TESTE");
    const cpf = () => screen.getAllByPlaceholderText("000.000.000-00")[0];
    digitar(cpf(), "1114447773");
    expect(campo("nome").value).toBe("PESSOA TESTE");
    digitar(cpf(), "11144477735");
    await waitFor(() => expect(campo("nome").value).toBe(""));
  });

  it("clique duplo em Imprimir grava um atendimento só", async () => {
    render(<><Recepcao /><ConfirmacaoHost /></>);
    digitar(campo("nome"), "PESSOA TESTE");
    digitar(screen.getAllByPlaceholderText("DD/MM/AAAA")[0], "01/01/1990");
    fireEvent.click(document.querySelector('input[name="bol-sexo"][value="M"]'));
    const imprimir = screen.getByText("Imprimir");
    fireEvent.click(imprimir);
    fireEvent.click(imprimir);
    await waitFor(() => expect(botao().textContent).toContain("Registrado"));
    expect(api.criarAtendimento).toHaveBeenCalledTimes(1);
  });
});

describe("Busca do paciente", () => {
  const cpf = () => screen.getAllByPlaceholderText("000.000.000-00")[0];
  const sus = () => screen.getAllByPlaceholderText("000 0000 0000 0000")[0];

  it("digitar o cartão SUS não cancela a busca do CPF", async () => {
    render(<Recepcao />);
    digitar(cpf(), "11144477735");
    digitar(sus(), "7");
    await waitFor(() => expect(api.buscarPaciente).toHaveBeenCalledWith("11144477735"));
  });

  it("resposta que chega depois de Limpar não volta para a ficha", async () => {
    let responder;
    api.buscarPaciente.mockReturnValue(new Promise((ok) => { responder = ok; }));
    render(<Recepcao />);
    digitar(cpf(), "11144477735");
    await waitFor(() => expect(api.buscarPaciente).toHaveBeenCalled());
    fireEvent.click(screen.getByText("Limpar"));
    await act(async () => responder({ data: { id: 9, nome: "PACIENTE ANTERIOR" } }));
    expect(campo("nome").value).toBe("");
  });

  it("não registra com data que não existe nem com hora incompleta", async () => {
    render(<Recepcao />);
    digitar(campo("nome"), "PESSOA TESTE");
    fireEvent.click(document.querySelector('input[name="bol-sexo"][value="M"]'));
    digitar(screen.getAllByPlaceholderText("DD/MM/AAAA")[0], "31/02/1990");
    fireEvent.click(botao());
    await waitFor(() => expect(document.querySelector(".msg-badge").textContent).toContain("inválida"));
    digitar(screen.getAllByPlaceholderText("DD/MM/AAAA")[0], "01/01/1990");
    digitar(screen.getByDisplayValue(/^\d{2}:\d{2}$/), "9:");
    fireEvent.click(botao());
    await waitFor(() => expect(document.querySelector(".msg-badge").textContent).toContain("hora"));
    expect(api.criarPaciente).not.toHaveBeenCalled();
  });
});

describe("o que é outro paciente", () => {
  it.each([
    ["MARIA DA SILVA", "MARIA JOSE SANTOS", true], // mesmo primeiro nome, outra pessoa
    ["PESSOA TESTE UM", "PESSOA TESTE DOIS", true],
    ["JOAO SOUZA", "JOAO SOUSA", false], // correção de letra
    ["JOAO SOUZA", "JOAO SOUZA FILHO", false], // completou o nome
    ["JOAO SOUZA FILHO", "JOAO SOUZA", false],
  ])("%s -> %s", (antes, depois, esperado) => {
    expect(outroPaciente(antes, depois)).toBe(esperado);
  });
});
