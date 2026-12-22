"""Tarefas de fundo: comando solto que sobrevive ao turno, com aviso no fim.

O run_command ESPERA o comando terminar. Para um benchmark de 40 minutos, isso
segura o turno inteiro: a pessoa nao consegue perguntar nada sem a resposta
chegar depois. Aqui o processo e' lancado solto (sessao propria, como o
run_command) e uma thread vigia o pid: ao terminar, avisa pelo MESMO canal do
lembrete (`ctx.avisar`, ligado no ChatCore).

Seguranca: o gate e' o MESMO do run_command (ctx.gate.command_ok). Comando
perigoso pede licenca antes de lancar; piso duro nunca passa. O ESC do turno
NAO mata a tarefa de fundo (ela ja esta fora do turno) - para parar, use
acao=parar com o pid. O aviso so funciona com o TEO aberto; o processo, sim,
sobrevive ao fechamento (sessao propria).
"""

import threading
import time

from bgh.i18n import t

from . import terminal

SPEC = {
    "type": "function",
    "function": {
        "name": "tarefa_fundo",
        "description": (
            "Roda um comando em segundo plano e devolve NA HORA (o turno nao fica "
            "preso esperando). O processo continua mesmo depois da resposta e, "
            "quando termina, o TEO avisa na tela. Use para benchmark, download "
            "longo ou qualquer coisa que leve minutos. Acoes: 'iniciar' (padrao), "
            "'status' (pid e tempo), 'parar' (mata o grupo do pid). O aviso so "
            "funciona com o TEO aberto; o processo sobrevive ao fechamento."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "acao": {"type": "string",
                         "description": "iniciar (padrao), status ou parar"},
                "command": {"type": "string",
                            "description": "Comando shell a rodar em segundo plano"},
                "pid": {"type": "integer",
                        "description": "Pid da tarefa (status/parar)"},
            },
            "required": [],
        },
    },
}

# Teto de tarefas vigiadas: modelo em loop nao pode encher a memoria do processo.
MAX_TAREFAS = 10
_TAREFAS: dict[int, dict] = {}   # pid -> {"command": str, "inicio": float}
_LOCK = threading.Lock()


def _vivo(proc) -> bool:
    """Vivo pelo handle do Popen (poll). Sem handle, cai no _pid_vivo."""
    if proc is not None:
        return proc.poll() is None
    return terminal._pid_vivo(getattr(proc, "pid", 0) or 0)


def _limpar() -> None:
    """Descarta pids que ja morreram (sem aviso: o vigia ja avisou na hora)."""
    with _LOCK:
        for pid in [pid for pid, reg in _TAREFAS.items()
                    if not _vivo(reg.get("proc"))]:
            del _TAREFAS[pid]


def pids_vivos() -> list[int]:
    """Pids registrados e ainda vivos (limpa os mortos)."""
    _limpar()
    with _LOCK:
        return list(_TAREFAS)


def _vigiar(proc, command: str, avisar) -> None:
    """Espera o processo morrer e avisa. Nunca derruba o processo do TEO.

    Vigia pelo HANDLE do Popen (poll), nao por kill(pid, 0): no Windows,
    kill(pid, 0) nao detecta a morte de um filho e o vigia ficava preso
    para sempre (medido no CI 51154008806)."""
    pid = proc.pid
    while proc.poll() is None:
        time.sleep(0.2)
    with _LOCK:
        _TAREFAS.pop(pid, None)
    if callable(avisar):
        try:
            avisar(t("fundo.terminou", pid=pid, comando=command))
        except Exception:  # noqa: BLE001 - aviso nunca derruba o processo
            pass


def run(args: dict, ctx) -> str:
    acao = str(args.get("acao") or "iniciar").strip().lower()
    if acao not in ("iniciar", "status", "parar"):
        return t("fundo.bad_acao")

    if acao == "status":
        try:
            pid = int(args.get("pid") or 0)
        except (TypeError, ValueError):
            return t("fundo.bad_pid")
        with _LOCK:
            reg = _TAREFAS.get(pid)
        if reg is None or not _vivo(reg.get("proc")):
            return t("fundo.morto", pid=pid)
        if reg:
            return t("fundo.status", pid=pid, comando=reg["command"],
                     segundos=int(time.time() - reg["inicio"]))
        return t("fundo.status_sem_registro", pid=pid)

    if acao == "parar":
        try:
            pid = int(args.get("pid") or 0)
        except (TypeError, ValueError):
            return t("fundo.bad_pid")
        with _LOCK:
            reg = _TAREFAS.get(pid)
        if reg is None or not _vivo(reg.get("proc")):
            with _LOCK:
                _TAREFAS.pop(pid, None)
            return t("fundo.morto", pid=pid)
        ok = terminal._matar_pid(pid)
        with _LOCK:
            _TAREFAS.pop(pid, None)
        return t("fundo.parado", pid=pid) if ok else t("fundo.parar_falhou", pid=pid)

    # iniciar
    command = str(args.get("command") or "").strip()
    if not command:
        return t("fundo.bad_command")
    ok, blocked = ctx.gate.command_ok(command)
    if not ok:
        return blocked
    if getattr(ctx, "stop_event", None) is not None and ctx.stop_event.is_set():
        return t("fundo.parado_antes")
    avisar = getattr(ctx, "avisar", None)
    if not callable(avisar):
        return t("fundo.sem_canal")
    try:
        cwd, ambiente = terminal._preparar_pasta()
    except OSError as exc:
        return t("fundo.erro_pasta", erro=exc)
    _limpar()
    if len(_TAREFAS) >= MAX_TAREFAS:
        return t("fundo.cheio", n=MAX_TAREFAS)
    try:
        proc = terminal._lançar_fundo(command, cwd, ambiente)
    except OSError as exc:
        return t("fundo.erro_lancar", erro=exc)
    with _LOCK:
        _TAREFAS[proc.pid] = {"command": command, "inicio": time.time(),
                              "proc": proc}
    threading.Thread(target=_vigiar, args=(proc, command, avisar),
                     daemon=True).start()
    return t("fundo.ok", pid=proc.pid, comando=command)
