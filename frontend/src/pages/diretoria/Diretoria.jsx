// Telas da diretoria (celular, dentro e fora do hospital via Tailscale).
// Só consulta. O backend só deixa o perfil diretoria acessar /auth e /diretoria
// (deps.barrar_diretoria_fora_da_area) -- esconder aqui é conveniência.
import { useCallback, useEffect, useRef, useState } from "react";
import { mensagemErro, painelDiretoria, pacientesDiretoria, pushTeste } from "../../services/api";
import { ativarPush, desativarPush, situacaoPush } from "../../services/push";
import ResumoMes from "./ResumoMes";
import { Barras, DIAS_SEMANA, Icone, ListaBarras, MESES, dataBR, fmt, pct, procedenciasFormatadas, rotuloProcedencia, useVoltarFecha } from "./pecas";
import "./Diretoria.css";

const ABAS = [
  { id: "hoje", rotulo: "Hoje", titulo: "Hoje no hospital" },
  { id: "pacientes", rotulo: "Pacientes", titulo: "Pacientes" },
  { id: "volume", rotulo: "Volume", titulo: "Volume de atendimentos" },
];
const ATUALIZA_MS = 60000;
const VELHO_MS = 30000; // voltou pro app depois disso: busca de novo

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

const hhmm = (d) => d.toTimeString().slice(0, 5);

// ── Peças ────────────────────────────────────────────────────────────────────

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

// Dados na tela, mas a última atualização falhou: avisa que são antigos.
function FaixaSemConexao({ erro, atualizadoEm, onTentar }) {
  if (!erro || !atualizadoEm) return null;
  return (
    <div className="dr-faixa" role="status">
      <span>Sem conexão. Mostrando os dados das {hhmm(atualizadoEm)}.</span>
      <button onClick={onTentar}>Tentar</button>
    </div>
  );
}

// Busca o painel; atualiza sozinho a cada minuto (se `automatico`), ao voltar
// pro app e quando `recarga` muda (botão atualizar / puxar pra baixo).
function usePainel(periodo, automatico, recarga) {
  const [dados, setDados] = useState(null);
  const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(false);
  const atualizadoEm = useRef(null);
  const seq = useRef(0); // resposta do período anterior não entra no novo

  const carregar = useCallback(async () => {
    const n = ++seq.current;
    setCarregando(true);
    try {
      const res = await painelDiretoria(periodo);
      if (n !== seq.current) return;
      atualizadoEm.current = new Date();
      setDados(res.data);
      setErro("");
    } catch (err) {
      if (n === seq.current) setErro(mensagemErro(err, "Não foi possível carregar. Confira a conexão (Tailscale ligado?)."));
    } finally {
      if (n === seq.current) setCarregando(false);
    }
  }, [periodo]);

  useEffect(() => {
    setDados(null);
    atualizadoEm.current = null;
    carregar();
    if (!automatico) return undefined;
    const t = setInterval(() => { if (document.visibilityState === "visible") carregar(); }, ATUALIZA_MS);
    return () => clearInterval(t);
  }, [carregar, automatico]);

  // No iPhone o app fica "congelado" em segundo plano: ao voltar, os números
  // podem ter horas. Busca de novo assim que a tela aparece.
  useEffect(() => {
    function aoVoltar() {
      const ultimo = atualizadoEm.current;
      if (document.visibilityState === "visible" && (!ultimo || Date.now() - ultimo > VELHO_MS)) carregar();
    }
    document.addEventListener("visibilitychange", aoVoltar);
    window.addEventListener("pageshow", aoVoltar);
    return () => {
      document.removeEventListener("visibilitychange", aoVoltar);
      window.removeEventListener("pageshow", aoVoltar);
    };
  }, [carregar]);

  useEffect(() => { if (recarga) carregar(); }, [recarga]); // eslint-disable-line react-hooks/exhaustive-deps

  return { dados, erro, carregar, carregando, atualizadoEm: atualizadoEm.current };
}

