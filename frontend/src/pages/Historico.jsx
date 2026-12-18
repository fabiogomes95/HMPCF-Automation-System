import { Fragment, useState, useEffect, useCallback, useRef } from "react";
import {
  buscarPacientesAgrupados,
  listarAtendimentosPorPaciente,
} from "../services/api";
import { formatCPF, formatCNS } from "../utils";
import EstadoVazio from "../components/ui/EstadoVazio";
import "./Historico.css";


function formatData(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return `${String(d.getDate()).padStart(2,"0")}/${String(d.getMonth()+1).padStart(2,"0")}/${d.getFullYear()}`;
}

function formatHora(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return `${String(d.getHours()).padStart(2,"0")}:${String(d.getMinutes()).padStart(2,"0")}`;
}

const DIA_SEMANA = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
function diaSemana(iso) {
  return iso ? DIA_SEMANA[new Date(iso).getDay()] : "";
}

function formatDtnasc(dtnasc) {
  if (!dtnasc || dtnasc.length !== 8) return "—";
  return `${dtnasc.slice(6, 8)}/${dtnasc.slice(4, 6)}/${dtnasc.slice(0, 4)}`;
}

export default function Historico({ onNavigate }) {
  const [items, setItems]         = useState([]);
  const [total, setTotal]         = useState(0);
  const [pages, setPages]         = useState(1);
  const [page, setPage]           = useState(1);
  const [busca, setBusca]         = useState("");
  const [loading, setLoading]     = useState(false);
  const [pacienteExpandido, setPacienteExpandido] = useState(null);
  const [histPac, setHistPac]     = useState({});
  const [erroBusca, setErroBusca] = useState("");
  const debounceRef = useRef(null);
  // Só a busca mais recente atualiza a lista: uma resposta atrasada de um
  // termo anterior não pode sobrescrever o resultado do termo atual.
  const buscaSeqRef = useRef(0);
  const buscaRef    = useRef(null);

  const carregar = useCallback(async (pg, q) => {
    const seq = ++buscaSeqRef.current;
    setErroBusca("");
    if (!q || q.trim().length < 3) {
      setItems([]);
      setTotal(0);
      setPages(1);
      setPacienteExpandido(null);
      setHistPac({});
      return;
    }
    setLoading(true);
    setPacienteExpandido(null);
    setHistPac({});
    try {
      const res = await buscarPacientesAgrupados(q, pg);
      if (seq !== buscaSeqRef.current) return;
      setItems(res.data.items);
      setTotal(res.data.total);
      setPages(res.data.pages);
    } catch {
      if (seq !== buscaSeqRef.current) return;
      // Erro não é "nenhum resultado": a recepção concluiria que o paciente
      // não tem cadastro e faria um novo.
      setItems([]);
      setTotal(0);
      setErroBusca("Não foi possível buscar agora. Confira a conexão e tente de novo.");
    } finally {
      if (seq === buscaSeqRef.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    buscaRef.current?.focus();
  }, []);

  // Carrega histórico do paciente ao expandir
  useEffect(() => {
    if (pacienteExpandido === null) return;
    const pid = pacienteExpandido;
    if (histPac[pid]?.loaded) return;

    setHistPac(prev => ({ ...prev, [pid]: { items: [], total: 0, loading: true, loaded: false } }));
    listarAtendimentosPorPaciente(pid, 1, 50)
      .then(res => setHistPac(prev => ({
        ...prev,
        [pid]: { items: res.data.items, total: res.data.total, loading: false, loaded: true },
      })))
      // loaded: false -> fechar e abrir de novo tenta outra vez.
      .catch(() => setHistPac(prev => ({
        ...prev,
        [pid]: { items: [], total: 0, loading: false, loaded: false, erro: true },
      })));
  }, [pacienteExpandido]); // eslint-disable-line react-hooks/exhaustive-deps

  function handleBusca(e) {
    const v = e.target.value;
    setBusca(v);
    setPage(1);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => carregar(1, v), 350);
  }

  function irPagina(pg) {
    setPage(pg);
    setPacienteExpandido(null);
    carregar(pg, busca);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function toggleExpandido(pacienteId) {
    setPacienteExpandido(prev => (prev === pacienteId ? null : pacienteId));
  }

  const textoVazio = erroBusca
    ? { titulo: "Não foi possível buscar", texto: erroBusca }
    : busca.trim().length >= 3
      ? { titulo: `Nenhum paciente encontrado para "${busca.trim()}"`, texto: "Confira a grafia ou busque pelo CPF ou cartão do SUS." }
      : { titulo: "Busque um paciente", texto: "Digite pelo menos 3 letras do nome, ou o CPF, ou o cartão do SUS." };

  return (
    <div className="pg">
      <div className="pg-topo">
        <div>
          <h2 className="pg-titulo">Histórico de pacientes</h2>
          <p className="pg-subtitulo">
            {busca.trim().length >= 3 && !loading
              ? `${total.toLocaleString("pt-BR")} paciente${total !== 1 ? "s" : ""} encontrado${total !== 1 ? "s" : ""}`
              : "Em que dias cada paciente deu entrada no sistema."}
          </p>
        </div>
        <input
          ref={buscaRef}
          className="pg-input hist-busca"
          type="search"
          placeholder="Nome, CPF ou cartão do SUS"
          aria-label="Buscar paciente por nome, CPF ou cartão do SUS"
          value={busca}
          onChange={handleBusca}
          autoComplete="off"
        />
      </div>

      <div className={`pg-tabela-caixa${loading ? " pg-carregando" : ""}`}>
        {items.length === 0 ? (
          <EstadoVazio titulo={loading ? "Buscando…" : textoVazio.titulo} texto={loading ? "" : textoVazio.texto} />
        ) : (
          <table className="pg-tabela hist-tabela">
            <thead>
              <tr>
                <th>Paciente</th>
                <th>CPF</th>
                <th className="hist-opcional">Cartão SUS</th>
                <th className="hist-num hist-opcional">Entradas</th>
                <th>Última entrada</th>
                <th aria-hidden="true"></th>
              </tr>
            </thead>
            <tbody>
              {items.map(pac => {
                const pid  = pac.paciente_id;
                const hp   = histPac[pid];
                const isExp = pacienteExpandido === pid;

                return (
                  <Fragment key={pid}>
                    {/* Linha do paciente: clique ou Enter abre os atendimentos */}
                    <tr
                      className={`hist-linha${isExp ? " aberta" : ""}`}
                      onClick={() => toggleExpandido(pid)}
                      onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggleExpandido(pid); } }}
                      tabIndex={0}
                      aria-expanded={isExp}
                    >
                      <td className="pg-forte">{pac.nome || "—"}</td>
                      <td className="hist-doc">{pac.num_cpf ? formatCPF(pac.num_cpf) : <span className="pg-mudo">—</span>}</td>
                      <td className="hist-doc hist-opcional">{pac.cns ? formatCNS(pac.cns) : <span className="pg-mudo">—</span>}</td>
                      <td className="hist-num hist-opcional">{pac.total_entradas}</td>
                      <td>{pac.ultima_data ? formatData(pac.ultima_data) : "—"}</td>
                      <td className="hist-seta" aria-hidden="true">{isExp ? "▴" : "▾"}</td>
                    </tr>

                    {isExp && (
                      <tr className="hist-detalhe">
                        <td colSpan={6}>
                          <div className="hist-detalhe-corpo">
                            {/* Dados do paciente uma vez só (antes repetiam em cada linha) */}
                            <dl className="hist-dados">
                              <div><dt>CPF</dt><dd>{pac.num_cpf ? formatCPF(pac.num_cpf) : "—"}</dd></div>
                              <div><dt>Cartão SUS</dt><dd>{pac.cns ? formatCNS(pac.cns) : "—"}</dd></div>
                              <div><dt>Nascimento</dt><dd>{formatDtnasc(pac.dtnasc)}</dd></div>
                              <div><dt>Entradas</dt><dd>{pac.total_entradas}</dd></div>
                            </dl>

                            {!hp || hp.loading ? (
                              <p className="pg-mudo hist-aviso">Carregando atendimentos…</p>
                            ) : hp.erro ? (
                              <div className="pg-mensagem pg-mensagem-erro">
                                Não foi possível carregar os atendimentos deste paciente. Feche e abra de novo para tentar outra vez.
                              </div>
                            ) : hp.total === 0 ? (
                              <p className="pg-mudo hist-aviso">Sem atendimentos registrados.</p>
                            ) : (
                              <table className="hist-atendimentos">
                                <thead>
                                  <tr>
                                    <th>Data</th>
                                    <th>Hora</th>
                                    <th className="hist-opcional">Registro</th>
                                    <th>Procedência</th>
                                    <th className="hist-num hist-opcional">Nº interno</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {hp.items.map(ha => (
                                    <tr key={ha.id}>
                                      <td>{formatData(ha.data_atendimento)} <span className="pg-mudo">{diaSemana(ha.data_atendimento)}</span></td>
                                      <td>{formatHora(ha.data_atendimento)}</td>
                                      <td className="hist-opcional">{ha.registro ?? <span className="pg-mudo">—</span>}</td>
                                      <td>
                                        {/* Destaque por exceção: NORMAL fica sem selo */}
                                        {ha.procedencia && ha.procedencia !== "NORMAL"
                                          ? <span className="pg-selo">{ha.procedencia === "OBS" ? "UBS" : ha.procedencia}</span>
                                          : <span className="pg-mudo">Normal</span>}
                                      </td>
                                      <td className="hist-num pg-mudo hist-opcional">#{ha.id}</td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            )}
                            {hp && hp.total > hp.items?.length && (
                              <p className="pg-dica">Mostrando os {hp.items.length} mais recentes de {hp.total}.</p>
                            )}

                            <div className="hist-rodape">
                              <span className="pg-mudo">
                                Para abrir na recepção, vá para <strong>Recepção</strong> e digite o CPF
                                {pac.num_cpf ? <> <strong>{formatCPF(pac.num_cpf)}</strong></> : " ou o cartão do SUS"}.
                              </span>
                              <button
                                className="pg-botao pg-botao-primario pg-botao-pequeno"
                                onClick={e => { e.stopPropagation(); onNavigate("recepcao"); }}
                              >
                                Ir para Recepção
                              </button>
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {pages > 1 && (
        <div className="pg-paginacao">
          <button className="pg-botao pg-botao-pequeno" onClick={() => irPagina(page - 1)} disabled={page <= 1}>← Anterior</button>
          <span>Página {page} de {pages}</span>
          <button className="pg-botao pg-botao-pequeno" onClick={() => irPagina(page + 1)} disabled={page >= pages}>Próxima →</button>
        </div>
      )}
    </div>
  );
}
