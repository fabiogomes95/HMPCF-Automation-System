import { useEffect, useRef, useState } from "react";
import "./ui.css";

// Aviso rápido (toast) de sucesso/erro, no lugar das mensagens feitas à mão
// em cada tela. Uso: avisar("Atendimento excluído.") ou avisar(msg, "erro").
// Precisa do <AvisosHost /> montado uma vez. Cada aviso tem o próprio tempo:
// um aviso novo não apaga o anterior antes da hora (bug das versões feitas à
// mão, que dividiam um setTimeout só).

const DURACAO = { ok: 4000, info: 6000, erro: 8000 }; // erro fica mais: dá tempo de ler
let empurrar = null;

/**
 * @param {string} texto
 * @param {"ok"|"erro"|"info"} [tipo="ok"]
 */
export function avisar(texto, tipo = "ok") {
  if (empurrar) empurrar(texto, tipo);
}

export function AvisosHost() {
  const [avisos, setAvisos] = useState([]);
  const proximoId = useRef(1);
  const timers = useRef(new Map());

  function fechar(id) {
    clearTimeout(timers.current.get(id));
    timers.current.delete(id);
    setAvisos((l) => l.filter((a) => a.id !== id));
  }

  useEffect(() => {
    empurrar = (texto, tipo) => {
      const id = proximoId.current++;
      setAvisos((l) => [...l.slice(-2), { id, texto, tipo }]); // no máximo 3 na tela
      timers.current.set(id, setTimeout(() => fechar(id), DURACAO[tipo] || DURACAO.ok));
    };
    const ativos = timers.current;
    return () => {
      empurrar = null;
      ativos.forEach(clearTimeout);
    };
  }, []);

  return (
    <div className="ui-avisos no-print" aria-live="polite">
      {avisos.map((a) => (
        <div key={a.id} className={`ui-aviso ui-aviso-${a.tipo}`} role={a.tipo === "erro" ? "alert" : "status"}>
          <span>{a.texto}</span>
          <button type="button" className="ui-fechar" aria-label="Fechar aviso" onClick={() => fechar(a.id)}>×</button>
        </div>
      ))}
    </div>
  );
}
