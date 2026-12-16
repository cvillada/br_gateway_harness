"""Registro das rotinas pedidas pela pessoa (/schedule criar, listar, apagar).

Cada rotina e um dicionario simples em agenda.json: id curto, pedido literal,
intervalo (da lista INTERVALOS, a mesma do menu numerado) e hora quando 1x/dia.
Validar aqui, instalar no SO la em instalar.py: a agenda e so a vontade da
pessoa escrita; quem dispara e o sistema operacional.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone

from .files_home import SCHEDULE_DIR

AGENDA_PATH = SCHEDULE_DIR / "agenda.json"

# Os intervalos do menu numerado (a pessoa escolhe por numero, nunca digita).
INTERVALOS = ("1min", "5min", "30min", "1h", "2h", "5h", "6h", "8h", "12h",
              "1x/dia")

# O gatilho que o timer do SO chama: SEMPRE o modo sem tela (nunca abre janela).
GATILHO = "bgh-headless"

_HORA_RX = re.compile(r"^([01]?[0-9]|2[0-3]):([0-5][0-9])$")


def _load() -> list[dict]:
    if not AGENDA_PATH.exists():
        return []
    try:
        dados = json.loads(AGENDA_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    return [r for r in dados if isinstance(r, dict) and r.get("id")]


def _save(rotinas: list[dict]) -> None:
    SCHEDULE_DIR.mkdir(parents=True, exist_ok=True)
    AGENDA_PATH.write_text(json.dumps(rotinas, ensure_ascii=False, indent=2),
                           encoding="utf-8")


def listar() -> list[dict]:
    """As rotinas registradas (sem agenda, devolve lista vazia e NAO cria nada)."""
    return _load()


def add(pedido: str, intervalo: str, hora: str | None = None) -> dict | None:
    """Registra uma rotina. Devolve None quando algo esta fora do menu.

    '1x/dia' exige hora no formato HH:MM (o pedido da pessoa: 'sempre as X
    horas'). Intervalo fora da lista INTERVALOS nunca entra.
    """
    pedido = str(pedido or "").strip()
    intervalo = str(intervalo or "").strip()
    if not pedido or intervalo not in INTERVALOS:
        return None
    if intervalo == "1x/dia":
        if not hora_valida(hora):
            return None
        hora = _formato_hora(hora)
    else:
        hora = None
    rotina = {
        "id": uuid.uuid4().hex[:6],
        "pedido": pedido,
        "intervalo": intervalo,
        "hora": hora,
        "criada": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    rotinas = _load()
    rotinas.append(rotina)
    _save(rotinas)
    return rotina


def remove(rotina_id: str) -> bool:
    """Apaga SO a rotina pedida; as outras ficam."""
    rotinas = _load()
    restantes = [r for r in rotinas if r["id"] != str(rotina_id)]
    if len(restantes) == len(rotinas):
        return False
    _save(restantes)
    return True


def hora_valida(hora: str | None) -> bool:
    """True quando 'HH:MM' e uma hora real (o menu de 1x/dia cobra isso)."""
    return bool(hora) and bool(_HORA_RX.match(str(hora).strip()))


def _formato_hora(hora: str) -> str:
    partes = str(hora).strip().split(":")
    return f"{int(partes[0]):02d}:{partes[1][:2]}"


def quando_legivel(rotina: dict) -> str:
    """O 'quando' em texto simples ('1x/dia as 04:30', '1h')."""
    quando = str(rotina.get("intervalo") or "")
    if rota_h := rotina.get("hora"):
        quando += " as " + rota_h
    return quando


def linha_de(rotina: dict) -> str:
    """A linha de UMA rotina (a mesma do menu numerado; serve para achar a escolha)."""
    return (f"[{rotina['id']}] {quando_legivel(rotina)} - {rotina['pedido']}")


def linhas_descritivas(rotinas: list[dict] | None = None) -> list[str]:
    """Uma linha por rotina, texto simples (a tela e o Telegram usam igual)."""
    return [linha_de(r) for r in (rotinas if rotinas is not None else listar())]
