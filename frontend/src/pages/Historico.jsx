import { useEffect, useRef, useState } from "react";
import {
  buscarEntradas, mensagemErro, reimportarPlanilhas, resumoPlanilhas, situacaoImportacao,
} from "../services/api";
import "./Historico.css";
import { formatCNS, formatCPF, formatNumero, isoParaBR, plural } from "../utils";
import { CabecalhoRelatorio, MargensImpressao, useGeradoEm } from "../components/impressao/Impressao";

// Aba Histórico (recepção, faturamento e TI) -- juntou o antigo Histórico e as
// Entradas em dez/2026: em que dias o paciente deu entrada e quantas vezes, no
// sistema e/ou nas planilhas manuais (ago/2021 em diante), pra achar o boletim
// impresso (guardado por data). Regras em backend entradas_service.py.
// Do sistema vêm também registro, procedência e o nº interno do atendimento.

const FONTES = [
  { valor: "ambos", rotulo: "Sistema + planilhas" },
  { valor: "sistema", rotulo: "Só o sistema" },
  { valor: "planilhas", rotulo: "Só as planilhas" },
];
const DIAS_SEMANA = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
// "OBS" é como a UBS está gravada no banco (ver ProcedenciaSelector)
const ROTULO_PROCEDENCIA = { OBS: "UBS" };

const fmtData = (iso) => isoParaBR(iso) || "—";
function diaSemana(iso) {
  const [a, m, d] = iso.split("-").map(Number);
  return DIAS_SEMANA[new Date(a, m - 1, d).getDay()];
}
const fmtCpf = (c) => (c ? formatCPF(c) : "—");

// Termo buscado, no cabeçalho impresso: CPF e SUS saem formatados.
function termoImpresso(q) {
  const n = q.replace(/\D/g, "");
  if (/[A-Za-zÀ-ÿ]/.test(q)) return q;
  return n.length === 11 ? formatCPF(n) : n.length === 15 ? formatCNS(n) : q;
}

