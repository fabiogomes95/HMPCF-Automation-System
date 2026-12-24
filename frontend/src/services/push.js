// Notificações no celular da diretoria. Só existem com HTTPS e, no iPhone,
// com o app aberto pelo ícone da tela inicial (iOS 16.4+).
import { pushCancelar, pushChave, pushInscrever } from "./api";

export function pushSuportado() {
  return window.isSecureContext && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
}

function chaveParaBytes(base64url) {
  const b64 = (base64url + "=".repeat((4 - (base64url.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
}

// { disponivel, ativo } -- e reenvia a inscrição existente pro servidor
// (o mesmo aparelho pode ter trocado de login ou o servidor ter limpado).
export async function situacaoPush() {
  if (!pushSuportado()) return { disponivel: false, ativo: false };
  const { data } = await pushChave();
  if (!data.ativo) return { disponivel: false, ativo: false };
  const reg = await navigator.serviceWorker.getRegistration("/");
  const sub = await reg?.pushManager.getSubscription();
  if (sub && Notification.permission === "granted") {
    await pushInscrever(sub.toJSON());
    return { disponivel: true, ativo: true };
  }
  return { disponivel: true, ativo: false, negado: Notification.permission === "denied" };
}

// Chamar direto do toque no botão: o iPhone só mostra o pedido de permissão
// se ele vier de um toque do usuário.
export async function ativarPush() {
  const permissao = await Notification.requestPermission();
  if (permissao !== "granted") return false;
  const { data } = await pushChave();
  const reg = await navigator.serviceWorker.register("/sw.js", { scope: "/" });
  await navigator.serviceWorker.ready;
  const sub = (await reg.pushManager.getSubscription())
    || (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: chaveParaBytes(data.chave) }));
  await pushInscrever(sub.toJSON());
  return true;
}

export async function desativarPush() {
  const reg = await navigator.serviceWorker.getRegistration("/");
  const sub = await reg?.pushManager.getSubscription();
  if (!sub) return;
  await pushCancelar(sub.endpoint);
  await sub.unsubscribe();
}
