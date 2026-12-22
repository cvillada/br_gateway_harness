"""Tela do Motor (estilo Hermes): a linha de digitar fica SEMPRE embaixo
e as mensagens vao direto para o historico natural do proprio terminal.

Mudanca 0.2.0: em vez de uma "tela alternativa" isolada, o
Motor agora escreve as mensagens no rolamento de verdade do terminal - igual
aos programas de sempre. A rodinha do mouse e a barra lateral que funcionam
sao as DO PROPRIO TERMINAL (nada de rolagem interna), e ao sair a conversa
continua visivel para cima e para baixo.

Pensado para pessoa idosa e crianca:
  - cores claras e grandes de longe: resposta em BRANCO, pensamento do modelo em
    CINZA ESCURO (facil de separar o que e "rascunho" do que e a resposta final);
  - barra de baixo sempre visivel: medidor de contexto, sinal de "rodando" com
    bonequinho de espera (| / - \\) e o que apertar para falar/parar/sair;
  - PARAR a resposta do modelo = CTRL+C ou ESC (um toque, como no Hermes);
  - reler o texto que subiu = roda do mouse ou barra lateral do SEU terminal;
  - setas cima/baixo recuperam o que voce ja digitou (como no bash);
  - menu de licenca aparece na propria tela e a resposta e um numero + ENTER.

Sem prompt_toolkit instalado (ou sem terminal interativo), o cli cai no modo
classico de rolagem automaticamente.
"""

import asyncio
import os
import platform
import re
import shutil
import subprocess
import textwrap
import threading
import time
from collections.abc import Callable

from prompt_toolkit.application import Application
from prompt_toolkit.application.run_in_terminal import run_in_terminal
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.history import FileHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout.containers import ConditionalContainer, HSplit, VSplit, Window
from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl
from prompt_toolkit.layout.layout import Layout
from prompt_toolkit.filters import Condition
from prompt_toolkit.styles import Style
from prompt_toolkit.utils import get_cwidth

from . import i18n, palco, tela, voz
from .chat_core import (LINE, ChatCore, build_approval_options, help_lines, log_error,
                         empurrar_cursor_para_o_fim,
                        parse_approval_choice)
from .config import INPUT_HISTORY_FILE
from .i18n import t
from .tools import files as files_mod

FRAMES = "|/-\\"  # bonequinho de espera do "rodando..." na barra de baixo

# Aviso de "acabou" e de "estou esperando voce". Turno curto nao faz barulho
# (seria enfeite); turno demorado quer dizer que a pessoa pode ter saido da
# frente - e o aviso e' o que evita achar que o programa travou.
AVISO_MIN_SEG = 15.0


def deve_avisar(segundos: float, cfg: dict) -> bool:
    """Faz som/aviso? So' com /aviso ligado e depois de um turno demorado."""
    if not cfg.get("notify", True):
        return False
    try:
        return float(segundos) >= AVISO_MIN_SEG
    except (TypeError, ValueError):
        return False


def argv_notificacao(titulo: str, corpo: str) -> list[str] | None:
    """Comando do aviso do sistema, ou None quando nao ha como avisar.

    Linux usa notify-send e macOS o osascript. No Windows fica so' o bip do
    terminal (e' o que da' para garantir sem instalar nada).
    """
    titulo, corpo = str(titulo), str(corpo)
    if platform.system() == "Darwin":
        if shutil.which("osascript"):
            fala = corpo.replace('"', "'").replace("\n", " ")
            tit = titulo.replace('"', "'")
            return ["osascript", "-e",
                    f'display notification "{fala}" with title "{tit}"']
        return None
    if os.name == "posix" and shutil.which("notify-send"):
        return ["notify-send", "-a", "TEO", "-t", "8000", titulo, corpo]
    return None


