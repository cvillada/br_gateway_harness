"""Fala com a API do Telegram em HTTP puro (requests, que o projeto ja usa).

Sem biblioteca de bot: o TEO usa getUpdates (long polling) e sendMessage. Isso
mantem o pacote leve (o binario do TEO nao ganha dependencia nova) e da para
testar trocando o atributo `requests` por um fake - como o updater ja faz.

Regra de ouro do gateway: ele fica OCISO. O long polling deixa o servidor do
Telegram segurando a conexao; nenhuma repeticao local de segundo em segundo.
Erro de rede nunca derruba nada: devolve (nada lido, aviso curto) e o proximo
ciclo tenta de novo.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import requests  # modulo do projeto; os testes trocam este atributo por um fake

from ..i18n import t

from ..config import BGH_HOME
from .config import mascarar

API = "https://api.telegram.org/bot"
OFFSET_PATH = BGH_HOME / "telegram" / "offset.txt"

# O servidor segura a conexao aberto este tanto de tempo (segundos). Menor que
# isso viraria repeticao local (o que o dono nao quer: gateway ocioso).
LONG_POLL_S = 25
_TIMEOUT_REDE = LONG_POLL_S + 10


def _base(cfg: dict) -> str:
    return API + str(cfg.get("telegram_bot_token") or "").strip() + "/"


def url_log(cfg: dict) -> str:
    """A URL como pode aparecer em log: sem a chave inteira."""
    return API + mascarar(cfg.get("telegram_bot_token") or "") + "/"


def ler_offset() -> int:
    try:
        return int(OFFSET_PATH.read_text(encoding="utf-8").strip() or "0")
    except (OSError, ValueError):
        return 0


def salvar_offset(update_id: int) -> None:
    """Guarda 'ultimo lido + 1': o Telegram devolve de novo tudo depois disso."""
    try:
        OFFSET_PATH.parent.mkdir(parents=True, exist_ok=True)
        OFFSET_PATH.write_text(str(int(update_id) + 1), encoding="utf-8")
    except OSError:
        pass


def ler_updates(cfg: dict) -> tuple[list[dict], str]:
    """Um ciclo de long polling. Devolve (updates, aviso) - aviso vazio se deu certo.

    Nunca lanca excecao: sem internet, sem chave ou servidor ocupado, devolve
    ([], motivo_curto) e o gateway segue vivo.
    """
    token = str(cfg.get("telegram_bot_token") or "").strip()
    if not token:
        return [], t("tg.sem_chave")
    params = {"timeout": LONG_POLL_S}
    offset = ler_offset()
    if offset:
        params["offset"] = offset
    try:
        resposta = requests.get(_base(cfg) + "getUpdates", params=params,
                                timeout=_TIMEOUT_REDE)
        resposta.raise_for_status()
        corpo = resposta.json()
    except Exception as exc:  # noqa: BLE001 - o gateway nunca cai por rede
        return [], _motivo_curto(exc, token)
    if not corpo.get("ok"):
        return [], _motivo_curto(corpo.get("description") or "recusado", token)
    updates = [u for u in (corpo.get("result") or []) if isinstance(u, dict)]
    if updates:
        salvar_offset(max(int(u.get("update_id") or 0) for u in updates))
    return updates, ""


def chats_recentes(cfg: dict) -> tuple[list[dict], str]:
    """Quem ja falou com este bot - serve para a pessoa DESCOBRIR o proprio chat_id.

    Leitura CURTA (timeout de 3s, nao long poll) e sem gravar offset: a mensagem
    continua disponivel para o gateway tratar depois. Assim descobrir o numero do
    chat nunca engole um pedido nem deixa o bot mudo.
    """
    token = str(cfg.get("telegram_bot_token") or "").strip()
    if not token:
        return [], t("tg.sem_chave")
    try:
        resposta = requests.get(_base(cfg) + "getUpdates",
                                params={"timeout": 3}, timeout=15)
        resposta.raise_for_status()
        corpo = resposta.json()
    except Exception as exc:  # noqa: BLE001
        return [], _motivo_curto(exc, token)
    if not corpo.get("ok"):
        return [], _motivo_curto(corpo.get("description") or "recusado", token)
    updates = [u for u in (corpo.get("result") or []) if isinstance(u, dict)]
    return chats_vistos(updates), ""


def chats_vistos(updates: list[dict]) -> list[dict]:
    """Quem mandou mensagem nesta leitura: {chat_id, nome}. O passo que entrega
    o chat_id do dono quando a pessoa aperta /start no bot."""
    vistos: list[dict] = []
    vistos_ids: set[str] = set()
    for u in updates:
        msg = u.get("message") or u.get("channel_post") or {}
        chat = msg.get("chat") or {}
        cid = str(chat.get("id") or "").strip()
        if not cid or cid in vistos_ids:
            continue
        vistos_ids.add(cid)
        quem = msg.get("from") or {}
        vistos.append({"chat_id": cid,
                       "nome": str(quem.get("first_name") or chat.get("title") or "")})
    return vistos


def enviar(cfg: dict, chat_id: str, texto: str) -> tuple[bool, str]:
    """Manda a resposta no chat, dividida nas partes que o Telegram aceita."""
    from .canal import partes_de

    token = str(cfg.get("telegram_bot_token") or "").strip()
    if not token:
        return False, t("tg.sem_chave")
    total = 0
    for parte in partes_de(texto):
        try:
            resposta = requests.post(_base(cfg) + "sendMessage",
                                     data={"chat_id": str(chat_id),
                                           "text": parte,
                                           "disable_web_page_preview": "true"},
                                     timeout=30)
            resposta.raise_for_status()
            corpo = resposta.json()
        except Exception as exc:  # noqa: BLE001
            return False, _motivo_curto(exc, token)
        if not corpo.get("ok"):
            return False, _motivo_curto(corpo.get("description") or "recusado", token)
        total += 1
    return True, str(total) + " parte(s) enviada(s)"


# ---------------------------------------------------------------------------
# O indicador "Digitando..." no topo do chat
# ---------------------------------------------------------------------------
# O Telegram mostra "Digitando..." por cerca de 5 segundos e depois apaga sozinho.
# Sem renovaao, um turno de 30 segundos ficava com o topo morto e a resposta
# surgia do nada (o que o dono relatou). Quem renova e o gateway: a cada
# ferramenta que o turno executa e, no minimo, a cada _DIGITANDO_RENOVA_S.
_DIGITANDO_RENOVA_S = 4


def enviar_arquivo(cfg: dict, chat_id: str, caminho, campo: str = "voice",
                   ogg: bool = False) -> tuple[bool, str]:
    """Manda um arquivo (voz ou foto) no chat. Devolve (ok, aviso).

    Usado pela resposta em AUDIO do pedido ('fale a resposta'): o Telegram mostra
    a bolha verde de voz quando o campo e 'voice' com OGG/Opus.
    """
    token = str(cfg.get("telegram_bot_token") or "").strip()
    if not token:
        return False, t("tg.sem_chave")
    try:
        with open(caminho, "rb") as fh:
            conteudo = fh.read()
        nome = Path(str(caminho)).name
        tipo = "audio/ogg" if str(nome).endswith(".ogg") else "application/octet-stream"
        endpoint = "sendVoice" if campo == "voice" else "sendPhoto"
        resposta = requests.post(_base(cfg) + endpoint,
                                 data={"chat_id": str(chat_id)},
                                 files={campo: (nome, conteudo, tipo)},
                                 timeout=60)
        resposta.raise_for_status()
        corpo = resposta.json()
    except Exception as exc:  # noqa: BLE001
        return False, _motivo_curto(exc, token)
    if not corpo.get("ok"):
        return False, _motivo_curto(corpo.get("description") or "recusado", token)
    return True, "arquivo enviado"


def digitando(cfg: dict, chat_id: str) -> tuple[bool, str]:
    """Manda o 'Digitando...' no chat. Nunca lanca: falha de rede vira aviso curto.

    Devolve (True, '') quando o indicador chegou. False significa apenas que o
    indicador nao apareceu - o pedido continua rodando do mesmo jeito.
    """
    token = str(cfg.get("telegram_bot_token") or "").strip()
    if not token:
        return False, t("tg.sem_chave")
    try:
        resposta = requests.post(_base(cfg) + "sendChatAction",
                                 data={"chat_id": str(chat_id), "action": "typing"},
                                 timeout=_TIMEOUT_REDE)
        resposta.raise_for_status()
        corpo = resposta.json()
    except Exception as exc:  # noqa: BLE001 - indicador e apoio, nunca derruba o turno
        return False, _motivo_curto(exc, token)
    if not corpo.get("ok"):
        return False, _motivo_curto(corpo.get("description") or "recusado", token)
    return True, ""


def testar_conexao(cfg: dict) -> tuple[str, str]:
    """getMeu: confirma a chave e devolve o NOME do bot (a pessoa reconhece o dela)."""
    token = str(cfg.get("telegram_bot_token") or "").strip()
    if not token:
        return "", t("tg.sem_chave")
    try:
        resposta = requests.get(_base(cfg) + "getMe", timeout=20)
        resposta.raise_for_status()
        corpo = resposta.json()
    except Exception as exc:  # noqa: BLE001
        return "", _motivo_curto(exc, token)
    if not corpo.get("ok"):
        return "", _motivo_curto(corpo.get("description") or "chave recusada", token)
    dados = corpo.get("result") or {}
    return str(dados.get("username") or dados.get("first_name") or ""), ""


# O que a excecao do requests costuma trazer dentro: a URL COMPLETA, com a chave
# do bot no meio (o caminho e /bot<chave>/getUpdates). Nenhum fragmento desse pode
# chegar na tela nem no log - por isso o scrub roda ANTES de montar qualquer frase.
_CITACAO = chr(34)
_SEGREDO_RXES = (
    re.compile(r"bot\d+:[A-Za-z0-9_\-]+"),           # o caminho /bot<chave>
    re.compile(r"https?://\S+"),                      # URL inteira
    re.compile(r"[\w.-]*telegram\.org[\w./:%-]*"),   # o host da API
    re.compile(r"/bot" + r"[^\s" + _CITACAO + "]*"),  # qualquer resto do caminho
)

# Erro de rede dos libcs de HTTP: sempre jargao interno, nunca serve para a pessoa.
_JARGAO_REDE = ("connectionpool", "max retries", "newconnectionerror", "urLError",
                "connectionerror", "timed out", "timeout", "errno", "ssl",
                "getupdates", "sendmessage", "getme", "port=443")


# Codigo HTTP que o servidor do Telegram devolve -> frase da pessoa.
# 401/400/403/404 na API do Telegram quase sempre significam a mesma coisa na
# pratica: a CHAVE colada nao vale (digitada errada, apagada pelo BotFather).
# 5xx e o contrario: o problema e do lado deles, e a chave da pessoa NAO e citada.
_HTTP_CHAVE = (400, 401, 403, 404)
# 409 e outra coisa, e a frase certa evita caça errada: o Telegram so deixa UM
# leitor por bot. Dois gateways ligados ao mesmo tempo (ou uma sonda aberta)
# travam a leitura - nao e a internet da pessoa nem a chave dela.
_HTTP_CONFLITO = (409,)
_CODIGO_HTTP_RX = re.compile(r"\b([45]\d\d)\b")


def _codigo_http(texto: str) -> int:
    achado = _CODIGO_HTTP_RX.search(texto)
    return int(achado.group(1)) if achado else 0


def _motivo_curto(algo, token: str = "") -> str:
    """Um motivo curto e HUMANO para a tela/log, sem URL e sem chave.

    Primeiro apaga qualquer fragmento da chave; depois traduz o que sobrou:
    codigo HTTP vira frase do catalogo, jargao de biblioteca vira frase do
    catalogo, e o resto (curto) e aproveitado porque pode ser util.
    """
    texto = " ".join(str(algo or "").split())
    codigo = _codigo_http(texto)
    if token:
        texto = texto.replace(token, "")
    for rx in _SEGREDO_RXES:
        texto = rx.sub("", texto)
    texto = re.sub(r"[(),]{2,}", "", texto).strip(" :,()/")
    texto = re.sub(r"\s{2,}", " ", texto)
    baixo = texto.lower()
    if codigo in _HTTP_CONFLITO:
        return t("tg.conflito_leitor")
    if codigo in _HTTP_CHAVE:
        return t("tg.chave_ruim")
    if codigo >= 500:
        return t("tg.servidor_ocupado")
    if not texto or any(j in baixo for j in _JARGAO_REDE):
        return t("tg.falha_rede")
    return texto[:160]
