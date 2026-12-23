import { useState } from "react";
import { bpaLocal } from "../../services/bpaLocal";
import { plural } from "../../utils";
import { avisar } from "../../components/ui/Avisos";

// Botão "Migrar agora" do card de pacientes: paciente lançado agora numa folha A4
// ainda não está no Firebird deste notebook -- leva na hora (a mesma migração da
// abertura do dia).
export default function MigrarAgora({ ocupado, aoTerminar }) {
  const [rodando, setRodando] = useState(false);

  async function migrar() {
    setRodando(true);
    try {
      const r = await bpaLocal.migrarAgora();
      if (!r.ok) return avisar(r.erro, "erro");
      let m;
      do {
        await new Promise((ok) => setTimeout(ok, 1500));
        m = (await bpaLocal.status()).migracao_auto;
      } while (m?.situacao === "rodando");
      if (m?.situacao !== "ok") return avisar(m?.erro || "Migração não terminou.", "erro");
      const atualizados = m.atualizados ? `, ${plural(m.atualizados, "atualizado", "atualizados")}` : "";
      avisar(`Migração concluída: ${plural(m.inseridos, "paciente novo", "pacientes novos")}${atualizados}.`);
      aoTerminar();
    } catch (e) {
      avisar(e.message, "erro");
    } finally {
      setRodando(false);
    }
  }

  return (
    <button
      type="button"
      className="bp-btn-sec"
      onClick={migrar}
      disabled={rodando || ocupado}
      title="Paciente lançado agora na folha A4 e não aparece? Traz os atendidos na recepção nos últimos 40 dias."
    >
      {rodando || ocupado ? "Migrando…" : "Migrar agora"}
    </button>
  );
}
