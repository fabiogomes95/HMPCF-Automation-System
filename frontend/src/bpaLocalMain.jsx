// Entrada das telas do BPA servidas pelo BPA LOCAL (http://localhost:8503/ui/),
// sem o servidor do hospital: sem login e sem o menu do sistema. O BPA local só
// escuta em 127.0.0.1, então só quem está no próprio notebook chega aqui.
// Mesmas telas da aba BPA do sistema (pages/bpa/).
import React from "react";
import ReactDOM from "react-dom/client";
import "./tokens.css"; // as cores do BPA (--bp-*) apontam para estes tokens
import Bpa from "./pages/bpa/Bpa";
import { ConfirmacaoHost } from "./components/ui/Confirmar";
import { AvisosHost } from "./components/ui/Avisos";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <Bpa />
    <ConfirmacaoHost />
    <AvisosHost />
  </React.StrictMode>
);
