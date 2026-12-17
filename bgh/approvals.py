"""Politica de aprovacao espelhada no modelo do Hermes Agent.

Camadas:
1. Hardline blocklist: piso que nenhuma aprovacao cruza (rm -rf /, fork bomb, dd em disco).
2. Dangerous patterns: regras conhecidas que exigem licenca humana.
3. Allowlist permanente: padroes aprovados com 'sempre' voltam para config.json
   (campo command_allowlist; texto exato ou glob estilo shell).
4. Resto: executa sem perguntar.

Menu para o usuario (pensado para pessoa idosa):
  [1] Sim, fazer desta vez
  [2] Sim, e nao perguntar de novo nesta conversa
  [3] Sim, e sempre permitir isso depois   (quando faz sentido)
  [4] Nao / cancelar                        (padrao)
Por dentro continua o fluxo do Hermes: o/s/a/d, deny falha fechada.
"""

import ast
import fnmatch
import re
from pathlib import Path

from bgh import config as cfg_mod
from bgh.i18n import t

# --- Piso duro (nunca executa, nem com allowlist) -----------------------------
# O segundo campo e a CHAVE do texto no catalogo (bgh/i18n.py), nunca a frase:
# assim o rotulo sai no idioma da tela no momento da pergunta.
HARD_PATTERNS = [
    (r"\brm\b[^\n]*\s-[a-z]*r[a-z]*f[a-z]*\s+/(\s|$)", "gate.hard.rm_root"),
    (r"\brm\b.*--no-preserve-root", "gate.hard.no_preserve"),
    (r":\s*\(\s*\)\s*\{[^}]*:\|:&.*\}", "gate.hard.fork_bomb"),
    (r"\bdd\b[^\n]*of=/dev/(sd|nvme|disk)", "gate.hard.dd"),
]

HARD_TOKENS = ["rm -rf /", "--no-preserve-root", ":(){ :|:& };:", "of=/dev/sd", "of=/dev/nvme"]

# --- Regras perigosas: (rule_key, regex, chave do rotulo no catalogo) ---------
DANGEROUS_RULES = [
    ("recursive delete", r"\brm\b[^\n]*\s-[a-zA-Z]*r", "gate.rule.rm_recursive"),
    ("delete in root path", r"\brm\b[^\n]*\s(/|~/?)", "gate.rule.rm_root_path"),
    ("delete file", r"\brm\s", "gate.rule.rm_file"),
    ("unsafe permissions", r"\bchmod\b[^\n]*\b(777|666|o\+w|a\+w)\b", "gate.rule.unsafe_perms"),
    ("recursive chown to root", r"\bchown\b[^\n]*-[a-zA-Z]*r[^\n]*\broot\b", "gate.rule.chown_root"),
    ("format filesystem", r"\bmkfs(\.|\s)", "gate.rule.mkfs"),
    ("disk copy", r"\bdd\s+if=", "gate.rule.dd_copy"),
    ("write to block device", r">\s*/dev/(sd|nvme|disk)", "gate.rule.write_block"),
    ("SQL drop", r"\bDROP\s+(TABLE|DATABASE)\b", "gate.rule.sql_drop"),
    ("SQL delete without WHERE", r"\bDELETE\s+FROM\b(?![^\n]*\bWHERE\b)", "gate.rule.sql_delete"),
    ("SQL truncate", r"\bTRUNCATE\s+TABLE\b", "gate.rule.sql_truncate"),
    ("overwrite system config", r"(>>?|tee\s+/)\s*/etc/", "gate.rule.system_config"),
    ("service control", r"\bsystemctl\b[^\n]*\b(stop|restart|disable|mask|poweroff|reboot)\b", "gate.rule.service"),
    ("process kill", r"\b(pkill|killall)\b|\bkill\s+-9\s+-1\b", "gate.rule.kill"),
    ("pipe remote content to shell", r"\b(curl|wget)\b[^|\n]*\|\s*(ba|z|k)?sh\b", "gate.rule.pipe_shell"),
    ("remote script via process substitution", r"\b(ba|z)?sh\s+<\s*\(\s*\(?\s*(curl|wget)", "gate.rule.remote_script"),
    ("find with delete action", r"\bfind\b[^\n]*(-exec\s+rm\b|-delete\b)", "gate.rule.find_delete"),
    ("xargs rm", r"\bxargs\b[^\n]*\brm\b", "gate.rule.xargs_rm"),
    ("copy into system config", r"\b(cp|mv|install)\b[^\n]*\s/etc/", "gate.rule.copy_system"),
    ("in-place edit of system config", r"\bsed\b[^\n]*-i[^\n]*/etc/", "gate.rule.edit_system"),
    ("sudo (pede senha de administrador)", r"(^|\s)sudo\s", "gate.rule.sudo"),
    ("instalar pacote", r"\b(pip3?|uv|pipx)\b[^\n|]*\binstall\b", "gate.rule.install_pkg"),
]

