"""Nucleo do chat: a mesma logica para a tela fixa (tui.py) e o modo classico.

Comandos com barra (/ajuda, /nova, /modelo...), atalhos @ e /, turno do modelo e
menu de licenca vivem aqui. A saida passa por um "sink", assim cada tela decide
como mostrar (rich no modo classico; area de texto na tela fixa).
"""

import datetime
import getpass
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

from rich.console import Console

from . import i18n, limpeza, tabela, tela, voz
from .agent import Agent, STOPPED_NOTE
from .comandos_barra import (build_approval_options,
                             help_lines,
                             parse_approval_choice,
                             parse_budget,
                             parse_temperatura,
                             parse_teto)

# Os seis nomes acima tambem saiam deste modulo; continuam acessiveis por aqui
# (re-export) para tui.py, cli.py e os testes nao precisarem mudar de import.
__all__ = ["ChatCore", "ConsoleSink", "LINE", "STOPPED_NOTE", "build_approval_options",
           "ctx_parts", "empurrar_cursor_para_o_fim", "help_lines", "log_error",
           "md_clean", "parse_approval_choice", "parse_budget", "parse_temperatura",
           "parse_teto", "prepare_console", "set_window_title"]

# Quem roteia o submit(): cada comando pertence a UM grupo (Fatia 2 do item 3).
_GRUPOS64 = {
    "conversa": {"exit", "screen", "help", "new", "sessions", "open"},
    "memoria_e_arquivos": {"background", "check", "clean", "error", "export",
                           "find", "handoff", "mem", "reserve"},
    "ajustes": {"ctx", "dictate", "font", "lang", "model", "notify", "provider",
                "simple", "site", "stage", "temperature", "teto", "thinking",
                "voice", "zoom"},
    "manutencao": {"about", "doctor", "schedule", "setup", "skills", "telegram",
                   "update"},
}
from .i18n import t
from .approvals import Gate
from .config import (CONFIG_PATH, DEFAULT_TEMPERATURE, SESSION_FILE,
                     ConfigError,
                     add_input_history, load_config, save_config,
                     sync_profile)

from .llm import LLM, LLMError, LLMRateLimitError
from .palco import abrevia
from .setup_wizard import CHARS_POR_TOKEN, FOLGA_LEITURA
from .tools import files as files_mod
from . import anexos as anexos_mod

LINE = "-" * 46  # separador visual (ASCII puro; nao depende de unicode no terminal)

# Frases com que o modelo costuma dizer "nao me chegou imagem". So valem quando a
# TELA mandou foto neste turno: ai a frase dele e sintoma de servidor que
# descartou a imagem, nao de pedido sem imagem.
SEM_IMAGEM_PISTAS = (
    "nao chegou", "não chegou", "nao recebi", "não recebi",
    "so recebi texto", "só recebi texto", "sem imagem anexada",
    "no image", "did not receive", "didn't receive", "no attachment",
    "no llego la imagen", "no recibi la imagen",
)


def _parece_sem_imagem(texto: str) -> bool:
    """Heuristica estreita: o modelo reclamou que nao recebeu imagem."""
    trecho = str(texto or "")[:800].lower()
    return any(pista in trecho for pista in SEM_IMAGEM_PISTAS)


def log_error(exc: BaseException, contexto: str) -> None:
    """Guarda o detalhe tecnico no arquivo; a tela ve apenas frase humana.

    Publico do TEO e leigo: traceback python na tela assusta e nao ajuda ninguem.
    A pilha completa vai para ~/.bgh/erro.log, onde quem da suporte consegue ler.
    """
    try:
        with open(CONFIG_PATH.parent / "erro.log", "a", encoding="utf-8") as fh:
            fh.write("\n===== " + datetime.datetime.now().isoformat(timespec="seconds")
                     + " | " + contexto + "\n")
            fh.write(type(exc).__name__ + ": " + str(exc) + "\n")
            fh.write(traceback.format_exc())
    except OSError:
        pass  # registrar nunca e emergencia; falhar aqui nao pode derrubar o chat


def set_window_title(texto: str) -> None:
    """Da nome a janela do terminal ('TEO Agent'); ajuda a achar no Windows."""
    try:
        if os.name == "nt":
            import ctypes

            ctypes.windll.kernel32.SetConsoleTitleW(texto)
        else:
            print("\x1b]0;" + texto + "\x07", end="", flush=True)
    except Exception:  # noqa: BLE001 - titulo e cortesia, nunca necessidade
        pass


def _maximiza_mac() -> None:
    """Maximiza a janela no macOS pelo AppleScript (o Terminal.app ignora ESC[9;0t).

    Terminal.app e iTerm2 nao implementam a sequencia xterm de maximizar, entao a
    unica via confiavel e falar com o proprio app. pide permissao de Automacao na
    primeira vez (uma janela do sistema; depois nunca mais).
    """
    programa = (os.environ.get("TERM_PROGRAM") or "").lower()
    alvo = "iTerm2" if "iterm" in programa else "Terminal"
    script = (
        'tell application "Finder" to set b to bounds of window of desktop\n'
        f'tell application "{alvo}" to set bounds of front window to b'
    )
    try:
        subprocess.run(["osascript", "-e", script], timeout=5,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


def _maximiza_x11(titulo: str) -> None:
    """Maximiza pelo gerenciador de janelas (X11) — VTE/gnome-terminal nao obedecem ESC[9;0t.

    Usa o TITULO da janela (que o TEO acabou de definir) e cai fora no Wayland, onde
    ferramenta de X11 nao alcanca a janela.
    """
    if not os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        return
    ferramenta = shutil.which("wmctrl")
    if not ferramenta:
        return
    try:
        subprocess.run([ferramenta, "-r", titulo, "-b",
                        "add,maximized_vert,maximized_horz"],
                       timeout=4, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       check=False)
    except (OSError, subprocess.SubprocessError):
        pass


def _esperar_console_estabilizar(limite_s: float = 1.5) -> None:
    """Depois do ShowWindow o Windows leva um instante para a janela assumir o
    tamanho novo. Desenhar a tela antes disso deixa a barra de baixo desenhada
    para a janela ANTIGA (no meio da tela, com o rodape vazio embaixo) - foi o
    que aconteceu na primeira abertura no Windows 10. Espera o tamanho mudar e
    ficar estavel; se nao mudar (janela ja maximizada), segue na hora.
    """
    try:
        def tamanho() -> tuple[int, int]:
            ts = os.get_terminal_size()
            return int(ts.columns), int(ts.lines)

        antes = tamanho()
        fim = time.time() + limite_s
        ultimo = antes
        estavel = 0
        while time.time() < fim:
            time.sleep(0.05)
            agora = tamanho()
            if agora != antes and agora == ultimo:
                estavel += 1
                if estavel >= 2:
                    return
            ultimo = agora
    except Exception:  # noqa: BLE001 - cortesia: nunca atrasa a abertura de verdade
        pass


def empurrar_cursor_para_o_fim() -> None:
    """No Windows: desce o cursor ate a ULTIMA linha da janela antes de a tela
    fixa desenhar.

    O console do Windows nao puxa o conteudo para o fim como o xterm: quando o
    banner/ajuda nao chega ao rodape da janela (ou quando a janela acabou de ser
    maximizada), o bloco de baixo do TEO era desenhado no MEIO da tela e o resto
    ficava vazio embaixo (relato no Windows 10: "nao se posiciona no final da
    tela"). Um '\\n' por linha que falta resolve e nao muda nada quando o cursor
    ja esta no fim.
    """
    if os.name != "nt":
        return
    try:
        import ctypes

        class _COORD(ctypes.Structure):
            _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]

        class _SMALL_RECT(ctypes.Structure):
            _fields_ = [("Left", ctypes.c_short), ("Top", ctypes.c_short),
                        ("Right", ctypes.c_short), ("Bottom", ctypes.c_short)]

        class _INFO(ctypes.Structure):
            _fields_ = [("dwSize", _COORD), ("dwCursorPosition", _COORD),
                        ("wAttributes", ctypes.c_ushort), ("srWindow", _SMALL_RECT),
                        ("dwMaximumWindowSize", _COORD)]

        alca = ctypes.windll.kernel32.GetStdHandle(-11)      # STDOUT
        info = _INFO()
        if not ctypes.windll.kernel32.GetConsoleScreenBufferInfo(alca,
                                                                ctypes.byref(info)):
            return
        faltam = int(info.srWindow.Bottom) - int(info.dwCursorPosition.Y)
        if 0 < faltam <= 200:
            sys.stdout.write("\n" * faltam)
            sys.stdout.flush()
    except Exception:  # noqa: BLE001 - cortesia: nunca impede a tela de abrir
        pass


def maximize_window(titulo: str = "TEO Agent") -> None:
    """Deixa a janela do TEO maximizada desde a abertura, nos TRES sistemas.

    Motivo: em janela estreita o rodape perde pedacos (o medidor de contexto e as
    teclas brigam pelo mesmo espaco) e o publico do TEO nao vai ficar arrastando
    borda de janela. Cada sistema pede um caminho diferente:

      Windows  API do proprio console (ShowWindow) - funciona sempre;
      macOS    AppleScript (Terminal.app/iTerm2 ignoram a sequencia xterm);
      Linux    ESC[9;0t (xterm/kitty) e, em X11, wmctrl pelo titulo da janela.
               No Wayland nao existe caminho de dentro do app: a janela abre no
               tamanho que o terminal/atalho definiu.

    Sempre antes de a tela desenhar: redimensionar com a tela viva bagunca o layout.
    """
    try:
        if os.name == "nt":
            import ctypes

            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
                _esperar_console_estabilizar()
        elif sys.platform == "darwin":
            _maximiza_mac()
        else:
            print("\x1b[9;0t", end="", flush=True)  # xterm/kitty: maximizar
            _maximiza_x11(titulo)
    except Exception:  # noqa: BLE001 - cortesia, nunca necessidade
        pass


def prepare_console(cfg: dict | None = None) -> None:
    """Nome na janela (+ maximizar, se pedido) (+ letra no Windows): antes da 1a tela.

    A maximizacao deixou de ser automatica: forcar a janela inteira incomodou
    quem usa o TEO lado a lado com outro programa (reclamacao de cliente). Quem
    quer a janela cheia liga em /configurar (opcao "Janela maximizada") ou roda
    `bgh chat --maximizar` naquela vez.
    """
    set_window_title("TEO Agent")
    if (cfg or {}).get("maximizar"):
        maximize_window("TEO Agent")
    if os.name == "nt":
        # Tamanho da letra escolhido no /fonte vale ja nesta abertura (Windows tem
        # API para isso; Linux/macOS dependem do proprio terminal).
        tela.fonte_windows(tela.nivel(cfg))


def ctx_parts(cfg: dict, usage: dict) -> tuple[str, str]:
    """(medidor, extra) separados: a tela decide se o extra cabe na janela.

    Funcao pura (le so cfg/usage): testavel sem instanciar o ChatCore. Quando o
    servidor ja informou os tokens do ultimo pedido, o numero mostrado e o REAL;
    antes disso e a estimativa de 3,5 caracteres por token, marcada com '~' para
    ninguem confundir estimativa com contagem do provedor.
    """
    tokens = usage.get("tokens")
    teto = usage.get("tokens_teto")
    if tokens:
        marca = "" if usage.get("tokens_reais") else "~"
        if teto:
            # "usado de teto": escrever o numero depois do teto em chars fazia
            # parecer que o teto inteiro valia esses tokens (confusao real).
            tok_txt = t("ctx.tokens_teto", marca=marca, tokens=abrevia(tokens),
                        teto=abrevia(teto))
        else:
            tok_txt = t("ctx.tokens", marca=marca, tokens=abrevia(tokens))
    else:
        tok_txt = ""
    txt = t("ctx.meter", pct=usage["pct"], budget=usage["budget"], tokens=tok_txt,
            messages=usage["messages"])
    extra = ""
    srv = cfg.get("server_context_tokens")
    if isinstance(srv, (int, float)) and srv > 0:
        entrega_chars = int(srv * CHARS_POR_TOKEN * FOLGA_LEITURA)
        if entrega_chars > usage["budget"]:
            extra = t("ctx.extra", tokens=f"{int(srv):,}".replace(",", "."))
    return txt, extra


def md_clean(text: str) -> str:
    """Tira ruido de markdown para leitura simples (idoso/crianca le em texto puro).

    Remove ** e cercas de codigo, cabecalhos # e linhas '---'; normaliza marcadores
    de lista para '- '. As quebras de linha do modelo sao PRESERVADAS (a tela as
    mostrava esmagadas, virando um bloco corrido).
    """
    text = text.replace("**", "").replace("```", "")
    text = re.sub(r"^#{1,6}[ ]?", "", text, flags=re.M)
    text = re.sub(r"^[ \t]*[*\u2022][ \t]+", "  - ", text, flags=re.M)
    text = re.sub(r"^[ \t]*-{3,}[ \t]*$", "", text, flags=re.M)
    return text


# O gatinho de abertura: o harness se chama TEO (nome do gato preto do autor)
CAT_ART = (
    '     /\\_/\\',
    '    ( o.o )',
    '     > ^ <',
    '      TEO',
)












