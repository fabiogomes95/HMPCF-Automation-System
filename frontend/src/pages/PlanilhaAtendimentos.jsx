// Planilha de atendimentos por mês, dia e turno.
import { useEffect, useMemo, useRef, useState } from "react";
import {
  buscarPlanilhaMensal, buscarPlanilhaPlantao, excluirAtendimentoRepetido, atualizarRegistroAtendimento, mensagemErro,
  buscarAjustesPlanilha, salvarAjustesPlanilha,
} from "../services/api";
import { formatCPF, formatCNS, formatTelefone, parseDateFromDB } from "../utils";
import "./PlanilhaAtendimentos.css";
import { CabecalhoRelatorio, MargensImpressao, useGeradoEm } from "../components/impressao/Impressao";
import { confirmar } from "../components/ui/Confirmar";
import { avisar } from "../components/ui/Avisos";
import CampoNumero from "../components/ui/CampoNumero";
import EstadoVazio from "../components/ui/EstadoVazio";

import {
  LABEL_PROCEDENCIA, formatRaca, turnoVigenteInfo, formatHora, formatDiaReferencia, calcularIdadeEm,
  copiarTexto, agruparPorPlantao, REFRESH_PLANTAO_MS, COPIAR_FIXO_MS, CHAVE_COPIADOS, lerCopiados,
  REFRESH_MES_MS, porHorario, chaveAjuste, ordenarPlantao,
} from "./planilha/regrasPlanilha";