def notificar(titulo: str, corpo: str) -> None:
    """Manda o aviso do sistema numa thread: a tela nunca espera por ele."""
    argv = argv_notificacao(titulo, corpo)
    if not argv:
        return

    def _roda() -> None:
        try:
            subprocess.run(argv, timeout=5, check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:  # noqa: BLE001 - aviso e' conforto, nunca derruba a tela
            pass

    threading.Thread(target=_roda, daemon=True).start()


# ----- menu de arquivos (@) e de pastas (/): setas na linha de digitar --------
MENU_MAX = 6   # itens visiveis (o cabecalho com a pasta conta separado)


def comandos_da_ajuda() -> list[dict]:
    """Comandos de barra para o menu do / (nome + a explicacao da ajuda).

    Fonte unica: a MESMA tabela de ajuda que a pessoa ve (/ajuda) - comando novo
    entra na ajuda e aparece no menu sem ninguem lembrar de mexer aqui. Entradas
    que nao sao comando ("/ <pasta>", "@<arquivo>", "Ctrl+J", "F2") ficam de fora.

    A PRIMEIRA linha nao e' comando: e' a porta para navegar nas pastas (o "/" era
    o navegador antes de virar lista de comandos; o menu nao pode perder isso).
    """
    vistos: set[str] = set()
    itens: list[dict] = []
    for _cabecalho, pares in i18n.help_table():
        for cmd, explicacao in pares:
            nome = str(cmd).split()[0].strip() if str(cmd).strip() else ""
            if not nome.startswith("/") or len(nome) < 2 or nome in vistos:
                continue
            vistos.add(nome)
            itens.append({"rotulo": nome, "alvo": nome, "tipo": "cmd",
                          "dica": str(explicacao)})
    itens.sort(key=lambda item: item["rotulo"])
    itens.insert(0, {"rotulo": t("menu.ir_pasta"), "alvo": "__pasta__",
                     "tipo": "nav", "dica": t("menu.ir_pasta_dica")})
    return itens


# Nomes de comando que nao estao em i18n.ALIASES (tratados direto no chat_core).
COMANDOS_EXTRAS = ("ls",)


def eh_comando(texto: str) -> bool:
    """'/modelo' e' um comando de verdade? (o ENTER, entao, executa em vez de escolher).

    Reconhece pelos apelidos de i18n (os tres idiomas) e pelos extras do nucleo.
    Assim digitar "/modelo" e ENTER executa, enquanto "/" sozinho abre o menu.
    """
    limpo = str(texto or "").strip()
    if not limpo.startswith("/") or len(limpo) < 2:
        return False
    nome = limpo.split()[0].lstrip("/").lower()
    if not nome:
        return False
    return i18n.canon(nome) in i18n.ALIASES or nome in COMANDOS_EXTRAS


def palavra_caminho(texto: str) -> str | None:
    """A ULTIMA palavra da linha, quando ela e' um caminho absoluto ('veja /ho').

    E' o gatilho do navegador de pastas no meio da frase: "/" no comeco da linha
    abre os COMANDOS; "/" depois de texto (ou de um espaco) abre as PASTAS.
    """
    partes = str(texto or "").rsplit(" ", 1)
    palavra = partes[-1] if partes else ""
    return palavra if palavra.startswith("/") else None


def separar_caminho(palavra: str) -> tuple[str, str]:
    """'<pasta que existe>', '<filtro>' a partir do que a pessoa digitou.

    '/home/am' -> ('/home', 'am');  '/home/' -> ('/home', '');  '/' -> ('/', '');
    '/ho' -> ('/', 'ho'). Caminho que nao existe volta para a raiz, com o texto
    inteiro como filtro (a pessoa continua digitando sem o menu fechar).
    """
    texto = str(palavra or "")
    if texto.endswith("/"):
        base, filtro = texto[:-1], ""
    elif "/" in texto[1:]:
        base, _, filtro = texto.rpartition("/")
    else:
        base, filtro = "", texto[1:]
    base = base or "/"
    try:
        existe = os.path.isdir(os.path.expanduser(base))
    except OSError:
        existe = False
    if not existe:
        return "/", texto.lstrip("/")
    return base, filtro


def menu_itens(pasta: str, filtro: str = "", modo: str = "arquivo") -> list[dict]:
    """Entradas do menu: '..', pastas e arquivos (ou comandos de barra).

    modo: 'arquivo' (@, escolher arquivo para anexar), 'comando' (/ , escolher um
    comando). Pasta com muita coisa: a lista chega ate' 200 por tipo (teto do
    tools/files) e o filtro resolve o resto.
    """
    baixo = str(filtro or "").strip().lower()
    if modo == "comando":
        return [item for item in comandos_da_ajuda()
                if not baixo or baixo in item["rotulo"].lower()]
    pastas, arquivos, erro = files_mod.entries(pasta)
    if erro:
        return []
    itens: list[dict] = []
    atual = os.path.abspath(pasta)
    pai = os.path.dirname(atual)
    # Com filtro digitado, ".." sai da lista: a pessoa esta procurando algo
    # especifico, e subir de pasta nao e' escolha possivel no resultado.
    if not baixo and pai and pai != atual:
        itens.append({"rotulo": "..", "alvo": pai, "tipo": "up"})
    for nome in pastas:
        if baixo and baixo not in nome.lower():
            continue
        itens.append({"rotulo": nome + os.sep, "alvo": os.path.join(atual, nome),
                      "tipo": "dir"})
    for nome in arquivos:
        if baixo and baixo not in nome.lower():
            continue
        itens.append({"rotulo": nome, "alvo": os.path.join(atual, nome),
                      "tipo": "file"})
    return itens


def menu_janela(total: int, cursor: int, max_linhas: int = MENU_MAX) -> tuple[int, int]:
    """Fatia [inicio, fim) do menu que mantem o cursor visivel (rola com as setas)."""
    if total <= max_linhas:
        return 0, max(0, total)
    meio = max_linhas // 2
    inicio = min(max(0, int(cursor) - meio), total - max_linhas)
    return inicio, inicio + max_linhas


def menu_mover(cursor: int, total: int, passo: int) -> int:
    """Cursor depois de cima/baixo: da' a volta no comeco e no fim da lista."""
    if total <= 0:
        return 0
    return (int(cursor) + int(passo)) % total


def menu_linha(item: dict, modo: str) -> str:
    """O que entra na LINHA quando a pessoa escolhe um item com ENTER.

    Comando: '/modelo ' (com espaco, para digitar o argumento). Arquivo com @:
    '@<caminho>' (o nucleo le text[1:] como caminho e anexa). Arquivo no navegador
    do /: '/ <caminho>' (o nucleo lista o arquivo).
    """
    alvo = str(item.get("alvo", ""))
    if modo == "comando":
        return alvo + " "
    if modo == "nav":
        return "/ " + alvo
    return "@" + alvo


def linhas_de_tela(texto: str, largura: int) -> int:
    """Quantas linhas DE TELA o texto ocupa numa janela de 'largura' colunas.

    Uma frase longa nao tem '\n' nenhum, mas ocupa varias linhas de tela. Quem
    dimensiona a janela de digitar pela contagem de '\n' deixa o texto sem
    lugar para a continuacao e ele e empurrado para a esquerda ate sumir.
    """
    livre = max(10, int(largura))
    total = 0
    for linha in str(texto or "").split("\n"):
        total += max(1, -(-get_cwidth(linha) // livre))
    return total


def quer_continuar(texto: str) -> bool:
    """Terminou com barra invertida? Entao o ENTER pula linha em vez de enviar.

    Regra de shell, que funciona em qualquer terminal (inclusive no cmd do
    Windows, onde Alt+Enter e o atalho de tela cheia): "primeira linha \\" + Enter
    continua na linha de baixo.
    """
    return str(texto or "").rstrip().endswith("\\")


def tira_barra_final(texto: str) -> str:
    """Remove a barra invertida de continuacao e devolve o que fica no buffer."""
    bruto = str(texto or "").rstrip()
    return bruto[:-1].rstrip() if bruto.endswith("\\") else bruto


class LineBoard:
    """Agrupa os pedacos coloridos em linhas logicas (cores preservadas).

    Cada bloco guarda (estilo, texto, aberto?). O streaming vai engrossando o
    ultimo bloco ABERTO do mesmo estilo; estilo novo ou bloco fechado comecam
    outro. Assim cada pedaco mantem a sua cor.
    """

    def __init__(self):
        self.entries: list[list] = []  # [estilo, texto, aberto?]
        # Cache das linhas ja quebradas. Sem isso, CADA pedaco de streaming
        # re-quebrava TODA a conversa (textwrap em texto gigante): num turno longo
        # com saida grande de ferramenta/navegador a tela travava e nem o CTRL+C
        # era atendido (crash real em maquina de cliente, Windows).
        self._rows_cache: list[list] = []
        self._rows_consumidas = 0   # entradas que ja viraram linha no cache
        self._rows_width = 0        # largura usada no cache
        self._fechadas = 0          # entradas FECHADAS (podem ser cacheadas)

    def add(self, text: str, style: str | None, newline: bool) -> None:
        if not newline:
            if self.entries and self.entries[-1][2] and self.entries[-1][0] == style:
                self.entries[-1][1] += text
                return
            self.entries.append([style, str(text), True])
            return
        if self.entries:
            self.entries[-1][2] = False
        for part in str(text).split("\n"):
            self.entries.append([style, part, False])
        self._fechadas = len(self.entries)

    def close_last(self) -> None:
        if self.entries:
            self.entries[-1][2] = False
            self._fechadas = len(self.entries)

    def rows(self, width: int) -> list[list]:
        """Linhas: cada linha e uma lista de pedacos (estilo, texto).

        Segmentos abertos (parts do streaming e da ajuda) pertencem a MESMA
        linha; o texto junto e quebrado na largura da janela sem perder as cores.
        As linhas FECHADAS ficam em cache (nunca mudam); so a cauda aberta e
        re-quebrada a cada pedaco.
        """
        # margem de 2 colunas: o texto nunca encosta na borda da tela (estilo Hermes)
        width = max(10, width - 2)
        if width != self._rows_width:
            # janela mudou de largura: tudo tem que ser quebrado de novo
            self._rows_cache = []
            self._rows_consumidas = 0
            self._rows_width = width
        alvo = min(self._fechadas, len(self.entries))
        if alvo < self._rows_consumidas:      # entradas sumiram (reset): refaz
            self._rows_cache = []
            self._rows_consumidas = 0
        if alvo > self._rows_consumidas:
            self._rows_cache = self._rows_cache + self._rows_de(
                self.entries[self._rows_consumidas:alvo], width)
            self._rows_consumidas = alvo
        cauda = self._rows_de(self.entries[self._rows_consumidas:], width)
        return self._rows_cache + cauda

    def _rows_de(self, entries: list, width: int) -> list[list]:
        """Quebra um pedaco de entradas (sempre comecando em fronteira de grupo)."""
        groups: list[list] = []
        cur: list = []
        for style, text, is_open in entries:
            cur.append((style, text))
            if not is_open:
                groups.append(cur)
                cur = []
        if cur:
            groups.append(cur)

        lines: list[list] = []
        for g in groups:
            combined = "".join(t for _, t in g)
            if not combined:
                lines.append([(g[0][0], "")])
                continue
            if len(g) == 1:
                style = g[0][0]
                # quebra dura do modelo (\n) vira linha propria; so embrulha o que
                # passar da largura - assim lista aparece uma por linha, nao corrida
                for hard in combined.split("\n"):
                    for w in textwrap.wrap(hard, width=width) or [""]:
                        lines.append([(style, w)])
                continue
            # varios pedacos numa linha (ex.: ajuda): corta na largura exata
            # para manter as colunas alinhadas; cada pedaco mantem sua cor
            spans: list[list] = []
            pos = 0
            for st, pedaco in g:
                spans.append([pos, pos + len(pedaco), st])
                pos += len(pedaco)
            for off in range(0, len(combined), width):
                pieces = []
                for a, b, st in spans:
                    s, e = max(a, off), min(b, off + width)
                    if s < e:
                        pieces.append((st, combined[s:e]))
                lines.append(pieces or [(g[0][0], "")])
        return lines


def flush_plan(rows: list, open_tail: bool, printed: int, wrap_width: int) -> tuple[int, list]:
    """Quais linhas ja podem sair para o historico do terminal (e nao repetem).

    A ultima linha ainda 'aberta' (streaming pode engrossar) so sai quando ja
    esta cheia - assim texto longo aparece aos poucos, sem reimprimir nada.
    """
    if not rows:
        return printed, []
    if open_tail:
        last_len = sum(len(t) for _, t in rows[-1])
        safe = len(rows) if last_len >= wrap_width else len(rows) - 1
    else:
        safe = len(rows)
    safe = max(printed, safe)
    return safe, rows[printed:safe]


# Cores da tela viva em bgh/tela.py: o /fundo escolhe a paleta e a letra de
# contraste (fundo claro -> letra escura). Aqui fica so a paleta PADRAO, usada
# quando a pessoa nao escolheu cor nenhuma.
STYLE = Style.from_dict(tela.estilo_prompt("padrao"))


class TuiSink:
    """Affiche do Motor: tudo vira texto colorido no historico do terminal."""

    # A tela fixa sabe abrir menu numerado de pastas/arquivos (o nucleo pergunta).
    menu_arquivos = True
    # Esta tela grava o historico da seta-para-cima no ENTER (FileHistory), com o
    # texto ja na memoria na hora. O nucleo nao grava de novo: seria linha dobrada.
    historico_proprio = True

    def __init__(self, emit, close_line, state, width_fn=None):
        # callback que repinta a tela quando o /fundo muda
        self.tema_fn: Callable[[], None] | None = None
        # callback que poe o texto ditado (/ditar) na linha de digitar
        self.preencher_fn: Callable[[str], None] | None = None
        # callback do bip do terminal (aviso sonoro do ditado)
        self.bipar_fn: Callable[[], None] | None = None
        # callback de "preciso de voce" (som + aviso do sistema; ver run_tui)
        self.avisar_fn: Callable[[str, str], None] | None = None
        self.emit = emit
        self.close_line = close_line
        self.state = state
        self.width_fn = width_fn  # devolve a largura util da janela (para os divisores)

    def line(self, text: str, style: str | None = None) -> None:
        self.emit(str(text), style=style)

    def parts(self, segments: list) -> None:
        """Uma linha montada em pedacos com cores diferentes (ex.: ajuda)."""
        for text, style in segments:
            self.emit(text, newline=False, style=style)
        self.close_line()

    def sep(self, title: str | None = None) -> None:
        self.emit(LINE)
        if title:
            self.emit(title)
            self.emit(LINE)

    def border(self) -> None:
        """Divisor '=' ate perto da borda da tela (abre e fecha blocos)."""
        width = max(20, (self.width_fn() if self.width_fn else 46) - 2)
        self.emit("=" * width, style="class:rule")

    def largura(self) -> int | None:
        """Largura util da janela: a tabela da resposta precisa caber inteira."""
        if not self.width_fn:
            return None
        try:
            return max(20, int(self.width_fn()) - 2)
        except Exception:  # noqa: BLE001 - janela sem medida: caixa no tamanho natural
            return None

    def thinking(self, text: str) -> None:
        self.state["fase"] = "modelo"   # palco: o pedido chegou no modelo
        self.emit(text, newline=False, style="th")

    def answer(self, text: str) -> None:
        self.state["fase"] = "resposta"  # palco: a resposta comecou a voltar
        self.emit(text, newline=False, style="an")

    def on_usage(self, uso) -> None:
        """Contagem de tokens que o servidor informou neste pedido (palco)."""
        self.state["tokens"] = dict(uso) if uso else None

    def rodada_nova(self) -> None:
        """Cada chamada do modelo e uma rodada: o palco mostra em que rodada esta."""
        self.state["rodada"] = int(self.state.get("rodada") or 0) + 1

    def tool_event(self, name: str, preview: str) -> None:
        # guarda o que esta rodando agora: a barra de baixo mostra a ferramenta e ha
        # quantos segundos ela esta em andamento (espera longa deixa de parecer trava)
        self.state["tool"] = name
        self.state["tool_since"] = time.time()
        self.state["fase"] = "ferramenta"  # palco: o pedido esta na mesa de trabalho
        if self.state.get("simples"):
            # Tela simples (crianca/idoso): o nome da ferramenta e o caminho do
            # arquivo nao aparecem - a barra de baixo ja mostra que ha trabalho.
            return
        self.emit(f"> {name}: {preview}", style="tool")

    def status(self, text: str) -> None:
        pass  # a barra de baixo monta o status sozinha a partir do estado

    def aplicar_tema(self) -> None:
        """Repinta a tela com a cor escolhida no /fundo (callback de run_tui)."""
        fn = getattr(self, "tema_fn", None)
        if fn is not None:
            fn()

    def preencher(self, texto: str) -> None:
        """Texto ditado entra na linha de digitar: a pessoa confere antes do ENTER."""
        fn = getattr(self, "preencher_fn", None)
        if fn is not None:
            fn(str(texto))

    def bipar(self) -> None:
        """Bip do terminal: avisa "pode falar" / "parei de ouvir" sem olhar a tela."""
        fn = getattr(self, "bipar_fn", None)
        if fn is not None:
            fn()

    def avisar(self, titulo: str, corpo: str) -> None:
        """Pede atencao da pessoa (som + aviso do sistema).

        Quem decide SE avisa (ligado no /aviso) e' o run_tui: a tela so' informa
        que chegou a hora. Usado no menu de licenca, que para o TEO esperando.
        """
        fn = getattr(self, "avisar_fn", None)
        if fn is not None:
            fn(str(titulo), str(corpo))

    def aplicar_simples(self, ligado: bool) -> None:
        """Troca a tela simples na hora (o /simples chama por aqui).

        Simples = sem trilha do pedido e sem o nome da ferramenta; continuam o
        relogio da espera, o aviso de parar e o medidor de contexto.
        """
        self.state["simples"] = bool(ligado)
        self.emit("", newline=False)   # forca o repaint da barra e do palco

    def set_ctx(self, text: str, pct: int | None = None, hot_pct: int | None = None,
                extra: str = "") -> None:
        """Medidor de contexto vai na ULTIMA linha da tela, nao no historico.

        extra: trecho opcional ('| teto; o servidor entrega N tokens'); a barra
        so mostra o extra quando cabe inteiro na janela - em janela estreita ele
        e' descartado antes de cortar qualquer outra parte do medidor.
        """
        self.state["ctx"] = text
        self.state["ctx_extra"] = extra or ""
        self.state["ctx_pct"] = pct
        self.state["ctx_hot_pct"] = hot_pct
        self.emit("", newline=False)  # payload vazio so forca o repaint da barra

    def ask_line(self, prompt: str, default: str = "", secret: bool = False) -> str:
        """Pergunta de texto livre na tela fixa (assistente do /configurar).

        A pergunta sai no historico e a resposta entra pela MESMA linha de sempre
        (embaixo): Enter sozinho = valor padrao, ESC = padrao tambem. Na tela fixa
        o que se digita aparece na linha; para chave em segredo, o caminho segue
        sendo 'bgh setup' na janela de comando (usa getpass la).
        """
        self.line("")
        self.line(prompt + (t("tui.default", default=default) if default else ""))
        if secret:
            self.line(t("tui.secret_hint"))
        ev = threading.Event()
        holder = {"codes": [], "choice": default, "ev": ev, "deny_code": default,
                  "free_text": True, "default": default,
                  "hot": t("tui.hot.config")}
        self.state["approval"] = holder  # GIL: atribuir dict simples e seguro
        self.emit("", newline=False)  # payload vazio so forca o repaint da barra
        ev.wait()
        self.state["approval"] = None
        return holder["choice"]

    def ask_approval(self, label: str, detail: str, allow_always: bool) -> str:
        """Menu de licenca impresso no historico; o worker aguarda a resposta."""
        options, codes = build_approval_options(allow_always)
        self.line("")
        self.line(t("approval.header"))
        self.line(label)
        for ln in str(detail).splitlines()[:8]:
            if ln.strip():
                self.line(f"   {ln}")
        self.line(t("tui.approval_question"))
        for i, opt in enumerate(options, start=1):
            self.line(f"  [{i}] {opt}")
        self.line(t("tui.approval_hint", n=len(options)))
        ev = threading.Event()
        holder = {"codes": codes, "choice": "d", "ev": ev, "deny_code": "d",
                  "hot": t("tui.hot.license")}
        self.state["approval"] = holder  # GIL: atribuir dict simples e seguro
        self.emit("", newline=False)  # payload vazio so forca o repaint da barra
        # Daqui para baixo o TEO esta PARADO esperando a pessoa. Se ela saiu da
        # frente (turno longo, licenca no meio), o som e o aviso do sistema sao o
        # unico sinal - a barra amarela so' aparece para quem esta olhando.
        self.avisar(t("tui.need_you_title"),
                    t("tui.need_you_body", label=label))
        ev.wait()
        self.state["approval"] = None
        return holder["choice"]

    def ask_choice(self, title: str, label: str, options: list) -> str:
        """Menu numerico de escolha (ex.: nivel de pensamento).

        Enter sozinho ou ESC = opcao 1 ('manter atual') - nunca escolhe algo
        por engano.
        """
        self.line("")
        self.line(f"== {title} ==")
        self.line(label)
        for i, opt in enumerate(options, start=1):
            self.line(f"  [{i}] {opt}")
        self.line(t("tui.choice_hint"))
        ev = threading.Event()
        holder = {"codes": options, "choice": options[0], "ev": ev,
                  "deny_code": options[0],
                  "hot": t("tui.hot.choice")}
        self.state["approval"] = holder
        self.emit("", newline=False)  # forca o repaint da barra
        ev.wait()
        self.state["approval"] = None
        return holder["choice"]


def run_tui(cfg: dict) -> int:
    board = LineBoard()
    # Historico estilo bash: setas cima/baixo repetem o que ja foi digitado;
    # sobrevive ao fechar/abrir (arquivo em ~/.bgh/input_history.txt).
    # multiline=True: o buffer aceita "\n" (Ctrl+J / barra invertida). O ENTER
    # continua enviando - quem manda nisso e o binding abaixo, nao o padrao.
    in_buf = Buffer(multiline=True, history=FileHistory(str(INPUT_HISTORY_FILE)))
    state = {"busy": False, "approval": None, "stop_hits": 0, "spin": 0, "ctx": None,
             "fundo": [],  # pids de tarefa_fundo vivos (o rodape avisa enquanto houver)
             "ctx_pct": None, "fase": None, "palco_frame": 0, "tokens": None, "palco_hold": 0,
             "busy_since": 0.0, "tool": None, "tool_since": 0.0,
             # tela simples (/simples): sem trilha do pedido e sem nome da ferramenta
             "simples": bool(cfg.get("tela_simples", False)),
             # menu de @ e / (setas): None = fechado
             "menu": None}
    printed = {"n": 0, "cols": 0}
    app: Application | None = None

    def _term_size() -> tuple[int, int]:
        try:
            size = app.output.get_size()
            return max(40, size.columns), max(12, size.rows)
        except Exception:  # noqa: BLE001 - antes do primeiro paint nao ha output
            ts = shutil.get_terminal_size()
            return max(40, ts.columns), max(12, ts.rows)

    # ----- saida: linhas prontas vao direto para o rolamento do terminal -------
    def _schedule(fn, *args) -> None:
        loop = getattr(app, "loop", None)
        if loop is not None and threading.current_thread() is not threading.main_thread():
            try:
                loop.call_soon_threadsafe(fn, *args)
                return
            except RuntimeError:
                pass  # app fechando; ignora o resto da saida
        fn(*args)

    def _flush_print() -> None:
        cols, _ = _term_size()
        if cols != printed["cols"]:
            # janela mudou de largura: o que ja saiu nao volta a ser impresso
            printed["cols"] = cols
            printed["n"] = len(board.rows(cols))
        try:
            rows = board.rows(cols)
        except Exception as exc:  # noqa: BLE001 - desenho nunca pode derrubar o app
            log_error(exc, "quebra de linha da tela")
            return
        open_tail = bool(board.entries and board.entries[-1][2])
        n_new, to_print = flush_plan(rows, open_tail, printed["n"], max(10, cols - 2))
        printed["n"] = n_new
        tem_fundo = bool(tela.paleta(tela.cor(cfg)).get("bg"))
        for segs in to_print:
            frags = []
            usado = 0
            for style, piece in segs:
                if style in ("th", "an", "tool", "voce"):
                    cls = f"class:{style}"
                else:
                    cls = tela.classe(style, tem_fundo)
                frags.append((cls, piece))
                usado += get_cwidth(piece)
            if tem_fundo:
                # completa a linha com a cor de fundo ate a borda: sem isso a
                # resposta seria uma faixa clara no meio de uma tela escura.
                sobra = " " * max(0, cols - usado)
                if sobra:
                    frags.append(("class:bg", sobra))
            frags.append(("", "\n"))  # print_text NAO acrescenta a quebra sozinho
            run_in_terminal(lambda f=frags: app.print_text(f))

    def _apply(text: str, style: str | None, newline: bool) -> None:
        board.add(text, style, newline)
        _flush_print()
        app.invalidate()

    def _close_line() -> None:
        board.close_last()
        _flush_print()
        app.invalidate()

    def _refresh() -> None:
        app.invalidate()

    def emit(text: str = "", newline: bool = True, style: str | None = None) -> None:
        """Thread-safe: do worker, agenda no loop do app; da UI, aplica na hora."""
        if not text and not newline:
            _schedule(_refresh)
            return
        _schedule(_apply, text, style, newline)

    def close_line() -> None:
        _schedule(_close_line)

    sink = TuiSink(emit, close_line, state, width_fn=lambda: _term_size()[0])

    pintado = {"cor": tela.cor(cfg)}

    def _aplicar_tema() -> None:
        """Pinta o fundo AGORA e troca a paleta (letra de contraste junto)."""
        if app is None:
            return
        nome = tela.cor(cfg)
        seq = tela.escape_fundo(nome)
        if not seq and pintado["cor"] != "padrao":
            seq = tela.RESET_FUNDO     # /fundo padrao: devolve a cor do terminal AGORA
        pintado["cor"] = nome
        try:
            app.output.write_raw(seq)
            app.output.flush()
        except Exception as exc:  # noqa: BLE001 - cor e enfeite, nunca necessidade
            log_error(exc, "cor de fundo da tela")
        app.style = Style.from_dict(tela.estilo_prompt(nome))
        app.invalidate()

    sink.tema_fn = _aplicar_tema    # o /fundo chama por aqui (ver chat_core)

    def _preencher(texto: str) -> None:
        """Poe o texto ditado na linha de digitar, com o cursor no fim."""
        def _aplica() -> None:
            try:
                atual = in_buf.text
                in_buf.text = (atual + " " + texto).strip() if atual.strip() else texto
                in_buf.cursor_position = len(in_buf.text)
            except Exception as exc:  # noqa: BLE001 - linha nunca derruba o app
                log_error(exc, "texto ditado na linha")
            if app is not None:
                app.invalidate()

        _schedule(_aplica)

    sink.preencher_fn = _preencher

    def _bipar() -> None:
        """BEL do terminal: som curto que nao depende de audio do sistema."""
        if app is None:
            return
        try:
            app.output.write_raw("\a")
            app.output.flush()
        except Exception:  # noqa: BLE001 - terminal sem campainha: segue sem bip
            pass

    sink.bipar_fn = _bipar

    def _avisar(titulo: str, corpo: str) -> None:
        """Som + aviso do sistema (o /aviso liga|desliga), sem travar a tela.

        Chamado do menu de licenca e no fim de um turno demorado: e' o unico
        sinal para quem saiu da frente. O bip vai pelo loop do app (a chamada
        costuma vir de thread de trabalho).
        """
        if not cfg.get("notify", True):
            return
        _schedule(_bipar)
        notificar(titulo, corpo)

    sink.avisar_fn = _avisar
    core = ChatCore(cfg, sink)

    # ----- estado do menu de @ e / (setas na linha de digitar) ----------------
    def _menu_atual() -> dict | None:
        """Menu aberto, com a lista em dia com o que esta escrito na linha.

        O filtro e' o texto DEPOIS do @ ou /: cada letra reduz a lista. Se a pessoa
        apagar o gatilho (ou a linha toda), o menu fecha sozinho.
        """
        menu = state.get("menu")
        if not menu:
            return None
        if menu["modo"] == "caminho":
            # Navegador de pastas do meio da frase: pasta e filtro saem do TEXTO
            # ("veja /home/am" -> pasta /home, filtro "am"), entao digitar ja' navega.
            palavra = palavra_caminho(in_buf.text)
            if palavra is None:
                state["menu"] = None
                return None
            pasta, filtro = separar_caminho(palavra)
            if pasta != menu.get("pasta") or filtro != menu.get("filtro"):
                menu["pasta"], menu["filtro"] = pasta, filtro
                menu["itens"] = menu_itens(pasta, filtro, "caminho")
                if menu.get("cursor", 0) >= len(menu["itens"]):
                    menu["cursor"] = 0
            return menu
        texto = in_buf.text
        if not texto.startswith(menu.get("gatilho") or ""):
            state["menu"] = None
            return None
        filtro = texto[1:]
        if filtro != menu.get("filtro"):
            menu["filtro"] = filtro
            menu["itens"] = menu_itens(menu["pasta"], filtro, menu["modo"])
            if menu.get("cursor", 0) >= len(menu["itens"]):
                menu["cursor"] = 0
        return menu

    def _menu_abrir(modo: str) -> None:
        # "@" e' o menu de anexar; "comando" e "caminho" nascem da barra.
        gatilho = "@" if modo == "arquivo" else "/"
        state["menu"] = {"modo": modo, "gatilho": gatilho, "pasta": os.getcwd(),
                         "filtro": None, "cursor": 0, "itens": []}
        _menu_atual()
        if app is not None:
            _schedule(app.invalidate)

    def _menu_fechar() -> None:
        state["menu"] = None
        if app is not None:
            _schedule(app.invalidate)

    def _menu_altura() -> int:
        """Linhas que o menu ocupa agora (0 quando fechado)."""
        menu = _menu_atual()
        if menu is None:
            return 0
        return 1 + min(MENU_MAX, max(1, len(menu["itens"])))

    def _menu_frags() -> list:
        """Texto do menu: cabecalho (pasta ou 'comandos') e os itens."""
        menu = _menu_atual()
        if menu is None:
            return []
        largura = max(20, _largura() - 2)
        if menu["modo"] == "comando":
            cabecalho = t("menu.comandos")
        else:
            cabecalho = t("menu.pasta", pasta=menu["pasta"])
        frags: list = [("class:palco.dim", cabecalho[:largura])]
        itens = menu["itens"]
        if not itens:
            if menu["filtro"]:
                chave = "menu.sem_comando" if menu["modo"] == "comando" else "menu.vazio"
                vazio = t(chave, filtro=menu["filtro"])
            else:
                vazio = t("menu.pasta_vazia")
            frags.append(("class:palco.dim", "\n" + vazio[:largura]))
            return frags
        inicio, fim = menu_janela(len(itens), menu["cursor"])
        for i in range(inicio, fim):
            item = itens[i]
            marcado = i == menu["cursor"]
            marca = "> " if marcado else "  "
            estilo = "class:palco.sel" if marcado else "class:palco"
            linha = str(item["rotulo"])
            dica = str(item.get("dica") or "")
            if dica:
                linha = f"{linha:<16} {dica}"
            frags.append((estilo, "\n" + marca + linha[:largura]))
        return frags

    def _menu_trocar_pasta(menu: dict, nova: str) -> None:
        menu["pasta"] = nova
        menu["filtro"] = None      # forca recarregar a lista da pasta nova
        menu["cursor"] = 0
        in_buf.text = str(menu.get("gatilho") or "")
        in_buf.cursor_position = len(in_buf.text)
        _menu_atual()
        if app is not None:
            _schedule(app.invalidate)

    def _menu_substituir_palavra(texto_novo: str) -> None:
        """Troca a ULTIMA palavra da linha (o caminho que esta sendo digitado)."""
        atual = in_buf.text
        antes, sep, _ = atual.rpartition(" ")
        in_buf.text = (antes + sep if sep else "") + str(texto_novo)
        in_buf.cursor_position = len(in_buf.text)

    def _menu_escolher(menu: dict) -> bool:
        """ENTER no menu. True = tratado aqui; False = deixa o ENTER enviar a linha.

        Devolve False em dois casos, para o ENTER nao "comer" o que a pessoa
        digitou: quando ela digitou o COMANDO inteiro ("/modelo" + ENTER executa) e
        quando a lista esta vazia (o texto vai para o nucleo, que sabe o que fazer).
        """
        if menu["modo"] == "comando" and eh_comando(in_buf.text):
            _menu_fechar()
            return False
        itens = menu["itens"]
        if not itens:
            _menu_fechar()
            return False
        item = itens[min(max(0, int(menu["cursor"])), len(itens) - 1)]
        if menu["modo"] == "caminho":
            # Navegador de pastas do meio da frase: escolher TROCA a palavra da
            # linha, entao digitar "/home/ma" e ENTER vira "/home/maria/" e segue.
            alvo = str(item["alvo"])
            if item["tipo"] in ("dir", "up"):
                novo = alvo.rstrip(os.sep) + os.sep   # "/" continua "/" (nao "//")
            else:
                novo = alvo
            _menu_substituir_palavra(novo)
            if item["tipo"] == "file":
                _menu_fechar()
            else:
                _menu_atual()
                if app is not None:
                    _schedule(app.invalidate)
            return True
        if item["tipo"] == "nav":
            # A porta para as PASTAS dentro do menu do /: vira o navegador de antes.
            menu["modo"] = "nav"
            menu["filtro"] = None
            menu["cursor"] = 0
            in_buf.text = str(menu.get("gatilho") or "")
            in_buf.cursor_position = len(in_buf.text)
            _menu_atual()
            if app is not None:
                _schedule(app.invalidate)
            return True
        if item["tipo"] == "up":
            _menu_trocar_pasta(menu, str(item["alvo"]))
            return True
        if item["tipo"] == "dir":
            _menu_trocar_pasta(menu, str(item["alvo"]))
            return True
        in_buf.text = menu_linha(item, menu["modo"])
        in_buf.cursor_position = len(in_buf.text)
        _menu_fechar()
        return True

    # ----- layout: so a parte fixa (o resto e o historico do proprio terminal) --
    rule_top = Window(height=1, char="-", style="class:rule")

    def _altura_entrada():
        """Altura da janela de digitar em linhas DE TELA (nao em '\\n').

        Linha comprida quebra em varias linhas de tela: se a janela ficasse com
        a contagem de linhas logicas (1), o prompt_toolkit nao teria onde
        desenhar a continuacao e empurrava o texto para a esquerda, comendo o
        comeco da frase (reclamacao real: "a linha desaparece no canto direito").
        Cresce ate 8 linhas e nunca empurra a barra de baixo para fora da tela.
        """
        try:
            cols, rows = _term_size()
            visuais = linhas_de_tela(in_buf.text, cols - get_cwidth(t("sink.prompt")))
            try:                       # a area do palco come 5 linhas da tela
                ocupado = 5 if _palco_largo_visivel() else 0
            except Exception:          # noqa: BLE001 - primeira pintura
                ocupado = 0
            try:                       # o menu de @ e / tambem come linhas
                ocupado += _menu_altura()
            except Exception:          # noqa: BLE001 - primeira pintura
                pass
            return max(1, min(8, visuais, rows - 4 - ocupado))
        except Exception:  # noqa: BLE001 - desenho nunca derruba a tela
            return 1

    # wrap_lines=True: a linha de digitar QUEBRA embaixo em vez de rolar para a
    # esquerda. Precisa vir junto com a altura acima - so um dos dois nao basta
    # (com altura 1 o texto quebrado aparece cortado; sem a quebra ele sai da tela).
    input_win = Window(BufferControl(in_buf), height=_altura_entrada,
                       style="class:input", wrap_lines=True)

    # Rotulo da linha de digitar desenhado A CADA pintura: o /lingua troca
    # 'voce>' por 'you>'/'tu>' na mesma tela, sem reiniciar.
    prompt_win = Window(FormattedTextControl(lambda: [("", t("sink.prompt"))]),
                        dont_extend_width=True, height=1, style="class:input")
    input_row = VSplit([prompt_win, input_win])
    rule_bottom = Window(height=1, char="-", style="class:rule")

    def _largura() -> int:
        # Largura da JANELA do app (a mesma que o resto da tela usa), nunca a do
        # buffer do console: no Windows as duas divergem e a barra quebrava.
        try:
            return int(getattr(app, "output").get_size().columns)
        except Exception:  # noqa: BLE001 - antes do primeiro paint nao ha output
            return int(shutil.get_terminal_size().columns)

    def _footer_frags():
        return _status_text(state, _largura())

    footer_win = Window(FormattedTextControl(_footer_frags),
                        height=1, style="class:footer")

    # ----- palco: o caminho do pedido, so enquanto o TEO trabalha --------------
    palco_ligado = bool(cfg.get("palco", True))

    def _palco_frags() -> list:
        return palco.stage_lines(state, _largura(), time.time(),
                                 int(state.get("palco_frame") or 0))

    def _palco_visivel_agora() -> bool:
        """Ligado e com pedido em curso OU mostrando a entrega por 1,6s."""
        if state.get("simples"):
            return False   # tela simples: sem a trilha do pedido
        return palco.visivel(palco_ligado, state.get("fase"), bool(state["busy"]),
                             float(state.get("palco_hold") or 0), time.time())

    # A area do palco ABRE e FECHA: fica vazia fora do turno (era o pedido do
    # dono: "so abre o espaco acima do voce> para mostrar o processamento").
    # Quem mantem a barra de baixo na ultima linha da tela e o empurrao de cursor
    # do Windows (chat_core.empurrar_cursor_para_o_fim), nao uma area reservada.
    def _palco_largo_visivel() -> bool:
        return bool(_palco_visivel_agora() and _largura() >= palco.MIN_WIDTH)

    def _palco_curto_visivel() -> bool:
        return bool(_palco_visivel_agora() and _largura() < palco.MIN_WIDTH)

    palco_largo = ConditionalContainer(
        content=Window(FormattedTextControl(_palco_frags), height=5, style="class:palco"),
        filter=Condition(_palco_largo_visivel))
    palco_curto = ConditionalContainer(
        content=Window(FormattedTextControl(_palco_frags), height=1, style="class:palco"),
        filter=Condition(_palco_curto_visivel))

    # Menu de @ e / : fica entre o palco e a linha de digitar (some quando fecha).
    menu_win = ConditionalContainer(
        content=Window(FormattedTextControl(_menu_frags), height=_menu_altura,
                       style="class:palco"),
        filter=Condition(lambda: bool(state.get("menu"))))

    root = HSplit([rule_top, palco_largo, palco_curto, menu_win, input_row,
                   rule_bottom, footer_win])
    layout = Layout(root)

    kb = KeyBindings()

    def resolve_approval(raw_text: str) -> None:
        holder = state.get("approval")
        if holder is None:
            return
        if holder.get("free_text"):
            # Texto livre (assistente /configurar): o que foi digitado e a resposta;
            # Enter sozinho ou ESC fica com o padrao da pergunta.
            holder["choice"] = raw_text.strip() or holder.get("default", "")
        else:
            holder["choice"] = parse_approval_choice(
                raw_text, holder["codes"], holder.get("deny_code", "d"))
        state["approval"] = None
        holder["ev"].set()

    def request_stop_or_exit() -> None:
        """CTRL+C/ESC: cala a voz > nega licenca > para a resposta > fecha o TEO."""
        voz.parar()      # a voz nunca continua falando depois do pedido de parar
        holder = state.get("approval")
        if holder is not None:
            resolve_approval(holder.get("deny_code", "d"))
            emit(t("tui.cancelled"))
            return
        if state["busy"]:
            state["stop_hits"] += 1
            if state["stop_hits"] >= 2:
                app.exit()  # segunda pressao: saida de seguranca se algo travar
                return
            core.stop()
            emit(t("tui.stopping"))
            return
        if in_buf.text:
            in_buf.reset()
            return
        app.exit()

    def _pula_linha() -> None:
        """Insere uma quebra de linha no lugar de enviar a mensagem."""
        if state.get("approval") is not None:
            return  # menu/licenca pendente: ENTER resolve a escolha, nao o texto
        in_buf.insert_text("\n")

    @kb.add("c-j")
    def _ctrl_j(event):
        _pula_linha()          # Ctrl+J: funciona em qualquer terminal

    @kb.add("escape", "enter")
    def _alt_enter(event):
        _pula_linha()          # Alt+Enter: Linux/macOS com Meta; no cmd e tela cheia

    @kb.add("enter")
    def _enter(event):
        menu = _menu_atual()
        if menu is not None and _menu_escolher(menu):
            # ENTER escolheu/entrou no menu de @ e / (nao envia nada).
            return
        text = in_buf.text
        # Barra invertida no fim = continuar na linha de baixo (regra de shell),
        # que funciona em qualquer terminal - inclusive no cmd do Windows.
        if text.strip() and state.get("approval") is None and quer_continuar(text):
            in_buf.text = tira_barra_final(text) + "\n"
            in_buf.cursor_position = len(in_buf.text)
            return
        # guarda para as setas cima/baixo; saida nao entra (crianca nao pode
        # sem querer dar ENTER duas vezes e fechar o TEO)
        if text.strip() and i18n.canon(text.strip().lower().lstrip("/")) != "exit":
            in_buf.append_to_history()
        in_buf.reset()
        if state.get("approval") is not None:
            resolve_approval(text)
            return
        if state["busy"]:
            digitado = text.strip()
            if digitado and not digitado.startswith("/"):
                core.steer(digitado)  # estilo Hermes: o modelo recebe na proxima rodada
                emit(t("turn.echo", texto=digitado), style="voce")
                emit(t("tui.steer_hint"), style="cyan")
                return
            if digitado:
                in_buf.text = text  # comando / fica na linha, para enviar depois
                emit(t("tui.busy_cmd"))
                return
            emit(t("tui.busy_hint"))
            return
        if not text.strip():
            return
        # /tela: fecha a tela fixa e o cli abre o navegador (o nucleo nem ve a linha).
        # Fica depois do bloco de "busy": com turno rodando, comando nao entra.
        if tela.eh_troca_para_app(text):
            state["trocar"] = "app"
            if app is not None:
                _schedule(app.exit)
            return
        state["busy"] = True
        state["stop_hits"] = 0
        state["busy_since"] = time.time()   # a barra de baixo conta os segundos da espera
        state["tool"] = None
        # O palco e do PEDIDO ao agente/modelo. Comando de barra (/ajuda, /modelo),
        # menu de arquivo e /doctor nao passam pelo modelo: nao desenham a trilha.
        eh_pedido = not text.strip().startswith(("/", "@"))
        state["fase"] = "pedido" if eh_pedido else None
        state["tokens"] = None              # contador do turno anterior nao serve
        state["palco_hold"] = 0             # recolhimento do palco: turno novo manda
        state["rodada"] = 0                 # contador de rodadas do turno
        emit(t("turn.echo", texto=text), style="voce")  # eco na hora: a tela nunca fica muda

        def _worker():
            try:
                action = core.submit(text)
                if action == "exit":
                    _schedule(app.exit)
            except Exception as exc:  # noqa: BLE001 - UI nunca cai junto com o turno
                log_error(exc, "tela do TEO")   # traceback completo so no arquivo, nunca na tela
                emit(t("tui.crash"), style="yellow")
            finally:
                decorrido = time.time() - float(state.get("busy_since") or time.time())
                state["busy"] = False
                state["stop_hits"] = 0
                state["tool"] = None
                if not eh_pedido:
                    # Comando/menu: nada de palco depois de terminar.
                    state["fase"] = None
                    state["palco_hold"] = 0
                    if app is not None:
                        _schedule(app.invalidate)
                else:
                    # O palco fica 1,6s mostrando a entrega (e os tokens do ultimo
                    # pedido, que o servidor so informa no fim): sem esse respiro o
                    # numero chegaria junto com o recolhimento e nunca apareceria.
                    state["fase"] = "pronto"
                    alvo_recolha = time.time() + 1.6
                    state["palco_hold"] = alvo_recolha
                    if app is not None:
                        _schedule(app.invalidate)
                    # Turno demorado: a pessoa pode ter saido da frente. Som +
                    # aviso do sistema dizem que acabou (turno curto fica mudo).
                    if deve_avisar(decorrido, cfg):
                        _avisar(t("tui.done_title"),
                                t("tui.done_body", s=int(decorrido)))

                    def _recolhe(espera_ate=alvo_recolha) -> None:
                        time.sleep(1.7)
                        if state.get("palco_hold") == espera_ate and not state["busy"]:
                            state["fase"] = None
                            state["palco_hold"] = 0
                            if app is not None:
                                _schedule(app.invalidate)

                    threading.Thread(target=_recolhe, daemon=True).start()

        threading.Thread(target=_worker, daemon=True).start()

    @kb.add("c-c")
    def _ctrl_c(event):
        request_stop_or_exit()

    def _ditar_agora() -> None:
        """Tecla de ditado: mesma coisa que o /ditar, sem digitar comando.

        Quem nao enxerga nao pode depender de lembrar de um comando: a tecla faz
        o mesmo caminho (baixa o modelo na primeira vez, ouve, poe o texto na
        linha). Roda em thread como o ENTER, para a tela nao travar.
        """
        if state["busy"] or state.get("approval") is not None:
            return
        state["busy"] = True
        state["stop_hits"] = 0
        state["busy_since"] = time.time()
        state["tool"] = t("tui.listening")   # a barra de baixo diz "ouvindo Ns"
        state["tool_since"] = time.time()
        state["fase"] = None
        state["tokens"] = None
        state["palco_hold"] = 0

        def _worker() -> None:
            try:
                core.ditar()
            except Exception as exc:  # noqa: BLE001 - a tela nunca cai pelo ditado
                log_error(exc, "ditado pela tecla")
                emit(t("tui.crash"), style="yellow")
            finally:
                state["busy"] = False
                state["stop_hits"] = 0
                state["tool"] = None
                if app is not None:
                    _schedule(app.invalidate)

        threading.Thread(target=_worker, daemon=True).start()

    @kb.add("f2")
    def _f2(event):
        _ditar_agora()          # F2: falar em vez de digitar (qualquer tamanho)

    @kb.add(" ")
    def _espaco(event):
        # UM espaco e' espaco (inclusive no comeco da linha - e' o que permite
        # " /" abrir o navegador de pastas, como no Hermes). DOIS espacos seguidos
        # com a linha vazia comecam a ouvir: o atalho de acessibilidade continua na
        # tecla mais facil de achar, sem roubar o espaco normal de quem digita.
        agora = time.time()
        vazia = not in_buf.text.strip()
        if (state.get("approval") is None and vazia
                and agora - float(state.get("espaco_ts") or 0.0) < 0.7):
            if in_buf.text:
                in_buf.reset()      # tira o espaco que entrou na primeira batida
            state["espaco_ts"] = 0.0
            _ditar_agora()
            return
        state["espaco_ts"] = agora
        in_buf.insert_text(" ")

    @kb.add("escape")
    def _esc(event):
        # Menu aberto: ESC fecha. Limpa a linha SO' quando nela so' ha o gatilho
        # ("/" ou "@"); com texto antes ("veja /ho") o texto fica, senao a pessoa
        # perde o que escreveu por causa de um ESC.
        if state.get("menu"):
            gatilho = str((state.get("menu") or {}).get("gatilho") or "")
            _menu_fechar()
            if in_buf.text.strip() in ("", gatilho):
                in_buf.reset()
            return
        # ESC cala a VOZ e para/licenca/limpa linha, mas NUNCA fecha o app sozinho
        # (crianca apertando ESC por engano nao perde a conversa; fechar e CTRL+C).
        # Decisao de projeto: CTRL+C com a linha vazia SAI, entao nao serve para calar -
        # a tecla de calar e o ESC (o texto digitado fica, so a voz para).
        calava = voz.falando()
        voz.parar()
        if state.get("approval") is not None or state["busy"]:
            request_stop_or_exit()
        elif in_buf.text and not calava:
            in_buf.reset()

    @kb.add("c-d")
    def _eof(event):
        if not state["busy"] and not in_buf.text:
            app.exit()

    @kb.add("up")
    def _hist_up(event):
        menu = _menu_atual()
        if menu is not None:
            menu["cursor"] = menu_mover(menu["cursor"], len(menu["itens"]), -1)
            if app is not None:
                _schedule(app.invalidate)
            return
        in_buf.history_backward()  # linha anterior digitada (como no bash)

    @kb.add("down")
    def _hist_down(event):
        menu = _menu_atual()
        if menu is not None:
            menu["cursor"] = menu_mover(menu["cursor"], len(menu["itens"]), 1)
            if app is not None:
                _schedule(app.invalidate)
            return
        in_buf.history_forward()   # volta para a mais nova / rascunho atual

    @kb.add("@")
    def _gatilho_arquivo(event):
        # "@" com a linha VAZIA abre o menu de arquivos (setas). Com texto na
        # linha, e' o "@" normal (caminho no meio de uma frase).
        if in_buf.text or state.get("approval") is not None or state["busy"]:
            in_buf.insert_text("@")
            return
        in_buf.insert_text("@")
        _menu_abrir("arquivo")

    @kb.add("/")
    def _gatilho_barra(event):
        # "/" no COMECO da linha: menu de COMANDOS. "/" depois de texto (ou de um
        # espaco): navegador de PASTAS a partir da raiz - igual ao Hermes.
        if state.get("approval") is not None or state["busy"]:
            in_buf.insert_text("/")
            return
        vazia = not in_buf.text
        in_buf.insert_text("/")
        if vazia:
            _menu_abrir("comando")
            return
        if not in_buf.text.startswith("/") and palavra_caminho(in_buf.text) is not None:
            _menu_abrir("caminho")

    def _pinta_fundo() -> None:
        """Manda a cor de fundo para o terminal (OSC 11); ignorada se nao aceitar."""
        if app is None:
            return
        try:
            app.output.write_raw(tela.escape_fundo(tela.cor(cfg)))
            app.output.flush()
        except Exception as exc:  # noqa: BLE001 - cor e enfeite, nunca necessidade
            log_error(exc, "cor de fundo da abertura")

    def _start_ui() -> None:
        """Relogio do bonequinho + carga do historico das setas + boas-vindas.

        Tudo aqui ja roda DENTRO do loop do app (pre_run): timer via task de
        fundo (call_later em pre_run pega loop antigo), historico carregando
        na abertura, e o banner saindo pelo caminho normal de impressao.
        """
        async def spin() -> None:
            while True:
                await asyncio.sleep(0.3)
                if state["busy"]:
                    state["spin"] = (state["spin"] + 1) % 4
                    app.invalidate()

        _pinta_fundo()      # cor escolhida ANTES de a primeira tela desenhar
        app.create_background_task(spin())
        in_buf.load_history_if_not_yet_loaded()
        core.banner()      # boas-vindas + ajuda ja no historico do terminal
        core.print_ctx()   # medidor comeca na barra de baixo, sem esperar a 1a resposta
        # Windows: o console nao puxa o conteudo para o fim sozinho. Sem este
        # empurrao, o bloco "voce> + barra" nascia no MEIO da tela quando a
        # janela tinha acabado de maximizar (relato no Windows 10).
        empurrar_cursor_para_o_fim()
        core.check_update_on_start()   # uma vez, em segundo plano (versao nova?)
        core.aviso_scratch_on_start()  # rascunhos acima do tamanho combinado?

    app = Application(
        layout=layout,
        key_bindings=kb,
        full_screen=False,  # historico natural do terminal (rodinha/barra dele)
        style=Style.from_dict(tela.estilo_prompt(tela.cor(cfg))),
    )
    layout.focus(input_win)

    try:
        app.run(pre_run=_start_ui)
    except KeyboardInterrupt:
        # CTRL+C durante o desenho (ex.: texto gigante sendo quebrado) saia como
        # traceback na cara do usuario. Agora fecha limpo, como o /sair.
        pass
    finally:
        # Sair da tela cala a voz: nada de resposta falando num terminal ja fechado.
        voz.parar()
        # Devolve a cor de fundo do terminal (o TEO nao sequestra a janela).
        if tela.paleta(tela.cor(cfg)).get("bg"):
            tela.escrever(tela.RESET_FUNDO)
        # Se a pessoa fechou o app com uma pergunta/licenca pendente, devolve o
        # padrao dela (negar no menu, valor padrao no assistente) e libera o worker.
        holder = state.get("approval")
        if holder is not None:
            holder["choice"] = holder.get("deny_code", "d")
            holder["ev"].set()
    if state.get("trocar") == "app":
        return tela.TROCA_APP
    return 0


def compact_ctx(ctx: str, espaco: int) -> str:
    """Versao curta do medidor de contexto que ainda caiba em 'espaco' colunas.

    'contexto: 80% de 160000 chars (45.71k toks) (102 mensagens)' vira
    'ctx 80% de 160k (45.71k toks) (102 msg)'. Devolve '' quando nem o mais curto
    cabe: ai a barra mostra so o aviso, que e o que a pessoa precisa ler.
    """
    texto = str(ctx or "")
    m = re.match(r"(?:contexto|context): (\d+)% (?:de|of) (\d+) chars"
                 r"(?: \((~?[\d.]+[kM]?)(?: (?:de|of) ([\d.]+[kM]?))? toks\))?"
                 r" \((\d+) (?:mensagens|messages|mensajes)\)", texto)
    if not m:
        return texto if len(texto) <= espaco else ""
    pct, orcamento, toks, teto, msgs = (m.group(1), int(m.group(2)), m.group(3),
                                        m.group(4), m.group(5))
    base = (f"{orcamento // 1000}k" if orcamento >= 1000 and orcamento % 1000 == 0
            else str(orcamento))
    de, msg, toks_u = t("tui.of"), t("tui.msg"), t("tui.toks")
    candidatos = []
    if toks and teto:
        candidatos.append(f"ctx {pct}% {de} {base} ({toks}/{teto} {toks_u}) ({msgs} {msg})")
    if toks:
        candidatos.append(f"ctx {pct}% {de} {base} ({toks} {toks_u}) ({msgs} {msg})")
    candidatos.append(f"ctx {pct}% {de} {base} ({msgs} {msg})")
    if toks:
        candidatos.append(f"ctx {pct}% {de} {base} ({toks} {toks_u})")
    candidatos.extend([f"ctx {pct}% {de} {base}", f"ctx {pct}%"])
    for candidato in candidatos:
        if len(candidato) <= max(0, espaco):
            return candidato
    return ""


def _fundo_vivo(state: dict) -> list[int]:
    """Pids de tarefa_fundo ainda vivos (limpa os mortos)."""
    try:
        from bgh.tools import fundo as _fundo_mod
        vivos = _fundo_mod.pids_vivos()
    except Exception:  # noqa: BLE001 - rodape nunca derruba a tela
        return []
    state["fundo"] = vivos
    return vivos


def _status_text(state: dict, columns: int | None = None):
    """Barra de baixo: o aviso manda, o medidor cede espaco.

    Regra (pedido do usuario, medida no cliente): o aviso - rodando/parar,
    licenca pendente, teclas - NUNCA pode cair. O medidor de contexto e o
    primeiro a encolher (versao compacta) e, se ainda nao couber, sai da barra.
    A largura vem da JANELA do app: shutil.get_terminal_size pode devolver a
    largura do BUFFER do console no Windows, e cortar pela medida errada faz a
    linha quebrar em duas e a segunda metade desaparecer da tela.
    """
    holder = state.get("approval")
    if columns is None:
        columns = shutil.get_terminal_size().columns
    width = max(40, int(columns))

    def fit(txt: str) -> str:
        # a barra de baixo NUNCA pode embrulhar: cortamos com folga de 2 colunas
        return txt if len(txt) <= width - 2 else txt[:width - 3]

    if holder is not None:
        hot = holder.get("hot", t("tui.hot.license"))
        return [("class:footer.hot", fit(hot))]

    if state.get("menu"):
        # Menu de @ e / aberto: a barra ensina as teclas (setas, ENTER, ESC).
        return [("class:footer", fit(t("menu.hint")))]

    ctx = state.get("ctx") or ""
    if state["busy"]:
        # Espera vira numero visivel: 'rodando... 47s' + a ferramenta em andamento.
        # Sem isso, silencio na tela e lido como programa travado (reclamacao real).
        decorrido = int(time.time() - float(state.get("busy_since") or time.time()))
        pieces = [FRAMES[state["spin"]], t("tui.running", s=decorrido)]
        tool = state.get("tool")
        if tool and not state.get("simples"):
            tool_s = int(time.time() - float(state.get("tool_since") or time.time()))
            pieces.append(f"{tool} {tool_s}s")
        pieces.append(t("tui.stop_keys"))
        linha = " | ".join(pieces)
        if ctx:
            # Medidor so entra se caber inteiro: o aviso de parar e mais importante.
            medidor = compact_ctx(ctx, width - 3 - len(linha) - 3)
            if medidor:
                linha = f"{linha} | {medidor}"
        return [("class:footer.hot", fit(linha))]

    _fundo = _fundo_vivo(state)
    if _fundo:
        _pids_txt = ", ".join(str(x) for x in _fundo)
        base_longa = t("tui.footer_fundo", pids=_pids_txt, help=i18n.cmd("help"))
        base_curta = t("tui.footer_fundo_curta", pids=_pids_txt, help=i18n.cmd("help"))
    else:
        base_longa = t("tui.footer_long", help=i18n.cmd("help"))
        base_curta = t("tui.footer_short", help=i18n.cmd("help"))
    extra = state.get("ctx_extra") or ""
    medidor_longo = ctx
    if ctx and extra and len(ctx) + len(extra) + len(base_curta) + 3 <= width:
        medidor_longo = ctx + extra
    candidatos: list[str] = []
    if medidor_longo:
        candidatos.append(f"{medidor_longo} | {base_longa}")
        candidatos.append(f"{medidor_longo} | {base_curta}")
        curto = compact_ctx(ctx, width - 3 - len(base_curta) - 3)
        if curto:
            candidatos.append(f"{curto} | {base_curta}")
    candidatos.append(base_longa)
    candidatos.append(base_curta)
    # Primeira combinacao que cabe INTEIRA: nada de corte no meio de palavra nem
    # numero de contexto picado no fim da linha.
    escolhida = next((c for c in candidatos if len(c) <= width - 2), base_curta)

    # Contexto perto do limite: a barra fica na cor de alerta (amarelo) tambem
    # quando esta parada, no MESMO ponto em que a compactacao vai comecar.
    pct = state.get("ctx_pct") or 0
    hot = state.get("ctx_hot_pct") or 85
    estilo = "class:footer.hot" if pct >= hot else "class:footer"
    return [(estilo, fit(escolhida))]
