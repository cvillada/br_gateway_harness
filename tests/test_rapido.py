"""Teste RAPIDO do Motor: so as verificacoes criticas, para rodar a cada mudanca.

Roda em poucos segundos (a suíte completa demora ~40 s):

    .venv/bin/python tests/test_rapido.py     # ou o python do venv do TEO

Cobre o que NUNCA pode quebrar: versao/changelog casados, podas automaticas
(config/scratch/logs), temperatura (/temperatura + trava anti-NaN), approvals
(piso duro) e a ajuda unificada. Se algo aqui falhar, rode a suite completa
antes de continuar.
"""

import json
import os
import sys
import tempfile
import time
from pathlib import Path

# BGH_HOME temporario ANTES de importar o pacote (mesma regra da suite cheia).
TMP = Path(tempfile.mkdtemp(prefix="bgh_rapido_"))
os.environ["BGH_HOME"] = str(TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

PASS = 0
FALHAS: list[str] = []


def ok(rotulo: str, cond: bool) -> None:
    """Conta uma verificacao; falha acumulada, nao aborta (mostra todas de uma vez)."""
    global PASS
    if not cond:
        FALHAS.append(rotulo)
        print(f"FALHOU - {rotulo}")
    else:
        PASS += 1
        print(f"ok - {rotulo}")


t0 = time.time()

# ---------- versao, changelog e pyproject casados -----------------------------
from bgh import __version__ as _ver

_raiz = Path(__file__).resolve().parent.parent
_changelog = (_raiz / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
_pyproject = (_raiz / "pyproject.toml").read_text(encoding="utf-8")
_init = (_raiz / "bgh" / "__init__.py").read_text(encoding="utf-8")

ok("CHANGELOG tem a secao da versao em uso", f"## {_ver}" in _changelog)
ok("versao do pacote e do pyproject sao a mesma",
   f'version = "{_ver}"' in _pyproject and f'__version__ = "{_ver}"' in _init)

# ---------- temperatura: parser, comando e trava anti-NaN ----------------------
from bgh.chat_core import parse_temperatura
from bgh.config import DEFAULT_TEMPERATURE, temperatura_valida

ok("parse do /temperatura aceita 0 a 2 (com virgula decimal)",
   parse_temperatura("0.7") == 0.7 and parse_temperatura("0,5") == 0.5
   and parse_temperatura("padrao") == DEFAULT_TEMPERATURE)
ok("parse recusa o que nao e temperatura",
   parse_temperatura("abc") is None and parse_temperatura("3") is None)
ok("temperatura_valida aceita numero real de 0 a 2 e recusa NaN/texto",
   temperatura_valida(0.7) and not temperatura_valida(float("nan"))
   and not temperatura_valida("x"))

# ---------- podas automaticas ---------------------------------------------------
from bgh.config import (ERRO_LOG_MAX_BYTES, HISTORICO_MAX_BYTES,
                        add_input_history, save_config, _poda_arquivo)

_log = TMP / "erro.log"
_log.write_bytes(b"L\n" * 300_000)          # ~900 KB, bem acima do teto
_poda_arquivo(_log, 4096)
_txt = _log.read_bytes()
ok("erro.log gigante e cortado pelo comeco, nunca no meio da linha",
   len(_txt) <= 4200 and _txt.endswith(b"L\n"))
_log.unlink()

_hist = TMP / "input_history.txt"
_hist.write_bytes(b"+linha velha\n" * 40_000)
add_input_history("mensagem depois da poda")
_linhas = _hist.read_text(encoding="utf-8").splitlines()
ok("historico da seta-para-cima e podado ao gravar (guarda só o fim)",
   _hist.stat().st_size <= HISTORICO_MAX_BYTES + 64 and _linhas[0].startswith("+"))
_hist.unlink()

_cfg_path = TMP / "config.json"
_cfg_path.write_text(json.dumps({"temperature": 0.3}), encoding="utf-8")
for i in range(5):                          # 5 gravacoes em sequencia
    (TMP / f"config.json.bak-teste{i}").write_text("{}", encoding="utf-8")
    save_config({"marcacao": i})
_restantes = [q.name for q in sorted(TMP.glob("config.json.bak*")) if "teste" in q.name]
_restantes = [q.name for q in sorted(TMP.glob("config.json.bak*"))
              if "teste" in q.name]
ok("save_config poda os .bak velhos (no maximo 3 no total, .bak protegido)",
   len(list(TMP.glob("config.json.bak*"))) <= 3)

from bgh import limpeza

_subtmp = TMP / "scratch" / "tmp"
_subtmp.mkdir(parents=True, exist_ok=True)
_velhas = []
for i in range(3):
    d = _subtmp / f"velha{i}"
    d.mkdir(exist_ok=True)
    (d / "lixo.bin").write_bytes(b"x" * 1024)
    os.utime(d, times=(1_600_000_000 + i, 1_600_000_000 + i))
    _velhas.append(d)
_apagadas = limpeza.podar_sub_tmp(limite=100, alvo=0)
ok("podar_sub_tmp apaga as pastas mais antigas quando passa do limite",
   callable(getattr(limpeza, "podar_sub_tmp", None)) and _apagadas >= 1)
import shutil as _sh
for d in _velhas:
    _sh.rmtree(d, ignore_errors=True)

# ---------- approvals: piso duro inegociavel ------------------------------------
from bgh.approvals import Gate

_gate = Gate({"command_allowlist": []}, lambda *a: "d")
_ok_cmd, _ = _gate.command_ok("ls -la ~/Documentos")
_duro, msg = _gate.command_ok("rm -rf / --no-preserve-root")
ok("comando seguro roda sem prompt e o piso duro bloqueia sempre",
   _ok_cmd and not _duro and "PERMANENTE" in msg)

# ---------- ajuda unificada: comandos existem num lugar so -----------------------
from bgh.chat_core import help_lines

_comandos = [seg[0][0].strip() for seg in help_lines()
             if seg and seg[0][0].strip().startswith("/")]
ok("ajuda lista /modelo e /provedor unificados (sem os antigos duplicados)",
   "/modelo" in _comandos and "/provedor" in _comandos
   and not any(c.startswith("/modelos") for c in _comandos))
ok("ajuda ensina o /temperatura",
   any(c.startswith("/temperatura") for c in _comandos))

# ---------- tabela no canal sem tela (Telegram): vertical, nunca crua ---------
from bgh.tabela import preparar as _preparar_tab, linha_de_tabela as _eh_linha

_md_perfis = ("Outros perfis salvos:\n"
              "| perfil | tipo | modelo |\n"
              "|---|---|---|\n"
              "| deepseek | api | deepseek-flash |\n"
              "| outro | custom | qwen3.8-flash-x |")
_pronto_caixa = _preparar_tab(_md_perfis)            # TUI-like: caixa ASCII
_pronto_vert = _preparar_tab(_md_perfis, vertical=True)  # Telegram
ok("tabela vira caixa ASCII quando ha largura/natural",
   any(l.startswith("+") for l in _pronto_caixa.splitlines()))
ok("telegram recebe registro por registro, sem nenhum pipe de tabela",
   not any(_eh_linha(l) or l.strip().startswith("|") for l in _pronto_vert.splitlines())
   and "Registro 1:" in _pronto_vert)
ok("vertical traz os campos de cada registro com o nome da coluna",
   "- perfil: deepseek" in _pronto_vert and "- modelo: qwen3.8-flash-x" in _pronto_vert
   and "Registro 2:" in _pronto_vert)
ok("texto sem tabela nao e tocado pelo modo vertical",
   _preparar_tab("so texto, sem tabela", vertical=True).strip() == "so texto, sem tabela")

# ---------- resultado ------------------------------------------------------------
dt = time.time() - t0
_sh.rmtree(TMP, ignore_errors=True)
if FALHAS:
    print(f"\n{len(FALHAS)} FALHOU/FAILARAM ({PASS} ok em {dt:.1f}s):")
    for f in FALHAS:
        print(f" - {f}")
    sys.exit(1)
print(f"\nRAPIDO: TODAS AS {PASS} VERIFICACOES PASSARAM em {dt:.1f}s")