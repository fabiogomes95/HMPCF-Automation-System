import { useEffect, useState } from "react";
import api from "../services/api";
import { formatDataHora, plural } from "../utils";
import { VERSAO } from "../versao";

// Em que versão está cada notebook do BPA (cada um avisa ao abrir a aba BPA).
export default function NotebooksBpa() {
  const [notebooks, setNotebooks] = useState(null);

  useEffect(() => {
    api.get("/sistema/notebooks").then((r) => setNotebooks(r.data ?? r)).catch(() => setNotebooks([]));
  }, []);

  if (!notebooks) return null;
  const atrasados = notebooks.filter((n) => n.versao !== VERSAO).length;

  return (
    <div className="pg-card">
      <h3 className="pg-card-titulo">Notebooks do BPA</h3>
      <p className="pg-subtitulo">
        Versão atual: {VERSAO}. {notebooks.length
          ? atrasados ? `${plural(atrasados, "notebook atrasado", "notebooks atrasados")}.` : "Todos em dia."
          : "Cada notebook aparece aqui depois de abrir a aba BPA."}
      </p>
      {notebooks.length > 0 && (
        <table className="pg-tabela">
          <thead><tr><th>Computador</th><th>Versão</th><th>Visto em</th></tr></thead>
          <tbody>
            {notebooks.map((n) => (
              <tr key={n.computador}>
                <td>{n.computador}</td>
                <td>
                  {n.versao}
                  {n.versao !== VERSAO && <span className="pg-selo pg-selo-alerta gu-selo">Atrasado</span>}
                </td>
                <td>{formatDataHora(n.visto_em)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