// Puxar a tela pra baixo no topo = atualizar (o app da tela inicial do iPhone
// não tem o "puxar pra atualizar" do Safari).
function usePuxarParaAtualizar(onAtualizar, ativo) {
  const [puxado, setPuxado] = useState(0);
  const inicio = useRef(null);
  const puxadoRef = useRef(0);
  useEffect(() => {
    if (!ativo) return undefined;
    const LIMITE = 70;
    function comeca(e) { inicio.current = window.scrollY <= 0 ? e.touches[0].clientY : null; }
    function move(e) {
      if (inicio.current === null) return;
      const d = Math.max(0, Math.min(110, (e.touches[0].clientY - inicio.current) * 0.6));
      puxadoRef.current = d;
      setPuxado(d);
    }
    function solta() {
      if (inicio.current !== null && puxadoRef.current >= LIMITE) onAtualizar();
      inicio.current = null;
      puxadoRef.current = 0;
      setPuxado(0);
    }
    window.addEventListener("touchstart", comeca, { passive: true });
    window.addEventListener("touchmove", move, { passive: true });
    window.addEventListener("touchend", solta);
    window.addEventListener("touchcancel", solta);
    return () => {
      window.removeEventListener("touchstart", comeca);
      window.removeEventListener("touchmove", move);
      window.removeEventListener("touchend", solta);
      window.removeEventListener("touchcancel", solta);
    };
  }, [onAtualizar, ativo]);
  return puxado;
}

function ForaDoMunicipio({ fora, total, titulo }) {
  return (
    <section className="dr-cartao">
      <div className="dr-cartao-topo">
        <h2>{titulo}</h2>
        <span className="dr-sub">{pct(fora.total, total)} do total</span>
      </div>
      <span className="dr-numero">{fmt(fora.total)}</span>
      {fora.total > 0 ? <ListaBarras itens={fora.cidades} /> : <p className="dr-sub">Nenhum atendimento de outro município.</p>}
      {fora.cidade_nao_informada > 0 && (
        <span className="dr-sub">{fmt(fora.cidade_nao_informada)} sem cidade no cadastro (não entram na conta).</span>
      )}
    </section>
  );
}

// ── Aba Hoje ─────────────────────────────────────────────────────────────────

function Notificacoes() {
  const [estado, setEstado] = useState(null);
  const [ocupado, setOcupado] = useState(false);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    situacaoPush().then(setEstado).catch(() => setEstado({ disponivel: false }));
  }, []);
  if (!estado?.disponivel) return null;

  async function alternar() {
    setOcupado(true);
    setMsg("");
    try {
      if (estado.ativo) {
        await desativarPush();
        setEstado({ ...estado, ativo: false });
      } else if (await ativarPush()) {
        setEstado({ ...estado, ativo: true });
        await pushTeste();
        setMsg("Pronto. Mandamos uma notificação de teste.");
      } else {
        setMsg("O iPhone não deixou. Libere em Ajustes › Notificações › HMPCF.");
      }
    } catch (err) {
      setMsg(mensagemErro(err, "Não foi possível mudar as notificações agora."));
    } finally {
      setOcupado(false);
    }
  }

  return (
    <section className="dr-cartao">
      <h2>Notificações</h2>
      <span className="dr-sub">Avisa no celular quando o movimento do dia passar bem da média do mesmo dia da semana.</span>
      <button className={estado.ativo ? "dr-botao-sec" : "dr-botao dr-botao-largo"} disabled={ocupado} onClick={alternar}>
        {ocupado ? "…" : estado.ativo ? "Desligar notificações" : "Ligar notificações"}
      </button>
      {msg && <span className="dr-sub">{msg}</span>}
    </section>
  );
}

