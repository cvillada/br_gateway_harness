"""Instala/derruba o agendador NATIVO do sistema operacional para cada rotina.

O TEO decide O QUE roda e quando; quem dispara no horario e o SO, escolhido em
tempo de execucao:
  Linux  -> systemd --user: unidade .timer + .service em ~/.config/systemd/user
  Windows-> Agendador de Tarefas via schtasks
  macOS  -> launchd: plist em ~/Library/LaunchAgents carregado com launchctl
Todos chamam o MESMO gatilho headless (python -m bgh.schedule.gatilho <id>):
turno pelo Agent inteiro, sem abrir tela, sem menu de aprovacao (perigoso
recusado). Instala e derruba sempre com licenca da pessoa (gate de sobrescrita).
"""

from __future__ import annotations

import platform
import subprocess
import sys
from pathlib import Path

from .agenda import AGENDA_PATH, listar

TABELA_SEG = {"1min": 60, "5min": 300, "30min": 1800, "1h": 3600, "2h": 7200,
              "5h": 18000, "6h": 21600, "8h": 28800, "12h": 43200}


def so_atual() -> str:
    """linux | windows | darwin (o nome do platform.system(), em minusculo)."""
    return platform.system().lower()


def _sec(intervalo: str) -> int:
    return TABELA_SEG[intervalo]


def _comando_gatilho(r: dict) -> str:
    """O comando que o timer do SO executa: SEMPRE o modo sem tela."""
    return (sys.executable + " -m bgh.schedule.gatilho --agenda "
            + str(AGENDA_PATH) + " " + r["id"])

def _pasta_do_modulo() -> str:
    """De onde o 'python -m bgh.schedule.gatilho' consegue importar o pacote."""
    return str(Path(__file__).resolve().parents[2])


# ---------------------------------------------------------------- Linux ------
def _unit_service(r: dict) -> str:
    linhas = [
        "[Unit]",
        "Description=TEO gatilho da rotina " + r["id"],
        "",
        "[Service]",
        "Type=oneshot",
        "ExecStart=" + _comando_gatilho(r),
        # Rodando do REPOSITORIO (sem pip install) o modulo bgh so existe dentro
        # desta pasta; sem isto o systemd acorda em ~ e da No module named 'bgh'.
        "WorkingDirectory=" + _pasta_do_modulo(),
        "",
    ]
    return "\n".join(linhas)


def _unit_timer(r: dict) -> str:
    """OnUnitActiveSec para intervalos regulares; OnCalendar com a hora marcada
    para '1x/dia'. Persistent=true: se a maquina ligou atrasada, a rotina perde
    o horario mas roda na primeira chance depois do boot."""
    if r["intervalo"] == "1x/dia":
        disparo = "OnCalendar=*-*-* " + r["hora"] + ":00"
    else:
        disparo = "OnUnitActiveSec=" + str(_sec(r["intervalo"])) + "s"
    linhas = [
        "[Unit]",
        "Description=TEO rotina " + r["id"],
        "",
        "[Timer]",
        disparo,
        "AccuracySec=1min",
        "Persistent=true",
        "",
        "[Install]",
        "WantedBy=timers.target",
        "",
    ]
    return "\n".join(linhas)


def instalar_linux(r: dict) -> tuple[bool, str]:
    from ..config import em_teste, recusar_teste
    if em_teste():
        return recusar_teste()
    unidade = "teo-" + r["id"]
    user_dir = Path.home() / ".config" / "systemd" / "user"
    try:
        user_dir.mkdir(parents=True, exist_ok=True)
        (user_dir / (unidade + ".service")).write_text(_unit_service(r),
                                                       encoding="utf-8")
        (user_dir / (unidade + ".timer")).write_text(_unit_timer(r),
                                                     encoding="utf-8")
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True,
                       capture_output=True, timeout=30)
        subprocess.run(["systemctl", "--user", "enable", "--now",
                        unidade + ".timer"], check=True, capture_output=True,
                       timeout=30)
        return True, "timer ativo (" + unidade + ".timer)"
    except Exception as exc:  # noqa: BLE001 - nunca derruba o turno
        return False, "nao consegui instalar o timer: " + str(exc)


def derrubar_linux(r: dict) -> tuple[bool, str]:
    from ..config import em_teste, recusar_teste
    if em_teste():
        return recusar_teste()
    unidade = "teo-" + r["id"]
    user_dir = Path.home() / ".config" / "systemd" / "user"
    try:
        subprocess.run(["systemctl", "--user", "disable", "--now",
                        unidade + ".timer"], capture_output=True, timeout=30)
        for sufixo in (".timer", ".service"):
            alvo = user_dir / (unidade + sufixo)
            if alvo.exists():
                alvo.unlink()
        subprocess.run(["systemctl", "--user", "daemon-reload"],
                       capture_output=True, timeout=30)
        return True, "timer removido"
    except Exception as exc:  # noqa: BLE001
        return False, "falha ao remover: " + str(exc)