// podeAjustar: ordem e hora só a recepção e a TI mudam (o servidor confere de novo)
export default function PlanilhaAtendimentos({ podeAjustar = false }) {
  // Ao abrir a página: mês/dia/turno já vêm no plantão vigente (evita
  // renderizar o mês inteiro de cara -- com ~6mil atendimentos/mês isso
  // travava a página). "Ver o mês todo" continua disponível trocando os
  // filtros manualmente (ver efeito abaixo).
  const [mes, setMes]         = useState(() => turnoVigenteInfo().mesISO);
  const [turnoFiltro, setTurnoFiltro] = useState(() => turnoVigenteInfo().turno);
  const [diaFiltro, setDiaFiltro]     = useState(() => turnoVigenteInfo().diaISO);
  const [pacienteFiltro, setPacienteFiltro] = useState("");
  const [items, setItems]     = useState([]);
  const total = items.length; // o backend devolve total = quantidade de itens
  const [loading, setLoading] = useState(false);
  const [erro, setErro]       = useState("");
  const [copiadoId, setCopiadoId] = useState(null);
  const [editRegId, setEditRegId]     = useState(null);
  const [editRegVal, setEditRegVal]   = useState("");
  const [ajustes, setAjustes]         = useState({});
  const [editHoraId, setEditHoraId]   = useState(null);
  const [editHoraVal, setEditHoraVal] = useState("");
  const primeiraCargaRef = useRef(true);
  const [copiados, setCopiados] = useState(lerCopiados);
  // Quando cada atendimento apareceu nesta tela (0 = já estava lá ao abrir).
  const vistoEmRef = useRef(new Map());
  const baseVistaRef = useRef(false);
  const [, setRelogio] = useState(0); // redesenha pra os 5 min expirarem
  const manterDiaRef = useRef(false);
  // Sobe a cada gravação: resposta de busca que saiu antes dela é descartada
  // (senão o refresh traria de volta a ordem antiga por alguns segundos).
  const versaoAjustesRef = useRef(0);

  const mesRef = useRef(mes);
  useEffect(() => { mesRef.current = mes; }, [mes]);

  // Depois de gravar. Se trocaram de mês enquanto a busca voltava, não cobre a tela.
  async function recarregarMes() {
    const [ano, mesNum] = mes.split("-").map(Number);
    const res = await buscarPlanilhaMensal(ano, mesNum);
    if (mesRef.current === mes) setItems(res.data.items);
  }

  // ativo(): false quando o mês/filtro mudou enquanto a busca estava no ar --
  // a resposta é de outro mês e não pode cobrir a tela atual.
  async function carregarAjustes(ano, mesNum, ativo = () => true) {
    const versao = versaoAjustesRef.current;
    try {
      const res = await buscarAjustesPlanilha(ano, mesNum);
      if (versao === versaoAjustesRef.current && ativo()) setAjustes(res.data);
    } catch {
      // sem os ajustes a planilha continua na ordem automática
    }
  }

  useEffect(() => {
    const [ano, mesNum] = mes.split("-").map(Number);
    if (!ano || !mesNum) return;
    setLoading(true);
    setErro("");
    if (primeiraCargaRef.current || manterDiaRef.current) {
      primeiraCargaRef.current = false;
      manterDiaRef.current = false;
    } else {
      setDiaFiltro("TODOS");
    }
    // Trocou de mês antes desta busca voltar: a resposta é descartada
    let ativo = true;
    carregarAjustes(ano, mesNum, () => ativo);
    buscarPlanilhaMensal(ano, mesNum)
      .then(res => {
        if (!ativo) return;
        setItems(res.data.items);
      })
      .catch(() => {
        if (!ativo) return;
        setItems([]);
        setErro("Não foi possível carregar a planilha deste mês.");
      })
      .finally(() => { if (ativo) setLoading(false); });
    return () => { ativo = false; };
  }, [mes]);

  // Auto-refresh silencioso — não reseta filtros. Pula quando a aba está em
  // segundo plano ou quando a chamada anterior ainda não voltou.
  const refreshEmAndamento = useRef(false);
  const plantaoFixo = diaFiltro !== "TODOS" && turnoFiltro !== "TODOS";
  useEffect(() => {
    const [ano, mesNum] = mes.split("-").map(Number);
    if (!ano || !mesNum) return;

    // Filtro mudou com o refresh no ar: a resposta é do filtro antigo e é descartada
    let ativo = true;

    async function atualizar() {
      if (document.hidden || refreshEmAndamento.current) return;
      refreshEmAndamento.current = true;
      try {
        await carregarAjustes(ano, mesNum, () => ativo); // o outro computador pode ter mexido na ordem
        if (plantaoFixo) {
          // Troca só as linhas desse plantão; o resto do mês fica como está.
          const res = await buscarPlanilhaPlantao(diaFiltro, turnoFiltro);
          if (!ativo) return;
          setItems(prev => {
            const outros = prev.filter(i => !(i.dia_referencia === diaFiltro && i.turno === turnoFiltro));
            return [...outros, ...res.data.items].sort(porHorario);
          });
        } else {
          const res = await buscarPlanilhaMensal(ano, mesNum);
          if (!ativo) return;
          setItems(res.data.items);
        }
      } catch {
        // silencioso -- tenta de novo no próximo ciclo
      } finally {
        refreshEmAndamento.current = false;
      }
    }

    const id = setInterval(atualizar, plantaoFixo ? REFRESH_PLANTAO_MS : REFRESH_MES_MS);
    return () => { ativo = false; clearInterval(id); };
  }, [mes, plantaoFixo, diaFiltro, turnoFiltro]);

  const diasDisponiveis = useMemo(() => {
    const vistos = new Set();
    const dias = [];
    for (const item of items) {
      if (!vistos.has(item.dia_referencia)) {
        vistos.add(item.dia_referencia);
        dias.push(item.dia_referencia);
      }
    }
    // Plantão que acabou de virar ainda não tem linha nenhuma -- o dia
    // selecionado precisa existir no filtro mesmo assim.
    if (diaFiltro !== "TODOS" && !vistos.has(diaFiltro)) {
      dias.push(diaFiltro);
      dias.sort();
    }
    return dias;
  }, [items, diaFiltro]);

  // Troca automática de plantão (07h e 19h): se a tela está no plantão
  // vigente, acompanha a virada. Se alguém escolheu outro plantão/dia pra
  // consultar, não mexe.
  const vigenteRef = useRef(turnoVigenteInfo());
  useEffect(() => {
    const id = setInterval(() => {
      const novo = turnoVigenteInfo();
      const antigo = vigenteRef.current;
      if (novo.diaISO === antigo.diaISO && novo.turno === antigo.turno) return;
      vigenteRef.current = novo;
      if (diaFiltro !== antigo.diaISO || turnoFiltro !== antigo.turno) return;
      if (novo.mesISO !== mes) {
        manterDiaRef.current = true; // virada de mês: não resetar o dia pra "Todos"
        setMes(novo.mesISO);
      }
      setDiaFiltro(novo.diaISO);
      setTurnoFiltro(novo.turno);
    }, 15000);
    return () => clearInterval(id);
  }, [diaFiltro, turnoFiltro, mes]);

  // Plantões completos e já na ordem certa -- a ordem é calculada antes do
  // filtro de paciente, pra mover alguém sempre considerar o plantão inteiro.
  const gruposOrdenados = useMemo(() => {
    const doFiltro = items.filter(item =>
      (turnoFiltro === "TODOS" || item.turno === turnoFiltro) &&
      (diaFiltro === "TODOS" || item.dia_referencia === diaFiltro));
    return agruparPorPlantao(doFiltro).map(g => ({
      ...g,
      items: ordenarPlantao(g.items, g.turno, ajustes[chaveAjuste(g.dia_referencia, g.turno)]),
    }));
  }, [items, turnoFiltro, diaFiltro, ajustes]);

  const termoPaciente = pacienteFiltro.trim().toUpperCase();
  const grupos = useMemo(() => {
    if (!termoPaciente) return gruposOrdenados;
    const termoDigitos = termoPaciente.replace(/\D/g, "");
    return gruposOrdenados
      .map(g => ({
        ...g,
        items: g.items.filter(item => {
          const nome = (item.nome || "").toUpperCase();
          const cpf  = (item.num_cpf || "").replace(/\D/g, "");
          return nome.includes(termoPaciente) || (termoDigitos.length > 0 && cpf.includes(termoDigitos));
        }),
      }))
      .filter(g => g.items.length > 0);
  }, [gruposOrdenados, termoPaciente]);
  const totalVisivel = grupos.reduce((soma, g) => soma + g.items.length, 0);

  useEffect(() => { baseVistaRef.current = false; }, [mes]);
  useEffect(() => {
    if (!items.length) return;
    const agora = Date.now();
    const base = !baseVistaRef.current;
    for (const it of items) {
      if (!vistoEmRef.current.has(it.atendimento_id)) vistoEmRef.current.set(it.atendimento_id, base ? 0 : agora);
    }
    baseVistaRef.current = true;
  }, [items]);
  useEffect(() => {
    const id = setInterval(() => setRelogio((n) => n + 1), 30000);
    return () => clearInterval(id);
  }, []);

  const ultimoId = useMemo(
    () => items.reduce((maior, it) => Math.max(maior, it.atendimento_id), 0),
    [items],
  );
  function copiarFixo(item) {
    const id = item.atendimento_id;
    if (id === ultimoId) return true;
    if (copiados.has(id)) return false;
    const agora = Date.now();
    const visto = vistoEmRef.current.get(id) || 0;
    const idade = agora - new Date(item.data_atendimento).getTime();
    return (visto > 0 && agora - visto < COPIAR_FIXO_MS) || (idade >= 0 && idade < COPIAR_FIXO_MS);
  }

  async function handleCopiarLinha(item, linha) {
    const ok = await copiarTexto(linha);
    if (!ok) return;
    setCopiados((atual) => {
      const novo = new Set(atual);
      novo.add(item.atendimento_id);
      const lista = [...novo].slice(-500); // guarda só os últimos
      try { localStorage.setItem(CHAVE_COPIADOS, JSON.stringify(lista)); } catch { /* sem espaço: só não lembra */ }
      return new Set(lista);
    });
    setCopiadoId(item.atendimento_id);
    setTimeout(() => {
      setCopiadoId(id => (id === item.atendimento_id ? null : id));
    }, 1500);
  }

  async function handleSalvarRegistro(item) {
    try {
      await atualizarRegistroAtendimento(item.atendimento_id, editRegVal);
      setEditRegId(null);
      await recarregarMes();
    } catch (err) {
      avisar(mensagemErro(err, "Erro ao salvar registro."), "erro");
    }
  }

  // Grava na hora na tela e depois no servidor; se falhar, avisa e o próximo
  // refresh traz de volta o que está salvo.
  async function gravarAjuste(grupo, novo) {
    const chave = chaveAjuste(grupo.dia_referencia, grupo.turno);
    versaoAjustesRef.current += 1;
    setAjustes(prev => {
      const proximo = { ...prev };
      if (novo.ordem.length || Object.keys(novo.horas).length) proximo[chave] = novo;
      else delete proximo[chave];
      return proximo;
    });
    try {
      await salvarAjustesPlanilha(grupo.dia_referencia, grupo.turno, novo.ordem, novo.horas);
      versaoAjustesRef.current += 1;
    } catch (err) {
      avisar(mensagemErro(err, "Não foi possível salvar o ajuste da planilha."), "erro");
    }
  }

  function ajusteDo(grupo) {
    return ajustes[chaveAjuste(grupo.dia_referencia, grupo.turno)] || { ordem: [], horas: {} };
  }

  function handleMover(grupo, indice, passo) {
    const ids = grupo.items.map(i => i.atendimento_id);
    const destino = indice + passo;
    if (destino < 0 || destino >= ids.length) return;
    [ids[indice], ids[destino]] = [ids[destino], ids[indice]];
    gravarAjuste(grupo, { ...ajusteDo(grupo), ordem: ids });
  }

  function handleSalvarHora(grupo, item) {
    const horas = { ...ajusteDo(grupo).horas };
    // Vazio ou igual à do sistema: volta a mostrar a hora original.
    if (!editHoraVal || editHoraVal === formatHora(item.data_atendimento)) delete horas[item.atendimento_id];
    else horas[item.atendimento_id] = editHoraVal;
    setEditHoraId(null);
    gravarAjuste(grupo, { ...ajusteDo(grupo), horas });
  }

  async function handleOrdemAutomatica(grupo) {
    if (!(await confirmar({
      titulo: "Voltar à ordem automática",
      mensagem: "Voltar este plantão para a ordem automática (pelo registro e, sem registro, pela hora)?",
      botao: "Voltar à automática",
    }))) return;
    gravarAjuste(grupo, { ...ajusteDo(grupo), ordem: [] });
  }

  async function handleExcluirDuplicata(item) {
    const fica = item.repetido; // marcado pelo servidor: o registro que fica
    if (!(await confirmar({
      mensagem:
        `Excluir este atendimento duplicado de ${item.nome || "?"}?\n` +
        `Sai:  ${formatHora(item.data_atendimento)} — Registro: ${item.registro ?? "—"}\n` +
        `Fica: ${fica ? formatHora(fica.data_atendimento) : "?"} — Registro: ${fica?.registro ?? "—"} (mais novo)`,
      botao: "Excluir", perigo: true,
    }))) return;
    try {
      await excluirAtendimentoRepetido(item.atendimento_id);
      await recarregarMes();
      avisar("Atendimento excluído.");
    } catch (err) {
      avisar(mensagemErro(err, "Erro ao excluir."), "erro");
    }
  }

  // Impressão: cabeçalho com os filtros aplicados e rodapé com página e hora
  const geradoEm = useGeradoEm();
  const [anoMes, numMes] = mes.split("-").map(Number);
  const detalheImpressao = [
    new Date(anoMes, numMes - 1, 1).toLocaleDateString("pt-BR", { month: "long", year: "numeric" }),
    turnoFiltro === "TODOS" ? "todos os turnos" : turnoFiltro === "DIURNO" ? "diurno" : "noturno",
    diaFiltro === "TODOS" ? "todos os dias" : formatDiaReferencia(diaFiltro),
    pacienteFiltro.trim() ? `paciente: ${pacienteFiltro.trim()}` : null,
    `${totalVisivel.toLocaleString("pt-BR")} atendimento${totalVisivel !== 1 ? "s" : ""}`,
  ].filter(Boolean).join(" · ");

  return (
    <div className="pg pg-larga planilha">
      <CabecalhoRelatorio soImpressao titulo="Planilha de atendimentos" detalhe={detalheImpressao} />
      <MargensImpressao pagina="planilha" continuacao="Planilha de atendimentos" geradoEm={geradoEm} />
      <div className="pg-topo no-print">
        <div>
          <h2 className="pg-titulo">Planilha de atendimentos</h2>
          <p className="pg-subtitulo">
            {loading ? "Carregando…" : `${totalVisivel.toLocaleString("pt-BR")} de ${total.toLocaleString("pt-BR")} atendimento${total !== 1 ? "s" : ""}`}
          </p>
        </div>

        <div className="planilha-filtros">
          <label className="pg-campo">
            Mês
            <input type="month" value={mes} onChange={e => setMes(e.target.value)} />
          </label>
          <label className="pg-campo">
            Turno
            <select value={turnoFiltro} onChange={e => setTurnoFiltro(e.target.value)}>
              <option value="TODOS">Todos</option>
              <option value="DIURNO">Diurno (07h-18h59)</option>
              <option value="NOTURNO">Noturno (19h-06h59)</option>
            </select>
          </label>
          <label className="pg-campo">
            Dia
            <select value={diaFiltro} onChange={e => setDiaFiltro(e.target.value)}>
              <option value="TODOS">Todos</option>
              {diasDisponiveis.map(dia => (
                <option key={dia} value={dia}>{formatDiaReferencia(dia)}</option>
              ))}
            </select>
          </label>
          <label className="pg-campo">
            Paciente
            <input
              type="search"
              placeholder="Nome ou CPF"
              value={pacienteFiltro}
              onChange={e => {
                setPacienteFiltro(e.target.value);
                if (e.target.value.trim()) setDiaFiltro("TODOS");
              }}
            />
          </label>
        </div>
      </div>

      <div className={`planilha-tabela-wrap${loading && grupos.length ? " pg-carregando" : ""}`}>
        {erro && <div className="pg-mensagem pg-mensagem-erro">{erro}</div>}

        {!erro && grupos.length === 0 && (
          <div className="pg-tabela-caixa">
            <EstadoVazio
              titulo={loading ? "Carregando…" : "Nenhum atendimento neste filtro"}
              texto={loading ? "" : "Troque o dia, o turno ou o mês, ou limpe o filtro de paciente."}
            />
          </div>
        )}

        {!erro && grupos.map(grupo => {
          const ajuste = ajusteDo(grupo);
          const podeMover = podeAjustar && !termoPaciente; // com filtro de paciente o plantão aparece pela metade
          return (
          <div className="planilha-grupo" key={`${grupo.dia_referencia}-${grupo.turno}`}>
            <div className={`planilha-plantao planilha-plantao-${grupo.turno.toLowerCase()}`}>
              <span className="planilha-plantao-titulo">
                <span className="planilha-plantao-turno">{grupo.turno === "DIURNO" ? "Diurno" : "Noturno"}</span>
                {formatDiaReferencia(grupo.dia_referencia)}
              </span>
              <span className="planilha-plantao-acoes">
                {podeAjustar && ajuste.ordem.length > 0 && (
                  <button
                    type="button"
                    className="btn-ordem-automatica no-print"
                    onClick={() => handleOrdemAutomatica(grupo)}
                    title="A ordem deste plantão foi arrumada à mão"
                  >↺ Ordem automática</button>
                )}
                <span className="planilha-plantao-contador">{grupo.items.length} atendimento{grupo.items.length !== 1 ? "s" : ""}</span>
              </span>
            </div>

            <div className="planilha-tabela-scroll">
            <table className="planilha-tabela">
              <thead>
                <tr>
                  <th className="no-print" aria-label="Copiar linha"></th>
                  {podeMover && <th className="no-print" title="Mudar a posição na planilha" aria-label="Mover"></th>}
                  <th className="col-reg cel-num">Reg.</th>
                  <th className="col-nome">Nome</th>
                  <th className="col-nasc">Nascimento</th>
                  <th className="col-idade">Idade</th>
                  <th className="col-sexo">Sexo</th>
                  <th className="col-cor">Cor</th>
                  <th className="col-cidade">Cidade</th>
                  <th className="col-hora">Hora</th>
                  <th className="col-cpf">CPF</th>
                  <th className="col-sus">SUS</th>
                  <th className="col-aba">Aba</th>
                  <th className="col-end">Endereço</th>
                  <th className="col-tel">Telefone</th>
                </tr>
              </thead>
              <tbody>
                {grupo.items.map((item, indice) => {
                  const duplicata = !!item.repetido;
                  const dtnascBR = parseDateFromDB(item.dtnasc);
                  const horaSistema = formatHora(item.data_atendimento);
                  const horaAjustada = ajuste.horas[item.atendimento_id];
                  const hora = horaAjustada ?? horaSistema;
                  const campos = [
                    item.registro ?? "",
                    item.nome || "",
                    dtnascBR || "",
                    dtnascBR ? calcularIdadeEm(dtnascBR, new Date(item.data_atendimento)) : "",
                    item.sexo || "",
                    formatRaca(item.raca) === "—" ? "" : formatRaca(item.raca),
                    item.cidade || "",
                    hora,
                    item.num_cpf ? formatCPF(item.num_cpf) : "",
                    item.cns ? formatCNS(item.cns) : "",
                    LABEL_PROCEDENCIA[item.procedencia] ?? item.procedencia ?? "",
                    item.endereco || "",
                    item.telefone ? formatTelefone(item.telefone) : "",
                  ];
                  const linhaCopia = campos.join("\t");
                  return (
                    <tr
                      key={item.atendimento_id}
                      data-atendimento={item.atendimento_id}
                      className={[duplicata && "linha-duplicata", !duplicata && copiarFixo(item) && "copiar-fixo"].filter(Boolean).join(" ")}
                    >
                      <td className="cel-copiar no-print">
                        {duplicata ? (
                          <button
                            type="button"
                            className="btn-excluir-duplicata"
                            onClick={() => handleExcluirDuplicata(item)}
                            title="Excluir duplicata"
                          >✕</button>
                        ) : (
                          <button
                            type="button"
                            className="btn-copiar-linha"
                            onClick={() => handleCopiarLinha(item, linhaCopia)}
                            title="Copiar linha (cola direto nas colunas do Excel)"
                          >
                            {copiadoId === item.atendimento_id ? "✓" : "⧉"}
                          </button>
                        )}
                      </td>
                      {podeMover && (
                        <td className="cel-mover no-print">
                          <button type="button" onClick={() => handleMover(grupo, indice, -1)} disabled={indice === 0} title="Subir">▲</button>
                          <button type="button" onClick={() => handleMover(grupo, indice, 1)} disabled={indice === grupo.items.length - 1} title="Descer">▼</button>
                        </td>
                      )}
                      <td className="cel-num">
                        {editRegId === item.atendimento_id ? (
                          <span className="cel-registro-edit no-print">
                            <CampoNumero
                              value={editRegVal}
                              onChange={e => setEditRegVal(e.target.value)}
                              onKeyDown={e => { if (e.key === "Enter") handleSalvarRegistro(item); if (e.key === "Escape") setEditRegId(null); }}
                              autoFocus
                            />
                            <button className="btn-salvar-registro" onClick={() => handleSalvarRegistro(item)} aria-label="Salvar registro">✓</button>
                            <button className="btn-cancelar-registro" onClick={() => setEditRegId(null)} aria-label="Cancelar">✕</button>
                          </span>
                        ) : (
                          <button
                            type="button"
                            className="registro-editavel"
                            title="Clique para editar o registro"
                            onClick={() => { setEditRegId(item.atendimento_id); setEditRegVal(item.registro != null ? String(item.registro) : ""); }}
                          >
                            {item.registro ?? "—"}
                          </button>
                        )}
                      </td>
                      <td className="cel-nome">
                        {item.nome || "—"}
                        {duplicata && (
                          <span
                            className="pg-selo pg-selo-erro badge-duplicata no-print"
                            title={`Registrado de novo às ${formatHora(item.repetido.data_atendimento)} — fica o registro mais novo`}
                          >
                            Repetido
                          </span>
                        )}
                      </td>
                      <td>{dtnascBR || "—"}</td>
                      <td>{dtnascBR ? calcularIdadeEm(dtnascBR, new Date(item.data_atendimento)) : "—"}</td>
                      <td>{item.sexo || "—"}</td>
                      <td>{formatRaca(item.raca)}</td>
                      <td className="cel-cidade">{item.cidade || "—"}</td>
                      <td>
                        {editHoraId === item.atendimento_id ? (
                          <span className="cel-registro-edit cel-hora-edit no-print">
                            <input
                              type="time"
                              value={editHoraVal}
                              onChange={e => setEditHoraVal(e.target.value)}
                              onKeyDown={e => { if (e.key === "Enter") handleSalvarHora(grupo, item); if (e.key === "Escape") setEditHoraId(null); }}
                              autoFocus
                            />
                            <button className="btn-salvar-registro" onClick={() => handleSalvarHora(grupo, item)} aria-label="Salvar hora">✓</button>
                            <button className="btn-cancelar-registro" onClick={() => setEditHoraId(null)} aria-label="Cancelar">✕</button>
                          </span>
                        ) : !podeAjustar ? (
                          <span className={horaAjustada ? "hora-ajustada" : undefined}>{hora}</span>
                        ) : (
                          <button
                            type="button"
                            className={`registro-editavel${horaAjustada ? " hora-ajustada" : ""}`}
                            title={horaAjustada
                              ? `Hora ajustada na planilha (no sistema: ${horaSistema}). Clique para mudar; apague para voltar.`
                              : "Clique para ajustar a hora (só na planilha)"}
                            onClick={() => { setEditHoraId(item.atendimento_id); setEditHoraVal(hora); }}
                          >
                            {hora}
                          </button>
                        )}
                      </td>
                      <td>{item.num_cpf ? formatCPF(item.num_cpf) : "—"}</td>
                      <td>{item.cns ? formatCNS(item.cns) : "—"}</td>
                      <td className="cel-aba">{LABEL_PROCEDENCIA[item.procedencia] ?? item.procedencia ?? ""}</td>
                      <td className="cel-endereco">{item.endereco || "—"}</td>
                      <td>{item.telefone ? formatTelefone(item.telefone) : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            </div>
          </div>
          );
        })}
      </div>
    </div>
  );
}
