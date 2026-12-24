// Se uma tela quebrar, mostra o aviso no lugar de uma página em branco.
import { Component } from "react";
import { anotarErro } from "../erros";
import EstadoVazio from "./ui/EstadoVazio";

export default class TelaComErro extends Component {
  state = { quebrou: false };

  static getDerivedStateFromError() {
    return { quebrou: true };
  }

  componentDidCatch(erro) {
    anotarErro(erro);
  }

  render() {
    if (!this.state.quebrou) return this.props.children;
    return (
      <div style={{ padding: 32 }}>
        <EstadoVazio titulo="Esta tela teve um erro" texto="Aperte F5 para recarregar. Se repetir, avise a TI." />
      </div>
    );
  }
}
