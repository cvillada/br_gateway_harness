"""Comandos da barra (/): parser e ajuda - as pecas que as TELAS leem.

Separado do nucleo (chat_core.py) na Fatia 3 do item 3 (revisao de 08/12):
a logica de turno continua no chat_core; aqui ficam so' funcoes puras, sem
rede nem modelo, usadas pela tela fixa, pela webapp e pelos testes. MOVER nao
muda comportamento: submit() responde igual ao mesmo codigo de antes.
"""

from . import i18n
from .config import DEFAULT_TEMPERATURE
from .i18n import t

PURPLE = "#af87ff"   # roxo suave dos comandos na ajuda (mesma cor do chat_core)


def help_lines() -> list[list]:
    """Ajuda em pedacos: o COMANDO em roxo suave, a explicacao na cor normal.

    O conteudo (tres idiomas lado a lado) mora em bgh/i18n.py; aqui so o desenho.
    """
    out: list[list] = []
    for header, pairs in i18n.help_table():
        out.append([(header, None)])
        width = max(len(c) for c, _ in pairs) + 3
        for comando, desc in pairs:
            color = PURPLE if comando.startswith(("/", "@")) else None
            out.append([(f"  {comando:<{width}}", color), (desc, None)])
        out.append([("", None)])
    return out


def build_approval_options(allow_always: bool) -> tuple[list[str], list[str]]:
    """Menu numerico simples para o usuario; por dentro mapeia para o fluxo Hermes o/s/a/d."""
    options = [t("common.approve_once"), t("common.approve_conv")]
    codes = ["o", "s"]
    if allow_always:
        options.append(t("common.approve_always"))
        codes.append("a")
    options.append(t("common.cancel"))
    codes.append("d")
    return options, codes


def parse_approval_choice(raw: str, codes: list[str], default: str = "d") -> str:
    """Numero digitado vira o codigo; Enter sozinho ou algo invalido = 'default' (falha fechada)."""
    raw = (raw or "").strip()
    if raw.isdigit() and 1 <= int(raw) <= len(codes):
        return codes[int(raw) - 1]
    return default


def parse_budget(raw: str) -> int | None:
    """Aceita '65000', '65k', '65.000', '65 mil' e devolve o numero de caracteres.

    None quando nao e numero ou esta fora do intervalo util (8000 a 1000000).
    """
    texto = str(raw or "").strip().lower().replace(" ", "")
    if not texto:
        return None
    multiplicador = 1
    for sufixo in ("mil", "k"):
        if texto.endswith(sufixo):
            multiplicador = 1000
            texto = texto[: -len(sufixo)]
            break
    texto = texto.replace(".", "").replace(",", "")
    if not texto.isdigit():
        return None
    valor = int(texto) * multiplicador
    return valor if 8000 <= valor <= 1000000 else None
def parse_teto(raw: str) -> int | None:
    """Passos por pedido: 0 = sem limite; 1 a 1000. None = nao entendi.

    Palavra tambem vale ("sem", "ilimitado", "off"...), porque quem digita pode ser
    crianca ou pessoa idosa: o comando nao pode exigir que ela saiba o numero certo.
    """
    texto = str(raw or "").strip().lower().replace(" ", "")
    if not texto:
        return None
    for palavra in ("sem", "semlimite", "ilimitado", "infinito", "off", "none",
                    "unlimited", "sin", "sinlimite", "sempre"):
        if texto == palavra:
            return 0
    texto = texto.replace(".", "").replace(",", "")
    if not texto.isdigit():
        return None
    valor = int(texto)
    return valor if 0 <= valor <= 1000 else None


def parse_temperatura(raw: str) -> float | None:
    """Temperatura do modelo: 0 a 2. None = nao entendi.

    0 = sempre a mesma resposta (greedy); 0.3 e o padrao de fabrica; acima de 2
    nenhum servidor aceita. Palavra tambem vale ("padrao", "default"), porque quem
    digita pode querer desfazer sem lembrar o numero.
    """
    texto = str(raw or "").strip().lower().replace(" ", "")
    if not texto:
        return None
    for palavra in ("padrao", "default", "normal"):
        if texto == palavra:
            return DEFAULT_TEMPERATURE
    texto = texto.replace(",", ".")
    try:
        valor = float(texto)
    except ValueError:
        return None
    if valor != valor or valor in (float("inf"), float("-inf")):   # NaN/inf
        return None
    return valor if 0.0 <= valor <= 2.0 else None