# --------------------------------------------------------------- Windows ------
def instalar_windows(r: dict) -> tuple[bool, str]:
    from ..config import em_teste, recusar_teste
    if em_teste():
        return recusar_teste()
    """schtasks: tarefa no Agendador de Tarefas do Windows."""
    nome = "TEO-" + r["id"]
    if r["intervalo"] == "1x/dia":
        agendamento = ["/sc", "DAILY", "/st", r["hora"]]
    else:
        minutos = max(1, _sec(r["intervalo"]) // 60)
        agendamento = ["/sc", "MINUTE", "/mo", str(minutos)]
    comando = ('"' + sys.executable + '" -m bgh.schedule.gatilho --agenda "'
               + str(AGENDA_PATH) + '" ' + r["id"])
    try:
        subprocess.run(["schtasks", "/create", "/tn", nome, "/tr", comando]
                       + agendamento + ["/f"], check=True, capture_output=True,
                       timeout=30)
        return True, "tarefa criada no Agendador (" + nome + ")"
    except Exception as exc:  # noqa: BLE001
        return False, "nao consegui criar a tarefa: " + str(exc)


def derrubar_windows(r: dict) -> tuple[bool, str]:
    from ..config import em_teste, recusar_teste
    if em_teste():
        return recusar_teste()
    try:
        subprocess.run(["schtasks", "/delete", "/tn", "TEO-" + r["id"], "/f"],
                       check=True, capture_output=True, timeout=30)
        return True, "tarefa removida"
    except Exception as exc:  # noqa: BLE001
        return False, "falha ao remover: " + str(exc)

# ---------------------------------------------------------------- macOS -------
def _plist(r: dict) -> str:
    """XML do launchd: StartCalendarInterval com a hora marcada (1x/dia) ou
    StartInterval em segundos (os demais). RunAtLoad=false: so no horario."""
    args = [sys.executable, "-m", "bgh.schedule.gatilho",
            "--agenda", str(AGENDA_PATH), r["id"]]
    array = "".join("        <string>" + a + "</string>\n" for a in args)
    if r["intervalo"] == "1x/dia":
        hh, mm = r["hora"].split(":")
        agenda = ("        <key>StartCalendarInterval</key>\n"
                  + "        <dict><key>Hour</key><integer>" + str(int(hh))
                  + "</integer><key>Minute</key><integer>" + str(int(mm))
                  + "</integer></dict>\n")
    else:
        agenda = ("        <key>StartInterval</key>\n"
                  + "        <integer>" + str(_sec(r["intervalo"]))
                  + "</integer>\n")
    cab = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
           '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
           '<plist version="1.0"><dict>\n'
           + "    <key>Label</key><string>br.teo.rotina." + r["id"]
           + "</string>\n"
           + "    <key>ProgramArguments</key>\n"
           + "    <array>\n" + array + "    </array>\n")
    fim = "    <key>RunAtLoad</key><false/>\n</dict></plist>\n"
    return cab + agenda + fim


def instalar_macos(r: dict) -> tuple[bool, str]:
    from ..config import em_teste, recusar_teste
    if em_teste():
        return recusar_teste()
    plist_dir = Path.home() / "Library" / "LaunchAgents"
    plist = plist_dir / ("br.teo.rotina." + r["id"] + ".plist")
    try:
        plist_dir.mkdir(parents=True, exist_ok=True)
        plist.write_text(_plist(r), encoding="utf-8")
        subprocess.run(["launchctl", "load", str(plist)], check=True,
                       capture_output=True, timeout=30)
        return True, "agente launchd ativo (" + plist.name + ")"
    except Exception as exc:  # noqa: BLE001
        return False, "nao consegui instalar o launchd: " + str(exc)


def derrubar_macos(r: dict) -> tuple[bool, str]:
    from ..config import em_teste, recusar_teste
    if em_teste():
        return recusar_teste()
    plist = (Path.home() / "Library" / "LaunchAgents"
             / ("br.teo.rotina." + r["id"] + ".plist"))
    try:
        subprocess.run(["launchctl", "unload", str(plist)],
                       capture_output=True, timeout=30)
        if plist.exists():
            plist.unlink()
        return True, "agente removido"
    except Exception as exc:  # noqa: BLE001
        return False, "falha ao remover: " + str(exc)

ACAO = {"linux": (instalar_linux, derrubar_linux),
        "windows": (instalar_windows, derrubar_windows),
        "darwin": (instalar_macos, derrubar_macos)}


def instalar(rotina: dict) -> tuple[bool, str]:
    """Instala o timer do SO para UMA rotina. Devolve (ok, frase para a tela)."""
    par = ACAO.get(so_atual())
    if par is None:
        return False, "este sistema operacional ainda nao tem agendador instalado"
    return par[0](rotina)


def derrubar(rotina: dict) -> tuple[bool, str]:
    """Derruba o timer de UMA rotina (usado pelo /schedule apagar)."""
    par = ACAO.get(so_atual())
    if par is None:
        return False, "este sistema operacional ainda nao tem agendador instalado"
    return par[1](rotina)


def reinstalar_todas() -> list[tuple[str, bool, str]]:
    """Reaplica os timers de todas as rotinas (apos update ou reinstalacao do TEO)."""
    return [(r["id"], *instalar(r)) for r in listar()]