function AbaHoje({ recarga }) {
  const { dados, erro, carregar, atualizadoEm } = usePainel("hoje", true, recarga);
  if (!dados) return <Carregando erro={erro} onTentar={carregar} />;
  const d = dados.destaques;
  const agora = new Date(dados.gerado_em);
  const horaAgora = agora.getHours();
  const inicioPlantao = d.plantao_inicio ? d.plantao_inicio.slice(11, 16) : "";
  const turno = d.plantao_turno === "DIURNO" ? "diurno" : "noturno";
  const totalProc = dados.procedencias.reduce((s, p) => s + p.total, 0);
  const diaSemana = DIAS_SEMANA[agora.getDay()];
  const media = d.dia_semana?.media;

  return (
    <>
      <FaixaSemConexao erro={erro} atualizadoEm={atualizadoEm} onTentar={carregar} />
      <p className="dr-sub">
        {diaSemana}, {agora.getDate()} de {MESES[agora.getMonth()]} · atualizado às {hhmm(agora)}
      </p>

      <section className="dr-cartao">
        <span className="dr-rotulo">Atendimentos hoje</span>
        <div className="dr-numero-linha">
          <span className="dr-numero-grande">{fmt(d.hoje)}</span>
          {media != null
            ? <Variacao atual={d.hoje} anterior={media} sufixo="vs média" />
            : <Variacao atual={d.hoje} anterior={d.ontem_mesma_hora} sufixo="vs ontem" />}
        </div>
        {media != null && (
          <span className="dr-sub">
            Média até esta hora nas últimas {d.dia_semana.semanas} {diaSemana}s:{" "}
            {media.toLocaleString("pt-BR", { maximumFractionDigits: 1 })}
          </span>
        )}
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
        <div className="dr-cartao-topo"><h2>Movimento por hora</h2><span className="dr-sub">toque numa barra</span></div>
        <Barras destaque={horaAgora} itens={dados.horas.map((h) => ({
          titulo: `${String(h.hora).padStart(2, "0")}h`, valor: h.media, apagada: h.hora > horaAgora,
        }))} />
        <div className="dr-eixo"><span>00h</span><span>06h</span><span>12h</span><span>18h</span><span>23h</span></div>
      </section>

      {d.hoje > 0 && <ForaDoMunicipio fora={dados.fora_municipio} total={d.hoje} titulo="De fora de Extremoz hoje" />}

      <section className="dr-cartao">
        <h2>Procedência hoje</h2>
        {totalProc ? <ListaBarras itens={procedenciasFormatadas(dados.procedencias).slice(0, 6)} /> : <p className="dr-sub">Nenhum atendimento ainda.</p>}
      </section>

      <Notificacoes />
    </>
  );
}

// ── Aba Pacientes ────────────────────────────────────────────────────────────

const ROTULO_FONTE = { sistema: "Sistema", planilha: "Planilha" };

function ChipFontes({ fontes }) {
  if (fontes.length > 1) return <span className="dr-chip dr-chip-ambos">Sistema + planilha</span>;
  return <span className={`dr-chip dr-chip-${fontes[0]}`}>{ROTULO_FONTE[fontes[0]]}</span>;
}

// Procedência da entrada: "Normal" discreto; só exceção (SAMU, UBS…) vira selo.
// Só entradas do sistema têm procedência (planilha antiga não tem).
function ProcedenciaEntrada({ valor }) {
  if (!valor) return null;
  const r = rotuloProcedencia(valor);
  if (r === "Normal") return <span className="dr-proc-normal">Normal</span>;
  return <span className="dr-chip dr-chip-proc">{r}</span>;
}

const ENTRADAS_POR_VEZ = 20;

function Ficha({ pessoa, onVoltar }) {
  const anos = idade(pessoa.nascimento);
  // Muitas entradas: mostra as mais recentes e o resto sob demanda.
  const [mostrar, setMostrar] = useState(ENTRADAS_POR_VEZ);
  const visiveis = pessoa.entradas.slice(0, mostrar);
  const faltam = pessoa.entradas.length - visiveis.length;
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
        {visiveis.map((e, i) => (
          <div key={i} className="dr-entrada">
            <span className="dr-entrada-texto">
              <strong>{dataBR(e.data)}</strong>
              <span className="dr-sub">{e.hora ? `às ${e.hora}` : "sem hora"}</span>
              {e.pelo_nome && <span className="dr-pelo-nome">Achada pelo nome (planilha sem CPF)</span>}
            </span>
            <span className="dr-entrada-selos">
              <ProcedenciaEntrada valor={e.procedencia} />
              <ChipFontes fontes={e.fontes} />
            </span>
          </div>
        ))}
      </section>
      {faltam > 0 && (
        <button className="dr-botao-sec dr-botao-largo dr-carregar-mais" onClick={() => setMostrar((n) => n + ENTRADAS_POR_VEZ)}>
          Carregar mais ({fmt(Math.min(faltam, ENTRADAS_POR_VEZ))} de {fmt(faltam)} restantes)
        </button>
      )}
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
  const rolagem = useRef(0);
  const tipo = criterio(q.trim());

  // Deslizar da borda (voltar do iPhone) fecha a ficha e volta pra lista,
  // na mesma posição da rolagem.
  const fechar = useCallback(() => {
    setAberta(null);
    requestAnimationFrame(() => window.scrollTo(0, rolagem.current));
  }, []);
  useVoltarFecha(!!aberta, fechar);

  function abrir(p) {
    rolagem.current = window.scrollY;
    setAberta(p);
    window.scrollTo(0, 0);
  }

  async function buscar(e) {
    e.preventDefault();
    if (!tipo) {
      setErro("Digite pelo menos 3 letras do nome, o CPF (11 números) ou o SUS (15).");
      return;
    }
    document.activeElement?.blur(); // fecha o teclado e mostra o resultado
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

  if (aberta) return <Ficha pessoa={aberta} onVoltar={fechar} />;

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
              <button key={i} className="dr-resultado" onClick={() => abrir(p)}>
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
                <span className="dr-resultado-qtd"><strong>{fmt(p.total)}</strong><span>{p.total === 1 ? "entrada" : "entradas"}</span></span>
              </button>
            );
          })}
        </>
      )}
    </>
  );
}

