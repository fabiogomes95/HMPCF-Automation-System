// Regras e utilitários da Planilha de atendimentos (sem React): rótulos, idade na
// data do atendimento, agrupamento por plantão, ordem manual e cópia pro Excel.
// Separado de PlanilhaAtendimentos.jsx (etapa 8) -- a tela só importa daqui.
import { horaDe, isoParaBR } from "../../utils";

export const LABEL_PROCEDENCIA = {
  SAMU: "SAMU",
  TROCA: "TROCA",
  OBS: "UBS",
  GUARDA: "GUARDA",
  NORMAL: "", // "em normal deixar em branco"
};

// Código de raça/cor padrão BPA-SUS (paciente.raca) -- "03" (parda) é o
// padrão quando a recepção não indica nada no boletim.
const LABEL_RACA = {
  "01": "BRANCA",
  "1": "BRANCA",
  "02": "PRETA",
  "2": "PRETA",
  "03": "PARDA",
  "3": "PARDA",
  "04": "AMARELA",
  "4": "AMARELA",
  "05": "INDÍGENA",
  "5": "INDÍGENA",
};

export function formatRaca(raca) {
  if (!raca) return "—";
  return LABEL_RACA[raca] ?? raca;
}

// Mesma regra de turno/dia_referencia do backend (recepcao_service.py) --
// diurno 07h-18h59, noturno 19h-06h59 (referenciado pelo dia em que
// começou), sempre no horário de Brasília, não no fuso do navegador/PC.
export function turnoVigenteInfo() {
  const partes = new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Sao_Paulo",
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", hour12: false,
  }).formatToParts(new Date());
  const obter = tipo => Number(partes.find(p => p.type === tipo)?.value);
  const ano = obter("year");
  const mes = obter("month");
  const dia = obter("day");
  const hora = obter("hour");

  let turno = "NOTURNO";
  let dataRef = new Date(ano, mes - 1, dia);
  if (hora >= 7 && hora < 19) {
    turno = "DIURNO";
  } else if (hora < 7) {
    dataRef = new Date(ano, mes - 1, dia - 1);
  }

  const anoRef = dataRef.getFullYear();
  const mesRef = String(dataRef.getMonth() + 1).padStart(2, "0");
  const diaRef = String(dataRef.getDate()).padStart(2, "0");

  return { turno, diaISO: `${anoRef}-${mesRef}-${diaRef}`, mesISO: `${anoRef}-${mesRef}` };
}

export const formatHora = horaDe;
export const formatDiaReferencia = isoParaBR;

// Idade NA DATA do atendimento (não a idade atual) -- é isso que a planilha
// manual sempre registrou, já que é o dado relevante pro atendimento daquele dia.
export function calcularIdadeEm(dtnascBR, dataReferencia) {
  const partes = (dtnascBR || "").split("/");
  if (partes.length !== 3) return "";
  const [diaStr, mesStr, anoStr] = partes;
  const nasc = new Date(Number(anoStr), Number(mesStr) - 1, Number(diaStr));
  if (Number.isNaN(nasc.getTime())) return "";
  // Nascimento depois do atendimento (erro de digitação em dado antigo): sem idade
  if (nasc > dataReferencia) return "";

  let anos = dataReferencia.getFullYear() - nasc.getFullYear();
  let meses = dataReferencia.getMonth() - nasc.getMonth();
  let dias = dataReferencia.getDate() - nasc.getDate();
  if (dias < 0) {
    meses--;
    const mesAnterior = new Date(dataReferencia.getFullYear(), dataReferencia.getMonth(), 0);
    dias += mesAnterior.getDate();
  }
  if (meses < 0) {
    anos--;
    meses += 12;
  }

  // Ano: só o número. Bebê: "5M" (meses) ou "12D" (dias), senão "5" parecia 5 anos.
  if (anos > 0) return `${anos}`;
  if (meses > 0) return `${meses}M`;
  return `${dias}D`;
}

// Copia texto pro clipboard. `navigator.clipboard` só existe em contexto
// seguro (HTTPS ou localhost) -- a segunda máquina da recepção acessa por
// http://IP:8001 (não é contexto seguro), então cai no fallback via
// textarea + execCommand, que funciona em HTTP normal.
export async function copiarTexto(texto) {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(texto);
      return true;
    } catch {
      // cai pro fallback abaixo
    }
  }
  const textarea = document.createElement("textarea");
  textarea.value = texto;
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.focus();
  textarea.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  document.body.removeChild(textarea);
  return ok;
}

