// Tela da recepção: acha ou cadastra o paciente, registra o atendimento e imprime.
import { useState, useRef, useEffect, useCallback } from "react";
import {
  buscarPaciente,
  criarPaciente,
  atualizarPaciente,
  criarAtendimento,
  atualizarAtendimento,
} from "../services/api";
import {
  apenasNumeros,
  formatDateBR,
  parseDateToDB,
  parseDateFromDB,
  formatTelefone,
  calcularIdade,
  dataBRExiste,
  formatarIdade,
  validarCPF,
  validarCNS,
  horaAtual,
  dataAtual,
} from "../utils";
import BoletimA4 from "../components/boletim/BoletimA4";
import ProcedenciaSelector from "../components/boletim/ProcedenciaSelector";
import { confirmar } from "../components/ui/Confirmar";
import "./Recepcao.css";

const vazio = {
  nome: "",
  nome_social: "",
  cns: "",
  num_cpf: "",
  dtnasc: "",
  sexo: "",
  raca: "03",
  maepcn: "",
  logpcn: "",
  numpcn: "",
  bairro_pcnte: "",
  ceppcn: "",
  cidade: "EXTREMOZ",
  estado: "RN",
  telefone: "",
  naturalidade: "",
  nacionalidade: "010",
  estado_civil: "",
  ocupacao: "",
  responsavel: "",
};

const camposTexto = [
  "nome", "nome_social", "maepcn", "logpcn",
  "numpcn", "bairro_pcnte", "cidade", "estado",
  "naturalidade", "estado_civil", "ocupacao", "responsavel",
];

function uc(v) {
  return v ? v.toUpperCase() : v;
}

// `manual` (vindo da Correção, só TI): { documento, data: "DD/MM/AAAA", hora: "HH:MM" }
// -- cadastra/registra um atendimento NOVO com data/hora escolhidas, usando
// a A4 completa (mesmo fluxo da recepção). Relógio parado desde o início.
// Até 22/12/2026 o endereço do botão Família ficava no navegador sem prazo.
localStorage.removeItem("ultimo_endereco");

// Nome escrito por cima de um já registrado é de outra pessoa? Completar o nome
// ou corrigir até 2 letras não é. Comparar só o primeiro nome não serve: há
// Marias e Josés demais.
export function outroPaciente(antes, depois) {
  const limpo = (n) => (n || "").trim().toUpperCase().replace(/\s+/g, " ");
  const a = limpo(antes), b = limpo(depois);
  if (!a || !b || a.startsWith(b) || b.startsWith(a)) return false;
  // quantas letras mudaram de um pro outro (distância de edição)
  let linha = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    let diagonal = linha[0];
    linha[0] = i;
    for (let j = 1; j <= b.length; j++) {
      const acima = linha[j];
      linha[j] = Math.min(linha[j] + 1, linha[j - 1] + 1, diagonal + (a[i - 1] === b[j - 1] ? 0 : 1));
      diagonal = acima;
    }
  }
  return linha[b.length] > 2;
}