RULE_LABELS = {key: label for key, _, label in DANGEROUS_RULES}
# Regra que nao vem da lista de shell (codigo Python que apaga arquivo).
RULE_LABELS["python delete"] = "gate.py_delete_label"
# Print da tela: acao mais invasiva do TEO - licenca propria (ver_tela).
RULE_LABELS["print da tela"] = "gate.tela_label"


def rule_label(key: str) -> str:
    """Rotulo da regra no idioma da tela (chave desconhecida aparece crua)."""
    chave = RULE_LABELS.get(key)
    return t(chave) if chave else key

# Codigo Python que apaga arquivos tambem precisa de licenca.
# Fallback para codigo que NAO da para ler como AST (sintaxe quebrada).
DELETION_TOKENS = ["shutil.rmtree", "os.remove", "os.unlink", ".unlink(", 'system("rm', "system('rm"]

# Item 13: a checagem de verdade e pela ARVORE do codigo (nomes reais de funcao e
# metodo), nao por texto. Antes "os .remove(\"/tmp/x\")", getattr(os, "remove") e
# __import__("os").unlink passavam sem pergunta porque o espaco/o truque mudava a
# string procurada. O nome consertado pelo AST pega os tres.
DELETION_ATTRS = frozenset(("remove", "unlink", "rmtree", "removedirs", "rmdir"))
DELETION_MODULES = frozenset(("os", "shutil", "pathlib"))
DELETION_COMANDOS = ("rm ", "rmdir", "del ")


def _raiz_da_chamada(func) -> tuple:
    """(nome_da_base, [atributos]) de os.path.rmtree / Path(x).unlink / x.y.z().

    Base que nao e nome simples (chamada, subscrito) devolve raiz None - ainda assim
    o ultimo atributo vale (ex.: Path('/a').unlink()).
    """
    atributos: list = []
    atual = func
    while isinstance(atual, ast.Attribute):
        atributos.append(atual.attr)
        atual = atual.value
    if isinstance(atual, ast.Name):
        return atual.id, list(reversed(atributos))
    if isinstance(atual, ast.Call):
        # __import__("os").unlink(...) ou importlib.import_module("shutil").rmtree(...)
        fn = atual.func
        nome_fn = fn.id if isinstance(fn, ast.Name) else ""
        if nome_fn in ("__import__", "import_module") and atual.args:
            primeiro = atual.args[0]
            if isinstance(primeiro, ast.Constant) and isinstance(primeiro.value, str):
                return primeiro.value, list(reversed(atributos))
    return None, list(reversed(atributos))


def _modulo_importado(arvore) -> dict:
    """{nome_local: modulo_real} dos imports (import os.path as op -> op: os.path)."""
    mapa: dict = {}
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            for alias in no.names:
                mapa[alias.asname or alias.name.split(".")[0]] = alias.name
        elif isinstance(no, ast.ImportFrom) and no.module:
            for alias in no.names:
                mapa[alias.asname or alias.name] = f"{no.module}.{alias.name}"
    return mapa


