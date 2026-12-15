import { useCallback, useEffect, useState } from "react";
import { mensagemErro, painelDiretoria, pacientesDiretoria } from "../../services/api";
import "./Diretoria.css";

// Telas da diretoria (celular, dentro e fora do hospital via Tailscale).
// Só consulta. O backend só deixa o perfil diretoria acessar /auth e /diretoria
// (deps.barrar_diretoria_fora_da_area) -- esconder aqui é conveniência.

const ABAS = [
  { id: "hoje", rotulo: "Hoje", titulo: "Hoje no hospital" },
  { id: "pacientes", rotulo: "Pacientes", titulo: "Pacientes" },
  { id: "volume", rotulo: "Volume", titulo: "Volume de atendimentos" },
];
const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const DIAS_SEMANA = ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"];
const ATUALIZA_MS = 60000;

const fmt = (n) => (n ?? 0).toLocaleString("pt-BR");
const dataBR = (iso) => (iso ? iso.split("-").reverse().join("/") : "");

function idade(nascimentoIso) {
  if (!nascimentoIso) return null;
  const [a, m, d] = nascimentoIso.split("-").map(Number);
  const hoje = new Date();
  let anos = hoje.getFullYear() - a;
  if (hoje.getMonth() + 1 < m || (hoje.getMonth() + 1 === m && hoje.getDate() < d)) anos -= 1;
  return anos >= 0 && anos <= 120 ? anos : null;
}

// Mesma regra do backend (entradas_service._criterio), pra avisar antes de buscar.
function criterio(q) {
  const digitos = q.replace(/\D/g, "");
  const letras = q.replace(/[^A-Za-zÀ-ÿ]/g, "");
  if (!letras && digitos.length === 11) return "cpf";
  if (!letras && digitos.length === 15) return "sus";
  if (letras.length >= 3) return "nome";
  return null;
}

// ── Peças ────────────────────────────────────────────────────────────────────

function Icone({ nome }) {
  const p = { width: 20, height: 20, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
    strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true };
  if (nome === "hoje") return <svg {...p}><path d="M3 12h4l3 8 4-16 3 8h4" /></svg>;
  if (nome === "pacientes") return <svg {...p}><circle cx="11" cy="11" r="7" /><path d="M21 21l-4.3-4.3" /></svg>;
  if (nome === "volume") return <svg {...p}><path d="M4 20V10" /><path d="M10 20V4" /><path d="M16 20v-7" /><path d="M22 20H2" /></svg>;
  if (nome === "sair") return <svg {...p}><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" /><path d="M16 17l5-5-5-5" /><path d="M21 12H9" /></svg>;
  if (nome === "voltar") return <svg {...p}><path d="M15 18l-6-6 6-6" /></svg>;
  return null;
}

function Variacao({ atual, anterior, sufixo }) {
  if (!anterior) return <span className="dr-var dr-var-neutro">sem base de comparação</span>;
  const d = ((atual - anterior) / anterior) * 100;
  const neutro = Math.abs(d) < 0.5;
  return (
    <span className={`dr-var ${neutro ? "dr-var-neutro" : d > 0 ? "dr-var-sobe" : "dr-var-desce"}`}>
      {neutro ? "=" : d > 0 ? "▲" : "▼"} {Math.abs(d).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}% {sufixo}
    </span>
  );
}

function Barras({ itens, destaque, altura = 96 }) {
  const max = Math.max(1, ...itens.map((i) => i.valor));
  return (
    <div className="dr-barras" style={{ height: altura }} role="img"
      aria-label={itens.map((i) => `${i.titulo}: ${fmt(i.valor)}`).join("; ")}>
      {itens.map((i, n) => (
        <div key={n} title={`${i.titulo}: ${fmt(i.valor)}`}
          className={`dr-barra${n === destaque ? " dr-barra-destaque" : ""}${i.apagada ? " dr-barra-apagada" : ""}`}
          style={{ height: `${Math.max(2, (i.valor / max) * 100)}%` }} />
      ))}
    </div>
  );
}