// Com vários pacientes no resultado cada um vem fechado (só o resumo) e abre
// no clique; com um só, já vem aberto. Na impressão saem todos abertos (CSS).
function Pessoa({ p, abertoInicial, mostrarFonte, onAbrirRecepcao }) {
  const documento = p.cpf || p.cns;
  const [aberto, setAberto] = useState(abertoInicial);
  const porAno = {};
  p.entradas.forEach((e) => { (porAno[e.data.slice(0, 4)] ||= []).push(e); });
  const anos = Object.keys(porAno).sort((a, b) => b - a);
  return (
    <article className={`en-pessoa${aberto ? "" : " fechada"}`}>
      <header
        className="en-pessoa-topo"
        role="button"
        tabIndex={0}
        aria-expanded={aberto}
        onClick={() => setAberto((a) => !a)}
        onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setAberto((a) => !a); } }}
      >
        <div>
          <h2>{p.nome}</h2>
          {p.outros_nomes.length > 0 && (
            <div className="en-outros">também escrito: {p.outros_nomes.join(" · ")}</div>
          )}
          <div className="en-docs">
            <span>CPF <b>{fmtCpf(p.cpf)}</b></span>
            <span>Nascimento <b>{fmtData(p.nascimento)}</b></span>
            {p.cns && <span>SUS <b>{formatCNS(p.cns)}</b></span>}
          </div>
        </div>
        <div className="en-total">
          <strong>{formatNumero(p.total)}</strong>
          <span>{p.total === 1 ? "entrada" : "entradas"}</span>
          <small>{p.total > 1 ? `de ${fmtData(p.primeira)} a ${fmtData(p.ultima)}` : fmtData(p.ultima)}</small>
          <span className="en-abrir no-print" aria-hidden="true">{aberto ? "Fechar ▴" : "Ver entradas ▾"}</span>
        </div>
      </header>

      <div className="en-pessoa-corpo">
      {onAbrirRecepcao && documento && (
        <div className="en-acoes no-print">
          <button type="button" className="pg-botao pg-botao-pequeno" onClick={() => onAbrirRecepcao(documento)}>
            Abrir na Recepção
          </button>
          <span className="pg-mudo">já carrega o paciente pelo {p.cpf ? "CPF" : "cartão SUS"}</span>
        </div>
      )}
      {anos.map((ano) => (
        <section key={ano} className="en-ano">
          <h3>{ano} <span>{formatNumero(porAno[ano].length)}</span></h3>
          <ul>
            {porAno[ano].map((e, i) => (
              <li key={`${e.data}-${i}`} title={e.origens.join("\n")}>
                <span className="en-data">{fmtData(e.data)} <small>{diaSemana(e.data)}</small></span>
                <span className="en-hora">{e.hora || "—"}</span>
                <span className="en-reg">{e.registro != null ? <>Reg. <b>{e.registro}</b></> : ""}</span>
                <span className="en-fontes">
                  {e.procedencia && e.procedencia !== "NORMAL" && (
                    <span className="pg-selo">{ROTULO_PROCEDENCIA[e.procedencia] || e.procedencia}</span>
                  )}
                  {/* Destaque por exceção: "Sistema" é o normal e não ganha selo;
                      "Planilha" só quando a busca junta as duas fontes. */}
                  {mostrarFonte && e.fontes.includes("planilha") && <span className="en-tag en-tag-planilha">Planilha</span>}
                  {e.pelo_nome && <span className="en-tag en-tag-nome" title="Linha da planilha sem CPF — achada pelo nome. Confira.">pelo nome</span>}
                </span>
                <span className="en-origem">
                  {[...e.origens.filter((o) => o !== "Sistema"), e.atendimento_id ? `nº ${e.atendimento_id}` : null]
                    .filter(Boolean).join(" · ")}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ))}
      </div>
    </article>
  );
}

// Só TI: relê as planilhas da pasta do servidor (planilha nova ou corrigida).
// A importação roda em segundo plano (~3 min); o painel mostra o log enquanto isso.
function Importacao({ onTerminou }) {
  const [aberto, setAberto] = useState(false);
  const [sit, setSit] = useState(null);
  const [erro, setErro] = useState("");
  const rodava = useRef(false);

  async function atualizar() {
    try {
      const r = await situacaoImportacao();
      setSit(r.data);
      if (rodava.current && !r.data.rodando) onTerminou();
      rodava.current = r.data.rodando;
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível ver a importação."));
    }
  }

  useEffect(() => { if (aberto) atualizar(); }, [aberto]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!sit?.rodando) return undefined;
    const t = setInterval(atualizar, 3000);
    return () => clearInterval(t);
  }, [sit?.rodando]); // eslint-disable-line react-hooks/exhaustive-deps

  async function iniciar() {
    setErro("");
    try {
      const r = await reimportarPlanilhas();
      rodava.current = true;
      setSit(r.data);
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível iniciar a importação."));
    }
  }

  if (!aberto) {
    return <button type="button" className="en-link" onClick={() => setAberto(true)}>Atualizar planilhas…</button>;
  }
  return (
    <div className="en-importacao">
      <p>
        Para incluir uma planilha nova ou corrigida, copie o arquivo <b>.xlsx</b> para{" "}
        <code>{sit?.pasta || String.raw`C:\HMPCF\planilhas_manuais`}</code> no servidor e clique em Reimportar.
        Tudo é relido do zero (leva uns 3 minutos); se der erro, os dados antigos continuam.
      </p>
      {sit?.planilhas?.length > 0 && (
        <p className="en-imp-arquivos">Na pasta: {sit.planilhas.join(" · ")}</p>
      )}
      <div className="en-imp-acoes">
        <button type="button" onClick={iniciar} disabled={!sit || sit.rodando}>
          {sit?.rodando ? "Importando…" : "Reimportar planilhas"}
        </button>
        <button type="button" className="en-link" onClick={() => setAberto(false)} disabled={sit?.rodando}>Fechar</button>
        {sit && !sit.rodando && sit.ok === true && <span className="en-imp-ok">Importação concluída.</span>}
        {sit && !sit.rodando && sit.ok === false && <span className="en-imp-falha">A importação falhou — veja o log. Os dados antigos foram mantidos.</span>}
      </div>
      {erro && <div className="en-erro">{erro}</div>}
      {sit?.log && <pre className="en-imp-log">{sit.log}</pre>}
    </div>
  );
}

