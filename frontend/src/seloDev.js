// Aviso de ambiente: no Dev o /health responde env "development" e a tela ganha
// um selo âmbar, pra ninguém confundir a aba com a do sistema de verdade.
export async function marcarAmbienteDev() {
  try {
    const { env } = await (await fetch("/health")).json();
    if (env !== "development") return;
    const selo = document.createElement("div");
    selo.className = "selo-dev no-print";
    selo.textContent = "DEV";
    document.body.appendChild(selo);
    document.title = `DEV · ${document.title}`;
  } catch {
    // sem resposta: segue sem o selo
  }
}
