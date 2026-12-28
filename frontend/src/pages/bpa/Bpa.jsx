// Aba BPA (faturamento). As telas são do sistema, mas o trabalho é feito pelo
// BPA LOCAL do notebook (Firebird / BPA Magnético offline) — ver services/bpaLocal.js.
import { useCallback, useEffect, useState } from "react";
import { bpaLocal, BpaDesligado, fmtNum } from "../../services/bpaLocal";
import { dataLocalISO, plural } from "../../utils";
import { VERSAO } from "../../versao";
import Digitacao from "./Digitacao";
import Enfermeiros from "./Enfermeiros";
import Nutricao from "./Nutricao";
import Migracao from "./Migracao";
import Conferencia from "./Conferencia";
import Prontuario from "./Prontuario";
import AtualizarBpa from "./AtualizarBpa";
import AvisoPendentes from "./AvisoPendentes";
import AvisoSiasus from "./AvisoSiasus";
import "./Bpa.css";

const GRUPOS = [
  { rotulo: "Dia a dia", abas: [
    { id: "digitacao", rotulo: "Digitação" }, { id: "enfermeiros", rotulo: "Enfermeiros" }, { id: "nutricao", rotulo: "Nutrição" },
  ] },
  { rotulo: "Mês", abas: [{ id: "migracao", rotulo: "Migração" }, { id: "conferencia", rotulo: "Conferência" }] },
  { rotulo: "Consultas", abas: [{ id: "prontuario", rotulo: "Buscar prontuário" }] },
];
const ATUALIZA_STATUS_MS = 30000;

// Selo do backup dos lotes (bpa_local/services/backup_lotes.py)
function SeloBackup({ b }) {
  if (!b || b.situacao === "desligado" || b.situacao === "nunca") return null;
  if (b.situacao === "ok") {
    const quando = b.ultimo_envio ? ` · último envio ${hora(b.ultimo_envio)}` : "";
    return <span className="bp-tag ok" title={`Lotes de digitação copiados no servidor e no backup diário${quando}`}>backup ok</span>;
  }
  return (
    <span className="bp-tag alerta" title={b.erro || "Lotes ainda não copiados no servidor"}>
      backup pendente{b.pendentes ? ` (${b.pendentes})` : ""}
    </span>
  );
}

function hora(iso) {
  return iso ? new Date(iso).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }) : "";
}

// Migração automática do dia, num trecho curto da barra de estado
function MigracaoNaBarra({ m }) {
  if (!m || m.situacao === "nunca") return null;
  let texto, cor, dica;
  if (m.situacao === "rodando") {
    texto = `Migrando${m.total ? ` ${Math.round((m.i / m.total) * 100)}%` : ""}…`;
    cor = "var(--bp-azul)";
    dica = "Migração automática de hoje em andamento";
  } else if (m.situacao === "erro") {
    texto = `Migração falhou (${hora(m.fim)})`;
    cor = "var(--bp-erro)";
    dica = `${m.erro} — tenta de novo sozinha em alguns minutos`;
  } else if (m.situacao === "ok" && m.data === dataLocalISO()) {
    texto = `Migração ${hora(m.fim)} (+${fmtNum(m.inseridos)})${m.erros ? ` · ${plural(m.erros, "erro", "erros")}` : ""}`;
    cor = m.erros ? "var(--bp-alerta)" : undefined;
    dica = `Migração automática de hoje: ${plural(m.inseridos, "paciente novo", "pacientes novos")}${m.erros ? " — veja a aba Migração" : ""}`;
  } else {
    return null;
  }
  return (
    <>
      <span className="sep">·</span>
      <span style={{ color: cor }} title={dica}>{texto}</span>
    </>
  );
}

