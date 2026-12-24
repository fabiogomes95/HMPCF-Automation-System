// Formatação e validação de documentos, datas e textos.
export function apenasNumeros(v) {
  return (v || "").replace(/\D/g, "");
}

// Valor com "*" já veio mascarado do servidor (acesso de fora do hospital):
// mostra como está.
export function formatCPF(v) {
  if (String(v).includes("*")) return v;
  const d = apenasNumeros(v).slice(0, 11);
  if (d.length <= 3) return d;
  if (d.length <= 6) return `${d.slice(0, 3)}.${d.slice(3)}`;
  if (d.length <= 9)
    return `${d.slice(0, 3)}.${d.slice(3, 6)}.${d.slice(6)}`;
  return `${d.slice(0, 3)}.${d.slice(3, 6)}.${d.slice(6, 9)}-${d.slice(9)}`;
}

export function formatCNS(v) {
  if (String(v).includes("*")) return v;
  const d = apenasNumeros(v).slice(0, 15);
  if (d.length <= 3) return d;
  if (d.length <= 7) return `${d.slice(0, 3)} ${d.slice(3)}`;
  if (d.length <= 11)
    return `${d.slice(0, 3)} ${d.slice(3, 7)} ${d.slice(7)}`;
  return `${d.slice(0, 3)} ${d.slice(3, 7)} ${d.slice(7, 11)} ${d.slice(11)}`;
}

export function formatDateBR(v) {
  const d = apenasNumeros(v).slice(0, 8);
  if (d.length <= 2) return d;
  if (d.length <= 4) return `${d.slice(0, 2)}/${d.slice(2)}`;
  return `${d.slice(0, 2)}/${d.slice(2, 4)}/${d.slice(4)}`;
}

export function parseDateToDB(v) {
  const partes = v.split("/");
  if (partes.length === 3) {
    return `${partes[2]}${partes[1]}${partes[0]}`;
  }
  return v;
}

export function parseDateFromDB(v) {
  if (!v) return "";
  const d = apenasNumeros(v);
  if (d.length === 8) return `${d.slice(6, 8)}/${d.slice(4, 6)}/${d.slice(0, 4)}`;
  return v;
}

export function formatTelefone(v) {
  const d = apenasNumeros(v).slice(0, 11);
  if (!d) return "";
  if (d.length <= 2) return `(${d}`;
  if (d.length <= 6) return `(${d.slice(0, 2)}) ${d.slice(2)}`;
  // 10 dígitos: fixo (84) 3333-4444 — separador após 4º dígito do número
  if (d.length <= 10) return `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}`;
  // 11 dígitos: celular (84) 99999-4444
  return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`;
}

// "31/02/1990" e "01/13/2026" não existem; o Date aceitaria e viraria outro dia.
export function dataBRExiste(texto) {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(texto || "");
  if (!m) return false;
  const d = new Date(+m[3], +m[2] - 1, +m[1]);
  return d.getFullYear() === +m[3] && d.getMonth() === +m[2] - 1 && d.getDate() === +m[1];
}

export function calcularIdade(dtnasc) {
  if (!dtnasc) return null;
  const partes = dtnasc.split("/");
  if (partes.length !== 3) return null;
  const dia = parseInt(partes[0], 10);
  const mes = parseInt(partes[1], 10);
  const ano = parseInt(partes[2], 10);
  if (!dataBRExiste(dtnasc)) return null;

  const hoje = new Date();
  const nasc = new Date(ano, mes - 1, dia);

  let anos = hoje.getFullYear() - nasc.getFullYear();
  let meses = hoje.getMonth() - nasc.getMonth();
  let dias = hoje.getDate() - nasc.getDate();

  if (dias < 0) {
    meses--;
    const mesAnterior = new Date(hoje.getFullYear(), hoje.getMonth(), 0);
    dias += mesAnterior.getDate();
  }
  if (meses < 0) {
    anos--;
    meses += 12;
  }

  return { anos, meses, dias };
}

export function formatarIdade(idade) {
  if (!idade) return "";
  if (idade.anos > 0)
    return `${idade.anos} ${idade.anos === 1 ? "ANO" : "ANOS"}`;
  if (idade.meses > 0)
    return `${idade.meses} ${idade.meses === 1 ? "MÊS" : "MESES"}`;
  return `${idade.dias} ${idade.dias === 1 ? "DIA" : "DIAS"}`;
}

export function validarCPF(cpf) {
  const d = apenasNumeros(cpf);
  if (d.length !== 11) return false;
  if (/^(\d)\1{10}$/.test(d)) return false;

  let sum = 0;
  for (let i = 0; i < 9; i++) sum += parseInt(d[i], 10) * (10 - i);
  let resto = sum % 11;
  const dig1 = resto < 2 ? 0 : 11 - resto;
  if (dig1 !== parseInt(d[9], 10)) return false;

  sum = 0;
  for (let i = 0; i < 10; i++) sum += parseInt(d[i], 10) * (11 - i);
  resto = sum % 11;
  const dig2 = resto < 2 ? 0 : 11 - resto;
  if (dig2 !== parseInt(d[10], 10)) return false;

  return true;
}

export function validarCNS(cns) {
  const d = apenasNumeros(cns);
  if (d.length !== 15) return false;
  if (!["1", "2", "7", "8", "9"].includes(d[0])) return false;

  let sum = 0;
  for (let i = 0; i < 15; i++) sum += parseInt(d[i], 10) * (15 - i);
  return sum % 11 === 0;
}

export function horaAtual() {
  const agora = new Date();
  return `${String(agora.getHours()).padStart(2, "0")}:${String(agora.getMinutes()).padStart(2, "0")}`;
}

export function dataAtual() {
  const agora = new Date();
  return `${String(agora.getDate()).padStart(2, "0")}/${String(agora.getMonth() + 1).padStart(2, "0")}/${agora.getFullYear()}`;
}

// Data LOCAL (horário do hospital) em "YYYY-MM-DD" / hora em "HH:MM".
// Não usar toISOString(): converte pra UTC e, das 21h às 23h59, vira o dia seguinte.
export function dataLocalISO(d = new Date()) {
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function horaLocal(d = new Date()) {
  return d.toTimeString().slice(0, 5);
}

// "YYYY-MM-DD" → "DD/MM/YYYY" sem passar por Date (new Date("2026-09-01")
// é meia-noite UTC = 31/08 21h em Brasília, mostrava o dia anterior).
export function isoParaBR(iso) {
  if (!iso || iso.length < 10) return "";
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}`;
}

// Data e hora de um instante (ISO com fuso, vindo da API) no horário local:
// "18/12/2026 13:52". Vazio vira "—".
export function formatDataHora(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return `${d.toLocaleDateString("pt-BR")} ${horaDe(iso)}`;
}

// Só a hora local "HH:MM" de um instante ISO.
export function horaDe(iso) {
  const d = new Date(iso);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

// 1234 → "1.234"
export const formatNumero = (n) => (n ?? 0).toLocaleString("pt-BR");
// "1 entrada" / "2 entradas" (nunca "entrada(s)")
export const plural = (n, um, varios) => `${formatNumero(n)} ${n === 1 ? um : varios}`;

// Mínimo pra senha NOVA -- manter igual a SENHA_MIN em backend/app/services/auth_service.py
// (o servidor confere de novo; aqui é só pra avisar antes de mandar).
export const SENHA_MIN = 6;
