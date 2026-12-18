import React from "react";
import ReactDOM from "react-dom/client";
import "./tokens.css"; // cores e medidas do sistema (antes de qualquer CSS de tela)
import "./estilos/padrao.css"; // peças comuns das telas (.pg-*)
import App from "./App";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