class ConsoleSink:
    """Affiche classica (rich), usada quando nao ha tela fixa."""

    def __init__(self, cfg: dict | None = None):
        self.cfg = cfg if cfg is not None else {}
        self.pendente = ""     # texto ditado que vira a proxima linha digitada
        self.console = Console(style=tela.estilo_rich(tela.cor(self.cfg)) or None)

    def line(self, text: str, style: str | None = None) -> None:
        self.console.print(text, style=style or "", markup=False)

    def parts(self, segments: list) -> None:
        """Uma linha montada em pedacos com cores diferentes (ex.: ajuda)."""
        for text, style in segments:
            self.console.print(text, end="", style=style or "", markup=False)
        self.console.print("")

    def sep(self, title: str | None = None) -> None:
        self.console.print(f"\n{LINE}")
        if title:
            self.console.print(title, style="bold", markup=False)
            self.console.print(LINE)

    def border(self) -> None:
        """Divisor '=' ate a borda da tela (abre e fecha blocos importantes)."""
        width = max(20, int(getattr(self.console, "width", 0) or 46))
        self.console.print("=" * width, style="dim", markup=False)

    def largura(self) -> int | None:
        """Largura do console: a tabela da resposta precisa caber inteira."""
        return max(20, int(getattr(self.console, "width", 0) or 78) - 1)

    def thinking(self, text: str) -> None:
        self.console.print(text, end="", style="#808080 italic", markup=False)

    def answer(self, text: str) -> None:
        self.console.print(text, end="", style="white", markup=False)

    def tool_event(self, name: str, preview: str) -> None:
        self.console.print(f"> {name}: {preview}", style="dim", markup=False)

    def status(self, text: str) -> None:
        pass  # sem barra de status no modo classico

    def aplicar_tema(self) -> None:
        """Cor de fundo no modo classico: OSC 11 + letra de contraste no rich."""
        nome = tela.cor(self.cfg)
        seq = tela.escape_fundo(nome)
        if not seq and getattr(self, "_cor_pintada", "padrao") != "padrao":
            seq = tela.RESET_FUNDO      # voltou ao padrao: devolve a cor do terminal
        self._cor_pintada = nome
        tela.escrever(seq)
        self.console = Console(style=tela.estilo_rich(nome) or None)

    def preencher(self, texto: str) -> None:
        """Modo classico: nao existe linha editavel; o texto vira a proxima entrada."""
        self.pendente = str(texto)

    def bipar(self) -> None:
        """Campainha do terminal: aviso sonoro do ditado (nao depende de audio)."""
        try:
            print("\a", end="", flush=True)
        except (OSError, ValueError):
            pass

    def read_prompt(self) -> str:
        if self.pendente:
            texto, self.pendente = self.pendente, ""
            # mostra o que vai ser enviado, com o mesmo rotulo da linha de digitar
            self.console.print(f"{t('sink.prompt')}{texto}", markup=False)
            return texto
        return self.console.input(f"\n[bold cyan]{t('sink.prompt')}[/bold cyan]")

    def ask_line(self, prompt: str, default: str = "", secret: bool = False) -> str:
        """Pergunta de texto livre (assistente do /configurar); Enter sozinho = padrao."""
        fn = getpass.getpass if secret else input
        label = f"{prompt}{f' [{default}]' if default else ''}: "
        try:
            raw = fn(label).strip()
        except (EOFError, KeyboardInterrupt):
            return default
        return raw or default

    def ask_approval(self, label: str, detail: str, allow_always: bool) -> str:
        options, codes = build_approval_options(allow_always)
        self.console.print()
        self.console.print(t("approval.header"), style="bold yellow", markup=False)
        self.console.print(label, style="bold", markup=False)
        for ln in str(detail).splitlines()[:8]:
            if ln.strip():
                self.console.print(f"   {ln}", markup=False)
        self.console.print(t("approval.question"), markup=False)
        for i, opt in enumerate(options, start=1):
            self.console.print(f"  [{i}] {opt}", markup=False)
        try:
            raw = input(t("approval.prompt_deny", n=len(options)))
        except (EOFError, KeyboardInterrupt):
            return "d"
        return parse_approval_choice(raw, codes)

    def ask_choice(self, title: str, label: str, options: list) -> str:
        """Menu numerico de escolha (ex.: nivel de pensamento); Enter = opcao 1."""
        self.console.print()
        self.console.print(f"== {title} ==", style="bold cyan", markup=False)
        self.console.print(label, markup=False)
        for i, opt in enumerate(options, start=1):
            self.console.print(f"  [{i}] {opt}", markup=False)
        try:
            raw = input(t("approval.prompt_choice", first=options[0]))
        except (EOFError, KeyboardInterrupt):
            return options[0]
        return parse_approval_choice(raw, options, default=options[0])


