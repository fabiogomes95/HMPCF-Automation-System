import { useEffect, useState } from "react";
import { bpaLocal } from "../../services/bpaLocal";
import { confirmar } from "../../components/ui/Confirmar";
import { avisar } from "../../components/ui/Avisos";

// Botão "Atualizar" da barra de estado do BPA: procura versão nova, confirma,
// manda o BPA deste notebook se atualizar e espera ele voltar.

const FEITO = "hmpcf_bpa_atualizado";
const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));

// Notas de versão na janela de confirmação (BPA antigo não manda)
function textoNotas(notas) {
  const MAX = 6;
  const bloco = (titulo, itens = []) => {
    if (!itens.length) return "";
    const resto = itens.length > MAX ? `\n• e mais ${itens.length - MAX}` : "";
    return `\n\n${titulo}\n${itens.slice(0, MAX).map((t) => `• ${t}`).join("\n")}${resto}`;
  };
  return bloco("Novidades", notas?.novidades) + bloco("Correções", notas?.correcoes) || "\n\nCorreções e melhorias.";
}

async function voltar(inicioAntes) {
  const limite = Date.now() + 5 * 60 * 1000;
  while (Date.now() < limite) {
    await esperar(2000);
    try {
      const st = await bpaLocal.status();
      if (st.inicio !== inicioAntes) return st;
    } catch {
      /* fechado enquanto atualiza */
    }
  }
  return null;
}

export default function AtualizarBpa({ status }) {
  const [etapa, setEtapa] = useState(""); // "" | "procurando" | "atualizando"

  // A página recarrega pra pegar as telas novas; o aviso aparece depois
  useEffect(() => {
    const texto = sessionStorage.getItem(FEITO);
    if (!texto) return;
    sessionStorage.removeItem(FEITO);
    setTimeout(() => avisar(texto), 300);
  }, []);

  async function atualizar() {
    setEtapa("procurando");
    try {
      const r = await bpaLocal.versaoNova();
      if (!r.ok) return avisar(r.erro, "erro");
      if (!r.novas && !r.instalar) return avisar("O BPA já está na versão mais nova.", "info");

      const novidade = r.novas ? textoNotas(r.notas).trim() : "Falta concluir a instalação da versão atual.";
      const efeito = r.instalar
        ? "O BPA precisa ser reinstalado e reiniciado. O computador não reinicia."
        : "O BPA reinicia sozinho.";
      const sim = await confirmar({
        titulo: r.numero_novo && r.numero_novo !== r.numero ? `Versão ${r.numero} → ${r.numero_novo}` : "Atualizar o BPA",
        mensagem: `${novidade}\n\n${efeito}\nTermine o que estiver gravando ou gerando antes de continuar.`,
        botao: "Atualizar",
      });
      if (!sim) return;

      setEtapa("atualizando");
      sessionStorage.setItem("hmpcf_bpa_atualizando", "1");
      const pedido = await bpaLocal.atualizar(r.instalar);
      if (!pedido.ok) return avisar(pedido.erro, "erro");
      const st = await voltar(status.inicio);
      if (!st) return avisar("O BPA não voltou. Espere um minuto e aperte F5; se continuar, chame a TI.", "erro");
      if (r.novas && st.versao === status.versao) {
        return avisar(`Não foi possível atualizar. ${st.aviso_atualizacao || "O BPA segue na versão anterior."}`, "erro");
      }
      sessionStorage.setItem(FEITO, "BPA atualizado.");
      sessionStorage.removeItem("hmpcf_bpa_atualizando");
      window.location.reload();
    } catch (e) {
      avisar(e.message, "erro");
    } finally {
      sessionStorage.removeItem("hmpcf_bpa_atualizando");
      setEtapa("");
    }
  }

  return (
    <button
      type="button"
      className="bp-btn-sec"
      onClick={atualizar}
      disabled={!!etapa}
      title={`Versão deste notebook: ${status.versao}`}
    >
      {etapa === "atualizando" ? "Atualizando…" : etapa === "procurando" ? "Procurando…" : "Atualizar"}
    </button>
  );
}
