// Erro na tela vai pro registro do servidor (arquivo), sem dado de paciente:
// só o nome da tela e o texto técnico, que o servidor ainda limpa de números.
import { registrarErroTela } from "./services/api";

let enviados = 0;
const MAXIMO = 10; // uma tela em laço de erro não enche o arquivo

export function anotarErro(erro) {
  if (!erro || enviados >= MAXIMO) return;
  enviados += 1;
  const texto = `${erro.name || "Erro"}: ${erro.message || erro}`.slice(0, 300);
  const tela = (sessionStorage.getItem("hmpcf_tela") || "").replace(/[^A-Za-z0-9_-]/g, "").slice(0, 40);
  registrarErroTela(tela, texto).catch(() => {});
}

export function vigiarErros() {
  window.addEventListener("error", (e) => anotarErro(e.error || { message: e.message }));
  // recusa do servidor (axios) já aparece na tela e no registro de lá
  window.addEventListener("unhandledrejection", (e) => {
    if (!e.reason?.isAxiosError) anotarErro(e.reason);
  });
}
