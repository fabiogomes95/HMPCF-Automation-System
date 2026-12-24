// Pacientes com atendimento repetido no mês.
import { useState } from "react";
import { buscarPlanilhaMensal, excluirAtendimentoRepetido, mensagemErro } from "../services/api";
import { dataLocalISO, isoParaBR, parseDateFromDB, formatDataHora, plural } from "../utils";
import "./RepetidosMes.css";
import EstadoVazio from "../components/ui/EstadoVazio";
import { confirmar } from "../components/ui/Confirmar";
import { avisar } from "../components/ui/Avisos";

function mesAtual() {
  return dataLocalISO().slice(0, 7);
}

const formatarDtnasc = (dtnasc) => parseDateFromDB(dtnasc) || "—";

export default function RepetidosMes() {
  const [mes, setMes]               = useState(mesAtual);
  const [repetidos, setRepetidos]   = useState([]);
  const [buscando, setBuscando]     = useState(false);
  const [pesquisado, setPesquisado] = useState(false);
  const [removendo, setRemovendo]   = useState(new Set());
  const aviso = avisar;

  async function buscar() {
    const [ano, mesNum] = mes.split("-").map(Number);
    if (!ano || !mesNum) return;
    setBuscando(true);
    setPesquisado(false);
    setRepetidos([]);
    try {
      const res = await buscarPlanilhaMensal(ano, mesNum);
      // O servidor marca os repetidos (item.repetido = o registro que fica)
      setRepetidos((res.data.items || []).filter(i => i.repetido).map(i => ({ ...i, fica: i.repetido })));
      setPesquisado(true);
    } catch (err) {
      aviso(mensagemErro(err, "Erro ao buscar planilha."), "erro");
    } finally {
      setBuscando(false);
    }
  }

  async function remover(id) {
    setRemovendo(prev => new Set(prev).add(id));
    try {
      await excluirAtendimentoRepetido(id);
      setRepetidos(prev => prev.filter(r => r.atendimento_id !== id));
      return true;
    } catch (err) {
      aviso(mensagemErro(err, "Erro ao remover atendimento."), "erro");
      return false;
    } finally {
      setRemovendo(prev => { const s = new Set(prev); s.delete(id); return s; });
    }
  }

  async function removerTodos() {
    if (!(await confirmar({
      mensagem: `Remover todos os ${repetidos.length} atendimentos repetidos deste mês?`,
      botao: "Remover todos", perigo: true,
    }))) return;
    let falhas = 0;
    for (const r of [...repetidos]) {
      if (!(await remover(r.atendimento_id))) falhas++;
    }
    aviso(falhas ? `${plural(falhas, "atendimento não pôde ser removido", "atendimentos não puderam ser removidos")}.` : "Todos os repetidos foram removidos.", falhas ? "erro" : "ok");
  }

  return (
    <section className="pg-card rep">
      <h3 className="pg-card-titulo">Repetidos por mês</h3>
      <p className="pg-mudo rep-sub">
        Mesmo paciente (CPF, SUS ou nome + nascimento) registrado de novo no mesmo plantão em até 15 minutos,
        ou em até 1 hora se não houve outro paciente no meio — normalmente correção de endereço/cidade. Fica o
        registro mais novo; a lista mostra o anterior, que pode ser removido. Retornos depois disso não aparecem aqui.
      </p>

      <div className="pg-acoes rep-filtro">
        <input className="pg-input" type="month" aria-label="Mês" value={mes} onChange={e => setMes(e.target.value)} />
        <button className="pg-botao" onClick={buscar} disabled={buscando}>{buscando ? "Buscando…" : "Buscar repetidos"}</button>
      </div>

      {pesquisado && repetidos.length === 0 && (
        <EstadoVazio titulo="Nenhum repetido neste mês" texto="Os plantões deste mês não têm o mesmo paciente registrado duas vezes em seguida." />
      )}

      {repetidos.length > 0 && (
        <>
          <div className="rep-topo">
            <span className="pg-forte">{repetidos.length} repetido{repetidos.length !== 1 ? "s" : ""} encontrado{repetidos.length !== 1 ? "s" : ""}</span>
            <button className="pg-botao pg-botao-pequeno pg-botao-perigo" onClick={removerTodos}>Remover todos</button>
          </div>

          <div className="pg-tabela-caixa rep-caixa">
            <table className="pg-tabela rep-tabela">
              <thead>
                <tr>
                  <th>Paciente</th>
                  <th>Nascimento</th>
                  <th>Sai (anterior)</th>
                  <th>Fica (mais novo)</th>
                  <th className="rep-num">Intervalo</th>
                  <th>Plantão</th>
                  <th aria-label="Ações"></th>
                </tr>
              </thead>
              <tbody>
                {repetidos.map(r => (
                  <tr key={r.atendimento_id}>
                    <td className="pg-forte">{r.nome || "—"}</td>
                    <td>{formatarDtnasc(r.dtnasc)}</td>
                    <td>{formatDataHora(r.data_atendimento)} <span className="pg-mudo">· reg. {r.registro ?? "—"}</span></td>
                    <td>{formatDataHora(r.fica.data_atendimento)} <span className="pg-mudo">· reg. {r.fica.registro ?? "—"}</span></td>
                    <td className="rep-num">{Math.round((new Date(r.fica.data_atendimento) - new Date(r.data_atendimento)) / 60000)} min</td>
                    <td className="pg-mudo rep-plantao">{r.turno} {isoParaBR(r.dia_referencia)}</td>
                    <td>
                      <button
                        className="pg-botao pg-botao-pequeno pg-botao-perigo"
                        onClick={() => remover(r.atendimento_id)}
                        disabled={removendo.has(r.atendimento_id)}
                      >
                        {removendo.has(r.atendimento_id) ? "Removendo…" : "Remover"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
