"""Ferramenta run_command: shell local. Aprovacao segue o modelo do Hermes (ver approvals.py).

Comando seguro roda direto. So' padrao perigoso dispara o prompt [o/s/a/d].
Se ctx.stop_event for setado (usuario apertou o botao de parar), o comando em
andamento e' encerrado na hora em vez de esperar ate o fim.
"""

import os
import signal
import subprocess
import threading
import time

from ..config import SCRATCH_DIR, ensure_dirs, scratch_env

SPEC = {
    "type": "function",
    "function": {
        "name": "run_command",
        "description": (
            "Executa um comando shell na maquina local (ls, df, journalctl, systemctl status, "
            "nvidia-smi, apt list, smartctl etc.). Comandos de leitura rodam sem perguntar; "
            "perigosos pedem aprovacao do usuario."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "O comando shell completo"},
                "timeout": {"type": "integer", "description": "Tempo limite em segundos (padrao 120)"},
            },
            "required": ["command"],
        },
    },
}


def _stopped(ctx) -> bool:
    ev = getattr(ctx, "stop_event", None)
    return ev is not None and ev.is_set()


def run(args: dict, ctx) -> str:
    command = str(args.get("command", "")).strip()
    if not command:
        return "ERRO: comando vazio"
    timeout = min(int(args.get("timeout") or 120), 600)

    ok, blocked = ctx.gate.command_ok(command)
    if not ok:
        return blocked

    if _stopped(ctx):
        return "PARADO: o comando nem chegou a comecar porque voce mandou parar."

    # Tudo o que o comando cria fica na pasta de rascunho do TEO: cwd ali e o
    # TEMP/TMP do sistema apontando para `scratch/tmp`. Antes o comando herdava a
    # pasta de onde o TEO foi aberto (no Mac, a pasta pessoal ou /tmp) e o
    # /limpar nao alcancava esses arquivos.
    try:
        ensure_dirs()
        pasta_trabalho = str(SCRATCH_DIR)
        ambiente = scratch_env()
    except OSError as exc:
        return f"ERRO: nao consegui preparar a pasta de rascunho: {exc}"

    try:
        proc = subprocess.Popen(
            command, shell=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            cwd=pasta_trabalho,
            env=ambiente,
            start_new_session=True,  # grupo proprio: matar o shell mata os filhos tambem
            **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
               if os.name == "nt" else {}),  # Windows: grupo novo (sem API POSIX aqui)
        )
    except OSError as exc:
        return f"ERRO: nao consegui executar o comando: {exc}"

    def _kill(proc, sig) -> None:
        if os.name == "nt":
            # Windows nao tem killpg; taskkill /T derruba a arvore inteira
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                               capture_output=True, timeout=15)
                return
            except Exception:
                pass
        try:
            os.killpg(os.getpgid(proc.pid), sig)
        except (OSError, ProcessLookupError, AttributeError):
            try:
                proc.kill() if sig == signal.SIGKILL else proc.terminate()
            except OSError:
                pass

    box: dict = {}

    def _wait() -> None:
        # communicate() numa thread: le os pipes sem travar mesmo com saida grande.
        try:
            box["io"] = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                _kill(proc, signal.SIGKILL)
            except OSError:
                pass
            try:
                box["io"] = proc.communicate()
            except ValueError:
                box["io"] = ("", "")
            box["timeout"] = True
        except Exception as exc:  # noqa: BLE001 - pipe fechado por parada externa
            box["io"] = ("", f"(interrompido: {exc})")

    waiter = threading.Thread(target=_wait, daemon=True)
    waiter.start()

    stopped_mid = False
    while waiter.is_alive():
        if _stopped(ctx):
            stopped_mid = True
            _kill(proc, signal.SIGTERM)
            time.sleep(0.4)
            if proc.poll() is None:
                _kill(proc, signal.SIGKILL)
            break
        time.sleep(0.2)
    waiter.join(timeout=5)

    if stopped_mid:
        return "PARADO: o comando foi interrompido porque voce mandou parar."
    if box.get("timeout"):
        return f"ERRO: o comando excedeu {timeout}s e foi interrompido."

    out, err = box.get("io") or ("", "")
    parts = [f"exit_code={proc.returncode}"]
    if out:
        parts.append(out)
    if err:
        parts.append("STDERR:\n" + err)
    return "\n".join(parts)


# ----- fundo: processo solto, vigiado (ferramenta tarefa_fundo) --------------

def _preparar_pasta() -> tuple[str, dict]:
    """Pasta de rascunho + ambiente, mesmos do run_command."""
    ensure_dirs()
    return str(SCRATCH_DIR), scratch_env()


def _lançar_fundo(command: str, cwd: str, ambiente: dict):
    """Popen solto: o turno pode acabar e o processo continua (sessao propria)."""
    return subprocess.Popen(
        command, shell=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True,
        cwd=cwd, env=ambiente, start_new_session=True,
        **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
           if os.name == "nt" else {}),
    )


def _matar_pid(pid: int) -> bool:
    """Mata o GRUPO do pid (shell + filhos). True se algo foi sinalizado."""
    if os.name == "nt":
        try:
            res = subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                                 capture_output=True, timeout=15)
            return res.returncode == 0
        except Exception:  # noqa: BLE001 - matar nunca derruba o chamador
            return False
    try:
        os.killpg(os.getpgid(pid), signal.SIGKILL)
        return True
    except (OSError, ProcessLookupError, AttributeError):
        try:
            os.kill(pid, signal.SIGKILL)
            return True
        except OSError:
            return False


def _pid_vivo(pid: int) -> bool:
    """Vivo? kill(pid, 0) so sonda. Zumbi (filho morto sem colher) conta como morto.

    Uso limitado a status/parar (o vigia usa o handle do Popen, que e' o
    correto no Windows)."""
    pid = int(pid or 0)
    if not pid:
        return False
    if os.name == "nt":
        # os.kill(pid, 0) nao e' confiavel no Windows: sonda via OpenProcess.
        try:
            import ctypes
            handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
            if not handle:
                return False
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        except Exception:  # noqa: BLE001 - sonda falha = morto
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # existe, so nao e nosso
    except OSError:
        return False
    if os.name != "nt":
        try:
            with open(f"/proc/{pid}/stat", encoding="ascii") as fh:
                estado = fh.read().rsplit(") ", 1)[-1].split()[0]
            if estado == "Z":
                return False
        except (OSError, IndexError, ValueError):
            pass
    return True
