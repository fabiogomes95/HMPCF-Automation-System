import { useEffect, useState } from "react";
import "./impressao.css";

// Padrão único dos relatórios impressos / PDF (Planilha, Resumo do mês).
// O boletim de atendimento NÃO usa isto: tem folha e regras próprias.
//
// Cada relatório imprime numa folha com nome próprio (@page <pagina>), assim a
// orientação e as margens de um não vazam para os outros.

const HOSPITAL = "Hospital Municipal Presidente Café Filho";

export function dataHoraBR(d) {
  return d.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

// Hora da geração: atualiza na hora de imprimir (a tela pode estar aberta há horas).
export function useGeradoEm(inicial) {
  const [quando, setQuando] = useState(() => inicial || new Date());
  useEffect(() => {
    if (inicial) { setQuando(inicial); return undefined; }
    const atualizar = () => setQuando(new Date());
    window.addEventListener("beforeprint", atualizar);
    return () => window.removeEventListener("beforeprint", atualizar);
  }, [inicial]);
  return quando;
}

// Cabeçalho institucional: brasão, hospital, título e período/filtros.
// soImpressao: some na tela (a Planilha já tem o título dela na tela).
export function CabecalhoRelatorio({ titulo, detalhe, geradoEm, soImpressao = false }) {
  return (
    <header className={`imp-cabecalho${soImpressao ? " imp-so-impressao" : ""}`}>
      <img src="/img/apple-touch-icon.png" alt="" />
      <div>
        <strong>{HOSPITAL}</strong>
        <span>{titulo}</span>
        {(detalhe || geradoEm) && (
          <span className="imp-detalhe">
            {detalhe}{detalhe && geradoEm ? " · " : ""}{geradoEm ? `gerado em ${dataHoraBR(geradoEm)}` : ""}
          </span>
        )}
      </div>
    </header>
  );
}

const css = (t) => `"${String(t).replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;

// Rodapé (gerado em + "Página X de Y") e cabeçalho discreto de continuação a
// partir da 2ª página, nas margens da folha. Funciona na impressão do Edge/Chrome;
// o Safari do iPhone ainda não desenha essas margens (o PDF sai sem elas).
// Sem geradoEm o rodapé fica só "HMPCF" (o Resumo já escreve a data no texto).
export function MargensImpressao({ pagina, continuacao, geradoEm }) {
  const rodape = geradoEm ? `Gerado em ${dataHoraBR(geradoEm)} · HMPCF` : "HMPCF";
  const estilo = `
@page ${pagina} {
  @bottom-left { content: ${css(rodape)}; font: 8pt Arial, sans-serif; color: #555; }
  @bottom-right { content: "Página " counter(page) " de " counter(pages); font: 8pt Arial, sans-serif; color: #555; }
  @top-left { content: ${css(`${HOSPITAL.replace(" ", " ")} · ${continuacao} (continuação)`)}; font: 8pt Arial, sans-serif; color: #555; }
}
@page ${pagina}:first { @top-left { content: none; } }`;
  return <style>{estilo}</style>;
}