// ── Aba Volume ───────────────────────────────────────────────────────────────

function AbaVolume({ recarga, onResumo }) {
  const [modo, setModo] = useState("30d");
  const { dados, erro, carregar, atualizadoEm } = usePainel(modo, false, recarga);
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
          <FaixaSemConexao erro={erro} atualizadoEm={atualizadoEm} onTentar={carregar} />
          <section className="dr-cartao">
            <div className="dr-cartao-topo">
              <h2>{porMes ? "Últimos 12 meses" : "Últimos 30 dias"}</h2>
              <span className="dr-sub">média {fmt(dados.resumo.media_dia)}/dia</span>
            </div>
            <Barras altura={120} destaque={dados.serie.length - 1} itens={dados.serie.map((s) => {
              const [a, m, d] = s.chave.split("-");
              return porMes
                ? { titulo: `${MESES[+m - 1]}/${a}`, valor: s.total, fantasma: s.ano_anterior, tituloFantasma: `${MESES[+m - 1]}/${+a - 1}` }
                : { titulo: `${+d}/${+m}`, valor: s.total };
            })} />
            <div className="dr-eixo">
              {porMes
                ? dados.serie.map((s) => <span key={s.chave}>{MESES[+s.chave.split("-")[1] - 1][0]}</span>)
                : [0, Math.floor(dados.serie.length / 2), dados.serie.length - 1].map((n) => {
                  const [, m, d] = (dados.serie[n]?.chave || "--").split("-");
                  return <span key={n}>{+d}/{+m}</span>;
                })}
            </div>
            {porMes && (
              <div className="dr-legenda">
                <span><i className="dr-leg-atual" /> últimos 12 meses</span>
                <span><i className="dr-leg-fantasma" /> mesmo mês, ano anterior</span>
              </div>
            )}
            <div className="dr-grade-2 dr-resumo">
              <div><span className="dr-sub">Atendimentos</span><strong>{fmt(dados.resumo.total)}</strong></div>
              <div>
                <span className="dr-sub">Pacientes diferentes{dados.resumo.pacientes_unicos_so_sistema && " (só sistema)"}</span>
                <strong>{fmt(dados.resumo.pacientes_unicos)}</strong>
              </div>
            </div>
            {porMes && <span className="dr-sub">Antes do sistema, os números vêm das planilhas da recepção.</span>}
          </section>

          <Comparacao d={dados.destaques} geradoEm={dados.gerado_em} />

          <ForaDoMunicipio fora={dados.fora_municipio} total={dados.resumo.total}
            titulo={porMes ? "De fora de Extremoz (12 meses)" : "De fora de Extremoz (30 dias)"} />

          <section className="dr-cartao">
            <h2>Faixa etária</h2>
            <ListaBarras itens={dados.faixas} />
          </section>

          <section className="dr-cartao">
            <h2>Bairros com mais atendimentos</h2>
            <ListaBarras itens={dados.bairros} />
          </section>

          <section className="dr-cartao">
            <h2>Procedência</h2>
            <ListaBarras itens={procedenciasFormatadas(dados.procedencias).slice(0, 6)} />
          </section>

          <button className="dr-botao dr-botao-largo" onClick={onResumo}>
            <Icone nome="documento" /> Resumo do mês (PDF)
          </button>
        </>
      )}
    </>
  );
}

