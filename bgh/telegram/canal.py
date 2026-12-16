"""O canal Telegram: quem pode falar, o que volta e a licenca dentro do chat.

Nada aqui fala com a internet (isso mora em bot.py): este modulo e a parte que
da para testar sem rede e que o gateway usa para decidir.
"""

from __future__ import annotations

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

    Devolve None quando nao ha texto (figurinha, foto, mensagem editada, resposta
    de enquete): isso nunca vira pedido para o modelo.
    """
    if not isinstance(atualizacao, dict):
        return None
    msg = atualizacao.get("message")
    if not isinstance(msg, dict):
        return None
    texto = str(msg.get("text") or "").strip()
    if not texto:
        return None
    chat = msg.get("chat")
    if not isinstance(chat, dict) or chat.get("id") is None:
        return None
    return (_normal(chat["id"]), texto)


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