export default function Recepcao({ edicao = null, manual = null, onVoltar = null, documentoInicial = null }) {
  const [form, setForm] = useState({ ...vazio });
  const [pacienteId, setPacienteId] = useState(null);
  const [msg, setMsg] = useState("");
  const [aviso, setAviso] = useState("");
  const [idade, setIdade] = useState("");
  const [loading, setLoading] = useState(false);
  const [registrado, setRegistrado] = useState(false);
  // Contra atendimento em dobro: registradoRef vale na hora (o estado só no
  // próximo desenho -- um clique duplo no Imprimir ainda via "não registrado")
  // e gravacaoRef guarda a gravação em andamento, que o 2º clique reaproveita.
  const registradoRef = useRef(false);
  const docsRegistradosRef = useRef({ num_cpf: "", cns: "", nome: "" });
  const gravacaoRef = useRef(null);
  const [erroCpf, setErroCpf] = useState("");
  const [erroCns, setErroCns] = useState("");
  const [erroDtnasc, setErroDtnasc] = useState("");
  const [procedencia, setProcedencia] = useState("NORMAL");
  const [atdInfo, setAtdInfo] = useState({ data: "", hora: "", registro: "" });
  const [relogioAtivo, setRelogioAtivo] = useState(!manual);
  // um por campo: digitar o SUS não pode cancelar a busca do CPF
  const debounceRef = useRef({});
  const pacienteEncontradoRef = useRef(false);
  const cpfRef = useRef(null);
  const formRef = useRef(form);
  const pacienteIdRef = useRef(null);
  // Busca por documento em andamento, separada por campo (11 = CPF, 15 = CNS):
  // só a mais recente de cada campo pode preencher o form. Sem isso, uma
  // resposta atrasada (CPF corrigido no meio) carregaria o paciente do
  // documento anterior e o atendimento iria pro cadastro errado.
  const buscaDocRef = useRef({ 11: { seq: 0, doc: "" }, 15: { seq: 0, doc: "" } });
  // Marcam se a recepcionista digitou cidade/estado manualmente ANTES da busca
  // por CPF/CNS resolver. Sem isso, o valor padrão "EXTREMOZ"/"RN" do form em
  // branco é indistinguível de digitação manual, e o dado real do paciente
  // (de outra cidade) nunca prevalece na busca.
  const cidadeEditadaRef = useRef(false);
  const estadoEditadaRef = useRef(false);

  useEffect(() => {
    formRef.current = form;
  }, [form]);

  useEffect(() => {
    pacienteIdRef.current = pacienteId;
  }, [pacienteId]);

  useEffect(() => {
    cpfRef.current?.focus();
    if (manual) {
      setAtdInfo({ data: manual.data || dataAtual(), hora: manual.hora || horaAtual(), registro: "" });
      const doc = apenasNumeros(manual.documento || "");
      if (doc.length === 11) setForm(prev => ({ ...prev, num_cpf: doc }));
      if (doc.length === 15) setForm(prev => ({ ...prev, cns: doc }));
      // Confere de novo: se alguém cadastrou esse documento nesse meio tempo, já carrega.
      if (doc.length === 11 || doc.length === 15) autoBusca(doc);
    } else {
      setAtdInfo(prev => ({ ...prev, data: dataAtual(), hora: horaAtual(), registro: "" }));
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Relógio em tempo real — para completamente ao primeiro campo digitado
  useEffect(() => {
    if (!relogioAtivo) return;
    const tick = setInterval(() => {
      setAtdInfo(prev => ({
        ...prev,
        hora: horaAtual(),
        data: dataAtual(),
      }));
    }, 10000);
    return () => clearInterval(tick);
  }, [relogioAtivo]);

  function calcIdade(dtnasc) {
    const obj = calcularIdade(dtnasc);
    setIdade(obj ? formatarIdade(obj) : "");
  }

  // Com paciente já carregado, o documento sem cadastro vai ser gravado NELE:
  // certo para corrigir o número, errado se for outra pessoa.
  function avisarSemCadastro() {
    setMsg(pacienteEncontradoRef.current
      ? "Documento sem cadastro: a ficha continua do mesmo paciente. Se for outro, clique em Limpar."
      : "+ Novo paciente");
  }

  const autoBusca = useCallback(async (raw) => {
    if (raw.length !== 11 && raw.length !== 15) return;
    const busca = buscaDocRef.current[raw.length];
    const seq = ++busca.seq;
    busca.doc = raw;
    const atual = () => seq === busca.seq;
    setLoading(true);
    setMsg("");
    try {
      const res = await buscarPaciente(raw);
      if (!atual()) return;
      if (res.data) {
        pacienteEncontradoRef.current = true;
        const p = res.data;
        const dtnascEncontrada = parseDateFromDB(p.dtnasc);
        // Regra: dados digitados manualmente têm prioridade máxima.
        // CPF/CNS/integrações só preenchem campos que ainda estão vazios.
        // dtnascFinal precisa ser calculado ANTES do setForm: o callback do
        // setForm só roda quando o React processa a atualização (assíncrono
        // aqui, pois estamos fora de um event handler), então usar seu valor
        // logo abaixo (calcIdade/setAviso) pegaria undefined.
        // Exceção: se já havia outro paciente carregado (ex.: achado pelo SUS)
        // e o documento digitado pertence a um paciente diferente, o form
        // passa a ser inteiramente o do paciente encontrado -- senão os dados
        // do primeiro sobrescreveriam o cadastro do segundo ao registrar.
        const trocouPaciente =
          pacienteIdRef.current != null && pacienteIdRef.current !== p.id;
        if (trocouPaciente) {
          cidadeEditadaRef.current = false;
          estadoEditadaRef.current = false;
        }
        const preencheSeVazio = (atual, encontrado) =>
          !trocouPaciente && atual && String(atual).trim() !== "" ? atual : encontrado || "";
        const dtnascFinal = preencheSeVazio(formRef.current.dtnasc, dtnascEncontrada);
        setForm((prev) => {
          return {
            ...prev,
            nome: preencheSeVazio(prev.nome, p.nome),
            nome_social: preencheSeVazio(prev.nome_social, p.nome_social),
            cns: preencheSeVazio(prev.cns, p.cns),
            num_cpf: preencheSeVazio(prev.num_cpf, p.num_cpf),
            dtnasc: dtnascFinal,
            sexo: preencheSeVazio(prev.sexo, p.sexo),
            raca: preencheSeVazio(prev.raca, p.raca || "03"),
            maepcn: preencheSeVazio(prev.maepcn, p.maepcn),
            logpcn: preencheSeVazio(prev.logpcn, p.logpcn),
            numpcn: preencheSeVazio(prev.numpcn, p.numpcn),
            bairro_pcnte: preencheSeVazio(prev.bairro_pcnte, p.bairro_pcnte),
            ceppcn: preencheSeVazio(prev.ceppcn, p.ceppcn),
            // cidade/estado não usam preencheSeVazio: o form em branco já nasce
            // com "EXTREMOZ"/"RN" preenchidos (não vazios), então essa função
            // sempre trataria o default como "digitação manual" e nunca deixaria
            // o valor real do paciente (vindo do banco) prevalecer. Aqui o dado
            // do banco só perde se a recepcionista já tiver editado o campo à mão.
            cidade: cidadeEditadaRef.current ? prev.cidade : (p.cidade || "EXTREMOZ"),
            estado: estadoEditadaRef.current ? prev.estado : (p.estado || "RN"),
            telefone: preencheSeVazio(prev.telefone, formatTelefone(p.telefone)),
            naturalidade: preencheSeVazio(prev.naturalidade, p.naturalidade),
            nacionalidade: preencheSeVazio(prev.nacionalidade, "010"),
            estado_civil: preencheSeVazio(prev.estado_civil, p.estado_civil),
            ocupacao: preencheSeVazio(prev.ocupacao, p.ocupacao),
            responsavel: preencheSeVazio(prev.responsavel, p.responsavel),
          };
        });
        setPacienteId(p.id);
        setErroCpf("");
        setErroCns("");
        calcIdade(dtnascFinal);
        setMsg(trocouPaciente
          ? `⚠ Documento pertence a ${p.nome} — dados carregados`
          : "✓ Paciente encontrado");
        if (!dtnascFinal || dtnascFinal.trim() === "") {
          setAviso("⚠️ Data de nascimento ausente — atualize");
        } else {
          setAviso("");
        }
      } else {
        avisarSemCadastro();
      }
    } catch (err) {
      if (!atual()) return;
      if (err?.response?.status === 404) {
        avisarSemCadastro();
      } else {
        setMsg("Erro ao buscar");
      }
    } finally {
      if (atual()) {
        busca.doc = "";
        setLoading(false);
      }
    }
  }, []);

  function agendarBusca(raw, tamanho) {
    clearTimeout(debounceRef.current[tamanho]);
    if (raw.length === tamanho) debounceRef.current[tamanho] = setTimeout(() => autoBusca(raw), 300);
  }

  // Ficha limpa: o que ainda ia ser buscado, ou está a caminho, era do paciente anterior.
  function descartarBuscas() {
    for (const tamanho of [11, 15]) {
      clearTimeout(debounceRef.current[tamanho]);
      buscaDocRef.current[tamanho].seq++;
      buscaDocRef.current[tamanho].doc = "";
    }
    setLoading(false);
  }

  useEffect(() => () => Object.values(debounceRef.current).forEach(clearTimeout), []); // eslint-disable-line react-hooks/exhaustive-deps

  // O documento que estava sendo buscado foi alterado antes da resposta chegar:
  // a resposta que vier já não vale pra esse campo.
  function descartarBuscaSeMudou(raw, tamanho) {
    const busca = buscaDocRef.current[tamanho];
    if (busca.doc && busca.doc !== raw) {
      busca.seq++;
      busca.doc = "";
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!edicao) return;
    setAtdInfo({ data: edicao.data, hora: edicao.hora, registro: "" });
    setProcedencia(edicao.procedencia || "NORMAL");
    setMsg("");
    setRegistrado(false);
    registradoRef.current = false;
    pacienteEncontradoRef.current = false;
    cidadeEditadaRef.current = false;
    estadoEditadaRef.current = false;
    if (edicao.documento) {
      autoBusca(edicao.documento);
    }
  }, [edicao, autoBusca]);

  // Veio do "Abrir na Recepção" do Histórico: já busca o paciente pelo documento.
  useEffect(() => {
    if (edicao || manual || !documentoInicial) return;
    autoBusca(String(documentoInicial).replace(/\D/g, ""));
  }, [documentoInicial, edicao, manual, autoBusca]);

  function congelarRelogio() {
    setRelogioAtivo(false);
  }

  function handleCPFChange(e) {
    const raw = apenasNumeros(e.target.value).slice(0, 11);
    clearTimeout(debounceRef.current[11]);
    descartarBuscaSeMudou(raw, 11);
    novaFichaSeRegistrada("num_cpf", raw);
    if (raw.length >= 1) congelarRelogio();
    setForm((prev) => ({ ...prev, num_cpf: raw }));
    if (raw.length === 11 && !validarCPF(raw)) {
      setErroCpf("CPF inválido");
      setMsg("CPF inválido");
      return;
    }
    setErroCpf("");
    if (raw.length < 11) setMsg("");
    agendarBusca(raw, 11);
  }

  function handleCNSChange(e) {
    const raw = apenasNumeros(e.target.value).slice(0, 15);
    clearTimeout(debounceRef.current[15]);
    descartarBuscaSeMudou(raw, 15);
    novaFichaSeRegistrada("cns", raw);
    if (raw.length >= 1) congelarRelogio();
    setForm((prev) => ({ ...prev, cns: raw }));
    if (raw.length === 15 && !validarCNS(raw)) {
      setErroCns("CNS inválido");
      setMsg("CNS inválido");
      return;
    }
    setErroCns("");
    if (raw.length < 15) setMsg("");
    agendarBusca(raw, 15);
  }

  function handleChange(e) {
    congelarRelogio();
    const { name, value } = e.target;
    if (name === "cidade") cidadeEditadaRef.current = true;
    if (name === "estado") estadoEditadaRef.current = true;
    if (camposTexto.includes(name)) {
      setForm((prev) => ({ ...prev, [name]: uc(value) }));
    } else {
      setForm((prev) => ({ ...prev, [name]: value }));
    }
  }

  function handleDtnascChange(e) {
    congelarRelogio();
    const fmt = formatDateBR(e.target.value);
    setForm((prev) => ({ ...prev, dtnasc: fmt }));
    calcIdade(fmt);
    if (calcularIdade(fmt)) setErroDtnasc("");
  }

  function handleTelChange(e) {
    congelarRelogio();
    const fmt = formatTelefone(e.target.value);
    setForm((prev) => ({ ...prev, telefone: fmt }));
  }

  function handleRacaChange(cod) {
    congelarRelogio();
    setForm((prev) => ({ ...prev, raca: cod }));
  }

  function handleSexoChange(v) {
    congelarRelogio();
    setForm((prev) => ({ ...prev, sexo: v }));
  }

  function handleProcedenciaChange(v) {
    setProcedencia(v);
  }

  function handleAtdDataChange(e) {
    congelarRelogio();
    const raw = formatDateBR(e.target.value);
    setAtdInfo((prev) => ({ ...prev, data: raw }));
  }

  function handleAtdHoraChange(e) {
    congelarRelogio();
    let v = e.target.value.replace(/[^0-9:]/g, "").slice(0, 5);
    if (v.length === 2 && !v.includes(":")) v += ":";
    setAtdInfo((prev) => ({ ...prev, hora: v }));
  }

  function handleAtdRegistroChange(e) {
    const v = e.target.value.replace(/\D/g, "").slice(0, 4);
    setAtdInfo((prev) => ({ ...prev, registro: v }));
  }

  function prepararDados() {
    const dados = { ...form };
    dados.num_cpf = apenasNumeros(dados.num_cpf);
    dados.cns = apenasNumeros(dados.cns);
    dados.telefone = apenasNumeros(dados.telefone);
    if (dados.dtnasc) dados.dtnasc = parseDateToDB(dados.dtnasc);
    for (const k of camposTexto) {
      if (dados[k]) dados[k] = uc(dados[k]);
    }
    return dados;
  }

  function validar() {
    const erros = [];

    const nomeStr = (form.nome || "").trim();
    if (!nomeStr) {
      erros.push({ campo: "nome", msg: "Nome é obrigatório." });
    } else if (nomeStr.length < 3) {
      erros.push({ campo: "nome", msg: "Nome muito curto (mínimo 3 caracteres)." });
    }

    if (!form.sexo) {
      erros.push({ campo: "sexo", msg: "Selecione o sexo (M ou F)." });
    }

    // CPF/CNS agora são opcionais -- deixando os dois em branco, o backend
    // marca sem_documento sozinho (usado futuramente na exportação BPA).

    if (!form.dtnasc || form.dtnasc.trim() === "") {
      erros.push({ campo: "dtnasc", msg: "Data de nascimento é obrigatória." });
    } else {
      const partes = form.dtnasc.split("/");
      if (!dataBRExiste(form.dtnasc)) {
        erros.push({ campo: "dtnasc", msg: "Data de nascimento inválida." });
      } else {
        const nasc = new Date(
          parseInt(partes[2], 10),
          parseInt(partes[1], 10) - 1,
          parseInt(partes[0], 10)
        );
        const hoje = new Date();
        hoje.setHours(0, 0, 0, 0);
        if (nasc > hoje) {
          erros.push({ campo: "dtnasc", msg: "Data de nascimento não pode ser futura." });
        } else if ((hoje - nasc) / (1000 * 60 * 60 * 24 * 365) > 130) {
          erros.push({ campo: "dtnasc", msg: "Data de nascimento absurda (mais de 130 anos)." });
        }
      }
    }

    // Incompletas, o servidor usaria o horário de agora sem avisar.
    if (!dataBRExiste(atdInfo.data)) {
      erros.push({ campo: "atendimento", msg: "Confira a data do atendimento (DD/MM/AAAA)." });
    } else if (!/^([01]?\d|2[0-3]):[0-5]\d$/.test(atdInfo.hora || "")) {
      erros.push({ campo: "atendimento", msg: "Confira a hora do atendimento (HH:MM)." });
    }

    return erros;
  }

  // Registrar e Imprimir passam por aqui. Clique enquanto grava não cria outro
  // atendimento: espera e devolve o resultado da mesma gravação.
  function handleAtendimento() {
    if (gravacaoRef.current) return gravacaoRef.current;
    if (!edicao && registradoRef.current) return Promise.resolve(true); // já gravado
    const gravacao = gravarAtendimento().finally(() => { gravacaoRef.current = null; });
    gravacaoRef.current = gravacao;
    return gravacao;
  }

  async function gravarAtendimento() {
    const erros = validar();
    if (erros.length > 0) {
      setErroDtnasc(erros.find(e => e.campo === "dtnasc")?.msg || "");
      setMsg(erros[0].msg);
      return false;
    }
    setErroDtnasc("");
    setLoading(true);
    setMsg("");
    setAviso("");
    try {
      const dados = prepararDados();
      let id = pacienteId;

      if (edicao) {
        // Modo edição: atualiza paciente + atendimento existente
        if (id) await atualizarPaciente(id, dados);
        // paciente_id vai junto: se o CPF digitado era de outro cadastro, o
        // atendimento passa pra ele (o backend ignora se for o mesmo).
        await atualizarAtendimento(edicao.atendimentoId, {
          paciente_id: id,
          data_atendimento: atdInfo.data,
          hora_atendimento: atdInfo.hora,
          procedencia,
        });
        setMsg("✓ Atendimento atualizado!");
      } else {
        // Modo novo: cria ou atualiza paciente + cria atendimento
        if (id) {
          await atualizarPaciente(id, dados);
        } else {
          id = await criarOuAproveitarPaciente(dados);
          setPacienteId(id);
        }
        await criarAtendimento({
          paciente_id: id,
          data_atendimento: atdInfo.data,
          hora_atendimento: atdInfo.hora,
          registro: atdInfo.registro,
          procedencia,
        });
        // Salva endereço e telefone para o botão Família — só atualiza se o paciente tem algum dado
        if (dados.logpcn || dados.numpcn || dados.bairro_pcnte || dados.telefone) {
          sessionStorage.setItem("ultimo_endereco", JSON.stringify({
            logpcn:       dados.logpcn       || "",
            numpcn:       dados.numpcn       || "",
            bairro_pcnte: dados.bairro_pcnte || "",
            telefone:     dados.telefone     || "",
          }));
        }
        registradoRef.current = true;
        docsRegistradosRef.current = { num_cpf: dados.num_cpf, cns: dados.cns, nome: dados.nome };
        setMsg("✓ Registrado!");
        setRegistrado(true);
      }
      return true;
    } catch (err) {
      const data = err.response?.data || {};
      const msg = data.detail || data.message || "Erro ao registrar";
      setMsg(typeof msg === "string" ? msg : JSON.stringify(msg));
      return false;
    } finally {
      setLoading(false);
    }
  }

  function handleFamilia() {
    try {
      const salvo = sessionStorage.getItem("ultimo_endereco");
      if (!salvo) return;
      const { logpcn, numpcn, bairro_pcnte, telefone } = JSON.parse(salvo);
      setForm(prev => ({
        ...prev,
        logpcn,
        numpcn,
        bairro_pcnte,
        telefone: telefone || prev.telefone,
      }));
    } catch {
      // valor corrompido — ignora
    }
  }

  // Atendimento já gravado e outro CPF/SUS COMPLETO digitado sem clicar em
  // Limpar: é o próximo paciente. Sem isso o Imprimir saía sem gravar, na ficha
  // anterior. Apagar ou redigitar o mesmo número não mexe na ficha (limpar aí
  // faria a recepção registrar de novo, em dobro).
  function novaFichaSeRegistrada(campo, valor) {
    if (edicao || manual || !registradoRef.current) return;
    const completo = valor.length === (campo === "num_cpf" ? 11 : 15);
    if (completo && valor !== docsRegistradosRef.current[campo]) limparFicha();
  }

  // Mesmo caso, começando pelo nome: a recepção escreve o próximo paciente por
  // cima. Aqui só pergunta (pode ser correção do nome), ao sair do campo e não a
  // cada tecla.
  async function conferirNomeRegistrado() {
    if (edicao || manual || !registradoRef.current) return;
    const novo = (formRef.current.nome || "").trim();
    const antes = docsRegistradosRef.current.nome;
    if (!outroPaciente(antes, novo)) return;
    const outro = await confirmar({
      titulo: "Outro paciente?",
      mensagem: `O atendimento de ${antes} já foi registrado.\n${novo} é outro paciente?`,
      botao: "Começar ficha nova",
    });
    if (!outro) {
      docsRegistradosRef.current = { ...docsRegistradosRef.current, nome: novo }; // não pergunta de novo
      return;
    }
    limparFicha();
    setForm({ ...vazio, nome: novo });
  }

  function handleLimpar() {
    limparFicha();
    cpfRef.current?.focus();
  }

  function limparFicha() {
    descartarBuscas();
    setRelogioAtivo(true);
    setRegistrado(false);
    registradoRef.current = false;
    setForm({ ...vazio });
    setPacienteId(null);
    setMsg("");
    setAviso("");
    setIdade("");
    setErroCpf("");
    setErroCns("");
    setErroDtnasc("");
    setProcedencia("NORMAL");
    pacienteEncontradoRef.current = false;
    cidadeEditadaRef.current = false;
    estadoEditadaRef.current = false;
    setAtdInfo({ data: dataAtual(), hora: horaAtual(), registro: "" });
  }

  // Outro PC pode ter cadastrado o mesmo CPF/CNS entre a busca e o Registrar:
  // o servidor responde 409 ("já existe"). Em vez de obrigar a digitar de novo,
  // usa esse cadastro e segue com o atendimento. Não sobrescreve o cadastro do
  // outro PC (campo vazio desta ficha apagaria o que ele preencheu).
  async function criarOuAproveitarPaciente(dados) {
    try {
      return (await criarPaciente(dados)).data.id;
    } catch (err) {
      if (err.response?.status !== 409) throw err;
      // o conflito pode ser no CPF ou no cartão SUS: tenta os dois
      for (const documento of [dados.num_cpf, dados.cns].filter(Boolean)) {
        let existente;
        try {
          existente = (await buscarPaciente(documento)).data;
        } catch (erroBusca) {
          if (erroBusca.response?.status === 404) continue;
          throw erroBusca;
        }
        return existente.id;
      }
      throw err;
    }
  }

  async function handleImprimir() {
    // Recepção às vezes esquece de clicar "Registrar Atendimento" e vai
    // direto pro Imprimir -- registra na hora, sem diálogo, só então abre
    // a impressão. Em modo edição o atendimento já existe, não precisa.
    if (!edicao && !registradoRef.current) {
      const ok = await handleAtendimento();
      if (!ok) return; // erro já aparece no msg-badge -- não imprime sem registrar
    }
    window.print();
  }

  const msgOk = msg.startsWith("✓");

  return (
    <div className="recepcao">
      <header className="recepcao-header no-print">
        <div className="header-left">
          <img src="/img/brasao-extremoz.png" className="header-brasao" alt="Brasão" />
          <h1>HMPCF — Recepção</h1>
          {edicao && (
            <span className="badge-edicao">Editando #{edicao.atendimentoId}</span>
          )}
          {manual && (
            <span className="badge-edicao">Correção — atendimento manual (confira data e hora)</span>
          )}
        </div>
        <div className="header-right">
          {/* um selo verde só: com mensagem de sucesso ela já diz o estado do paciente */}
          {pacienteId && !(msg && msgOk) && <span className="badge-ok">✓ Paciente</span>}
          {loading && <span className="badge-loading">⏳</span>}
          {msg && (
            <span className={`msg-badge ${msgOk ? "msg-badge-ok" : "msg-badge-erro"}`}>
              {msg}
            </span>
          )}
          {aviso && (
            <span className="msg-badge msg-badge-aviso">
              {aviso}
            </span>
          )}
        </div>
      </header>

      <div className="recepcao-acoes no-print">
        <button
          onClick={handleAtendimento}
          className={`btn-atendimento${registrado ? " feito" : ""}`}
          disabled={loading || registrado}
        >
          {loading ? "Processando..." : edicao ? "Salvar Alterações" : registrado ? "✓ Registrado" : "Registrar Atendimento"}
        </button>
        <button onClick={handleImprimir} className="btn-imprimir" aria-busy={loading}>
          Imprimir
        </button>
        {edicao || manual ? (
          <button onClick={onVoltar} className="btn-limpar">
            {manual ? "← Voltar à Correção" : "← Voltar ao Histórico"}
          </button>
        ) : (
          <button onClick={handleLimpar} className="btn-limpar">
            Limpar
          </button>
        )}
      </div>

      <div className="recepcao-main">
        <div className="recepcao-sidebar no-print">
          <ProcedenciaSelector
            value={procedencia}
            onChange={handleProcedenciaChange}
          />
        </div>

        <div className="recepcao-boletim">
          <BoletimA4
            form={form}
            idade={idade}
            atdInfo={atdInfo}
            onDataChange={handleAtdDataChange}
            onHoraChange={handleAtdHoraChange}
            onRegistroChange={handleAtdRegistroChange}
            onCPFChange={handleCPFChange}
            onCNSChange={handleCNSChange}
            onDtnascChange={handleDtnascChange}
            onTelChange={handleTelChange}
            onRacaChange={handleRacaChange}
            onSexoChange={handleSexoChange}
            onFieldChange={handleChange}
            onNomeBlur={conferirNomeRegistrado}
            cpfRef={cpfRef}
            erroCpf={erroCpf}
            erroCns={erroCns}
            erroDtnasc={erroDtnasc}
            onFamilia={handleFamilia}
          />
        </div>
      </div>
    </div>
  );
}
