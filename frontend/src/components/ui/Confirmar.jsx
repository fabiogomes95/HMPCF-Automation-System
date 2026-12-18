import { useEffect, useRef, useState } from "react";
import "./ui.css";

// Confirmação do sistema no lugar do window.confirm() do navegador.
//
// Uso, em qualquer tela (precisa do <ConfirmacaoHost /> montado uma vez):
//   if (!(await confirmar({ mensagem: "Excluir?", botao: "Excluir", perigo: true }))) return;
//
// Teclado igual ao confirm nativo, pra não quebrar o costume de quem usa:
// Enter confirma (o botão de confirmar já vem focado), Esc cancela.
// Sem host montado (página avulsa), cai no window.confirm.

let abrirNoHost = null;

/**
 * Abre a confirmação e espera a resposta.
 * @param {{titulo?: string, mensagem: string, botao?: string, perigo?: boolean}} opcoes
 *   mensagem aceita "\n" para quebrar linha; perigo pinta o botão de vermelho.
 * @returns {Promise<boolean>} true se confirmou.
 */
export function confirmar(opcoes) {
  if (!abrirNoHost) return Promise.resolve(window.confirm(opcoes.mensagem));
  return new Promise((resolver) => abrirNoHost({ ...opcoes, resolver }));
}

export function ConfirmacaoHost() {
  const [pedido, setPedido] = useState(null);
  const botaoRef = useRef(null);
  const focoAntes = useRef(null);

  useEffect(() => {
    abrirNoHost = (p) => {
      focoAntes.current = document.activeElement;
      setPedido(p);
    };
    return () => { abrirNoHost = null; };
  }, []);

  function responder(sim) {
    pedido?.resolver(sim);
    setPedido(null);
    // Volta o foco pra onde estava (ex.: campo de busca do BPA).
    setTimeout(() => focoAntes.current?.focus?.(), 0);
  }

  useEffect(() => {
    if (!pedido) return;
    botaoRef.current?.focus();
    const tecla = (e) => {
      if (e.key === "Escape") { e.preventDefault(); responder(false); }
    };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [pedido]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!pedido) return null;
  const titulo = pedido.titulo || (pedido.perigo ? "Confirmar exclusão" : "Confirmar");

  return (
    <div className="ui-fundo no-print" onMouseDown={(e) => { if (e.target === e.currentTarget) responder(false); }}>
      <div className="ui-modal" role="alertdialog" aria-modal="true" aria-labelledby="ui-modal-titulo" aria-describedby="ui-modal-texto">
        <div className="ui-modal-topo">
          <h2 id="ui-modal-titulo">{titulo}</h2>
          <button type="button" className="ui-fechar" aria-label="Fechar" onClick={() => responder(false)}>×</button>
        </div>
        <p id="ui-modal-texto" className="ui-modal-texto">{pedido.mensagem}</p>
        <div className="ui-modal-acoes">
          <button type="button" className="ui-botao ui-botao-secundario" onClick={() => responder(false)}>Cancelar</button>
          <button
            type="button"
            ref={botaoRef}
            className={`ui-botao ${pedido.perigo ? "ui-botao-perigo" : "ui-botao-primario"}`}
            onClick={() => responder(true)}
          >
            {pedido.botao || "Confirmar"}
          </button>
        </div>
      </div>
    </div>
  );
}
