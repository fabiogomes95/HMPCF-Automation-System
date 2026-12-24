// Correção de atendimentos já registrados.
import { useState, useRef } from "react";
import RepetidosMes from "./RepetidosMes";
import {
  buscarPaciente,
  buscarPacientesPorNome,
  listarAtendimentosPorPaciente,
  criarAtendimentoManual,
  editarAtendimentoManual,
  excluirAtendimento,
  mensagemErro,
} from "../services/api";
import { dataLocalISO, horaLocal, isoParaBR, formatCPF, formatCNS, formatDataHora } from "../utils";
import EstadoVazio from "../components/ui/EstadoVazio";
import { procedencias } from "../components/boletim/ProcedenciaSelector";
import "./Correcao.css";
import { confirmar } from "../components/ui/Confirmar";
import { avisar } from "../components/ui/Avisos";
import CampoNumero from "../components/ui/CampoNumero";

function hoje() { return dataLocalISO(); }
function hojeHora() { return horaLocal(); }

const ROTULO_PROCEDENCIA = Object.fromEntries(procedencias.map(p => [p.v, p.label]));

function SelectProcedencia({ value, onChange }) {
  return (
    <select value={value} onChange={e => onChange(e.target.value)}>
      {procedencias.map(p => (
        <option key={p.v} value={p.v}>{p.label}</option>
      ))}
    </select>
  );
}

// Data/hora do atendimento + botão que abre a tela A4 (cadastro completo).
function PainelNovoPacienteA4({ atd, setAtd, onAbrir, texto }) {
  return (
    <div className="pg-campos cor-linha-form">
      <label className="pg-campo">
        Data do atendimento
        <input type="date" value={atd.data} onChange={e => setAtd(p => ({ ...p, data: e.target.value }))} required />
      </label>
      <label className="pg-campo">
        Hora
        <input type="time" value={atd.hora} onChange={e => setAtd(p => ({ ...p, hora: e.target.value }))} required />
      </label>
      <button type="button" className="pg-botao pg-botao-primario" onClick={onAbrir}>{texto} →</button>
    </div>
  );
}

const VAZIO_ATD = () => ({ data: hoje(), hora: hojeHora(), registro: "", procedencia: "NORMAL" });

