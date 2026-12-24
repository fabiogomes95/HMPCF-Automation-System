// Troca da própria senha.
import { useState } from "react";
import { alterarSenha, mensagemErro } from "../services/api";
import { SENHA_MIN } from "../utils";
import "./AlterarSenha.css";
import { avisar } from "../components/ui/Avisos";
import CampoSenha from "../components/ui/CampoSenha";

export default function AlterarSenha({ onCancelar }) {
  const [senhaAtual, setSenhaAtual]       = useState("");
  const [senhaNova, setSenhaNova]         = useState("");
  const [confirmar, setConfirmar]         = useState("");
  const [salvando, setSalvando]           = useState(false);
  const aviso = avisar;

  async function handleSubmit(e) {
    e.preventDefault();
    if (!senhaAtual || !senhaNova || !confirmar) return aviso("Preencha todos os campos.", "erro");
    if (senhaNova !== confirmar)                  return aviso("As senhas não coincidem.", "erro");
    if (senhaNova.length < SENHA_MIN)             return aviso(`A senha precisa ter pelo menos ${SENHA_MIN} caracteres.`, "erro");

    setSalvando(true);
    try {
      await alterarSenha(senhaAtual, senhaNova);
      aviso("Senha alterada com sucesso!");
      setSenhaAtual(""); setSenhaNova(""); setConfirmar("");
    } catch (err) {
      aviso(mensagemErro(err, "Erro ao alterar senha."), "erro");
    } finally {
      setSalvando(false);
    }
  }

  return (
    <div className="pg pg-estreita">
      <div className="pg-topo">
        <div>
          <h2 className="pg-titulo">Alterar senha</h2>
          <p className="pg-subtitulo">Troca a senha do login que está usando agora.</p>
        </div>
      </div>
      <form className="pg-card" onSubmit={handleSubmit}>
        <div className="pg-campos pg-campos-coluna">
          <label className="pg-campo">
            Senha atual
            <CampoSenha value={senhaAtual} onChange={e => setSenhaAtual(e.target.value)} autoComplete="current-password" autoFocus required />
          </label>
          <label className="pg-campo">
            Nova senha
            <CampoSenha value={senhaNova} onChange={e => setSenhaNova(e.target.value)} autoComplete="new-password" required />
            <span className="pg-dica">Pelo menos {SENHA_MIN} caracteres.</span>
          </label>
          <label className="pg-campo">
            Confirmar nova senha
            <CampoSenha value={confirmar} onChange={e => setConfirmar(e.target.value)} autoComplete="new-password" required />
          </label>
        </div>
        <div className="pg-acoes as-acoes">
          <button type="submit" className="pg-botao pg-botao-primario" disabled={salvando}>
            {salvando ? "Salvando…" : "Salvar nova senha"}
          </button>
          {onCancelar && (
            <button type="button" className="pg-botao" disabled={salvando} onClick={onCancelar}>Cancelar</button>
          )}
        </div>
      </form>
    </div>
  );
}
