"""Gatilho chamado pelo timer do SO: roda UMA rotina da agenda, sem tela.

Uso pelo agendador: python -m bgh.schedule.gatilho --agenda <arquivo> <id>
Sem menu de aprovacao: nada perigoso roda (falha fechada). O texto final vai
para o log em ~/.bgh/schedule/log.txt (a pessoa confere com /schedule).
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="teo-gatilho")
    ap.add_argument("--agenda", required=True)
    ap.add_argument("id")
    args = ap.parse_args(argv)

    agenda = Path(args.agenda)
    if not agenda.exists():
        return 1
    try:
        rotinas = json.loads(agenda.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return 1
    alvo = next((r for r in rotinas if r.get("id") == args.id), None)
    if alvo is None:
        return 1

    from ..config import load_config
    from ..headless import run_once

    resposta = run_once(load_config(), alvo["pedido"])
    log = agenda.parent / "log.txt"
    agora = datetime.now().strftime("%Y-%m-%d %H:%M")
    resumo = " ".join((resposta or "(sem texto)").split())[:400]
    with log.open("a", encoding="utf-8") as fh:
        fh.write(agora + " [" + alvo["id"] + "] " + alvo["pedido"]
                 + " -> " + resumo + chr(10))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
