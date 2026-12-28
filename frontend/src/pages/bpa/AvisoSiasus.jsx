// Aviso de versão nova do BPA Magnético ou das tabelas da competência (BDSIA).
// Quem descobre é o monitor do servidor (backend/app/services/siasus_service.py).
import { useEffect, useState } from "react";

const CHAVE = "hmpcf_siasus_visto"; // por navegador: cada notebook tem a sua instalação
const CONFERE_MS = 60 * 60 * 1000;

function vistos() {
  try {
    const lista = JSON.parse(localStorage.getItem(CHAVE));
    return Array.isArray(lista) ? lista : [];
  } catch {
    return [];
  }
}

export default function AvisoSiasus() {
  const [itens, setItens] = useState([]);

  useEffect(() => {
    let vale = true;
    // No modo offline não há servidor: só não mostra o aviso
    const carregar = () => fetch("/api/v1/sistema/siasus", { credentials: "same-origin" })
      .then((r) => (r.ok ? r.json() : { itens: [] }))
      .then((d) => { if (vale) setItens(d.itens.filter((i) => !vistos().includes(i.arquivo))); })
      .catch(() => {});
    carregar();
    const t = setInterval(carregar, CONFERE_MS);
    return () => { vale = false; clearInterval(t); };
  }, []);

  function jaAtualizei() {
    try {
      localStorage.setItem(CHAVE, JSON.stringify([...vistos(), ...itens.map((i) => i.arquivo)].slice(-20)));
    } catch {
      /* sem espaço no navegador: o aviso volta na próxima vez */
    }
    setItens([]);
  }

  if (!itens.length) return null;
  return (
    <div className="bp-aviso alerta" style={{ marginTop: 0, marginBottom: 10, padding: "6px 12px" }} role="status">
      <div className="bp-linha" style={{ alignItems: "center" }}>
        <span style={{ flex: 1 }}>
          <b>Confira se este notebook já tem: </b>
          {itens.map((i, n) => (
            <span key={i.arquivo}>
              {n > 0 && " · "}
              {i.rotulo} (<a href={i.link} target="_blank" rel="noreferrer" style={{ color: "inherit" }}>baixar</a>)
            </span>
          ))}
        </span>
        <button type="button" className="bp-btn-sec" onClick={jaAtualizei}>Já atualizei</button>
      </div>
    </div>
  );
}
