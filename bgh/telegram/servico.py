"""Servico RESIDENTE do gateway do Telegram (o autostart da instalacao).

Diferente das rotinas do /schedule (que o timer dispara de tempos em tempos), o
gateway fica VIVO e ocioso: o long polling deixa o servidor do Telegram segurando
a conexao, entao o custo e uma consulta por mensagem recebida, nao um reloginho.

Cada sistema operacional tem o seu jeito de manter um programa vivo:
  Linux  -> systemd --user: teo-telegram.service em ~/.config/systemd/user
  Windows-> Agendador de Tarefas (schtasks /sc ONLOGON) + iniciar com a sessao
  macOS  -> launchd: plist com RunAtLoad=true em ~/Library/LaunchAgents

Instalar e derrubar sempre passam pela decisao da pessoa (o /telegram pergunta);
nada aqui se instala escondido.
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from pathlib import Path

SERVICO = "bgh.telegram.gateway"
NOME_LINUX = "teo-telegram"
NOME_WIN = "TEO-Telegram"
NOME_MAC = "br.teo.telegram"


def so_atual() -> str:
    """linux | windows | darwin."""
    return platform.system().lower()


def congelado() -> bool:
    """True quando o TEO roda como BINARIO UNICO (PyInstaller: TEO / TEO.exe).

    Nesse caso nao existe um "python" na maquina da pessoa: sys.executable e o
    proprio TEO. Montar a linha com `python -m modulo` criaria um servico que
    nunca nasce - por isso a linha muda para o SUBCOMANDO do proprio binario.
    """
    return bool(getattr(sys, "frozen", False))


def _comando() -> str:
    """A linha exata que o servico mantem viva, valida nos dois modos:

    instalado por pip  -> python -m bgh.telegram.gateway
    binario unico      -> /caminho/do/TEO telegram
    """
    if congelado():
        return '"' + sys.executable + '" telegram'
    return '"' + sys.executable + '" -m ' + SERVICO


def _pasta_do_modulo() -> str:
    """De onde o 'python -m bgh...' consegue importar o pacote.

    Binario unico: nao precisa de pasta nenhuma (devolve o proprio home, que o
    systemd aceita). Instalado por pip: idem. Rodando do codigo-fonte: a raiz do
    repositorio, que e o pai desta arquivo.
    """
    if congelado():
        return str(Path.home())
    return str(Path(__file__).resolve().parents[2])


def _path_do_servico() -> str:
    """PATH que a unidade entrega ao gateway, escrito POR EXTENSO.

    Motivo de existir (medido 18/12/2026): um drop-in criado na mao com
    `Environment=PATH=/caminho:%PATH` nao funciona. O systemd NAO faz expansao
    de variavel nesse texto ("Variable expansion is not performed inside the
    strings", man 5 systemd.exec) e expande especificadores: %P vira o prefixo
    do nome da unidade ("unescaped prefix name", man 5 systemd.unit). O servico acordou com
    PATH=/home/amd/TEO/.venv/bin:teo/telegramATH: sem /usr/bin, entao
    shutil.which('ffmpeg') devolve None e chamar ffmpeg/systemctl da
    FileNotFoundError (provado no PID vivo).

    A linha abaixo resolve isso dentro da FABRICA: o caminho do python que
    realmente roda vem primeiro (o gateway encontra o proprio ambiente) e os
    diretorios padrao do sistema vêm escritos por extenso, sem truque de shell.
    """
    direto = str(Path(sys.executable).resolve().parent)
    padroes = ("/usr/local/sbin", "/usr/local/bin", "/usr/sbin", "/usr/bin",
               "/sbin", "/bin")
    partes: list[str] = []
    for item in (direto,) + padroes:
        if item and item not in partes:
            partes.append(item)
    return ":".join(partes)


def _unit_conteudo() -> str:
    """Unidade systemd: residente, reinicia sozinha se cair, para com SIGTERM."""
    linhas = [
        "[Unit]",
        "Description=TEO gateway do Telegram",
        "",
        "[Service]",
        "Type=simple",
        "ExecStart=" + _linha_systemd(),
        # Rodando do REPOSITORIO (sem pip install), o modulo bgh so existe dentro
        # desta pasta. Sem WorkingDirectory o systemd acorda em ~ e da
        # "No module named 'bgh" - medido nesta maquina em 16/12/2026.
        "WorkingDirectory=" + _pasta_do_modulo(),
        # Sessao propria do canal Telegram: sem esta linha o chat divide o
        # mesmo arquivo de conversa com a tela (e um /nova apagaria os dois).
        # Path.home() porque no CI o usuario e runner, nao amd.
        "Environment=BGH_SESSION_FILE=" + str(
            Path.home() / ".bgh" / "session-telegram.json"),
        # PATH por extenso: sem isto o servico nao enxerga ffmpeg nem systemctl
        # (um drop-in feito na mao com %PATH virou lixo - ver _path_do_servico).
        "Environment=PATH=" + _path_do_servico(),
        "Restart=always",
        "RestartSec=15",
        "KillSignal=SIGTERM",
        "TimeoutStopSec=20",
        "",
        "[Install]",
        "WantedBy=default.target",
        "",
    ]
    return "\n".join(linhas)


def _partes() -> list[str]:
    """O comando dividido em partes (sem aspa nenhuma dentro de cada parte)."""
    if congelado():
        return [sys.executable, "telegram"]
    return [sys.executable, "-m", SERVICO]


def _linha_systemd() -> str:
    """systemd roda direto (sem shell): entao NADA de aspa na linha."""
    return " ".join(_partes())


def _linha_schtasks() -> str:
    """O Agendador do Windows precisa da aspa porque passa por cmd."""
    partes = _partes()
    return '"' + partes[0] + '" ' + " ".join(partes[1:])


def _linha_launchd() -> list[str]:
    """launchd quer uma lista; cada item vira um <string> no plist."""
    return _partes()


def instalar_linux() -> tuple[bool, str]:
    caminho = Path.home() / ".config" / "systemd" / "user" / (NOME_LINUX + ".service")
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(_unit_conteudo(), encoding="utf-8")
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True,
                       capture_output=True, timeout=30)
        subprocess.run(["systemctl", "--user", "enable", "--now", NOME_LINUX + ".service"],
                       check=True, capture_output=True, timeout=30)
        return True, "servico ativo (" + NOME_LINUX + ".service)"
    except Exception as exc:  # noqa: BLE001
        return False, "nao consegui ativar o servico: " + str(exc)


def derrubar_linux() -> tuple[bool, str]:
    caminho = Path.home() / ".config" / "systemd" / "user" / (NOME_LINUX + ".service")
    try:
        subprocess.run(["systemctl", "--user", "disable", "--now", NOME_LINUX + ".service"],
                       capture_output=True, timeout=30)
        if caminho.exists():
            caminho.unlink()
        subprocess.run(["systemctl", "--user", "daemon-reload"],
                       capture_output=True, timeout=30)
        return True, "servico removido"
    except Exception as exc:  # noqa: BLE001
        return False, "falha ao remover: " + str(exc)


def status_linux() -> str:
    try:
        resultado = subprocess.run(["systemctl", "--user", "is-active",
                                    NOME_LINUX + ".service"],
                                   capture_output=True, text=True, timeout=20)
        return (resultado.stdout or "").strip() or "desconhecido"
    except Exception:  # noqa: BLE001
        return "desconhecido"


def instalar_windows() -> tuple[bool, str]:
    """Tarefa no Agendador que roda quando a pessoa entra no Windows."""
    try:
        subprocess.run(["schtasks", "/create", "/tn", NOME_WIN,
                        "/tr", _linha_schtasks(),
                        "/sc", "ONLOGON", "/f"],
                       check=True, capture_output=True, timeout=30)
        subprocess.run(["schtasks", "/run", "/tn", NOME_WIN],
                       capture_output=True, timeout=30)
        return True, "tarefa ativa no Agendador (" + NOME_WIN + ")"
    except Exception as exc:  # noqa: BLE001
        return False, "nao consegui criar a tarefa: " + str(exc)


def derrubar_windows() -> tuple[bool, str]:
    try:
        subprocess.run(["schtasks", "/end", "/tn", NOME_WIN, "/f"],
                       capture_output=True, timeout=30)
        subprocess.run(["schtasks", "/delete", "/tn", NOME_WIN, "/f"],
                       check=True, capture_output=True, timeout=30)
        return True, "tarefa removida"
    except Exception as exc:  # noqa: BLE001
        return False, "falha ao remover: " + str(exc)


def _plist_conteudo() -> str:
    args = _linha_launchd()
    array = "".join("        <string>" + a + "</string>\n" for a in args)
    cabec = ('<?xml version="1.0" encoding="UTF-8"?>\n'
             '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
             '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
             '<plist version="1.0"><dict>\n'
             + "    <key>Label</key><string>" + NOME_MAC + "</string>\n"
             + "    <key>ProgramArguments</key>\n"
             + "    <array>\n" + array + "    </array>\n")
    cauda = ("    <key>RunAtLoad</key><true/>\n"
             "    <key>KeepAlive</key><true/>\n"
             "</dict></plist>\n")
    return cabec + cauda


def instalar_macos() -> tuple[bool, str]:
    pasta = Path.home() / "Library" / "LaunchAgents"
    alvo = pasta / (NOME_MAC + ".plist")
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        alvo.write_text(_plist_conteudo(), encoding="utf-8")
        subprocess.run(["launchctl", "load", str(alvo)], check=True,
                       capture_output=True, timeout=30)
        return True, "agente launchd ativo (" + alvo.name + ")"
    except Exception as exc:  # noqa: BLE001
        return False, "nao consegui ativar o launchd: " + str(exc)


def derrubar_macos() -> tuple[bool, str]:
    alvo = Path.home() / "Library" / "LaunchAgents" / (NOME_MAC + ".plist")
    try:
        subprocess.run(["launchctl", "unload", str(alvo)], capture_output=True,
                       timeout=30)
        if alvo.exists():
            alvo.unlink()
        return True, "agente removido"
    except Exception as exc:  # noqa: BLE001
        return False, "falha ao remover: " + str(exc)


def status_atual() -> str:
    """O estado do gateway para a tela, em qualquer sistema operacional."""
    so = so_atual()
    if so == "linux":
        return status_linux()
    if esta_ativo():
        return "ativo"
    return "parado"


def _unidade_existe() -> bool:
    """A unidade do systemd ja foi instalada? Sem ela o restart devolve exit 5."""
    caminho = Path.home() / ".config" / "systemd" / "user" / (NOME_LINUX + ".service")
    return caminho.exists()


def reiniciar_linux() -> tuple[bool, str]:
    """Reinicia o servico do usuario: e' o que o Nei faz na mao hoje.

    Medido 16/12/2026: quem troca de modelo pelo painel nao tem python aqui para
    mandar kill; sem isso o gateway continua no codigo velho ate o proximo login.
    Exit status 5 do systemctl significa 'unidade nao encontrada': nesse caso o
    certo e INSTALAR (a pessoa pediu para ele ligado), nao falhar com ruido.
    """
    if not _unidade_existe():
        ok_ins, msg_ins = instalar_linux()
        if ok_ins:
            return True, msg_ins + " (nao existia como servico; eu instalei)"
        return False, "sem servico instalado e nao consegui ligar: " + msg_ins
    try:
        subprocess.run(["systemctl", "--user", "restart", NOME_LINUX + ".service"],
                       check=True, capture_output=True, timeout=30)
        return True, "servico reiniciado (" + NOME_LINUX + ".service)"
    except Exception as exc:  # noqa: BLE001
        return False, "nao consegui reiniciar: " + str(exc)


def reiniciar_windows() -> tuple[bool, str]:
    """Para a tarefa e liga de novo (Agendador do Windows)."""
    try:
        subprocess.run(["schtasks", "/end", "/tn", NOME_WIN],
                       capture_output=True, timeout=30)
        subprocess.run(["schtasks", "/run", "/tn", NOME_WIN],
                       check=True, capture_output=True, timeout=30)
        return True, "tarefa do Agendador reiniciada (" + NOME_WIN + ")"
    except Exception as exc:  # noqa: BLE001
        return False, "nao consegui reiniciar: " + str(exc)


def reiniciar_macos() -> tuple[bool, str]:
    """launchctl kick: reabre o agente KeepAlive logo, sem esperar o reboot."""
    alvo = Path.home() / "Library" / "LaunchAgents" / (NOME_MAC + ".plist")
    try:
        if not alvo.exists():
            return False, "agente launchd nao esta instalado"
        subprocess.run(["launchctl", "kickstart", "-k", "gui/%d/%s" %
                        (os.getuid(), NOME_MAC)],
                       check=True, capture_output=True, timeout=30)
        return True, "agente lancado de novo (" + NOME_MAC + ")"
    except Exception as exc:  # noqa: BLE001
        return False, "nao consegui reiniciar: " + str(exc)


REINICIAR_SO = {"linux": reiniciar_linux, "windows": reiniciar_windows,
                "darwin": reiniciar_macos}


ACAO = {"linux": (instalar_linux, derrubar_linux),
        "windows": (instalar_windows, derrubar_windows),
        "darwin": (instalar_macos, derrubar_macos)}


def instalar() -> tuple[bool, str]:
    """Liga o autostart do gateway NO SO desta maquina. (ok, frase para a tela)."""
    from ..config import em_teste, recusar_teste
    if em_teste():
        return recusar_teste()   # teste nunca cria servico na maquina da pessoa
    par = ACAO.get(so_atual())
    if par is None:
        return False, "este sistema operacional ainda nao tem servico instalado"
    return par[0]()


def derrubar() -> tuple[bool, str]:
    """Desliga o autostart do gateway (o /telegram apagar chama isto)."""
    from ..config import em_teste, recusar_teste
    if em_teste():
        return recusar_teste()   # derrubar tambem: teste nao mexe no SO real
    par = ACAO.get(so_atual())
    if par is None:
        return False, "este sistema operacional ainda nao tem servico instalado"
    return par[1]()


def reiniciar() -> tuple[bool, str]:
    """Liga o gateway DE NOVO no SO desta maquina (ok, frase para a tela).

    Windows/macOS: sem tarefa/agente instalado, avisamos em vez de dar exit bruto.
    Linux: a propria reiniciar_linux instala quando falta a unidade (exit 5).
    """
    so = so_atual()
    func = REINICIAR_SO.get(so)
    if func is None:
        return False, "sem forma conhecida de reiniciar neste sistema"
    if so in ("windows", "darwin"):
        if not esta_ativo():
            return False, ""   # vazio: o menu mostra a frase de "nao esta instalado"
    return func()


def esta_ativo() -> bool:
    """O servico esta instalado na maquina? (a tela mostra antes de oferecer nada)"""
    so = so_atual()
    if so == "linux":
        return status_linux() == "active"
    if so == "darwin":
        return (Path.home() / "Library" / "LaunchAgents"
                / (NOME_MAC + ".plist")).exists()
    if so == "windows":
        try:
            consulta = subprocess.run(["schtasks", "/query", "/tn", NOME_WIN],
                                      capture_output=True, timeout=20)
            return consulta.returncode == 0
        except Exception:  # noqa: BLE001
            return False
    return False