function ListaBarras({ itens }) {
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

function Carregando({ erro, onTentar }) {
  if (erro) {
    return (
      <div className="dr-cartao dr-erro" role="alert">
        <span>{erro}</span>
        <button className="dr-botao-sec" onClick={onTentar}>Tentar de novo</button>
      </div>
    );
  }
  return <p className="dr-sub">Carregando…</p>;
}

function usePainel(periodo, atualizar) {
  const [dados, setDados] = useState(null);
  const [erro, setErro] = useState("");
  const carregar = useCallback(async () => {
    try {
      const res = await painelDiretoria(periodo);
      setDados(res.data);
      setErro("");
    } catch (err) {
      setErro(mensagemErro(err, "Não foi possível carregar. Confira a conexão (Tailscale ligado?)."));
    }
  }, [periodo]);
  useEffect(() => {
    setDados(null);
    carregar();
    if (!atualizar) return undefined;
    const t = setInterval(carregar, ATUALIZA_MS);
    return () => clearInterval(t);
  }, [carregar, atualizar]);
  return { dados, erro, carregar };
}

// ── Aba Hoje ─────────────────────────────────────────────────────────────────

function AbaHoje() {
  const { dados, erro, carregar } = usePainel("hoje", true);
  if (!dados) return <Carregando erro={erro} onTentar={carregar} />;
  const d = dados.destaques;
  const agora = new Date(dados.gerado_em);
  const horaAgora = agora.getHours();
  const inicioPlantao = d.plantao_inicio ? d.plantao_inicio.slice(11, 16) : "";
  const turno = d.plantao_turno === "DIURNO" ? "diurno" : "noturno";
  const totalProc = dados.procedencias.reduce((s, p) => s + p.total, 0);

  return (
    <>
      <p className="dr-sub">
        {DIAS_SEMANA[agora.getDay()]}, {agora.getDate()} de {MESES[agora.getMonth()]} · atualizado às{" "}
        {agora.toTimeString().slice(0, 5)}
      </p>

      <section className="dr-cartao">
        <span className="dr-rotulo">Atendimentos hoje</span>
        <div className="dr-numero-linha">
          <span className="dr-numero-grande">{fmt(d.hoje)}</span>
          <Variacao atual={d.hoje} anterior={d.ontem_mesma_hora} sufixo="vs ontem" />
        </div>
        <span className="dr-sub">Ontem, até esta hora: {fmt(d.ontem_mesma_hora)}</span>
      </section>

      <div className="dr-grade-2">
        <section className="dr-cartao">
          <span className="dr-rotulo">Plantão {turno}</span>
          <span className="dr-numero">{fmt(d.plantao)}</span>
          <span className="dr-sub">desde {inicioPlantao}</span>
        </section>
        <section className="dr-cartao">
          <span className="dr-rotulo">No mês</span>
          <span className="dr-numero">{fmt(d.mes)}</span>
          <Variacao atual={d.mes} anterior={d.mes_anterior_parcial} sufixo={`vs ${MESES[(agora.getMonth() + 11) % 12]}`} />
        </section>
      </div>

      <section className="dr-cartao">
        <div className="dr-cartao-topo"><h2>Movimento por hora</h2><span className="dr-sub">hoje</span></div>
        <Barras destaque={horaAgora} itens={dados.horas.map((h) => ({
          titulo: `${String(h.hora).padStart(2, "0")}h`, valor: h.media, apagada: h.hora > horaAgora,
        }))} />
        <div className="dr-eixo"><span>00h</span><span>06h</span><span>12h</span><span>18h</span><span>23h</span></div>
      </section>

      <section className="dr-cartao">
        <h2>Procedência hoje</h2>
        {totalProc ? <ListaBarras itens={dados.procedencias.slice(0, 6)} /> : <p className="dr-sub">Nenhum atendimento ainda.</p>}
      </section>
    </>
  );
}

// ── Aba Pacientes ────────────────────────────────────────────────────────────

const ROTULO_FONTE = { sistema: "Sistema", planilha: "Planilha" };

function ChipFontes({ fontes }) {
  if (fontes.length > 1) return <span className="dr-chip dr-chip-ambos">Sistema + planilha</span>;
  return <span className={`dr-chip dr-chip-${fontes[0]}`}>{ROTULO_FONTE[fontes[0]]}</span>;
}

function Ficha({ pessoa, onVoltar }) {
  const anos = idade(pessoa.nascimento);
  return (
    <>
      <button className="dr-voltar" onClick={onVoltar}><Icone nome="voltar" /> Voltar à busca</button>
      <section className="dr-cartao">
        <h2 className="dr-ficha-nome">{pessoa.nome}</h2>
        {pessoa.nascimento && <span className="dr-sub">{dataBR(pessoa.nascimento)}{anos !== null && ` (${anos} anos)`}</span>}
        <span className="dr-sub">CPF {pessoa.cpf || "não informado"}{pessoa.cns && ` · SUS ${pessoa.cns}`}</span>
        {pessoa.outros_nomes.length > 0 && (
          <span className="dr-sub">Também escrito como: {pessoa.outros_nomes.join(", ")}</span>
        )}
        <div className="dr-grade-3">
          <div className="dr-mini"><span>Entradas</span><strong>{fmt(pessoa.total)}</strong></div>
          <div className="dr-mini"><span>Primeira</span><strong>{dataBR(pessoa.primeira)}</strong></div>
          <div className="dr-mini"><span>Última</span><strong>{dataBR(pessoa.ultima)}</strong></div>
        </div>
      </section>
      <h3 className="dr-h3">Todas as entradas</h3>
      <section className="dr-cartao dr-lista">
        {pessoa.entradas.map((e, i) => (
          <div key={i} className="dr-entrada">
            <span className="dr-entrada-texto">
              <strong>{dataBR(e.data)}</strong>
              <span className="dr-sub">{e.hora ? `às ${e.hora}` : "sem hora"}</span>
              {e.pelo_nome && <span className="dr-pelo-nome">Achada pelo nome (planilha sem CPF)</span>}
            </span>
            <ChipFontes fontes={e.fontes} />
          </div>
        ))}
      </section>
      <p className="dr-aviso-lgpd">Esta consulta fica registrada na auditoria (LGPD).</p>
    </>
  );
}

function AbaPacientes() {
  const [q, setQ] = useState("");
  const [buscando, setBuscando] = useState(false);
  const [resultado, setResultado] = useState(null);
  const [erro, setErro] = useState("");
  const [aberta, setAberta] = useState(null);
  const tipo = criterio(q.trim());

  async function buscar(e) {
    e.preventDefault();
    if (!tipo) {
      setErro("Digite pelo menos 3 letras do nome, o CPF (11 números) ou o SUS (15).");
      return;
    }
    setBuscando(true);
    setErro("");
    try {
      const res = await pacientesDiretoria(q.trim());
      setResultado(res.data);
      setAberta(null);
    } catch (err) {
      setErro(mensagemErro(err, "Não foi possível buscar. Confira a conexão (Tailscale ligado?)."));
    } finally {
      setBuscando(false);
    }
  }

  if (aberta) return <Ficha pessoa={aberta} onVoltar={() => setAberta(null)} />;

  return (
    <>
      <form className="dr-busca" onSubmit={buscar} role="search">
        <label htmlFor="dr-q" className="dr-rotulo">Buscar paciente</label>
        <div className="dr-busca-linha">
          <input id="dr-q" type="search" enterKeyHint="search" autoComplete="off" value={q}
            placeholder="Nome, CPF ou cartão do SUS" onChange={(e) => setQ(e.target.value)} />
          <button type="submit" className="dr-botao" disabled={buscando}>{buscando ? "…" : "Buscar"}</button>
        </div>
      </form>
      {erro && <p className="dr-alerta" role="alert">{erro}</p>}

      {!resultado && !erro && (
        <section className="dr-cartao">
          <h2>Como pesquisar</h2>
          <ol className="dr-passos">
            <li><strong>Nome:</strong> pelo menos 3 letras, sem precisar de acento. Pode pular partes:
              “maria souza” acha “Maria José de Souza”.</li>
            <li><strong>CPF:</strong> os 11 números, com ou sem ponto e traço.</li>
            <li><strong>Cartão do SUS:</strong> os 15 números.</li>
          </ol>
          <span className="dr-sub">Procura no sistema e nas planilhas da recepção desde ago/2021, e junta tudo por paciente.</span>
        </section>
      )}

      {resultado && (
        <>
          <p className="dr-sub">
            {resultado.total_pessoas === 0 ? "Nenhum paciente encontrado. Confira o número ou tente só o primeiro e o último nome."
              : `${fmt(resultado.total_pessoas)} ${resultado.total_pessoas === 1 ? "paciente encontrado" : "pacientes encontrados"}`}
            {resultado.limitado && ` · mostrando os ${resultado.pessoas.length} primeiros, refine a busca`}
          </p>
          {resultado.pessoas.map((p, i) => {
            const fontes = new Set(p.entradas.flatMap((e) => e.fontes));
            const anos = idade(p.nascimento);
            return (
              <button key={i} className="dr-resultado" onClick={() => setAberta(p)}>
                <span className="dr-resultado-texto">
                  <strong>{p.nome}</strong>
                  <span className="dr-sub">
                    {p.nascimento ? `${dataBR(p.nascimento)}${anos !== null ? ` (${anos} anos)` : ""}` : "nascimento não informado"}
                    {" · "}CPF {p.cpf || "não informado"}
                  </span>
                  <span className="dr-resultado-chips">
                    {fontes.has("sistema") && <span className="dr-chip dr-chip-sistema">Sistema</span>}
                    {fontes.has("planilha") && <span className="dr-chip dr-chip-planilha">Planilhas</span>}
                    <span className="dr-sub">última {dataBR(p.ultima)}</span>
                  </span>
                </span>
                <span className="dr-resultado-qtd"><strong>{fmt(p.total)}</strong><span>entradas</span></span>
              </button>
            );
          })}
        </>
      )}
    </>
  );
}

// ── Aba Volume ───────────────────────────────────────────────────────────────

function AbaVolume() {
  const [modo, setModo] = useState("30d");
  const { dados, erro, carregar } = usePainel(modo, false);
  const porMes = modo === "12m";

  return (
    <>
      <div className="dr-segmento" role="group" aria-label="Período">
        {[["30d", "Por dia"], ["12m", "Por mês"]].map(([id, rotulo]) => (
          <button key={id} aria-pressed={modo === id} className={modo === id ? "ativo" : ""} onClick={() => setModo(id)}>
            {rotulo}
          </button>
        ))}
      </div>

      {!dados ? <Carregando erro={erro} onTentar={carregar} /> : (
        <>
          <section className="dr-cartao">
            <div className="dr-cartao-topo">
              <h2>{porMes ? "Últimos 12 meses" : "Últimos 30 dias"}</h2>
              <span className="dr-sub">média {fmt(dados.resumo.media_dia)}/dia</span>
            </div>
            <Barras altura={120} destaque={dados.serie.length - 1} itens={dados.serie.map((s) => {
              const [a, m, d] = s.chave.split("-");
              return { titulo: porMes ? `${MESES[+m - 1]}/${a}` : `${+d}/${+m}`, valor: s.total };
            })} />
            <div className="dr-eixo">
              {porMes
                ? dados.serie.map((s) => <span key={s.chave}>{MESES[+s.chave.split("-")[1] - 1]}</span>)
                : [0, Math.floor(dados.serie.length / 2), dados.serie.length - 1].map((n) => {
                  const [, m, d] = (dados.serie[n]?.chave || "--").split("-");
                  return <span key={n}>{+d}/{+m}</span>;
                })}
            </div>
            <div className="dr-grade-2 dr-resumo">
              <div><span className="dr-sub">Atendimentos</span><strong>{fmt(dados.resumo.total)}</strong></div>
              <div><span className="dr-sub">Pacientes diferentes</span><strong>{fmt(dados.resumo.pacientes_unicos)}</strong></div>
            </div>
          </section>

          <Comparacao d={dados.destaques} />

          <section className="dr-cartao">
            <h2>Faixa etária</h2>
            <ListaBarras itens={dados.faixas} />
          </section>

          <section className="dr-cartao">
            <h2>Bairros que mais atendem</h2>
            <ListaBarras itens={dados.bairros} />
          </section>

          <section className="dr-cartao">
            <h2>Procedência</h2>
            <ListaBarras itens={dados.procedencias.slice(0, 6)} />
          </section>
        </>
      )}
    </>
  );
}

function Comparacao({ d }) {
  const hoje = new Date();
  const mesAtual = MESES[hoje.getMonth()];
  const mesAnterior = MESES[(hoje.getMonth() + 11) % 12];
  const max = Math.max(1, d.mes, d.mes_anterior_parcial);
  const dif = d.mes - d.mes_anterior_parcial;
  return (
    <section className="dr-cartao">
      <h2>Comparação com o mês anterior</h2>
      <div className="dr-grade-2">
        <div className="dr-comp"><span className="dr-sub">{mesAtual} (até dia {hoje.getDate()})</span><strong>{fmt(d.mes)}</strong></div>
        <div className="dr-comp"><span className="dr-sub">{mesAnterior} (até dia {hoje.getDate()})</span><strong className="dr-mudo">{fmt(d.mes_anterior_parcial)}</strong></div>
      </div>
      <div className="dr-comp-barras">
        <span><span style={{ width: `${(d.mes / max) * 100}%` }} /></span>
        <span className="dr-comp-anterior"><span style={{ width: `${(d.mes_anterior_parcial / max) * 100}%` }} /></span>
      </div>
      {d.mes_anterior_parcial > 0 && (
        <span className="dr-comp-texto">
          {dif === 0 ? "Mesmo número de atendimentos" : `${dif > 0 ? "▲" : "▼"} ${fmt(Math.abs(dif))} atendimentos a ${dif > 0 ? "mais" : "menos"}`}
          {d.mes_variacao_pct !== null && dif !== 0 && ` (${d.mes_variacao_pct > 0 ? "+" : ""}${d.mes_variacao_pct.toLocaleString("pt-BR")}%)`}
        </span>
      )}
    </section>
  );
}

// ── App ──────────────────────────────────────────────────────────────────────

export default function Diretoria({ usuario, onSair }) {
  const [aba, setAbaState] = useState(() => {
    const salva = sessionStorage.getItem("hmpcf_diretoria_aba");
    return ABAS.some((a) => a.id === salva) ? salva : "hoje";
  });
  function setAba(id) {
    sessionStorage.setItem("hmpcf_diretoria_aba", id);
    setAbaState(id);
    window.scrollTo(0, 0);
  }
  const atual = ABAS.find((a) => a.id === aba);

  return (
    <div className="dr-app">
      <header className="dr-topo">
        <div>
          <span className="dr-hospital">Hosp. Mun. Pres. Café Filho</span>
          <h1>{atual.titulo}</h1>
        </div>
        <button className="dr-sair" onClick={onSair} aria-label={`Sair (${usuario.username})`} title="Sair">
          <Icone nome="sair" />
        </button>
      </header>

      <main className="dr-conteudo">
        {aba === "hoje" && <AbaHoje />}
        {aba === "pacientes" && <AbaPacientes />}
        {aba === "volume" && <AbaVolume />}
      </main>

      <nav className="dr-abas" aria-label="Seções">
        {ABAS.map((a) => (
          <button key={a.id} className={aba === a.id ? "ativo" : ""} aria-current={aba === a.id ? "page" : undefined}
            onClick={() => setAba(a.id)}>
            <span className="dr-abas-icone"><Icone nome={a.id} /></span>
            {a.rotulo}
          </button>
        ))}
      </nav>
    </div>
  );
}
