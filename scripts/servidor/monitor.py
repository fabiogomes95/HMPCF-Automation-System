"""Avisa no Telegram quando o sistema cai ou o backup atrasa.

Roda como serviço do nssm (HMPCF-Monitor-Svc, LocalSystem), como o agendador
do backup -- o Agendador de Tarefas do Windows deste servidor não é confiável
(ver agendador_backup.py). A cada 5 minutos confere:
  - sistema: GET http://127.0.0.1:8001/health
  - celular: o HTTPS do Tailscale (8443), se instalado: /health e validade do
             certificado (avisa 14 dias antes de vencer)
  - banco:   porta 5432 do PostgreSQL aceitando conexão
  - backup:  mesma regra da faixa do Painel (app/services/backup_status.py)
  - máquina: disco com menos de 15 GB livres (1 aviso por dia) e memória
             abaixo de 400 MB por 3 checagens seguidas (~15 min)
  - SIASUS:  de hora em hora, se saiu versão nova do BPA Magnético ou das
             tabelas (BDSIA); a aba BPA mostra o mesmo aviso ao faturamento

Avisa quando algo cai (sistema/banco: 2 checagens seguidas, ~10 min, pra não
avisar por causa de um reinício) e de novo quando volta. Todo dia às 07:30
manda um resumo "tudo certo" -- se o servidor inteiro desligar, o monitor
desliga junto; a falta do resumo da manhã é o aviso desse caso.

Mensagens só com situação do sistema, nunca dado de paciente.
Configuração em C:\\HMPCF\\telegram.env (fora do repositório):
  TELEGRAM_TOKEN=...   (do @BotFather)
  TELEGRAM_CHAT=...    (id do grupo dos avisos)
Teste: python monitor.py --teste   (manda uma mensagem e sai)
"""
import ctypes
import json
import shutil
import socket
import ssl
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.services.backup_status import situacao_backup  # noqa: E402
from app.services import siasus_service  # noqa: E402

CONFIG = Path(r"C:\HMPCF\telegram.env")
ESTADO = Path(r"C:\HMPCF\monitor_estado.json")
SIASUS = Path(r"C:\HMPCF\siasus.json")  # o mesmo SIASUS_FILE do backend
PASTA_BACKUP = Path(r"C:\HMPCF\backups")
HEALTH = "http://127.0.0.1:8001/health"
PORTA_TLS = 8443  # HMPCF-Backend-TLS (instalar_https_tailscale.ps1)
CERT_TLS = Path(r"C:\HMPCF\tls\hmpcf.crt")  # existe = o HTTPS está instalado
DIAS_AVISO_CERT = 14
DISCO_MINIMO_GB = 15
MEMORIA_MINIMA_MB = 400
CHECAGENS_MEMORIA = 3
INTERVALO_S = 5 * 60
INTERVALO_SIASUS_S = 60 * 60
DIAS_SEM_SIASUS = 3
FALHAS_PARA_AVISAR = 2
HORA_RESUMO = (7, 30)
FUSO = ZoneInfo("America/Sao_Paulo")


def log(msg: str) -> None:
    print(f"{datetime.now():%d/%m/%Y %H:%M:%S} {msg}", flush=True)


def ler_config() -> dict:
    cfg = {}
    for linha in CONFIG.read_text(encoding="utf-8").splitlines():
        if "=" in linha and not linha.lstrip().startswith("#"):
            k, v = linha.split("=", 1)
            cfg[k.strip()] = v.strip()
    return cfg


def enviar(texto: str) -> bool:
    try:
        cfg = ler_config()
        dados = urllib.parse.urlencode({"chat_id": cfg["TELEGRAM_CHAT"], "text": texto}).encode()
        url = f"https://api.telegram.org/bot{cfg['TELEGRAM_TOKEN']}/sendMessage"
        with urllib.request.urlopen(url, data=dados, timeout=20) as r:
            return json.load(r).get("ok", False)
    except Exception as e:  # sem internet, token errado... tenta de novo no próximo ciclo
        log(f"Falha ao mandar aviso no Telegram: {type(e).__name__}")
        return False


def sistema_no_ar() -> bool:
    try:
        with urllib.request.urlopen(HEALTH, timeout=10) as r:
            return json.load(r).get("status") == "ok"
    except Exception:
        return False


