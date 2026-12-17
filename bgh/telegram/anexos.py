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


def file_ids_da_foto(msg: dict) -> list[tuple[str, str]]:
    """Todas as variantes da foto, da MELHOR para a pior: [(file_id, ext)].

    As variantes podem expirar em horas diferentes no servidor do Telegram;
    quando a melhor devolve 404 no download, tenta a proximo - nunca falha calado.
    """
    fotos = msg.get("photo") or []
    saida = []
    for f in reversed(fotos):          # ultima = maior resolucao primeiro
        fid = str((f or {}).get("file_id") or "")
        if fid and all(fid != ja for ja, _ in saida):
            saida.append((fid, ".jpg"))
    return saida


def file_id_de(msg: dict) -> tuple[str, str]:
    """(file_id, extensao esperada) da foto ou do audio. ('', '') se nao ha."""
    tipo = tipo_do_update(msg)
    if tipo == "foto":
        todos = file_ids_da_foto(msg)
        return (todos[0] if todos else ("", ""))
    if tipo == "voz":
        voz = msg.get("voice") or msg.get("audio") or {}
        return str(voz.get("file_id") or ""), ".oga"
    return "", ""


def baixar_arquivo(cfg: dict, file_id, extensao: str) -> tuple[Path | None, str]:
    """Baixa o arquivo do Telegram para um temporario. (caminho, aviso).

    file_id pode ser texto OU lista de candidatos (fotos: variantes da melhor
    para a pior). Aviso vazio quando deu certo. Nunca lanca.
    """
    from ..i18n import t as _ti

    candidatos = [str(file_id)] if isinstance(file_id, str) and file_id \
        else [str(f) for f in (file_id or []) if str(f)]
    if not candidatos:
        return None, _ti("tg.anexo_sem_id")
    ultimo_codigo = ""
    for fid in candidatos:
        try:
            resposta = requests.post(_base(cfg) + "getFile", data={"file_id": fid},
                                     timeout=30)
            resposta.raise_for_status()
            corpo = resposta.json()
        except Exception as exc:  # noqa: BLE001
            # NUNCA embutir a URL aqui: ela contem a chave do bot.
            resp = getattr(exc, "response", None)
            ultimo_codigo = str(getattr(resp, "status_code", "") or "") \
                or str(exc)[:40]
            continue
        if not corpo.get("ok"):
            continue
        caminho_raw = str((corpo.get("result") or {}).get("file_path") or "")
        if not caminho_raw:
            continue
        # Diagnostico LOCAL (journal): o file_path sem a chave do bot.
        print(f"[tg] getFile ok: file_path={caminho_raw!r} "
              f"(file_id={str(fid)[:18]}..., size={(corpo.get('result') or {}).get('file_size')})",
              flush=True)
        destino = Path(tempfile.mkstemp(prefix="tg_", suffix=extensao)[1])
        try:
            # Formato OFICIAL do download (medido nesta maquina dia 17/12):
            # https://api.telegram.org/file/bot<TOKEN>/<file_path>. O formato
            # "bot<TOKEN>/download/<path>" devolve 404 mesmo com arquivo existente.
            token = str(cfg.get("telegram_bot_token") or "").strip()
            url = f"https://api.telegram.org/file/bot{token}/{caminho_raw}"
            print(f"[tg] baixando {caminho_raw!r}...", flush=True)
            req = requests.get(url, timeout=60)
            print(f"[tg] resposta do servidor: HTTP {req.status_code}", flush=True)
            req.raise_for_status()
            destino.write_bytes(req.content)
            return destino, ""
        except Exception as exc:  # noqa: BLE001
            destino.unlink(missing_ok=True)
            resp = getattr(exc, "response", None)
            ultimo_codigo = str(getattr(resp, "status_code", "") or "") \
                or str(exc)[:40]
            continue   # variante expirada: tenta a proxima resolucao
    return None, (f"nao consegui baixar o arquivo "
                  f"(erro {ultimo_codigo or 'de rede'})")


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