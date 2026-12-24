// Moldura do sistema: login, menu e a tela escolhida, conforme o perfil.
import { useEffect, useRef, useState } from "react";
import Recepcao from "./pages/Recepcao";
import Historico from "./pages/Historico";
import PlanilhaAtendimentos from "./pages/PlanilhaAtendimentos";
import Auditoria from "./pages/Auditoria";
import Painel from "./pages/Painel";
import Bpa from "./pages/bpa/Bpa";
import GerenciarUsuarios from "./pages/GerenciarUsuarios";
import Correcao from "./pages/Correcao";
import AlterarSenha from "./pages/AlterarSenha";
import Login from "./pages/Login";
import Diretoria from "./pages/diretoria/Diretoria";
import Psicologia from "./pages/psicologia/Psicologia";
import { getMe, logout } from "./services/auth";
import { setOnUnauthorized } from "./services/api";
import { AVISO_AUTORIA } from "./autoria";
import { ConfirmacaoHost } from "./components/ui/Confirmar";
import { AvisosHost, avisar } from "./components/ui/Avisos";
import Versao from "./components/Versao";
import TelaComErro from "./components/TelaComErro";
import "./App.css";

// Abas do menu e quais papéis enxergam cada uma. O backend também bloqueia
// o que é só da TI (TIUser) -- esconder aqui é conveniência, não segurança.
// grupo "ti": ferramentas de administração, no fim do menu depois de um divisor.
// "senha" não vira aba: fica no menu do nome do usuário (canto direito).
const TELAS = [
  // Diretoria no computador: as telas dela (Hoje, Pacientes, Volume) dentro do menu do sistema.
  { id: "painel-diretoria", rotulo: "Painel", papeis: ["diretoria"] },
  { id: "recepcao",  rotulo: "Recepção",  papeis: ["recepcao", "ti", "faturamento"] },
  // Em que dias o paciente veio (sistema + planilhas manuais desde 2021) — achar o boletim impresso.
  // Juntou o antigo Histórico e as Entradas (dez/2026).
  // Diretoria só consulta Histórico e Planilha (o backend só deixa ela LER essas rotas).
  { id: "historico", rotulo: "Histórico", papeis: ["recepcao", "ti", "faturamento", "diretoria"] },
  { id: "planilha",  rotulo: "Planilha",  papeis: ["recepcao", "ti", "faturamento", "diretoria"] },
  // Psicologia: área fechada (sigilo) -- o perfil psicologia só vê esta tela; a TI entra pra suporte.
  { id: "psicologia", rotulo: "Psicologia", papeis: ["psicologia", "ti"] },
  // BPA fala com o BPA local do notebook (Firebird/BPA Magnético) -- em PC sem BPA mostra "desligado"
  { id: "bpa",       rotulo: "BPA",       papeis: ["faturamento", "ti"] },
  { id: "painel",    rotulo: "Painel",    papeis: ["ti"] },
  // Correção: só a TI (exclui atendimento, lança manual, remove repetidos)
  { id: "correcao",  rotulo: "Correção",  papeis: ["ti"], grupo: "ti" },
  { id: "auditoria", rotulo: "Auditoria", papeis: ["ti"], grupo: "ti" },
  { id: "usuarios",  rotulo: "Usuários",  papeis: ["ti"], grupo: "ti" },
  { id: "senha",     rotulo: "Trocar senha", papeis: ["ti", "diretoria", "psicologia"], noMenuDoUsuario: true },
];

// Abas que vêm primeiro no menu de cada papel (a 1ª é a que abre ao entrar) --
// o faturamento trabalha no BPA e no Histórico.
const PRIMEIRAS = { faturamento: ["bpa", "historico"] };

// Diretoria no celular continua com o app próprio; no computador (tela larga)
// entra no menu do sistema, só com as telas de consulta.
const TELA_LARGA = "(min-width: 900px)";
function useTelaLarga() {
  const [larga, setLarga] = useState(() => window.matchMedia(TELA_LARGA).matches);
  useEffect(() => {
    const mq = window.matchMedia(TELA_LARGA);
    const mudou = () => setLarga(mq.matches);
    mq.addEventListener("change", mudou);
    return () => mq.removeEventListener("change", mudou);
  }, []);
  return larga;
}

