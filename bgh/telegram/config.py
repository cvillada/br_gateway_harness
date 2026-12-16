"""Configuracao do Telegram dentro do config.json (a mesma politica da api_key).

Tres chaves:
  telegram_bot_token        - a chave que o @BotFather entrega
  telegram_owner_chat_id    - o chat de QUEM MANDA no bot (o dono)
  telegram_chats            - lista FECHADA dos chats aceitos (sempre inclui o dono)

Assim como a api_key, o arquivo e gravado com permissao de dono apenas (600) e a
chave nunca sai inteira na tela: quem confere ve a mascara de config.mascarar().
"""

from __future__ import annotations

import json
import os
import stat

from ..config import CONFIG_PATH, load_config, save_config

CHAVES = ("telegram_bot_token", "telegram_owner_chat_id", "telegram_chats")


def load_config_tg() -> dict:
    """O config do TEO ja com as tres chaves do Telegram presentes (nunca ausentes)."""
    return configurador(load_config())


def mascarar(valor: str) -> str:
    """A chave como a tela pode mostrar: comeco, pontinhos e fim.

    Curta de proposito (cabe em qualquer rodape) e nunca vazia: a pessoa poderia
    achar que nao ha nada cadastrado. O tamanho real sai em tamanho_da_chave().
    """
    texto = str(valor or "")
    if not texto:
        return "(nada cadastrado)"
    if len(texto) <= 8:
        return texto[:2] + "..."
    return texto[:4] + "..." + texto[-2:]


def tamanho_da_chave(valor: str) -> int:
    """Quantos caracteres a chave tem (a tela mostra isso no lugar da chave)."""
    return len(str(valor or ""))


def configurador(cfg: dict | None = None) -> dict:
    cfg_uso = dict(cfg if cfg is not None else load_config())
    cfg_uso.setdefault("telegram_bot_token", "")
    cfg_uso.setdefault("telegram_owner_chat_id", "")
    cfg_uso.setdefault("telegram_chats", [])
    return cfg_uso


def esta_configurado(cfg: dict) -> bool:
    """True quando ha chave de bot E um dono (sem dono, o bot fica mudo)."""
    return bool(str(cfg.get("telegram_bot_token") or "").strip()) and bool(
        str(cfg.get("telegram_owner_chat_id") or "").strip())


def configurar(cfg: dict, token: str, owner_chat_id: str,
               chats: list[str] | None = None) -> dict:
    """Grava as tres chaves do Telegram SEM tocar em nenhuma outra chave.

    chat_id do dono entra na lista de aceitos mesmo que a pessoa esqueca dele.
    Devolve o config ja salvo.
    """
    novo = dict(cfg)
    owner = str(owner_chat_id or "").strip()
    lista = [str(c).strip() for c in (chats or []) if str(c).strip()]
    if owner and owner not in lista:
        lista.insert(0, owner)
    novo["telegram_bot_token"] = str(token or "").strip()
    novo["telegram_owner_chat_id"] = owner
    novo["telegram_chats"] = lista
    save_config(novo)
    return novo


def apagar(cfg: dict) -> dict:
    """Desliga o Telegram: apaga SO as tres chaves dele; o provedor segue igual."""
    novo = dict(cfg)
    novo["telegram_bot_token"] = ""
    novo["telegram_owner_chat_id"] = ""
    novo["telegram_chats"] = []
    save_config(novo)
    return novo


def resumo(cfg: dict) -> dict:
    """O que a tela pode mostrar: estado, dono e a chave mascarada."""
    return {
        "ativo": esta_configurado(cfg),
        "dono": str(cfg.get("telegram_owner_chat_id") or ""),
        "chats": list(cfg.get("telegram_chats") or []),
        "chave": mascarar(cfg.get("telegram_bot_token") or ""),
        "caracteres": tamanho_da_chave(cfg.get("telegram_bot_token") or ""),
    }
