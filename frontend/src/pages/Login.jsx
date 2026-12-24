// Tela de login.
import { useState } from "react";
import { login } from "../services/auth";
import { AVISO_AUTORIA } from "../autoria";
import "./Login.css";
import CampoSenha from "../components/ui/CampoSenha";

export default function Login({ onLogin }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  // Terminal de recepção fica ligado o tempo todo — por padrão a sessão
  // dura muito tempo (praticamente não expira), só some se desmarcar aqui
  // (ex.: alguém acessando de outro computador, não o fixo da recepção).
  const [manterConectado, setManterConectado] = useState(true);
  const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setErro("");
    setCarregando(true);
    try {
      const res = await login(username.trim(), password, manterConectado);
      onLogin(res.data); // { username, role }
    } catch (err) {
      const msg = err.response?.data?.message || "Não foi possível entrar. Tente novamente.";
      setErro(msg);
    } finally {
      setCarregando(false);
    }
  }

  return (
    <div className="login-page">
      <form className="login-card" onSubmit={handleSubmit}>
        <span className="login-brand">HMPCF</span>
        <h1>Acesso ao sistema</h1>

        <label className="login-field">
          Usuário
          <input
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoFocus
            autoComplete="username"
          />
        </label>

        <label className="login-field">
          Senha
          <CampoSenha
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
          />
        </label>

        <label className="login-lembrar">
          <input
            type="checkbox"
            checked={manterConectado}
            onChange={(e) => setManterConectado(e.target.checked)}
          />
          Manter conectado neste aparelho
        </label>

        {erro && <p className="login-erro">{erro}</p>}

        <button type="submit" className="login-entrar" disabled={carregando || !username || !password}>
          {carregando ? "Entrando…" : "Entrar"}
        </button>
      </form>
      <p className="login-autoria">{AVISO_AUTORIA}</p>
    </div>
  );
}
