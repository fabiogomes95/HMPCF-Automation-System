// Número da versão no rodapé; clicando, abre o que há de novo.
import { useEffect, useState } from "react";
import { VERSAO, VERSOES } from "../versao";
import "./ui/ui.css";
import "./Versao.css";

export default function Versao() {
  const [aberto, setAberto] = useState(false);

  useEffect(() => {
    if (!aberto) return;
    const tecla = (e) => e.key === "Escape" && setAberto(false);
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [aberto]);

  return (
    <>
      <button type="button" className="versao-btn" onClick={() => setAberto(true)} title="O que há de novo">
        v{VERSAO}
      </button>
      {aberto && (
        <div className="ui-fundo no-print" onMouseDown={(e) => e.target === e.currentTarget && setAberto(false)}>
          <div className="ui-modal versao-modal" role="dialog" aria-modal="true" aria-labelledby="versao-titulo">
            <div className="ui-modal-topo">
              <h2 id="versao-titulo">O que há de novo</h2>
              <button type="button" className="ui-fechar" aria-label="Fechar" onClick={() => setAberto(false)}>×</button>
            </div>
            <div className="versao-lista">
              {VERSOES.map((v) => (
                <section key={v.numero}>
                  <h3>Versão {v.numero} <span>{v.data}</span></h3>
                  {v.secoes.map((s) => (
                    <div key={s.titulo}>
                      <h4>{s.titulo}</h4>
                      <ul>{s.itens.map((t) => <li key={t}>{t}</li>)}</ul>
                    </div>
                  ))}
                </section>
              ))}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
