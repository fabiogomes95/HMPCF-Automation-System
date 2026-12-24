// Mensagem de lista ou busca vazia.
import "./ui.css";

/**
 * Estado vazio padrão: diz o que aconteceu e, se houver, o que fazer.
 * @param {{titulo: string, texto?: string, acao?: import("react").ReactNode}} props
 */
export default function EstadoVazio({ titulo, texto, acao }) {
  return (
    <div className="ui-vazio">
      <p className="ui-vazio-titulo">{titulo}</p>
      {texto && <p className="ui-vazio-texto">{texto}</p>}
      {acao && <div className="ui-vazio-acao">{acao}</div>}
    </div>
  );
}