class ChatCore:
    """Logica de chat igual nas duas telas. submit() roda um turno completo."""

    def __init__(self, cfg: dict, sink, llm: LLM | None = None):
        self.cfg = cfg
        try:   # rascunho e' conforto: poda as pastas velhas do tmp sem barulho
            limpeza.podar_sub_tmp()
        except Exception:
            pass
        i18n.set_lang(cfg.get("lang"))   # toda frase da tela sai no idioma salvo
        self.sink = sink
        self.llm = llm or LLM(cfg)
        self.gate = Gate(cfg, sink.ask_approval)
        self.agent = Agent(cfg, self.llm, self.gate, on_event=sink.tool_event)
        self.model_list: list[str] = []
        self.pending_attach: str | None = None
        self.pending_image: str | None = None   # foto anexada (vai para a visao)
        # Estado do streaming: pensamento e resposta em blocos separados.
        self.st = {"thinking": False, "resposta": False}
        self._pend = ""  # '*' do fim de um pedaco aguarda o proximo ('**' dividido)
        # Tabela do modelo ("| a | b |") e desenhada aqui como caixa ASCII: no
        # terminal ela chegava crua e a quebra de linha da tela partia os pipes.
        # A tela do navegador desenha a grade em HTML (app.js): la a caixa ASCII
        # atrapalharia, e a tela avisa isso com tabela_ascii = False.
        self._tab_ligada = bool(getattr(sink, "tabela_ascii", True))
        self._tab = tabela.FiltroTabela()
        self.agent.on_reasoning_delta = self._on_reasoning
        self.agent.on_text_delta = self._on_text
        # Avisos do cliente (espera longa, fallback sem streaming) viram linha na tela:
        # espera nunca pode ser lida como programa travado.
        self.llm.on_note = lambda texto: self.sink.line(texto, style="yellow")
        # Avisos do agente (compactando, contexto estourou) seguem o mesmo canal.
        self.agent.on_note = lambda texto: self.sink.line(texto, style="yellow")
        # Cada chamada do modelo (rodada de ferramenta ou fechamento) comeca bloco
        # novo: sem isso o cabecalho 'resposta' ficava preso da rodada anterior e a
        # resposta final saia colada no bloco de pensamento.
        self.agent.on_round_start = self._reset_stream_state
        # Contador de tokens do pedido vai para a tela (palco mostra por etapa),
        # quando a tela sabe desenhar isso (a tela fixa sabe; o modo classico nao).
        if hasattr(self.sink, "on_usage"):
            self.agent.on_usage = self.sink.on_usage
        # Canal dos lembretes: o timer da ferramenta `lembrete` chama isto quando a
        # hora chega (linha na tela + som/notificacao do /aviso, quando a tela sabe).
        self.agent.tools.ctx.avisar = self._avisar_lembrete
        # Abertura: se o teto gravado pertence a outro servidor/modelo, re-sonda
        # antes de qualquer barra ser desenhada (barra nunca mostra numero emprestado).
        self._refresh_server_context(troca=False, render=False)

    def _avisar_lembrete(self, texto: str) -> None:
        """O lembrete chegou (roda na thread do timer): escreve e faz o aviso.

        Nada aqui pode derrubar o processo - o turno pode estar no meio de outra
        coisa, ou a tela ja pode ter fechado.
        """
        try:
            self.sink.line(texto, style="cyan")
        except Exception:  # noqa: BLE001
            pass
        avisar = getattr(self.sink, "avisar", None)
        if callable(avisar):
            try:
                avisar(t("lembrete.titulo"), texto)
            except Exception:  # noqa: BLE001
                pass

    # ----- streaming -> sink ---------------------------------------------------
    def _reset_stream_state(self) -> None:
        """Cabecalhos de pensamento/resposta valem por chamada do modelo, nao por turno."""
        self._flush_pend()
        self.st = {"thinking": False, "resposta": False}
        if hasattr(self.sink, "rodada_nova"):
            self.sink.rodada_nova()   # palco mostra em que rodada esta
        # O medidor da barra de baixo anda a CADA rodada: e' aqui que a saida da
        # ferramenta ja entrou no historico. Sem isto ele so' era reescrito no fim
        # do turno e a barra amarela mostrava o numero do turno anterior ao lado
        # do relogio subindo ("ctx 3% ... (1 msg)" parado por 6 minutos).
        self.refresh_ctx()

    def steer(self, text: str) -> None:
        """Mensagem digitada durante o processamento: vai ao modelo na proxima
        fronteira de rodada (estilo Hermes), sem derrubar o turno."""
        self.agent.steer(text)

    def _avisar_modelo(self) -> None:
        """Conta a tela qual modelo/servidor esta valendo AGORA.

        A linha de cima da tela do navegador mostra o modelo. Sem este aviso ela
        continuava com o nome do provedor anterior depois do /provedor (e do
        /modelo) ate a pagina ser recarregada. Tela que nao tem essa linha
        simplesmente nao implementa o metodo.
        """
        avisar = getattr(self.sink, "modelo_agora", None)
        if callable(avisar):
            avisar(self.cfg.get("model", ""), self.cfg.get("base_url", ""))

    def _refresh_server_context(self, *, troca: bool, render: bool) -> None:
        """Assume o teto de contexto publicado pelo servidor do provedor/modelo atual.

        Regra pedida pelo dono do projeto: a barra mostra o que o servidor entrega
        AGORA, nunca o numero gravado por um servidor/modelo anterior. Troca de
        provedor ou de modelo sempre re-sonda. Na abertura, re-sonda so quando o
        numero gravado pertence a outro servidor/modelo (estado estavel nao paga
        rede nem atrasa a tela).
        """
        chave_atual = f"{self.cfg.get('base_url', '')}|{self.cfg.get('model', '')}"
        if not troca and self.cfg.get("server_context_key") == chave_atual:
            return  # o numero gravado e exatamente o deste servidor com este modelo
        probe = getattr(self.llm, "discover_context", None)
        tokens = None
        if probe is not None:
            try:
                tokens = probe()
            except Exception:  # noqa: BLE001 - sondagem nunca derruba o comando
                tokens = None
        if isinstance(tokens, (int, float)) and tokens > 0:
            self.cfg["server_context_tokens"] = int(tokens)
            self.cfg["server_context_key"] = chave_atual
            entrega = int(int(tokens) * CHARS_POR_TOKEN * FOLGA_LEITURA)
            budget = int(self.cfg.get("context_budget_chars", 250000))
            if entrega < budget:
                # Teto real menor que o orcamento: comprimir mais cedo evita turno
                # quebrando no meio por contexto (mesma conta do assistente de setup).
                self.cfg["context_budget_chars"] = max(8000, entrega)
                for dono in (self.agent, self.llm):
                    dono_cfg = getattr(dono, "cfg", None)
                    if dono_cfg is not None and dono_cfg is not self.cfg:
                        dono_cfg["context_budget_chars"] = self.cfg["context_budget_chars"]
            save_config(self.cfg)
        elif self.cfg.pop("server_context_key", None) is not None or troca:
            # Sem publicacao nova: numero de outro servidor/modelo nao pode mentir na barra.
            self.cfg.pop("server_context_tokens", None)
            save_config(self.cfg)
        if render:
            self.print_ctx()

    def _on_reasoning(self, chunk: str) -> None:
        if not self.cfg.get("show_thinking", True):
            return  # pensamento desligado na tela: o modelo pode reasoning, mas nao pintamos
        if not self.st["thinking"]:
            self.sink.sep(t("turn.sep.thinking"))
            self.st["thinking"] = True
        self.sink.thinking(chunk)

    def _on_text(self, chunk: str) -> None:
        if not self.st["resposta"]:
            if self.st["thinking"]:
                self.sink.line("")
                self.st["thinking"] = False
            self.sink.sep(t("turn.sep.answer"))
            self.st["resposta"] = True
        buf = self._pend + chunk
        trail = len(buf) - len(buf.rstrip("*"))
        self._pend = buf[len(buf) - trail:] if 0 < trail <= 2 else ""
        body = buf[:len(buf) - len(self._pend)]
        if body:
            pronto = md_clean(body)
            if self._tab_ligada:
                pronto = self._tab.feed(pronto, self._largura_tela())
            if pronto:
                self.sink.answer(pronto)

    def _flush_pend(self) -> None:
        if self._pend:
            self.sink.answer(md_clean(self._pend))
            self._pend = ""
        if not self._tab_ligada:
            return
        # Tabela que estava sendo segurada aparece aqui: fim do turno, parada do
        # usuario e fechamento por limite passam todos por este ponto.
        resto = self._tab.flush(self._largura_tela())
        if resto:
            self.sink.answer(resto)

    def _largura_tela(self) -> int | None:
        """Largura util da tela, quando ela sabe (a caixa da tabela precisa caber).

        A tela fixa devolve a largura da janela; o modo classico, a do console.
        Tela que nao implementa `largura` fica sem teto e a caixa sai no tamanho
        natural do conteudo.
        """
        fn = getattr(self.sink, "largura", None)
        if fn is None:
            return None
        try:
            valor = int(fn())
        except Exception:  # noqa: BLE001 - largura desconhecida nao derruba a resposta
            return None
        return valor if valor >= 20 else None

    # ----- conforto: buscar, exportar e erro ----------------------------------
    @staticmethod
    def _sem_marcas(texto: str) -> str:
        """Tira as linhas que o TEO pendura no fim do pedido ((AGORA: ...), memorias).

        Elas ajudam o modelo, mas nao fazem sentido num texto que a pessoa vai
        mandar para outra pessoa (/exportar) nem num trecho de busca.
        """
        linhas = str(texto or "").splitlines()
        while (linhas and linhas[-1].strip().startswith("(")
               and linhas[-1].strip().endswith(")")):
            linhas.pop()
        return "\n".join(linhas).strip()

    @staticmethod
    def _caminho_curto(caminho) -> str:
        """Caminho com ~ na frente (a tela nao precisa do /home inteiro)."""
        texto = str(caminho)
        casa = str(Path.home())
        return "~" + texto[len(casa):] if texto.startswith(casa) else texto

    def _buscar_na_conversa(self, termo: str) -> None:
        """/buscar: procura uma palavra na conversa e mostra os trechos.

        O que a pessoa ve na tela e o rolar do terminal; a conversa guardada e' a
        mesma coisa em texto, com os resultados de ferramenta dentro.
        """
        termo = termo.strip()
        if len(termo) < 2:
            self.sink.line(t("cmd.find.bad", cmd=i18n.cmd("find")), style="yellow")
            return
        baixo = termo.lower()
        achados: list[tuple[str, str]] = []
        for mensagem in self.agent.messages[1:]:
            papel = str(mensagem.get("role") or "")
            if papel not in ("user", "assistant", "tool"):
                continue
            texto = self._sem_marcas(self.agent._texto_de(mensagem))
            pos = texto.lower().find(baixo)
            if pos < 0:
                continue
            ini = max(0, pos - 40)
            fim = min(len(texto), pos + len(termo) + 60)
            achados.append((papel, " ".join(texto[ini:fim].split())))
        if not achados:
            self.sink.line(t("cmd.find.none", termo=termo), style="yellow")
            return
        self.sink.line(t("cmd.find.header", n=len(achados), termo=termo),
                       style="bold")
        mostrar = achados[-15:]   # os mais recentes sao os que a pessoa lembra
        for papel, trecho in mostrar:
            if papel == "user":
                rotulo = t("cmd.find.user")
            elif papel == "assistant":
                rotulo = t("cmd.find.bot")
            else:
                rotulo = t("cmd.find.tool")
            self.sink.line(f"  [{rotulo}] ...{trecho}...")
        if len(achados) > len(mostrar):
            self.sink.line(t("cmd.find.more", n=len(achados) - len(mostrar)),
                           style="dim")

    def _exportar_conversa(self, nome: str) -> None:
        """/exportar: salva a conversa em ~/Documentos como texto simples.

        So' o dialogo (pessoa e TEO): resultado de ferramenta e rascunho nao vao
        para o arquivo que a pessoa vai mandar para alguem.
        """
        from .tools.documents import documents_dir

        falas: list[tuple[str, str]] = []
        for mensagem in self.agent.messages[1:]:
            papel = str(mensagem.get("role") or "")
            if papel not in ("user", "assistant"):
                continue
            texto = self._sem_marcas(self.agent._texto_de(mensagem)).strip()
            if texto:
                falas.append((papel, texto))
        if not falas:
            self.sink.line(t("cmd.export.empty"), style="yellow")
            return
        agora = datetime.datetime.now()
        apelido = re.sub(r"[^a-zA-Z0-9]+", "-", nome or "").strip("-").lower()[:40]
        arquivo = (f"teo-{apelido}-{agora:%Y-%m-%d_%H%M}.txt" if apelido
                   else f"teo-conversa-{agora:%Y-%m-%d_%H%M}.txt")
        alvo = documents_dir() / arquivo
        linhas = [t("cmd.export.header", quando=agora.strftime("%d/%m/%Y %H:%M"),
                    modelo=str(self.cfg.get("model", ""))), ""]
        for papel, texto in falas:
            rotulo = t("cmd.export.user") if papel == "user" else t("cmd.export.bot")
            linhas += [f"[{rotulo}]", texto, ""]
        try:
            alvo.write_text("\n".join(linhas).rstrip() + "\n", encoding="utf-8")
        except OSError:
            self.sink.line(t("cmd.export.fail", caminho=self._caminho_curto(alvo)),
                           style="yellow")
            return
        self.sink.line(t("cmd.export.ok", caminho=self._caminho_curto(alvo)),
                       style="cyan")

    def _mostrar_ultimo_erro(self) -> None:
        """/erro: mostra o ultimo bloco do erro.log, pronto para copiar.

        A tela nunca mostra traceback (assusta); aqui a pessoa PEDE, e recebe o
        bloco para mandar para quem da suporte.
        """
        caminho = CONFIG_PATH.parent / "erro.log"
        try:
            linhas = caminho.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            linhas = []
        if not linhas:
            self.sink.line(t("cmd.erro.none"), style="cyan")
            return
        inicio = 0
        for i, linha in enumerate(linhas):
            if linha.startswith("====="):
                inicio = i
        bloco = linhas[inicio:][:40]
        self.sink.border()
        self.sink.line(t("cmd.erro.title", caminho=self._caminho_curto(caminho)),
                       style="bold")
        for linha in bloco:
            self.sink.line(linha, style="dim")
        self.sink.border()
        self.sink.line(t("cmd.erro.hint"), style="dim")

    def _destino_handoff(self, rest: str) -> Path:
        """/handoff [pasta/nome]: onde salvar o documento.

        Regras (as que uma pessoa espera):
        - sem argumento          -> pasta atual/handoff-<data>.md
        - pasta que ja' existe   -> aquela pasta/handoff-<data>.md
        - .../algo/ (com barra)  -> cria a pasta e usa o nome padrao
        - .../meu-nome           -> .../meu-nome.md (nao mexe em extensao que ja' e' .md/.txt)
        Caminho relativo e' relativo a pasta atual.
        """
        agora = datetime.datetime.now()
        padrao = f"handoff-{agora:%Y-%m-%d_%H%M}.md"
        pedaco = (rest or "").strip().strip('"').strip("'")
        if not pedaco:
            return Path.cwd() / padrao
        alvo = Path(os.path.expanduser(pedaco))
        if not alvo.is_absolute():
            alvo = Path.cwd() / alvo
        if alvo.is_dir() or pedaco.endswith(("/", os.sep)):
            return alvo / padrao
        if alvo.suffix.lower() not in (".md", ".markdown", ".txt"):
            alvo = alvo.with_name(alvo.name + ".md")
        return alvo

    def _passar_adiante(self, rest: str = "") -> None:
        """/handoff [pasta/nome]: salva um .md com o que foi feito e o que falta.

        O resumo vem do MODELO (ele tem a conversa). Se o modelo falhar, o arquivo
        ainda sai com o registro das perguntas - um handoff pobre e' melhor que
        nenhum, e a tela diz exatamente o que aconteceu.
        """
        falas = [m for m in self.agent.messages[1:]
                 if str(m.get("role")) in ("user", "assistant")]
        if not falas:
            self.sink.line(t("cmd.handoff.empty"), style="yellow")
            return
        # Transcricao LIMITADA: o handoff nao pode depender do tamanho da conversa
        # (contexto gigante = erro no provedor justo na hora de salvar).
        transcript = "\n".join(
            f"{m.get('role')}: {self.agent._texto_de(m)[:1500]}"
            for m in falas[-30:]
        )
        corpo = ""
        try:
            resposta = self.llm.chat([
                {"role": "system", "content": t("handoff.pedido")},
                {"role": "user", "content": transcript},
            ])
            corpo = str(resposta.get("content") or "").strip()
        except LLMError as exc:
            self.sink.line(t("cmd.handoff.fail_llm",
                             erro=str(exc).splitlines()[0][:160]), style="yellow")
        if not corpo:
            perguntas = [self.agent._texto_de(m)[:300] for m in falas[-20:]
                         if str(m.get("role")) == "user"]
            corpo = t("handoff.sem_resumo") + "\n\n" + "\n".join(
                f"- {p}" for p in perguntas)
        agora = datetime.datetime.now()
        alvo = self._destino_handoff(rest)
        ok, bloqueio = self.gate.path_ok(str(alvo))
        if not ok:
            self.sink.line(bloqueio, style="yellow")
            return
        cabecalho = t("handoff.titulo", quando=agora.strftime("%d/%m/%Y %H:%M"),
                      modelo=str(self.cfg.get("model", "")),
                      pasta=self._caminho_curto(alvo.parent), nome=alvo.name)
        try:
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_text(cabecalho + "\n\n" + corpo + "\n", encoding="utf-8")
        except OSError as exc:
            self.sink.line(t("cmd.handoff.fail_write",
                             caminho=self._caminho_curto(alvo), erro=exc),
                           style="yellow")
            return
        self.sink.line(t("cmd.handoff.ok", caminho=self._caminho_curto(alvo),
                         nome=alvo.name), style="cyan")

    # ----- sessoes guardadas ---------------------------------------------------
    def _abrir_sessao(self, rest: str) -> None:
        """/abrir <numero>: troca a conversa pela guardada (numero do /sessoes).

        A conversa que estava aberta tambem e' guardada antes - trocar de sessao
        nunca perde nada.
        """
        numero = (rest or "").strip()
        if not numero.isdigit():
            self.sink.line(t("cmd.open.bad", cmd=i18n.cmd("sessions")), style="yellow")
        else:
            aberta = self.agent.abrir_sessao(int(numero))
            if aberta is None:
                self.sink.line(t("cmd.open.miss", n=numero,
                                 cmd=i18n.cmd("sessions")), style="yellow")
            else:
                self.sink.line(t("cmd.open.done", data=aberta["data"],
                                 titulo=aberta["titulo"], msgs=aberta["msgs"]),
                               style="cyan")
        self.print_ctx()   # medidor e contagem de mensagens da conversa na tela

    # ----- janela de contexto ---------------------------------------------------
    def refresh_ctx(self, usage: dict | None = None) -> bool:
        """Atualiza SO' o medidor da tela; True quando a tela tem barra fixa.

        E' o pedaco do print_ctx que vale tambem NO MEIO do turno: a tela fixa
        repinta a barra de baixo a cada 0,3s, mas desenhava o valor guardado no
        ultimo print_ctx - e print_ctx so' rodava no FIM do turno. Agora cada
        rodada do modelo (Agent._round_start) chama este metodo.
        Nao imprime os avisos de "contexto enchendo/compactado": esses continuam
        sendo do print_ctx, uma vez por fronteira de turno, para nao repetir a
        mesma linha amarela a cada rodada.
        """
        if not hasattr(self.sink, "set_ctx"):
            return False   # modo classico: sem barra fixa, nem vale medir o historico
        uso = usage if usage is not None else self.agent.ctx_usage()
        core, extra = self._ctx_parts(uso)
        self.sink.set_ctx(core, uso["pct"], self.agent._compress_pct(), extra=extra)
        return True

    def print_ctx(self) -> None:
        usage = self.agent.ctx_usage()
        limite_pct = self.agent._compress_pct()  # o aviso e a compactacao no mesmo ponto
        core, extra = self._ctx_parts(usage)
        txt = core + extra
        if self.refresh_ctx(usage):
            if self.agent.last_compressed:
                self.sink.line(t("ctx.compacted"), style="dim")
            elif usage["pct"] >= limite_pct:
                self.sink.line(t("ctx.filling"), style="dim")
            return
        color = "green" if usage["pct"] < 50 else ("yellow" if usage["pct"] < 80 else "red")
        self.sink.sep()
        self.sink.line(txt, style=color)
        if self.agent.last_compressed:
            self.sink.line(t("ctx.compacted"), style="dim")
        elif usage["pct"] >= limite_pct:
            self.sink.line(t("ctx.filling"), style="dim")

    def _ctx_parts(self, usage: dict) -> tuple[str, str]:
        return ctx_parts(self.cfg, usage)

    def _ctx_footer_text(self, usage: dict) -> str:
        """Texto do rodape; quando o provedor entrega mais que o orcamento, avisa
        que o numero exibido e o teto de leitura do TEO, nao o limite do servidor."""
        core, extra = ctx_parts(self.cfg, usage)
        return core + extra

    def banner(self) -> None:
        set_window_title("TEO Agent")  # janela com nome: mais facil de achar (no Windows vale mais)
        self.sink.line("")
        for art_line in CAT_ART:          # o gatinho TEO abre a tela
            self.sink.line(art_line)
        self.sink.line("")
        self.sink.border()   # abre o bloco de boas-vindas
        self.sink.line(t("banner.title"), style="bold")
        self.sink.line(t("banner.model", model=self.cfg["model"],
                         base_url=self.cfg["base_url"],
                         thinking=self.cfg.get("thinking", "auto")), style="cyan")
        if SESSION_FILE.exists():
            self.sink.line(t("banner.resumed", new=i18n.cmd("new")), style="dim")
        for seg_line in help_lines():
            self.sink.parts(seg_line)
        self.sink.border()   # fecha o bloco de boas-vindas

    def check_update_on_start(self) -> None:
        """Confere versao nova UMA vez, na abertura, sem segurar a tela.

        Roda em segundo plano de proposito: no cliente a rede pode estar lenta
        ou fora, e a abertura nao pode ficar esperando o GitHub. A tela recebe
        uma linha so quando ha o que dizer (versao nova ou falha de acesso).
        """
        if not self.cfg.get("update_check", True):
            return
        from . import __version__
        from .updater import startup_check

        def _worker() -> None:
            try:
                texto, versao = startup_check(__version__)
            except Exception:  # noqa: BLE001 - cortesia de abertura nunca derruba o TEO
                return
            if texto:
                self.sink.line(texto, style="cyan" if versao else "dim")

        self._update_thread = threading.Thread(target=_worker, daemon=True)
        self._update_thread.start()

    def aviso_scratch_on_start(self) -> None:
        """Avisa na abertura quando a pasta de rascunhos passou do tamanho combinado.

        Mesmo espirito do aviso de versao nova: uma linha, no comeco, sem segurar a
        tela. O numero vem do `/limpar NGB` (config `scratch_aviso_gb`, 3 GB de
        fabrica). Sem isso a pasta crescia calada ate encher o disco do cliente -
        os scripts do run_python e os temporarios dos comandos ficam todos ali.
        """
        try:
            excedeu = limpeza.precisa_aviso(self.cfg)
        except OSError:
            return          # pasta ilegivel nao pode impedir a abertura
        if not excedeu:
            return
        _quantos, total = excedeu
        self.sink.line(t("cmd.scratch.aviso",
                         size=limpeza.tamanho_legivel(total),
                         gb=limpeza.gb_legivel(limpeza.aviso_gb(self.cfg)),
                         cmd=i18n.cmd("clean")), style="yellow")

    def _list_models(self) -> None:
        try:
            self.model_list = self.llm.list_models()
            if not self.model_list:
                self.sink.line(t("cmd.model.no_list"))
            em_uso_marcado = False
            for i, m in enumerate(self.model_list, start=1):
                marca = t("common.in_use") if m == self.cfg["model"] else ""
                if marca:
                    em_uso_marcado = True
                self.sink.line(f"  {i}. {m}{marca}")
            if self.model_list and not em_uso_marcado:
                # Provedores as vezes renomeiam IDs: sem igual exato, a lista ficaria
                # sem marca nenhuma e o usuario acharia que o medidor esta quebrado.
                self.sink.line(t("cmd.model.not_in_list", model=self.cfg["model"]),
                               style="dim")
        except LLMError as exc:
            log_error(exc, "lista de modelos")
            self.sink.line(t("cmd.model.no_answer"), style="yellow")
        except Exception as exc:  # noqa: BLE001 - servidor estranho nunca derruba a tela
            log_error(exc, "lista de modelos")
            self.sink.line(t("cmd.model.bad_answer", doctor=i18n.cmd("doctor")),
                           style="yellow")

    def _list_profiles(self) -> None:
        from .config import list_profiles as lp

        names = lp(self.cfg)
        if not names:
            self.sink.line(t("cmd.provider.none"))
        for i, p in enumerate(names, start=1):
            prof = self.cfg["profiles"][p]
            marca = t("common.in_use") if p == self.cfg.get("active_profile") else ""
            self.sink.line(t("cmd.provider.row", n=i, name=p, marca=marca,
                             model=prof["model"], base_url=prof["base_url"]))

    def _thinking_options(self) -> list[str]:
        """Niveis oferecidos apos trocar modelo/provedor (no idioma da tela)."""
        return [t("common.keep_current"), "off", "minimum", "low", "medium",
                "high", "xhigh", "max", "ultra", "auto"]

    def _ask_thinking_level(self) -> None:
        """Depois de trocar de modelo/provedor, oferece o nivel de pensamento."""
        if not hasattr(self.sink, "ask_choice"):
            return
        opcoes = self._thinking_options()
        escolha = self.sink.ask_choice(
            t("ask.thinking.title"),
            t("ask.thinking.label"),
            opcoes,
        )
        if escolha and escolha != opcoes[0]:
            self.cfg["thinking"] = escolha
            save_config(self.cfg)
            self.llm.cfg["thinking"] = escolha
            self.sink.line(t("ask.thinking.done", level=escolha), style="cyan")

    def _set_lang(self, codigo: str) -> None:
        """Troca o idioma na hora: config, tela e o pedido que vai ao modelo."""
        self.cfg["lang"] = codigo
        i18n.set_lang(codigo)
        save_config(self.cfg)
        if isinstance(getattr(self.agent, "cfg", None), dict):
            self.agent.cfg["lang"] = codigo
        ferramentas = getattr(self.agent, "tools", None)
        if hasattr(ferramentas, "relocalize"):
            ferramentas.relocalize()   # descricoes das ferramentas tambem trocam
        if hasattr(self.agent, "refresh_prompt"):
            self.agent.refresh_prompt()   # o modelo passa a responder no idioma novo
        self.sink.line(t("lang.changed", name=i18n.LANG_NAMES[codigo]), style="cyan")
        # A lista de ajuda no idioma novo e a prova visivel da troca.
        self.sink.border()
        for seg_line in help_lines():
            self.sink.parts(seg_line)
        self.sink.border()
        self.print_ctx()   # o medidor do rodape tambem troca de idioma na hora

    def stop(self) -> None:
        """UI chama isto quando o usuario manda parar."""
        self.agent.stop_event.set()

    def _run_setup_wizard(self) -> str:
        """Assistente do 'bgh setup' rodando DENTRO da tela (/configurar).

        Caso real: pessoa instalou, errou a chave e ficou no 'voce>' sem saber
        como consertar. Aqui ela conserta sem sair do TEO; serve para o provedor
        atual ou para cadastrar um novo (os antigos continuam salvos).
        """
        from .setup_wizard import run as run_setup

        ask_fn = getattr(self.sink, "ask_line", None)
        if ask_fn is None:
            self.sink.line(t("cmd.setup.no_menu"), style="yellow")
            return "continue"
        # O cartao de pergunta cobre o historico no navegador: o que o
        # assistente diz antes da pergunta passa a viajar junto com ela.
        novo_contexto = getattr(self.sink, "contexto_novo", None)
        if novo_contexto is not None:
            novo_contexto()
        run_setup(ask=ask_fn,
                  say=lambda *a: self.sink.line(" ".join(str(x) for x in a)),
                  from_chat=True)
        try:
            novo = load_config()
        except ConfigError as exc:
            self.sink.line(str(exc), style="red")
            return "continue"
        # Mesmo objeto de dict: agente, gate e tela passam a ver a conexao nova.
        self.cfg.clear()
        self.cfg.update(novo)
        self.llm = LLM(self.cfg)
        self.llm.on_note = lambda texto: self.sink.line(texto, style="yellow")
        self.agent.llm = self.llm
        # O assistente tambem pode ter mudado o idioma (primeira configuracao):
        # a tela e o pedido ao modelo passam a valer no idioma escolhido.
        i18n.set_lang(self.cfg.get("lang"))
        self.agent.refresh_prompt()
        self.sink.line(t("cmd.setup.connected", model=self.cfg["model"],
                         base_url=self.cfg["base_url"]), style="cyan")
        self._ask_thinking_level()
        return "continue"

    # ----- menu de arquivos (tela fixa) ----------------------------------------
    MENU_MAX = 18  # itens por menu: numero alto demais nao se acha na tela

    def _escolher_caminho(self, inicio: str, para_anexar: bool = False) -> str | None:
        """Menu numerado de pastas/arquivos: navega, pagina e devolve o arquivo.

        Motivo (pedido do usuario): pessoa idosa ou crianca nao deve digitar
        caminho. Cada linha DIZ o que acontece se escolher ("entrar em: ...",
        "anexar: ..."), o rotulo ensina a digitar o numero e a opcao 1 sempre
        cancela (Enter/ESC nao escolhem nada por engano).

        Pasta com muita coisa: a lista PAGINA de MENU_MAX em MENU_MAX e a opcao
        "mais itens" mostra o resto (antes ela existia mas cancelava a escolha -
        o usuario digitava o numero dela e o TEO simplesmente saia).
        """
        atual = os.path.abspath(os.path.expanduser(inicio) or os.getcwd())
        deslocamento = 0
        while True:
            pastas, arquivos, erro = files_mod.entries(atual)
            if erro:
                self.sink.line(erro, style="yellow")
                return None
            itens: list[tuple[str, str]] = [
                (t("menu.enter_folder", nome=nome), os.path.join(atual, nome))
                for nome in pastas
            ]
            chave_item = "menu.attach" if para_anexar else "menu.view"
            itens += [(t(chave_item, nome=nome), os.path.join(atual, nome))
                      for nome in arquivos]
            opcoes: list[str] = [t("menu.cancel")]
            alvos: list[str | None] = [None]
            pai = os.path.dirname(atual.rstrip(os.sep))
            if pai and pai != atual:
                opcoes.append(t("menu.up"))
                alvos.append(pai)
            fatia = itens[deslocamento:deslocamento + self.MENU_MAX]
            for rotulo, caminho in fatia:
                opcoes.append(rotulo)
                alvos.append(caminho)
            restantes = len(itens) - (deslocamento + len(fatia))
            if restantes > 0:
                opcoes.append(t("menu.more", n=restantes))
                alvos.append("__proxima__")
            if deslocamento > 0:
                opcoes.append(t("menu.back_start"))
                alvos.append("__inicio__")
            escolha = self.sink.ask_choice(
                t("menu.title_attach") if para_anexar else t("menu.title_open"),
                t("menu.label", atual=atual),
                opcoes,
            )
            if escolha not in opcoes:
                return None      # quem chamou avisa (uma vez so) que nada foi escolhido
            alvo = alvos[opcoes.index(escolha)]
            if alvo == "__proxima__":
                deslocamento += self.MENU_MAX
                continue
            if alvo == "__inicio__":
                deslocamento = 0
                continue
            if alvo is None:
                return None      # quem chamou avisa (uma vez so) que nada foi escolhido
            if os.path.isdir(alvo):
                self.sink.line(t("menu.entering", alvo=alvo), style="dim")
                atual = alvo
                deslocamento = 0
                continue
            return alvo

    # ----- turno -----------------------------------------------------------------
    # ------------------------------------------------------------------
    # Ditado (acessibilidade): o comando /ditar e a tecla F2/espaco chamam AQUI
    # ------------------------------------------------------------------
    def ditar(self, forcar_baixar: bool = False) -> str:
        """Escuta o microfone e poe o texto na linha. Devolve 'continue'.

        Chamado pelo `/ditar` e, na tela fixa, pela tecla F2 (ou espaco com a
        linha vazia) - quem nao enxerga nao pode depender de digitar comando.
        O reconhecedor segue o idioma da TELA (/lingua).
        """
        from . import ditar

        idioma_d = i18n.get_lang()
        nome_idioma = i18n.LANG_NAMES.get(idioma_d, idioma_d)
        if not ditar.tem_motor():
            self.sink.line(t("cmd.ditar.sem_motor"), style="yellow")
            return "continue"
        if not ditar.tem_modelo(idioma_d):
            quer = bool(forcar_baixar)
            opcoes_d = [t("common.approve_once"), t("common.cancel")]
            if not quer and hasattr(self.sink, "ask_choice"):
                escolha_d = self.sink.ask_choice(
                    t("cmd.ditar.title"),
                    t("cmd.ditar.baixar_ask", idioma=nome_idioma,
                      mb=ditar.tamanho_mb(idioma_d)),
                    opcoes_d)
                quer = escolha_d == opcoes_d[0]
            if not quer:
                self.sink.line(t("cmd.ditar.baixar_hint", idioma=nome_idioma,
                                 cmd=i18n.cmd("dictate")), style="dim")
                return "continue"
            ultimo = {"pct": -10}

            def _progresso(pct: int) -> None:
                # uma linha a cada 20%: barulho na tela nao ajuda ninguem
                if pct - ultimo["pct"] >= 20:
                    ultimo["pct"] = pct
                    self.sink.line(t("cmd.ditar.baixando", idioma=nome_idioma,
                                     pct=pct), style="dim")

            baixou_d, detalhe_d = ditar.baixar_modelo(idioma_d, ao_progresso=_progresso)
            if not baixou_d:
                motivo_d = ("sem internet" if detalhe_d == "sem_conexao"
                            else "o arquivo veio com problema")
                self.sink.line(t("cmd.ditar.baixou_falhou", motivo=motivo_d,
                                 cmd=i18n.cmd("dictate")), style="yellow")
                return "continue"
            _quantos_d, bytes_d = limpeza.varrer(ditar.modelo_dir(idioma_d))
            self.sink.line(t("cmd.ditar.baixou", idioma=nome_idioma,
                             tam=limpeza.tamanho_legivel(bytes_d)), style="cyan")
        voz.parar()          # a voz do TEO nao pode cair no microfone
        self.sink.line(t("cmd.ditar.ouvindo"), style="cyan")
        bipar = getattr(self.sink, "bipar", None)
        if bipar is not None:
            bipar()          # bip = "pode falar" (quem nao ve a tela precisa ouvir)
        # CTRL+C/ESC durante a escuta para a gravacao na hora (o mesmo botao que
        # a pessoa ja usa para parar o modelo).
        evento_d = getattr(self.agent, "stop_event", None)
        if evento_d is not None:
            evento_d.clear()
        falado = ditar.escutar(idioma_d, parar=evento_d.is_set if evento_d else None)
        if bipar is not None:
            bipar()          # bip = "parei de ouvir"
        if evento_d is not None and evento_d.is_set():
            # A pessoa mandou parar (ESC/CTRL+C): nao e "nao entendi", e "parei".
            self.sink.line(t("cmd.ditar.parado"), style="dim")
            return "continue"
        if not falado.strip():
            self.sink.line(t("cmd.ditar.vazio", cmd=i18n.cmd("dictate")),
                           style="yellow")
            return "continue"
        self.sink.line(t("cmd.ditar.entendi", texto=falado), style="cyan")
        preencher = getattr(self.sink, "preencher", None)
        if preencher is not None:
            # Tela fixa/modo classico: o texto entra na linha para conferir.
            preencher(falado)
            self.sink.line(t("cmd.ditar.revisar"), style="dim")
        else:
            self.sink.line(t("cmd.ditar.revisar_simples"), style="dim")
        return "continue"

    def _cmd_conversa(self, what: str, rest: str):
        """Ramos de comando deste grupo - mesmo codigo de antes,
        movido sem mudar comportamento (Fatia 2 do item 3)."""
        if what == "exit":

            voz.parar()        # sair cala a voz antes de fechar a tela
            return "exit"

        elif what == "screen":

            # No terminal esta linha nem chega aqui: cli e tela fixa
            # interceptam /tela antes do nucleo. Quem cai neste ramo ja
            # esta NA tela do navegador e pediu para abri-la de novo -
            # responder o caminho de volta e melhor que "nao entendi".
            self.sink.line(t("cmd.screen.here"), style="cyan")

        elif what == "help":

            self.sink.border()   # abre a lista
            for seg_line in help_lines():
                self.sink.parts(seg_line)
            self.sink.border()   # fecha a lista

        elif what == "new":

            guardada = self.agent.new_session()
            self.pending_attach = None
            self.pending_image = None
            self.sink.line(t("cmd.new.done"), style="dim")
            if guardada is not None:
                # /nova nao apaga mais: a conversa anterior entra na lista.
                self.sink.line(t("cmd.new.saved", listar=i18n.cmd("sessions"),
                                 abrir=i18n.cmd("open")), style="dim")
            self.print_ctx()   # rodape tem que mostrar a leitura nova na hora, nao a velha

        elif what == "sessions":

            # Lista as conversas guardadas (mais recente primeiro). O numero de
            # cada uma e' o que o /abrir aceita; a data evita abrir a errada.
            guardadas = self.agent.sessoes_guardadas()
            self.sink.border()
            if not guardadas:
                self.sink.line(t("cmd.sessions.none", cmd=i18n.cmd("new")),
                               style="dim")
            else:
                self.sink.line(t("cmd.sessions.title"), style="bold")
                for item in guardadas:
                    self.sink.line(t("cmd.sessions.line", n=item["n"],
                                     data=item["data"], titulo=item["titulo"],
                                     msgs=item["msgs"]))
                self.sink.line(t("cmd.sessions.hint", cmd=i18n.cmd("open")),
                               style="dim")
            self.sink.border()

        elif what == "open":

            self._abrir_sessao(rest)


    def _cmd_memoria_e_arquivos(self, what: str, rest: str):
        """Ramos de comando deste grupo - mesmo codigo de antes,
        movido sem mudar comportamento (Fatia 2 do item 3)."""
        if what == "mem" and rest:

            from .tools import memory

            self.sink.line(memory.add(rest, target="user"))

        elif what == "check":

            # Conferidor de formato (item 8): sem argumento, cada /conferir inverte
            # (mesma logica de /voz e /aviso - quem usa TEO digita pouco).
            alvo_c = rest.lower()
            if alvo_c in ("liga", "ligar", "on", "enable", "activar", "activa",
                          "sim", "yes", "si"):
                novo_c = True
            elif alvo_c in ("desliga", "desligar", "off", "parar", "disable",
                            "desactivar", "desactiva", "apagar", "nao", "no"):
                novo_c = False
            elif not rest:
                novo_c = not bool(self.cfg.get("format_checker", True))
            else:
                self.sink.line(t("check.ja",
                                 estado=t("check.desligado")), style="yellow")
                return "continue"
            self.cfg["format_checker"] = novo_c
            save_config(self.cfg)
            self.sink.line(t("check.on" if novo_c else "check.off"), style="cyan")

        elif what == "find":

            self._buscar_na_conversa(rest)

        elif what == "export":

            self._exportar_conversa(rest)

        elif what == "error":

            self._mostrar_ultimo_erro()

        elif what == "reserve":

            # Provedor de reserva: nome de um perfil salvo (config["profiles"]).
            # Sem argumento mostra a lista e o atual; com numero/nome define;
            # "off" desliga. A troca automatica mora no Agent (uma vez por turno).
            from .config import list_profiles as lp

            nomes_r = lp(self.cfg)
            if not rest:
                if not nomes_r:
                    self.sink.line(t("cmd.reserva.empty",
                                     cmd_provedor=i18n.cmd("provider")),
                                   style="yellow")
                    return "continue"
                self._list_profiles()
                atuais = [n for n in (self.cfg.get("fallback_profiles") or [])
                          if n in nomes_r]
                estado_r = ", ".join(atuais) if atuais else t("onoff.off")
                self.sink.line(t("cmd.reserva.show", atual=estado_r,
                                 cmd=i18n.cmd("reserve")), style="cyan")
            elif rest.lower() in ("off", "desliga", "desligar", "nao", "no",
                                  "none", "apagar"):
                self.cfg["fallback_profiles"] = []
                save_config(self.cfg)
                self.sink.line(t("cmd.reserva.off"), style="cyan")
            else:
                alvo_r = rest
                if rest.isdigit() and 1 <= int(rest) <= len(nomes_r):
                    alvo_r = nomes_r[int(rest) - 1]
                if alvo_r not in nomes_r:
                    self.sink.line(t("cmd.reserva.bad", cmd=i18n.cmd("reserve")),
                                   style="yellow")
                    return "continue"
                self.cfg["fallback_profiles"] = [alvo_r]
                save_config(self.cfg)
                self.sink.line(t("cmd.reserva.set", perfil=alvo_r), style="cyan")

        elif what == "handoff":

            self._passar_adiante(rest)

        elif what == "clean":

            # Rascunhos do TEO: scripts do run_python, textos da voz, temporarios
            # dos comandos. Nada de conversa/memoria/skills mora aqui.
            # `/limpar 5GB` NAO apaga: muda a partir de que tamanho a abertura
            # avisa (o mesmo aviso do tamanho cheio). Sao dois usos distintos de
            # proposito - apagar continua sendo o comando sozinho.
            alvo_gb = limpeza.gb_de_texto(rest) if rest else None
            if alvo_gb is not None:
                self.cfg["scratch_aviso_gb"] = alvo_gb
                save_config(self.cfg)
                self.sink.line(t("cmd.clean.set", gb=limpeza.gb_legivel(alvo_gb),
                                 cmd=i18n.cmd("clean")), style="cyan")
                quantos, tamanho = limpeza.varrer()
                if quantos and tamanho >= int(alvo_gb * limpeza.GB):
                    # Ja passou do numero novo: mostra agora, sem esperar a proxima
                    # abertura (a pessoa acabou de pedir esse tamanho).
                    self.sink.line(t("cmd.scratch.aviso",
                                     size=limpeza.tamanho_legivel(tamanho),
                                     gb=limpeza.gb_legivel(alvo_gb),
                                     cmd=i18n.cmd("clean")), style="yellow")
                return "continue"
            quantos, tamanho = limpeza.varrer()
            if not quantos:
                self.sink.line(t("cmd.clean.empty"), style="dim")
                return "continue"
            tam_txt = limpeza.tamanho_legivel(tamanho)
            apagar = str(rest).strip().lower() in ("sim", "yes", "si", "s", "sì")
            if rest and not apagar:
                self.sink.line(t("cmd.clean.bad", cmd=i18n.cmd("clean")),
                               style="yellow")
                return "continue"
            if not apagar:
                if hasattr(self.sink, "ask_choice"):
                    escolha = self.sink.ask_choice(
                        t("cmd.clean.title"),
                        t("cmd.clean.ask", n=quantos, size=tam_txt),
                        [t("cmd.clean.yes"), t("cmd.clean.no")],
                    )
                    apagar = escolha == t("cmd.clean.yes")
                else:
                    # Sem menu: nunca apagar sozinho. Ensina o jeito certo.
                    self.sink.line(t("cmd.clean.ask", n=quantos, size=tam_txt))
                    self.sink.line(t("cmd.clean.confirm_hint",
                                     cmd=i18n.cmd("clean")), style="dim")
                    return "continue"
            if not apagar:
                self.sink.line(t("cmd.clean.cancel"), style="dim")
                return "continue"
            apagados, liberado = limpeza.limpar()
            self.sink.line(t("cmd.clean.ok", n=apagados,
                             size=limpeza.tamanho_legivel(liberado),
                             nota=t("cmd.clean.nota")), style="cyan")

        elif what == "background":

            alvo_f = tela.nome_do_texto(rest) if rest else None
            if rest and not alvo_f:
                self.sink.line(t("cmd.fundo.bad", cmd=i18n.cmd("background")),
                               style="yellow")
                return "continue"
            if not rest:
                opcoes_f = [t("cor." + nome) for nome in tela.NOMES]
                if hasattr(self.sink, "ask_choice"):
                    escolha_f = self.sink.ask_choice(
                        t("cmd.fundo.title"),
                        t("cmd.fundo.ask", first=opcoes_f[0]), opcoes_f)
                    if escolha_f in opcoes_f:
                        alvo_f = tela.NOMES[opcoes_f.index(escolha_f)]
                if not alvo_f:
                    # Sem menu: mostra o atual e as opcoes numa linha so.
                    self.sink.line(t("cmd.fundo.list",
                                     atual=t("cor." + tela.cor(self.cfg)),
                                     cores=", ".join(t("cor." + n) for n in tela.NOMES),
                                     cmd=i18n.cmd("background")))
                    return "continue"
            if not alvo_f:
                return "continue"
            self.cfg["cor_fundo"] = alvo_f
            save_config(self.cfg)
            aplicar = getattr(self.sink, "aplicar_tema", None)
            if aplicar:
                aplicar()          # pinta a tela AGORA, sem precisar reabrir
            if alvo_f == "padrao":
                self.sink.line(t("cmd.fundo.off"), style="cyan")
            else:
                self.sink.line(t("cmd.fundo.now", cor=t("cor." + alvo_f),
                                 cmd=i18n.cmd("background")), style="cyan")


    def _cmd_ajustes(self, what: str, rest: str):
        """Ramos de comando deste grupo - mesmo codigo de antes,
        movido sem mudar comportamento (Fatia 2 do item 3)."""
        if what == "zoom":

            # Tamanho da TELA DO NAVEGADOR (a do terminal e /fonte). Vale para
            # notebook pequeno: a 100% o rodape fica cortado e some a dica.
            zooms = (75, 90, 100, 110, 125)
            bruto = self.cfg.get("zoom_web", "auto")
            atual = int(bruto) if str(bruto).isdigit() else "auto"
            pedaco = rest.strip().replace("%", "").lower()
            if not pedaco:
                if atual == "auto":
                    self.sink.line(t("cmd.zoom.list_auto", cmd=i18n.cmd("zoom")),
                                   style="cyan")
                else:
                    self.sink.line(t("cmd.zoom.list", atual=atual,
                                     cmd=i18n.cmd("zoom")), style="cyan")
                if not getattr(self.sink, "tela_navegador", False):
                    self.sink.line(t("cmd.zoom.terminal", cmd=i18n.cmd("zoom"),
                                     fonte=i18n.cmd("font")), style="dim")
            elif pedaco in ("auto", "automatico", "automatic"):
                self.cfg["zoom_web"] = "auto"
                save_config(self.cfg)
                self.sink.line(t("cmd.zoom.auto_now"), style="cyan")
            elif pedaco.isdigit() and int(pedaco) in zooms:
                novo = int(pedaco)
                self.cfg["zoom_web"] = novo
                save_config(self.cfg)
                self.sink.line(t("cmd.zoom.now", atual=novo), style="cyan")
            else:
                self.sink.line(t("cmd.zoom.bad", cmd=i18n.cmd("zoom")),
                               style="yellow")

        elif what == "site":

            # Navegador proprio do TEO para site com login. Quem entra no site e
            # a PESSOA (na janela que este comando abre); o TEO so le depois.
            from .tools import pagina as pagina_mod

            pedaco = rest.strip()
            pedaco_l = pedaco.lower()
            cmd_site = i18n.cmd("site")
            if pedaco_l in ("esquecer", "limpar", "apagar", "forget"):
                total = pagina_mod.esquecer_logins()
                self.sink.line(t("cmd.site.esquecer_ok", n=total) if total
                               else t("cmd.site.nada"),
                               style="cyan" if total else "dim")
            elif pedaco_l in ("fechar", "close", "cerrar"):
                # Fecha a janela do TEO (o login vivo some junto, de proposito).
                if pagina_mod.fechar_janela():
                    self.sink.line(t("cmd.site.fechar_ok"), style="cyan")
                else:
                    self.sink.line(t("cmd.site.fechar_nada"), style="dim")
            elif pedaco_l.startswith(("abrir", "open")):
                alvo_site = pedaco.split(maxsplit=1)[1].strip() if " " in pedaco else ""
                if not alvo_site.startswith(("http://", "https://")):
                    self.sink.line(t("cmd.site.uso", cmd=cmd_site), style="yellow")
                else:
                    ok_abrir, detalhe = pagina_mod.abrir_janela(alvo_site)
                    if ok_abrir:
                        self.sink.line(t("cmd.site.abrir", url=alvo_site), style="cyan")
                        if detalhe.startswith("safari"):
                            self.sink.line(t("cmd.site.safari"), style="yellow")
                    else:
                        self.sink.line(t("cmd.site.abrir_falhou", erro=detalhe),
                                       style="yellow")
            elif not pedaco:
                casa = pagina_mod.BGH_HOME / "navegador"
                total = (sum(1 for item in casa.rglob("*") if item.is_file())
                         if casa.exists() else 0)
                atual = pagina_mod.janela_aberta()
                if atual:
                    porta, _estado = atual
                    abas = pagina_mod.cdp.abas(porta)
                    lista = ", ".join(str(a.get("url") or "?") for a in abas[:3]) or "-"
                    self.sink.line(t("cmd.site.status_janela", n=len(abas),
                                     urls=lista, cmd=cmd_site), style="cyan")
                elif total:
                    self.sink.line(t("cmd.site.status", n=total, cmd=cmd_site),
                                   style="cyan")
                else:
                    self.sink.line(t("cmd.site.status_vazio", cmd=cmd_site),
                                   style="dim")
            else:
                self.sink.line(t("cmd.site.uso", cmd=cmd_site), style="yellow")

        elif what == "model":

            if not rest:
                self._list_models()   # sozinho lista; nome ou numero trocam
            else:
                alvo2 = rest
                if rest.isdigit() and self.model_list:
                    idx = int(rest) - 1
                    if 0 <= idx < len(self.model_list):
                        alvo2 = self.model_list[idx]
                    else:
                        self.sink.line(t("cmd.model.off_list",
                                         model=i18n.cmd("model")))
                        return "continue"
                self.cfg["model"] = alvo2
                save_config(self.cfg)
                # Perfil salvo anda junto: sem isso, trocar de provedor depois
                # devolvia o modelo antigo sem avisar.
                sync_profile(self.cfg)
                self.sink.line(t("cmd.model.now", model=alvo2), style="cyan")
                # Antes do menu de pensamento: a linha de cima da tela ja pode
                # mostrar o modelo novo enquanto a pessoa escolhe.
                self._avisar_modelo()
                self._ask_thinking_level()
                self._refresh_server_context(troca=True, render=True)

        elif what == "provider":

            if not rest:
                self._list_profiles()   # sozinho lista
            else:
                from .config import list_profiles as lp, set_active_profile

                names = lp(self.cfg)
                alvo3 = rest
                if rest.isdigit() and 1 <= int(rest) <= len(names):
                    alvo3 = names[int(rest) - 1]
                if set_active_profile(self.cfg, alvo3):
                    self.llm = LLM(self.cfg)
                    self.agent.llm = self.llm
                    prof = self.cfg["profiles"][alvo3]
                    self.sink.line(t("cmd.provider.now", name=alvo3,
                                     model=prof["model"],
                                     base_url=prof["base_url"]), style="cyan")
                    self._avisar_modelo()
                    self._ask_thinking_level()
                    self._refresh_server_context(troca=True, render=True)
                else:
                    self.sink.line(t("cmd.provider.not_found",
                                     provider=i18n.cmd("provider")))

        elif what == "thinking":

            levels = ("auto", "off", "minimum", "low", "medium", "high",
                      "xhigh", "max", "ultra")
            alvo_t = rest.lower()
            if alvo_t in ("liga", "ligar", "on", "enable", "show", "mostrar",
                          "activar", "activa", "encender"):
                # Controla a TELA: mostra o bloco cinza. O que vai ao servidor nao muda.
                self.cfg["show_thinking"] = True
                save_config(self.cfg)
                self.sink.line(t("cmd.thinking.on"), style="cyan")
            elif alvo_t in ("desliga", "desligar", "parar", "hide", "esconder",
                            "ocultar", "disable", "desactivar", "desactiva",
                            "apagar"):
                # Controla a TELA: esconde o bloco cinza. O modelo segue pensando
                # (em provedores hospedados quem decide pensar e o provedor).
                self.cfg["show_thinking"] = False
                save_config(self.cfg)
                self.sink.line(t("cmd.thinking.off"), style="cyan")
            elif alvo_t in levels:
                self.cfg["thinking"] = alvo_t
                save_config(self.cfg)
                self.llm.cfg["thinking"] = alvo_t
                self.sink.line(t("cmd.thinking.level", level=alvo_t), style="cyan")
            elif not rest:
                # (nome diferente de "tela": bgh/tela.py e o modulo de cores/fonte)
                estado_tela = (t("onoff.on") if self.cfg.get("show_thinking", True)
                        else t("onoff.off"))
                self.sink.line(t("cmd.thinking.status", onoff=estado_tela,
                                 level=self.cfg.get("thinking", "auto"),
                                 cmd=i18n.cmd("thinking")))
            else:
                self.sink.line(t("cmd.thinking.bad", cmd=i18n.cmd("thinking")))

        elif what == "stage":

            alvo_p = rest.lower()
            if alvo_p in ("liga", "ligar", "on", "enable", "show", "mostrar",
                          "activar", "activa", "encender"):
                self.cfg["palco"] = True
                save_config(self.cfg)
                self.sink.line(t("cmd.stage.on"), style="cyan")
            elif alvo_p in ("desliga", "desligar", "parar", "off", "hide",
                            "esconder", "ocultar", "disable", "desactivar",
                            "desactiva", "apagar"):
                self.cfg["palco"] = False
                save_config(self.cfg)
                self.sink.line(t("cmd.stage.off"), style="cyan")
            elif not rest:
                estado = (t("onoff.on") if self.cfg.get("palco", True)
                          else t("onoff.off"))
                self.sink.line(t("cmd.stage.status", onoff=estado,
                                 cmd=i18n.cmd("stage")))
            else:
                self.sink.line(t("cmd.stage.bad", cmd=i18n.cmd("stage")),
                               style="yellow")

        elif what == "ctx":

            if rest:
                novo = parse_budget(rest)
                if novo is None:
                    # Silenciar argumento era lido como bug na maquina do cliente.
                    self.sink.line(t("cmd.ctx.bad", ctx=i18n.cmd("ctx")),
                                   style="yellow")
                else:
                    self.cfg["context_budget_chars"] = novo
                    for dono in (self.agent, self.llm):
                        if (getattr(dono, "cfg", None) is not None
                                and dono.cfg is not self.cfg):
                            dono.cfg["context_budget_chars"] = novo
                    save_config(self.cfg)
                    self.sink.line(t("cmd.ctx.set", n=novo), style="cyan")
            self.print_ctx()

        elif what == "teto":

            # Quantos passos o TEO pode dar antes de chamar a pessoa para continuar.
            # Sem argumento mostra o valor; 0 = sem limite.
            if not rest:
                self.sink.line(
                    t("cmd.teto.show",
                      teto=int(self.cfg.get("max_tool_rounds_teto", 120)),
                      cmd=i18n.cmd("teto")), style="cyan")
            else:
                novo_t = parse_teto(rest)
                if novo_t is None:
                    self.sink.line(t("cmd.teto.bad", cmd=i18n.cmd("teto")),
                                   style="yellow")
                else:
                    etapa = max(1, int(self.cfg.get("max_tool_rounds", 20)))
                    if novo_t and novo_t < etapa:
                        # Teto abaixo da etapa nao valeria na pratica: a etapa desce
                        # junto (a pessoa nao precisa saber que existem duas contas).
                        etapa = novo_t
                    self.cfg["max_tool_rounds"] = etapa
                    self.cfg["max_tool_rounds_teto"] = novo_t
                    for dono in (self.agent, self.llm):
                        dono_cfg = getattr(dono, "cfg", None)
                        if dono_cfg is not None and dono_cfg is not self.cfg:
                            dono_cfg["max_tool_rounds"] = etapa
                            dono_cfg["max_tool_rounds_teto"] = novo_t
                    save_config(self.cfg)
                    if novo_t == 0:
                        self.sink.line(t("cmd.teto.no_wall"), style="cyan")
                    else:
                        self.sink.line(t("cmd.teto.set", teto=novo_t),
                                       style="cyan")

        elif what == "temperature":

            # O quanto o modelo pode variar (0 = sempre igual; padrao 0.3).
            # Sem argumento mostra o valor; "padrao" desfaz sem lembrar o numero.
            if not rest:
                self.sink.line(
                    t("cmd.temperature.show",
                      temp=float(self.cfg.get("temperature", DEFAULT_TEMPERATURE)),
                      cmd=i18n.cmd("temperature")), style="cyan")
            else:
                nova_temp = parse_temperatura(rest)
                if nova_temp is None:
                    self.sink.line(t("cmd.temperature.bad",
                                     cmd=i18n.cmd("temperature")), style="yellow")
                else:
                    self.cfg["temperature"] = nova_temp
                    save_config(self.cfg)
                    dono_cfg = getattr(self.llm, "cfg", None)
                    if isinstance(dono_cfg, dict):
                        dono_cfg["temperature"] = nova_temp
                    self.sink.line(t("cmd.temperature.set", temp=nova_temp),
                                   style="cyan")

        elif what == "lang":

            if rest:
                codigo = i18n.lang_from_answer(rest)
                if codigo is None:
                    self.sink.line(t("lang.bad"))
                else:
                    self._set_lang(codigo)
            else:
                opcoes = i18n.lang_options()
                escolha = self.sink.ask_choice(
                    t("lang.title"),
                    t("lang.ask", first=opcoes[0]),
                    opcoes,
                )
                if escolha in opcoes:
                    self._set_lang(i18n.LANGS[opcoes.index(escolha)])

        elif what == "voice":

            # Acessibilidade: le a resposta em voz alta com a voz do SISTEMA.
            # Sem argumento, cada /voz inverte o estado (mais facil de lembrar).
            alvo_v = rest.lower()
            if alvo_v in ("liga", "ligar", "on", "enable", "activar", "activa",
                          "encender", "sim", "yes", "si"):
                novo_v = True
            elif alvo_v in ("desliga", "desligar", "off", "parar", "disable",
                            "desactivar", "desactiva", "apagar", "nao", "no"):
                novo_v = False
            elif not rest:
                novo_v = not bool(self.cfg.get("voz", False))
            else:
                self.sink.line(t("cmd.voz.bad", cmd=i18n.cmd("voice")),
                               style="yellow")
                return "continue"
            if novo_v and not voz.disponivel():
                # Nao ha como falar nesta maquina: avisa e NAO liga. Ligar sem voz
                # deixaria a barra dizendo "voz ligada" com a tela muda.
                self.cfg["voz"] = False
                save_config(self.cfg)
                self.sink.line(t("cmd.voz.no_backend"), style="yellow")
                return "continue"
            self.cfg["voz"] = novo_v
            save_config(self.cfg)
            if not novo_v:
                voz.parar()
                self.sink.line(t("cmd.voz.off"), style="cyan")
            else:
                self.sink.line(t("cmd.voz.on", voz=voz.nome_do_backend(),
                                 cmd=i18n.cmd("voice")), style="cyan")
                voz.falar(t("cmd.voz.hello"))

        elif what == "notify":

            # Acessibilidade: som + notificacao do sistema quando o TEO para e
            # espera a pessoa (licenca) ou termina um turno demorado. Sem
            # argumento, cada /aviso inverte o estado (igual ao /voz).
            alvo_n = rest.lower()
            if alvo_n in ("liga", "ligar", "on", "enable", "activar", "activa",
                          "encender", "sim", "yes", "si"):
                novo_n = True
            elif alvo_n in ("desliga", "desligar", "off", "parar", "disable",
                            "desactivar", "desactiva", "apagar", "nao", "no"):
                novo_n = False
            elif not rest:
                novo_n = not bool(self.cfg.get("notify", True))
            else:
                self.sink.line(t("cmd.aviso.bad", cmd=i18n.cmd("notify")),
                               style="yellow")
                return "continue"
            self.cfg["notify"] = novo_n
            save_config(self.cfg)
            self.sink.line(t("cmd.aviso.on" if novo_n else "cmd.aviso.off"),
                           style="cyan")

        elif what == "simple":

            # Tela para crianca/idoso: sem trilha do pedido e sem nome da
            # ferramenta. Sem argumento, cada /simples inverte (igual /voz).
            alvo_s = rest.lower()
            if alvo_s in ("liga", "ligar", "on", "enable", "activar", "activa",
                          "encender", "sim", "yes", "si"):
                novo_s = True
            elif alvo_s in ("desliga", "desligar", "off", "parar", "disable",
                            "desactivar", "desactiva", "apagar", "nao", "no"):
                novo_s = False
            elif not rest:
                novo_s = not bool(self.cfg.get("tela_simples", False))
            else:
                self.sink.line(t("cmd.simples.bad", cmd=i18n.cmd("simple")),
                               style="yellow")
                return "continue"
            self.cfg["tela_simples"] = novo_s
            save_config(self.cfg)
            marcar = getattr(self.sink, "aplicar_simples", None)
            if callable(marcar):
                marcar(novo_s)   # a tela troca na hora, sem reiniciar
            self.sink.line(t("cmd.simples.on" if novo_s else "cmd.simples.off"),
                           style="cyan")

        elif what == "font":

            novo_n = tela.nivel_do_texto(rest) if rest else None
            if rest and novo_n is None:
                self.sink.line(t("cmd.fonte.bad", cmd=i18n.cmd("font")),
                               style="yellow")
                return "continue"
            if not rest:
                opcoes_n = [t("fonte." + tela.NIVEIS[n]) for n in sorted(tela.NIVEIS)]
                if hasattr(self.sink, "ask_choice"):
                    escolha_n = self.sink.ask_choice(
                        t("cmd.fonte.title"),
                        t("cmd.fonte.ask", first=opcoes_n[0]), opcoes_n)
                    if escolha_n in opcoes_n:
                        novo_n = sorted(tela.NIVEIS)[opcoes_n.index(escolha_n)]
                if novo_n is None:
                    self.sink.line(t("cmd.fonte.list",
                                     atual=t("fonte." + tela.NIVEIS[tela.nivel(self.cfg)]),
                                     niveis=", ".join(
                                         f"{n} {t('fonte.' + tela.NIVEIS[n])}"
                                         for n in sorted(tela.NIVEIS)),
                                     cmd=i18n.cmd("font")))
                    return "continue"
            if novo_n is None:
                return "continue"
            self.cfg["fonte"] = novo_n
            save_config(self.cfg)
            nome_n = t("fonte." + tela.NIVEIS[novo_n])
            if os.name == "nt":
                # Windows: a altura da letra muda de verdade, na hora.
                if tela.fonte_windows(novo_n):
                    self.sink.line(t("cmd.fonte.now_win", nivel=nome_n), style="cyan")
                else:
                    self.sink.line(t("cmd.fonte.teclas",
                                     teclas=tela.teclas_do_terminal("")), style="yellow")
            elif tela.reabrir(novo_n):
                # Linux/macOS: janela nova do terminal com zoom; esta fecha em seguida.
                self.sink.line(t("cmd.fonte.now_linux", nivel=nome_n), style="cyan")
                return "exit"
            else:
                self.sink.line(t("cmd.fonte.teclas",
                                 teclas=tela.teclas_do_terminal(tela.terminal_atual())),
                               style="yellow")

        elif what == "dictate":

            return self.ditar(forcar_baixar=str(rest).strip().lower()
                              in ("baixar", "download", "bajar"))



    # ----- rotinas marcadas (/schedule): o pedido da pessoa + o relogio do SO --
    def _agenda_menu(self, rest: str) -> None:
        """Menu numerado do /schedule: criar, listar ou apagar uma rotina.

        A pessoa escolhe por NUMERO em cada passo (o publico do TEO digita pouco).
        Quem dispara no horario e o sistema operacional (bgh/schedule/instalar.py);
        aqui o TEO so escreve a vontade da pessoa na agenda e instala o timer.
        """
        from .schedule import agenda as agenda_mod
        from .schedule import instalar as instalar_mod

        cmd_ag = i18n.cmd("schedule")
        pedido_bruto = (rest or "").strip()
        escolha = None
        if hasattr(self.sink, "ask_choice"):
            escolha = self.sink.ask_choice(
                t("cmd.agenda.title"),
                t("cmd.agenda.ask"),
                [t("cmd.agenda.op.criar"), t("cmd.agenda.op.listar"),
                 t("cmd.agenda.op.apagar")],
            )
        opcoes = [t("cmd.agenda.op.criar"), t("cmd.agenda.op.listar"),
                  t("cmd.agenda.op.apagar")]
        if escolha not in opcoes:
            self.sink.line(t("cmd.agenda.cancelar"), style="dim")
            return

        if escolha == t("cmd.agenda.op.listar"):
            linhas = agenda_mod.linhas_descritivas()
            if not linhas:
                self.sink.line(t("cmd.agenda.vazia"), style="dim")
            else:
                self.sink.line("\n".join("- " + ln for ln in linhas), style="cyan")
            return

        rotinas = agenda_mod.listar()
        if escolha == t("cmd.agenda.op.apagar"):
            if not rotinas:
                self.sink.line(t("cmd.agenda.vazia"), style="dim")
                return
            alvo = None
            if hasattr(self.sink, "ask_choice"):
                alvo = self.sink.ask_choice(
                    t("cmd.agenda.title"), t("cmd.agenda.apagar_ask"),
                    agenda_mod.linhas_descritivas(rotinas))
            if alvo not in agenda_mod.linhas_descritivas(rotinas):
                self.sink.line(t("cmd.agenda.nao_achada"), style="yellow")
                return
            rotina = next(r for r in rotinas
                          if agenda_mod.linha_de(r) == alvo)
            if not agenda_mod.remove(rotina["id"]):
                self.sink.line(t("cmd.agenda.nao_achada"), style="yellow")
                return
            ok_del, msg_del = instalar_mod.derrubar(rotina)
            self.sink.line(t("cmd.agenda.apagada", pedido=rotina["pedido"],
                             detalhe=msg_del),
                           style="cyan" if ok_del else "yellow")
            return

        # criar: pergunta o pedido LITERAL, depois o horario pelo numero do menu
        if not hasattr(self.sink, "ask_line"):
            self.sink.line(t("cmd.agenda.uso", cmd=cmd_ag), style="yellow")
            return
        pedido = str(self.sink.ask_line(t("cmd.agenda.q.pedido")) or "").strip()
        if not pedido:
            self.sink.line(t("cmd.agenda.sem_pedido"), style="yellow")
            return
        # Frequencia com a LISTA impressa antes de perguntar (1 a 10): a pessoa
        # nunca precisa saber de cor os intervalos. Deliberadamente NAO e o menu
        # numerado de ask_choice: la o ENTER sozinho escolheria [1] = "1 minuto"
        # e criaria uma rotina de minuto em minuto por engano. Aqui ENTER vira aviso.
        opcoes_freq = i18n.intervalo_opcoes()
        self.sink.line(t("cmd.agenda.q.quando_titulo"), style="dim")
        for n_freq, rotulo in enumerate(opcoes_freq, start=1):
            self.sink.line(f"  [{n_freq}] {rotulo}", style="dim")
        intervalo = i18n.intervalo_from_answer(
            self.sink.ask_line(t("cmd.agenda.q.quando")))
        if intervalo is None:
            self.sink.line(t("cmd.agenda.ruim"), style="yellow")
            return
        hora = None
        if intervalo == "1x/dia":
            hora = str(self.sink.ask_line(t("cmd.agenda.q.hora")) or "").strip()
            if not agenda_mod.hora_valida(hora):
                self.sink.line(t("cmd.agenda.hora_ruim"), style="yellow")
                return
        rotina = agenda_mod.add(pedido, intervalo, hora=hora)
        if rotina is None:
            self.sink.line(t("cmd.agenda.ruim"), style="yellow")
            return
        ok_ins, msg_ins = instalar_mod.instalar(rotina)
        quando = agenda_mod.quando_legivel(rotina)
        if ok_ins:
            self.sink.line(t("cmd.agenda.criada", quando=quando,
                             pedido=rotina["pedido"], detalhe=msg_ins),
                           style="cyan")
        else:
            self.sink.line(t("cmd.agenda.instala_falha", erro=msg_ins),
                           style="yellow")


    # ----- Telegram (terceiro canal): configurar, ver, apagar ------------------
    def _telegram_menu(self, rest: str) -> None:
        """Menu numerado do /telegram nos tres idiomas.

        Configurar guiado em 3 perguntas (chave, chat do dono, autostart). Antes de
        gravar, a conexao e TESTADA: sem teste certo nada e apresentado como pronto.
        Quem manda pedido e licenca e o DONO do bot; a lista de chats e fechada.
        """
        from .telegram import bot as bot_mod
        from .telegram import config as tg_config
        from .telegram import servico as tg_servico

        cmd_tg = i18n.cmd("telegram")
        cfg_tg = tg_config.configurador(self.cfg)
        escolha = None
        if hasattr(self.sink, "ask_choice"):
            escolha = self.sink.ask_choice(
                t("cmd.telegram.title"), t("cmd.telegram.ask"),
                [t("cmd.telegram.op.configurar"), t("cmd.telegram.op.status"),
                 t("cmd.telegram.op.reiniciar"), t("cmd.telegram.op.apagar")])
        opcoes = [t("cmd.telegram.op.configurar"), t("cmd.telegram.op.status"),
                  t("cmd.telegram.op.reiniciar"), t("cmd.telegram.op.apagar")]
        if escolha not in opcoes:
            self.sink.line(t("cmd.telegram.cancelar"), style="dim")
            return

        if escolha == t("cmd.telegram.op.status"):
            estado = tg_config.resumo(cfg_tg)
            if not estado["ativo"]:
                self.sink.line(t("cmd.telegram.status_off", cmd=cmd_tg), style="dim")
                return
            self.sink.line(t("cmd.telegram.status_on", chave=estado["chave"],
                             dono=estado["dono"] or "-",
                             chats=", ".join(estado["chats"]) or "-",
                             servico=tg_servico.status_linux()
                             if tg_servico.so_atual() == "linux" else
                             ("instalado" if tg_servico.esta_ativo() else "desligado")),
                           style="cyan")
            return

        if escolha == t("cmd.telegram.op.reiniciar"):
            # Reiniciar SEM reinstalar: o gateway ja instalado pega o codigo novo.
            estado = tg_config.resumo(cfg_tg)
            if not estado["ativo"]:
                self.sink.line(t("cmd.telegram.reiniciar_off", cmd=cmd_tg), style="dim")
                return
            ok_re, msg_re = tg_servico.reiniciar()
            if not msg_re:
                # Sem tarefa/agente instalado: a frase certa e a de "nao esta
                # instalado", nao o erro cru do sistema operacional.
                self.sink.line(t("cmd.telegram.reiniciar_off", cmd=cmd_tg), style="dim")
                return
            self.sink.line(t("cmd.telegram.reiniciado" if ok_re else "cmd.telegram.falha_reinicio",
                             detalhe=msg_re), style="cyan" if ok_re else "yellow")
            return

        if escolha == t("cmd.telegram.op.apagar"):
            ok_del, msg_del = tg_servico.derrubar()
            self.cfg = tg_config.apagar(cfg_tg)
            self.sink.line(t("cmd.telegram.apagado", detalhe=msg_del),
                           style="cyan" if ok_del else "yellow")
            return

        # configurar: chave -> teste de conexao -> chat do dono -> autostart
        if not hasattr(self.sink, "ask_line"):
            self.sink.line(t("cmd.agenda.uso", cmd=cmd_tg), style="yellow")
            return
        token = str(self.sink.ask_line(t("cmd.telegram.q.token"), secret=True)
                    or "").strip()
        if not token:
            self.sink.line(t("cmd.telegram.cancelar"), style="dim")
            return
        self.sink.line(t("cmd.telegram.testando"), style="dim")
        nome_bot, erro_bot = bot_mod.testar_conexao(dict(cfg_tg,
                                                         telegram_bot_token=token))
        if erro_bot or not nome_bot:
            # Falhou: nada gravado, nada apresentado como pronto.
            self.sink.line(t("cmd.telegram.bot_ruim", erro=erro_bot or "bot nao encontrado"),
                           style="yellow")
            return
        self.sink.line(t("cmd.telegram.bot_ok", nome=nome_bot), style="cyan")
        # O numero do chat NINGUEM sabe de cor. Entao o caminho normal e: a pessoa
        # abre o bot no telefone, manda /start, e o TEO le quem falou. So pedimos o
        # numero quando a leitura nao encontrou ninguem (bot novo, sem /start ainda).
        if hasattr(self.sink, "ask_line"):
            self.sink.ask_line(t("cmd.telegram.q.start"), default=" ")
        chat_dono = ""
        vistos, erro_leitura = bot_mod.chats_recentes(dict(cfg_tg,
                                                           telegram_bot_token=token))
        if vistos:
            nomes = [v["chat_id"] + (" (" + v["nome"] + ")" if v["nome"] else "")
                     for v in vistos]
            self.sink.line(t("cmd.telegram.chat_encontrado",
                             lista=", ".join(nomes)), style="cyan")
            if len(vistos) == 1:
                chat_dono = vistos[0]["chat_id"]
            elif hasattr(self.sink, "ask_choice"):
                escolh = self.sink.ask_choice(t("cmd.telegram.title"),
                                              t("cmd.telegram.q.qual"), nomes)
                # O menu mostra "555 (Nei)", mas o que a API do Telegram aceita e
                # SO o numero. Guardamos o numero trueiro, nao o rotulo exibido.
                escolha_txt = str(escolh or "").strip()
                for indice, rotulo in enumerate(nomes):
                    if rotulo == escolha_txt and indice < len(vistos):
                        chat_dono = vistos[indice]["chat_id"]
                        break
                else:
                    digitos = "".join(c for c in escolha_txt if c.isdigit())
                    chat_dono = digitos
        else:
            # Nao achou ninguem: sempre explicamos o motivo antes de pedir o numero,
            # senao a pessoa recebe uma pergunta chata sem saber por que.
            self.sink.line(t("cmd.telegram.chat_bot_novo") if not erro_leitura
                           else t("cmd.telegram.chat_nao_achou", erro=erro_leitura),
                           style="yellow")
            # O numero do chat e o unico dado que a pessoa nao tem de cor: o guia
            # sai uma vez, com os bots que devolvem o id em texto.
            self.sink.line(t("cmd.telegram.guia_chat_id"), style="dim")
            chat_dono = str(self.sink.ask_line(t("cmd.telegram.q.chat")) or "").strip()
        if not chat_dono:
            # Sem dono o bot fica mudo: avisamos em vez de deixar fingir que funciona.
            cfg_salvo = tg_config.configurar(cfg_tg, token, "")
            self.cfg = cfg_salvo
            self.sink.line(t("cmd.telegram.sem_chat", cmd=cmd_tg), style="yellow")
            return
        ligar = None
        if hasattr(self.sink, "ask_choice"):
            ligar = self.sink.ask_choice(
                t("cmd.telegram.title"), t("cmd.telegram.q.autostart"),
                [t("cmd.telegram.sim"), t("cmd.telegram.nao")])
        cfg_salvo = tg_config.configurar(cfg_tg, token, chat_dono)
        self.cfg = cfg_salvo
        detalhe = t("cmd.telegram.nao")
        if ligar == t("cmd.telegram.sim"):
            ok_ins, msg_ins = tg_servico.instalar()
            detalhe = msg_ins if ok_ins else t("cmd.telegram.bot_ruim", erro=msg_ins)
        self.sink.line(t("cmd.telegram.configurado", nome=nome_bot,
                         dono=chat_dono, detalhe=detalhe), style="cyan")

    def _cmd_manutencao(self, what: str, rest: str):
        """Ramos de comando deste grupo - mesmo codigo de antes,
        movido sem mudar comportamento (Fatia 2 do item 3)."""
        if what == "skills":

            from .tools.skills import discover, index_lines

            lines = index_lines(discover())
            self.sink.line("\n".join(f"- {line}" for line in lines)
                           or t("cmd.skills.empty"))

        elif what == "schedule":

            self._agenda_menu(rest)

        elif what == "telegram":

            self._telegram_menu(rest)

        elif what == "about":

            # Quem fez, por que o nome e os agradecimentos (bloco fechado,
            # como a ajuda: abre e fecha com a regua '=').
            from . import __version__

            self.sink.border()
            self.sink.line(t("cmd.sobre.title"), style="an")
            self.sink.line("")
            self.sink.line(t("cmd.sobre.texto"))
            self.sink.line(t("cmd.sobre.agradece"))
            self.sink.line("")
            self.sink.line(t("cmd.sobre.rodape", version=__version__,
                             repo="github.com/cvillada/br_gateway_harness"),
                           style="dim")
            self.sink.border()

        elif what == "setup":

            return self._run_setup_wizard()

        elif what == "doctor":

            from .cli import doctor_report

            doctor_report(lambda texto: self.sink.line(str(texto)))

        elif what == "update":

            from . import __version__
            from .updater import (apply_update, fetch_latest, garantir_dependencias,
                                  python_bin, update_needed)

            info, err_upd = fetch_latest()
            if info is None or err_upd:
                self.sink.line(t("cmd.update.check_fail", err=err_upd),
                               style="yellow")
                return "continue"
            if not update_needed(__version__, info["version"]):
                # Mesma versao: avisa que esta atualizado e pronto, sem oferecer instalacao.
                self.sink.line(t("cmd.update.uptodate", version=info["version"]),
                               style="cyan")
                return "continue"
            if not python_bin():
                # Aberto pelo icone/arquivo executavel: nao ha pip por dentro para atualizar.
                self.sink.line(t("cmd.update.no_pip", version=info["version"]),
                               style="yellow")
                return "continue"
            escolha = None
            if hasattr(self.sink, "ask_choice"):
                escolha = self.sink.ask_choice(
                    t("cmd.update.title"),
                    t("cmd.update.ask", new=info["version"], cur=__version__),
                    [t("cmd.update.yes"), t("cmd.update.no")],
                )
            if escolha != t("cmd.update.yes"):
                self.sink.line(t("cmd.update.cancelled"), style="dim")
                return "continue"
            self.sink.line(t("cmd.update.downloading", version=info["version"]),
                           style="cyan")
            ok_upd, msg_upd = apply_update(info["wheel_url"])
            if ok_upd:
                self.sink.line(t("cmd.update.done", version=info["version"],
                                 exit=i18n.cmd("exit")), style="cyan")
                # O wheel vai com --no-deps: sem esta passada, uma dependencia
                # NOVA (ex.: vosk do ditado) nunca chegaria a quem atualiza.
                ok_dep, msg_dep = garantir_dependencias()
                if ok_dep:
                    self.sink.line(t("upd.deps_ok"), style="dim")
                else:
                    self.sink.line(t("upd.deps_fail", erro=msg_dep), style="yellow")
            else:
                self.sink.line(t("cmd.update.failed", err=msg_upd), style="red")
                self.sink.line(t("cmd.update.fallback"), style="yellow")
        else:
            self.sink.line(t("cmd.unknown", help=i18n.cmd("help")))

    def submit(self, text: str, anexos=None) -> str:
        """Processa uma linha digitada. Devolve 'continue' ou 'exit'.

        `anexos` sao caminhos de arquivo que a TELA ja recebeu (o clipe do
        navegador). O terminal nao usa esta via: la o caminho vem do '@' e entra
        pelo pending_attach, como sempre.
        """
        text = text.strip()
        anexos = [str(c) for c in (anexos or []) if str(c).strip()]
        if not text and not anexos:
            return "continue"
        # Historico da seta-para-cima (~/.bgh/input_history.txt) e' UM so' para as
        # duas telas. A tela fixa grava no ENTER e marca historico_proprio; o
        # navegador e o modo classico nao tem quem grave - antes, conversa feita
        # pelo navegador nao aparecia no terminal.
        if text and not getattr(self.sink, "historico_proprio", False):
            if i18n.canon(text.lstrip("/").lower()) != "exit":
                add_input_history(text)

        # Atalho @ : menu de arquivos (tela fixa) ou lista de arquivos.
        if text.startswith("@"):
            arg = text[1:].strip()
            if not arg:
                if getattr(self.sink, "menu_arquivos", False):
                    # Menu numerado: escolher o arquivo e anexar, sem digitar caminho.
                    arg = self._escolher_caminho(os.getcwd(), para_anexar=True) or ""
                    if not arg:
                        self.sink.line(t("common.nothing_chosen"), style="dim")
                        return "continue"
                else:
                    self.sink.line(files_mod.list_dir(os.getcwd(), files_only=True))
                    return "continue"
            target = Path(os.path.expanduser(arg))
            if target.is_dir():
                self.sink.line(files_mod.list_dir(str(target), files_only=True))
            elif target.is_file() and files_mod.is_image(str(target)):
                # Imagem: vai para o modelo como IMAGEM (visao), nao como texto.
                _url, tamanho, erro_img = files_mod.image_data_url(str(target))
                if erro_img:
                    self.sink.line(erro_img, style="yellow")
                    return "continue"
                self.pending_image = str(target)
                self.pending_attach = None
                self.sink.line(t("attach.image_ok", target=target,
                                 size=files_mod.human_size(tamanho)), style="cyan")
            elif target.is_file():
                # PDF, Word, Excel, PowerPoint e texto passam pelo mesmo leitor do
                # clipe da tela: um caminho so, comportamento igual nas duas telas.
                content, erro_txt, cortado_arq = anexos_mod.ler_texto(target, limite=8000)
                if erro_txt:
                    self.sink.line(erro_txt, style="yellow")
                    return "continue"
                self.pending_attach = f"[arquivo anexado: {target}]\n{content}"
                try:
                    tamanho = files_mod.human_size(os.path.getsize(target))
                except OSError:
                    tamanho = "?"
                cortado = t("anexo.cortado") if cortado_arq else ""
                self.sink.line(t("attach.file_ok", target=target, size=tamanho,
                                 cortado=cortado), style="cyan")
            else:
                self.sink.line(t("attach.not_found", target=target))
            return "continue"

        # Atalho / e /ls : menu da pasta (tela fixa) ou listagem.
        if text in ("/", "/ls") or text.startswith("/ls ") or text.startswith("/ "):
            alvo = (text[3:] if text.startswith("/ls") else text[1:]).strip()
            if not alvo and getattr(self.sink, "menu_arquivos", False):
                # Menu numerado: navegar por numero e escolher o arquivo.
                escolhido = self._escolher_caminho(os.getcwd())
                if not escolhido:
                    self.sink.line(t("common.nothing_chosen"), style="dim")
                elif os.path.isfile(escolhido):
                    try:
                        tamanho = files_mod.human_size(os.path.getsize(escolhido))
                    except OSError:
                        tamanho = "?"
                    self.sink.line(t("listing.file", path=escolhido, size=tamanho))
                    self.sink.line(t("listing.hint"), style="dim")
                return "continue"
            alvo = os.path.expanduser(alvo) if alvo else os.getcwd()
            # "/ <arquivo>" (o que o menu de setas poe na linha) mostra o ARQUIVO,
            # nao a pasta dele - antes respondia "nao encontrei a pasta".
            if os.path.isfile(alvo):
                try:
                    tamanho = files_mod.human_size(os.path.getsize(alvo))
                except OSError:
                    tamanho = "?"
                self.sink.line(t("listing.file", path=alvo, size=tamanho))
                self.sink.line(t("listing.hint"), style="dim")
            else:
                self.sink.line(files_mod.list_dir(alvo))
            return "continue"

        if text.startswith("/"):
            parts = text.split(maxsplit=1)
            what = i18n.canon(parts[0].lower().lstrip("/"))
            rest = parts[1].strip() if len(parts) > 1 else ""
            # Cada grupo de comandos mora no seu metodo (Fatia 2 do item 3):
            # o submit() so roteia; e o MESMO codigo de antes, movido.
            # O metodo devolve 'exit' quando manda sair; qualquer outro valor
            # (ou None) significa "continuar" - igual ao elif antigo.
            for _grupo in ("conversa", "memoria_e_arquivos", "ajustes", "manutencao"):
                if what in _GRUPOS64[_grupo]:
                    if getattr(self, f"_cmd_{_grupo}")(what, rest) == "exit":
                        return "exit"
                    break
            else:
                self.sink.line(t("cmd.unknown", help=i18n.cmd("help")))
            # Comando da barra NAO cai no turno do modelo: devolve aqui, igual
            # ao 'return "continue"' que fechava o if "/" antes da Fatia 2.
            return "continue"

        # Caminho de imagem escrito na propria mensagem: manda a FOTO para o modelo
        # olhar (antes o TEO tentava ler como texto e ate instalava Pillow).
        if not self.pending_image:
            citadas = files_mod.achar_imagens(text)
            if citadas:
                self.pending_image = citadas[0]
                extra = ""
                if len(citadas) > 1:
                    extra = t("turn.image_more", n=len(citadas))
                self.sink.line(t("turn.image_seen",
                                 nome=os.path.basename(citadas[0]), extra=extra),
                               style="cyan")

        # Anexos que a TELA ja recebeu (clipe do navegador): imagem vai para a
        # visao do modelo, documento vira texto colado na mensagem. A ordem das
        # falas na tela e a mesma do terminal - confirma cada um que entrou e
        # avisa o que ficou de fora, sem sumir calado.
        imagens: list[str] = []
        pedacos_anexo: list[str] = []
        total_txt = 0
        for caminho in anexos[:anexos_mod.MAX_ANEXOS]:
            alvo = Path(os.path.expanduser(caminho))
            cat = anexos_mod.classificar(alvo)
            if cat is None:
                self.sink.line(t("anexo.tipo", ext=alvo.suffix or "?"), style="yellow")
                continue
            if not alvo.is_file():
                self.sink.line(t("anexo.nao_achei", nome=alvo.name), style="yellow")
                continue
            try:
                tamanho_arq = files_mod.human_size(alvo.stat().st_size)
            except OSError:
                tamanho_arq = "?"
            if cat == "imagem":
                # Conferir AQUI (e nao so no agent) para a recusa aparecer em
                # amarelo na tela: antes o aviso era discreto e a pessoa achava
                # que a foto tinha ido.
                _url_img, _tam_img, erro_img = files_mod.image_data_url(str(alvo))
                if erro_img:
                    self.sink.line(erro_img, style="yellow")
                    continue
                imagens.append(str(alvo))
                self.sink.line(t("attach.image_ok", target=alvo, size=tamanho_arq),
                               style="cyan")
                continue
            if total_txt >= anexos_mod.MAX_TEXTO_TOTAL:
                break
            sobra = anexos_mod.MAX_TEXTO_TOTAL - total_txt
            texto_arq, erro_txt, cortado_arq = anexos_mod.ler_texto(
                alvo, limite=min(anexos_mod.MAX_TEXTO, sobra))
            if erro_txt:
                self.sink.line(erro_txt, style="yellow")
                continue
            total_txt += len(texto_arq)
            pedacos_anexo.append(
                f"[arquivo anexado: {alvo}]\n{texto_arq}"
                + (t("anexo.cortado") if cortado_arq else ""))
            self.sink.line(t("attach.file_ok", target=alvo, size=tamanho_arq,
                             cortado=t("anexo.cortado") if cortado_arq else ""),
                           style="cyan")
        if len(anexos) > anexos_mod.MAX_ANEXOS:
            self.sink.line(t("anexo.limite", n=anexos_mod.MAX_ANEXOS), style="yellow")
        if pedacos_anexo:
            junto = "\n\n".join(pedacos_anexo)
            self.pending_attach = (f"{junto}\n\n{self.pending_attach}"
                                   if self.pending_attach else junto)

        # Turno normal do modelo (com anexo pendente, se houver).
        user_text = f"{self.pending_attach}\n\n{text}" if self.pending_attach else text
        self.pending_attach = None
        imagem = self.pending_image
        self.pending_image = None
        if imagem:
            imagens.insert(0, imagem)
        # Pergunta nova cala a leitura da resposta anterior (a pessoa quer a nova).
        voz.parar()
        # Continuacao estilo Hermes: mensagens digitadas durante o turno que chegaram
        # tarde viram o proximo turno automaticamente (nada se perde).
        fila_turnos: list[str] = [user_text]
        while fila_turnos:
            turno = fila_turnos.pop(0)
            self.st["thinking"] = False
            self.st["resposta"] = False
            self._pend = ""
            self._tab = tabela.FiltroTabela()   # tabela nao atravessa de um turno para o outro
            # As imagens valem para o PRIMEIRO turno; os de continuacao
            # (steering) seguem so com texto.
            envio: dict = {}
            if len(imagens) == 1:
                envio["imagem"] = imagens[0]
            elif imagens:
                envio["imagens"] = list(imagens)
            imagens = []
            inicio_turno = time.time()   # a captura de memoria compara com este instante
            try:
                answer = self.agent.run_turn(turno, **envio)
            except KeyboardInterrupt:
                # CTRL+C no modo classico tambem para o turno (e cala a voz).
                voz.parar()
                self.agent.stop_event.set()
                answer = STOPPED_NOTE
            except LLMRateLimitError as exc:
                # Limite de uso/cota nao e defeito: amarelo (aviso) e dica certa,
                # sem mandar a pessoa reconferir URL e chave.
                self.sink.line(str(exc), style="yellow")
                self.sink.line(t("turn.rate_hint", provider=i18n.cmd("provider")),
                               style="dim")
                return "continue"
            except LLMError as exc:
                self.sink.line(str(exc), style="red")
                self.sink.line(t("turn.err_hint", setup=i18n.cmd("setup"),
                                 doctor=i18n.cmd("doctor")), style="yellow")
                return "continue"
            except Exception as exc:  # noqa: BLE001 - falha tecnica nunca vira traceback na tela
                log_error(exc, "turno do modelo")
                self.sink.line(t("turn.crash"), style="yellow")
                return "continue"

            self._flush_pend()
            if self.st["thinking"]:
                self.sink.line("")
            # Foto enviada e o modelo dizendo que nao viu: a pessoa precisa saber
            # que o arquivo SAIU daqui (o servidor e que descartou). Caso real do
            # dono: ele reenviou tres vezes uma foto que ja tinha ido.
            if envio and answer != STOPPED_NOTE and _parece_sem_imagem(answer):
                self.sink.line(t("agent.image_lost", nova=i18n.cmd("new")),
                               style="yellow")
            # Rede de seguranca da memoria: frase que e' pedido PERMANENTE
            # ("meu nome e...", "prefiro...", "de agora em diante...") fica gravada
            # mesmo quando o modelo esquece de chamar memory(action=add). A tela
            # mostra o que ficou guardado - nada entra escondido.
            from .tools import memory as memory_mod

            guardado_mem = memory_mod.capturar(turno, depois_de=inicio_turno)
            if guardado_mem:
                self.sink.line(t("mem.captured", texto=guardado_mem), style="dim")
            if answer == STOPPED_NOTE:
                # Usuario mandou parar: confirmar em uma linha proprio visivel.
                self.sink.line(STOPPED_NOTE, style="yellow")
            elif getattr(self.agent, "last_empty", False):
                # As DUAS tentativas voltaram sem texto. O agente devolve uma frase
                # para quem usa o agente sem tela; aqui a tela mostra o seu aviso
                # curto (e nao imprime a frase duas vezes).
                if str(getattr(self.llm, "last_finish", "") or "") == "length":
                    self.sink.line(t("turn.length_thinking",
                                     thinking=i18n.cmd("thinking")), style="yellow")
                else:
                    self.sink.line(t("turn.empty", thinking=i18n.cmd("thinking")),
                                   style="yellow")
            elif self.agent.last_streamed:
                self.sink.line("")  # fecha a linha do texto que ja apareceu ao vivo
            else:
                if self.agent.last_reasoning:
                    self.sink.sep(t("turn.sep.thinking"))
                    for r in self.agent.last_reasoning:
                        trecho = r if len(r) <= 1200 else r[:1200] + "..."
                        self.sink.line(trecho, style="#808080 italic")
                    self.sink.sep(t("turn.sep.answer"))
                elif not self.st["resposta"]:
                    self.sink.sep(t("turn.sep.answer"))
                texto_final = md_clean(answer)
                if self._tab_ligada:
                    texto_final = tabela.preparar(texto_final, self._largura_tela())
                self.sink.line(texto_final)
            conferido = getattr(self.agent, "last_check", None)
            if isinstance(conferido, dict) and conferido.get("consertos"):
                # O que foi mexido na resposta aparece em uma linha: a pessoa nunca
                # le uma versao diferente da que o modelo escreveu sem saber.
                nomes = ", ".join(sorted({c for c in conferido["consertos"]}))
                o_que = []
                if "reescrita" in conferido["consertos"]:
                    o_que.append(t("check.reeixo"))
                if any(c != "reescrita" for c in conferido["consertos"]):
                    o_que.append(t("check.trocar"))
                self.sink.line(t("check.consertado", o_que=" + ".join(o_que),
                                 regras=conferido.get("violacoes", "")), style="yellow")
            elif isinstance(conferido, dict) and conferido.get("regras"):
                self.sink.line(t("check.nada", regras=conferido["regras"]), style="dim")
            if getattr(self.agent, "last_empty", False):
                pass   # 0.2.62: este caso ja ganhou aviso na cadeia de cima
            elif (not answer.strip() and answer != STOPPED_NOTE and not self.st["resposta"]):
                # Caso medido em maquina de cliente (Windows, streaming ligado): o
                # modelo gastou todo o max_tokens pensando e voltou sem texto. O aviso
                # antigo so valia para o modo SEM streaming, entao a tela ficava muda e
                # a pessoa achava que o TEO tinha travado no meio.
                if str(getattr(self.llm, "last_finish", "") or "") == "length":
                    self.sink.line(t("turn.length_thinking",
                                     thinking=i18n.cmd("thinking")), style="yellow")
                else:
                    self.sink.line(t("turn.empty", thinking=i18n.cmd("thinking")),
                                   style="yellow")
            elif (answer.strip() and answer != STOPPED_NOTE
                  and str(getattr(self.llm, "last_finish", "") or "") == "length"):
                # Resposta cortada no meio pelo teto de saida: avisa e ensina a seguir.
                self.sink.line(t("turn.cut"), style="yellow")
            if (self.cfg.get("voz") and answer.strip() and answer != STOPPED_NOTE):
                # Acessibilidade: a resposta inteira em voz alta (o raciocinio e as
                # ferramentas ficam de fora: quem ouve nao quer o rascunho).
                voz.falar(answer)
            if answer == STOPPED_NOTE:
                # Turno parado nao emenda as mensagens guardadas: quem mandou parar
                # decide se quer continuar. Elas sao devolvidas como aviso.
                descartadas = 0
                while self.agent.pop_steer() is not None:
                    descartadas += 1
                if descartadas:
                    self.sink.line(t("turn.dropped", n=descartadas), style="yellow")
                break
            while True:
                sobra = self.agent.pop_steer()
                if sobra is None:
                    break
                self.sink.line(t("turn.echo", texto=sobra), style="cyan")
                fila_turnos.append(sobra)
            # Compactacao no FIM do turno: a resposta ja foi entregue, entao a
            # espera do resumo nao travava mais o meio do trabalho seguinte.
            if answer != STOPPED_NOTE and self.agent.compactar_no_fim_do_turno():
                self.agent.last_compressed = True
        self.print_ctx()
        return "continue"