def https_celular() -> tuple[bool, int | None]:
    """(respondeu com certificado válido?, dias até o certificado vencer).
    O certificado é do nome na rede do Tailscale, não de 127.0.0.1: confere
    a cadeia e a validade, mas não o nome."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    try:
        with socket.create_connection(("127.0.0.1", PORTA_TLS), timeout=5) as s, ctx.wrap_socket(s) as t:
            vence = ssl.cert_time_to_seconds(t.getpeercert()["notAfter"])
        with urllib.request.urlopen(f"https://127.0.0.1:{PORTA_TLS}/health", context=ctx, timeout=10) as r:
            ok = json.load(r).get("status") == "ok"
        return ok, int((vence - time.time()) // 86400)
    except Exception:
        return False, None


def banco_no_ar() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 5432), timeout=5):
            return True
    except OSError:
        return False


def disco_livre_gb() -> float:
    return shutil.disk_usage(PASTA_BACKUP.anchor).free / 1024**3


def memoria_livre_mb() -> int:
    class Estado(ctypes.Structure):
        _fields_ = [("tamanho", ctypes.c_ulong), ("carga", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in
            ("total", "disponivel", "pag_total", "pag_disp", "virt_total", "virt_disp", "extra")]

    e = Estado(tamanho=ctypes.sizeof(Estado))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e))
    return int(e.disponivel // 1024**2)


def conferir_maquina(estado: dict, hoje: str) -> None:
    disco = disco_livre_gb()
    if disco < DISCO_MINIMO_GB:
        if estado.get("disco_avisado_dia") != hoje and enviar(
                f"🟠 HMPCF: o disco do servidor está quase cheio ({disco:.0f} GB livres).\n"
                "Sem espaço o banco e o backup param."):
            estado["disco_avisado_dia"] = hoje
    elif estado.get("disco_avisado_dia") and enviar("🟢 HMPCF: espaço em disco voltou ao normal."):
        estado.pop("disco_avisado_dia")

    memoria = memoria_livre_mb()
    baixas = estado.get("memoria_baixas", 0) + 1 if memoria < MEMORIA_MINIMA_MB else 0
    estado["memoria_baixas"] = baixas
    if baixas >= CHECAGENS_MEMORIA and estado.get("memoria_avisado_dia") != hoje:
        if enviar(f"🟠 HMPCF: pouca memória no servidor há ~15 min ({memoria} MB livres).\n"
                  "O sistema pode ficar lento: fechar programas e abas que não estiver usando."):
            estado["memoria_avisado_dia"] = hoje


def conferir_siasus(estado: dict, agora: datetime) -> None:
    """Versão nova do BPA ou das tabelas. O aviso que não saiu (Telegram fora)
    fica guardado e vai no próximo ciclo."""
    if time.time() - estado.get("siasus_em", 0) >= INTERVALO_SIASUS_S:
        estado["siasus_em"] = time.time()
        try:
            if texto := siasus_service.atualizar(SIASUS, agora):
                estado["siasus_pendentes"] = [*estado.get("siasus_pendentes", []), texto]
        except Exception as e:  # sem internet, GitHub fora: tenta de novo em 1 hora
            log(f"SIASUS: não deu para conferir ({type(e).__name__})")
    estado["siasus_pendentes"] = [t for t in estado.get("siasus_pendentes", []) if not enviar(t)]


def problema_backup(agora: datetime) -> str:
    """'' se o backup está em dia; senão, o que há de errado (texto curto)."""
    s = situacao_backup(PASTA_BACKUP, agora)
    if s["situacao"] == "ok":
        return ""
    if s["situacao"] == "sem_backup":
        return "nenhum backup encontrado"
    if s["situacao"] == "atrasado":
        return f"último backup há {s['horas']:.0f} h (deveria ser todo dia às 23:00)"
    execucao = s.get("execucao") or {}
    return "o último backup não terminou ou não foi para a nuvem" + (
        f" ({execucao['problema']})" if execucao.get("problema") else "")


def carregar_estado() -> dict:
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def salvar_estado(estado: dict) -> None:
    ESTADO.write_text(json.dumps(estado), encoding="utf-8")


def conferir(item: str, ok: bool, estado: dict, quando: str, texto_caiu: str, texto_voltou: str) -> None:
    """Conta falhas seguidas; avisa na N-ésima e avisa de novo quando volta."""
    falhas = 0 if ok else estado.get(f"{item}_falhas", 0) + 1
    estado[f"{item}_falhas"] = falhas
    avisado = estado.get(f"{item}_avisado", False)
    if falhas >= FALHAS_PARA_AVISAR and not avisado:
        if enviar(f"🔴 HMPCF: {texto_caiu} (confirmado às {quando}, ~10 min fora).\n"
                  "Ver docs\\RECUPERACAO_SERVIDOR.md no servidor."):
            estado[f"{item}_avisado"] = True
    elif ok and avisado:
        if enviar(f"🟢 HMPCF: {texto_voltou}."):
            estado[f"{item}_avisado"] = False


def ciclo(estado: dict) -> None:
    agora = datetime.now(FUSO)
    hora = f"{agora:%H:%M}"
    sistema, banco = sistema_no_ar(), banco_no_ar()
    conferir("sistema", sistema, estado, hora,
             "o sistema não está respondendo", "o sistema voltou a responder")
    conferir("banco", banco, estado, hora,
             "o banco de dados (PostgreSQL) não está respondendo", "o banco de dados voltou")

    celular = None  # None = HTTPS não instalado neste servidor
    if CERT_TLS.exists():
        celular, dias = https_celular()
        conferir("celular", celular, estado, hora,
                 "o acesso do celular da diretoria (HTTPS) não está respondendo ou o certificado venceu",
                 "o acesso do celular da diretoria voltou")
        if dias is not None and dias < DIAS_AVISO_CERT and estado.get("cert_avisado_dia") != f"{agora:%Y-%m-%d}":
            if enviar(f"🟠 HMPCF: o certificado do acesso do celular vence em {dias} dia(s).\n"
                      "Ver a tarefa \"HMPCF Renovar HTTPS Tailscale\"."):
                estado["cert_avisado_dia"] = f"{agora:%Y-%m-%d}"

    conferir_maquina(estado, f"{agora:%Y-%m-%d}")

    backup = problema_backup(agora)
    if backup and estado.get("backup_avisado_dia") != f"{agora:%Y-%m-%d}":
        if enviar(f"🟠 HMPCF: backup com problema — {backup}.\nVer o Painel (TI) e C:\\HMPCF\\backups\\backup.log."):
            estado["backup_avisado_dia"] = f"{agora:%Y-%m-%d}"  # no máximo 1 aviso por dia
    elif not backup and estado.get("backup_avisado_dia"):
        if enviar("🟢 HMPCF: backup em dia de novo."):
            estado.pop("backup_avisado_dia")

    conferir_siasus(estado, agora)

    if (agora.hour, agora.minute) >= HORA_RESUMO and estado.get("resumo_dia") != f"{agora:%Y-%m-%d}":
        partes = [
            "sistema no ar" if sistema else "sistema FORA DO AR",
            "banco no ar" if banco else "banco FORA DO AR",
            "backup em dia" if not backup else f"backup: {backup}",
        ]
        if celular is not None:
            partes.insert(1, "celular no ar" if celular else "celular FORA DO AR")
        partes.append(f"{disco_livre_gb():.0f} GB livres no disco")
        parado = siasus_service.dias_sem_conferir(SIASUS, agora)
        if parado is not None and parado >= DIAS_SEM_SIASUS:
            partes.append(f"versões do BPA sem conferir há {parado} dias")
        tudo_ok = sistema and banco and not backup and celular is not False
        if enviar(f"{'✅' if tudo_ok else '⚠️'} HMPCF bom dia: " + ", ".join(partes) + "."):
            estado["resumo_dia"] = f"{agora:%Y-%m-%d}"

    log(f"sistema={'ok' if sistema else 'FALHOU'} banco={'ok' if banco else 'FALHOU'} "
        f"celular={'-' if celular is None else 'ok' if celular else 'FALHOU'} "
        f"backup={'ok' if not backup else backup}")


def main() -> None:
    log("Monitor do HMPCF ligado — confere a cada 5 min e avisa no Telegram")
    estado = carregar_estado()
    while True:
        try:
            ciclo(estado)
            salvar_estado(estado)
        except Exception as e:  # o monitor nunca pode parar por um erro dele mesmo
            log(f"Erro no monitor: {type(e).__name__}: {e}")
        time.sleep(INTERVALO_S)


if __name__ == "__main__":
    if "--teste" in sys.argv:
        ok = enviar("✅ HMPCF: teste do monitor — os avisos do servidor vão chegar aqui.")
        print("mensagem enviada" if ok else "FALHOU (ver token e TELEGRAM_CHAT em C:\\HMPCF\\telegram.env)")
        sys.exit(0 if ok else 1)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