export function Comparacao({ d, geradoEm }) {
  const hoje = new Date(geradoEm); // relógio do servidor, não o do celular
  const ano = hoje.getFullYear();
  const linhas = [
    { rotulo: `${MESES[hoje.getMonth()]}/${ano}`, valor: d.mes, classe: "" },
    { rotulo: `${MESES[(hoje.getMonth() + 11) % 12]}/${hoje.getMonth() === 0 ? ano - 1 : ano}`, valor: d.mes_anterior_parcial, classe: "dr-comp-anterior" },
    { rotulo: `${MESES[hoje.getMonth()]}/${ano - 1}`, valor: d.mes_ano_anterior_parcial, classe: "dr-comp-ano" },
  ];
  const max = Math.max(1, ...linhas.map((l) => l.valor || 0));
  return (
    <section className="dr-cartao">
      <h2>Este mês comparado</h2>
      <span className="dr-sub">Todos contados do dia 1 até o dia {hoje.getDate()}, na mesma hora.</span>
      <div className="dr-comp-linhas">
        {linhas.map((l, i) => (
          <div key={l.rotulo} className={`dr-comp-linha ${l.classe}`}>
            <span className="dr-comp-rotulo">{l.rotulo}</span>
            <span className="dr-comp-trilho"><span style={{ width: `${((l.valor || 0) / max) * 100}%` }} /></span>
            <span className="dr-comp-valor">{fmt(l.valor)}</span>
            {i > 0 && <Variacao atual={d.mes} anterior={l.valor} sufixo="" />}
          </div>
        ))}
      </div>
    </section>
  );
}

// ── App ──────────────────────────────────────────────────────────────────────

// embutido: no computador, dentro do menu do sistema -- sem o "Sair" próprio
// (fica no menu do nome) e com as seções em cima em vez do rodapé do celular.
export default function Diretoria({ usuario, onSair, embutido = false }) {
  const [aba, setAbaState] = useState(() => {
    const salva = sessionStorage.getItem("hmpcf_diretoria_aba");
    return ABAS.some((a) => a.id === salva) ? salva : "hoje";
  });
  const [recarga, setRecarga] = useState(0);
  const [girando, setGirando] = useState(false);
  const [resumo, setResumo] = useState(false);
  const fecharResumo = useCallback(() => setResumo(false), []);
  useVoltarFecha(resumo, fecharResumo);

  useEffect(() => {
    if (embutido) return undefined;
    const anterior = document.title;
    document.title = "HMPCF — Diretoria";
    return () => { document.title = anterior; };
  }, [embutido]);

  function setAba(id) {
    sessionStorage.setItem("hmpcf_diretoria_aba", id);
    setAbaState(id);
    window.scrollTo(0, 0);
  }
  const atualizar = useCallback(() => {
    setRecarga((n) => n + 1);
    setGirando(true);
    setTimeout(() => setGirando(false), 700);
  }, []);
  const podeAtualizar = aba !== "pacientes" && !resumo;
  const puxado = usePuxarParaAtualizar(atualizar, podeAtualizar);
  const atual = ABAS.find((a) => a.id === aba);

  return (
    <div className={`dr-app${embutido ? " dr-embutido" : ""}`}>
      <header className="dr-topo">
        <div>
          <span className="dr-hospital">Hosp. Mun. Pres. Café Filho</span>
          <h1>{resumo ? "Resumo do mês" : atual.titulo}</h1>
        </div>
        <div className="dr-topo-botoes">
          {podeAtualizar && (
            <button className={`dr-sair${girando ? " dr-girando" : ""}`} onClick={atualizar} aria-label="Atualizar" title="Atualizar">
              <Icone nome="atualizar" />
            </button>
          )}
          {!embutido && (
            <button className="dr-sair" onClick={onSair} aria-label={`Sair (${usuario.username})`} title="Sair">
              <Icone nome="sair" />
            </button>
          )}
        </div>
      </header>

      {puxado > 0 && (
        <div className="dr-puxar" style={{ height: puxado }} aria-hidden="true">
          <span style={{ transform: `rotate(${puxado * 3}deg)`, opacity: Math.min(1, puxado / 70) }}>
            <Icone nome="atualizar" />
          </span>
        </div>
      )}

      <main className="dr-conteudo">
        {resumo ? <ResumoMes onVoltar={fecharResumo} /> : (
          <>
            {aba === "hoje" && <AbaHoje recarga={recarga} />}
            {aba === "pacientes" && <AbaPacientes />}
            {aba === "volume" && <AbaVolume recarga={recarga} onResumo={() => { setResumo(true); window.scrollTo(0, 0); }} />}
          </>
        )}
      </main>

      <nav className="dr-abas" aria-label="Seções">
        {ABAS.map((a) => (
          <button key={a.id} className={aba === a.id && !resumo ? "ativo" : ""} aria-current={aba === a.id ? "page" : undefined}
            onClick={() => { if (resumo) fecharResumo(); setAba(a.id); }}>
            <span className="dr-abas-icone"><Icone nome={a.id} /></span>
            {a.rotulo}
          </button>
        ))}
      </nav>
    </div>
  );
}