export default function App() {
  const [tela, setTelaState] = useState(() => {
    const salva = sessionStorage.getItem("hmpcf_tela");
    return TELAS.some((t) => t.id === salva) ? salva : null; // null = primeira aba do papel
  });
  // Atendimento manual vindo da Correção (TI): A4 completa, atendimento NOVO,
  // com data/hora escolhidas lá. Ver Recepcao `manual`.
  const [manual, setManual] = useState(null);
  // "Abrir na Recepção" do Histórico: CPF/SUS que a Recepção já abre buscando.
  const [documentoInicial, setDocumentoInicial] = useState(null);

  // tela de antes da atual: o "Cancelar" do Alterar senha volta pra ela
  const telaAnteriorRef = useRef(null);
  function setTela(novaTela) {
    if (novaTela !== tela) telaAnteriorRef.current = tela;
    sessionStorage.setItem("hmpcf_tela", novaTela);
    setTelaState(novaTela);
  }

  // null = ainda verificando sessão · undefined-like "sem usuário" = false
  const [usuario, setUsuario]     = useState(null);
  const telaLarga = useTelaLarga();
  const [verificando, setVerificando] = useState(true);

  // Busca /auth/me e reflete no estado. Usado tanto na carga inicial quanto
  // depois de "Sair" -- no terminal fixo da recepção (acesso local) o backend
  // loga de volta sozinho aqui, então os dois pontos usam a mesma lógica.
  async function refreshUsuario() {
    try {
      const res = await getMe();
      setUsuario(res.data);
      return res.data;
    } catch {
      setUsuario(null);
      return null;
    }
  }

  useEffect(() => {
    // Qualquer chamada que volte 401 (sessão expirou no meio do uso) derruba
    // a tela pro login de novo, sem precisar cada página tratar isso na mão.
    setOnUnauthorized(() => setUsuario(null));

    refreshUsuario().finally(() => setVerificando(false));
  }, []);

  async function handleSair() {
    sessionStorage.removeItem("ultimo_endereco"); // endereço do botão Família
    const usuarioAnterior = usuario;
    try {
      await logout();
    } catch {
      avisar("Sem conexão com o servidor: a sessão pode continuar aberta neste computador.", "erro");
    } finally {
      const novoUsuario = await refreshUsuario();
      // Se voltou logado como outro usuário (auto-login local), avisa --
      // "Sair" não deixou o terminal deslogado, só voltou pro padrão.
      if (novoUsuario && usuarioAnterior && novoUsuario.username !== usuarioAnterior.username) {
        avisar(`Sessão encerrada. Este terminal continua liberado como ${novoUsuario.username}.`, "info");
      }
    }
  }

  function navRecepcao() {
    setManual(null);
    setDocumentoInicial(null);
    setTela("recepcao");
  }

  function abrirNaRecepcao(documento) {
    setManual(null);
    setDocumentoInicial({ documento, em: Date.now() }); // "em": abrir o mesmo de novo remonta
    setTela("recepcao");
  }

  function abrirManual(dados) {
    setManual(dados);
    setTela("recepcao");
  }

  function fecharManual() {
    setManual(null);
    setTela("correcao");
  }

  if (verificando) {
    return null; // evita "piscar" a tela de login antes de saber se já tem sessão
  }

  if (!usuario) {
    return (
      <Login
        onLogin={(u) => {
          sessionStorage.removeItem("hmpcf_tela"); // login novo abre na primeira aba do papel
          setTelaState(null);
          setUsuario(u);
        }}
      />
    );
  }

  // Diretoria no celular: app próprio, sem o menu do sistema.
  if (usuario.role === "diretoria" && !telaLarga) {
    return <Diretoria usuario={usuario} onSair={handleSair} />;
  }

  // Tela salva de outro login (ex.: TI -> faturamento no mesmo navegador) cai
  // na primeira aba permitida em vez de abrir algo que esse papel não vê.
  const primeiras = PRIMEIRAS[usuario.role] || [];
  const ordem = (t) => (primeiras.includes(t.id) ? primeiras.indexOf(t.id) : primeiras.length);
  const telasPermitidas = TELAS.filter((t) => t.papeis.includes(usuario.role))
    .sort((a, b) => ordem(a) - ordem(b));
  const telaAtual = telasPermitidas.some((t) => t.id === tela) ? tela : telasPermitidas[0]?.id;
  const abas = telasPermitidas.filter((t) => !t.noMenuDoUsuario);
  const doUsuario = telasPermitidas.filter((t) => t.noMenuDoUsuario);
  const abrirTela = (id) => (id === "recepcao" ? navRecepcao() : setTela(id));

  return (
    <>
      <nav className="app-nav no-print">
        <span className="app-nav-brand">HMPCF</span>
        {abas.map((t, i) => (
          <span key={t.id} className="app-nav-item">
            {t.grupo === "ti" && abas[i - 1]?.grupo !== "ti" && <span className="app-nav-divisor" aria-hidden="true" />}
            <button
              className={`app-nav-btn${telaAtual === t.id ? " ativo" : ""}`}
              aria-current={telaAtual === t.id ? "page" : undefined}
              onClick={() => abrirTela(t.id)}
            >
              {t.rotulo}
            </button>
          </span>
        ))}
        <MenuUsuario
          nome={usuario.nome_exibicao || usuario.username}
          itens={doUsuario}
          ativo={telaAtual}
          onAbrir={abrirTela}
          onSair={handleSair}
        />
      </nav>

      <TelaComErro key={telaAtual}>
      {telaAtual === "recepcao" && (
        <Recepcao
          // key: trocar de modo (normal/manual) remonta a tela do zero
          key={manual ? "manual" : documentoInicial ? `doc-${documentoInicial.em}` : "normal"}
          documentoInicial={manual ? null : documentoInicial?.documento}
          manual={manual}
          onVoltar={fecharManual}
        />
      )}
      {telaAtual === "historico" && (
        <Historico
          podeImportar={usuario.role === "ti"}
          onAbrirRecepcao={usuario.role === "diretoria" ? undefined : abrirNaRecepcao}
        />
      )}
      {telaAtual === "planilha" && <PlanilhaAtendimentos podeAjustar={["recepcao", "ti"].includes(usuario.role)} />}
      {telaAtual === "painel" && <Painel />}
      {telaAtual === "auditoria" && <Auditoria />}
      {telaAtual === "usuarios" && <GerenciarUsuarios usuarioAtual={usuario} />}
      {telaAtual === "correcao" && (
        <Correcao onAbrirA4={abrirManual} podeExcluir={usuario.role === "ti"} />
      )}
      {telaAtual === "senha" && <AlterarSenha onCancelar={() => abrirTela(telaAnteriorRef.current && telaAnteriorRef.current !== "senha" ? telaAnteriorRef.current : telasPermitidas[0].id)} />}
      {telaAtual === "bpa" && <Bpa />}
      {telaAtual === "psicologia" && <Psicologia suporte={usuario.role === "ti"} />}
      {telaAtual === "painel-diretoria" && <Diretoria usuario={usuario} onSair={handleSair} embutido />}
      </TelaComErro>

      <footer className="app-rodape no-print">{AVISO_AUTORIA} · <Versao /></footer>
      <ConfirmacaoHost />
      <AvisosHost />
    </>
  );
}