def chamadas_de_delecao(code: str) -> list:
    """Nomes REAIS de chamada que apagam arquivo: ["os.remove", "Path.unlink", ...].

    Lista vazia = o codigo nao apaga nada (roda direto, sem pergunta).
    `l.remove(item)` de lista NAO entra: so' marca 'remove' quando a base e um modulo
    de arquivo (os/shutil/pathlib) - senao todo loop de lista viraria licenca.
    """
    try:
        arvore = ast.parse(code)
    except SyntaxError:
        # Codigo que nem o Python le: volta para a checagem literal de sempre.
        return [tok for tok in DELETION_TOKENS if tok in code]
    modulos = _modulo_importado(arvore)
    achados: list = []
    for no in ast.walk(arvore):
        if not isinstance(no, ast.Call):
            continue
        base, atributos = _raiz_da_chamada(no.func)
        ultimo = atributos[-1] if atributos else ""
        base_real = modulos.get(base, base) if base else None
        modulo = (base_real or "").split(".")[0] if base_real else ""
        if ultimo == "unlink":
            achados.append(".".join(atributos) or "unlink")
            continue
        if ultimo in DELETION_ATTRS and modulo in DELETION_MODULES:
            # nome completo: base real + TODOS os atributos (os.remove, shutil.rmtree)
            achados.append(".".join([base_real] + atributos))
            continue
        # getattr(os, "remove") / getattr(shutil, "rmtree"): o nome vem como texto.
        if isinstance(no.func, ast.Name) and no.func.id == "getattr" and len(no.args) >= 2:
            alvo, nome_attr = no.args[0], no.args[1]
            nome_local = alvo.id if isinstance(alvo, ast.Name) else ""
            alvo_real = modulos.get(nome_local, nome_local)
            if (isinstance(nome_attr, ast.Constant) and isinstance(nome_attr.value, str)
                    and nome_attr.value in DELETION_ATTRS
                    and (alvo_real or "").split(".")[0] in DELETION_MODULES):
                achados.append(f"getattr({alvo_real}, {nome_attr.value})")
            continue
        # os.system("rm ..."), os.popen("rm ..."): apaga por fora do Python.
        if ultimo in ("system", "popen") and modulo in DELETION_MODULES:
            texto = " ".join(a.value for a in no.args if isinstance(a, ast.Constant)
                             and isinstance(a.value, str))
            if any(c in texto for c in DELETION_COMANDOS):
                achados.append(f"{ultimo}({texto[:30]})")
    saida: list = []
    for item in achados:
        if item and item not in saida:
            saida.append(item)
    return saida

# --- Caminhos sensiveis para escrita ------------------------------------------
SENSITIVE_PATH_RE = [
    r"^/etc/", r"^/boot/", r"^/usr/", r"^/bin/", r"^/sbin/", r"^/lib/",
    r"/\.ssh/", r"/\.gnupg/", r"\.env$", r"\.netrc$", r"id_rsa", r"/\.password-store/",
]


def _hard_match(text: str) -> str | None:
    for rx, why in HARD_PATTERNS:
        if re.search(rx, text, re.IGNORECASE):
            return why
    for token in HARD_TOKENS:
        if token in text:
            return "gate.hard.token"
    return None


_TMP_PREFIXOS = ("/tmp/", "/var/tmp/")


def _rm_eh_so_temporario(command: str) -> bool:
    """True quando TODOS os alvos do rm no comando sao temporarios proprios.

    Limpeza do proprio arquivo gerado (ex.: ogg do TTS em ~/.bgh/scratch ou
    /tmp) NAO pede licenca: era ruido no chat - o Nei recebeu um menu de
    'apagar pasta do sistema' para um simples rm de arquivo em /tmp (17/12).
    O piso duro continua valendo sempre.
    """
    fragmentos = re.findall(r"\brm\s+(?:-[A-Za-z]+\s+)*([^;|&\n]+)", command)
    if not fragmentos:
        return False
    home_bgh = str(Path.home() / ".bgh")
    for frag in fragmentos:
        tokens = [a.strip().strip("\"'") for a in frag.split()]
        tokens = [a for a in tokens if a and not a.startswith("-")]
        if not tokens:
            return False
        for alvo in tokens:
            # No Windows o caminho usa barra invertida (C:\Users\...): conferir
            # os dois formatos para nao pedir licenca a mais la.
            seguro = any(alvo.startswith(pfx) for pfx in _TMP_PREFIXOS) \
                     or alvo.startswith(home_bgh + "/") \
                     or alvo.startswith(home_bgh + chr(92))
            if not seguro:
                return False
    return True


