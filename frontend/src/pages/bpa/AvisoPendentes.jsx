// Aviso de atendimentos digitados que ficaram fora do BPA Magnético.
import { useEffect, useState } from "react";
import { bpaLocal } from "../../services/bpaLocal";
import { plural } from "../../utils";

const br = (d) => d.toLocaleDateString("pt-BR");

// Do dia 1 do mês até hoje; nos primeiros 10 dias, pega também o mês anterior
// (a produção dele ainda costuma estar aberta).
export function periodoAberto(hoje = new Date()) {
  const mes = hoje.getDate() <= 10 ? hoje.getMonth() - 1 : hoje.getMonth();
  return [br(new Date(hoje.getFullYear(), mes, 1)), br(hoje)];
}

// Dias que JÁ foram importados no BPA Magnético e ainda têm gente digitada fora
// (a folha que aparece depois). Dia nunca importado é digitação em andamento.
export function diasIncompletos(dias = []) {
  return dias
    .filter((d) => d.total_banco > 0)
    .map((d) => ({ data: d.data, faltam: d.profissionais.reduce((s, p) => s + p.faltando_no_banco.length, 0) }))
    .filter((d) => d.faltam > 0);
}

export default function AvisoPendentes({ atualizar, aoAbrir }) {
  const [dias, setDias] = useState([]);

  useEffect(() => {
    let vale = true;
    bpaLocal.conferencia(...periodoAberto())
      .then((r) => { if (vale && r.sucesso) setDias(diasIncompletos(r.dias)); })
      .catch(() => {}); // sem Firebird ou BPA antigo: só não mostra o aviso
    return () => { vale = false; };
  }, [atualizar]);

  if (!dias.length) return null;
  const total = dias.reduce((s, d) => s + d.faltam, 0);
  const lista = dias.slice(0, 5).map((d) => `${d.data.slice(0, 5)} (${d.faltam})`).join(", ");

  return (
    <div className="bp-aviso alerta" style={{ marginTop: 0, marginBottom: 10, padding: "6px 12px" }} role="status">
      <div className="bp-linha" style={{ alignItems: "center" }}>
        <span style={{ flex: 1 }}>
          <b>{plural(total, "atendimento ainda não enviado", "atendimentos ainda não enviados")}</b>
          {" em dias já importados: "}{lista}{dias.length > 5 ? "…" : ""}
        </span>
        <button type="button" className="bp-btn-sec" onClick={aoAbrir}>Ver na Conferência</button>
      </div>
    </div>
  );
}
