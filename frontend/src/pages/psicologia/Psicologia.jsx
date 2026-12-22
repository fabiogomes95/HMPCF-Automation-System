import { useCallback, useEffect, useRef, useState } from "react";
import {
  buscarPacientesPsicologia, listarAtendimentosPsicologia, criarAtendimentoPsicologia,
  atualizarAtendimentoPsicologia, excluirAtendimentoPsicologia, mensagemErro,
} from "../../services/api";
import { dataLocalISO, horaLocal, horaDe, parseDateFromDB, formatNumero, formatCPF, formatCNS, formatTelefone } from "../../utils";
import { formatRaca } from "../planilha/regrasPlanilha";
import { CabecalhoRelatorio, MargensImpressao, useGeradoEm } from "../../components/impressao/Impressao";
import EstadoVazio from "../../components/ui/EstadoVazio";
import { avisar } from "../../components/ui/Avisos";
import { confirmar } from "../../components/ui/Confirmar";
import "./Psicologia.css";

// Psicologia: registra QUEM foi atendido e QUANDO (tipo e observação breve
// opcionais). Não é prontuário. Paciente vem da base da recepção, sem duplicar.

const TIPOS = ["Acolhimento", "Avaliação", "Retorno", "Orientação familiar", "Atendimento em grupo", "Interconsulta"];
const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
  "agosto", "setembro", "outubro", "novembro", "dezembro"];

const juntarDataHora = (data, hora) => `${data}T${hora || "00:00"}:00`;
const diaDe = (iso) => new Date(iso).toLocaleDateString("pt-BR");
const plural = (n, um, varios) => `${formatNumero(n)} ${n === 1 ? um : varios}`;
const SEXO = { M: "Masculino", F: "Feminino" };
// Código de nacionalidade do SUS: 010 = Brasileira (os outros aparecem como estão).
const nacionalidadeDe = (n) => (n === "010" || n === "10" ? "Brasileira (010)" : n);
const cpfDe = (p) => (p.num_cpf ? formatCPF(p.num_cpf) : "");
const susDe = (p) => (p.cns ? formatCNS(p.cns) : "");
const telefoneDe = (p) => [p.ddtel_pcnte, p.tel_pcnte].filter(Boolean).join("") ;
const enderecoDe = (p) => [p.logpcn, p.numpcn].filter(Boolean).join(", ");
const municipioDe = (p) => [p.cidade, p.estado].filter(Boolean).join("/") + (p.ibge ? ` (IBGE ${p.ibge})` : "");

async function copiar(texto, rotulo) {
  try {
    await navigator.clipboard.writeText(texto);
    avisar(`${rotulo} copiado.`);
  } catch {
    avisar(`Não foi possível copiar o ${rotulo}.`, "erro");
  }
}