def dangerous_rules(command: str) -> list[tuple[str, str]]:
    """Retorna [(rule_key, trecho)] das regras que o comando toca."""
    so_temporario = _rm_eh_so_temporario(command)
    hits = []
    for key, rx, _label in DANGEROUS_RULES:
        # Remocao de temporario proprio (/tmp, ~/.bgh): nao e regra perigosa.
        if so_temporario and key in ("recursive delete", "delete in root path",
                                     "delete file"):
            continue
        m = re.search(rx, command, re.IGNORECASE)
        if m:
            hits.append((key, m.group(0)[:60]))
    return hits


# --- Allowlist permanente (compartilhado com `bgh approvals`) -----------------
def list_allowlist(cfg: dict) -> list[str]:
    entries = cfg.get("command_allowlist") or []
    return [e for e in entries if isinstance(e, str)]


def remove_allowlist(cfg: dict, index: int) -> str | None:
    entries = list_allowlist(cfg)
    if not 1 <= index <= len(entries):
        return None
    removed = entries[index - 1]
    cfg["command_allowlist"] = [e for e in entries if e != removed]
    cfg_mod.save_config(cfg)
    return removed


def clear_allowlist(cfg: dict) -> int:
    count = len(list_allowlist(cfg))
    cfg["command_allowlist"] = []
    cfg_mod.save_config(cfg)
    return count


