"""O canal Telegram: quem pode falar, o que volta e a licenca dentro do chat.

Nada aqui fala com a internet (isso mora em bot.py): este modulo e a parte que
da para testar sem rede e que o gateway usa para decidir.
"""

from __future__ import annotations

from .. import i18n
from ..comandos_barra import build_approval_options, parse_approval_choice
from ..i18n import t

# O Telegram corta mensagem acima de 4096 caracteres; o TEO divide em partes.
LIMITE_MENSAGEM = 4096


def _normal(chat_id) -> str:
    """'@111 ', ' 111' e 111 viram a MESMA coisa: '111'."""
    return str(chat_id or "").strip().lstrip("@").strip()


def pode_mandar(cfg: dict, chat_id) -> bool:
    """So o DONO e os chats da lista fechada. Sem dono cadastrado: ninguem.

    Falha fechada: chat fora da lista nunca passa, mesmo que o bot receba a
    mensagem (o bot recebe de qualquer um que achou o nome dele).
    """
    alvo = _normal(chat_id)
    if not alvo:
        return False
    dono = _normal(cfg.get("telegram_owner_chat_id"))
    if not dono:
        return False
    if alvo == dono:
        return True
    return alvo in {_normal(c) for c in (cfg.get("telegram_chats") or [])}


def eh_dono(cfg: dict, chat_id) -> bool:
    return _normal(chat_id) == _normal(cfg.get("telegram_owner_chat_id"))


def ler_update(atualizacao: dict) -> tuple[str, str] | None:
    """Extrai (chat_id, pedido literal) do update do Telegram.

    Devolve None quando nao ha nada util (figurinha, mensagem editada, resposta
    de enquete). FOTO e VOZ agora contam: a caption da foto/voz vira o pedido e
    o gateway anexa o arquivo pelo file_id (ver telegram/anexos.py). Foto/voz SEM
    caption tambem viram pedido ('' - o turno roda so com o anexo).
    """
    from .anexos import tipo_do_update

    if not isinstance(atualizacao, dict):
        return None
    msg = atualizacao.get("message")
    if not isinstance(msg, dict):
        return None
    tem_anexo = bool(tipo_do_update(msg))
    texto = str(msg.get("text") or msg.get("caption") or "").strip()
    if not tem_anexo and not texto:
        return None
    chat = msg.get("chat")
    if not isinstance(chat, dict) or chat.get("id") is None:
        return None
    return (_normal(chat["id"]), texto)


def anexo_da_mensagem(msg: dict) -> tuple[str, object]:
    """(tipo, arquivo) da foto ou voz; ('', '') se so texto.

    Foto devolve a LISTA de variantes (file_ids da melhor resolucao para a pior):
    quando uma expira no servidor, o TEO tenta a proxima em vez de falhar calado.
    Voz devolve um file_id unico.
    """
    from .anexos import tipo_do_update, file_ids_da_foto, file_id_de

    tipo = tipo_do_update(msg)
    if not tipo:
        return "", ""
    if tipo == "foto":
        ids = [fid for fid, _e in file_ids_da_foto(msg)]
        return tipo, ids
    file_id, _ext = file_id_de(msg)
    return tipo, file_id


_PEDIDO_AUDIO = (
        # Portugues do Brasil
        "em audio", "em áudio", "com audio", "fale a resposta", "fala a resposta", "manda audio", "mande audio", "envia audio",
        "leia em voz", "lea la respuesta", "me manda em audio", "manda o audio",
        "manda a audio", "mande o audio", "envie o audio", "audio da resposta",
        "áudio da resposta", "por favor fale", "quer ouvir", "quiere escuchar", "quero ouvir",
        "manda como audio", "envia como audio", "voz",
        # Ingles
        "in audio", "by voice", "read it out loud", "read aloud", "speak the answer",
        "send voice", "voice message", "voice reply", "voice note", "audio response", "reply with voice",
        "please speak", "talk to me",
        # Espanhol
        "en audio", "lee la respuesta", "habla la respuesta", "manda el audio",
        "mandame el audio", "envia el audio", "respuesta en audio", "audio de la respuesta",
        "por favor habla", "quiero escuchar"
    )


def pede_audio(pedido: str) -> bool:
    """O pedido quer a resposta FALADA? Palavras-chave simples nos 3 idiomas.

    Nao e parser de comando: e so uma checagem de intencao para o gateway mandar
    a mesma resposta como VOZ depois do texto.
    """
    s = str(pedido or "").lower()
    return any(f in s for f in _PEDIDO_AUDIO)


def opcoes_de_licenca(allow_always: bool) -> tuple[list[str], list[str]]:
    """As mesmas opcoes do menu da tela (1 desta vez, 2 nesta conversa, ...)."""
    return build_approval_options(allow_always)


def escolha_de_licenca(resposta: str, allow_always: bool) -> str:
    """A pessoa responde o NUMERO no chat; algo que nao e numero nega."""
    _opcoes, codigos = build_approval_options(allow_always)
    return parse_approval_choice(resposta, codigos, default="d")


