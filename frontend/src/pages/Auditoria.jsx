import { useEffect, useState } from "react";
import api from "../services/api";
import "./Auditoria.css";
import EstadoVazio from "../components/ui/EstadoVazio";

const LABEL_ACAO = {
  criar: "Criou", atualizar: "Editou", remover: "Removeu",
  consultar: "Consultou", buscar_doc: "Buscou por CPF/SUS",
};
const LABEL_RECURSO = { paciente: "Paciente", atendimento: "Atendimento", usuario: "Usuário" };

function formatDataHora(iso) {
  const d = new Date(iso);
  const data = d.toLocaleDateString("pt-BR");
  const hora = d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  return `${data} ${hora}`;
}

export default function Auditoria() {
  const [logs, setLogs]       = useState([]);
  const [total, setTotal]     = useState(0);
  const [page, setPage]       = useState(1);
  const [loading, setLoading] = useState(false);
  const [erro, setErro]       = useState("");
  const [filtroAcao, setFiltroAcao]       = useState("TODOS");
  const [filtroRecurso, setFiltroRecurso] = useState("TODOS");
  const [filtroUsuario, setFiltroUsuario] = useState("");
  const [filtroPaciente, setFiltroPaciente] = useState("");
  const [desde, setDesde]                 = useState("");
  const [ate, setAte]                     = useState("");

  const PAGE_SIZE = 50;

  // Todos os filtros vão pro backend -- filtrar no navegador só pegava a
  // página atual e a paginação ficava errada.
  useEffect(() => {
    setLoading(true);
    setErro("");
    // Filtro mudou de novo antes da resposta: ela é de um filtro antigo e é
    // ignorada (senão a tabela mostraria registros de outro filtro).
    let ativo = true;
    const t = setTimeout(() => {
      const params = new URLSearchParams({ page, page_size: PAGE_SIZE });
      if (filtroRecurso !== "TODOS") params.set("recurso", filtroRecurso);
      if (filtroAcao !== "TODOS") params.set("acao", filtroAcao);
      if (filtroUsuario.trim()) params.set("usuario_username", filtroUsuario.trim());
      if (filtroPaciente.trim()) params.set("paciente_documento", filtroPaciente.trim());
      if (desde) params.set("desde", desde);
      if (ate) params.set("ate", ate);
      api.get(`/auditoria/?${params}`)
        .then(res => {
          if (!ativo) return;
          setLogs(res.data.items);
          setTotal(res.data.total);
        })
        .catch(() => { if (ativo) setErro("Não foi possível carregar os registros de auditoria."); })
        .finally(() => { if (ativo) setLoading(false); });
    }, 300);
    return () => { ativo = false; clearTimeout(t); };
  }, [page, filtroRecurso, filtroAcao, filtroUsuario, filtroPaciente, desde, ate]);

  const totalPaginas = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="pg">
      <div className="pg-topo">
        <div>
          <h2 className="pg-titulo">Auditoria</h2>
          <p className="pg-subtitulo">
            {total.toLocaleString("pt-BR")} registro{total !== 1 ? "s" : ""} · quem criou, editou, removeu ou consultou dados
          </p>
        </div>
      </div>

      <div className="pg-card aud-filtros">
        <div className="pg-campos">
          <label className="pg-campo">
            Recurso
            <select value={filtroRecurso} onChange={e => { setFiltroRecurso(e.target.value); setPage(1); }}>
              <option value="TODOS">Todos</option>
              <option value="paciente">Paciente</option>
              <option value="atendimento">Atendimento</option>
              <option value="usuario">Usuário</option>
            </select>
          </label>
          <label className="pg-campo">
            Ação
            <select value={filtroAcao} onChange={e => { setFiltroAcao(e.target.value); setPage(1); }}>
              <option value="TODOS">Todas</option>
              <option value="criar">Criou</option>
              <option value="atualizar">Editou</option>
              <option value="remover">Removeu</option>
              <option value="consultar">Consultou</option>
              <option value="buscar_doc">Buscou por CPF/SUS</option>
            </select>
          </label>
          <label className="pg-campo" title="Tudo sobre esse paciente: quem consultou, cadastrou, editou e os atendimentos dele">
            Paciente (CPF ou SUS)
            <input value={filtroPaciente} placeholder="Acessos a este paciente" inputMode="numeric" onChange={e => { setFiltroPaciente(e.target.value); setPage(1); }} />
          </label>
          <label className="pg-campo">
            Usuário
            <input value={filtroUsuario} placeholder="Login" onChange={e => { setFiltroUsuario(e.target.value); setPage(1); }} />
          </label>
          <label className="pg-campo">
            De
            <input type="date" value={desde} onChange={e => { setDesde(e.target.value); setPage(1); }} />
          </label>
          <label className="pg-campo">
            Até
            <input type="date" value={ate} onChange={e => { setAte(e.target.value); setPage(1); }} />
          </label>
        </div>
      </div>

      {erro && <div className="pg-mensagem pg-mensagem-erro">{erro}</div>}

      {!erro && (
        <>
          <div className={`pg-tabela-caixa${loading ? " pg-carregando" : ""}`}>
            {logs.length === 0 ? (
              <EstadoVazio
                titulo={loading ? "Carregando…" : "Nenhum registro encontrado"}
                texto={loading ? "" : "Mude ou limpe os filtros para ver mais registros."}
              />
            ) : (
              <table className="pg-tabela">
                <thead>
                  <tr>
                    <th>Data e hora</th>
                    <th>Usuário</th>
                    <th>Ação</th>
                    <th>Registro</th>
                    <th>Campos alterados</th>
                  </tr>
                </thead>
                <tbody>
                  {logs.map((log, i) => (
                    <tr key={i}>
                      <td className="pg-mudo aud-data">{formatDataHora(log.criado_em)}</td>
                      <td className="pg-forte">{log.usuario_username}</td>
                      <td>
                        {/* Destaque por exceção: só a remoção chama atenção */}
                        <span className={`pg-selo aud-acao${log.acao === "remover" ? " pg-selo-erro" : ""}`}>
                          {LABEL_ACAO[log.acao] ?? log.acao}
                        </span>
                      </td>
                      <td>{LABEL_RECURSO[log.recurso] ?? log.recurso} <span className="pg-mudo">#{log.recurso_id}</span></td>
                      <td className="pg-mudo aud-campos">
                        {log.campos_alterados?.length ? log.campos_alterados.join(", ") : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          {totalPaginas > 1 && (
            <div className="pg-paginacao">
              <button className="pg-botao pg-botao-pequeno" disabled={page <= 1} onClick={() => setPage(p => p - 1)}>← Anterior</button>
              <span>Página {page} de {totalPaginas}</span>
              <button className="pg-botao pg-botao-pequeno" disabled={page >= totalPaginas} onClick={() => setPage(p => p + 1)}>Próxima →</button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
