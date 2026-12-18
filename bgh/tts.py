"""Sintese de voz LOCAL (TTS): o TEO fala a resposta para o chat do Telegram.

Sem nuvem e sem chave: o modelo roda na propria maquina (Piper, ONNX).
A voz padrao e FEMININA em portugues do Brasil ('pt_BR-helena-medium',
escolha ouvida pelo Nei em 17/12/2026), baixada UMA vez para
~/.bgh/models/piper/ (~61 MB por voz) e guardada la depois.

Formato saida: OGG/Opus 64 kbps - o formato que o Telegram aceita como VOZ
(a bolha verde de audio no chat), gerado com ffmpeg quando existe; sem ffmpeg
sai WAV cru (ainda reproduzivel, so maior).

O texto passa por voz.limpar_para_fala() antes: markdown e tabela virariam chiado.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from .config import BGH_HOME

MODELOS_DIR = BGH_HOME / "models" / "piper"
VOZ_PADRAO = "pt_BR-helena-medium"            # Helena (feminina pt-BR): escolha final do Nei 17/12 13:07
# Voz por idioma do cliente (cfg["lang"]): pt -> Miro, en -> Amy, es -> Claude.
# As tres soam FEMININAS e foram ouvidas pelo Nei dia 17/12 no chat dele.
_VOZES_POR_IDIOMA = {"pt": VOZ_PADRAO, "en": "en_US-amy-medium", "es": "es_MX-claude-high"}
def voz_do_idioma(idioma: str | None) -> str:
    """Idioma da tela ("pt"/"en"/"es") -> nome da pasta da voz; desconhecido cai na padrao."""
    chave = str(idioma or "").strip().lower()[:2]
    return _VOZES_POR_IDIOMA.get(chave, VOZ_PADRAO)
# Arquivos no repo tem nomes curtos (model.onnx/config.json); aqui guardamos com nome canonico.
_ORIGEM = ("https://huggingface.co/brunodbarros/"
           "piper-tts-pt_BR-helena-medium/resolve/main/")
_RENOMEAR = {"model.onnx": "{voz}.onnx", "config.json": "{voz}.onnx.json"}
_TAXA = 160                                  # palavras/min: calma, clara
# Velocidade e bitrate da fala: escolha ouvida pelo Nei em 18/12/2026
# (Nei escolheu a variante RAPIDA em 18/12 12:12: length-scale 1.0, audio 64k.)


def tem_motor() -> bool:
    """O piper esta instalado nesta maquina?"""
    try:
        import piper_tts  # noqa: F401
        return True
    except ImportError:
        return False


def tem_voz(voz: str = VOZ_PADRAO) -> bool:
    pasta = MODELOS_DIR / voz
    return (pasta / f"{voz}.onnx").is_file() and \
           (pasta / f"{voz}.onnx.json").is_file()


def baixar_voz(voz: str = VOZ_PADRAO, ao_progresso=None) -> tuple[bool, str]:
    """Baixa a voz UMA vez. Devolve (ok, aviso); falha nunca lanca."""
    pasta = MODELOS_DIR / voz
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        for nome_no_repo, nome_local in (("model.onnx", f"{voz}.onnx"), ("config.json", f"{voz}.onnx.json")):
            destino = pasta / nome_local
            if destino.is_file() and destino.stat().st_size > 0:
                continue
            with urllib.request.urlopen(_ORIGEM + nome_no_repo, timeout=180) as r:
                dados = r.read()
            destino.write_bytes(dados)
    except Exception as exc:  # noqa: BLE001 - rede fora nao derruba nada
        return False, f"nao consegui baixar a voz ({str(exc)[:60]})"
    return True, ""


def _executar_piper(texto: str, caminho_wav: Path, voz: str = VOZ_PADRAO) -> bool:
    """Gera o WAV com o piper instalado. Texto entra pelo stdin (sem shell)."""
    pasta = MODELOS_DIR / voz
    onnx = pasta / f"{voz}.onnx"
    # O systemd nao coloca o venv no PATH; chamamos via sys.executable -m piper_tts
    import sys
    cmd = [sys.executable, "-m", "piper_tts", "-m", str(onnx),
           "-f", str(caminho_wav), "--length-scale", "1.0"]
    try:
        proc = subprocess.run(cmd, input=texto.encode("utf-8"),
                              capture_output=True, timeout=180)
    except FileNotFoundError:
        return False
    except subprocess.TimeoutExpired:
        return False
    return proc.returncode == 0 and caminho_wav.is_file()


def _para_ogg(caminho_wav: Path) -> Path | None:
    """WAV -> OGG/Opus 32k (formato de VOZ do Telegram). Sem ffmpeg: devolve None."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    ogg = caminho_wav.with_suffix(".ogg")
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(caminho_wav),
           "-c:a", "libopus", "-b:a", "64k", str(ogg)]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        return None
    if proc.returncode != 0 or not ogg.is_file():
        return None
    caminho_wav.unlink(missing_ok=True)
    return ogg


def sintetizar(texto: str, ao_progresso=None, lingua: str | None = None) -> tuple[Path | None, str]:
    """Texto -> arquivo de VOZ pronto para o Telegram. (caminho, aviso).

    O chamador apaga o arquivo depois (anexos.apagar ou equivalente).
    Nunca lanca: qualquer problema vira aviso em texto simples.
    """
    from . import voz as _voz_mod   # limpa markdown/tabela antes da fala

    if not tem_motor():
        return None, "este TEO ainda nao tem o motor de voz instalado"
    voz = voz_do_idioma(lingua)
    if not tem_voz(voz):
        ok, aviso = baixar_voz(voz)
        if not ok:
            return None, aviso
    limpo = _voz_mod.limpar_para_fala(str(texto or ""))[:4000]
    if not limpo.strip():
        return None, "nao sobrou texto para falar"
    wav = Path(tempfile.mkstemp(prefix="tts_", suffix=".wav")[1])
    try:
        if not _executar_piper(limpo, wav, voz=voz):
            wav.unlink(missing_ok=True)
            return None, "a sintese de voz falhou neste texto"
        ogg = _para_ogg(wav)
        return (ogg or wav), ""
    except Exception as exc:  # noqa: BLE001
        wav.unlink(missing_ok=True)
        return None, f"nao consegui gerar o audio ({str(exc)[:60]})"