class Gate:
    """Decide se comando/codigo/caminho pode rodar; pergunta quando preciso (falha fechada)."""

    def __init__(self, cfg: dict, ask):
        # ask(label, detail, allow_always: bool) -> "o" | "s" | "a" | "d"
        self.cfg = cfg
        self.ask = ask
        self.session_rules: set[str] = set()

    @property
    def allowlist(self) -> list[str]:
        return list_allowlist(self.cfg)

    def _remember_always(self, rule_or_glob: str) -> None:
        self.cfg.setdefault("command_allowlist", []).append(rule_or_glob)
        cfg_mod.save_config(self.cfg)

    def _ask_rule(self, key: str, detail: str, allow_always: bool = True) -> bool:
        """True se o usuario aprovou; aplica 'nesta conversa'/'sempre' quando escolhido."""
        choice = self.ask(rule_label(key), detail, allow_always=allow_always)
        if choice == "o":
            return True
        if choice == "s":
            self.session_rules.add(key)
            return True
        if choice == "a" and allow_always:
            self._remember_always(key)
            self.session_rules.add(key)
            return True
        return False

    def _ask_rule_many(self, keys: list[str], detail: str) -> bool:
        """Uma unica licenca para um comando que toca varias regras (menos confusao)."""
        labels = "; ".join(rule_label(k) for k in keys)
        choice = self.ask(labels, detail, allow_always=True)
        if choice == "o":
            return True
        if choice == "s":
            self.session_rules.update(keys)
            return True
        if choice == "a":
            self.session_rules.update(keys)
            for k in keys:
                self._remember_always(k)
            return True
        return False

    def command_ok(self, command: str) -> tuple[bool, str | None]:
        """(pode_rodar, mensagem_de_bloqueio_para_o_modelo)."""
        command = command.strip()
        why = _hard_match(command)
        if why:
            return False, t("gate.blocked_hard", why=t(why))
        hits = dangerous_rules(command)
        if not hits:
            return True, None  # comando seguro: executa sem perguntar
        pending: list[tuple[str, str]] = []
        for key, trecho in hits:
            if key in self.session_rules:
                continue
            if any(fnmatch.fnmatch(command, entry) or command == entry for entry in self.allowlist):
                continue
            if key in self.allowlist:
                continue
            pending.append((key, trecho))
        if pending:
            # Uma unica pergunta por comando, mesmo tocando varias regras.
            keys = [k for k, _ in pending]
            trechos = "\n".join(t("gate.detail_line", t=trecho)
                                for _, trecho in pending[:4])
            if not self._ask_rule_many(keys, t("gate.detail", command=command,
                                              trechos=trechos)):
                labels = "; ".join(rule_label(k) for k in keys)
                return False, t("gate.denied", labels=labels)
        return True, None

    def install_ok(self, pacote: str, motivo: str) -> tuple[bool, str | None]:
        """Licenca para baixar e instalar uma biblioteca Python do PyPI."""
        key = "instalar pacote"
        entry = f"pip install {pacote}"
        if key in self.session_rules or key in self.allowlist:
            return True, None
        if any(fnmatch.fnmatch(entry, e) or entry == e for e in self.allowlist):
            return True, None
        choice = self.ask(
            rule_label(key),
            t("gate.install_detail", pacote=pacote, motivo=motivo),
            allow_always=True,
        )
        if choice == "o":
            return True, None
        if choice == "s":
            self.session_rules.add(key)
            return True, None
        if choice == "a":
            self._remember_always(entry)  # 'pip install <pacote>' fica permanente
            self.session_rules.add(key)
            return True, None
        return False, t("gate.install_denied", pacote=pacote)

    def print_screen_ok(self) -> tuple[bool, str | None]:
        """Licenca para TIRAR UM PRINT da tela (leva tudo que estiver aberto).

        Unica ferramenta cujo resultado e a tela inteira da pessoa: por isso
        pergunta antes, com "sempre" guardado no allowlist. O ver_pagina
        (arquivo/URL) NAO passa por aqui - o laco de TDD tem que ser silencioso.
        """
        key = "print da tela"
        if key in self.session_rules or key in self.allowlist:
            return True, None
        choice = self.ask(rule_label(key), t("gate.tela_detail"), allow_always=True)
        if choice == "o":
            return True, None
        if choice == "s":
            self.session_rules.add(key)
            return True, None
        if choice == "a":
            self._remember_always(key)
            self.session_rules.add(key)
            return True, None
        return False, t("gate.tela_denied")

    def python_code_ok(self, code: str) -> tuple[bool, str | None]:
        """Codigo Python roda direto, exceto quando apaga arquivos - ai pede licenca."""
        why = _hard_match(code)
        if why:
            return False, t("gate.blocked_hard", why=t(why))
        perigosas = chamadas_de_delecao(code)
        hit = ", ".join(perigosas) if perigosas else None
        if hit and "python delete" not in self.session_rules:
            preview = "\n".join(code.splitlines()[:6])   # o nome detectado vai no aviso
            if not self._ask_rule(
                "python delete",
                t("gate.py_delete_detail", hit=hit, preview=preview),
                allow_always=False,
            ):
                return False, t("gate.py_delete_denied")
        return True, None

    def overwrite_ok(self, path: str) -> tuple[bool, str | None]:
        """Sobrescrever arquivo existente sempre pede licenca (sem opcao 'sempre')."""
        if "overwrite" in self.session_rules:
            return True, None
        choice = self.ask(t("gate.overwrite_label"), path, allow_always=False)
        if choice == "s":
            self.session_rules.add("overwrite")
            return True, None
        if choice != "o":
            return False, t("gate.overwrite_denied", path=path)
        return True, None

    def path_ok(self, path: str) -> tuple[bool, str | None]:
        norm = str(path)
        if not norm.startswith("/"):
            return True, None  # caminhos relativos/home sao do usuario
        for rx in SENSITIVE_PATH_RE:
            if re.search(rx, norm):
                choice = self.ask(t("gate.sensitive_label"), norm, allow_always=False)
                if choice != "o":
                    return False, t("gate.sensitive_denied", path=norm)
                return True, None
        return True, None
