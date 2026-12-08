"""Imagem gerada na maquina do usuario: dois destinos, cada um com um papel.

Regra decidida pelo dono do projeto (08/12/2026):

- ENTREGA  ~/Documentos/imagens/  -> o que a pessoa pega com a mao. Mesma logica do
  make_document (que salva em ~/Documentos). Nada daqui e apagado pelo /limpar.
- RASCUNHO ~/.bgh/scratch/imagens/ -> o que so' o modelo olha (correcao, teste,
  miniatura). Entra no /limpar e no aviso de tamanho da pasta, porque rascunho e
  descartavel por definicao.

Imagem gerada NAO vai para a pasta do instalador do TEO nem para a raiz do home.

A porta de imagens desta maquina e' a API OpenAI-compativel por cima do ComfyUI
(openai_images_comfy.py, medida em 06/12/2026: 9,8 s com o modelo quente). O endereco
fica no config ("imagens_url"), entao o TEO funciona em qualquer maquina que tenha
uma porta /v1/images/generations.
"""

import base64
import datetime
import re
from pathlib import Path

import requests

from ..config import SCRATCH_DIR, ensure_dirs
from ..i18n import t
from .documents import _slug, documents_dir

SPEC = {
    "type": "function",
    "function": {
        "name": "gerar_imagem",
        "description": (
            "Gera uma imagem na maquina do usuario e devolve o CAMINHO ABSOLUTO do "
            "PNG. destino='entrega' salva em ~/Documentos/imagens (o arquivo fica para "
            "a pessoa pegar); destino='rascunho' salva em ~/.bgh/scratch/imagens (para "
            "voce mesmo ver ou refazer, e e apagado pelo /limpar). Se a porta de "
            "imagens nao estiver no ar, a resposta diz o que subir - nao invente "
            "imagem nem diga que gerou."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string",
                           "description": "O que desenhar (descricao clara, em portugues)"},
                "tamanho": {"type": "string",
                            "description": "Largura x altura (padrao 768x768; ex.: 512x512, 1024x1024)"},
                "destino": {"type": "string", "enum": ["entrega", "rascunho"],
                            "description": ("Padrao 'entrega' (Documentos/imagens). "
                                            "'rascunho' so quando a imagem e etapa do trabalho")},
            },
            "required": ["prompt"],
        },
    },
}

# Endereco da porta de imagens desta maquina (ComfyUI Z-Image turbo via shim OpenAI).
IMAGENS_URL_PADRAO = "http://127.0.0.1:8190/v1"
TAMANHO_PADRAO = "768x768"
# A primeira geracao carrega o modelo no VRAM (medido: 57,9 s) e as seguintes sao
# rapidas (9,8 s). O teto fica acima da primeira para o turno nao quebrar.
TIMEOUT_PADRAO_S = 180
MAX_PNG_BYTES = 40 * 1024 * 1024   # 40 MB: acima disso algo saiu errado da fila


def entrega_dir() -> Path:
    """Pasta de ENTREGA: Documentos/imagens (nunca na raiz do home)."""
    pasta = documents_dir() / "imagens"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def rascunho_dir() -> Path:
    """Pasta de RASCUNHO: dentro do scratch, entao o /limpar alcanca."""
    ensure_dirs()
    pasta = SCRATCH_DIR / "imagens"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _nome(prompt: str) -> str:
    """Nome legivel: data + inicio do pedido. Duas geracoes nao se atropelam."""
    dia = datetime.datetime.now().strftime("%Y-%m-%d")
    return f"{dia}-{_slug(prompt)[:60] or 'imagem'}.png"


def _tamanho(texto) -> str:
    """'768x768' validado; qualquer coisa estranha volta para o padrao."""
    bruto = str(texto or "").strip().lower().replace(" ", "").replace("*", "x")
    if re.fullmatch(r"\d{3,4}x\d{3,4}", bruto):
        largura, altura = (int(n) for n in bruto.split("x"))
        if 256 <= largura <= 2048 and 256 <= altura <= 2048:
            return f"{largura}x{altura}"
    return TAMANHO_PADRAO


def _gerar(url: str, prompt: str, tamanho: str, timeout: float) -> bytes:
    """Chama /v1/images/generations e devolve os bytes do PNG (b64 decodificado)."""
    resposta = requests.post(
        url.rstrip("/") + "/images/generations",
        json={"prompt": prompt, "size": tamanho, "n": 1},
        timeout=timeout,
    )
    if resposta.status_code != 200:
        raise RuntimeError(t("img.server_error", status=resposta.status_code,
                             corpo=resposta.text[:200]))
    dados = resposta.json()
    b64 = ((dados.get("data") or [{}])[0]).get("b64_json")
    if not b64:
        raise RuntimeError(t("img.no_image"))
    return base64.b64decode(b64)


def gerar_imagem(args: dict, ctx) -> str:
    """Ferramenta: gera o PNG e devolve o caminho absoluto onde ele ficou."""
    prompt = str(args.get("prompt") or "").strip()
    if len(prompt) < 3:
        return t("img.bad_prompt")
    cfg = getattr(ctx, "cfg", None) or {}
    url = str(cfg.get("imagens_url") or IMAGENS_URL_PADRAO)
    timeout = float(cfg.get("imagens_timeout_s") or TIMEOUT_PADRAO_S)
    destino = str(args.get("destino") or "entrega").strip().lower()
    rascunho = destino == "rascunho"
    pasta = rascunho_dir() if rascunho else entrega_dir()
    tamanho = _tamanho(args.get("tamanho"))
    try:
        png = _gerar(url, prompt, tamanho, timeout)
    except requests.exceptions.RequestException as exc:
        return t("img.no_server", url=url, erro=str(exc)[:160])
    except (RuntimeError, ValueError) as exc:
        return t("img.falhou", erro=str(exc)[:200])
    if len(png) < 100 or len(png) > MAX_PNG_BYTES:
        return t("img.falhou", erro=t("img.size_err", n=len(png)))
    alvo = pasta / _nome(prompt)
    alvo.write_bytes(png)
    criados = getattr(ctx, "criados", None)
    if isinstance(criados, list):
        criados.append(str(alvo))
    aviso = t("img.rascunho_aviso") if rascunho else ""
    return t("img.saved", caminho=str(alvo), tamanho=tamanho,
             bytes=len(png), aviso=aviso)


def run(args: dict, ctx) -> str:
    return gerar_imagem(args, ctx)
