import { useEffect, useState } from "react";

// Peças usadas pelas telas da diretoria e pelo resumo do mês.

export const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
export const MESES_LONGOS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
  "setembro", "outubro", "novembro", "dezembro"];
export const DIAS_SEMANA = ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"];

export const fmt = (n) => (n ?? 0).toLocaleString("pt-BR");
export const dataBR = (iso) => (iso ? iso.split("-").reverse().join("/") : "");
export const pct = (parte, total) =>
  `${(total ? (parte / total) * 100 : 0).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`;

export function Icone({ nome }) {
  const p = { width: 20, height: 20, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
    strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true };
  if (nome === "hoje") return <svg {...p}><path d="M3 12h4l3 8 4-16 3 8h4" /></svg>;
  if (nome === "pacientes") return <svg {...p}><circle cx="11" cy="11" r="7" /><path d="M21 21l-4.3-4.3" /></svg>;
  if (nome === "volume") return <svg {...p}><path d="M4 20V10" /><path d="M10 20V4" /><path d="M16 20v-7" /><path d="M22 20H2" /></svg>;
  if (nome === "sair") return <svg {...p}><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" /><path d="M16 17l5-5-5-5" /><path d="M21 12H9" /></svg>;
  if (nome === "voltar") return <svg {...p}><path d="M15 18l-6-6 6-6" /></svg>;
  if (nome === "atualizar") return <svg {...p}><path d="M21 12a9 9 0 1 1-2.6-6.4" /><path d="M21 3v6h-6" /></svg>;
  if (nome === "documento") return <svg {...p}><path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z" /><path d="M14 3v6h6" /><path d="M8 13h8M8 17h5" /></svg>;
  return null;
}

// Barras verticais. No celular não existe "passar o mouse": tocar numa barra
// mostra o valor dela em cima do gráfico (a destacada aparece de início).
// `fantasma` (opcional) desenha atrás a barra de comparação (ex.: ano anterior).
export function Barras({ itens, destaque, altura = 96 }) {
  const [tocada, setTocada] = useState(null);
  const max = Math.max(1, ...itens.map((i) => Math.max(i.valor, i.fantasma || 0)));
  const sel = itens[tocada ?? destaque];
  return (
    <div className="dr-barras-caixa">
      <div className="dr-barras-info" aria-live="polite">
        {sel && (
          <>
            <strong>{sel.titulo}: {fmt(sel.valor)}</strong>
            {sel.fantasma != null && <span className="dr-sub"> · {sel.tituloFantasma}: {fmt(sel.fantasma)}</span>}
          </>
        )}
      </div>
      <div className="dr-barras" style={{ height: altura }} role="img"
        aria-label={itens.map((i) => `${i.titulo}: ${fmt(i.valor)}`).join("; ")}>
        {itens.map((i, n) => (
          <div key={n} className={`dr-coluna${n === tocada ? " dr-coluna-tocada" : ""}`} onClick={() => setTocada(n)}>
            {i.fantasma != null && (
              <span className="dr-barra-fantasma" style={{ height: `${Math.max(2, (i.fantasma / max) * 100)}%` }} />
            )}
            <span
              className={`dr-barra${n === destaque ? " dr-barra-destaque" : ""}${i.apagada ? " dr-barra-apagada" : ""}`}
              style={{ height: `${Math.max(2, (i.valor / max) * 100)}%` }} />
          </div>
        ))}
      </div>
    </div>
  );
}

// Procedência em formato de frase; só siglas (SAMU, UBS) em caixa alta.
// "OBS" é como o botão UBS da recepção grava no banco: aparece como UBS.
const ROTULO_PROCEDENCIA = { NORMAL: "Normal", TROCA: "Troca", GUARDA: "Guarda", OBS: "UBS", UBS: "UBS", SAMU: "SAMU" };
export function rotuloProcedencia(valor) {
  const v = (valor || "").trim();
  if (!v) return "Não informado";
  const chave = v.toUpperCase();
  if (ROTULO_PROCEDENCIA[chave]) return ROTULO_PROCEDENCIA[chave];
  return v.charAt(0).toUpperCase() + v.slice(1).toLowerCase();
}
// Lista de procedências com os rótulos acima (junta OBS e UBS numa linha só).
export function procedenciasFormatadas(itens) {
  const soma = new Map();
  for (const i of itens) {
    const r = rotuloProcedencia(i.rotulo);
    soma.set(r, (soma.get(r) || 0) + i.total);
  }
  return [...soma].map(([rotulo, total]) => ({ rotulo, total })).sort((a, b) => b.total - a.total);
}

export function ListaBarras({ itens }) {
  const max = Math.max(1, ...itens.map((i) => i.total));
  return (
    <div className="dr-lista-barras">
      {itens.map((i) => (
        <div key={i.rotulo} className="dr-lb-linha">
          <span className="dr-lb-rotulo">{i.rotulo}</span>
          <span className="dr-lb-trilho"><span style={{ width: `${(i.total / max) * 100}%` }} /></span>
          <span className="dr-lb-valor">{fmt(i.total)}</span>
        </div>
      ))}
    </div>
  );
}

// Tela "por cima" (ficha do paciente, resumo do mês): entra no histórico do
// navegador, então o gesto de voltar do iPhone (deslizar da borda) a fecha.
let saidaPendente = null;

export function useVoltarFecha(aberta, fechar) {
  useEffect(() => {
    if (!aberta) return undefined;
    // Desmontou e montou de novo no mesmo instante (StrictMode do React em
    // desenvolvimento): a entrada do histórico ainda é desta tela, reaproveita.
    if (saidaPendente) {
      clearTimeout(saidaPendente);
      saidaPendente = null;
    } else {
      window.history.pushState({ drTela: true }, "");
    }
    const aoVoltar = () => fechar();
    window.addEventListener("popstate", aoVoltar);
    return () => {
      window.removeEventListener("popstate", aoVoltar);
      // Fechou pelo botão: tira do histórico a entrada que esta tela pôs.
      // (Fechou pelo gesto: o navegador já tirou, e state não é mais drTela.)
      saidaPendente = setTimeout(() => {
        saidaPendente = null;
        if (window.history.state?.drTela) window.history.back();
      }, 0);
    };
  }, [aberta, fechar]);
}
