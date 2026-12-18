import { useEffect, useState } from "react";
import { listarUsuarios, criarUsuario, resetarSenhaUsuario, toggleAtivoUsuario, mensagemErro } from "../services/api";
import { SENHA_MIN, formatDataHora } from "../utils";
import "./GerenciarUsuarios.css";
import EstadoVazio from "../components/ui/EstadoVazio";
import { avisar } from "../components/ui/Avisos";
import { confirmar } from "../components/ui/Confirmar";

const ROLES = ["recepcao", "faturamento", "ti", "diretoria"];
// Nome que aparece na tela; o valor gravado continua o de ROLES.
const ROTULO_PERFIL = { recepcao: "Recepção", faturamento: "Faturamento", ti: "TI", diretoria: "Diretoria" };

export default function GerenciarUsuarios({ usuarioAtual = null }) {
  const [usuarios, setUsuarios] = useState([]);
  const [loading, setLoading]   = useState(false);
  const [erro, setErro]         = useState("");

  // Formulário novo usuário
  const [novoForm, setNovoForm] = useState(false);
  const [novoUsername, setNovoUsername] = useState("");
  const [novoSenha, setNovoSenha]       = useState("");
  const [novoRole, setNovoRole]         = useState("recepcao");
  const [salvando, setSalvando]         = useState(false);

  // Reset de senha inline
  const [resetId, setResetId]     = useState(null);
  const [resetSenha, setResetSenha] = useState("");

  const aviso = avisar;

  async function carregar() {
    setLoading(true);
    setErro("");
    try {
      const res = await listarUsuarios();
      setUsuarios(res.data);
    } catch {
      setErro("Não foi possível carregar usuários.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { carregar(); }, []);

  async function handleCriar(e) {
    e.preventDefault();
    if (!novoUsername.trim() || !novoSenha.trim()) return;
    setSalvando(true);
    try {
      await criarUsuario({ username: novoUsername.trim(), password: novoSenha, role: novoRole });
      setNovoForm(false);
      setNovoUsername(""); setNovoSenha(""); setNovoRole("recepcao");
      aviso("Usuário criado.");
      carregar();
    } catch (err) {
      aviso(mensagemErro(err, "Erro ao criar usuário."), "erro");
    } finally {
      setSalvando(false);
    }
  }

  async function handleResetSenha(id) {
    if (!resetSenha.trim()) return;
    if (resetSenha.length < SENHA_MIN) return aviso(`A senha precisa ter pelo menos ${SENHA_MIN} caracteres.`, "erro");
    try {
      await resetarSenhaUsuario(id, resetSenha);
      setResetId(null); setResetSenha("");
      aviso("Senha redefinida — sessões abertas desse usuário foram encerradas.");
    } catch (err) {
      aviso(mensagemErro(err, "Erro ao redefinir senha."), "erro");
    }
  }

  async function handleToggleAtivo(u) {
    if (u.ativo && !(await confirmar({
      titulo: "Desativar usuário",
      mensagem: `Desativar ${u.username}? Ele não consegue mais entrar até ser ativado de novo.`,
      botao: "Desativar", perigo: true,
    }))) return;
    try {
      await toggleAtivoUsuario(u.id, !u.ativo);
      aviso(u.ativo ? "Usuário desativado." : "Usuário ativado.");
      carregar();
    } catch (err) {
      aviso(mensagemErro(err, "Erro ao alterar status."), "erro");
    }
  }

  return (
    <div className="pg">
      <div className="pg-topo">
        <div>
          <h2 className="pg-titulo">Usuários</h2>
          <p className="pg-subtitulo">Logins do sistema. Cada pessoa tem o seu: é ele que aparece na auditoria.</p>
        </div>
        {!novoForm && (
          <button className="pg-botao pg-botao-primario" onClick={() => setNovoForm(true)}>+ Novo usuário</button>
        )}
      </div>

      {erro && <div className="pg-mensagem pg-mensagem-erro">{erro}</div>}

      {novoForm && (
        <form className="pg-card gu-novo" onSubmit={handleCriar}>
          <h3 className="pg-card-titulo">Novo usuário</h3>
          <div className="pg-campos">
            <label className="pg-campo">
              Login
              <input value={novoUsername} onChange={e => setNovoUsername(e.target.value)} required autoFocus autoComplete="off" />
            </label>
            <label className="pg-campo">
              Senha
              <input type="password" value={novoSenha} onChange={e => setNovoSenha(e.target.value)} required minLength={SENHA_MIN} autoComplete="new-password" />
            </label>
            <label className="pg-campo">
              Perfil
              <select value={novoRole} onChange={e => setNovoRole(e.target.value)}>
                {ROLES.map(r => <option key={r} value={r}>{ROTULO_PERFIL[r]}</option>)}
              </select>
            </label>
          </div>
          <p className="pg-dica">A senha precisa ter pelo menos {SENHA_MIN} caracteres.</p>
          <div className="pg-acoes">
            <button type="submit" className="pg-botao pg-botao-primario" disabled={salvando}>{salvando ? "Salvando…" : "Criar usuário"}</button>
            <button type="button" className="pg-botao" onClick={() => setNovoForm(false)}>Cancelar</button>
          </div>
        </form>
      )}

      <div className={`pg-tabela-caixa${loading ? " pg-carregando" : ""}`}>
        {usuarios.length === 0 ? (
          <EstadoVazio titulo={loading ? "Carregando…" : "Nenhum usuário cadastrado"} />
        ) : (
          <table className="pg-tabela">
            <thead>
              <tr>
                <th>Login</th>
                <th>Perfil</th>
                <th>Último acesso</th>
                <th aria-label="Ações"></th>
              </tr>
            </thead>
            <tbody>
              {usuarios.map(u => (
                <tr key={u.id} className={u.ativo ? "" : "gu-inativo"}>
                  <td>
                    <span className="pg-forte">{u.username}</span>
                    {usuarioAtual?.username === u.username && <span className="gu-voce">você</span>}
                    {/* Destaque por exceção: só o inativo ganha selo */}
                    {!u.ativo && <span className="pg-selo pg-selo-alerta gu-selo">Inativo</span>}
                  </td>
                  <td>{ROTULO_PERFIL[u.role] ?? u.role}</td>
                  <td className="pg-mudo">{formatDataHora(u.last_login_at)}</td>
                  <td>
                    {resetId === u.id ? (
                      <span className="pg-acoes gu-acoes">
                        <input
                          className="pg-input gu-senha"
                          type="password"
                          placeholder="Nova senha"
                          aria-label={`Nova senha de ${u.username}`}
                          value={resetSenha}
                          onChange={e => setResetSenha(e.target.value)}
                          onKeyDown={e => {
                            if (e.key === "Enter") handleResetSenha(u.id);
                            if (e.key === "Escape") { setResetId(null); setResetSenha(""); }
                          }}
                          autoComplete="new-password"
                          autoFocus
                        />
                        <button className="pg-botao pg-botao-pequeno pg-botao-primario" onClick={() => handleResetSenha(u.id)}>Salvar</button>
                        <button className="pg-botao pg-botao-pequeno" onClick={() => { setResetId(null); setResetSenha(""); }}>Cancelar</button>
                      </span>
                    ) : (
                      <span className="pg-acoes gu-acoes">
                        <button className="pg-botao pg-botao-pequeno" onClick={() => { setResetId(u.id); setResetSenha(""); }}>Redefinir senha</button>
                        {/* não deixa desativar o próprio login (ficaria sem acesso) */}
                        {usuarioAtual?.username !== u.username && (
                          <button className={`pg-botao pg-botao-pequeno${u.ativo ? " pg-botao-perigo" : ""}`} onClick={() => handleToggleAtivo(u)}>
                            {u.ativo ? "Desativar" : "Ativar"}
                          </button>
                        )}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