// Agrupa a lista (já ordenada cronologicamente pelo backend) em blocos
// consecutivos de mesmo dia_referencia + turno, igual às linhas separadoras
// da planilha original ("PLANTAO DIURNO/NOTURNO DD/MM/YYYY").
export function agruparPorPlantao(items) {
  const grupos = [];
  for (const item of items) {
    const ultimo = grupos[grupos.length - 1];
    if (ultimo && ultimo.dia_referencia === item.dia_referencia && ultimo.turno === item.turno) {
      ultimo.items.push(item);
    } else {
      grupos.push({ dia_referencia: item.dia_referencia, turno: item.turno, items: [item] });
    }
  }
  return grupos;
}

// Refresh rápido: a recepção copia os dados em tempo real. Só vale quando a
// tela está num plantão específico -- aí busca SÓ aquele plantão (~100-200
// linhas). Vendo o mês todo, cada refresh baixa ~6 mil linhas, então fica
// no intervalo lento.
export const REFRESH_PLANTAO_MS = 4000;
// Botão ⧉ fica à vista (sem precisar apontar) no último atendimento gravado e
// nos que chegaram há menos de 5 min e ainda não foram copiados -- quem passa
// pro Excel vê de cara o que falta copiar. "Já copiado" fica guardado neste PC.
export const COPIAR_FIXO_MS = 5 * 60 * 1000;
export const CHAVE_COPIADOS = "planilha-copiados";
export function lerCopiados() {
  try { return new Set(JSON.parse(localStorage.getItem(CHAVE_COPIADOS) || "[]")); }
  catch { return new Set(); }
}
export const REFRESH_MES_MS = 30000;

export function porHorario(a, b) {
  return new Date(a.data_atendimento) - new Date(b.data_atendimento);
}

// Ajustes manuais (ordem/hora) que a recepção faz na planilha -- só visual,
// guardados no servidor fora do banco (planilha_ajustes_service.py).
export function chaveAjuste(diaReferencia, turno) {
  return `${diaReferencia}|${turno}`;
}

// Minutos desde o começo do plantão: no noturno, 01:00 vem depois de 23:00.
function minutosNoPlantao(hhmm, turno) {
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + m + (turno === "NOTURNO" && h < 7 ? 24 * 60 : 0);
}

// Ordem de um plantão: pelo registro (01, 02...); quem não tem registro
// entra pelo horário, logo depois de quem chegou antes dele. Se a recepção
// arrumou a ordem à mão, vale a dela -- paciente novo (que ainda não estava
// na ordem salva) entra logo depois de quem vem antes dele na ordem automática.
export function ordenarPlantao(items, turno, ajuste) {
  const horas = ajuste?.horas || {};
  const minutos = new Map(items.map(i => [
    i.atendimento_id,
    minutosNoPlantao(horas[i.atendimento_id] ?? formatHora(i.data_atendimento), turno),
  ]));
  const t = item => minutos.get(item.atendimento_id);

  const lista = items.filter(i => i.registro != null).sort((a, b) => a.registro - b.registro || t(a) - t(b));
  const semRegistro = items.filter(i => i.registro == null).sort((a, b) => t(a) - t(b));
  for (const item of semRegistro) {
    let pos = 0;
    lista.forEach((outro, i) => { if (t(outro) <= t(item)) pos = i + 1; });
    lista.splice(pos, 0, item);
  }

  const ordemSalva = ajuste?.ordem;
  if (!ordemSalva?.length) return lista;
  const porId = new Map(lista.map(i => [i.atendimento_id, i]));
  const final = ordemSalva.filter(id => porId.has(id)).map(id => porId.get(id));
  const naLista = new Set(final);
  lista.forEach((item, idx) => {
    if (naLista.has(item)) return;
    let pos = 0;
    for (let j = idx - 1; j >= 0; j--) {
      const k = final.indexOf(lista[j]);
      if (k >= 0) { pos = k + 1; break; }
    }
    final.splice(pos, 0, item);
    naLista.add(item);
  });
  return final;
}