// Nome do usuário no canto direito: abre Trocar senha (quando o papel pode) e Sair.
function MenuUsuario({ nome, itens, ativo, onAbrir, onSair }) {
  const [aberto, setAberto] = useState(false);
  const caixaRef = useRef(null);
  useEffect(() => {
    if (!aberto) return;
    const fora = (e) => { if (!caixaRef.current?.contains(e.target)) setAberto(false); };
    const esc = (e) => { if (e.key === "Escape") setAberto(false); };
    document.addEventListener("mousedown", fora);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", fora); document.removeEventListener("keydown", esc); };
  }, [aberto]);

  // Sem itens extras (recepção, faturamento): só o botão Sair, como sempre foi.
  if (!itens.length) {
    return (
      <button className="app-nav-btn app-nav-usuario app-nav-sair" onClick={onSair}>
        Sair ({nome})
      </button>
    );
  }
  const escolher = (fn) => { setAberto(false); fn(); };
  return (
    <div className="app-nav-usuario app-nav-menu" ref={caixaRef}>
      <button
        className={`app-nav-btn${itens.some((t) => t.id === ativo) ? " ativo" : ""}`}
        aria-haspopup="menu"
        aria-expanded={aberto}
        onClick={() => setAberto((v) => !v)}
      >
        {nome} ▾
      </button>
      {aberto && (
        <div className="app-nav-lista" role="menu">
          {itens.map((t) => (
            <button key={t.id} role="menuitem" onClick={() => escolher(() => onAbrir(t.id))}>
              {t.rotulo}
            </button>
          ))}
          <div className="app-nav-lista-divisor" role="separator" />
          <button role="menuitem" className="app-nav-sair-item" onClick={() => escolher(onSair)}>Sair</button>
        </div>
      )}
    </div>
  );
}
