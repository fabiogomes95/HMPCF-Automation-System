import { useEffect, useState } from "react";
import { mensagemErro, painelDiretoria } from "../../services/api";
import { Barras, Icone, ListaBarras, MESES, MESES_LONGOS, fmt, pct, procedenciasFormatadas } from "./pecas";
import { CabecalhoRelatorio, MargensImpressao } from "../../components/impressao/Impressao";

// Resumo do mês pra levar em reunião: uma página A4 que o próprio celular
// transforma em PDF (Imprimir › Compartilhar › Salvar em Arquivos). Sem
// gerar PDF no servidor: nenhum dado sai do sistema sem o diretor pedir.

function variacaoTexto(atual, anterior) {
  if (!anterior) return "sem base";
  const d = ((atual - anterior) / anterior) * 100;
  if (Math.abs(d) < 0.5) return "igual";
  return `${d > 0 ? "+" : "−"}${Math.abs(d).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`;
}

export default function ResumoMes({ onVoltar }) {
  const [mes, setMes] = useState(null);
  const [ano, setAno] = useState(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    Promise.all([painelDiretoria("mes"), painelDiretoria("12m")])
      .then(([m, a]) => { setMes(m.data); setAno(a.data); })
      .catch((err) => setErro(mensagemErro(err, "Não foi possível montar o resumo. Confira a conexão.")));
  }, []);

  const pronto = mes && ano;
  const gerado = pronto ? new Date(mes.gerado_em) : null;
  const d = mes?.destaques;

  return (
    <>
      <div className="dr-nao-imprime dr-resumo-acoes">
        <button className="dr-voltar" onClick={onVoltar}><Icone nome="voltar" /> Voltar</button>
        <button className="dr-botao" disabled={!pronto} onClick={() => window.print()}>
          <Icone nome="documento" /> Salvar PDF
        </button>
      </div>
      <p className="dr-sub dr-nao-imprime dr-dica-celular">
        No iPhone: toque em Salvar PDF, depois no botão de compartilhar da tela de impressão e em “Salvar em Arquivos”
        (ou mande direto pelo WhatsApp/e-mail).
      </p>

      {erro && <p className="dr-alerta" role="alert">{erro}</p>}
      {!pronto && !erro && <p className="dr-sub">Montando o resumo…</p>}

      {pronto && (
        <article className="dr-folha">
          <CabecalhoRelatorio
            titulo={`Resumo de atendimentos · ${MESES_LONGOS[gerado.getMonth()]} de ${gerado.getFullYear()}`}
            detalhe={`Dia 1 até ${gerado.getDate()}/${gerado.getMonth() + 1}, às ${gerado.toTimeString().slice(0, 5)}`}
          />
          {/* sem geradoEm: a data já está na frase "Fonte: … Gerado em" do fim */}
          <MargensImpressao pagina="resumo"
            continuacao={`Resumo de atendimentos · ${MESES_LONGOS[gerado.getMonth()]} de ${gerado.getFullYear()}`} />

          <div className="dr-folha-kpis">
            <div><span>Atendimentos</span><strong>{fmt(d.mes)}</strong></div>
            <div><span>Média por dia</span><strong>{fmt(mes.resumo.media_dia)}</strong></div>
            <div><span>Pacientes diferentes</span><strong>{fmt(mes.resumo.pacientes_unicos)}</strong></div>
            <div><span>De fora de Extremoz</span><strong>{pct(mes.fora_municipio.total, mes.resumo.total)}</strong></div>
          </div>

          <table className="dr-tabela">
            <thead><tr><th>Comparação (mesmo trecho do mês)</th><th>Atend.</th><th>Este mês</th></tr></thead>
            <tbody>
              <tr><td>{MESES[(gerado.getMonth() + 11) % 12]} (mês anterior)</td><td>{fmt(d.mes_anterior_parcial)}</td>
                <td>{variacaoTexto(d.mes, d.mes_anterior_parcial)}</td></tr>
              <tr><td>{MESES[gerado.getMonth()]}/{gerado.getFullYear() - 1} (ano anterior)</td><td>{fmt(d.mes_ano_anterior_parcial)}</td>
                <td>{variacaoTexto(d.mes, d.mes_ano_anterior_parcial)}</td></tr>
            </tbody>
          </table>

          <section>
            <h3>Atendimentos por dia</h3>
            <Barras altura={90} itens={mes.serie.map((s) => ({ titulo: s.chave.split("-").reverse().slice(0, 2).join("/"), valor: s.total }))} />
            {/* primeiro e último dia da série, pra quem lê o PDF saber o período das barras */}
            {mes.serie.length > 1 && (
              <div className="dr-eixo">
                <span>{mes.serie[0].chave.split("-").reverse().slice(0, 2).join("/")}</span>
                <span>{mes.serie[mes.serie.length - 1].chave.split("-").reverse().slice(0, 2).join("/")}</span>
              </div>
            )}
          </section>

          <div className="dr-folha-2col">
            <section><h3>Faixa etária</h3><ListaBarras itens={mes.faixas} /></section>
            <section><h3>Procedência</h3><ListaBarras itens={procedenciasFormatadas(mes.procedencias).slice(0, 6)} /></section>
            <section><h3>Bairros com mais atendimentos</h3><ListaBarras itens={mes.bairros} /></section>
            <section>
              <h3>De fora de Extremoz: {fmt(mes.fora_municipio.total)}</h3>
              {mes.fora_municipio.total > 0 ? <ListaBarras itens={mes.fora_municipio.cidades} /> : <p className="dr-sub">Nenhum.</p>}
            </section>
          </div>

          <section>
            <h3>Últimos 12 meses</h3>
            <table className="dr-tabela">
              <thead><tr><th>Mês</th><th>Atend.</th><th>Ano anterior</th><th>Variação</th></tr></thead>
              <tbody>
                {ano.serie.map((s) => {
                  const [a, m] = s.chave.split("-");
                  return (
                    <tr key={s.chave}>
                      <td>{MESES[+m - 1]}/{a}{s.chave === ano.serie[ano.serie.length - 1].chave ? " (parcial)" : ""}</td>
                      <td>{fmt(s.total)}</td><td>{fmt(s.ano_anterior)}</td><td>{variacaoTexto(s.total, s.ano_anterior)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>

          <p className="dr-folha-rodape">
            Fonte: sistema HMPCF (recepção) e, antes dele, planilhas manuais da recepção. Sem dados de pacientes
            identificados. Gerado em {gerado.toLocaleString("pt-BR")}.
          </p>
        </article>
      )}
    </>
  );
}