def mensagem_de_licenca(label: str, detail: str, allow_always: bool) -> str:
    """O texto numerado enviado no chat do dono (igual ao da tela fixa)."""
    opcoes, _codigos = build_approval_options(allow_always)
    linhas = [t("tg.licenca.titulo"), label]
    for ln in str(detail).splitlines()[:8]:
        if ln.strip():
            linhas.append("   " + ln.strip())
    for i, opt in enumerate(opcoes, start=1):
        linhas.append(f"[{i}] {opt}")
    linhas.append(t("tg.licenca.pergunta"))
    return "\n".join(linhas)


def partes_de(texto: str) -> list[str]:
    """Divide a resposta em partes que cabem no Telegram (sem cortar no meio de linha)."""
    corpo = str(texto or "").strip()
    if not corpo:
        return [t("tg.sem_texto")]
    partes: list[str] = []
    restante = corpo
    while len(restante) > LIMITE_MENSAGEM:
        corte = restante.rfind("\n", 0, LIMITE_MENSAGEM)
        if corte <= 0:
            corte = LIMITE_MENSAGEM
        partes.append(restante[:corte])
        restante = restante[corte:].lstrip("\n")
    if restante:
        partes.append(restante)
    return partes


# ---------------------------------------------------------------------------
# O que o CHAT resolve sozinho (sem chamar o modelo)
# ---------------------------------------------------------------------------
# Regra anti-bagunca (pedido do dono em 16/12): existe UMA tabela de comandos,
# a HELP_SECTIONS de bgh/i18n.py, que a tela fixa, a webapp e o Telegram usam.
# Nada aqui monta uma lista paralela: o que muda e que o chat nao tem teclado,
# entao as linhas de gesto (Ctrl+C, F2, roda do mouse) nao entram na ajuda dele.

def linhas_da_ajuda() -> list[str]:
    """Os comandos, montados da MESMA tabela que a tela desenha (i18n.help_table).

    Anti-bagunca: nao existe lista paralela do Telegram. A unica triagem e' por
    natureza da linha:
    - linha que nao comeca com "/" e gesto de teclado (CTRL+C, F2, Ctrl+J, roda):
      no chat do telefone nao existe teclado, entao ela sai;
    - o grupo "atalhos rapidos" (a barra que abre menu com setas, /ls de pasta) e
      naveguacao da TELA e vira ruído no telefone: o proprio /ajuda faz no chat o
      que a barra faz na tela, entao o grupo todo sai.
    """
    atalhos_tela = i18n.t("help.h.quick")
    linhas: list[str] = []
    for cabecalho, pares in i18n.help_table():
        if cabecalho == atalhos_tela:
            continue
        alvos = [(c, d) for c, d in pares if str(c).startswith("/")]
        if not alvos:
            continue
        linhas.append(cabecalho)
        largura = max(len(str(c)) for c, _ in alvos) + 1
        for comando, descricao in alvos:
            linhas.append((str(comando).ljust(largura) + str(descricao)).rstrip())
    return linhas


def ajuda_do_chat() -> str:
    """A lista pronta para o chat, com a nota do que ainda so' a tela faz."""
    linhas = linhas_da_ajuda()
    linhas.append("")
    linhas.append(t("tg.ajuda.nota"))
    return chr(10).join(linhas)


def resposta_de_comando(pedido: str) -> str | None:
    """Texto que o gateway devolve na hora, ou None (ai o pedido vai ao modelo).

    Reconhece pelo MESMO i18n.canon da barra: /ajuda, /help e /ayuda sao o mesmo
    comando em qualquer idioma de tela (quem troca de idioma nao perde os dedos).
    """
    texto = str(pedido or "").strip()
    if not texto.startswith("/"):
        return None
    primeiro = texto[1:].split()[0].lower() if len(texto) > 1 else ""
    if not primeiro:
        # So' a barra: na tela isso abre o menu; no chat devolve a mesma lista.
        return ajuda_do_chat()
    if i18n.canon(primeiro) == "help":
        return ajuda_do_chat()
    if i18n.canon(primeiro) == "new":
        # /nova zera a conversa do chat (arquivando a anterior em ~/.bgh/sessoes/).
        # O Agent exige (cfg, llm, gate): sem o gate ele nao nasce - e' por isso
        # que a primeira versao falhava calada e o /nova nunca zerava.
        try:
            from bgh.agent import Agent as _Agent_mod
            from bgh.approvals import Gate as _Gate_mod
            from bgh.llm import LLM as _LLM_mod
            from bgh.config import load_config as _load_cfg
            cfg_zero = dict(_load_cfg())
            cfg_zero["lang"] = "pt"
            agent_tmp = _Agent_mod(cfg_zero, _LLM_mod(cfg_zero), _Gate_mod(cfg_zero, None))
            agent_tmp.new_session()
            return t("tg.nova_ok")
        except Exception:
            pass  # falha silenciosa: usuario nao precisa saber erro interno
    return None
