"""Anexos que chegam pelo Telegram: foto (visao) e voz (ditado offline).

O chat do telefone entrega duas coisas alem de texto, e as duas viram pedido:

- FOTO: baixada pela API do bot (getFile + download) para um arquivo temporario.
  O caminho vai para o Agent.run_turn(imagens=...), que ja sabe mandar a imagem
  para o modelo com visao - o mesmo caminho da tela do navegador.
- VOZ: baixada em ogg, convertida para PCM 16 kHz mono (ffmpeg) e transcrita com
  o MESMO ditado offline do TEO (bgh.ditar/vosk): o som nao sai da maquina.
  A transcricao vira o pedido literal do turno.

Regras de seguranca iguais ao resto do canal:
- So o DONO (decidido antes, no gateway) chega aqui; este modulo nao decide.
- Falha nunca derruba o gateway: devolve (nada, aviso curto em texto simples).
- Nada fica guardado: os arquivos sao temporarios e somem no fim do ciclo.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import requests

# Teto do audio recebido (segundos). Fala de telefone passa disso raramente;
# o teto evita transcrever minutos de ruido por engano.
MAX_SEGUNDOS_AUDIO = 300

_EXTENSOES_FOTO = {".jpg", ".jpeg", ".png", ".webp"}


def _base(cfg: dict) -> str:
    from .bot import API
    return API + str(cfg.get("telegram_bot_token") or "").strip() + "/"


def tipo_do_update(msg: dict) -> str:
    """'foto', 'voz' ou '' conforme o que a mensagem traz (photo / voice|audio)."""
    if not isinstance(msg, dict):
        return ""
    fotos = msg.get("photo")
    if isinstance(fotos, list) and fotos:
        return "foto"
    if "voice" in msg or "audio" in msg:
        return "voz"
    return ""


def file_id_de(msg: dict) -> tuple[str, str]:
    """(file_id, extensao esperada) da foto ou do audio. ('', '') se nao ha."""
    tipo = tipo_do_update(msg)
    if tipo == "foto":
        # A maior variante (ultima da lista) e a melhor qualidade.
        fotos = msg.get("photo") or []
        maior = fotos[-1] if fotos else {}
        return str(maior.get("file_id") or ""), ".jpg"
    if tipo == "voz":
        voz = msg.get("voice") or msg.get("audio") or {}
        return str(voz.get("file_id") or ""), ".oga"
    return "", ""


def baixar_arquivo(cfg: dict, file_id: str, extensao: str) -> tuple[Path | None, str]:
    """Baixa o arquivo do Telegram para um temporario. (caminho, aviso).

    Aviso vazio quando deu certo. Nunca lanca: falha de rede/devolucao vira texto.
    """
    from ..i18n import t as _ti

    if not file_id:
        return None, _ti("tg.anexo_sem_id")
    try:
        resposta = requests.post(_base(cfg) + "getFile", data={"file_id": file_id},
                                 timeout=30)
        resposta.raise_for_status()
        corpo = resposta.json()
    except Exception as exc:  # noqa: BLE001
        return None, f"nao consegui pedir o arquivo ({str(exc)[:80]})"
    if not corpo.get("ok"):
        return None, "o Telegram recusou o arquivo"
    caminho_raw = str((corpo.get("result") or {}).get("file_path") or "")
    if not caminho_raw:
        return None, "o Telegram nao disse onde esta o arquivo"
    destino = Path(tempfile.mkstemp(prefix="tg_", suffix=extensao)[1])
    try:
        url = _base(cfg) + "download/" + caminho_raw
        req = requests.get(url, timeout=60)
        req.raise_for_status()
        destino.write_bytes(req.content)
    except Exception as exc:  # noqa: BLE001
        destino.unlink(missing_ok=True)
        return None, f"nao consegui baixar o arquivo ({str(exc)[:80]})"
    return destino, ""


def pcm_do_ogg(caminho: Path) -> bytes:
    """Converte ogg/opus do Telegram para PCM 16 kHz mono s16le (o que o vosk quer).

    Usa o ffmpeg que ja existe na maquina (mesma reserva do ditado de microfone).
    Lanca RuntimeError quando nao da: quem chama trata e avisa no chat.
    """
    cmd = ["ffmpeg", "-loglevel", "error", "-i", str(caminho),
           "-f", "s16le", "-acodec", "pcm_s16le",
           "-ar", "16000", "-ac", "1", "-"]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
    except FileNotFoundError as exc:
        raise RuntimeError("preciso do ffmpeg para ouvir o audio") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("o audio e grande demais para ouvir agora") from exc
    if proc.returncode != 0:
        detalhe = proc.stderr.decode(errors="replace").strip()[:120]
        raise RuntimeError(f"nao consegui converter o audio ({detalhe})")
    return proc.stdout


def transcrever_voz(cfg: dict, caminho: Path, lang: str | None = None) -> tuple[str, str]:
    """Voz baixada -> texto do ditado offline. Devolve (texto, aviso).

    Texto vazio com aviso means 'não entendi': o gateway manda o aviso no chat.
    Sem modelo/vosk instalados o aviso diz isso em vez de falhar calado.
    """
    from .. import ditar as _ditar

    from ..i18n import t as _t

    if not _ditar.tem_motor():
        return "", _t("tg.audio_indisponivel")
    idioma = (lang or cfg.get("lang") or "pt")[:2]
    if not _ditar.tem_modelo(idioma):
        return "", ("ainda falta baixar o modelo de fala do idioma "
                    f"'{idioma}' (so na primeira vez)")
    try:
        pcm = pcm_do_ogg(caminho)
    except RuntimeError as exc:
        return "", str(exc)
    texto = _ditar.transcrever(pcm, lang=idioma)
    if not texto:
        return "", "nao entendi o audio - fala muito baixa ou longe do telefone?"
    return texto, ""


def apagar(caminho: Path | None) -> None:
    """Remove o temporario do ciclo (nunca lanca)."""
    try:
        if caminho is not None:
            Path(caminho).unlink(missing_ok=True)
    except OSError:
        pass