// Dados do cadastro que o BPA-I pede. CPF e Cartão SUS têm botão de copiar
// (só os números, do jeito que o BPA-I aceita).
function DadosBpa({ p }) {
  const linhas = [
    ["CPF", cpfDe(p), p.num_cpf],
    ["Cartão SUS", susDe(p), p.cns],
    ["Nascimento", parseDateFromDB(p.dtnasc)],
    ["Sexo", SEXO[p.sexo] || p.sexo],
    ["Raça/cor", p.raca ? formatRaca(p.raca) : ""],
    ["Nacionalidade", nacionalidadeDe(p.nacionalidade)],
    ["Nome da mãe", p.maepcn],
    ["Município", municipioDe(p)],
    ["CEP", p.ceppcn],
    ["Endereço", enderecoDe(p)],
    ["Bairro", p.bairro_pcnte],
    ["Telefone", telefoneDe(p) ? formatTelefone(telefoneDe(p)) : ""],
  ];
  return (
    <dl className="psi-dados">
      {linhas.map(([rotulo, valor, copia]) => (
        <div key={rotulo}>
          <dt>{rotulo}</dt>
          <dd className="psi-num">
            {valor || <span className="pg-mudo">não informado</span>}
            {valor && copia && (
              <button type="button" className="psi-copiar" onClick={() => copiar(copia, rotulo)} aria-label={`Copiar ${rotulo}`} title={`Copiar ${rotulo}`}>⧉</button>
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}

// Mais recente primeiro (mesma ordem do servidor).
const ordenar = (lista) => [...lista].sort((a, b) => (b.data_atendimento.localeCompare(a.data_atendimento)) || b.id - a.id);
const doMes = (iso, ano, mes) => { const d = new Date(iso); return d.getFullYear() === ano && d.getMonth() + 1 === mes; };
// A lista é atualizada aqui mesmo com a resposta de cada gravação, sem pedir de
// novo ao servidor logo em seguida (ele grava no banco só depois de responder).

export default function Psicologia() {
  const hoje = new Date();
  const [ano, setAno] = useState(hoje.getFullYear());
  const [mes, setMes] = useState(hoje.getMonth() + 1);
  const [lista, setLista] = useState([]);
  const [carregando, setCarregando] = useState(false);
  const geradoEm = useGeradoEm();

  // busca de paciente
  const [termo, setTermo] = useState("");
  const [achados, setAchados] = useState(null); // null = ainda não buscou
  const [buscando, setBuscando] = useState(false);
  const [paciente, setPaciente] = useState(null);

  // registro
  const [data, setData] = useState(dataLocalISO());
  const [hora, setHora] = useState(horaLocal());
  const [tipo, setTipo] = useState("");
  const [observacao, setObservacao] = useState("");
  const [salvando, setSalvando] = useState(false);
  const salvandoRef = useRef(false);

  // edição inline
  const [edit, setEdit] = useState(null);

  const carregar = useCallback(async () => {
    setCarregando(true);
    try {
      const res = await listarAtendimentosPsicologia(ano, mes);
      setLista(res.data);
    } catch (err) {
      avisar(mensagemErro(err, "Não foi possível carregar os atendimentos."), "erro");
    } finally {
      setCarregando(false);
    }
  }, [ano, mes]);
  useEffect(() => { carregar(); }, [carregar]);

  async function buscar(e) {
    e.preventDefault();
    if (!termo.trim()) return;
    setBuscando(true);
    try {
      const res = await buscarPacientesPsicologia(termo.trim());
      setAchados(res.data);
      if (res.data.length === 1) setPaciente(res.data[0]);
    } catch (err) {
      setAchados(null);
      avisar(mensagemErro(err, "Erro na busca."), "erro");
    } finally {
      setBuscando(false);
    }
  }

  function trocarPaciente() {
    setPaciente(null);
    setAchados(null);
    setTermo("");
  }

  async function registrar(e) {
    e.preventDefault();
    if (!paciente || salvandoRef.current) return; // duplo clique não grava duas vezes
    salvandoRef.current = true;
    setSalvando(true);
    try {
      const res = await criarAtendimentoPsicologia({
        paciente_id: paciente.id,
        data_atendimento: juntarDataHora(data, hora),
        tipo: tipo || null,
        observacao: observacao.trim() || null,
      });
      avisar(`Atendimento de ${paciente.nome} registrado.`);
      setTipo(""); setObservacao(""); trocarPaciente();
      setHora(horaLocal());
      const [a, m] = data.split("-").map(Number);
      if (a === ano && m === mes) setLista((l) => ordenar([res.data, ...l])); else { setAno(a); setMes(m); }
    } catch (err) {
      avisar(mensagemErro(err, "Erro ao registrar."), "erro");
    } finally {
      salvandoRef.current = false;
      setSalvando(false);
    }
  }

  function abrirEdicao(a) {
    setEdit({ id: a.id, data: dataLocalISO(new Date(a.data_atendimento)), hora: horaDe(a.data_atendimento),
      tipo: a.tipo || "", observacao: a.observacao || "" });
  }

  async function salvarEdicao() {
    try {
      const res = await atualizarAtendimentoPsicologia(edit.id, {
        data_atendimento: juntarDataHora(edit.data, edit.hora),
        tipo: edit.tipo, observacao: edit.observacao.trim(),
      });
      setEdit(null);
      avisar("Atendimento atualizado.");
      setLista((l) => ordenar(l.map((x) => (x.id === res.data.id ? res.data : x)))
        .filter((x) => doMes(x.data_atendimento, ano, mes)));
    } catch (err) {
      avisar(mensagemErro(err, "Erro ao salvar."), "erro");
    }
  }

  async function excluir(a) {
    if (!(await confirmar({
      titulo: "Excluir atendimento",
      mensagem: `Excluir o atendimento de ${a.paciente.nome} em ${diaDe(a.data_atendimento)}? O cadastro do paciente continua.`,
      botao: "Excluir", perigo: true,
    }))) return;
    try {
      await excluirAtendimentoPsicologia(a.id);
      avisar("Atendimento excluído.");
      setLista((l) => l.filter((x) => x.id !== a.id));
    } catch (err) {
      avisar(mensagemErro(err, "Erro ao excluir."), "erro");
    }
  }

  const pacientesDistintos = new Set(lista.map((a) => a.paciente.id)).size;
  const rotuloMes = `${MESES[mes - 1]} de ${ano}`;
  const anos = Array.from({ length: 4 }, (_, i) => hoje.getFullYear() - i);

  return (
    <div className="pg psi">
      <MargensImpressao pagina="psicologia" continuacao="Atendimentos da Psicologia" geradoEm={geradoEm} />
      <CabecalhoRelatorio titulo="Atendimentos da Psicologia" detalhe={`Mês: ${rotuloMes} · ${plural(lista.length, "atendimento", "atendimentos")}`}
        geradoEm={geradoEm} soImpressao />

      <div className="pg-topo no-print">
        <div>
          <h2 className="pg-titulo">Psicologia</h2>
          <p className="pg-subtitulo">Registro dos atendimentos. Os pacientes vêm do cadastro da recepção.</p>
        </div>
      </div>

      <section className="pg-card no-print">
        <h3 className="pg-card-titulo">Registrar atendimento</h3>
        {!paciente ? (
          <>
            <form className="psi-busca" onSubmit={buscar}>
              <input className="pg-input" value={termo} onChange={(e) => setTermo(e.target.value)} autoFocus
                placeholder="Nome, CPF ou Cartão SUS" aria-label="Buscar paciente por nome, CPF ou Cartão SUS" maxLength={80} />
              <button type="submit" className="pg-botao pg-botao-primario" disabled={buscando || !termo.trim()}>
                {buscando ? "Buscando…" : "Buscar"}
              </button>
            </form>
            {achados && achados.length === 0 && (
              <EstadoVazio titulo="Nenhum paciente encontrado"
                texto="Confira o nome ou o documento. Paciente novo é cadastrado pela recepção." />
            )}
            {achados && achados.length > 1 && (
              <ul className="psi-achados">
                {achados.map((p) => (
                  <li key={p.id}>
                    <button type="button" onClick={() => setPaciente(p)}>
                      <span className="pg-forte">{p.nome}</span>
                      <span className="pg-mudo psi-num">
                        {parseDateFromDB(p.dtnasc) || "sem nascimento"}
                        {p.num_cpf ? ` · CPF ${cpfDe(p)}` : ""}{p.cns ? ` · SUS ${susDe(p)}` : ""}
                      </span>
                      {p.maepcn && <span className="pg-mudo">Mãe: {p.maepcn}</span>}
                    </button>
                  </li>
                ))}
                {achados.length === 20 && <li className="pg-dica">Mostrando os 20 primeiros. Digite mais do nome para afinar.</li>}
              </ul>
            )}
          </>
        ) : (
          <form onSubmit={registrar}>
            <div className="psi-paciente">
              <div>
                <span className="pg-forte">{paciente.nome}</span>
                {paciente.nome_social && <span className="pg-mudo">Nome social: {paciente.nome_social}</span>}
              </div>
              <button type="button" className="pg-botao pg-botao-pequeno" onClick={trocarPaciente}>Trocar paciente</button>
            </div>
            <DadosBpa p={paciente} />
            <div className="pg-campos">
              <label className="pg-campo">Data
                <input type="date" value={data} onChange={(e) => setData(e.target.value)} required max={dataLocalISO()} />
              </label>
              <label className="pg-campo">Hora
                <input type="time" value={hora} onChange={(e) => setHora(e.target.value)} required />
              </label>
              <label className="pg-campo">Tipo
                <input list="psi-tipos" value={tipo} onChange={(e) => setTipo(e.target.value)} maxLength={60} placeholder="Opcional — ex.: Acolhimento" />
              </label>
            </div>
            <label className="pg-campo psi-obs">Observação breve
              <input value={observacao} onChange={(e) => setObservacao(e.target.value)} maxLength={300}
                placeholder="Opcional — até 300 letras (não é prontuário)" />
            </label>
            <div className="pg-acoes">
              <button type="submit" className="pg-botao pg-botao-primario" disabled={salvando}>{salvando ? "Registrando…" : "Registrar atendimento"}</button>
            </div>
          </form>
        )}
        <datalist id="psi-tipos">{TIPOS.map((t) => <option key={t} value={t} />)}</datalist>
      </section>

      <section className="psi-mes">
        <div className="psi-mes-topo no-print">
          <div className="psi-filtro">
            <label className="pg-campo">Mês
              <select value={mes} onChange={(e) => setMes(Number(e.target.value))}>
                {MESES.map((m, i) => <option key={m} value={i + 1}>{m[0].toUpperCase() + m.slice(1)}</option>)}
              </select>
            </label>
            <label className="pg-campo">Ano
              <select value={ano} onChange={(e) => setAno(Number(e.target.value))}>
                {anos.map((a) => <option key={a} value={a}>{a}</option>)}
              </select>
            </label>
          </div>
          <div className="psi-totais" aria-live="polite">
            <span><b className="psi-num">{formatNumero(lista.length)}</b> {lista.length === 1 ? "atendimento" : "atendimentos"}</span>
            <span><b className="psi-num">{formatNumero(pacientesDistintos)}</b> {pacientesDistintos === 1 ? "paciente" : "pacientes"}</span>
            <button type="button" className="pg-botao" onClick={() => window.print()} disabled={lista.length === 0}>Imprimir / PDF</button>
          </div>
        </div>

        <div className={`pg-tabela-caixa${carregando ? " pg-carregando" : ""}`}>
          {lista.length === 0 ? (
            <EstadoVazio titulo={carregando ? "Carregando…" : `Nenhum atendimento em ${rotuloMes}`} />
          ) : (
            <table className="pg-tabela psi-tabela">
              <thead>
                <tr>
                  <th>Data</th><th>Hora</th><th>Paciente</th><th>CPF</th><th>Cartão SUS</th><th>Nascimento</th><th>Sexo</th>
                  <th>Tipo</th><th>Observação</th><th>Registrado por</th>
                  <th className="no-print" aria-label="Ações"></th>
                </tr>
              </thead>
              <tbody>
                {lista.map((a) => edit?.id === a.id ? (
                  <tr key={a.id} className="psi-editando">
                    <td><input className="pg-input" type="date" value={edit.data} onChange={(e) => setEdit({ ...edit, data: e.target.value })} aria-label="Data" /></td>
                    <td><input className="pg-input" type="time" value={edit.hora} onChange={(e) => setEdit({ ...edit, hora: e.target.value })} aria-label="Hora" /></td>
                    <td className="pg-forte">{a.paciente.nome}</td>
                    <td className="psi-num psi-doc">{cpfDe(a.paciente)}</td>
                    <td className="psi-num psi-doc">{susDe(a.paciente)}</td>
                    <td className="psi-num">{parseDateFromDB(a.paciente.dtnasc)}</td>
                    <td>{a.paciente.sexo}</td>
                    <td><input className="pg-input" list="psi-tipos" value={edit.tipo} maxLength={60} onChange={(e) => setEdit({ ...edit, tipo: e.target.value })} aria-label="Tipo" /></td>
                    <td><input className="pg-input" value={edit.observacao} maxLength={300} onChange={(e) => setEdit({ ...edit, observacao: e.target.value })} aria-label="Observação" /></td>
                    <td className="pg-mudo">{a.registrado_por}</td>
                    <td className="no-print">
                      <span className="pg-acoes psi-acoes">
                        <button className="pg-botao pg-botao-pequeno pg-botao-primario" onClick={salvarEdicao}>Salvar</button>
                        <button className="pg-botao pg-botao-pequeno" onClick={() => setEdit(null)}>Cancelar</button>
                      </span>
                    </td>
                  </tr>
                ) : (
                  <tr key={a.id}>
                    <td className="psi-num">{diaDe(a.data_atendimento)}</td>
                    <td className="psi-num">{horaDe(a.data_atendimento)}</td>
                    <td className="pg-forte">{a.paciente.nome}</td>
                    <td className="psi-num psi-doc">{cpfDe(a.paciente) || <span className="pg-mudo">—</span>}</td>
                    <td className="psi-num psi-doc">{susDe(a.paciente) || <span className="pg-mudo">—</span>}</td>
                    <td className="psi-num">{parseDateFromDB(a.paciente.dtnasc)}</td>
                    <td>{a.paciente.sexo || <span className="pg-mudo">—</span>}</td>
                    <td>{a.tipo || <span className="pg-mudo">—</span>}</td>
                    <td className="psi-obs-celula">{a.observacao || <span className="pg-mudo">—</span>}</td>
                    <td className="pg-mudo">{a.registrado_por}</td>
                    <td className="no-print">
                      <span className="pg-acoes psi-acoes">
                        <button className="pg-botao pg-botao-pequeno" onClick={() => abrirEdicao(a)}>Editar</button>
                        <button className="pg-botao pg-botao-pequeno pg-botao-perigo" onClick={() => excluir(a)}>Excluir</button>
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </section>
    </div>
  );
}
