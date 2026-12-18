import { useState } from "react";
import "./ui.css";

// Campo de senha com o olho de mostrar/ocultar (o do Edge some: era fraco no
// fundo escuro e não existe no Chrome). Repassa tudo para o <input>.
export default function CampoSenha({ className = "", ...props }) {
  const [ver, setVer] = useState(false);
  return (
    <span className={`campo-senha ${className}`.trim()}>
      <input {...props} className="campo-senha-input" type={ver ? "text" : "password"} />
      <button
        type="button"
        className="campo-senha-olho"
        onClick={() => setVer((v) => !v)}
        aria-label={ver ? "Ocultar senha" : "Mostrar senha"}
        aria-pressed={ver}
        title={ver ? "Ocultar senha" : "Mostrar senha"}
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" />
          <circle cx="12" cy="12" r="3" />
          {ver && <line x1="3" y1="3" x2="21" y2="21" />}
        </svg>
      </button>
    </span>
  );
}