export default function Historico({ podeImportar = false, onAbrirRecepcao }) {
  const [q, setQ] = useState("");
  const [fonte, setFonte] = useState("ambos");
  const [resultado, setResultado] = useState(null);
  const [buscando, setBuscando] = useState(false);
  const [erro, setErro] = useState("");
  const [planilhas, setPlanilhas] = useState(null);
  const ultima = useRef({ q: "", fonte: "" });
  const geradoEm = useGeradoEm();

  function carregarResumo() {
    resumoPlanilhas().then((r) => setPlanilhas(r.data)).catch(() => setPlanilhas(null));
  }
  useEffect(carregarResumo, []);

  async function buscar(termo = q, fonteBusca = fonte) {
    const t = termo.trim();
    if (!t) return;
    ultima.current = { q: t, fonte: fonteBusca };
    setBuscando(true);
    setErro("");
    try {
      const r = await buscarEntradas(t, fonteBusca);
      setResultado(r.data);
    } catch (e) {
      setResultado(null);
      setErro(mensagemErro(e, "Não foi possível buscar."));
    } finally {
      setBuscando(false);
    }
  }

  function trocarFonte(f) {
    setFonte(f);
    if (ultima.current.q) buscar(ultima.current.q, f); // refaz a mesma busca na fonte nova
  }

  return (
    <div className="entradas">
      <div className="en-topo no-print">
        <h1>Histórico do paciente</h1>
        <p>Em que dias o paciente deu entrada e quantas vezes, no sistema e nas planilhas desde 2021 — pra achar o boletim impresso (guardado por data).</p>
      </div>

      <div className="en-busca no-print">
        <form onSubmit={(e) => { e.preventDefault(); buscar(); }}>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="CPF, SUS ou nome do paciente"
                 autoFocus autoComplete="off" />
          <button type="submit" disabled={buscando || !q.trim()}>{buscando ? "Buscando…" : "Buscar"}</button>
        </form>
        <div className="en-fontes-sel" role="radiogroup" aria-label="Onde pesquisar">
          {FONTES.map((f) => (
            <button key={f.valor} type="button" role="radio" aria-checked={fonte === f.valor}
                    className={fonte === f.valor ? "ativo" : ""} onClick={() => trocarFonte(f.valor)}>
              {f.rotulo}
            </button>
          ))}
        </div>
        {planilhas?.total > 0 && (
          <p className="en-cobertura">
            Planilhas: {formatNumero(planilhas.total)} entradas de {fmtData(planilhas.inicio)} a {fmtData(planilhas.fim)}
            {planilhas.importado_em && ` · importadas em ${new Date(planilhas.importado_em).toLocaleDateString("pt-BR")}`}
            {" "}· meses que não estão nas planilhas não aparecem.
          </p>
        )}
        {podeImportar && <Importacao onTerminou={carregarResumo} />}
      </div>

      {erro && <div className="en-erro">{erro}</div>}

      {resultado && !buscando && (
        resultado.pessoas.length === 0 ? (
          <p className="en-vazio">Nenhuma entrada encontrada {fonte === "ambos" ? "no sistema nem nas planilhas" : fonte === "sistema" ? "no sistema" : "nas planilhas"}.</p>
        ) : (
          <>
            <div className="en-barra no-print">
              <span>
                {formatNumero(resultado.pessoas.length)} {resultado.pessoas.length === 1 ? "paciente" : "pacientes"} ·{" "}
                {formatNumero(resultado.pessoas.reduce((s, p) => s + p.total, 0))} entradas
              </span>
              <button type="button" onClick={() => window.print()}>Imprimir</button>
            </div>
            <MargensImpressao pagina="entradas" continuacao="Histórico do paciente" geradoEm={geradoEm} />
            <CabecalhoRelatorio soImpressao titulo="Histórico do paciente" detalhe={[
              `Busca: ${termoImpresso(ultima.current.q)}`,
              FONTES.find((f) => f.valor === resultado.fonte)?.rotulo,
              plural(resultado.pessoas.reduce((s, p) => s + p.total, 0), "entrada", "entradas"),
            ].join(" · ")} />
            {resultado.limitado && (
              <div className="en-aviso">
                Mostrando {formatNumero(resultado.pessoas.length)} de {formatNumero(resultado.total_pessoas)} pessoas — digite o nome
                mais completo ou busque pelo CPF.
              </div>
            )}
            {resultado.pessoas.map((p, i) => (
              <Pessoa
                key={`${ultima.current.q}-${p.cpf || p.nome}-${i}`}
                p={p}
                abertoInicial={resultado.pessoas.length === 1}
                mostrarFonte={resultado.fonte === "ambos"}
                onAbrirRecepcao={onAbrirRecepcao}
              />
            ))}
          </>
        )
      )}
    </div>
  );
}