// podeExcluir: só a TI. Faturamento adiciona e edita, mas não exclui (o backend
// também recusa: DELETE /ti/atendimentos exige perfil TI).
export default function Correcao({ onAbrirA4 = null, podeExcluir = false }) {
  // ── Modo de busca ────────────────────────────────────────────────────────────
  const [modoBusca, setModoBusca]           = useState("doc"); // "doc" | "nome"

  // Busca por documento (CPF/CNS)
  const [docBusca, setDocBusca]             = useState("");

  // Busca por nome
  const [nomeBusca, setNomeBusca]           = useState("");
  const [resultadosNome, setResultadosNome] = useState([]);
  const [buscandoNome, setBuscandoNome]     = useState(false);
  const debounceNome                        = useRef(null);
  // Só a busca por nome mais recente preenche a lista (resposta atrasada de
  // um termo anterior é descartada).
  const buscaNomeSeq                        = useRef(0);
  // Sobe a cada paciente ou busca nova: resposta atrasada não troca a tela.
  const consultaSeq                         = useRef(0);
  const [erroAtendimentos, setErroAtendimentos] = useState(false);

  // Paciente selecionado / estado geral
  const [paciente, setPaciente]             = useState(null);
  const [naoEncontrado, setNaoEncontrado]   = useState(false);
  const [buscando, setBuscando]             = useState(false);
  const [erroBusca, setErroBusca]           = useState("");

  const [atendimentos, setAtendimentos]     = useState([]);

  // Formulário de novo atendimento (paciente existente)
  const [novoAtd, setNovoAtd]               = useState(VAZIO_ATD());
  const [criando, setCriando]               = useState(false);

  // Paciente novo: data/hora do atendimento que vão pra tela A4 (ver abrirA4)
  const [atdA4, setAtdA4]                   = useState(VAZIO_ATD());

  // Edição inline de atendimento
  const [editId, setEditId]                 = useState(null);
  const [editData, setEditData]             = useState("");
  const [editHora, setEditHora]             = useState("");
  const [editRegistro, setEditRegistro]     = useState("");
  const [salvandoEdit, setSalvandoEdit]     = useState(false);

  const aviso = avisar;

  function limparFormNovoPaciente() {
    setAtdA4(VAZIO_ATD());
  }

  // Paciente novo é cadastrado na própria tela A4 (formulário completo, o
  // mesmo da recepção), num atendimento novo com a data/hora escolhidas aqui.
  function abrirA4(documento) {
    if (!onAbrirA4) return;
    if (!atdA4.data || !atdA4.hora) return aviso("Informe data e hora do atendimento.", "erro");
    onAbrirA4({ documento: documento || "", data: isoParaBR(atdA4.data), hora: atdA4.hora });
  }

  function limparResultado() {
    setPaciente(null);
    setNaoEncontrado(false);
    setAtendimentos([]);
    setErroAtendimentos(false);
    setErroBusca("");
    setResultadosNome([]);
  }

  function trocarModo(modo) {
    consultaSeq.current++;
    buscaNomeSeq.current++;
    clearTimeout(debounceNome.current);
    setBuscando(false);
    setBuscandoNome(false);
    setModoBusca(modo);
    limparResultado();
    setDocBusca("");
    setNomeBusca("");
  }

  // Falha aqui não pode virar "nenhum atendimento registrado": a TI acharia
  // que o paciente nunca veio.
  async function recarregarAtendimentos(pacienteId) {
    const seq = consultaSeq.current;
    try {
      const res = await listarAtendimentosPorPaciente(pacienteId, 1, 50);
      if (seq !== consultaSeq.current) return;
      setAtendimentos(res.data.items || []);
      setErroAtendimentos(false);
    } catch {
      if (seq === consultaSeq.current) setErroAtendimentos(true);
    }
  }

  // ── Busca por documento ──────────────────────────────────────────────────────
  async function buscarPorDoc(e) {
    e.preventDefault();
    const doc = docBusca.trim();
    if (!doc) return;
    const seq = ++consultaSeq.current;
    setBuscando(true);
    limparResultado();
    try {
      const res = await buscarPaciente(doc);
      if (seq !== consultaSeq.current) return;
      setPaciente(res.data);
      await recarregarAtendimentos(res.data.id);
    } catch (err) {
      if (seq !== consultaSeq.current) return;
      if (err.response?.status === 404) {
        setNaoEncontrado(true);
        limparFormNovoPaciente();
      } else {
        setErroBusca(mensagemErro(err, "Erro ao buscar paciente."));
      }
    } finally {
      if (seq === consultaSeq.current) setBuscando(false);
    }
  }

  // ── Busca por nome (debounce) ────────────────────────────────────────────────
  function handleNomeBuscaChange(e) {
    const v = e.target.value;
    consultaSeq.current++;
    setBuscando(false);
    setNomeBusca(v);
    setResultadosNome([]);
    setPaciente(null);
    setNaoEncontrado(false);
    setAtendimentos([]);
    setErroBusca("");
    if (debounceNome.current) clearTimeout(debounceNome.current);
    const seq = ++buscaNomeSeq.current;
    if (v.trim().length < 3) {
      setBuscandoNome(false);
      return;
    }
    debounceNome.current = setTimeout(async () => {
      setBuscandoNome(true);
      try {
        // Busca em todos os pacientes, inclusive os que ainda não têm atendimento.
        const res = await buscarPacientesPorNome(v.trim(), 15);
        if (seq !== buscaNomeSeq.current) return;
        setResultadosNome(res.data.items || []);
      } catch (err) {
        if (seq !== buscaNomeSeq.current) return;
        setResultadosNome([]);
        // Sem isso a tela mostraria "Nenhum paciente encontrado" e o botão de
        // cadastrar paciente novo: cadastro duplicado.
        setErroBusca(mensagemErro(err, "Não foi possível buscar agora. Confira a conexão e tente de novo."));
      } finally {
        if (seq === buscaNomeSeq.current) setBuscandoNome(false);
      }
    }, 400);
  }

  async function selecionarDaLista(item) {
    const seq = ++consultaSeq.current;
    setNomeBusca(item.nome || "");
    setResultadosNome([]);
    setBuscando(true);
    try {
      setPaciente(item);
      await recarregarAtendimentos(item.id);
    } finally {
      if (seq === consultaSeq.current) setBuscando(false);
    }
  }

  // ── Criar atendimento (paciente existente) ───────────────────────────────────
  async function handleCriarAtendimento(e) {
    e.preventDefault();
    if (!paciente) return;
    setCriando(true);
    try {
      await criarAtendimentoManual({
        paciente_id: paciente.id,
        data:        novoAtd.data,
        hora:        novoAtd.hora,
        registro:    novoAtd.registro,
        procedencia: novoAtd.procedencia,
      });
      aviso("Atendimento criado.");
      setNovoAtd(VAZIO_ATD());
      await recarregarAtendimentos(paciente.id);
    } catch (err) {
      aviso(mensagemErro(err, "Erro ao criar atendimento."), "erro");
    } finally {
      setCriando(false);
    }
  }

  // ── Edição / exclusão de atendimento ─────────────────────────────────────────
  function iniciarEdicao(at) {
    const d = new Date(at.data_atendimento);
    setEditId(at.id);
    setEditData(dataLocalISO(d));
    setEditHora(horaLocal(d));
    setEditRegistro(at.registro != null ? String(at.registro) : "");
  }

  async function handleExcluirAtendimento(at) {
    if (!(await confirmar({
      mensagem: `Excluir o atendimento de ${formatDataHora(at.data_atendimento)}? Esta ação não pode ser desfeita.`,
      botao: "Excluir", perigo: true,
    }))) return;
    try {
      await excluirAtendimento(at.id);
      aviso("Atendimento excluído.");
      await recarregarAtendimentos(paciente.id);
    } catch (err) {
      aviso(mensagemErro(err, "Erro ao excluir."), "erro");
    }
  }

  async function handleSalvarEdicao(id) {
    setSalvandoEdit(true);
    try {
      await editarAtendimentoManual(id, { data: editData, hora: editHora, registro: editRegistro });
      aviso("Atendimento atualizado.");
      setEditId(null);
      await recarregarAtendimentos(paciente.id);
    } catch (err) {
      aviso(mensagemErro(err, "Erro ao editar."), "erro");
    } finally {
      setSalvandoEdit(false);
    }
  }

  const nomePaciente = paciente?.nome_pcnte || paciente?.nome || "";

  const docFormatado = (p) => [
    p.num_cpf ? `CPF ${formatCPF(p.num_cpf)}` : null,
    p.cns ? `SUS ${formatCNS(p.cns)}` : null,
  ].filter(Boolean).join(" · ") || "Sem CPF e sem cartão do SUS";

  return (
    <div className="pg">
      <div className="pg-topo">
        <div>
          <h2 className="pg-titulo">Correção de atendimentos</h2>
          <p className="pg-subtitulo">Lança atendimento esquecido, corrige data, hora ou registro{podeExcluir ? " e exclui atendimento lançado errado" : ""}.</p>
        </div>
      </div>

      <div className="pg-card">
        {/* Modo de busca: segmentado (um ativo por vez) */}
        <div className="cor-modo" role="tablist" aria-label="Buscar paciente por">
          <button role="tab" aria-selected={modoBusca === "doc"} className={modoBusca === "doc" ? "ativo" : ""} onClick={() => trocarModo("doc")}>CPF ou cartão SUS</button>
          <button role="tab" aria-selected={modoBusca === "nome"} className={modoBusca === "nome" ? "ativo" : ""} onClick={() => trocarModo("nome")}>Nome</button>
        </div>

        {modoBusca === "doc" && (
          <form className="cor-busca" onSubmit={buscarPorDoc}>
            <input
              className="pg-input"
              placeholder="CPF (11 dígitos) ou cartão SUS (15 dígitos)"
              aria-label="CPF ou cartão SUS"
              inputMode="numeric"
              value={docBusca}
              onChange={e => setDocBusca(e.target.value)}
              autoFocus
            />
            <button type="submit" className="pg-botao pg-botao-primario" disabled={buscando}>{buscando ? "Buscando…" : "Buscar"}</button>
          </form>
        )}

        {modoBusca === "nome" && (
          <div className="cor-busca-nome">
            <input
              className="pg-input"
              type="search"
              placeholder="Nome do paciente (pelo menos 3 letras)"
              aria-label="Nome do paciente"
              value={nomeBusca}
              onChange={handleNomeBuscaChange}
              autoFocus
            />
            {buscandoNome && <p className="pg-dica cor-dica">Buscando…</p>}
            {resultadosNome.length > 0 && (
              <ul className="cor-lista-nome">
                {resultadosNome.map(p => (
                  <li key={p.id}>
                    <button type="button" onClick={() => selecionarDaLista(p)}>
                      <span className="pg-forte">{p.nome || p.nome_pcnte}</span>
                      <span className="pg-mudo">{docFormatado(p)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>

      {erroBusca && <div className="pg-mensagem pg-mensagem-erro cor-espaco">{erroBusca}</div>}

      {/* Nome sem resultado: oferece cadastrar (nunca em caso de erro -- evita duplicado) */}
      {modoBusca === "nome" && !buscandoNome && !erroBusca && nomeBusca.trim().length >= 3 && resultadosNome.length === 0 && !paciente && (
        <div className="pg-card cor-espaco">
          <h3 className="pg-card-titulo">Nenhum paciente encontrado com esse nome</h3>
          <p className="pg-dica cor-dica-bloco">Confira a grafia ou busque pelo CPF. Se for mesmo paciente novo, cadastre na tela completa:</p>
          <PainelNovoPacienteA4 atd={atdA4} setAtd={setAtdA4} onAbrir={() => abrirA4("")} texto="Cadastrar paciente novo" />
        </div>
      )}

      {naoEncontrado && (
        <div className="pg-card cor-espaco">
          <h3 className="pg-card-titulo">Nenhum paciente com o documento {docBusca}</h3>
          <p className="pg-dica cor-dica-bloco">Cadastre na tela completa, com a data e hora do atendimento:</p>
          <PainelNovoPacienteA4 atd={atdA4} setAtd={setAtdA4} onAbrir={() => abrirA4(docBusca)} texto="Cadastrar paciente novo" />
        </div>
      )}

      {paciente && (
        <div className="cor-grade cor-espaco">
          {/* Paciente + novo atendimento */}
          <div className="pg-card">
            <p className="cor-rotulo">Paciente</p>
            <p className="cor-nome">{nomePaciente || "—"}</p>
            <p className="pg-mudo cor-docs">{docFormatado(paciente)}</p>

            <form className="cor-novo" onSubmit={handleCriarAtendimento}>
              <h3 className="pg-card-titulo">Lançar atendimento</h3>
              <div className="pg-campos cor-campos-novo">
                <label className="pg-campo">
                  Data
                  <input type="date" value={novoAtd.data} onChange={e => setNovoAtd(p => ({ ...p, data: e.target.value }))} required />
                </label>
                <label className="pg-campo">
                  Hora
                  <input type="time" value={novoAtd.hora} onChange={e => setNovoAtd(p => ({ ...p, hora: e.target.value }))} required />
                </label>
                <label className="pg-campo">
                  Nº registro
                  <CampoNumero value={novoAtd.registro} onChange={e => setNovoAtd(p => ({ ...p, registro: e.target.value }))} placeholder="Opcional" />
                </label>
                <label className="pg-campo">
                  Procedência
                  <SelectProcedencia value={novoAtd.procedencia} onChange={v => setNovoAtd(p => ({ ...p, procedencia: v }))} />
                </label>
              </div>
              <button type="submit" className="pg-botao pg-botao-primario cor-btn-criar" disabled={criando}>{criando ? "Salvando…" : "Lançar atendimento"}</button>
            </form>
          </div>

          {/* Atendimentos registrados */}
          <div className="pg-tabela-caixa">
            <div className="cor-tabela-topo">
              <h3 className="pg-card-titulo">Atendimentos registrados</h3>
              {!erroAtendimentos && atendimentos.length > 0 && (
                <span className="pg-mudo">{atendimentos.length}{atendimentos.length === 50 ? "+ (mostrando os 50 mais recentes)" : ""}</span>
              )}
            </div>
            {erroAtendimentos ? (
              <div className="pg-mensagem pg-mensagem-erro cor-msg-tabela">Não foi possível carregar os atendimentos deste paciente. Busque de novo para tentar outra vez.</div>
            ) : atendimentos.length === 0 ? (
              <EstadoVazio titulo="Nenhum atendimento registrado" texto="Use “Lançar atendimento” ao lado para registrar." />
            ) : (
              <table className="pg-tabela cor-tabela">
                <thead>
                  <tr>
                    <th>Data e hora</th>
                    <th>Registro</th>
                    <th>Procedência</th>
                    <th aria-label="Ações"></th>
                  </tr>
                </thead>
                <tbody>
                  {atendimentos.map(at => (
                    <tr key={at.id} className={editId === at.id ? "cor-editando" : ""}>
                      {editId === at.id ? (
                        <>
                          <td>
                            <span className="cor-edit-dt">
                              <input className="pg-input" type="date" aria-label="Data" value={editData} onChange={e => setEditData(e.target.value)} />
                              <input className="pg-input" type="time" aria-label="Hora" value={editHora} onChange={e => setEditHora(e.target.value)} />
                            </span>
                          </td>
                          <td>
                            <CampoNumero className="pg-input cor-edit-reg" aria-label="Nº registro" value={editRegistro} onChange={e => setEditRegistro(e.target.value)} />
                          </td>
                          <td className="pg-mudo">{ROTULO_PROCEDENCIA[at.procedencia] || at.procedencia || "—"}</td>
                          <td>
                            <span className="pg-acoes cor-acoes">
                              <button className="pg-botao pg-botao-pequeno pg-botao-primario" onClick={() => handleSalvarEdicao(at.id)} disabled={salvandoEdit}>{salvandoEdit ? "Salvando…" : "Salvar"}</button>
                              <button className="pg-botao pg-botao-pequeno" onClick={() => setEditId(null)}>Cancelar</button>
                            </span>
                          </td>
                        </>
                      ) : (
                        <>
                          <td>{formatDataHora(at.data_atendimento)}</td>
                          <td>{at.registro ?? <span className="pg-mudo">—</span>}</td>
                          <td>
                            {/* Destaque por exceção: NORMAL fica sem selo */}
                            {at.procedencia && at.procedencia !== "NORMAL"
                              ? <span className="pg-selo pg-selo-alerta">{ROTULO_PROCEDENCIA[at.procedencia] || at.procedencia}</span>
                              : <span className="pg-mudo">Normal</span>}
                          </td>
                          <td>
                            <span className="pg-acoes cor-acoes">
                              <button className="pg-botao pg-botao-pequeno" onClick={() => iniciarEdicao(at)}>Editar</button>
                              {podeExcluir && (
                                <button className="cor-excluir" onClick={() => handleExcluirAtendimento(at)} aria-label={`Excluir atendimento de ${formatDataHora(at.data_atendimento)}`}>Excluir</button>
                              )}
                            </span>
                          </td>
                        </>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}

      {podeExcluir && <RepetidosMes />}
    </div>
  );
}