export default function Bpa() {
  const [aba, setAbaState] = useState(() => sessionStorage.getItem("hmpcf_bpa_aba") || "digitacao");
  const [status, setStatus] = useState(null); // null = verificando
  const [desligado, setDesligado] = useState(false);
  // BPA respondeu, mas é a versão antiga (sem /api/status) -- notebook ainda não rodou o instalar.ps1
  const [antigo, setAntigo] = useState(false);
  const [profissionais, setProfissionais] = useState([]);
  const [recarregando, setRecarregando] = useState(false);
  const [migracoes, setMigracoes] = useState(0);

  function setAba(id) {
    sessionStorage.setItem("hmpcf_bpa_aba", id);
    setAbaState(id);
  }

  const verificar = useCallback(async () => {
    try {
      const st = await bpaLocal.status();
      setStatus(st);
      setDesligado(false);
      setAntigo(false);
      return true;
    } catch (e) {
      if (sessionStorage.getItem("hmpcf_bpa_atualizando")) return false;
      if (e instanceof BpaDesligado) setDesligado(true);
      else setAntigo(true);
      return false;
    }
  }, []);

  const carregarProfissionais = useCallback(async () => {
    try {
      setProfissionais(await bpaLocal.profissionais());
    } catch {
      /* status mostra o problema */
    }
  }, []);

  useEffect(() => {
    verificar().then((ok) => ok && carregarProfissionais());
    const t = setInterval(verificar, ATUALIZA_STATUS_MS);
    return () => clearInterval(t);
  }, [verificar, carregarProfissionais]);

  // Conta ao servidor em que versão este notebook está (lista da TI). No modo
  // offline não há servidor: a falha é ignorada.
  const computador = status?.computador;
  const numero = status?.numero;
  useEffect(() => {
    if (!computador || !numero) return;
    fetch("/api/v1/sistema/notebooks", {
      method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ computador, versao: numero }),
    }).catch(() => {});
  }, [computador, numero]);

  async function tentarDeNovo() {
    setStatus(null);
    if (await verificar()) carregarProfissionais();
  }

  async function recarregar() {
    setRecarregando(true);
    try {
      const r = await bpaLocal.recarregar();
      if (r.profs) setProfissionais(r.profs);
      await verificar();
    } catch {
      await verificar();
    } finally {
      setRecarregando(false);
    }
  }

  const ligado = status && !desligado && !antigo;

  return (
    <div className="bpa">
        <div className="bp-estado">
          {antigo ? (
            <>
              <span className="bp-pontinho aviso" />
              <b>BPA deste notebook desatualizado</b>
            </>
          ) : desligado ? (
            <>
              <span className="bp-pontinho off" />
              <b>BPA deste notebook desligado</b>
              <button className="bp-btn-sec" onClick={tentarDeNovo}>Tentar de novo</button>
            </>
          ) : !status ? (
            <span>Procurando o BPA deste notebook…</span>
          ) : (
            <>
              <span className={`bp-pontinho${status.ok ? "" : " aviso"}`} />
              <b title={status.pasta_lotes ? `Lotes de digitação em ${status.pasta_lotes}` : undefined}>BPA ligado</b>
              <span className="sep">·</span>
              {status.ok ? <span>Firebird OK</span> : <span style={{ color: "var(--bp-erro)" }}>Firebird com erro</span>}
              <span className="sep">·</span>
              <span title="Pacientes no Firebird deste notebook">{fmtNum(status.pacientes)} pac.</span>
              <span className="sep">·</span>
              <span title="Profissionais">{fmtNum(status.profissionais)} prof.</span>
              <SeloBackup b={status.backup_lotes} />
              <MigracaoNaBarra m={status.migracao_auto} />
              {status.numero && (
                // âmbar só quando este notebook está atrás das telas do servidor
                status.numero === VERSAO
                  ? <span title="Versão do BPA deste notebook">versão {status.numero}</span>
                  : <span className="bp-tag alerta">versão {status.numero} (há uma nova)</span>
              )}
              <span className="bp-estado-fim">
              <button className="bp-btn-sec" onClick={recarregar} disabled={recarregando}>
                {recarregando ? "Recarregando…" : "Recarregar"}
              </button>
              {/* BPA antigo não informa a versão: ainda não tem o botão */}
              {status.versao && <AtualizarBpa status={status} />}
              </span>
            </>
          )}
      </div>

      <nav className="bp-grupos" aria-label="Seções do BPA">
        {GRUPOS.map((g) => (
          <div key={g.rotulo} className="bp-grupo">
            <span className="bp-grupo-rot">{g.rotulo}</span>
            {g.abas.map((a) => (
              <button key={a.id} className={`bp-aba${aba === a.id ? " ativa" : ""}`} onClick={() => setAba(a.id)}>
                {a.rotulo}
              </button>
            ))}
          </div>
        ))}
      </nav>

      <AvisoSiasus />

      {antigo ? (
        <div className="bp-cartao bp-desligado">
          <div className="bp-desligado-icone" style={{ background: "var(--bp-alerta-bg)", color: "var(--bp-alerta)", borderColor: "var(--bp-alerta-borda)" }}>!</div>
          <h2 style={{ fontSize: 18 }}>O BPA deste notebook está desatualizado</h2>
          <p className="bp-desc" style={{ marginTop: 6 }}>
            Estas telas precisam da versão nova do BPA. Atualize este notebook:
          </p>
          <ol>
            <li>Na pasta do sistema: <code>git pull origin main</code></li>
            <li>Depois: <code>powershell -ExecutionPolicy Bypass -File bpa\instalar.ps1</code></li>
            <li>Volte aqui e clique em <b>Tentar de novo</b>.</li>
          </ol>
          <div className="bp-linha" style={{ justifyContent: "center" }}>
            <button className="bp-btn" onClick={tentarDeNovo}>Tentar de novo</button>
          </div>
        </div>
      ) : desligado ? (
        <div className="bp-cartao bp-desligado">
          <div className="bp-desligado-icone">!</div>
          <h2 style={{ fontSize: 18 }}>O BPA deste notebook não está respondendo</h2>
          <p className="bp-desc" style={{ marginTop: 6 }}>
            As telas do BPA falam com o programa que roda neste computador (Firebird e BPA Magnético).
            Ele liga sozinho com o Windows.
          </p>
          <ol>
            <li>Espere 1 minuto se o notebook acabou de ligar.</li>
            <li>Clique em <b>Tentar de novo</b>.</li>
            <li>Se continuar, chame a TI (diagnóstico: <code>bpa\iniciar.bat</code> mostra o erro na tela).</li>
          </ol>
          <div className="bp-linha" style={{ justifyContent: "center" }}>
            <button className="bp-btn" onClick={tentarDeNovo}>Tentar de novo</button>
          </div>
        </div>
      ) : !status ? null : (
        <>
          {!status.ok && (
            <div className="bp-aviso erro" style={{ marginTop: 0, marginBottom: 16 }}>
              <b>Firebird indisponível:</b> {status.erro_firebird}
              <small>Confira se o Firebird está ligado neste notebook e clique em Recarregar.</small>
            </div>
          )}
          {/* a própria Conferência já mostra o detalhe */}
          {status.ok && aba !== "conferencia" && (
            <AvisoPendentes atualizar={migracoes} aoAbrir={() => setAba("conferencia")} />
          )}
          {aba === "digitacao" && (
            <Digitacao
              profissionais={profissionais}
              migracoes={migracoes}
              migrando={status.migracao_auto?.situacao === "rodando"}
              aoMigrar={() => { setMigracoes((n) => n + 1); recarregar(); }}
            />
          )}
          {aba === "enfermeiros" && <Enfermeiros profissionais={profissionais} />}
          {aba === "nutricao" && <Nutricao />}
          {aba === "migracao" && <Migracao migracaoAuto={status.migracao_auto} aoTerminar={recarregar} />}
          {aba === "conferencia" && <Conferencia />}
          {aba === "prontuario" && <Prontuario />}
        </>
      )}
    </div>
  );
}
