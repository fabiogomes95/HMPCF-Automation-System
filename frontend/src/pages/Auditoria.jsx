// Tela da auditoria: quem criou, editou, excluiu ou consultou.
import { useEffect, useState } from "react";
import api from "../services/api";
import "./Auditoria.css";
import EstadoVazio from "../components/ui/EstadoVazio";
import { formatDataHora } from "../utils";

const LABEL_ACAO = {
  criar: "Criou", atualizar: "Editou", remover: "Removeu",
  consultar: "Consultou", buscar_doc: "Buscou por CPF/SUS",
  relogio_pc: "Relógio do PC errado",
};
const LABEL_RECURSO = { paciente: "Paciente", atendimento: "Atendimento", usuario: "Usuário", planilha: "Planilha do dia", psicologia: "Psicologia", psicologia_mes: "Psicologia (lista do mês)", psicologia_paciente: "Psicologia (paciente)" };

// Tom do selo por ação: consulta neutra, criar/editar no acento, remover em vermelho
const SELO_ACAO = { criar: " pg-selo-marca", atualizar: " pg-selo-marca", remover: " pg-selo-erro", relogio_pc: " pg-selo-alerta" };

// Nomes das colunas do banco como a equipe conhece
const LABEL_CAMPO = {
  nome: "Nome", nome_social: "Nome social", dtnasc: "Nascimento", sexo: "Sexo", raca: "Raça/cor",
  civil: "Estado civil", maepcn: "Nome da mãe", responsavel: "Responsável", ocupacao: "Ocupação",
  num_cpf: "CPF", cns: "Cartão SUS", sem_documento: "Sem documento",
  logpcn: "Endereço", co_lograd: "Tipo de logradouro", numpcn: "Número", bairro_pcnte: "Bairro",
  ceppcn: "CEP", cidade: "Cidade", estado: "UF", ibge: "Código IBGE",
  ddtel_pcnte: "DDD", tel_pcnte: "Telefone", nacionalidade: "Nacionalidade", naturalidade: "Naturalidade",
  data_atendimento: "Data/hora", registro: "Registro", procedencia: "Procedência", idade: "Idade",
  classificacao_risco: "Classificação de risco", hipotese_diagnostica: "Hipótese diagnóstica",
  historia_clinica: "História clínica", observacoes: "Observações", paciente_id: "Paciente",
  username: "Login", role: "Perfil", ativo: "Ativo", senha: "Senha", tipo: "Tipo", nome_exibicao: "Nome de exibição", observacao: "Observação",
  plantao_diurno: "Plantão diurno", plantao_noturno: "Plantão noturno",
  ordem_planilha: "Ordem", ordem_automatica: "Voltou à ordem automática", hora_planilha: "Hora",
};
const nomeCampo = (c) => LABEL_CAMPO[c] ?? c;
// Na planilha o "id" é o dia do plantão (AAAAMMDD)
// De qual computador veio. Fora do hospital (Tailscale) é a exceção, em destaque.
function Origem({ ip }) {
  if (!ip) return "—";
  if (ip === "127.0.0.1" || ip === "::1") return "Servidor";
  const [a, b] = ip.split(".").map(Number);
  if ((a === 100 && b >= 64 && b <= 127) || ip.startsWith("fd7a:")) {
    return <span className="pg-selo pg-selo-alerta" title={ip}>Fora do hospital</span>;
  }
  return ip;
}

function idRegistro(log) {
  const id = String(log.recurso_id);
  if (log.recurso === "psicologia_mes") return `${id.slice(4)}/${id.slice(0, 4)}`;
  return log.recurso === "planilha" && id.length === 8 ? `${id.slice(6)}/${id.slice(4, 6)}/${id.slice(0, 4)}` : `#${id}`;
}
const RESUMO_CAMPOS = 4;

// Muitos campos: mostra os primeiros + "+N" (lista inteira no title e ao clicar)
function CamposAlterados({ campos }) {
  const [aberto, setAberto] = useState(false);
  if (!campos?.length) return "—";
  const nomes = campos.map(nomeCampo);
  if (nomes.length <= RESUMO_CAMPOS || aberto) return nomes.join(", ");
  return (
    <span title={nomes.join(", ")}>
      {nomes.slice(0, RESUMO_CAMPOS - 1).join(", ")}{" "}
      <button type="button" className="aud-mais" onClick={() => setAberto(true)}>
        +{nomes.length - (RESUMO_CAMPOS - 1)} campos
      </button>
    </span>
  );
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
              <option value="planilha">Planilha</option>
              <option value="psicologia">Psicologia</option>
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
              <option value="relogio_pc">Relógio do PC errado</option>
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
                    <th>Computador</th>
                  </tr>
                </thead>
                <tbody>
                  {logs.map((log, i) => (
                    <tr key={i}>
                      <td className="pg-mudo aud-data">{formatDataHora(log.criado_em)}</td>
                      <td className="pg-forte">
                        {log.usuario_username}
                        {log.usuario_tipo === "pc" && <span className="aud-tipo" title="Login de PC de setor">PC</span>}
                      </td>
                      <td>
                        <span className={`pg-selo aud-acao${SELO_ACAO[log.acao] ?? ""}`}>
                          {LABEL_ACAO[log.acao] ?? log.acao}
                        </span>
                      </td>
                      <td className="aud-registro">{LABEL_RECURSO[log.recurso] ?? log.recurso} <span className="pg-mudo">{idRegistro(log)}</span></td>
                      <td className="pg-mudo aud-campos">
                        <CamposAlterados campos={log.campos_alterados} />
                      </td>
                      <td className="pg-mudo aud-data"><Origem ip={log.ip} /></td>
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
