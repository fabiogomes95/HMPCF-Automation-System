// Service worker das telas da diretoria: só notificações (Web Push).
// De propósito NÃO guarda nada em cache -- dado de paciente não fica no
// aparelho (LGPD) e a tela sempre mostra o que está no servidor.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
  let dados = {};
  try { dados = event.data ? event.data.json() : {}; } catch { dados = { body: event.data?.text() }; }
  event.waitUntil(self.registration.showNotification(dados.title || "HMPCF", {
    body: dados.body || "",
    icon: "/img/icone-192.png",
    badge: "/img/icone-192.png",
    data: { url: dados.url || "/" },
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = event.notification.data?.url || "/";
  event.waitUntil((async () => {
    const abertas = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    for (const c of abertas) {
      if ("focus" in c) return c.focus();
    }
    return self.clients.openWindow(url);
  })());
});
