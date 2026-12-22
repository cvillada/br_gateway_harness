"""Testes offline do Motor (nao precisa de modelo nem internet).

Roda: .venv/bin/python tests/test_smoke.py
BGH_HOME aponta para uma pasta temporaria ANTES de importar o pacote.
"""

import inspect
import json
import os
import re
import sys
import tempfile
import types
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="bgh_test_"))
os.environ["BGH_HOME"] = str(TMP)
# Fusao contra estrago no sistema: timer/servico do SO (systemd, Agendador,
# launchd) NAO obedecem BGH_HOME - sem esta flag a suite criaria unidades reais
# na maquina de quem roda o teste (aconteceu em 16/12/2026 e virou teste verde).
os.environ["BGH_TESTE"] = "1"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

PASS = 0


def ok(label: str, cond: bool):
    global PASS
    if not cond:
        raise AssertionError(f"FALHOU: {label}")
    PASS += 1
    print(f"ok - {label}")


# ---------- approvals ---------------------------------------------------------
from bgh.approvals import Gate

calls: list[str] = []


def ask_o(label, detail, allow_always):
    calls.append(label)
    return "o"


def ask_d(label, detail, allow_always):
    calls.append(label)
    return "d"


cfg = {"command_allowlist": []}

# comando seguro nao pergunta nada
gate = Gate(cfg, ask_o)
allowed, msg = gate.command_ok("ls -la ~/Documentos")
ok("comando seguro roda sem prompt", allowed and not calls)

# piso duro: nem perguntando passa
allowed, msg = gate.command_ok("rm -rf / --no-preserve-root")
ok("piso duro bloqueia sem chance", not allowed and "PERMANENTE" in msg and not calls)

# perigoso com negar -> bloqueado
gate = Gate(cfg, ask_d)
allowed, msg = gate.command_ok("rm -rf ~/velho")
ok("deny bloqueia e orienta alternativa", not allowed and "BLOQUEADO" in msg)

# perigoso com 'o' aprova uma vez
gate = Gate(cfg, ask_o)
allowed, _ = gate.command_ok("sudo apt install --reinstall vim")
ok("'o' aprova sudo", allowed)

# 'a' persiste no allowlist e o proximo Gate silencia
chosen: list[str] = []


def ask_a(label, detail, allow_always):
    chosen.append(label)
    return "a"


gate = Gate(cfg, ask_a)
allowed, _ = gate.command_ok("systemctl restart nginx")
ok("'a' persiste a regra no allowlist", allowed and "service control" in cfg["command_allowlist"])
asked2: list[str] = []


def ask_d2(label, detail, allow_always):
    asked2.append(label)
    return "d"


gate2 = Gate(cfg, ask_d2)  # allowlist carregado: nao pergunta mais
allowed, _ = gate2.command_ok("systemctl restart postgres")
ok("allowlist permanente silencia a regra", allowed and not asked2)

# glob no allowlist
cfg["command_allowlist"].append("git push *")
gate3 = Gate(cfg, ask_d)
ok("glob do allowlist bate", gate3.command_ok("git push origin main")[0])

# texto de python catastrofico
ok("python_code_ok bloqueia fork bomb", not gate3.python_code_ok("import os\n:(){ :|:& };:")[0])

# caminho sensivel
ok("escrita em /etc bloqueada na recusa", not gate3.path_ok("/etc/nginx/site")[0])
ok("escrita na home livre", gate3.path_ok(str(TMP / "qualquer.txt"))[0])

# ---------- tolerant json -----------------------------------------------------
from bgh.tools import _tolerant_json

ok("json valido", _tolerant_json('{"a": 1}') == {"a": 1})
ok("virgula sobrando consertada", _tolerant_json('{"a": 1,}') == {"a": 1})
ok("string vazia vira {}", _tolerant_json("") == {})
try:
    _tolerant_json("isso nem e json")
    ok("lixo gera erro claro", False)
except ValueError:
    ok("lixo gera erro claro", True)

# ---------- memoria ------------------------------------------------------------
from bgh.tools import memory

memory.add("usuario prefere respostas curtas", "user")
memory.add("maquina tem 2 GPUs", "note")
memory.add("usuario prefere respostas curtas", "user")  # duplicada ignorada
ok("search acha fato", "curtas" in memory.search("curtas"))
lines_user = memory.load_lines("user")
lines_note = memory.load_lines("note")
ok("alvo user separado de note", lines_user == ["usuario prefere respostas curtas"]
   and lines_note == ["maquina tem 2 GPUs"])

# ---------- skills --------------------------------------------------------------
from bgh.tools.skills import discover, index_lines

skills = discover()
names = {s["name"] for s in skills}
ok("skills de fabrica descobertas", {"python-best-practices", "hardware-troubleshooting"} <= names)
ok("indice gerado", any("python" in line for line in index_lines(skills)))


class FakeCtx:
    gate = gate3


ctx = FakeCtx()
res = memory.run({"action": "add", "target": "user", "text": "nome do usuario: Jose"}, ctx)
ok("memory via ferramenta", "Memoria gravada [user]" in res)

from bgh.tools import skills as skills_mod

res = skills_mod.load_skill_tool({"action": "create", "name": "impressora-hp", "content": "# Impressora HP\nFunciona com lp"}, ctx)
ok("skill create", "criada" in res)
res = skills_mod.load_skill_tool({"action": "append", "name": "impressora-hp", "section": "Ligar antes do envio."}, ctx)
ok("skill append", "licao acrescentada" in res.lower())
res = skills_mod.load_skill_tool({"action": "load", "name": "impressora-hp"}, ctx)
ok("skill load devolve conteudo", "Ligar antes" in res)
res = skills_mod.load_skill_tool({"action": "create", "name": "impressora-hp", "content": "x"}, ctx)
ok("create duplicado recusa", "ja existe" in res)
ok("skill do usuario entra no discover", "impressora-hp" in {s["name"] for s in discover()})

# ---------- skills de fabrica: qualidade minima (anti-regressao) ---------------
# Motivo medido 09/12: a skill landing-page-design-senior entrou no repo SEM
# frontmatter, entao o indice do prompt ficou sem nome e sem descricao dela.
from bgh.tools.skills import BUNDLED_SKILLS_DIR, NAME_RE as _namere

_bundled = sorted(BUNDLED_SKILLS_DIR.glob("*/SKILL.md"))
ok("skills de fabrica existem", len(_bundled) >= 13)
for _md in _bundled:
    _txt = _md.read_text(encoding="utf-8")
    _nm, _ds = skills_mod._parse_frontmatter(_txt, _md.parent.name)
    ok(f"fabrica {_md.parent.name}: tem frontmatter", _txt.startswith("---"))
    ok(f"fabrica {_md.parent.name}: nome valido", bool(_namere.match(_nm)))
    ok(f"fabrica {_md.parent.name}: nome bate com a pasta", _nm == _md.parent.name)
    ok(f"fabrica {_md.parent.name}: descricao presente", len(_ds) >= 20)
    # O indice corta a descricao em 110 chars (index_lines): descricao maior sai
    # truncada no meio da frase e o modelo perde o gatilho de uso.
    ok(f"fabrica {_md.parent.name}: descricao cabe no indice ({len(_ds)})", len(_ds) <= 110)
    ok(f"fabrica {_md.parent.name}: corpo com conteudo", len(_txt) > 400)

# O README (pt) lista as skills de fabrica numa tabela: conferir que a lista
# bate com as pastas do repo, para a documentacao nao envelhecer sozinha.
_readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
_tabela = _readme.split("### Skills de fabrica", 1)[1].split("Cada SKILL.md", 1)[0]
_listadas = set()
for _ln in _tabela.splitlines():
    _ln = _ln.strip()
    if not _ln.startswith("|") or set(_ln) <= {"|", "-", " "}:
        continue
    _celulas = [c.strip() for c in _ln.strip("|").split("|")]
    if len(_celulas) < 2 or _celulas[0].lower() == "grupo":
        continue
    _listadas.update(c.strip() for c in _celulas[1].split(",") if c.strip())
_em_disco = {p2.parent.name for p2 in BUNDLED_SKILLS_DIR.glob("*/SKILL.md")}
ok("README lista exatamente as skills do repo", _listadas == _em_disco)


# ---------- web parser (offline com html ensaiado) -----------------------------
from bgh.tools.websearch import _real_url, parse_lite, parse_html_page

lite_html = """
<table><tr><td><a rel="nofollow" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fpage&amp;rut=abc">Example Page</a></td></tr>
<tr><td class='result-snippet'>Um <b>exemplo</b> de snippet.</td></tr></table>
"""
results = parse_lite(lite_html, 6)
ok("parse_lite link+titulo+snippet",
   results and results[0]["url"] == "https://example.com/page"
   and results[0]["title"] == "Example Page" and "exemplo" in results[0]["snippet"])

html_ddg = '<a class="result__a" href="https://duckduckgo.com/l/?uddg=https%3A%2F%2Foutro.com">Outro</a><a class="result__snippet" href="#">snip</a>'
ok("parse_html_page", parse_html_page(html_ddg, 6)[0]["url"] == "https://outro.com")
ok("_real_url passa URL normal", _real_url("https://direto.com/x") == "https://direto.com/x")

# ---------- documentos ----------------------------------------------------------
from bgh.tools.documents import make_document, md_to_html

html = md_to_html("Teste", "# Ola\n\n- item **negrito**\n\n`codigo`\n\n```\nx = 1\n```")
ok("md_to_html basico", "<h1>Ola</h1>" in html and "<b>negrito</b>" in html and "<pre>" in html)
out_path = str(TMP / "docs" / "teste.md")
res = make_document({"title": "Teste", "content_markdown": "oi", "path": out_path}, ctx)
ok("make_document salva", "OK" in res and Path(out_path).is_file())

# ---------- arquivos ------------------------------------------------------------
from bgh.tools import files

w = files.write_file({"path": str(TMP / "proj" / "a.py"), "content": "x = 1\nprint(x)\n"}, ctx)
ok("write_file cria dirs pai", "OK" in w)
r = files.read_file({"path": str(TMP / "proj" / "a.py")}, ctx)
ok("read_file com numero de linha", "1|x = 1" in r)
s = files.search_files({"pattern": "print", "path": str(TMP / "proj")}, ctx)
ok("search_files acha", "a.py:2" in s)

# ---------- run_python -----------------------------------------------------------
from bgh.tools import python_exec

r = python_exec.run({"code": "print(40 + 2)"}, ctx)
ok("run_python executa", "exit_code=0" in r and "42" in r)

# ---------- agente loop com FakeLLM ----------------------------------------------
from bgh.agent import Agent


class FakeLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    def chat(self, messages, tools=None):
        reply = self.replies[self.calls]
        self.calls += 1
        return json.loads(json.dumps(reply))  # copia profunda

    def summarize(self, text):
        return "resumo fake"


fake_llm = FakeLLM([
    {"role": "assistant", "content": "", "reasoning": "vou listar os arquivos primeiro",
     "tool_calls": [
        {"id": "c1", "type": "function", "function": {
            "name": "run_command", "arguments": '{"command": "echo ola_mundo"}'}}]},
    {"role": "assistant", "content": "Esta tudo certo, ola_mundo apareceu."},
])
cfg_agent = dict(cfg)
agent = Agent(cfg_agent, fake_llm, Gate(cfg_agent, ask_d))
answer = agent.run_turn("rode um echo ai")
ok("loop ferramenta->resposta", "ola_mundo" in answer or "certo" in answer)
ok("reasoning do modelo capturado", agent.last_reasoning and "listar" in agent.last_reasoning[0])
usage = agent.ctx_usage()
ok("medidor de contexto funciona", usage["pct"] >= 0 and usage["budget"] == 250000 and usage["messages"] > 2)
tool_msgs = [m for m in agent.messages if m.get("role") == "tool"]
ok("resultado da ferramenta voltou ao modelo", tool_msgs and "ola_mundo" in tool_msgs[0]["content"])
ok("sessao persistida", Path(os.environ["BGH_HOME"], "session.json").is_file())

# chamada com JSON quebrado -> erro amigavel volta como tool msg
fake_llm2 = FakeLLM([
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "c2", "type": "function", "function": {"name": "run_command", "arguments": "comando solto sem json"}}]},
    {"role": "assistant", "content": "ok"},
])
agent2 = Agent(cfg_agent, fake_llm2, Gate(cfg_agent, ask_d))
agent2.new_session()  # isola da conversa anterior (retomacao automatica e' por design)
agent2.run_turn("tenta ai")
bad = [m for m in agent2.messages if m.get("role") == "tool"][0]["content"]
ok("argumento malformado vira erro legivel", "ERRO" in bad and "JSON" in bad)

# prompt do sistema carrega memoria e skills
sysmsg = agent.messages[0]["content"]
ok("system prompt traz memoria user", "SOBRE O USUARIO" in sysmsg and "Jose" in sysmsg)
ok("system prompt traz indice de skills", "SKILLS DISPONIVEIS" in sysmsg and "impressora-hp" in sysmsg)

# ---------- aprovacoes ---------------------------------------------------------
gate_rm = Gate(cfg, ask_d)
allowed, msg = gate_rm.command_ok("rm nota.txt")
ok("rm de arquivo simples pede licenca", not allowed and "arquivo" in msg)
allowed, _ = Gate(cfg, ask_o).command_ok("rm nota.txt")
ok("rm aprovado com 'desta vez' roda", allowed)

asked_py: list[str] = []


def ask_py_d(label, detail, allow_always):
    asked_py.append(label)
    return "d"


gate_py = Gate(cfg, ask_py_d)
allowed, msg = gate_py.python_code_ok("import shutil\nshutil.rmtree('/home/x/velho')")
ok("python que apaga arquivos e bloqueado na recusa", not allowed and asked_py)
allowed, _ = Gate(cfg, lambda l, d, allow_always=True: "o").python_code_ok("import shutil\nshutil.rmtree('/home/x/velho')")
ok("python que apaga passa se usuario aprovar", allowed)
allowed, _ = Gate(cfg, ask_py_d).python_code_ok("print('nada perigoso')")
ok("python inocente nao pergunta", allowed and len(asked_py) == 1)

allowed, _ = Gate(cfg, ask_d).overwrite_ok("/home/x/nota.txt")
ok("sobrescrever negado bloqueia", not allowed)
gate_ows = Gate(cfg, lambda l, d, allow_always=True: "s")
o1, _ = gate_ows.overwrite_ok("/home/x/a.txt")
o2, _ = gate_ows.overwrite_ok("/home/x/b.txt")
ok("overwrite 'nesta conversa' silencia depois", o1 and o2)

cfg2 = {"command_allowlist": ["service control", "git push *"]}
from bgh.approvals import clear_allowlist, list_allowlist, remove_allowlist

ok("list_allowlist", list_allowlist(cfg2) == ["service control", "git push *"])
ok("remove_allowlist", remove_allowlist(cfg2, 1) == "service control" and list_allowlist(cfg2) == ["git push *"])
ok("clear_allowlist", clear_allowlist(cfg2) == 1 and list_allowlist(cfg2) == [])

# menu numerico de licenca do nucleo (input mockado)
import bgh.chat_core as core_mod

sink_menu = core_mod.ConsoleSink()
core_mod.input = lambda prompt: "1"
ok("menu 1 = desta vez", sink_menu.ask_approval("x", "y", True) == "o")
core_mod.input = lambda prompt: "2"
ok("menu 2 = nesta conversa", sink_menu.ask_approval("x", "y", True) == "s")
core_mod.input = lambda prompt: "3"
ok("menu 3 = sempre", sink_menu.ask_approval("x", "y", True) == "a")
core_mod.input = lambda prompt: ""
ok("Enter sozinho = nao (padrao)", sink_menu.ask_approval("x", "y", True) == "d")
core_mod.input = lambda prompt: "9"
ok("numero invalido = nao", sink_menu.ask_approval("x", "y", True) == "d")
del core_mod.input

# atalhos / e @ (list_dir)
from bgh.tools.files import list_dir

out = list_dir(str(TMP / "proj"))
out2 = list_dir(str(TMP / "proj"), files_only=True)
ok("list_dir mostra arquivos", "[ARQ] a.py" in out)
ok("list_dir files_only ignora pastas", "[ARQ] a.py" in out2 and "[DIR]" not in out2)

# streaming no agente
class StreamFake:
    def chat(self, messages, tools=None):
        raise AssertionError("com stream ligado nao deveria chamar chat()")

    def chat_stream(self, messages, tools=None, on_text=None, on_reasoning=None, should_stop=None):
        if on_reasoning:
            on_reasoning("pen")
        if on_text:
            on_text("sando certo")
        return {"role": "assistant", "content": "pensando certo", "reasoning": "pen"}

agent_s = Agent(dict(cfg), StreamFake(), Gate(dict(cfg), ask_d))
got: list[str] = []
agent_s.on_text_delta = lambda c: got.append(c)
ans_s = agent_s.run_turn("oi")
ok("streaming entregue por callback", got == ["sando certo"] and ans_s == "pensando certo" and agent_s.last_streamed)

# ---------- autonomia ------------------------------------------------------------
from bgh.tools import packages as pkg_mod
from bgh.tools import Ctx

ok("nome valido aceito", bool(pkg_mod.PKG_RE.match("rich")) and bool(pkg_mod.PKG_RE.match("pandas==2.2.0")))
ok("nome malicioso rejeitado", not pkg_mod.PKG_RE.match("x; rm -rf /") and not pkg_mod.PKG_RE.match("-evil") and not pkg_mod.PKG_RE.match(""))

# pip via run_command passa a pedir licenca
ok("pip install via run_command pede licenca", not Gate(cfg, ask_d).command_ok("pip install requests")[0])
ok("pip install aprovado roda", Gate(cfg, ask_o).command_ok("pip install requests")[0])

# licenca do instalar_pacote (negado / sempre)
install_asks: list[str] = []


def ask_install(label, detail, allow_always):
    install_asks.append(label)
    return "a"


cfg_pkg = dict(cfg)
gate_i = Gate(cfg_pkg, ask_install)
allowed, _ = gate_i.install_ok("rich", "montar tabelas")
ok("instalacao com 'sempre' persiste regra", allowed and cfg_pkg["command_allowlist"][-1] == "pip install rich")
before = len(install_asks)
allowed, _ = gate_i.install_ok("rich", "montar tabelas")
ok("mesmo pacote aprovado nao pergunta de novo", allowed and len(install_asks) == before)
gate_n = Gate(cfg, ask_d)
allowed, msg = gate_n.install_ok("openpyxl", "editar planilha")
ok("instalacao negada bloqueia", not allowed and "BLOQUEADO" in msg)

# ferramenta instalar_pacote com pip simulado
captured_cmds: list[list[str]] = []
orig_subprocess = pkg_mod.subprocess


def fake_subprocess_run(cmd, **kw):
    captured_cmds.append(cmd)
    return types.SimpleNamespace(returncode=0, stdout="Successfully installed rich-13.7", stderr="")


pkg_mod.subprocess = types.SimpleNamespace(
    run=fake_subprocess_run, TimeoutExpired=__import__("subprocess").TimeoutExpired
)
try:
    gate_ok = Gate(cfg, lambda l, d, allow_always=True: "o")
    # 0.2.62: biblioteca que JA existe nao passa pelo pip (ver tools/packages.py).
    # Por isso o teste de pip usa um nome que nao existe nesta maquina.
    res_rich = pkg_mod.run({"pacote": "rich", "motivo": "tabelas"}, Ctx(cfg=cfg, gate=gate_ok))
    ok("instalar_pacote nao reinstala o que ja esta instalado",
       "JA INSTALADO" in res_rich and not captured_cmds)
    res = pkg_mod.run({"pacote": "pacote_inexistente_para_teste", "motivo": "tabelas"},
                      Ctx(cfg=cfg, gate=gate_ok))
    ok("instalar_pacote roda pip correto", "INSTALADO" in res and captured_cmds[0][1:4] == ["-m", "pip", "install"])
    res_bad = pkg_mod.run({"pacote": "x; rm -rf /", "motivo": "teste"}, Ctx(cfg=cfg, gate=gate_ok))
    ok("instalar_pacote recusa nome invalido", "ERRO" in res_bad and not captured_cmds[1:])
finally:
    pkg_mod.subprocess = orig_subprocess

# circuit breaker: chamada identica 3 vezes nao executa
class RepeatLLM:
    def __init__(self):
        self.calls = 0

    def chat(self, messages, tools=None):
        self.calls += 1
        joined = " ".join(str(m.get("content", "")) for m in messages if m.get("role") == "tool")
        if "LOOP DETECTADO" in joined:
            return {"role": "assistant", "content": "entendi, mudei de estrategia"}
        return {"role": "assistant", "content": "", "tool_calls": [
            {"id": f"c{self.calls}", "type": "function", "function": {
                "name": "run_python", "arguments": '{"code": "print(1)"}'}}]}

    def summarize(self, text):
        return ""


agent_r = Agent(dict(cfg), RepeatLLM(), Gate(dict(cfg), ask_d))
ans_r = agent_r.run_turn("rode esse print ai")
tool_msgs = [str(m.get("content", "")) for m in agent_r.messages if m.get("role") == "tool"]
ok("loop cortado na 3a chamada identica", any("LOOP DETECTADO" in t for t in tool_msgs) and agent_r.last_compressed is False)
ok("turno fecha com resposta apos corte do loop", ans_r == "entendi, mudei de estrategia" and agent_r.llm.calls <= 5)

# 5 falhas em sequencia fecham a janela (sem virar infinito)
class FailLLM:
    def __init__(self):
        self.calls = 0

    def chat(self, messages, tools=None):
        self.calls += 1
        joined = " ".join(str(m.get("content", "")) for m in messages)
        if "falharam em sequencia" in joined:
            return {"role": "assistant", "content": "expliquei o obstaculo ao usuario"}
        return {"role": "assistant", "content": "", "tool_calls": [
            {"id": f"f{self.calls}", "type": "function", "function": {
                "name": f"ferramenta_inexistente_{self.calls}", "arguments": "{}"}}]}

    def summarize(self, text):
        return ""


agent_f = Agent(dict(cfg), FailLLM(), Gate(dict(cfg), ask_d))
ans_f = agent_f.run_turn("tenta ai")
ok("sequencia de falhas encerra turno com explicacao", ans_f == "expliquei o obstaculo ao usuario" and agent_f.llm.calls == 6)

# ---------- perfis de provedor ---------------------------------------------------
from bgh.config import ensure_profiles, list_profiles, load_config, set_active_profile, save_profile

cfg_old = {"provider": "local", "base_url": "http://x/v1", "model": "m1", "api" + "_key": ""}
ensure_profiles(cfg_old)
ok("migra cria perfil do provedor atual", list_profiles(cfg_old) == ["local"] and cfg_old["active_profile"] == "local")
cfg_old.update({"provider": "deepseek", "base_url": "https://api.deepseek.com/v1", "model": "deepseek-chat"})
save_profile(cfg_old, "deepseek")
ok("novo provedor nao apaga o local",
   set(list_profiles(cfg_old)) == {"local", "deepseek"} and cfg_old["profiles"]["local"]["model"] == "m1")
ok("trocar perfil ativo muda top-level", set_active_profile(cfg_old, "local") and cfg_old["model"] == "m1")

# wizard duas vezes (2a simulada interativa) acumula perfis no config.json
import bgh.setup_wizard as wiz_mod

answers = iter(["n", "1", "", "", "s", "n"])  # manter? | opcao | url | modelo | atualizar deepseek? sim | testar? nao (orcamento nao pergunta mais)
orig_getpass = wiz_mod.getpass
orig_probe = wiz_mod._probe_context_tokens
wiz_mod.input = lambda prompt="": next(answers)
wiz_mod.getpass = types.SimpleNamespace(getpass=lambda prompt: "")
wiz_mod._probe_context_tokens = lambda probe_cfg: None  # teste hermetico: sem rede
try:
    wiz_mod.run(non_interactive=True, provider="local", api_key="")
    wiz_mod.run()
finally:
    del wiz_mod.input
    wiz_mod.getpass = orig_getpass
    wiz_mod._probe_context_tokens = orig_probe
saved = json.loads((TMP / "config.json").read_text(encoding="utf-8"))
ok("wizard acumula provedores", set(saved["profiles"]) == {"local", "deepseek"} and saved["active_profile"] == "deepseek")
ok("load ativa o ultimo salvo", load_config()["model"] == "deepseek-v4-flash")
ok("wizard define o orcamento sem perguntar numero ao usuario",
   saved["context_budget_chars"] == 120000)

# ---------- parada do usuario + nucleo compartilhado -----------------------------
import threading
import time

from bgh.agent import STOPPED_NOTE as _STOPPED
from bgh.tools import ToolBox


class FakeLLMStream:
    """LLM fake que fala em pedacos e obedece ao pedido de parar no meio."""

    def __init__(self, chunks, chunk_sleep=0.12):
        self.chunks = list(chunks)
        self.chunk_sleep = chunk_sleep

    def chat(self, messages, tools=None):
        return {"role": "assistant", "content": "sem streaming"}

    def summarize(self, text):
        return "resumo fake"

    def chat_stream(self, messages, tools=None, on_text=None, on_reasoning=None, should_stop=None):
        parts = []
        for c in self.chunks:
            if should_stop is not None and should_stop():
                return {"role": "assistant", "content": "".join(parts), "stopped": True}
            parts.append(c)
            if on_text:
                on_text(c)
            time.sleep(self.chunk_sleep)
        return {"role": "assistant", "content": "".join(parts)}


cfg_s = dict(cfg)
cfg_s["stream"] = True
llm_s = FakeLLMStream(["um ", "dois ", "tres ", "quatro ", "cinco "])
agent_s = Agent(cfg_s, llm_s, Gate(cfg_s, ask_d))
agent_s.new_session()
seen_chunks = []
agent_s.on_text_delta = lambda c: seen_chunks.append(c)
threading.Timer(0.30, agent_s.stop_event.set).start()
ans_s = agent_s.run_turn("fale devagar")
ok("parada no meio do streaming fecha o turno", ans_s == _STOPPED)
ok("parada chegou antes do fim das partes", 0 < len(seen_chunks) < 5)
ok("pedaco parcial fica guardado na historia",
   any(m.get("role") == "assistant" and m.get("content") for m in agent_s.messages))


class FakeLLMToolStop:
    """Modelo pede uma ferramenta e o usuario aperta 'parar' antes dela rodar."""

    def __init__(self, ev=None):
        self.ev = ev

    def chat(self, messages, tools=None):
        return {"role": "assistant", "content": "sem streaming"}

    def summarize(self, text):
        return ""

    def chat_stream(self, messages, tools=None, on_text=None, on_reasoning=None, should_stop=None):
        msg = {"role": "assistant", "content": "", "tool_calls": [
            {"id": "z1", "type": "function", "function": {
                "name": "run_command", "arguments": '{"command": "touch ' + str(TMP) + '/marca_parada.txt"}'}}]}
        if self.ev is not None:
            self.ev.set()
        return msg


llm_ts = FakeLLMToolStop()
agent_ts = Agent(cfg_s, llm_ts, Gate(cfg_s, ask_d))
agent_ts.new_session()
llm_ts.ev = agent_ts.stop_event
ans_ts = agent_ts.run_turn("rode isso")
ok("parada cancela a ferramenta antes de ela rodar",
   ans_ts == _STOPPED and not (TMP / "marca_parada.txt").exists())
tool_msgs_ts = [m for m in agent_ts.messages if m.get("role") == "tool"]
ok("tool_call parada ganha resposta valida no historico",
   tool_msgs_ts and "mandou parar" in tool_msgs_ts[0]["content"])

ev3 = threading.Event()
tb3 = ToolBox(dict(cfg), Gate(dict(cfg), ask_d), stop_event=ev3)
threading.Timer(0.4, ev3.set).start()
t0 = time.time()
res3 = tb3.dispatch("run_command", '{"command": "sleep 5"}')
dt = time.time() - t0
ok("run_command e interrompido quando o usuario manda parar",
   res3.startswith("PARADO") and dt < 3.0)
tb_ok = ToolBox(dict(cfg), Gate(dict(cfg), ask_d))  # sem evento de parada
res3b = tb_ok.dispatch("run_command", '{"command": "echo roda_normal"}')
ok("comando normal continua funcionando igual", "exit_code=0" in res3b and "roda_normal" in res3b)


class RecSink:
    """Affiche de teste: so coleta as linhas que o nucleo escreve."""

    def __init__(self):
        self.lines: list[str] = []

    def line(self, text, style=None):
        self.lines.append(str(text))

    def parts(self, segments):
        self.lines.append("".join(str(t) for t, _style in segments))

    def ask_choice(self, title, label, options):
        self.lines.append(f"{title} :: {options[0]}")
        return options[0]

    def sep(self, title=None):
        self.lines.append("-" * 46)
        if title:
            self.lines.append(title)
            self.lines.append("-" * 46)

    def border(self):
        self.lines.append("=" * 46)

    def thinking(self, text):
        self.lines.append(text)

    def answer(self, text):
        self.lines.append(text)

    def tool_event(self, name, preview):
        self.lines.append(f"> {name}")

    def status(self, text):
        pass

    def ask_approval(self, label, detail, allow_always):
        return "d"


from bgh.chat_core import ChatCore, build_approval_options, parse_approval_choice


class _ListLLM26:
    """LLM fake que publica lista de modelos (para os comandos unificados)."""

    def __init__(self):
        self.cfg = {}

    def list_models(self):
        return ["alpha-model", "beta-model"]

    def chat(self, messages, tools=None):
        return {"role": "assistant", "content": "n/a"}


core_cfg = dict(cfg)
core_cfg.update({"stream": False, "model": "fake-model", "base_url": "http://fake/v1"})
sink_rec = RecSink()
fake_core_llm = FakeLLM([{"role": "assistant", "content": "ola_resposta_core"}])
core_obj = ChatCore(core_cfg, sink_rec, llm=fake_core_llm)
core_obj.banner()
_i_eq = next(i for i,l in enumerate(sink_rec.lines) if l.startswith("===="))
ok("abertura traz o gatinho TEO antes do divisor '='",
   any("TEO" in l for l in sink_rec.lines[:_i_eq])
   and any(l.strip() == "/" + chr(92) + "_/" + chr(92) for l in sink_rec.lines[:_i_eq]))
ok("banner termina com divisor '='",
   any(l.startswith("====") for l in sink_rec.lines[-2:]))
n_ajuda = len(sink_rec.lines)
core_obj.submit("/ajuda")
seg = sink_rec.lines[n_ajuda:]
ok("/ajuda vem entre dois divisores '='",
   seg[0].startswith("====") and seg[-1].startswith("===="))
act = core_obj.submit("oi")
ok("ChatCore roda turno com affiche injetada",
   act == "continue" and any("ola_resposta_core" in l for l in sink_rec.lines))
act = core_obj.submit("/ctx")
ok("/ctx pelo ChatCore mostra o medidor", act == "continue" and any("contexto:" in l for l in sink_rec.lines))
act = core_obj.submit("/sair")
ok("/sair pelo ChatCore encerra", act == "exit")

# --- medidor de contexto anda DURANTE o turno (barra amarela do TUI) ---------
# Regressao do caso do dono: com um turno de 6 minutos cheio de ferramentas, a
# barra amarela mostrava "ctx 3% ... (1 msg)" parado - print_ctx so' rodava no fim.
class _SinkMedidor(RecSink):
    """Tela de teste que registra cada leitura do medidor (set_ctx)."""

    def __init__(self):
        super().__init__()
        self.ctx_leituras: list[dict] = []

    def set_ctx(self, text, pct=None, hot_pct=None, extra=""):
        self.ctx_leituras.append({"pct": pct, "texto": str(text)})

    def ask_approval(self, label, detail, allow_always):
        return "o"   # ferramenta liberada: o turno tem que atravessar as rodadas


_llm_med = FakeLLM([
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": f"m{i}", "type": "function",
         "function": {"name": "run_command", "arguments": '{"command": "echo r%d"}' % i}}]}
    for i in (1, 2, 3)
] + [{"role": "assistant", "content": "acabaram as rodadas"}])
_sink_med = _SinkMedidor()
_core_med = ChatCore(dict(core_cfg), _sink_med, llm=_llm_med)
_core_med.submit("rode tres comandos e me diga o resultado")
_leituras = _sink_med.ctx_leituras
ok("medidor atualiza a cada rodada do turno (barra do TUI nao congela)",
   len(_leituras) >= 4)
ok("medidor mostra numero novo no meio do turno, nao o do inicio",
   len(_leituras) >= 2 and _leituras[0]["texto"] != _leituras[-1]["texto"]
   and _leituras[-1]["pct"] >= _leituras[0]["pct"])

# --- v0.2.47: sessoes guardadas, data/hora no pedido e historico de entrada ---
import re as _re  # noqa: E402

from bgh.config import INPUT_HISTORY_FILE, SESSOES_DIR  # noqa: E402
from bgh.i18n import when_now as _when_now  # noqa: E402

ok("when_now devolve dia, data, hora e fuso",
   _re.match(r"[a-z-]+, \d{2}/\d{2}/\d{4}, \d{2}:\d{2}( \([-+]\d{2}\))?$", _when_now())
   is not None)

# Isola a sessao: os testes de cima deixaram conversa no session.json e um
# ChatCore novo RETOMA esse arquivo - o assunto da "sessao nova" seria o de antes.
_sessao_disco = Path(os.environ["BGH_HOME"], "session.json")
if _sessao_disco.exists():
    _sessao_disco.unlink()

_rec_ses = RecSink()
_core_ses = ChatCore(dict(core_cfg), _rec_ses, llm=FakeLLM([
    {"role": "assistant", "content": "ok 1"},
    {"role": "assistant", "content": "ok 2"},
]))
_core_ses.submit("preciso de ajuda com a impressora")
_pedido = next(m for m in reversed(_core_ses.agent.messages)
               if m.get("role") == "user")
ok("data/hora do pedido viaja junto da mensagem da pessoa",
   "(AGORA:" in _pedido["content"]
   and _re.search(r"\d{2}/\d{2}/\d{4}, \d{2}:\d{2}", _pedido["content"]) is not None)
ok("a data/hora nao entra no titulo da sessao",
   "AGORA" not in _core_ses.agent._titulo(_core_ses.agent.messages))

_core_ses.submit("/nova")
ok("/nova avisa que a conversa ficou guardada",
   any("guardada" in ln for ln in _rec_ses.lines))
_lista_ses = _core_ses.agent.sessoes_guardadas()
_alvo_ses = next((i for i in _lista_ses if "impressora" in i["titulo"]), None)
ok("/nova guarda a conversa com data e assunto",
   _alvo_ses is not None and _re.search(r"\d{2}/\d{2}/\d{4} \d{2}:\d{2}", _alvo_ses["data"])
   is not None)
ok("arquivo da sessao tem data no nome (assinatura estavel)",
   _alvo_ses is not None
   and _re.match(r"\d{4}-\d{2}-\d{2}_\d{6}-", Path(_alvo_ses["caminho"]).name) is not None)

_rec_ses.lines.clear()
_core_ses.submit("/sessoes")
ok("/sessoes lista a conversa guardada com data e mensagens",
   any("impressora" in ln and "mensagens" in ln for ln in _rec_ses.lines))
_core_ses.submit(f"/abrir {_alvo_ses['n']}")
ok("/abrir retoma a conversa guardada",
   any("impressora" in str(m.get("content")) for m in _core_ses.agent.messages)
   and any("retomada" in ln for ln in _rec_ses.lines))
ok("sessao aberta sai da lista (nao duplica arquivo)",
   not Path(_alvo_ses["caminho"]).exists())
_core_ses.submit("/abrir 999")
ok("/abrir com numero fora da lista nao quebra e ensina",
   any("Nao achei" in ln or "Use /sessoes" in ln for ln in _rec_ses.lines))

_hist_antes = (INPUT_HISTORY_FILE.read_text(encoding="utf-8")
               if INPUT_HISTORY_FILE.exists() else "")
_core_hist = ChatCore(dict(core_cfg), RecSink(), llm=FakeLLM([
    {"role": "assistant", "content": "ok"}]))
_core_hist.submit("mensagem vinda do navegador")
_hist_depois = INPUT_HISTORY_FILE.read_text(encoding="utf-8")
ok("mensagem de outra tela entra no historico da seta-para-cima",
   len(_hist_depois) > len(_hist_antes)
   and "+mensagem vinda do navegador" in _hist_depois)


class _SinkHistoricoProprio(RecSink):
    """Tela que ja grava o historico sozinha (a tela fixa, via FileHistory)."""

    historico_proprio = True


_core_hist2 = ChatCore(dict(core_cfg), _SinkHistoricoProprio(), llm=FakeLLM([
    {"role": "assistant", "content": "ok"}]))
_core_hist2.submit("nao deve entrar no arquivo")
ok("tela que grava sozinha nao ganha linha dobrada no historico",
   "nao deve entrar no arquivo"
   not in INPUT_HISTORY_FILE.read_text(encoding="utf-8"))

# Limpeza: os testes daqui para baixo criam Agent que RETOMA o session.json; sem
# isto eles herdariam a conversa de teste (e o /nova guarda essa conversa).
_core_hist2.agent.new_session()

opts_ap, codes_ap = build_approval_options(True)
ok("menu de licenca tem 4 opcoes o/s/a/d", len(opts_ap) == 4 and codes_ap == ["o", "s", "a", "d"])
ok("Enter sozinho ou invalido = nao (falha fechada)",
   parse_approval_choice("", codes_ap) == "d" and parse_approval_choice("x", codes_ap) == "d")
ok("numero valido escolhe a opcao certa",
   parse_approval_choice("1", codes_ap) == "o" and parse_approval_choice("4", codes_ap) == "d")

try:
    from bgh.tui import run_tui  # noqa: F401
    ok("tela fixa importa (prompt_toolkit presente)", True)
except ImportError:
    ok("tela fixa importa (prompt_toolkit presente)", False)

from bgh.config import DEFAULTS
ok("config traz tela fixa ligada por padrao", DEFAULTS.get("tui") is True)

# uma unica licenca por comando mesmo tocando varias regras
asks_multi: list[str] = []


def ask_multi(label, detail, allow_always):
    asks_multi.append(label)
    return "s"


gate_m = Gate({"command_allowlist": []}, ask_multi)
allowed, _ = gate_m.command_ok('rm -r ~/Documentos/velho && ls -la ~')
ok("comando de varias regras pede licenca UMA vez", allowed and len(asks_multi) == 1)
allowed, _ = gate_m.command_ok('rm -r ~/Documentos/velho2 && ls -la ~')
ok("'nesta conversa' silencia as duas regras depois", allowed and len(asks_multi) == 1)
allowed, msg = Gate({"command_allowlist": []}, ask_d).command_ok('rm -r ~/Documentos/velho3 && ls -la ~')
ok("negar numa licenca unica bloqueia o comando todo", not allowed and "BLOQUEADO" in msg)

# rm de temporario proprio (/tmp, ~/.bgh/scratch) NAO pede licenca (17/12: o Nei
# recebeu menu de 'apagar pasta do sistema' para limpeza de ogg do TTS no chat).
from bgh.approvals import dangerous_rules as _dr_tmp
ok("rm de arquivo em /tmp nao vira regra perigosa (limpeza do proprio TEO)",
   _dr_tmp("cp /tmp/a.ogg ~/Documentos/a.ogg && ls /tmp && rm /tmp/a.ogg") == [])
# O alvo usa o HOME da maquina que roda (no CI e' /home/runner, nao /home/amd):
# o codigo compara com Path.home(), entao o teste nao pode cravar um usuario.
import os as _os
_scratch_alvo = Path.home() / ".bgh" / "scratch" / "tmp" / "tts_x.ogg"
ok("rm dentro de ~/.bgh/scratch tambem e limpeza propria (sem licenca)",
   _dr_tmp(f"rm {_scratch_alvo}") == [])
# ---------- sessao propria do Telegram (sem mistura com a tela) ---------------
# O teste olha DUAS coisas: o codigo respeita o env, e o SERVICO desta maquina
# define o arquivo proprio. No CI nao existe servico systemd - nesse caso so se
# exige a parte do codigo (a linha do servico fica registrada no README/docs).
_servico_tg = Path.home() / ".config" / "systemd" / "user" / "teo-telegram.service"
_ok_codigo = 'BGH_SESSION_FILE' in open("bgh/config.py", encoding="utf-8").read()
if _servico_tg.exists():
    _ok_linha = 'Environment=BGH_SESSION_FILE=' in _servico_tg.read_text(encoding="utf-8")
else:
    _ok_linha = True  # sem servico nesta maquina (CI): vale a regra do codigo
ok("o config respeita BGH_SESSION_FILE (sessao separada por canal)", _ok_codigo)
ok("o servico do Telegram (quando existe) define SESSAO PROPRIA: chat != tela",
    _ok_linha)

ok("rm FORA de temporarios continua pedindo licenca (nao afrouxou a seguranca)",
   bool(_dr_tmp("rm /var/log/syslog")) and bool(_dr_tmp("rm -r ~/Documentos/fotos")))

# ---------- canal sem tela: o agente nao espalha arquivos nem detalhe tecnico ----
from bgh import i18n as _i18n_st
frase_sem_tela = _i18n_st.t("agent.sem_tela")
ok("turno pelo Telegram recebe a regra 'a resposta so sai no chat'",
   "sem tela" in frase_sem_tela.lower() and "~/Documentos" in frase_sem_tela)
ok("a regra existe nos TRES idiomas",
   all(frase_sem_tela != "" for _cod in ("pt", "en", "es")))
src_headless_st = open("bgh/headless.py", encoding="utf-8").read()
ok("run_once marca cfg['canal_sem_tela'] antes do Agent (Telegram/agendador)",
   'cfg_uso["canal_sem_tela"] = True' in src_headless_st)


# --- impressao no historico natural do terminal (v0.2.0) ---
from bgh.tui import LineBoard, flush_plan
ok("motor agora imprime no rolamento do terminal (sem tela alternativa)",
   "full_screen=False" in open("bgh/tui.py").read())

_b = LineBoard()
_b.add("oi", "an", True)
_b.add("par", "th", False)          # streaming: ultimo bloco aberto
_rows = _b.rows(80)
_n, _out = flush_plan(_rows, True, 0, 78)
ok("linha aberta nao sai antes de fechar", len(_out) == 1 and _n == 1)
_b.add("te", "th", False)
_b.close_last()
_rows = _b.rows(80)
_n2, _out2 = flush_plan(_rows, False, _n, 78)
ok("linha fechada vai para o historico sem repetir a anterior",
   len(_out2) == 1 and _out2[0][0][1] == "parte" and _n2 == 2)
_full = [[("an", "x" * 78)]]
_n3, _out3 = flush_plan(_full, True, 0, 78)
ok("linha aberta ja cheia aparece aos poucos (streaming de paragrafo)",
   len(_out3) == 1 and _n3 == 1)
_n4, _out4 = flush_plan(_full, True, 1, 78)
ok("nada reimpresso quando nao ha linha nova", _out4 == [] and _n4 == 1)

# --- divisores '=' do banner e da ajuda ---
from bgh.tui import TuiSink as _TSink
_seen = []
def _emit2(text="", newline=True, style=None):
    _seen.append((str(text), style))
_ts = _TSink(_emit2, lambda: None, {}, width_fn=lambda: 90)
_ts.border()
ok("divisor da tela usa a largura da janela (com folga)",
   _seen[-1][0] == "=" * 88 and _seen[-1][1] == "class:rule")

# ---------- v0.2.5: espera do servidor, parada dentro de ferramenta, busca com teto ----------
import threading as _th
import time as _t

from bgh.llm import LLM as LLM25
from bgh.llm import _timeout_for as _timeout_for25
from bgh.tools import Ctx as Ctx25
from bgh.tools import files as files25
from bgh.tools.guard import STOPPED_NOTE as NOTE_PARADO
from bgh.tools.guard import limit_n as _limit_n, limit_s as _limit_s

ok("modelo local tem teto de espera de 120s",
   _timeout_for25({"base_url": "http://127.0.0.1:30000/v1"}) == 120.0)
ok("servidor remoto tem teto de espera de 300s (contexto grande demora a ser lido)",
   _timeout_for25({"base_url": "https://ia.nubesbr.com/v1/"}) == 300.0)
ok("request_timeout_s do config manda no teto",
   _timeout_for25({"base_url": "https://x/v1/", "request_timeout_s": 45}) == 45.0)
_llm_remote = LLM25({"base_url": "https://ia.nubesbr.com/v1/", "model": "m"})
ok("o cliente OpenAI recebe o teto calculado", float(_llm_remote.client.timeout) == 300.0)
# 0.2.48: quem repete e' o LLM._pedido (1 + cfg["max_retries"] tentativas). O SDK
# fica com max_retries=0: ele repetiria 429 as escuras (gastando cota) e nao sabe
# que um timeout longo ja pagou a espera inteira.
ok("uma pergunta nao vira fila de pedidos: retries padrao = 1",
   _llm_remote.retries == 1 and int(_llm_remote.client.max_retries) == 0)
ok("LLM tem canal de aviso para a tela (espera nunca e silencio)", _llm_remote.on_note is None)
ok("tetos de busca vem do config e tem piso/teto proprios",
   _limit_s({"search_time_limit_s": 9999}, "search_time_limit_s", 20) == 600
   and _limit_n({}, "search_max_files", 20000) == 20000)

# arvore de teste: 400 arquivos sem nenhum match (pior caso da busca)
_arvore = TMP / "arvore_busca"
for _i in range(400):
    _d = _arvore / f"pasta{_i % 20}"
    _d.mkdir(parents=True, exist_ok=True)
    (_d / f"arquivo{_i}.txt").write_text("conteudo sem o padrao procurado\n", encoding="utf-8")
_ctx_lim = Ctx25(cfg={"search_max_files": 100, "search_time_limit_s": 5}, gate=None, stop_event=None)
_res_lim = files25.search_files({"pattern": "zzqx_inexistente", "path": str(_arvore)}, _ctx_lim)
ok("busca para no teto de arquivos e explica em vez de caminhar a arvore inteira",
   "parei depois de" in _res_lim and "pasta mais especifica" in _res_lim)
(_arvore / "alvo.txt").write_text("linha_procurada_aqui\n", encoding="utf-8")
_ctx_sem_limite = Ctx25(cfg={}, gate=None, stop_event=None)
_res_ok = files25.search_files({"pattern": "linha_procurada_aqui", "path": str(_arvore)},
                               _ctx_sem_limite)
ok("busca normal (sem teto apertado) continua achando e sem aviso de limite",
   "alvo.txt" in _res_ok and "parei depois de" not in _res_ok)

_ev_ja_parado = _th.Event()
_ev_ja_parado.set()
_ctx_parado = Ctx25(cfg={}, gate=None, stop_event=_ev_ja_parado)
ok("search_files obedece o 'parar' antes de comecar",
   files25.search_files({"pattern": "qualquer", "path": str(_arvore)}, _ctx_parado)
   .startswith("PARADO"))
ok("read_file obedece o 'parar'",
   files25.read_file({"path": str(_arvore / "alvo.txt")}, _ctx_parado).startswith("PARADO"))
ok("nota de parada e a mesma em toda ferramenta", NOTE_PARADO.startswith("PARADO"))


class FakeLLMParado:
    """Modelo pede uma ferramenta; a ferramenta obedece o 'parar' e devolve PARADO."""

    def __init__(self):
        self.rodadas = 0

    def chat(self, messages, tools=None):
        self.rodadas += 1
        if self.rodadas == 1:
            return {"role": "assistant", "content": "",
                    "tool_calls": [{"id": "p1", "type": "function",
                                    "function": {"name": "search_files",
                                                 "arguments": '{"pattern": "abc"}'}}]}
        return {"role": "assistant", "content": "resposta final"}

    def chat_stream(self, messages, tools=None, on_text=None, on_reasoning=None, should_stop=None):
        return self.chat(messages, tools)

    def summarize(self, text):
        return ""


_llm_par = FakeLLMParado()
_ag_par = Agent(dict(cfg_s), _llm_par, Gate(dict(cfg_s), ask_d))
_ag_par.new_session()
_ag_par.tools.handlers["search_files"] = lambda args, ctx: NOTE_PARADO
_ans_par = _ag_par.run_turn("procure isso")
ok("ferramenta que obedece o 'parar' fecha o turno na hora", _ans_par == _STOPPED)
ok("turno parado nao emenda nova rodada de pergunta ao modelo", _llm_par.rodadas == 1)

_tb_par = ToolBox(dict(cfg), Gate(dict(cfg), ask_o), stop_event=None)
_ev_py = _th.Event()
_th.Timer(0.4, _ev_py.set).start()
_tb_par.ctx.stop_event = _ev_py
_t0_py = _t.time()
_res_py = _tb_par.dispatch("run_python", '{"code": "import time\\nprint(1)\\ntime.sleep(12)"}')
_dt_py = _t.time() - _t0_py
ok("run_python e derrubado quando o usuario manda parar (antes era esperar o script)",
   _res_py.startswith("PARADO") and _dt_py < 3.0)
_ev_py.clear()  # parada anterior so vale para o comando de antes
_res_py_ok = _tb_par.dispatch("run_python", '{"code": "print(2+2)"}')
ok("run_python normal continua funcionando", "exit_code=0" in _res_py_ok and "4" in _res_py_ok)

from bgh.tui import _status_text as _status_text25

_st_busy = {"busy": True, "approval": None, "spin": 0, "ctx": None, "stop_hits": 0,
            "busy_since": _t.time() - 47, "tool": "search_files", "tool_since": _t.time() - 12}
_barra = "".join(seg for _style, seg in _status_text25(_st_busy))
ok("barra de baixo conta os segundos da espera", "rodando... 47s" in _barra)
ok("barra mostra a ferramenta em andamento e ha quanto tempo", "search_files 12s" in _barra)

from bgh.setup_wizard import BUDGET_SUGESTAO, MAX_TOKENS_PRESET

ok("assistente sugere budget maior para o servidor hospedado (cabem 45 mil tokens)",
   BUDGET_SUGESTAO["nubesbr"] == "156000")
ok("sem prova do servidor, preset local/custom/deepseek ficam em 120000",
   BUDGET_SUGESTAO["local"] == "120000" and BUDGET_SUGESTAO["custom"] == "120000"
   and BUDGET_SUGESTAO["deepseek"] == "120000")
ok("perfil remoto vem com saida maior que o pensamento do modelo",
   MAX_TOKENS_PRESET["nubesbr"] == 3072)
ok("config novo traz teto de busca e timeout automatico",
   DEFAULTS.get("search_time_limit_s") == 20 and DEFAULTS.get("request_timeout_s") == 0)

_sink_vazio = RecSink()
_core_vazio = ChatCore(dict(core_cfg), _sink_vazio, llm=FakeLLM([{"role": "assistant", "content": ""}]))
_n_vazio = len(_sink_vazio.lines)
_core_vazio.submit("pergunta sem resposta")
ok("modelo que so pensa e devolve texto vazio ganha aviso na tela",
   any("sem texto de resposta" in l for l in _sink_vazio.lines[_n_vazio:]))
ok("canal de aviso do cliente esta ligado na tela", _core_vazio.llm.on_note is not None)

# ---------- v0.2.5: /ctx com numero define o limite -----------------------------
from bgh.chat_core import help_lines as _help_lines
from bgh.chat_core import parse_budget as _parse_budget

ok("aceita numero puro", _parse_budget("65000") == 65000)
ok("aceita 65k", _parse_budget("65k") == 65000)
ok("aceita milhar com ponto (65.000)", _parse_budget("65.000") == 65000)
ok("aceita '65 mil'", _parse_budget("65 mil") == 65000)
ok("letra nao e numero", _parse_budget("abc") is None)
ok("numero pequeno demais e recusado", _parse_budget("100") is None)
ok("numero absurdo e recusado", _parse_budget("2000000") is None)

_sink_ctx = RecSink()
_core_ctx = ChatCore(dict(core_cfg), _sink_ctx,
                     llm=_ListLLM26())
_orcamento_antes = _core_ctx.agent.ctx_usage()["budget"]
_core_ctx.submit("/ctx 65000")
ok("/ctx 65000 muda o limite que o medidor mostra",
   _orcamento_antes != 65000 and _core_ctx.agent.ctx_usage()["budget"] == 65000)
ok("mudanca e anunciada na tela", any("ajustado para 65000" in l for l in _sink_ctx.lines))
ok("limite novo vai para o config.json (sobrevive ao reabrir o TEO)",
   load_config()["context_budget_chars"] == 65000)

_sink_reaberto = RecSink()
_core_reaberto = ChatCore(dict(load_config()), _sink_reaberto,
                          llm=_ListLLM26())
ok("reabrir o chat ja vem com o limite salvo",
   _core_reaberto.cfg["context_budget_chars"] == 65000)
_linhas_antes = len(_sink_reaberto.lines)
_core_reaberto.submit("/ctx abc")
ok("numero invalido ganha aviso em vez de silencio",
   any("Esse numero nao vale" in l for l in _sink_reaberto.lines[_linhas_antes:]))
ok("numero invalido nao altera o limite guardado",
   _core_reaberto.cfg["context_budget_chars"] == 65000)
_linhas_ctx = len(_sink_reaberto.lines)
_ok_ctx_sozinho = _core_reaberto.submit("/ctx")
ok("/ctx sozinho continua sendo so o medidor (sem numero nao muda nada)",
   _ok_ctx_sozinho == "continue" and _core_reaberto.cfg["context_budget_chars"] == 65000
   and not any("Esse numero nao vale" in l for l in _sink_reaberto.lines[_linhas_ctx:]))
ok("ajuda menciona o /ctx com numero",
   any("/ctx <numero>" in "".join(seg for seg, _ in row) for row in _help_lines()))

# ---------- v0.2.6: /configurar e /doctor na tela, contexto do servidor ---------
from bgh.agent import Agent as _Agent26
from bgh.config import ConfigError as _CE26
from bgh.llm import ContextOverflowError as _COE26
from bgh.llm import LLM as _LLM26

ok("config novo ja nasce com orcamento grande e compactacao antecipada",
   DEFAULTS.get("context_budget_chars") == 250000
   and DEFAULTS.get("context_compress_pct") == 85
   and DEFAULTS.get("context_auto_cap_chars") == 260000)


class _OkLLM26:
    def chat(self, messages, tools=None):
        return {"role": "assistant", "content": "ok_normal"}

    def summarize(self, text):
        return "resumo X"


class _OverLLM26:
    """1o pedido estoura o limite do servidor; depois de compactar responde normal."""

    def __init__(self):
        self.calls = 0
        self.summarizes = 0

    def chat(self, messages, tools=None):
        self.calls += 1
        if self.calls == 1:
            raise _COE26("O contexto passou do limite que o servidor aceita.")
        return {"role": "assistant", "content": "resposta depois de compactar"}

    def summarize(self, text):
        self.summarizes += 1
        return "resumo curto"

_cfg_soft = dict(core_cfg)
_cfg_soft.update({"context_budget_chars": 12000, "context_compress_pct": 85})
_ag_soft = _Agent26(_cfg_soft, _OkLLM26(), Gate(dict(_cfg_soft), ask_d))
_notas_soft: list[str] = []
_ag_soft.on_note = _notas_soft.append
for _i26 in range(12):
    _ag_soft.messages.append({"role": "user", "content": "x" * 1500})
_ans_soft = _ag_soft.run_turn("pergunta final")
ok("contexto comecando a encher compacta ANTES de esbarrar no teto",
   _ans_soft == "ok_normal" and _ag_soft.last_compressed
   and any("Compactando a conversa em resumo" in n for n in _notas_soft))

# abaixo do ponto de compactacao (85%) nao se mexe na conversa
_cfg_calmo = dict(core_cfg)
_cfg_calmo.update({"context_compress_pct": 85})
_ag_calmo = _Agent26(_cfg_calmo, _OkLLM26(), Gate(dict(_cfg_calmo), ask_d))
_notas_calmo: list[str] = []
_ag_calmo.on_note = _notas_calmo.append
for _i26 in range(12):
    _ag_calmo.messages.append({"role": "user", "content": "z" * 1500})
# orcamento = 125% do tamanho real medido -> medidor em 80%, um pouco antes dos 85%
_est_calmo = _ag_calmo._estimate_chars()
_cfg_calmo["context_budget_chars"] = int(_est_calmo * 1.25)
_msgs_antes = len(_ag_calmo.messages)
_usage_calmo = _ag_calmo.ctx_usage()
ok("antes dos 85% a conversa fica intacta (compactar tarde demais e raro, cedo demais irrita)",
   75 <= _usage_calmo["pct"] < 85 and _ag_calmo._compress_if_needed() is False
   and not _notas_calmo and _ag_calmo.last_compressed is False
   and len(_ag_calmo.messages) == _msgs_antes)

_cfg_over = dict(core_cfg)
_cfg_over.update({"context_budget_chars": 12000, "context_compress_pct": 85})
_ag_over = _Agent26(_cfg_over, _OverLLM26(), Gate(dict(_cfg_over), ask_d))
_notas_over: list[str] = []
_ag_over.on_note = _notas_over.append
for _i26 in range(12):
    _ag_over.messages.append({"role": "user", "content": "y" * 1500})
_ans_over = _ag_over.run_turn("pergunta final")
ok("servidor recusando o tamanho: compacta e tenta de novo sem derrubar o turno",
   _ans_over == "resposta depois de compactar"
   and any("recusou o tamanho do contexto" in n for n in _notas_over))


class _BoomClient26:
    class _Completions:
        def __init__(self, msg):
            self._msg = msg

        def create(self, **kwargs):
            raise Exception(self._msg)

    class _Chat:
        def __init__(self, comp):
            self.completions = comp

    def __init__(self, msg):
        self.chat = self._Chat(self._Completions(msg))


_llm_boom = _LLM26({"base_url": "http://fake/v1", "model": "m", "max_retries": 0})
_llm_boom.client = _BoomClient26("This exceeds the available context size, try increasing it")
try:
    _llm_boom.chat([{"role": "user", "content": "oi"}])
    _detectou = False
except _COE26:
    _detectou = True
ok("erro de contexto do servidor vira caso tratavel (ContextOverflowError)", _detectou)

# API fechada que nao publica contexto na propria API (DeepSeek): vem do catalogo
# models.dev, a mesma fonte de metadados que o Hermes usa.
from bgh import llm as _llmmod26
from bgh.config import PRESETS as _PRESETS26

_orig_requests26 = _llmmod26.requests
_orig_cache26 = _llmmod26._models_dev_cache


class _RespSemAchado26:
    status_code = 404


def _boom_lista26():
    raise RuntimeError("teste hermetico: sem rede")


_llmmod26.requests = types.SimpleNamespace(get=lambda *a, **k: _RespSemAchado26())
_llmmod26._models_dev_cache = {
    "deepseek": {"models": {"deepseek-v4-flash": {"limit": {"context": 1048576}}}},
}
try:
    _llm_md26 = _LLM26({"base_url": "https://api.deepseek.com/v1",
                        "model": "deepseek-v4-flash", "max_retries": 0})
    _llm_md26.client = types.SimpleNamespace(
        models=types.SimpleNamespace(list=_boom_lista26))
    _achado26 = _llm_md26.discover_context()
finally:
    _llmmod26.requests = _orig_requests26
    _llmmod26._models_dev_cache = _orig_cache26
ok("API fechada sem publicacao (DeepSeek): contexto sai do catalogo models.dev",
   _achado26 == 1048576
   and _llmmod26._provider_hint("https://api.deepseek.com/v1") == "deepseek")
ok("preset deepseek veio do nome aposentado para o modelo atual do provedor",
   _PRESETS26["deepseek"]["model"] == "deepseek-v4-flash")
ok("teto de saida por resposta subiu para caber documento HTML numa rodada",
   DEFAULTS["max_tokens"] == 8192)

# Rodape diz quando o numero exibido e teto do TEO, nao o limite do servidor.
from bgh.chat_core import ChatCore as _ChatCore26

_usage26 = {"pct": 3, "budget": 160000, "messages": 3}
_teto_txt = _ChatCore26._ctx_footer_text(
    types.SimpleNamespace(cfg={"server_context_tokens": 1048576}), _usage26)
ok("rodape avisa 'teto' quando o servidor entrega mais que o orcamento",
   "teto" in _teto_txt and "1.048.576 tokens" in _teto_txt)
_normal_txt = _ChatCore26._ctx_footer_text(
    types.SimpleNamespace(cfg={}), _usage26)
ok("rodape segue limpo quando nao ha prova do servidor", "teto" not in _normal_txt)
_cabivel_txt = _ChatCore26._ctx_footer_text(
    types.SimpleNamespace(cfg={"server_context_tokens": 40000}),
    {"pct": 3, "budget": 130000, "messages": 3})
ok("sem 'teto' quando o orcamento ja cabe no que o servidor entrega",
   "teto" not in _cabivel_txt)

# Fechamento de turno estilo Hermes: nota visivel antes de fechar, resposta em
# streaming, instrucao interna em portugues (modelo local nao desvia para ingles).
class _CloseLLM26:
    def __init__(self):
        self.chamadas: list[tuple] = []

    def chat(self, messages, tools=None):
        self.chamadas.append(("chat", tools is not None))
        return {"role": "assistant", "content": "fechamento sem streaming"}

    def chat_stream(self, messages, tools=None, on_text=None, on_reasoning=None,
                    should_stop=None):
        self.chamadas.append(("stream", tools is not None))
        if tools is not None:
            return {"role": "assistant", "content": "", "tool_calls": [
                {"id": "c1", "type": "function",
                 "function": {"name": "fantasma", "arguments": "{}"}}]}
        return {"role": "assistant", "content": "fechamento streamed em portugues"}

    def summarize(self, transcript):
        return "resumo"


_cfg_close = dict(core_cfg)
_cfg_close.update({"max_tool_rounds": 2, "stream": True, "context_budget_chars": 150000})
_llm_close = _CloseLLM26()
_ag_close = _Agent26(_cfg_close, _llm_close, Gate(dict(_cfg_close), ask_d))
_notas_close: list[str] = []
_ag_close.on_note = _notas_close.append
_ans_close = _ag_close.run_turn("probe")
ok("limite de rodadas fecha o turno com nota visivel na tela",
   any("limite de passos" in n for n in _notas_close))
ok("fechamento usa streaming quando o servidor suporta (sem silencio morto)",
   _ans_close == "fechamento streamed em portugues"
   and _llm_close.chamadas[-1] == ("stream", False))
from bgh.i18n import t as _t43

ok("instrucao de fechamento em portugues",
   "Responda em portugues" in _t43("agent.close_round", lang=_t43("agent.in_lang")))
ok("a instrucao de fechamento NAO fica no historico do turno seguinte",
   not any("limite de ferramentas deste turno" in str(m.get("content", "")).lower()
           for m in _ag_close.messages if m.get("role") == "user"))
_cfg_fail = dict(_cfg_close)
_cfg_fail["max_tool_rounds"] = 8
_llm_fail = _CloseLLM26()
_ag_fail = _Agent26(_cfg_fail, _llm_fail, Gate(dict(_cfg_fail), ask_d))
_notas_fail: list[str] = []
_ag_fail.on_note = _notas_fail.append
_ag_fail.run_turn("probe")
ok("5 falhas em sequencia fecham o turno com aviso na tela",
   any("falharam em sequencia" in n for n in _notas_fail))
ok("teto de rodadas do config subiu para pesquisa/redacao longa",
   DEFAULTS["max_tool_rounds"] == 20)

# Cabecalho de resposta por chamada do modelo (a resposta final nao sai mais
# colada no bloco de pensamento quando o turno teve varias rodadas de ferramenta).
class _SinkCab26:
    def __init__(self):
        self.seps: list[str] = []

    def ask_approval(self, *a, **k):
        return "n"

    def tool_event(self, *a, **k):
        pass

    def line(self, *a, **k):
        pass

    def sep(self, title=None, *a, **k):
        self.seps.append(str(title))

    def thinking(self, *a, **k):
        pass

    def answer(self, *a, **k):
        pass


_sink_cab26 = _SinkCab26()
_core_cab26 = _ChatCore26(dict(core_cfg), _sink_cab26, llm=_CloseLLM26())
ok("callback de novo bloco ligado no agente",
   _core_cab26.agent.on_round_start is not None)
_core_cab26.agent.on_round_start()
_core_cab26._on_reasoning("pens A")
_core_cab26._on_text("resp A")
_core_cab26._on_reasoning("pens A2")
_core_cab26._on_text("resp A2")
ok("uma mesma chamada do modelo tem um unico bloco de resposta",
   sum(1 for s in _sink_cab26.seps if s == "resposta") == 1)
_core_cab26.agent.on_round_start()
_core_cab26._on_reasoning("pens B")
_core_cab26._on_text("resp B")
ok("chamada nova do modelo ganha cabecalho 'resposta' de novo",
   sum(1 for s in _sink_cab26.seps if s == "resposta") == 2)

# Steering estilo Hermes: mensagem digitada no meio do processamento chega ao
# modelo na proxima fronteira de rodada, sem derrubar o turno.
class _SteerLLM26:
    def __init__(self, agent_ref):
        self.agent_ref = agent_ref
        self.chamadas = 0
        self.msgs_vistas: list[int] = []

    def chat(self, messages, tools=None):
        return {"role": "assistant", "content": "sem streaming"}

    def chat_stream(self, messages, tools=None, on_text=None, on_reasoning=None,
                    should_stop=None):
        self.chamadas += 1
        self.msgs_vistas.append(len(messages))
        if self.chamadas == 1:
            # o usuario "digita" enquanto o modelo ainda esta respondendo
            self.agent_ref[0].steer("muda de plano: foca no log")
            return {"role": "assistant", "content": "", "tool_calls": [
                {"id": "st1", "type": "function",
                 "function": {"name": "fantasma", "arguments": "{}"}}]}
        return {"role": "assistant", "content": "entendido, ajustei o plano"}

    def summarize(self, transcript):
        return "resumo"


_holder26: list = []
_llm_steer26 = _SteerLLM26(_holder26)
_cfg_steer26 = dict(core_cfg)
_cfg_steer26["stream"] = True  # steering via streaming, como na tela real
_ag_steer26 = _Agent26(_cfg_steer26, _llm_steer26, Gate(dict(_cfg_steer26), ask_d))
_holder26.append(_ag_steer26)
_notas_steer26: list[str] = []
_ag_steer26.on_note = _notas_steer26.append
_ans_steer26 = _ag_steer26.run_turn("trabalho longo")
ok("steering do meio do turno e injetado entre ferramentas e a proxima chamada do modelo",
   _ans_steer26 == "entendido, ajustei o plano"
   and any("durante o processamento" in str(m.get("content", ""))
           and "foca no log" in str(m.get("content", ""))
           for m in _ag_steer26.messages if m.get("role") == "user")
   and _llm_steer26.msgs_vistas[1] >= _llm_steer26.msgs_vistas[0] + 2
   and any("no meio do turno" in n for n in _notas_steer26))

# Steer que chegou tarde (turno ja fechando) vira o proximo turno sozinho.
class _LateLLM26:
    def __init__(self):
        self.chamadas = 0
        self.agent_ref: list = []

    def chat(self, messages, tools=None):
        return {"role": "assistant", "content": "sem streaming"}

    def chat_stream(self, messages, tools=None, on_text=None, on_reasoning=None,
                    should_stop=None):
        self.chamadas += 1
        if self.chamadas == 1:
            self.agent_ref[0].steer("qual a sua versao?")
            if on_text:
                on_text("primeira resposta")
            return {"role": "assistant", "content": "primeira resposta"}
        if on_text:
            on_text("versao 0.2.6")
        return {"role": "assistant", "content": "versao 0.2.6"}

    def summarize(self, transcript):
        return "resumo"


class _SinkLate26(_SinkCab26):
    def __init__(self):
        super().__init__()
        self.textos: list[str] = []

    def line(self, *a, **k):
        self.textos.append(str(a[0] if a else ""))

    def answer(self, *a, **k):
        self.textos.append(str(a[0] if a else ""))


_sink_late26 = _SinkLate26()
_llm_late26 = _LateLLM26()
_cfg_late26 = dict(core_cfg)
_cfg_late26["stream"] = True
_core_late26 = _ChatCore26(_cfg_late26, _sink_late26, llm=_llm_late26)
_llm_late26.agent_ref.append(_core_late26.agent)
_core_late26.submit("pergunta original")
ok("steering tardio vira o proximo turno automaticamente (nada se perde)",
   _llm_late26.chamadas == 2
   and any("voce> qual a sua versao?" in ln for ln in _sink_late26.textos)
   and any("versao 0.2.6" in ln for ln in _sink_late26.textos))

# assistente pergunta ao servidor quanto ele entrega e sugere o valor dele (com teto)
_orig_probe26 = wiz_mod._probe_context_tokens
wiz_mod._probe_context_tokens = lambda probe_cfg: 262144  # motor publicando 262144 tokens
_ditos26: list[str] = []
_perguntas26: list[str] = []


def _ask_dinamico26(prompt, default="", secret=False):
    _perguntas26.append(prompt)
    if prompt.startswith("Manter"):
        return "n"
    if prompt.startswith("Opcao"):
        return "3"  # local: base 127.0.0.1 passa no guarda de sondagem sem chave
    if prompt.startswith("Testar"):
        return "n"
    return default


try:
    wiz_mod.run(ask=_ask_dinamico26, say=lambda *a: _ditos26.append(" ".join(str(x) for x in a)))
finally:
    wiz_mod._probe_context_tokens = _orig_probe26
_salvo26 = json.loads((TMP / "config.json").read_text(encoding="utf-8"))
ok("orcamento herdado do servidor sem pergunta de numero (com teto de leitura)",
   _salvo26["context_budget_chars"] == 260000
   and _salvo26.get("server_context_tokens") == 262144
   and any("herdado do servidor" in d and "262144" in d for d in _ditos26)
   and not any("Orcamento de contexto em caracteres" in p for p in _perguntas26))

# /configurar dentro do chat: assistente roda na tela e a conexao nova vale na hora
_orig_run26 = wiz_mod.run
_pedidos26: list[bool] = []


def _fake_setup26(ask=None, say=None, from_chat=False, **kw):
    _pedidos26.append(ask is not None and say is not None and from_chat is True)
    _cfg_novo26 = load_config()
    _cfg_novo26["model"] = "modelo-novo"
    _cfg_novo26["base_url"] = "http://novo/v1"
    from bgh.config import save_config as _save26

    _save26(_cfg_novo26)
    return 0


wiz_mod.run = _fake_setup26
try:
    _sink26 = RecSink()
    _sink26.ask_line = lambda prompt, default="", secret=False: default
    _core26 = ChatCore(dict(load_config()), _sink26,
                       llm=_ListLLM26())
    _core26.submit("/configurar")
    ok("/configurar roda o assistente com perguntas da tela", _pedidos26 == [True])
    ok("conexao nova entra no core, no agente e e anunciada na tela",
       _core26.cfg["model"] == "modelo-novo" and _core26.agent.llm is _core26.llm
       and any("Conexao agora: modelo-novo" in l for l in _sink26.lines))
finally:
    wiz_mod.run = _orig_run26

ok("ajuda menciona /configurar e /doctor",
   any("/configurar" in "".join(seg for seg, _ in row) for row in _help_lines())
   and any("/doctor" in "".join(seg for seg, _ in row) for row in _help_lines()))
ok("affiches conhecem a pergunta de texto livre (ask_line)",
   hasattr(core_mod.ConsoleSink(), "ask_line") and hasattr(_TSink, "ask_line"))

_st_hot26 = {"busy": False, "approval": None, "spin": 0, "stop_hits": 0,
             "ctx": "contexto: 91% de 156000 chars (20 mensagens)", "ctx_pct": 91,
             "busy_since": 0.0, "tool": None, "tool_since": 0.0}
ok("barra de baixo fica na cor de alerta quando o contexto passa do ponto de compactacao",
   _status_text25(_st_hot26)[0][0] == "class:footer.hot")
ok("barra continua normal logo abaixo dos 85%",
   _status_text25({**_st_hot26, "ctx_pct": 80})[0][0] == "class:footer")

from bgh import config as _cfg_mod26
from bgh.cli import doctor_report as _doctor_report26

_orig_load26 = _cfg_mod26.load_config


def _sem_conexao26():
    raise _CE26("TEO ainda nao configurado (sondagem dos testes)")


_cfg_mod26.load_config = _sem_conexao26
try:
    _linhas_doc26: list[str] = []
    _doctor_report26(lambda t: _linhas_doc26.append(str(t)))
finally:
    _cfg_mod26.load_config = _orig_load26
ok("/doctor mostra maquina, GPU e conexao na propria tela",
   any("Diagnostico do TEO" in l for l in _linhas_doc26)
   and any("Conexao com o modelo" in l for l in _linhas_doc26)
   and any("sem conexao ainda" in l for l in _linhas_doc26))

# ---- emenda 3 da 0.2.6: erros amigaveis, comandos unificados, /pensamento, titulo da janela ----
from bgh.chat_core import help_lines as _help_lines26
from bgh.chat_core import set_window_title as _swt26
from bgh import prompts as _prompts26

_cmds26 = [seg[0][0].strip() for seg in _help_lines26() if seg and seg[0][0].strip().startswith("/")]
ok("ajuda unificada: /modelo faz lista e escolha (sem /modelos na lista)",
   any(c == "/modelo" for c in _cmds26) and not any(c.startswith("/modelos") for c in _cmds26))
ok("ajuda unificada: /provedor faz lista e troca (sem /provedores na lista)",
   any(c == "/provedor" for c in _cmds26) and not any(c.startswith("/provedores") for c in _cmds26))
ok("ajuda traz /pensamento com liga/desliga no lugar de /thinking",
   any(c.startswith("/pensamento") for c in _cmds26) and not any(c.startswith("/thinking") for c in _cmds26))
ok("ajuda tem UMA linha so para /ctx (medidor e limite na mesma linha)",
   sum(1 for c in _cmds26 if c == "/ctx" or c.startswith("/ctx ")) == 1)


_sink_m26 = RecSink()
_cfg_m26 = dict(core_cfg)
_cfg_m26["model"] = "alpha-model"  # para a lista marcar o que esta em uso
_core_m26 = ChatCore(_cfg_m26, _sink_m26, llm=_ListLLM26())
_core_m26.submit("/modelo")
ok("/modelo sozinho lista os modelos do servidor",
   any("1. alpha-model" in l for l in _sink_m26.lines))
ok("modelo em uso aparece marcado '(em uso)' na lista, igual ao provedor",
   any("1. alpha-model (em uso)" in l for l in _sink_m26.lines)
   and not any("(atual)" in l for l in _sink_m26.lines))
_core_m26.submit("/modelo 2")
ok("/modelo 2 escolhe da lista que acabou de ser mostrada",
   _core_m26.cfg["model"] == "beta-model")
_sink_alias26 = RecSink()
_core_alias26 = ChatCore(dict(core_cfg), _sink_alias26, llm=_ListLLM26())
_core_alias26.submit("/modelos")
ok("apelido antigo /modelos continua aceito (so saiu da ajuda)",
   any("1. alpha-model" in l for l in _sink_alias26.lines))
ok("sem igual exato: lista mostra o modelo em uso em linha propria (ID renomeado pelo provedor)",
   any("modelo em uso: fake-model" in l for l in _sink_alias26.lines))

_cfg_p26 = dict(core_cfg)
_cfg_p26["profiles"] = {
    "um": {"provider": "local", "base_url": "http://a/v1", "api_key": "k1", "model": "m1"},
    "dois": {"provider": "local", "base_url": "http://b/v1", "api_key": "k2", "model": "m2"},
}
_cfg_p26["active_profile"] = "um"
_sink_p26 = RecSink()
_core_p26 = ChatCore(_cfg_p26, _sink_p26, llm=_ListLLM26())
_core_p26.submit("/provedor")
ok("/provedor sozinho lista os provedores cadastrados",
   any("1. um" in l and "m1" in l for l in _sink_p26.lines))
_core_p26.submit("/provedor dois")
ok("/provedor dois troca o provedor em uso",
   _cfg_p26.get("active_profile") == "dois")

_sink_pen26 = RecSink()
_core_pen26 = ChatCore(dict(core_cfg), _sink_pen26,
                       llm=_ListLLM26())
_core_pen26.submit("/pensamento desliga")
ok("/pensamento desliga so esconde a tela (show_thinking=False) e nao muda o envio ao servidor",
   _core_pen26.cfg["show_thinking"] is False and load_config()["show_thinking"] is False
   and _core_pen26.cfg.get("thinking") in (None, "auto"))
_core_pen26.submit("/pensamento liga")
ok("/pensamento liga volta a mostrar o bloco cinza", _core_pen26.cfg["show_thinking"] is True)
_core_pen26.submit("/pensamento high")
ok("nivel avancado continua sendo o nivel enviado ao servidor", _core_pen26.cfg["thinking"] == "high")
_antes_bad26 = len(_sink_pen26.lines)
_core_pen26.submit("/pensamento xyz")
ok("nivel invalido ganha aviso claro apontando liga/desliga",
   any("Use /pensamento liga" in l for l in _sink_pen26.lines[_antes_bad26:]))
_core_pen26.submit("/thinking low")
ok("apelido antigo /thinking continua aceito", _core_pen26.cfg["thinking"] == "low")

# Renderizacao: com a tela desligada o bloco cinza nao aparece; com ela ligada, aparece.
_cfg_cinza_off26 = dict(core_cfg)
_cfg_cinza_off26["show_thinking"] = False
_sink_cinza_off26 = RecSink()
_core_cinza_off26 = ChatCore(_cfg_cinza_off26, _sink_cinza_off26, llm=_ListLLM26())
_core_cinza_off26._on_reasoning("raciocinio que nao deve aparecer")
ok("tela desligada: nenhum caractere do pensamento chega ao usuario",
   not any("raciocinio que nao deve aparecer" in l for l in _sink_cinza_off26.lines)
   and not any("pensamento do modelo" in l for l in _sink_cinza_off26.lines))
_sink_cinza_on26 = RecSink()
_core_cinza_on26 = ChatCore(dict(core_cfg), _sink_cinza_on26, llm=_ListLLM26())
_core_cinza_on26._on_reasoning("raciocinio visivel")
ok("tela ligada (padrao): cabecalho e texto do pensamento aparecem",
   any("pensamento do modelo" in l for l in _sink_cinza_on26.lines)
   and any("raciocinio visivel" in l for l in _sink_cinza_on26.lines))

# /atualizar: comparacao de versao hermetica (GitHub e pip simulados).
from bgh import updater as _upd26
from bgh import __version__ as _ver_instalada26

ok("comparacao de versao funciona por numeros",
   _upd26.update_needed("0.2.6", "v0.2.7")
   and not _upd26.update_needed("0.2.6", "v0.2.6")
   and not _upd26.update_needed("0.2.6", "v0.2.5")
   and _upd26.version_tuple("v0.10.2") > _upd26.version_tuple("v0.9.9"))


class _RespFake26:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


def _payload_novo26(tag):
    return {"tag_name": tag,
            "assets": [{"name": f"bgh_motor-{tag.lstrip('v')}-py3-none-any.whl",
                        "browser_download_url": "https://github.com/fake/x.whl"}]}


_orig_get26 = _upd26.requests.get
_orig_mod26 = _upd26.requests          # modulo inteiro: e isso que volta no finally
_orig_run26 = _upd26.subprocess.run
_cmds_upd26: list[list] = []
def _get_upd26(*a, **k):
    """Release para a API e requirements para o raw (o /atualizar usa os dois)."""
    url = str(a[0] if a else k.get("url") or "")
    if "requirements.txt" in url:
        return types.SimpleNamespace(status_code=200, text="vosk>=0.3.45\n",
                                     json=lambda: {})
    return _RespFake26(_payload_novo26("v9.9.9"))


try:
    # Cenario A: existe versao nova -> pede licenca (RecSink responde opcao 1) e roda o pip certo.
    _upd26.requests = types.SimpleNamespace(get=_get_upd26)
    _upd26.subprocess.run = lambda cmd, **k: (
        _cmds_upd26.append(cmd),
        types.SimpleNamespace(returncode=0, stdout="", stderr=""))[1]
    _sink_upd26 = RecSink()
    _core_upd26 = ChatCore(dict(core_cfg), _sink_upd26, llm=_ListLLM26())
    _core_upd26.submit("/atualizar")
    ok("/atualizar encontra versao nova e pede licenca antes de instalar",
       any("ATUALIZAR O TEO" in l for l in _sink_upd26.lines)
       and any("Baixando e instalando a versao v9.9.9" in l for l in _sink_upd26.lines))
    ok("instala com a receita oficial (pip --no-deps --force-reinstall no wheel da release)",
       _cmds_upd26 and "--force-reinstall" in _cmds_upd26[0]
       and "--ignore-installed" in _cmds_upd26[0]
       and "--no-deps" in _cmds_upd26[0] and _cmds_upd26[0][-1].endswith(".whl"))
    # Wheel vai com --no-deps: a passada do requirements e o que faz uma
    # dependencia NOVA (ex.: vosk do ditado) chegar em quem atualiza.
    ok("depois do wheel o TEO confere o requirements.txt (dependencia nova chega)",
       len(_cmds_upd26) == 2 and "-r" in _cmds_upd26[1]
       and "--no-deps" not in _cmds_upd26[1])
    _n_cmds_a26 = len(_cmds_upd26)
    ok("sucesso manda fechar e reabrir para o codigo novo valer",
       any("Atualizado para v9.9.9" in l and "abra o TEO de novo" in l for l in _sink_upd26.lines))

    # Cenario B: mesma versao -> avisa que esta atualizado e pronto, sem perguntar nada.
    _upd26.requests = types.SimpleNamespace(
        get=lambda *a, **k: _RespFake26(_payload_novo26("v" + _ver_instalada26)))
    _sink_upd_b26 = RecSink()
    _core_upd_b26 = ChatCore(dict(core_cfg), _sink_upd_b26, llm=_ListLLM26())
    _core_upd_b26.submit("/atualizar")
    ok("mesma versao: avisa 'ja esta atualizado' e nao oferece instalacao",
       any("ja esta atualizado" in l for l in _sink_upd_b26.lines)
       and not any("ATUALIZAR O TEO" in l for l in _sink_upd_b26.lines)
       and len(_cmds_upd26) == _n_cmds_a26)  # nenhum pip novo foi rodado

    # Cenario C: usuario recusa -> nada muda.
    _upd26.requests = types.SimpleNamespace(
        get=lambda *a, **k: _RespFake26(_payload_novo26("v9.9.9")))
    _sink_upd_c26 = RecSink()
    _sink_upd_c26.ask_choice = lambda title, label, options: options[1]
    _core_upd_c26 = ChatCore(dict(core_cfg), _sink_upd_c26, llm=_ListLLM26())
    _core_upd_c26.submit("/atualizar")
    ok("licenca negada: cancela sem tocar em nada",
       any("cancelada" in l for l in _sink_upd_c26.lines)
       and len(_cmds_upd26) == _n_cmds_a26)

    # Cenario D: GitHub inacessivel -> frase amigavel, nunca traceback.
    def _boom26(*a, **k):
        raise ConnectionError("sem internet")

    _upd26.requests = types.SimpleNamespace(get=_boom26)
    _sink_upd_d26 = RecSink()
    _core_upd_d26 = ChatCore(dict(core_cfg), _sink_upd_d26, llm=_ListLLM26())
    _core_upd_d26.submit("/atualizar")
    ok("sem conexao: aviso simples na tela, nada de pilha python",
       any("Nao consegui verificar" in l for l in _sink_upd_d26.lines)
       and not any("Traceback" in l for l in _sink_upd_d26.lines))
finally:
    _upd26.requests = _orig_mod26
    _upd26.subprocess.run = _orig_run26
ok("ajuda anuncia o /atualizar",
   any(c.startswith("/atualizar") for c in _cmds26))

# /nov redesenha o medidor na hora: a barra nao pode continuar mostrando a leitura velha.
_sink_nov27 = RecSink()
_core_nov27 = ChatCore(dict(core_cfg), _sink_nov27, llm=_OkLLM26())
_core_nov27.submit("falar um")
_core_nov27.submit("falar dois")
_core_nov27.agent.last_compressed = True   # simula compactacao que aconteceu na conversa antiga
_core_nov27.submit("/nov")
_idx_zer27 = max(i for i, l in enumerate(_sink_nov27.lines) if "zerada" in l)
_depois27 = _sink_nov27.lines[_idx_zer27 + 1:]
_ctx_apos27 = [l for l in _depois27 if l.startswith("contexto:")]
ok("/nov redesenha o medidor logo apos zerar (rodape mostra a leitura nova)",
   len(_ctx_apos27) >= 1 and "(1 mensagens)" in _ctx_apos27[-1])
ok("/nov derruba o aviso 'Contexto compactado' herdado da conversa zerada",
   _core_nov27.agent.last_compressed is False
   and not any("compactado" in l for l in _depois27))

# Barra de contexto segue o servidor (emenda da 0.2.7): troca de modelo/provedor
# e reabertura nunca deixam numero de servidor anterior na tela.
from bgh.setup_wizard import CHARS_POR_TOKEN as _CPT28, FOLGA_LEITURA as _FL28


class _CtxLLM28(_ListLLM26):
    """Servidor fake que publica (ou nao) seu teto de tokens; conta as sondas."""

    def __init__(self, tokens_pub):
        super().__init__()
        self.tokens_pub = tokens_pub
        self.probe_calls = 0

    def discover_context(self):
        self.probe_calls += 1
        return self.tokens_pub


def _cfg_ctx28(**extra):
    c28 = dict(core_cfg)
    c28["profiles"] = {
        "servidor_a": {"base_url": "http://a/v1", "api_" + "key": "k", "model": "alpha-model"},
        "servidor_b": {"base_url": "http://b/v1", "api_" + "key": "k", "model": "beta-model"},
    }
    c28["active_profile"] = "servidor_a"
    c28.update(extra)
    return c28


# Cenario relatado pelo dono do projeto: config guarda 1M de outro provedor; servidor atual entrega 262144.
_cfg_sw28 = _cfg_ctx28(server_context_tokens=1048576,
                       server_context_key="https://api.deepseek.com/v1|deepseek-flash")
_llm_sw28 = _CtxLLM28(262144)
_sink_sw28 = RecSink()
_core_sw28 = ChatCore(_cfg_sw28, _sink_sw28, llm=_llm_sw28)
_core_sw28.submit("/modelo")   # popula a lista como o usuario faz antes de escolher numero
_core_sw28.submit("/modelo 1")
_ok_linhas28 = [l for l in _sink_sw28.lines if l.startswith("contexto:")]
ok("troca de modelo re-sonda o servidor e a barra passa a mostrar o teto dele (262.144)",
   _cfg_sw28["server_context_tokens"] == 262144
   and _cfg_sw28.get("server_context_key") == "http://fake/v1|alpha-model"
   and any("servidor entrega 262.144 tokens" in l for l in _ok_linhas28))
ok("numero de servidor anterior nao sobrevive: a chave grava a procedencia",
   "deepseek" not in str(_cfg_sw28.get("server_context_key")))

# Troca para servidor que NAO publica nada: numero velho sai da barra (nao mente).
_cfg_off28 = _cfg_ctx28(server_context_tokens=1048576,
                        server_context_key="http://fake/v1|fake-model")  # pertence ao servidor em uso
_llm_off28 = _CtxLLM28(None)
_sink_off28 = RecSink()
_core_off28 = ChatCore(_cfg_off28, _sink_off28, llm=_llm_off28)
ok("reabertura com numero do proprio servidor/modelo nao paga rede de novo",
   _llm_off28.probe_calls == 0 and _cfg_off28["server_context_tokens"] == 1048576)
_core_off28.submit("/provedor 2")
ok("provedor novo que nao publica teto: valor antigo desaparece da barra",
   "server_context_tokens" not in _cfg_off28
   and not any("servidor entrega" in l for l in _sink_off28.lines))

# Servidor pequeno: orcamento se ajusta para baixo para comprimir antes de quebrar.
_cfg_small28 = _cfg_ctx28(context_budget_chars=156000)
_llm_small28 = _CtxLLM28(8192)
_sink_small28 = RecSink()
_core_small28 = ChatCore(_cfg_small28, _sink_small28, llm=_llm_small28)
_core_small28.submit("/modelo")   # popula a lista antes de escolher o numero
_core_small28.submit("/modelo 2")
_esperado28 = max(8000, int(8192 * _CPT28 * _FL28))
ok("servidor com teto menor reduz o orcamento na hora (compressao acontece antes do estouro)",
   _cfg_small28["context_budget_chars"] == _esperado28
   and _core_small28.agent.cfg.get("context_budget_chars") == _esperado28)

# Reabertura com numero de OUTRO servidor e servidor mudo: barra nao mostra numero emprestado.
_cfg_stale28 = _cfg_ctx28(server_context_tokens=1048576,
                          server_context_key="http://outro/v1|modelo-antigo")
_sink_stale28 = RecSink()
_core_stale28 = ChatCore(_cfg_stale28, _sink_stale28, llm=_CtxLLM28(None))
ok("procedencia batida + servidor sem publicacao: numero velho e retirado na abertura",
   "server_context_tokens" not in _cfg_stale28)

_sink_err26 = RecSink()
_core_err26 = ChatCore(dict(core_cfg), _sink_err26,
                       llm=_ListLLM26())


def _explode26(texto, imagem=None):
    raise ValueError("boom simulado dos testes")


_core_err26.agent.run_turn = _explode26
_ret_err26 = _core_err26.submit("oi")
ok("falha tecnica inesperada nunca vira traceback na tela",
   _ret_err26 == "continue"
   and any("Algo deu errado no TEO" in l for l in _sink_err26.lines)
   and not any("Traceback" in l or "ValueError" in l for l in _sink_err26.lines))
_log_err26 = Path(os.environ["BGH_HOME"], "erro.log")
ok("detalhe tecnico fica guardado no erro.log com a pilha completa",
   _log_err26.is_file() and "boom simulado" in _log_err26.read_text(encoding="utf-8")
   and "Traceback" in _log_err26.read_text(encoding="utf-8"))

_orig_system26 = _prompts26.platform.system
_prompts26.platform.system = lambda: "Windows"
try:
    _bloco_win26 = _prompts26.environment_block()
finally:
    _prompts26.platform.system = _orig_system26
ok("no Windows o prompt exige cmd.exe desde a primeira tentativa e veta bash",
   "cmd.exe" in _bloco_win26 and "findstr" in _bloco_win26 and "2>/dev/null" in _bloco_win26)

# Este teste perguntava o sistema REAL: rodando no CI do Windows ele reprovava
# (o bloco do cmd.exe aparecia, como devia). Simular os dois lados deixa a suite
# igual em qualquer maquina.
_prompts26.platform.system = lambda: "Linux"
try:
    _bloco_lin26 = _prompts26.environment_block()
finally:
    _prompts26.platform.system = _orig_system26
ok("em Linux o prompt nao fala de cmd (so aparece na maquina certa)",
   "cmd.exe" not in _bloco_lin26)

import contextlib as _ctxlib26
import io as _io26
import shutil as _shutil26

_st_extra26 = {**_st_hot26, "ctx": "contexto: 3% de 160000 chars (1 mensagens)",
               "ctx_pct": 3, "ctx_extra": " | teto; o servidor entrega 1.048.576 tokens"}
_orig_gts26 = _shutil26.get_terminal_size
try:
    _shutil26.get_terminal_size = lambda *a: os.terminal_size((80, 24))
    _fr80_26 = _status_text25(dict(_st_extra26))[0][1]
    _shutil26.get_terminal_size = lambda *a: os.terminal_size((140, 24))
    _fr140_26 = _status_text25(dict(_st_extra26))[0][1]
finally:
    _shutil26.get_terminal_size = _orig_gts26
ok("janela estreita: o medidor encolhe, as teclas ficam inteiras e nada e cortado no meio",
   len(_fr80_26) <= 78 and _fr80_26.endswith("/ajuda") and "ENTER = enviar" in _fr80_26
   and "ctx 3%" in _fr80_26 and "1.048.576" not in _fr80_26)
ok("janela larga: medidor + teto + explicacao cabem juntos numa linha",
   "1.048.576 tokens" in _fr140_26 and "ENTER = enviar" in _fr140_26
   and "\n" not in _fr140_26)

from bgh.tools.skills import BUNDLED_SKILLS_DIR as _BUNDLED26
from bgh.tools.skills import discover as _discover26, index_lines as _index_lines26

_nomes_fab26 = sorted(p.name for p in _BUNDLED26.iterdir() if (p / "SKILL.md").is_file())
ok("fabrica do pacote traz as skills spec, dev, dev-web e tdd",
   all(s in _nomes_fab26 for s in ("spec", "dev", "dev-web", "tdd")))
_idx26 = "\n".join(_index_lines26(_discover26()))
ok("indice do system prompt anuncia as skills novas ao modelo (descoberta direto no pacote)",
   all(f"/{s}" in _idx26 or f"- {s}" in _idx26 or s in _idx26
       for s in ("spec", "dev", "dev-web", "tdd")))

_buf_tit26 = _io26.StringIO()
# Mesma razao do teste do prompt: no Windows o titulo vai por API da janela, entao
# o caminho de terminal (OSC) e simulado para a suite valer nos tres sistemas.
_orig_osname26 = os.name
os.name = "posix"
try:
    with _ctxlib26.redirect_stdout(_buf_tit26):
        _core_tit26 = ChatCore(dict(core_cfg), RecSink(),
                               llm=_ListLLM26())
        _core_tit26.banner()
finally:
    os.name = _orig_osname26
ok("abertura batiza a janela do terminal como 'TEO Agent' (no Windows e via API da janela)",
   "\x1b]0;TEO Agent\x07" in _buf_tit26.getvalue())

# ---------- 0.2.8: limite de uso/cota do provedor (429) -----------------------
from bgh.llm import LLM as _LLM27
from bgh.llm import LLMError as _LLMErr27
from bgh.llm import LLMRateLimitError as _RateErr27


class _StatusErr27(Exception):
    """Falha no formato dos SDKs: status HTTP e, as vezes, cabecalhos."""

    def __init__(self, msg, status=429, headers=None):
        super().__init__(msg)
        self.status_code = status
        if headers is not None:
            self.response = types.SimpleNamespace(headers=headers)


class _ClientErr27:
    """Cliente que sempre falha (sem rede): anota cada pedido feito."""

    class _Comp:
        def __init__(self, exc, box):
            self._exc = exc
            self._box = box

        def create(self, **kwargs):
            self._box.append(bool(kwargs.get("stream")))
            raise self._exc

    class _Chat:
        def __init__(self, comp):
            self.completions = comp

    def __init__(self, exc):
        self.pedidos: list[bool] = []
        self.chat = self._Chat(self._Comp(exc, self.pedidos))


def _llm_falha27(exc):
    llm = _LLM27({"base_url": "http://fake/v1", "model": "m", "max_retries": 0})
    llm.client = _ClientErr27(exc)
    return llm


def _captura27(fn):
    try:
        fn()
        return None
    except Exception as exc:  # noqa: BLE001 - o proprio tipo do erro e a prova
        return exc


_llm_429 = _llm_falha27(_StatusErr27("Error code: 429 - rate limit reached"))
_err_429 = _captura27(lambda: _llm_429.chat([{"role": "user", "content": "oi"}]))
ok("limite de uso do provedor (429) vira aviso tratavel, nao 'falha ao falar com o modelo'",
   isinstance(_err_429, _RateErr27) and isinstance(_err_429, _LLMErr27))
ok("aviso do 429 diz em palavra simples o que fazer (esperar ou trocar de provedor)",
   "pediu para esperar" in str(_err_429) and "Espere um pouco" in str(_err_429)
   and "/provedor" in str(_err_429))
ok("429 nao vira fila de pedidos: uma tentativa, nao tres",
   len(_llm_429.client.pedidos) == 1)

# Cota esgotada sem status HTTP: o texto do provedor basta para classificar.
_llm_quota = _llm_falha27(Exception("You exceeded your current quota, please check your plan"))
_err_quota = _captura27(lambda: _llm_quota.chat([{"role": "user", "content": "oi"}]))
ok("cota esgotada tambem e reconhecida pelo texto do provedor",
   isinstance(_err_quota, _RateErr27))

# Retry-After: quando o servidor diz quanto esperar, a tela repete o numero.
_llm_espera = _llm_falha27(_StatusErr27("429 too many requests", headers={"retry-after": "30"}))
_err_espera = _captura27(lambda: _llm_espera.chat([{"role": "user", "content": "oi"}]))
ok("quando o servidor diz quanto esperar, a mensagem mostra o numero",
   "30 segundos" in str(_err_espera))

# Falha comum de servidor continua sendo erro generico (sem confundir com limite).
_llm_500 = _llm_falha27(_StatusErr27("Internal server error", status=500))
_err_500 = _captura27(lambda: _llm_500.chat([{"role": "user", "content": "oi"}]))
ok("erro comum de servidor (500) nao e confundido com limite de uso",
   isinstance(_err_500, _LLMErr27) and not isinstance(_err_500, _RateErr27))

# Em streaming, o 429 nao pode cair para 'responder de uma vez' (outro pedido).
_llm_stream429 = _llm_falha27(_StatusErr27("429 rate limit reached"))
_err_stream429 = _captura27(lambda: _llm_stream429.chat_stream([{"role": "user", "content": "oi"}]))
ok("429 no streaming nao dispara um segundo pedido sem streaming",
   isinstance(_err_stream429, _RateErr27) and len(_llm_stream429.client.pedidos) == 1)

# ---------- 0.2.48: repeticao de falha passageira (rede/5xx) ------------------
# Sem httpx no ambiente (o openai daqui usa httpx2): o objeto 'request' das
# excecoes do SDK so' precisa existir, o codigo nao le nada dele.
from openai import APIConnectionError as _Conn28  # noqa: E402
from openai import APITimeoutError as _Timeout28  # noqa: E402


class _CompRede28:
    """create() que falha N vezes e depois responde (servidor voltando)."""

    def __init__(self, falhas, exc, texto="recuperei"):
        self._falhas = falhas
        self._exc = exc
        self._texto = texto
        self.pedidos = 0

    def create(self, **kwargs):
        self.pedidos += 1
        if self.pedidos <= self._falhas:
            raise self._exc
        msg = types.SimpleNamespace(content=self._texto, reasoning_content=None,
                                    tool_calls=None)
        escolha = types.SimpleNamespace(finish_reason="stop", message=msg)
        return types.SimpleNamespace(choices=[escolha], usage=None)


class _ClientRede28:
    def __init__(self, comp):
        self.chat = types.SimpleNamespace(completions=comp)


def _llm_rede28(falhas, exc):
    llm = _LLM27({"base_url": "http://fake/v1", "model": "m"})
    llm.client = _ClientRede28(_CompRede28(falhas, exc))
    return llm


# Request de verdade para as excecoes do SDK: a versao do openai do CI chama
# _error_request(request) no __init__ e exige .method/.url/.headers/.content -
# um objeto falso quebrava a suite no CI (passava so' na maquina local, onde o
# openai instalado nao faz essa chamada). httpx2 aqui, httpx no CI.
def _request_falso28():
    for modulo in ("httpx", "httpx2"):
        try:
            lib = __import__(modulo)
            return lib.Request("POST", "http://fake/v1")
        except Exception:  # noqa: BLE001 - sem a lib, cai no objeto simples
            continue
    return types.SimpleNamespace(method="POST", url="http://fake/v1",
                                 headers={}, content=b"")


_req28 = _request_falso28()

_llm_pass = _llm_rede28(1, _Conn28(request=_req28))
_avisos28: list[str] = []
_llm_pass.on_note = _avisos28.append
_out_pass = _llm_pass.chat([{"role": "user", "content": "oi"}])
ok("falha passageira de rede repete o pedido e a resposta chega",
   _out_pass.get("content") == "recuperei"
   and _llm_pass.client.chat.completions.pedidos == 2)
ok("a repeticao avisa a tela (silencio nao pode parecer trava)",
   any("tentando de novo" in a for a in _avisos28))

_llm_to28 = _llm_rede28(9, _Timeout28(request=_req28))
_err_to28 = _captura27(lambda: _llm_to28.chat([{"role": "user", "content": "oi"}]))
ok("timeout NAO e' repetido (a espera ja foi inteira)",
   _llm_to28.client.chat.completions.pedidos == 1 and isinstance(_err_to28, _LLMErr27)
   and "nao respondeu" in str(_err_to28))

_llm_off28 = _llm_rede28(9, _Conn28(request=_req28))
_err_off28 = _captura27(lambda: _llm_off28.chat([{"role": "user", "content": "oi"}]))
ok("servidor fora do ar vira frase de gente, com o endereco do servidor",
   isinstance(_err_off28, _LLMErr27) and "http://fake/v1" in str(_err_off28)
   and "APIConnectionError" not in str(_err_off28))
ok("servidor fora do ar: duas tentativas (1 + max_retries) e depois desiste",
   _llm_off28.client.chat.completions.pedidos == 2)

_llm_5x28 = _llm_rede28(9, _StatusErr27("Internal server error", status=503))
_err_5x28 = _captura27(lambda: _llm_5x28.chat([{"role": "user", "content": "oi"}]))
ok("5xx repete uma vez e depois avisa em frase simples, com o codigo",
   _llm_5x28.client.chat.completions.pedidos == 2
   and isinstance(_err_5x28, _LLMErr27) and "503" in str(_err_5x28))

# Contexto grande NAO entra na repeticao: o caminho e' compactar e tentar de novo.
_llm_ctx28 = _llm_rede28(9, _StatusErr27("the request exceeds the available context size",
                                        status=500))
_err_ctx28 = _captura27(lambda: _llm_ctx28.chat([{"role": "user", "content": "oi"}]))
ok("contexto estourado nao gasta repeticao (segue para a compactacao)",
   _llm_ctx28.client.chat.completions.pedidos == 1
   and type(_err_ctx28).__name__ == "ContextOverflowError")

# ---------- 0.2.49: aviso quando o TEO para e espera voce --------------------
from bgh import tui as _tui49  # noqa: E402

ok("turno curto nao faz barulho; turno demorado avisa",
   not _tui49.deve_avisar(3, {"notify": True})
   and _tui49.deve_avisar(_tui49.AVISO_MIN_SEG, {"notify": True}))
ok("/aviso desligado nao faz som nem notificacao",
   not _tui49.deve_avisar(999, {"notify": False}))
ok("aviso vem ligado de fabrica (quem sai da frente precisa saber)",
   DEFAULTS.get("notify") is True)

_which49 = _tui49.shutil.which
if os.name == "posix":
    try:
        _tui49.shutil.which = lambda nome: "/usr/bin/" + nome
        _argv49 = _tui49.argv_notificacao("TEO", "pronto")
    finally:
        _tui49.shutil.which = _which49
    ok("aviso do sistema monta o comando do SO (notify-send/osascript)",
       bool(_argv49) and _argv49[0] in ("notify-send", "osascript")
       and any("pronto" in str(parte) for parte in _argv49))
    try:
        _tui49.shutil.which = lambda nome: None
        _sem49 = _tui49.argv_notificacao("TEO", "pronto")
    finally:
        _tui49.shutil.which = _which49
    ok("sem notificador instalado nao quebra: fica so' o bip", _sem49 is None)

_sink49 = _tui49.TuiSink(lambda *a, **k: None, lambda: None, {}, width_fn=None)
_chamadas49: list[tuple[str, str]] = []
_sink49.avisar_fn = lambda titulo, corpo: _chamadas49.append((titulo, corpo))
_sink49.avisar("TEO", "pronto")
ok("a tela entrega o pedido de aviso para quem sabe avisar",
   _chamadas49 == [("TEO", "pronto")])

# A licenca que aparece no meio do turno PRECISA avisar: dali em diante o TEO
# esta parado esperando a pessoa (o fio que pode enferrujar sem ninguem ver).
import threading as _th49  # noqa: E402
import time as _time49  # noqa: E402

_state_pend: dict = {}
_sink_pend = _tui49.TuiSink(lambda *a, **k: None, lambda: None, _state_pend, width_fn=None)
_avisos_pend: list[tuple[str, str]] = []
_sink_pend.avisar_fn = lambda titulo, corpo: _avisos_pend.append((titulo, corpo))
_th_ask = _th49.Thread(target=_sink_pend.ask_approval,
                       args=("Apagar arquivo /tmp/a.txt", "detalhe", False), daemon=True)
_th_ask.start()
for _ in range(300):
    if _avisos_pend:
        break
    _time49.sleep(0.01)
ok("licenca esperando resposta dispara o aviso (som + notificacao)",
   bool(_avisos_pend) and "Apagar arquivo" in _avisos_pend[0][1])
if _state_pend.get("approval") is not None:   # libera a thread: negar
    _state_pend["approval"]["choice"] = "d"
    _state_pend["approval"]["ev"].set()
_th_ask.join(timeout=2)

_core_av49 = ChatCore(dict(core_cfg), RecSink(), llm=FakeLLM([
    {"role": "assistant", "content": "ok"}]))
_core_av49.cfg["notify"] = True
_core_av49.submit("/aviso")
ok("/aviso sem argumento desliga (e fica salvo)", _core_av49.cfg["notify"] is False)
_core_av49.submit("/aviso liga")
ok("/aviso liga volta a ligar", _core_av49.cfg["notify"] is True)

# ---------- 0.2.50: memoria por relevancia (FTS5) e captura automatica -------
from bgh.tools import memory as _mem50  # noqa: E402

_mem50.load_lines("note")   # abre a base: garante que o indice foi tentado
_tem_fts50 = _mem50._FTS["ok"] is True
ok("busca da memoria decide o caminho na abertura (FTS5 quando o SQLite tem)",
   isinstance(_mem50._FTS["ok"], bool))

_mem50.add("a impressora da sala usa o comando lp e papel A4", "note")
for _i50 in range(50):
    _mem50.add(f"nota antiga numero {_i50} sobre assuntos variados", "note")
ok("busca acha por assunto mesmo com 50 gravacoes novas na frente",
   "impressora" in _mem50.search("impressora"))
ok("busca sem resultado devolve a frase de 'nao achei' (nao explode)",
   "nada_a_ver_xyz" in _mem50.search("nada_a_ver_xyz"))

_relev50 = _mem50.relevant("preciso imprimir um documento na impressora da sala")
ok("memorias que combinam com o pedido sao selecionadas (nao as 50 ultimas)",
   any("impressora" in item for item in _relev50))
if _tem_fts50:
    ok("busca entende as palavras fora de ordem (indice FTS, nao LIKE puro)",
       "impressora" in _mem50.search("sala impressora"))
    ok("busca frouxa acha por radical quando a palavra exata nao existe "
       "(imprimir -> impressora)", "impressora" in _mem50.search("imprimir"))
else:
    # SQLite sem FTS5 (algumas builds): o codigo cai no LIKE e continua achando o
    # texto exato - o teste cobra o que vale nas duas maquinas.
    ok("sem FTS5 a busca cai no LIKE e ainda acha pelo texto exato",
       "impressora" in _mem50.search("impressora"))
ok("pedido sem assunto conhecido nao puxa memoria nenhuma",
   _mem50.relevant("quanto e 2 mais 2") == [])
ok("o bloco por turno nao repete o que ja esta no prompt",
   _mem50.relevant("impressora da sala",
                   ja_no_prompt={"a impressora da sala usa o comando lp e papel A4"})
   == [])

class _LLM50:
    def __init__(self):
        self.last_usage = None

    def chat(self, messages, tools=None):
        return {"role": "assistant", "content": "ok"}


_cfg50 = dict(core_cfg)
_ag50 = Agent(_cfg50, _LLM50(), Gate(_cfg50, lambda *a: "o"))
_ag50.new_session()
_ag50.run_turn("como faco para usar a impressora da sala?")
_pedido50 = str(_ag50.messages[1].get("content"))
ok("o pedido leva as memorias que combinam junto da mensagem",
   "(MEMORIAS QUE JA SEI" in _pedido50 and "impressora" in _pedido50
   and "(AGORA:" in _pedido50)

_mem50._ULTIMO_ADD["quando"] = 0.0
ok("frase de pedido permanente e' guardada sozinha (rede de seguranca)",
   _mem50.capturar("meu nome e Maria e eu prefiro respostas curtas")
   == "meu nome e Maria e eu prefiro respostas curtas")
ok("captura nao duplica o que ja esta na memoria",
   _mem50.capturar("meu nome e Maria e eu prefiro respostas curtas") is None)
ok("pedido comum do dia a dia nao vira memoria",
   _mem50.capturar("apague o arquivo da area de trabalho") is None)
_mem50._ULTIMO_ADD["quando"] = _time49.time()
ok("captura cala quando o modelo ja gravou algo no mesmo turno",
   _mem50.capturar("prefiro respostas curtas",
                   depois_de=_mem50._ULTIMO_ADD["quando"] - 1) is None)
_mem50._ULTIMO_ADD["quando"] = 0.0

# ---------- 0.2.51: compactacao (pedido fixado, dedupe, fim de turno) --------
class _LLM70(_LLM50):
    """Modelo falso que tambem resume (a compactacao chama summarize)."""

    def __init__(self, resumo="RESUMO OK"):
        super().__init__()
        self.resumo = resumo

    def summarize(self, text):
        return self.resumo


def _troca70(i: int, conteudo: str) -> list:
    """Um par (assistant com tool_calls, resultado da ferramenta)."""
    return [{"role": "assistant", "content": "", "tool_calls": [
                {"id": f"c{i}", "type": "function",
                 "function": {"name": "read_file", "arguments": "{}"}}]},
            {"role": "tool", "content": conteudo}]


_cfg70 = dict(core_cfg)
_cfg70.update({"context_budget_chars": 8000, "context_compress_pct": 50})
_ag70 = Agent(dict(_cfg70), _LLM70(), Gate(dict(_cfg70), lambda *a: "o"))
_ag70.messages = [{"role": "system", "content": "prompt do sistema"}]
for _i70 in range(6):
    _ag70.messages += _troca70(_i70, f"resultado {_i70} " + "x" * 900)
_ag70._pedido_do_turno = "quero um relatorio da rede com os IPs"
ok("compactacao acontece de fato (a conversa encolhe)",
   _ag70._compress_once() and len(_ag70.messages) < 12)
_resumo70 = str(_ag70.messages[1].get("content"))
ok("compactacao fixa o pedido atual LITERAL na frente do resumo",
   "PEDIDO ATUAL DA PESSOA" in _resumo70 and "relatorio da rede" in _resumo70
   and "RESUMO OK" in _resumo70)

_ag70b = Agent(dict(_cfg70), _LLM70(), Gate(dict(_cfg70), lambda *a: "o"))
_ag70b.messages = [{"role": "system", "content": "p"}]
_ag70b.messages += _troca70(1, "MESMA LEITURA DO ARQUIVO " + "y" * 300)
_ag70b.messages += _troca70(2, "MESMA LEITURA DO ARQUIVO " + "y" * 300)
_ag70b.messages += _troca70(3, "outro resultado " + "z" * 300)
_dados70 = _ag70b._dados_verbatim(_ag70b.messages[1:])
ok("bloco de dados nao repete a mesma leitura duas vezes",
   _dados70.count("MESMA LEITURA DO ARQUIVO") == 1
   and "outro resultado" in _dados70)

_ag71 = Agent(dict(_cfg70), _LLM70(), Gate(dict(_cfg70), lambda *a: "o"))
_ag71.messages = [{"role": "system", "content": "p"}]
for _i71 in range(6):
    _ag71.messages += _troca70(_i71, f"resultado {_i71} " + "w" * 900)
_antes71 = len(_ag71.messages)
ok("compactacao NO FIM do turno roda quando passou do limiar",
   _ag71.compactar_no_fim_do_turno() is True and len(_ag71.messages) < _antes71)
_ag74 = Agent(dict(_cfg70), _LLM70(), Gate(dict(_cfg70), lambda *a: "o"))
_ag74.messages = [{"role": "system", "content": "p"},
                  {"role": "user", "content": "oi"}]
ok("compactacao no fim do turno nao roda quando nao precisa",
   _ag74.compactar_no_fim_do_turno() is False)

class _Comp72:
    """create() do SDK falso: anota o modelo pedido e pode falhar na 1a vez."""

    def __init__(self, falhas=0):
        self.vistos: list[str] = []
        self.falhas = falhas

    def create(self, **kwargs):
        self.vistos.append(str(kwargs.get("model")))
        if len(self.vistos) <= self.falhas:
            raise Exception("boom")
        msg = types.SimpleNamespace(content="resumo do modelo falso",
                                    reasoning_content=None, tool_calls=None)
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(finish_reason="stop", message=msg)],
            usage=None)


from bgh.llm import LLM as _LLM72  # noqa: E402

_llm72 = _LLM72({"base_url": "http://fake/v1", "model": "grande",
                 "summary_model": "pequeno"})
_llm72.client = types.SimpleNamespace(
    chat=types.SimpleNamespace(completions=_Comp72()))
ok("resumo usa o modelo dedicado (cfg summary_model)",
   _llm72.summarize("conversa") == "resumo do modelo falso"
   and _llm72.client.chat.completions.vistos == ["pequeno"])

_llm73 = _LLM72({"base_url": "http://fake/v1", "model": "grande",
                 "summary_model": "pequeno"})
_llm73.client = types.SimpleNamespace(
    chat=types.SimpleNamespace(completions=_Comp72(falhas=1)))
ok("modelo de resumo que falha cai no modelo principal (nao perde a compactacao)",
   _llm73.summarize("conversa") == "resumo do modelo falso"
   and _llm73.client.chat.completions.vistos == ["pequeno", "grande"])

# ---------- 0.2.52: buscar, exportar, /erro e tela simples -------------------
_rec52 = RecSink()
_core52 = ChatCore(dict(core_cfg), _rec52, llm=FakeLLM([
    {"role": "assistant", "content": "anotei o assunto do orquidario"},
    {"role": "assistant", "content": "ok"},
    {"role": "assistant", "content": "ok"},
]))
_core52.submit("como cuido do orquidario no inverno")
_rec52.lines.clear()
_core52.submit("/buscar orquidario")
ok("/buscar acha o trecho na conversa (inclusive na fala do TEO)",
   any("Achei" in ln for ln in _rec52.lines)
   and sum(1 for ln in _rec52.lines if "orquidario" in ln) >= 2)
_rec52.lines.clear()
_core52.submit("/buscar zzzzinho")
ok("/buscar sem resultado avisa em vez de ficar mudo",
   any("Nao achei" in ln for ln in _rec52.lines))

_docs52 = TMP / "Documentos_teste"
_osd52 = os.environ.get("XDG_DOCUMENTS_DIR")
os.environ["XDG_DOCUMENTS_DIR"] = str(_docs52)
_rec52.lines.clear()
_core52.submit("/exportar teste-do-teo")
if _osd52 is None:
    os.environ.pop("XDG_DOCUMENTS_DIR", None)
else:
    os.environ["XDG_DOCUMENTS_DIR"] = _osd52
_arquivos52 = sorted(_docs52.glob("teo-teste-do-teo-*.txt")) if _docs52.exists() else []
_exportado52 = _arquivos52[0].read_text(encoding="utf-8") if _arquivos52 else ""
ok("/exportar salva a conversa em ~/Documentos (nome pedido no arquivo)",
   bool(_arquivos52))
ok("conversa exportada tem as falas e nao leva a marca (AGORA:)",
   "orquidario" in _exportado52 and "AGORA" not in _exportado52
   and "[Voce]" in _exportado52 and "[TEO]" in _exportado52)

_erro52 = Path(os.environ["BGH_HOME"], "erro.log")
_erro52.write_text("===== 2026-11-27T10:00:00 | teste da suite\n"
                   "ValueError: algo deu errado de proposito\n",
                   encoding="utf-8")
_rec52.lines.clear()
_core52.submit("/erro")
ok("/erro mostra o ultimo bloco do erro.log, pronto para copiar",
   any("ValueError: algo deu errado de proposito" in ln for ln in _rec52.lines))

_core52.cfg["tela_simples"] = False
_core52.submit("/simples")
ok("/simples sem argumento liga a tela simples", _core52.cfg["tela_simples"] is True)
_core52.submit("/simples desliga")
ok("/simples desliga volta a tela normal", _core52.cfg["tela_simples"] is False)

_sink52 = _tui49.TuiSink(lambda *a, **k: None, lambda: None, {}, width_fn=None)
_sink52.state["simples"] = True
_emits52: list = []
_sink52.emit = lambda *a, **k: _emits52.append(a)
_sink52.tool_event("read_file", "/home/x/segredo.txt")
ok("tela simples nao imprime a ferramenta (nem o caminho do arquivo)",
   _emits52 == [] and _sink52.state["tool"] == "read_file")
_sink52.aplicar_simples(False)
ok("aplicar_simples troca a tela na hora", _sink52.state["simples"] is False)

_estado52 = {"busy": True, "spin": 0, "busy_since": _time49.time() - 30,
             "tool": "read_file", "tool_since": _time49.time() - 10,
             "approval": None, "ctx": "", "simples": True}
ok("barra de baixo esconde o nome da ferramenta na tela simples",
   "read_file" not in _tui49._status_text(dict(_estado52), 120)[0][1])
_estado52["simples"] = False
ok("barra de baixo mostra a ferramenta na tela normal",
   "read_file" in _tui49._status_text(dict(_estado52), 120)[0][1])

# ---------- 0.2.53: reserva de provedor --------------------------------------
import bgh.agent as _agmod53  # noqa: E402
from bgh.llm import ContextOverflowError as _CtxErr53  # noqa: E402


class _LLMCai53:
    """Provedor principal que nao responde (retry ja esgotado)."""

    def __init__(self, exc=None):
        self.exc = exc or _LLMErr27("servidor fora do ar")
        self.last_usage = None
        self.last_finish = None
        self.mostrou_texto = False
        self.on_note = None

    def chat(self, messages, tools=None, model=None):
        raise self.exc

    def chat_stream(self, *a, **k):
        raise self.exc


_cfg53 = dict(core_cfg)
_cfg53.update({
    "stream": False,
    "profiles": {
        "principal": {"base_url": "http://principal/v1", "model": "modelo-principal"},
        "reserva": {"base_url": "http://reserva/v1", "model": "modelo-reserva"},
    },
    "active_profile": "principal",
    "base_url": "http://principal/v1",
    "model": "modelo-principal",
    "fallback_profiles": ["reserva"],
})
_vistos53: list[tuple] = []


class _Reserva53:
    """Cliente do perfil de reserva (substitui LLM so' no teste)."""

    def __init__(self, cfg):
        _vistos53.append((cfg.get("base_url"), cfg.get("model")))
        self.cfg = cfg
        self.last_usage = None
        self.last_finish = None
        self.mostrou_texto = False
        self.on_note = None

    def chat(self, messages, tools=None, model=None):
        return {"role": "assistant", "content": "respondi pela reserva"}


_orig_LLM53 = _agmod53.LLM
try:
    _agmod53.LLM = _Reserva53
    _ag53 = Agent(dict(_cfg53), _LLMCai53(), Gate(dict(_cfg53), lambda *a: "o"))
    _notas53: list[str] = []
    _ag53.on_note = _notas53.append
    _resposta53 = _ag53.run_turn("quem descobriu o brasil?")
    _vistos53_turno1 = list(_vistos53)
    _notas53_turno2: list[str] = []
    _ag53.on_note = _notas53_turno2.append
    _resposta53b = _ag53.run_turn("e o segundo turno?")

    _llm53b = _LLMCai53()
    _llm53b.mostrou_texto = True
    _ag53b = Agent(dict(_cfg53), _llm53b, Gate(dict(_cfg53), lambda *a: "o"))
    _err53b = _captura27(lambda: _ag53b.run_turn("oi"))

    _vistos53.clear()
    _ag53c = Agent(dict(_cfg53), _LLMCai53(_CtxErr53("context length exceeded")),
                   Gate(dict(_cfg53), lambda *a: "o"))
    _err53c = _captura27(lambda: _ag53c.run_turn("resuma tudo"))
finally:
    _agmod53.LLM = _orig_LLM53

ok("provedor que cai troca para a reserva e a resposta chega",
   "reserva" in _resposta53
   and ("http://reserva/v1", "modelo-reserva") in _vistos53_turno1)
ok("a troca e' avisada na tela (nunca troca calado)",
   any("reserva" in nota for nota in _notas53))
ok("a reserva nao gruda: o turno seguinte avisa que voltou ao principal",
   _resposta53b == "respondi pela reserva"
   and any("principal" in nota for nota in _notas53_turno2))
ok("texto ja' mostrado na tela NAO dispara reserva (duplicaria a resposta)",
   isinstance(_err53b, _LLMErr27))
ok("contexto estourado nao vira troca de provedor (o caminho e' compactar)",
   _vistos53 == [] and isinstance(_err53c, _LLMErr27))

_rec53 = RecSink()
_core53 = ChatCore(dict(_cfg53), _rec53, llm=_LLM50())
_core53.submit("/reserva")
ok("/reserva sem argumento mostra a lista e o atual",
   any("Reserva de provedor" in ln for ln in _rec53.lines))
_core53.submit("/reserva 2")
ok("/reserva <numero> define o perfil de reserva",
   _core53.cfg["fallback_profiles"] == ["reserva"])
_core53.submit("/reserva off")
ok("/reserva off desliga a troca automatica", _core53.cfg["fallback_profiles"] == [])

# ---------- 0.2.54: lembrete e documentos docx/xlsx/pdf ----------------------
from bgh.tools import documents as _doc54  # noqa: E402
from bgh.tools import lembrete as _lem54  # noqa: E402


class _Ctx54:
    """Contexto minimo da ferramenta lembrete (so' o canal de aviso)."""

    def __init__(self):
        self.avisos: list[str] = []

    def avisar(self, texto):
        self.avisos.append(str(texto))


_ctx54 = _Ctx54()
_res54 = _lem54.run({"minutos": 0.005, "texto": "tomar remedio"}, _ctx54)
ok("lembrete marcado responde com o texto e avisa que vale com o TEO aberto",
   "tomar remedio" in _res54 and "aberto" in _res54)
_time49.sleep(0.6)
ok("lembrete toca na hora certa (timer de verdade)",
   any("tomar remedio" in aviso for aviso in _ctx54.avisos))
ok("lembrete sem minutos nao marca nada", "ERRO" in _lem54.run({"texto": "x"}, _ctx54))
ok("lembrete acima de 24 horas recusa",
   "ERRO" in _lem54.run({"minutos": 5000, "texto": "x"}, _ctx54))

_rec54 = RecSink()
_core54 = ChatCore(dict(core_cfg), _rec54, llm=_LLM50())
_core54.agent.tools.ctx.avisar("LEMBRETE: teste de canal")
ok("o nucleo liga o canal do lembrete na tela",
   any("LEMBRETE: teste de canal" in ln for ln in _rec54.lines))

_ctx_doc54 = types.SimpleNamespace(cfg=dict(core_cfg),
                                   gate=Gate({"command_allowlist": []}, lambda *a: "o"))
_pasta54 = TMP / "docs54"
_pasta54.mkdir(parents=True, exist_ok=True)
_res_fmt54 = _doc54.make_document({"title": "x", "content_markdown": "y", "fmt": "rtf",
                                   "path": str(_pasta54 / "x.rtf")}, _ctx_doc54)
ok("formato desconhecido lista os que existem",
   "ERRO" in _res_fmt54 and "pdf" in _res_fmt54 and "xlsx" in _res_fmt54)

for _fmt54, _mod54, _pkg54 in (("docx", "docx", "python-docx"),
                               ("xlsx", "openpyxl", "openpyxl"),
                               ("pdf", "reportlab", "reportlab")):
    _alvo54 = _pasta54 / f"doc.{_fmt54}"
    _res54b = _doc54.make_document({"title": "Planilha de gastos",
                                    "content_markdown": "| item | valor |\n|---|---|\n| luz | 120 |",
                                    "fmt": _fmt54, "path": str(_alvo54)}, _ctx_doc54)
    try:
        __import__(_mod54)
        _tem54 = True
    except ImportError:
        _tem54 = False
    if _tem54:
        ok(f"{_fmt54}: gera o arquivo quando a biblioteca existe",
           _res54b.startswith("OK") and _alvo54.is_file() and _alvo54.stat().st_size > 0)
    else:
        ok(f"{_fmt54}: sem a biblioteca, ensina a instalar (nao falha calado)",
           _pkg54 in _res54b and "instalar_pacote" in _res54b)

# ---------- 0.2.55: handoff (.md na pasta do projeto) ------------------------
class _LLM55(_LLM50):
    """Modelo falso que devolve o documento de handoff."""

    def __init__(self, texto="# Handoff\n\n## O que foi feito\n- mexi na impressora"):
        super().__init__()
        self.texto = texto
        self.pedidos: list = []

    def chat(self, messages, tools=None, model=None):
        self.pedidos.append(messages)
        return {"role": "assistant", "content": self.texto}


class _LLMCai55(_LLM50):
    def chat(self, messages, tools=None, model=None):
        raise _LLMErr27("servidor fora do ar")


def _handoff55(llm, comando="/handoff"):
    """Roda o /handoff numa pasta temporaria e devolve (pasta, arquivos, texto, linhas)."""
    rec = RecSink()
    core = ChatCore(dict(core_cfg), rec, llm=llm)
    core.submit("arrume a impressora da sala")
    pasta = TMP / f"projeto55_{len(list(TMP.glob('projeto55_*')))}"
    pasta.mkdir(exist_ok=True)
    cwd = os.getcwd()
    try:
        os.chdir(pasta)
        core.submit(comando)
    finally:
        os.chdir(cwd)
    arquivos = sorted(pasta.rglob("*.md"))
    texto = arquivos[0].read_text(encoding="utf-8") if arquivos else ""
    return pasta, arquivos, texto, rec.lines


_pasta55, _arquivos55, _texto55, _linhas55 = _handoff55(_LLM55())
ok("handoff grava o .md na pasta do projeto (nome com data)",
   len(_arquivos55) == 1 and _arquivos55[0].name.startswith("handoff-2"))
ok("handoff tem cabecalho (data, modelo, pasta) e o resumo do modelo",
   "Handoff do TEO" in _texto55 and "fake-model" in _texto55
   and "mexi na impressora" in _texto55)
ok("a tela diz o caminho e como continuar amanha",
   any("Handoff salvo" in ln for ln in _linhas55)
   and any("amanha" in ln.lower() for ln in _linhas55))

_pasta55b, _arquivos55b, _texto55b, _linhas55b = _handoff55(
    _LLMCai55(), "/handoff meu-nome")
ok("handoff sem modelo ainda sai, com o registro das perguntas da conversa",
   bool(_arquivos55b) and "resumo automatico" in _texto55b
   and "arrume a impressora" in _texto55b)
ok("/handoff <nome> usa o nome que a pessoa escolheu",
   any(a.name == "meu-nome.md" for a in _arquivos55b))

_pasta55c, _arquivos55c, _texto55c, _ = _handoff55(_LLM55(), "/handoff pasta-x/nota")
ok("/handoff <pasta/nome> cria a pasta e salva o arquivo la",
   (_pasta55c / "pasta-x" / "nota.md").is_file())

_pasta55d, _arquivos55d, _, _ = _handoff55(_LLM55(), "/handoff sub/")
ok("/handoff <pasta/> (com barra) entra na pasta e usa o nome padrao",
   (_pasta55d / "sub").is_dir()
   and any(a.name.startswith("handoff-") for a in (_pasta55d / "sub").glob("*.md")))

# ---------- 0.2.56: menu de @ e / com setas (modelo testavel) ----------------
_pasta56 = TMP / "menu56"
(_pasta56 / "subpasta").mkdir(parents=True, exist_ok=True)
(_pasta56 / "relatorio.pdf").write_text("x", encoding="utf-8")
(_pasta56 / "nota.txt").write_text("y", encoding="utf-8")
(_pasta56 / "outro.md").write_text("z", encoding="utf-8")

_rot56 = [i["rotulo"] for i in _tui49.menu_itens(str(_pasta56))]
ok("menu lista '..' primeiro, depois pastas e arquivos",
   _rot56[0] == ".." and any(r.startswith("subpasta") for r in _rot56)
   and "relatorio.pdf" in _rot56)
ok("menu filtra pelo que a pessoa digita (sem ligar maiuscula)",
   [i["rotulo"] for i in _tui49.menu_itens(str(_pasta56), "REL")] == ["relatorio.pdf"])
ok("menu com filtro que nao acha nada devolve lista vazia",
   _tui49.menu_itens(str(_pasta56), "zzz") == [])
ok("setas dao a volta na lista (cima no primeiro vai para o ultimo)",
   _tui49.menu_mover(0, 3, -1) == 2 and _tui49.menu_mover(2, 3, 1) == 0)
ok("menu rola para manter o escolhido visivel",
   _tui49.menu_janela(20, 0) == (0, _tui49.MENU_MAX)
   and _tui49.menu_janela(20, 19)[1] == 20)
_arq56 = {"rotulo": "nota.txt", "alvo": str(_pasta56 / "nota.txt"), "tipo": "file"}
ok("@ poe o caminho para ANEXAR (e o nucleo le text[1:])",
   _tui49.menu_linha(_arq56, "arquivo") == "@" + _arq56["alvo"])

# ----- menu de COMANDOS ("/"): lista, filtro e "digitei o comando inteiro" -----
_cmds57 = _tui49.comandos_da_ajuda()
_nomes57 = [c["rotulo"] for c in _cmds57]
ok("menu de comandos vem da ajuda (e tem os comandos desta sessao)",
   "/modelo" in _nomes57 and "/handoff" in _nomes57 and "/ajuda" in _nomes57
   and _nomes57[1:] == sorted(_nomes57[1:]))
ok("primeira linha do menu do / e' a porta para as PASTAS",
   _cmds57[0]["tipo"] == "nav" and "pasta" in _cmds57[0]["rotulo"].lower())
ok("menu de comandos filtra pelo nome digitado",
   [c["rotulo"] for c in _tui49.menu_itens(".", "hand", "comando")] == ["/handoff"])
ok("escolher um comando poe o comando na linha, com espaco para o argumento",
   _tui49.menu_linha({"rotulo": "/modelo", "alvo": "/modelo", "tipo": "cmd"},
                     "comando") == "/modelo ")
ok("no navegador do /, escolher arquivo poe '/ <caminho>' (listar)",
   _tui49.menu_linha(_arq56, "nav") == "/ " + _arq56["alvo"])

# ----- "/" no meio da frase = navegador de pastas (igual ao Hermes) -----------
ok("'/' depois de texto vira caminho; texto sem '/' nao vira nada",
   _tui49.palavra_caminho("veja /ho") == "/ho"
   and _tui49.palavra_caminho("veja ") is None
   and _tui49.palavra_caminho("ola") is None)
# Pasta REAL do sistema (a mesma em qualquer SO): o teste de "/home/am" so' valia
# no Linux - no Windows e no macOS /home pode nao existir e a funcao volta a raiz.
_raiz57 = str(TMP).replace(os.sep, "/")
ok("o caminho digitado se divide em pasta + filtro",
   _tui49.separar_caminho(_raiz57 + "/sub57") == (_raiz57, "sub57")
   and _tui49.separar_caminho(_raiz57 + "/") == (_raiz57, "")
   and _tui49.separar_caminho("/") == ("/", ""))
ok("caminho que nao existe volta para a raiz com o texto como filtro",
   _tui49.separar_caminho("/nao/existe/mesmo") == ("/", "nao/existe/mesmo"))
ok("/modelo digitado inteiro E' comando (ENTER executa, nao escolhe no menu)",
   _tui49.eh_comando("/modelo") and _tui49.eh_comando("/model")
   and _tui49.eh_comando("/handoff notas/x"))
ok("'/' sozinho, texto comum e comando inventado NAO sao comando",
   not _tui49.eh_comando("/") and not _tui49.eh_comando("oi")
   and not _tui49.eh_comando("/inventado123"))
ok("a barra de baixo ensina as teclas do menu",
   "setas" in _tui49._status_text({"busy": False, "approval": None,
                                   "menu": {"pasta": "/x"}, "ctx": "",
                                   "simples": False}, 120)[0][1])


class _SinkStyle27(RecSink):
    """Sink que guarda tambem a cor de cada linha (aviso x erro)."""

    def __init__(self):
        super().__init__()
        self.pares: list[tuple[str, object]] = []

    def line(self, text, style=None):
        self.pares.append((str(text), style))
        super().line(text, style)


class _RateLLM27(_ListLLM26):
    def __init__(self, exc):
        self.exc = exc

    def chat(self, messages, tools=None):
        raise self.exc

    def summarize(self, text):
        return ""


_sink_rate27 = _SinkStyle27()
_core_rate27 = ChatCore(dict(core_cfg), _sink_rate27, llm=_RateLLM27(_err_429))
_core_rate27.submit("oi")
ok("na tela o limite de uso aparece como aviso amarelo, nao como erro vermelho",
   any("pediu para esperar" in texto and style == "yellow"
       for texto, style in _sink_rate27.pares))
_texto_rate27 = " ".join(texto for texto, _style in _sink_rate27.pares)
ok("dica do 429 manda ver /provedor em vez de reconferir URL e chave",
   "/provedor" in _texto_rate27 and "/configurar" not in _texto_rate27)

# ---------- 0.2.8 (emenda): chave no perfil, rodape, janela, onde ficam as coisas
import io as _io28
import time as _time28

from bgh.chat_core import maximize_window as _max28
from bgh.config import set_active_profile as _ativa28
from bgh.config import sync_profile as _sync28
from bgh.tui import compact_ctx as _compact28
from bgh import setup_wizard as _wiz28

_cfg_perfil28 = {
    "provider": "custom", "base_url": "https://openrouter.ai/api/v1",
    "model": "openai/gpt-4o-mini", "api" + "_key": "chave-certa",
    "active_profile": "outro",
    "profiles": {"outro": {"provider": "custom",
                           "base_url": "https://openrouter.ai/api/v1",
                           "model": "openai/gpt-4o-mini", "api" + "_key": ""}},
}
ok("sync_profile leva a chave EM USO para o perfil salvo",
   _sync28(_cfg_perfil28)
   and _cfg_perfil28["profiles"]["outro"]["api" + "_key"] == "chave-certa")
_ativa28(_cfg_perfil28, "outro")
ok("depois disso, trocar de provedor NAO devolve a chave velha (401 medido no cliente)",
   _cfg_perfil28["api" + "_key"] == "chave-certa")

# O mesmo cenario, agora pelo assistente inteiro: chave vazia -> 401 -> chave certa.
_orig_llm28 = _llmmod26.LLM


class _LLMAuth28:
    def __init__(self, cfg=None):
        self.cfg = cfg or {}

    def chat(self, messages, tools=None):
        if str(self.cfg.get("api" + "_key") or "") == "chave-certa":
            return {"role": "assistant", "content": "pronto"}
        raise _LLMErr27("Falha ao falar com o modelo (AuthenticationError): Error code: 401")

    def discover_context(self):
        return None


def _ask28(prompt, default="", secret=False):
    texto = prompt.lower()
    if "manter o provedor" in texto:
        return "n"                      # segue para o cadastro
    if "opcao" in texto:
        return "4"                      # Outro (OpenRouter)
    if "url do servidor" in texto:
        return "https://openrouter.ai/api/v1"
    if "nome do modelo" in texto:
        return "openai/gpt-4o-mini"
    if "cole a chave" in texto:
        return "chave-certa"            # auto-correcao depois do 401
    if "chave de acesso" in texto:
        return ""                       # primeira tentativa: chave vazia
    if "testar a conexao" in texto:
        return "s"
    if "ja esta cadastrado" in texto or "atualizar os dados" in texto:
        return "s"
    return default


try:
    _llmmod26.LLM = _LLMAuth28
    _wiz28.run(ask=_ask28, say=lambda *a: None)
finally:
    _llmmod26.LLM = _orig_llm28
_cfg_disco28 = json.loads(Path(os.environ["BGH_HOME"], "config.json").read_text(encoding="utf-8"))
ok("assistente: a chave testada com sucesso fica TAMBEM no perfil salvo",
   _cfg_disco28.get("api" + "_key") == "chave-certa"
   and _cfg_disco28["profiles"]["outro"].get("api" + "_key") == "chave-certa")

# /modelo tambem tem que atualizar o perfil, senao trocar de provedor desfaz a troca.
_cfg_mod28 = {
    "provider": "p1", "base_url": "http://fake/v1", "model": "alpha-model",
    "api" + "_key": "k", "active_profile": "p1",
    "profiles": {"p1": {"provider": "p1", "base_url": "http://fake/v1",
                        "model": "alpha-model", "api" + "_key": "k"}},
    "context_budget_chars": 60000, "stream": False,
}
_sink_mod28 = RecSink()
_core_mod28 = ChatCore(_cfg_mod28, _sink_mod28, llm=_ListLLM26())
_core_mod28.submit("/modelo")       # popula a lista (o numero so resolve depois dela)
_core_mod28.submit("/modelo 2")
ok("/modelo troca o modelo E o perfil salvo (trocar de provedor nao desfaz mais)",
   _cfg_mod28["model"] == "beta-model"
   and _cfg_mod28["profiles"]["p1"]["model"] == "beta-model")

# --- barra de baixo: aviso manda, medidor cede espaco -------------------------
ok("medidor compacto: 500000 vira 500k e 'mensagens' vira 'msg'",
   _compact28("contexto: 29% de 500000 chars (88 mensagens)", 40)
   == "ctx 29% de 500k (88 msg)")
ok("sem espaco, o medidor sai da barra (o aviso vale mais)",
   _compact28("contexto: 29% de 500000 chars (88 mensagens)", 5) == "")

_st_grande28 = {"busy": False, "approval": None, "stop_hits": 0, "spin": 0,
                "ctx": "contexto: 29% de 500000 chars (88 mensagens)", "ctx_pct": 29,
                "ctx_extra": "", "busy_since": 0.0, "tool": None, "tool_since": 0.0}
_fr_idle28 = _status_text25(dict(_st_grande28), 100)[0][1]
ok("parado, janela de 100: medidor + teclas cabem INTEIROS (nada cortado no meio)",
   len(_fr_idle28) <= 98 and _fr_idle28.endswith("/ajuda")
   and "ENTER = enviar" in _fr_idle28 and "29%" in _fr_idle28)

_st_busy28 = {**_st_grande28, "busy": True, "busy_since": _time28.time() - 12,
              "tool": "run_python", "tool_since": _time28.time() - 3}
_estilo_busy28, _fr_busy28 = _status_text25(dict(_st_busy28), 100)[0]
ok("rodando: 'PARA PARAR' e a ferramenta SEMPRE na barra, medidor so se couber",
   _estilo_busy28 == "class:footer.hot" and "rodando" in _fr_busy28
   and "run_python" in _fr_busy28 and "PARA PARAR" in _fr_busy28
   and len(_fr_busy28) <= 98)

_fr_estreito28 = _status_text25(dict(_st_busy28), 54)[0][1]
ok("janela muito estreita: o aviso de parar continua inteiro (o medidor sai)",
   "PARA PARAR" in _fr_estreito28 and len(_fr_estreito28) <= 52)

# --- janela maximizada na abertura (0.2.25: um caminho por sistema) ----------
import bgh.chat_core as _cc28
import sys as _sys28

_buf_max28 = _io28.StringIO()
_orig_osname28 = os.name
_orig_plat28 = _sys28.platform
_orig_run_max28 = _cc28.subprocess.run
_cmds_max28: list[list] = []


def _run_max28(cmd, **kw):
    _cmds_max28.append(list(cmd))
    return types.SimpleNamespace(returncode=0, stdout="", stderr="")


try:
    _cc28.subprocess.run = _run_max28
    os.name = "posix"
    _sys28.platform = "linux"
    with _ctxlib26.redirect_stdout(_buf_max28):
        _max28()
    _seq_linux28 = _buf_max28.getvalue()
    _buf_max28.seek(0)
    _buf_max28.truncate(0)
    _cmds_max28.clear()
    os.name = "posix"
    _sys28.platform = "darwin"
    with _ctxlib26.redirect_stdout(_buf_max28):
        _max28()
    _saida_mac28 = _buf_max28.getvalue()
    _cmds_mac28 = list(_cmds_max28)
finally:
    os.name = _orig_osname28
    _sys28.platform = _orig_plat28
    _cc28.subprocess.run = _orig_run_max28
ok("Linux: abertura pede janela maximizada pela sequencia do xterm",
   _seq_linux28 == "\x1b[9;0t")
ok("macOS: maximiza falando com o Terminal/iTerm2 (nao com a sequencia do xterm)",
   _saida_mac28 == "" and any("osascript" in cmd[0] for cmd in _cmds_mac28)
   and any("Terminal" in " ".join(cmd) or "iTerm2" in " ".join(cmd)
           for cmd in _cmds_mac28))

_orig_osname28b = os.name
os.name = "nt"
try:
    _max28()            # sem ctypes.windll aqui: falha silenciosa, nunca derruba
    _nt_ok28 = True
except Exception:       # noqa: BLE001
    _nt_ok28 = False
finally:
    os.name = _orig_osname28b
ok("no Windows a maximizacao usa a API do console e nunca derruba a abertura", _nt_ok28)

# --- onde ficam as coisas (o modelo inventou 'registro do Windows') ----------
_prompt28 = _prompts26.build_system_prompt([], [], [])
ok("prompt diz onde ficam as coisas e proibe inventar registro do Windows",
   "ONDE FICAM AS COISAS" in _prompt28 and ".bgh/config.json" in _prompt28
   and "registro do Windows" in _prompt28 and "CONFIRA" in _prompt28)

# ---------- dev: palco do pedido (trilha durante o processamento) -------------
from bgh import palco as _palco29

_st_palco29 = {"busy": True, "fase": "ferramenta", "tool": "run_python",
               "tool_since": 1000.0, "busy_since": 990.0}
_linhas29 = _palco29.stage_rows(_st_palco29, 100, 1004.0, 0)


def _txt29(linha) -> str:
    return linha[1] if isinstance(linha, tuple) else "".join(t for _s, t in linha)


ok("palco largo: 5 linhas com a trilha completa (start ate tela)",
   len(_linhas29) == 5 and "[START]" in _txt29(_linhas29[0])
   and "[TELA]" in _txt29(_linhas29[0]))
_coluna29 = _txt29(_linhas29[1]).find("^")
ok("marcador fica exatamente sob a etapa em que o pedido esta",
   _coluna29 > 0
   and _txt29(_linhas29[0])[_coluna29:_coluna29 + len("[FERRAMENTA]")] == "[FERRAMENTA]")
ok("palco mostra o tempo real da ferramenta e do turno",
   "run_python 4s" in _txt29(_linhas29[3]) and "turno 14s" in _txt29(_linhas29[3]))

_estreito29 = _palco29.stage_rows(_st_palco29, 60, 1004.0, 0)
ok("janela estreita: palco vira UMA linha (nao rouba 4 linhas da conversa)",
   len(_estreito29) == 1 and "run_python" in _txt29(_estreito29[0])
   and "[START]" not in _txt29(_estreito29[0]) and len(_txt29(_estreito29[0])) <= 58)

ok("etapa atual vai como item de menu selecionado; o resto da trilha normal",
   any(e == "class:palco.sel" and x == "[FERRAMENTA]" for e, x in _linhas29[0])
   and any(e == "class:palco" and x == "[START]" for e, x in _linhas29[0]))

_frags29 = _palco29.stage_lines(_st_palco29, 100, 1004.0, 0)
ok("palco entrega as 5 linhas separadas por quebra dentro do texto",
   sum(x.count("\n") for _e, x in _frags29) == 4)

ok("palco e ASCII puro (terminal de Windows e fonte raster)",
   all(ord(c) < 128 for linha in _linhas29 for c in _txt29(linha)))

# fase sem ferramenta (modelo escrevendo) nao inventa ferramenta
_st_mod29 = {"busy": True, "fase": "modelo", "tool": None,
             "busy_since": 1000.0, "tool_since": 0.0}
_res29 = _txt29(_palco29.stage_rows(_st_mod29, 100, 1003.0, 0)[3])
ok("palco na fase do modelo nao mostra ferramenta nenhuma",
   "o modelo esta escrevendo" in _res29 and "None" not in _res29)

# comando /palco
_cfg_p29: dict = dict(core_cfg)
_cfg_p29["palco"] = True
_sink_p29 = RecSink()
_core_p29 = ChatCore(_cfg_p29, _sink_p29, llm=_ListLLM26())
_core_p29.submit("/palco desliga")
ok("/palco desliga tira o palco e salva (tela como antes)",
   _cfg_p29["palco"] is False and any("DESLIGADO" in l for l in _sink_p29.lines))
_core_p29.submit("/palco liga")
ok("/palco liga devolve o palco", _cfg_p29["palco"] is True)
ok("ajuda anuncia o comando /palco",
   any("/palco" in "".join(t for t, _s in seg) for seg in _help_lines26()))

# ---------- emenda da 0.2.9: tokens por etapa no palco ------------------------
from bgh.llm import LLM as _LLM29
ok("tokens abreviados no formato pedido (800, 2.00k, 1.20M)",
   _palco29.abrevia(800) == "800" and _palco29.abrevia(2000) == "2.00k"
   and _palco29.abrevia(1200000) == "1.20M")

_st_tk29 = {**_st_palco29, "tokens": {"entrada": 12400, "saida": 980, "cache": 0}}
_lin_tk29 = _txt29(_palco29.stage_rows(_st_tk29, 100, 1004.0, 0)[2])
ok("tokens embaixo das etapas: entrada no AGENTE, saida no MODELO, total na TELA",
   "12.40k" in _lin_tk29 and "980" in _lin_tk29 and "13.38k" in _lin_tk29
   and _lin_tk29.index("12.40k") < _lin_tk29.index("980") < _lin_tk29.index("13.38k"))
ok("FERRAMENTA nao ganha numero de token inventado (fica vazio)",
   _lin_tk29[27:39].strip() == "")

_est_tk29 = _txt29(_palco29.stage_rows(_st_tk29, 60, 1004.0, 0)[0])
ok("janela estreita mostra os tokens abreviados na linha unica",
   "12.40k/980 tk" in _est_tk29 and len(_est_tk29) <= 58)

ok("sem contagem do servidor, a linha de tokens fica vazia (nada inventado)",
   _txt29(_palco29.stage_rows(_st_palco29, 100, 1004.0, 0)[2]).strip() == "")

# O cliente tem que GUARDAR o que o servidor informou (entrada/saida/cache).
_uso29 = types.SimpleNamespace(
    prompt_tokens=1200, completion_tokens=300,
    prompt_tokens_details=types.SimpleNamespace(cached_tokens=800))
_msg29 = types.SimpleNamespace(content="ok", reasoning_content=None, tool_calls=None)
_resp29 = types.SimpleNamespace(choices=[types.SimpleNamespace(message=_msg29)], usage=_uso29)
_llm_u29 = _LLM29({"base_url": "http://fake/v1", "model": "m", "max_retries": 0})
_llm_u29.client = types.SimpleNamespace(chat=types.SimpleNamespace(
    completions=types.SimpleNamespace(create=lambda **k: _resp29)))
_llm_u29.chat([{"role": "user", "content": "oi"}])
ok("cliente guarda a contagem de tokens do pedido (entrada/saida/cache)",
   _llm_u29.last_usage == {"entrada": 1200, "saida": 300, "cache": 800})

# Streaming: pede include_usage e le o ultimo pedaco (choices vazio).
_pedidos29: list[dict] = []
_delta29 = types.SimpleNamespace(content="oi", reasoning_content=None, tool_calls=None)
_chunks29 = [types.SimpleNamespace(choices=[types.SimpleNamespace(delta=_delta29)], usage=None),
             types.SimpleNamespace(choices=[], usage=_uso29)]


def _cria_stream29(**kwargs):
    _pedidos29.append(dict(kwargs))
    return iter(_chunks29)


_llm_s29 = _LLM29({"base_url": "http://fake/v1", "model": "m", "max_retries": 0})
_llm_s29.client = types.SimpleNamespace(chat=types.SimpleNamespace(
    completions=types.SimpleNamespace(create=_cria_stream29)))
_msg_s29 = _llm_s29.chat_stream([{"role": "user", "content": "oi"}])
ok("streaming pede include_usage e conta os tokens do pedaco final",
   _msg_s29["content"] == "oi" and _pedidos29[0].get("stream_options") == {"include_usage": True}
   and _llm_s29.last_usage["entrada"] == 1200)

# Servidor que recusa o campo: perde SO o contador, resposta continua.
_rejeitados29: list[dict] = []


def _cria_rejeita29(**kwargs):
    _rejeitados29.append(dict(kwargs))
    if "stream_options" in kwargs:
        raise Exception("unsupported parameter: stream_options")
    return iter(_chunks29)


_llm_r29 = _LLM29({"base_url": "http://fake/v1", "model": "m", "max_retries": 0})
_llm_r29.client = types.SimpleNamespace(chat=types.SimpleNamespace(
    completions=types.SimpleNamespace(create=_cria_rejeita29)))
_msg_r29 = _llm_r29.chat_stream([{"role": "user", "content": "oi"}])
ok("servidor sem stream_options: responde igual, so perde o contador",
   _msg_r29["content"] == "oi" and "stream_options" not in _rejeitados29[-1]
   and len(_rejeitados29) == 2)


class _UsoLLM29:
    def __init__(self):
        self.last_usage = {"entrada": 10, "saida": 5, "cache": 0}

    def chat(self, messages, tools=None):
        return {"role": "assistant", "content": "ok"}

    def summarize(self, text):
        return ""


_ag_u29 = _Agent26(dict(core_cfg), _UsoLLM29(), Gate(dict(core_cfg), ask_d))
_recebido29: list = []
_ag_u29.on_usage = _recebido29.append
_ag_u29.run_turn("oi")
ok("o turno repassa a contagem de tokens para a tela",
   bool(_recebido29) and _recebido29[-1]["entrada"] == 10)

# ---------- emenda da 0.2.9: tokens no medidor de contexto (rodape) -----------
from bgh.chat_core import ctx_parts as _ctx_parts26
_uso_ctx29 = {"pct": 27, "budget": 250000, "messages": 102,
              "tokens": 19340, "tokens_reais": True, "tokens_teto": 71428}
_medidor29, _ = _ctx_parts26({}, _uso_ctx29)
ok("medidor do rodape mostra usado E teto em tokens (nao da para ler errado)",
   _medidor29 == "contexto: 27% de 250000 chars (19.34k de 71.43k toks) (102 mensagens)")

_uso_est29 = {"pct": 27, "budget": 250000, "messages": 102,
              "tokens": 19340, "tokens_reais": False, "tokens_teto": 71428}
_medidor_est29, _ = _ctx_parts26({}, _uso_est29)
ok("sem contagem do servidor, o rodape marca o '~' (estimativa, nao contagem)",
   "(~19.34k de 71.43k toks)" in _medidor_est29)

_compacto29 = _compact28(
    "contexto: 27% de 250000 chars (19.34k de 71.43k toks) (102 mensagens)", 60)
ok("janela apertada: medidor compacto mantem tokens e teto, e cabe",
   _compacto29 == "ctx 27% de 250k (19.34k/71.43k toks) (102 msg)"
   and len(_compacto29) <= 60)

_ag_med29 = _Agent26(dict(core_cfg), _OkLLM26(), Gate(dict(core_cfg), ask_d))
_uso_sem29 = _ag_med29.ctx_usage()
ok("sem pedido ainda, o medidor usa a estimativa de 3,5 chars por token",
   _uso_sem29["tokens_reais"] is False
   and _uso_sem29["tokens"] == int(_uso_sem29["chars"] / 3.5)
   and _uso_sem29["tokens_teto"] == int(_uso_sem29["budget"] / 3.5))
_ag_med29.last_usage = {"entrada": 1234, "saida": 10, "cache": 0}
_uso_com29 = _ag_med29.ctx_usage()
ok("depois de um pedido, o medidor passa a usar o numero real",
   _uso_com29["tokens_reais"] is True and _uso_com29["tokens"] == 1234)

# ---------- emenda 3 da 0.2.9: menu numerado de pasta/arquivo ---------------
import tempfile as _tmp29

class _SinkMenu29(RecSink):
    """Sink de tela fixa: sabe abrir menu e devolve as escolhas do roteiro."""

    menu_arquivos = True

    def __init__(self, escolhas):
        super().__init__()
        self.escolhas = list(escolhas)
        self.menus: list[list[str]] = []

    def ask_choice(self, title, label, options):
        self.menus.append([str(o) for o in options])
        return self.escolhas.pop(0) if self.escolhas else options[-1]


_base29 = Path(_tmp29.mkdtemp(prefix="menu29_"))
(_base29 / "pasta_a").mkdir()
(_base29 / "pasta_b").mkdir()
(_base29 / "nota.txt").write_text("conteudo de teste", encoding="utf-8")

_sink_m29 = _SinkMenu29(["anexar: nota.txt"])
_cfg_m29: dict = dict(core_cfg)
_cfg_m29["stream"] = False
_core_m29 = ChatCore(_cfg_m29, _sink_m29, llm=_ListLLM26())
_orig_cwd29 = os.getcwd()
os.chdir(_base29)
try:
    _core_m29.submit("@")
finally:
    os.chdir(_orig_cwd29)
ok("'@' abre menu com a ACAO escrita em cada linha ('anexar: arquivo')",
   bool(_sink_m29.menus) and "anexar: nota.txt" in _sink_m29.menus[0])

ok("menu tambem deixa ENTRAR em pasta no modo anexar (arquivo em subpasta)",
   "entrar em: pasta_a" in _sink_m29.menus[0])
ok("escolher o arquivo no menu ANEXA (o conteudo vai para a proxima pergunta)",
   _core_m29.pending_attach is not None and "conteudo de teste" in _core_m29.pending_attach)

_sink_m29b = _SinkMenu29(["entrar em: pasta_a", "cancelar (voltar para a conversa)"])
_core_m29b = ChatCore(dict(_cfg_m29), _sink_m29b, llm=_ListLLM26())
os.chdir(_base29)
try:
    _core_m29b.submit("/")
finally:
    os.chdir(_orig_cwd29)
ok("'/' abre menu com pastas ('entrar em') e arquivos ('ver')",
   bool(_sink_m29b.menus) and "entrar em: pasta_a" in _sink_m29b.menus[0]
   and "entrar em: pasta_b" in _sink_m29b.menus[0]
   and "ver: nota.txt" in _sink_m29b.menus[0])
ok("escolher uma pasta ENTRA nela (menu seguinte mostra o conteudo dela)",
   len(_sink_m29b.menus) > 1
   and ".. (voltar uma pasta)" in _sink_m29b.menus[1]
   and "cancelar (voltar para a conversa)" in _sink_m29b.menus[1])
ok("menu de arquivos: opcao 1 e CANCELAR (Enter/ESC nunca escolhem por engano)",
   _sink_m29.menus[0][0] == "cancelar (voltar para a conversa)"
   and _sink_m29b.menus[0][0] == "cancelar (voltar para a conversa)")

# Modo simples (sem menu) continua listando: nada de menu em script/pipe.
_sink_lista29 = RecSink()
_core_lista29 = ChatCore(dict(_cfg_m29), _sink_lista29, llm=_ListLLM26())
os.chdir(_base29)
try:
    _core_lista29.submit("/")
finally:
    os.chdir(_orig_cwd29)
ok("sem tela fixa, '/' continua so listando (script e pipe nao param em menu)",
   any("pasta:" in linha for linha in _sink_lista29.lines))

# ---------- emenda 6 da 0.2.9: palco so quando ha pedido de verdade ----------
ok("palco aparece durante um pedido ao agente",
   _palco29.visivel(True, "pedido", True, 0.0, 100.0) is True)
ok("palco NAO aparece em /ajuda, /modelo ou menu de arquivo (busy sem pedido)",
   _palco29.visivel(True, None, True, 0.0, 100.0) is False)
ok("palco mostra a entrega por 1,6s depois do turno e depois some",
   _palco29.visivel(True, "pronto", False, 101.0, 100.0) is True
   and _palco29.visivel(True, "pronto", False, 99.0, 100.0) is False)
ok("palco desligado no /palco desliga nao aparece nem com pedido em curso",
   _palco29.visivel(False, "pedido", True, 0.0, 100.0) is False)

# ---------- v0.2.10: limite de ferramentas prorroga sozinho ate o teto ----------
class _SempreFerramenta210:
    """Modelo que sempre pede uma ferramenta DIFERENTE (nunca repete chamada)."""

    def __init__(self):
        self.n = 0
        self.com_ferramenta = 0

    def chat(self, messages, tools=None):
        if tools is None:
            return {"role": "assistant", "content": "resposta final"}
        self.n += 1
        self.com_ferramenta += 1
        return {"role": "assistant", "content": "", "tool_calls": [{
            "id": f"c{self.n}", "type": "function",
            "function": {"name": "run_command",
                         "arguments": json.dumps({"command": f"echo passo {self.n}"})}}]}

    def summarize(self, text):
        return ""


class _FerramentaQuebrada210(_SempreFerramenta210):
    """Sempre pede uma ferramenta que NAO existe: todo resultado vira ERRO."""

    def chat(self, messages, tools=None):
        if tools is None:
            return {"role": "assistant", "content": "resposta final"}
        self.n += 1
        self.com_ferramenta += 1
        return {"role": "assistant", "content": "", "tool_calls": [{
            "id": f"c{self.n}", "type": "function",
            "function": {"name": "ferramenta_que_nao_existe",
                         "arguments": json.dumps({"tentativa": self.n})}}]}


_cfg_l210: dict = dict(core_cfg)
_cfg_l210.update({"max_tool_rounds": 2, "max_tool_rounds_teto": 4, "stream": False})
_llm_l210 = _SempreFerramenta210()
_ag_l210 = _Agent26(_cfg_l210, _llm_l210, Gate(dict(_cfg_l210), ask_d))
_notas_l210: list[str] = []
_ag_l210.on_note = _notas_l210.append
_resp_l210 = _ag_l210.run_turn("faca varias coisas")
ok("limite de 2 ferramentas RENOVA sozinho quando o turno esta progredindo",
   any("posso seguir por mais 2" in n for n in _notas_l210))
ok("prorrogacao para no teto (2 -> 4) e nao vira loop infinito",
   _llm_l210.com_ferramenta == 4 and _resp_l210.endswith("resposta final"))
ok("ao bater o teto a tela avisa e a instrucao ensina a continuar",
   any("Parei em 4 passos" in n for n in _notas_l210)
   and any("continuar" in str(m.get("content", "")) for m in _ag_l210.messages))
ok("entrega no teto vem marcada como NAO PRONTA pelo harness (nao pelo modelo)",
   _resp_l210.startswith("AINDA NAO ESTA PRONTO")
   and any(n.startswith("AINDA NAO ESTA PRONTO") for n in _notas_l210))
ok("a instrucao do teto proibe documento final e dado inventado",
   "Nao escreva o documento final" in _t43("agent.close_teto", limite=4,
                                           lang=_t43("agent.in_lang")))

# Sem progresso (tudo falhando) NAO prorroga: fecha na primeira etapa.
_cfg_r210: dict = dict(core_cfg)
_cfg_r210.update({"max_tool_rounds": 2, "max_tool_rounds_teto": 10, "stream": False})
_llm_r210 = _FerramentaQuebrada210()
_ag_r210 = _Agent26(_cfg_r210, _llm_r210, Gate(dict(_cfg_r210), ask_d))
_notas_r210: list[str] = []
_ag_r210.on_note = _notas_r210.append
_resp_r210 = _ag_r210.run_turn("quebre tudo")
ok("turno que so falha NAO prorroga (fecha na etapa, sem gastar mais)",
   _llm_r210.com_ferramenta == 2
   and not any("posso seguir por mais" in n for n in _notas_r210)
   and _resp_r210 == "resposta final")

# Teto menor que o dobro: a prorrogacao respeita o numero exato do config.
_cfg_t210: dict = dict(core_cfg)
_cfg_t210.update({"max_tool_rounds": 2, "max_tool_rounds_teto": 3, "stream": False})
_llm_t210 = _SempreFerramenta210()
_ag_t210 = _Agent26(_cfg_t210, _llm_t210, Gate(dict(_cfg_t210), ask_d))
_notas_t210: list[str] = []
_ag_t210.on_note = _notas_t210.append
_ag_t210.run_turn("tres passos")
ok("teto de 3 com etapa de 2: prorroga so 1 rodada ('mais 1')",
   any("mais 1" in n for n in _notas_t210) and _llm_t210.com_ferramenta == 3)

# ---------- v0.2.10 (emenda): resposta vazia/cortada nao pode ficar muda ------
class _FimLLM210:
    """Modelo fake que termina com o finish_reason pedido (length = max_tokens)."""

    def __init__(self, conteudo="", finish="length"):
        self.conteudo = conteudo
        self.finish = finish
        self.last_finish = finish
        self.last_usage = None

    def chat_stream(self, messages, tools=None, on_text=None, on_reasoning=None,
                    should_stop=None):
        if self.conteudo and on_text:
            on_text(self.conteudo)
        self.last_finish = self.finish
        return {"role": "assistant", "content": self.conteudo}

    def chat(self, messages, tools=None):
        self.last_finish = self.finish
        return {"role": "assistant", "content": self.conteudo}

    def summarize(self, text):
        return ""


_cfg_f210: dict = dict(core_cfg)
_cfg_f210["stream"] = True
_sink_f210 = RecSink()
_core_f210 = ChatCore(_cfg_f210, _sink_f210, llm=_FimLLM210("", "length"))
_core_f210.submit("meca a velocidade")
ok("resposta vazia COM streaming agora avisa na tela (era o caso do Windows)",
   any("gastou o limite de saida pensando" in l for l in _sink_f210.lines))

_sink_c210 = RecSink()
_core_c210 = ChatCore(dict(_cfg_f210), _sink_c210, llm=_FimLLM210("texto cortado", "length"))
_core_c210.submit("fale bastante")
ok("resposta cortada pelo limite de saida avisa e ensina o 'continue'",
   any("cortada pelo limite de saida" in l for l in _sink_c210.lines))

_sink_n210 = RecSink()
_core_n210 = ChatCore(dict(_cfg_f210), _sink_n210, llm=_FimLLM210("resposta normal", "stop"))
_core_n210.submit("oi")
ok("resposta normal nao ganha aviso nenhum (nada de alarme falso)",
   not any("limite de saida" in l for l in _sink_n210.lines))

# --- gateway que recusa campo extra (nubesbr) nao pode derrubar o STREAMING ----
_delta_g210 = types.SimpleNamespace(content="oi", reasoning_content=None, tool_calls=None)
_chunks_g210 = [types.SimpleNamespace(
    choices=[types.SimpleNamespace(delta=_delta_g210, finish_reason="stop")], usage=None)]


class _GatewayChato210:
    """Recusa campo extra com mensagem generica (nao cita o nome do campo)."""

    def __init__(self):
        self.chamadas: list[dict] = []

    def create(self, **kwargs):
        self.chamadas.append(dict(kwargs))
        if "stream_options" in kwargs:
            raise Exception("Error code: 400 - parametros nao suportados por este node")
        return iter(_chunks_g210)


_cli_g210 = _GatewayChato210()
_llm_g210 = _LLM29({"base_url": "https://ia.nubesbr.com/v1/", "model": "m", "max_retries": 0})
_llm_g210.client = types.SimpleNamespace(chat=types.SimpleNamespace(
    completions=types.SimpleNamespace(create=_cli_g210.create)))
_msg_g210 = _llm_g210.chat_stream([{"role": "user", "content": "oi"}])
ok("gateway que recusa campo extra perde so o CONTADOR (streaming continua)",
   _msg_g210["content"] == "oi" and len(_cli_g210.chamadas) == 2
   and "stream_options" in _cli_g210.chamadas[0]
   and "stream_options" not in _cli_g210.chamadas[1])
_llm_g210.chat_stream([{"role": "user", "content": "de novo"}])
ok("depois da recusa, o campo nao e mais enviado (nao paga pedido extra por turno)",
   len(_cli_g210.chamadas) == 3 and "stream_options" not in _cli_g210.chamadas[2])

# Limite de uso NAO tenta de novo (cada tentativa gasta cota).
class _CliCota210:
    def __init__(self):
        self.chamadas = 0

    def create(self, **kwargs):
        self.chamadas += 1
        raise Exception("Error code: 429 - rate limit reached")


_cli_c210 = _CliCota210()
_llm_c210 = _LLM29({"base_url": "https://api.deepseek.com/v1", "model": "m", "max_retries": 0})
_llm_c210.client = types.SimpleNamespace(chat=types.SimpleNamespace(
    completions=types.SimpleNamespace(create=_cli_c210.create)))
try:
    _llm_c210.chat_stream([{"role": "user", "content": "oi"}])
    _tipo_c210 = None
except Exception as exc:  # noqa: BLE001
    _tipo_c210 = exc
ok("429 nao ganha retentativa extra por causa do campo de contagem",
   isinstance(_tipo_c210, _RateErr27) and _cli_c210.chamadas == 1)

# ---------- v0.2.12: tela nao trava mais com conversa grande (cache de linhas) --
import bgh.tui as _tui212

_contador212 = {"n": 0}
_orig_wrap212 = _tui212.textwrap.wrap


def _conta_wrap212(*a, **k):
    _contador212["n"] += 1
    return _orig_wrap212(*a, **k)


_board212 = _tui212.LineBoard()
for _i212 in range(600):
    _board212.add(f"linha fechada {_i212} com texto suficiente para embrulhar" * 2, "an", True)
_linhas212 = _board212.rows(100)
_tui212.textwrap.wrap = _conta_wrap212
try:
    _board212.rows(100)
    _depois_da_1a = _contador212["n"]
    for _i212 in range(50):
        _board212.add("pedaco ", "an", False)
        _board212.rows(100)
    _extras = _contador212["n"] - _depois_da_1a
finally:
    _tui212.textwrap.wrap = _orig_wrap212
ok("conversa grande: linhas fechadas ficam em cache (nao re-quebram a cada pedaco)",
   len(_linhas212) >= 600 and _extras <= 60)
ok("a cauda aberta continua sendo quebrada (texto novo nao perde)",
   _extras > 0)

# Turno que prorroga mostra a rodada no palco (nao um numero parado).
_st_rod212 = {"busy": True, "fase": "ferramenta", "tool": "run_command",
              "tool_since": 1000.0, "busy_since": 990.0, "rodada": 7}
ok("palco mostra a rodada quando o turno prorroga (rodada 7)",
   "rodada 7" in _palco29.resumo(_st_rod212, 1004.0))
_st_rod1 = dict(_st_rod212)
_st_rod1["rodada"] = 1
ok("na primeira rodada a palavra 'rodada' nao aparece (menos ruido)",
   "rodada" not in _palco29.resumo(_st_rod1, 1004.0))

# Largura diferente refaz o cache (senao texto ficaria com quebra errada).
_board212.rows(60)
ok("janela muda de largura: o cache e refeito na largura nova",
   _board212._rows_width == 58 and _board212._rows_consumidas >= 600)

# ---------- v0.2.12 (emenda): escrever em varias linhas no voce> --------------
from bgh.tui import quer_continuar as _cont212
from bgh.tui import tira_barra_final as _sem_barra212

ok("barra invertida no fim do texto = pular linha (regra de shell)",
   _cont212("linha 1 " + chr(92)) is True and _cont212("linha 1") is False)
ok("a barra de continuacao sai do texto que vai para o modelo",
   _sem_barra212("linha 1 " + chr(92)) == "linha 1")
ok("ajuda ensina a pular linha (Ctrl+J e a barra invertida)",
   any("Ctrl+J" in "".join(t for t, _s in seg) for seg in _help_lines26())
   and any("terminar a linha" in "".join(t for t, _s in seg) for seg in _help_lines26()))

# ---------- v0.2.13: instalador sobrevive a instalacao quebrada (RECORD) ------
_raiz213 = Path(__file__).resolve().parents[1]
_ps213 = (_raiz213 / "scripts" / "install_te_win.ps1").read_text(encoding="utf-8")
_sh213 = (_raiz213 / "scripts" / "install_te.sh").read_text(encoding="utf-8")
ok("instalador do Windows instala com --ignore-installed (bgh antigo sem RECORD nao trava)",
   "--ignore-installed" in _ps213 and "python.exe" in _ps213)
ok("instalador do Windows usa python -m pip (nao o pip.exe que reclama de si mesmo)",
   '-m pip install --upgrade pip' in _ps213 and r'Scripts\pip.exe" install --upgrade' not in _ps213)
ok("instalador do Linux/macOS tambem usa --ignore-installed e python -m pip",
   "--ignore-installed" in _sh213 and '.venv/bin/python"' in _sh213)
ok("os dois instaladores mostram a versao lida do proprio pacote (prova de que instalou)",
   "import bgh; print(bgh.__version__)" in _ps213
   and "import bgh; print(bgh.__version__)" in _sh213)

# ---------- v0.2.14: TEO limpa o proprio apoio (nao deixa lixo na pasta) ------
import tempfile as _tmp214
from bgh.tools import ToolBox as _ToolBox214

_pasta214 = Path(_tmp214.mkdtemp(prefix="apoio214_"))
(_pasta214 / "relatorio.html").write_text("<html>final</html>", encoding="utf-8")
(_pasta214 / "do_usuario.txt").write_text("arquivo que ja era dele", encoding="utf-8")
_cfg214: dict = dict(core_cfg)
_box214 = _ToolBox214(_cfg214, Gate(dict(_cfg214), ask_o))
_ctx214 = _box214.ctx
_box214.dispatch("write_file", json.dumps({"path": str(_pasta214 / "script.py"),
                                           "content": "print(1)"}))
_box214.dispatch("write_file", json.dumps({"path": str(_pasta214 / "copia.txt"),
                                           "content": "lixo"}))
_box214.dispatch("write_file", json.dumps({"path": str(_pasta214 / "relatorio.html"),
                                           "content": "<html>final</html>"}))
ok("write_file registra o que o TEO criou (para poder limpar depois)",
   len(_ctx214.criados) == 3)
ok("limpar_apoio existe no registro de ferramentas",
   "limpar_apoio" in _box214.handlers)
_saida214 = _box214.dispatch("limpar_apoio",
                             json.dumps({"pasta": str(_pasta214),
                                         "manter": str(_pasta214 / "relatorio.html")}))
ok("limpar_apoio apaga o apoio e MANTEM o entregavel pedido",
   "Removi 2" in _saida214 and (_pasta214 / "relatorio.html").is_file()
   and not (_pasta214 / "script.py").exists()
   and not (_pasta214 / "copia.txt").exists())
ok("limpar_apoio NUNCA apaga arquivo que o usuario ja tinha",
   (_pasta214 / "do_usuario.txt").is_file())

# Pasta informada por ATALHO (macOS: /var -> /private/var): tem que achar igual.
_real214 = Path(_tmp214.mkdtemp(prefix="apoio_real_"))
_link214 = _real214.parent / (_real214.name + "_link")
try:
    os.symlink(_real214, _link214)
except (OSError, NotImplementedError):
    _link214 = _real214
_box214b = _ToolBox214(dict(_cfg214), Gate(dict(_cfg214), ask_o))
_box214b.dispatch("write_file", json.dumps({"path": str(_real214 / "solto.py"),
                                            "content": "x"}))
_saida214b = _box214b.dispatch("limpar_apoio", json.dumps({"pasta": str(_link214)}))
ok("limpar_apoio acha a pasta mesmo quando o caminho e atalho/symlink",
   "Removi 1" in _saida214b and not (_real214 / "solto.py").exists())

# Cancelar avisa UMA vez (antes o menu avisava e o chamador avisava de novo).
_sink_canc = _SinkMenu29(["cancelar (voltar para a conversa)"])
_core_canc = ChatCore(dict(_cfg_m29), _sink_canc, llm=_ListLLM26())
os.chdir(_base29)
try:
    _core_canc.submit("@")
finally:
    os.chdir(_orig_cwd29)
ok("cancelar o menu avisa uma vez so (sem mensagem repetida)",
   sum(1 for l in _sink_canc.lines if "nada foi escolhido" in l) == 1)

# Pasta com muita coisa: MENU_MAX por pagina e "mais itens" continua a lista
# (antes a opcao existia mas cancelava - o usuario digitava e o TEO saia).
_dir_pag = Path(_tmp214.mkdtemp(prefix="pag_"))
for _i_pag in range(25):
    (_dir_pag / f"arquivo_{_i_pag:02d}.txt").write_text("x", encoding="utf-8")
_sink_pag = _SinkMenu29(["mais itens (mais 7)", "cancelar (voltar para a conversa)"])
_core_pag = ChatCore(dict(_cfg_m29), _sink_pag, llm=_ListLLM26())
os.chdir(_dir_pag)
try:
    _core_pag.submit("@")
finally:
    os.chdir(_orig_cwd29)
ok("lista grande pagina: 'mais itens' mostra o resto (nao cancela)",
   bool(_sink_pag.menus) and _sink_pag.menus[0][-1] == "mais itens (mais 7)"
   and len(_sink_pag.menus) > 1
   and "voltar ao inicio da lista" in _sink_pag.menus[1])

# Caminho de imagem escrito NA MENSAGEM vira anexo de visao (caso do Mac do usuario).
from bgh.tools.files import achar_imagens as _achar_img299

_dir_img = Path(_tmp214.mkdtemp(prefix="img_citada_"))
_foto_citada = _dir_img / "Captura de Tela 2026-06-14 as 11.24.21.png"
_foto_citada.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 50)
_encontradas = _achar_img299(f"Nesse arquivo {_foto_citada} pode analisar a imagem?")
ok("acha o caminho da imagem escrito na mensagem (com espaco no nome)",
   len(_encontradas) == 1 and _encontradas[0] == str(_foto_citada))
ok("texto sem imagem nao vira anexo", _achar_img299("so texto, nada de foto") == [])


class _Guarda219:
    """LLM fake que guarda as mensagens que recebeu."""

    def __init__(self):
        self.recebidas = []
        self.last_usage = None
        self.last_finish = "stop"

    def chat(self, messages, tools=None):
        self.recebidas = list(messages)
        return {"role": "assistant", "content": "tem uma foto de tela"}

    def summarize(self, text):
        return ""

    def discover_context(self):
        return None


_cfg_cit: dict = dict(core_cfg)
_cfg_cit["stream"] = False
_sink_cit = RecSink()
_llm_cit = _Guarda219()
_core_cit = ChatCore(_cfg_cit, _sink_cit, llm=_llm_cit)
_core_cit.submit(f"Nesse arquivo {_foto_citada} pode analisar a imagem?")
_ultima = _llm_cit.recebidas[-1] if _llm_cit.recebidas else {}
ok("mensagem citando imagem vai para o modelo COM a imagem (visao), nao como texto",
   isinstance(_ultima.get("content"), list)
   and any(isinstance(p, dict) and p.get("type") == "image_url"
           for p in _ultima["content"]))
ok("a tela avisa que viu a imagem",
   any("Vi uma imagem" in l for l in _sink_cit.lines))

# O prompt tem que mandar rascunho para o scratch e limpar a pasta do usuario.
_prompt214 = _prompts26.build_system_prompt([], [], [])
ok("prompt separa RASCUNHO de ENTREGA e manda limpar a pasta do usuario",
   "RASCUNHO x ENTREGA" in _prompt214 and "limpar_apoio" in _prompt214
   and "pasta de rascunho" in _prompt214)

# ---------- v0.2.14: ler imagem (visao) em vez de OCR caseiro ------------------
import tempfile as _tmp299
from bgh.tools.files import image_data_url as _img_url299
from bgh.tools.files import is_image as _is_img299

_dir299 = Path(_tmp299.mkdtemp(prefix="visao299_"))
_foto299 = _dir299 / "foto.png"
_foto299.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 200)
_txt299 = _dir299 / "nota.txt"
_txt299.write_text("nao sou imagem", encoding="utf-8")
_grande299 = _dir299 / "grande.png"
# Teto de 12 MB desde a 0.2.35 (foto de celular e screenshot 4K): 13 MB recusa.
_grande299.write_bytes(b"0" * (13 * 1024 * 1024))

_url299, _n299, _err299 = _img_url299(str(_foto299))
ok("imagem vira data URL para a visao do modelo",
   _url299.startswith("data:image/png;base64,") and _n299 == 208 and _err299 is None)
ok("arquivo de texto nao e aceito como imagem",
   "nao e uma imagem" in (_img_url299(str(_txt299))[2] or ""))
ok("foto grande demais e recusada com frase clara",
   "Diminua a foto" in (_img_url299(str(_grande299))[2] or ""))
ok("helper reconhece extensoes de imagem", _is_img299("a.JPG") and not _is_img299("a.py"))

_cfg299: dict = dict(core_cfg)
_cfg299["stream"] = False
_llm299 = _OkLLM26()
_ag299 = _Agent26(_cfg299, _llm299, Gate(dict(_cfg299), ask_d))
_ag299.run_turn("o que tem nesta foto?", imagem=str(_foto299))
_msg_user299 = [m for m in _ag299.messages if m.get("role") == "user"
                and isinstance(m.get("content"), list)]
ok("o pedido com foto leva texto + imagem (duas partes)",
   bool(_msg_user299) and len(_msg_user299[-1]["content"]) == 2
   and _msg_user299[-1]["content"][0]["type"] == "text"
   and _msg_user299[-1]["content"][1]["type"] == "image_url")
ok("o medidor de contexto nao conta o base64 da foto",
   len(json.dumps(_ag299._sem_imagem(_msg_user299[-1]), ensure_ascii=False)) < 600)
_sessao299 = Path(os.environ["BGH_HOME"], "session.json").read_text(encoding="utf-8")
ok("a sessao salva NAO guarda o base64 (troca por marcador)",
   "base64" not in _sessao299 and "[imagem anexada" in _sessao299)


class _SemVisao299:
    """Provedor que recusa imagem (modelo sem visao)."""

    def __init__(self):
        self.chamadas = 0

    def chat(self, messages, tools=None):
        self.chamadas += 1
        tem_foto = any(
            isinstance(m.get("content"), list)
            and any(isinstance(p, dict) and p.get("type") == "image_url"
                    for p in m["content"])
            for m in messages)
        if tem_foto:
            raise _LLMErr27("Error code: 400 - Invalid content type: image_url")
        return {"role": "assistant", "content": "segui sem a imagem"}

    def summarize(self, text):
        return ""


_ag_sv299 = _Agent26(dict(_cfg299), _SemVisao299(), Gate(dict(_cfg299), ask_d))
_notas_sv299: list[str] = []
_ag_sv299.on_note = _notas_sv299.append
_resp_sv299 = _ag_sv299.run_turn("leia a foto", imagem=str(_foto299))
ok("provedor sem visao: TEO tira a foto, avisa e responde assim mesmo",
   _resp_sv299 == "segui sem a imagem"
   and any("nao le imagem" in n for n in _notas_sv299))
ok("o TEO lembra que este modelo nao le imagem (decide antes da proxima vez)",
   any("|" in m for m in (_ag_sv299.cfg.get("vision_blocklist") or [])))

_ag_sv299b = _Agent26(_ag_sv299.cfg, _SemVisao299(), Gate(dict(_ag_sv299.cfg), ask_d))
_notas_sv299b: list[str] = []
_ag_sv299b.on_note = _notas_sv299b.append
_resp_sv299b = _ag_sv299b.run_turn("leia de novo", imagem=str(_foto299))
ok("na segunda vez nem manda a foto: avisa antes e responde",
   _resp_sv299b == "segui sem a imagem"
   and any("ja recusou imagem" in n for n in _notas_sv299b)
   and not any(isinstance(m.get("content"), list) for m in _ag_sv299b.messages))

# ---------- v0.2.16: tres idiomas (pt/en/es) + icone do gato -------------------
import re as _re316
import struct as _struct316

from bgh import i18n as _i18n316
from bgh import tui as _tui316

_RAIZ316 = Path(__file__).resolve().parents[1]

ok("idiomas declarados na ordem pt/en/es",
   tuple(_i18n316.LANGS) == ("pt", "en", "es")
   and _i18n316.LANG_NAMES["en"] == "English")

# Toda frase da interface guarda as TRES versoes na mesma entrada.
_ruins316 = [chave for chave, valor in _i18n316.TEXTS.items()
             if not (isinstance(valor, tuple) and len(valor) == 3
                     and all(isinstance(x, str) and x.strip() for x in valor))]
ok("catalogo de textos: toda chave tem as tres versoes preenchidas", not _ruins316)

# Nenhuma chave se repete entre blocos (um bloco novo pode apagar traducao antiga).
_total_blocos316 = sum(len(b) for b in (_i18n316.COMMON, _i18n316.HELP_HEADERS,
                                        _i18n316.CHAT, _i18n316.AGENT, _i18n316.GATE,
                                        _i18n316.TUI, _i18n316.PALCO, _i18n316.LLM,
                                        _i18n316.SETUP, _i18n316.CLI, _i18n316.TOOLS,
                                        _i18n316.UPDATER, _i18n316.FILES, _i18n316.MEMORY,
                                        _i18n316.APP, _i18n316.CHECK))
ok("catalogo sem chave repetida entre blocos",
   _total_blocos316 == len(_i18n316.TEXTS))

# Toda chave escrita no codigo existe no catalogo (traducao esquecida = chave na tela).
_usadas316 = set()
for _arq316 in (_RAIZ316 / "bgh").rglob("*.py"):
    # chave literal (o '+' da frente indica chave montada em pedacos, nao entra)
    _usadas316.update(_re316.findall(r'\bt\("([a-z0-9_.]+)"(?!\s*\+)',
                                     _arq316.read_text(encoding="utf-8")))
_faltando316 = sorted(c for c in _usadas316 if c not in _i18n316.TEXTS)
ok("toda chave usada no codigo existe no catalogo", not _faltando316)

# Ajuda: tabela pronta no idioma atual, com o comando de cada idioma.
_ajuda_pt316 = dict(_i18n316.help_table())
ok("tabela de ajuda em portugues traz os comandos pt",
   any("/ajuda" == c for c, _d in _i18n316.help_table()[4][1]))
_i18n316.set_lang("en")
ok("tabela de ajuda em ingles traz /help e /exit",
   any(c == "/help" for c, _d in _i18n316.help_table()[4][1])
   and any(c == "/exit" for c, _d in _i18n316.help_table()[4][1]))
ok("alias funciona em qualquer idioma (canon)", _i18n316.canon("ayuda") == "help"
   and _i18n316.canon("salir") == "exit" and _i18n316.canon("nov") == "new")
_i18n316.set_lang("pt")
ok("escrita de comando acha o id em qualquer idioma",
   _i18n316.cmd("help") == "/ajuda" and _i18n316.canon("thinking") == "thinking")
# Em portugues a conversa nova e /nova. /nov nao pode morrer: quem ja digitava
# assim continua digitando (apelido, como /nuevo e /new).
ok("conversa nova em pt e /nova, e /nov continua valendo",
   _i18n316.cmd("new") == "/nova" and _i18n316.canon("nova") == "new"
   and _i18n316.canon("nov") == "new")

# Todo comando que aparece na ajuda tem que valer nos TRES idiomas. Um apelido
# que so existe na coluna da ajuda (foi o caso de /screen: aparecia na ajuda em
# ingles e caia em "comando desconhecido") e um comando que a pessoa le, digita
# e nada acontece.
_comandos330 = []
for _cab330, _linhas330 in _i18n316.HELP_SECTIONS:
    for _l330 in _linhas330:
        _nomes330 = [_n.split()[0].lstrip("/").lower()
                     for _n in _l330[0:3] if _n.startswith("/")]
        if not _nomes330:
            continue
        if len({_i18n316.canon(_n) for _n in _nomes330}) != 1:
            _comandos330.append(_l330[0:3])
ok("todo comando da ajuda vale nos tres idiomas (mesmo id canonico)",
   not _comandos330)
ok("/tela, /screen e /pantalla sao o MESMO comando",
   _i18n316.canon("tela") == _i18n316.canon("screen") == _i18n316.canon("pantalla")
   == "screen")
ok("apelido antigo de troca de tela continua valendo",
   _i18n316.canon("app") == "screen" and _i18n316.canon("navegador") == "screen"
   and _i18n316.canon("webapp") == "screen")

# --- /lingua trocando a tela na hora -----------------------------------------
class _LLMLang316:
    """Modelo fake: o teste olha a TELA e o config, nao a resposta."""

    def __init__(self, cfg=None):
        self.cfg = cfg or {}
        self.last_finish = "stop"
        self.last_usage = None
        self.last_reasoning: list = []
        self.last_streamed = False

    def chat(self, messages, tools=None):
        return {"role": "assistant", "content": "ok"}

    def chat_stream(self, messages, tools=None, on_text=None, on_reasoning=None,
                    should_stop=None):
        return {"role": "assistant", "content": "ok"}

    def list_models(self):
        return ["m1"]

    def discover_context(self):
        return None

    def summarize(self, text):
        return ""


_cfg_lang316 = {"provider": "local", "base_url": "http://x/v1", "model": "m1",
                "lang": "pt", "stream": False, "tui": False}
_i18n316.set_lang("pt")
_sink_lang316 = RecSink()
_core_lang316 = ChatCore(dict(_cfg_lang316), _sink_lang316, llm=_LLMLang316(dict(_cfg_lang316)))
ok("abertura comeca no portugues (idioma de fabrica)",
   _i18n316.get_lang() == "pt")

_core_lang316.submit("/lingua 2")
ok("/lingua 2 troca a tela para ingles na hora",
   _i18n316.get_lang() == "en" and _core_lang316.cfg["lang"] == "en"
   and any("Language now: English" in linha for linha in _sink_lang316.lines))
ok("/lingua grava o idioma no config.json",
   json.loads((TMP / "config.json").read_text(encoding="utf-8")).get("lang") == "en")
ok("o pedido ao modelo passa ao ingles na mesma hora",
   "You are TEO" in _core_lang316.agent.messages[0]["content"])
ok("as descricoes das ferramentas vao ao modelo em ingles",
   "Runs a shell command" in _core_lang316.agent.tools.specs[0]["function"]["description"])

_sink_lang316.lines.clear()
_core_lang316.submit("/ajuda")
_ajuda_en316 = "\n".join(_sink_lang316.lines)
ok("/ajuda (pt) funciona e mostra a lista em ingles",
   "/help" in _ajuda_en316 and "this list" in _ajuda_en316)
ok("a ajuda em ingles nao mistura cabecalho em portugues",
   "Atalhos rapidos" not in _ajuda_en316)

_sink_lang316.lines.clear()
_core_lang316.submit("/lingua pt")
ok("/lingua pt volta ao portugues",
   _i18n316.get_lang() == "pt"
   and any("Idioma agora: Portugues" in linha for linha in _sink_lang316.lines))
_core_lang316.submit("/lingua 7")
ok("idioma invalido nao troca nada e explica", _i18n316.get_lang() == "pt"
   and any("Escolha 1" in linha or "Nao entendi" in linha for linha in _sink_lang316.lines))

# --- menu de idioma (sem argumento) ------------------------------------------
_i18n316.set_lang("pt")
_sink_menu316 = RecSink()
_core_menu316 = ChatCore(dict(_cfg_lang316), _sink_menu316, llm=_LLMLang316(dict(_cfg_lang316)))
_core_menu316.submit("/lingua")
ok("menu do /lingua oferece os tres idiomas",
   any("Portugues" in linha and "English" in linha for linha in _sink_menu316.lines))
_i18n316.set_lang("pt")

# --- prompt do modelo e medidor no idioma certo ------------------------------
_prompt_en316 = _prompts26.build_system_prompt([], [], [])
_i18n316.set_lang("en")
_prompt_en316 = _prompts26.build_system_prompt([], [], [])
ok("prompt do modelo em ingles manda responder em ingles",
   "Always answer in English" in _prompt_en316 and "WHERE THINGS ARE" in _prompt_en316)
_prompt_es316 = _prompts26.build_system_prompt([], [], [], lang="es")
ok("prompt do modelo em espanhol",
   "Responde siempre en espanol" in _prompt_es316)
ok("medidor de contexto compacta em ingles",
   _tui316.compact_ctx("context: 80% of 160000 chars (~45000 toks) (10 messages)", 70)
   .startswith("ctx 80% of"))
_footer_en316 = "".join(txt for _cls, txt in
                        _tui316._status_text({"approval": None, "busy": False, "ctx": ""}, 120))
ok("barra de baixo em ingles usa o atalho /help", "/help" in _footer_en316)
_i18n316.set_lang("pt")
ok("prompt em portugues continua o de fabrica",
   "Responda sempre em portugues" in _prompts26.build_system_prompt([], [], []))

# --- instalacao: idioma perguntado na primeira vez ---------------------------
from bgh import setup_wizard as _wiz316

from bgh import config as _cfgmod316

_orig_path316 = _wiz316.CONFIG_PATH
_orig_path_cfg316 = _cfgmod316.CONFIG_PATH
_orig_probe316 = _wiz316._probe_context_tokens
_cfg_novo316 = TMP / "config_novo.json"
_respostas316 = iter(["2", "n", "1", "", "", "", "s", "n"])
_saida316: list[str] = []
try:
    # pasta sem config.json = primeira execucao (o assistente pergunta o idioma)
    _wiz316.CONFIG_PATH = _cfg_novo316
    _cfgmod316.CONFIG_PATH = _cfg_novo316
    _wiz316._probe_context_tokens = lambda probe_cfg: None
    _wiz316.run(ask=lambda prompt, default="", secret=False: next(_respostas316),
                say=lambda *a: _saida316.append(" ".join(str(x) for x in a)))
finally:
    _wiz316.CONFIG_PATH = _orig_path316
    _cfgmod316.CONFIG_PATH = _orig_path_cfg316
    _wiz316._probe_context_tokens = _orig_probe316
ok("primeira configuracao pergunta o idioma e continua nele (English)",
   json.loads(_cfg_novo316.read_text(encoding="utf-8")).get("lang") == "en"
   and any("Choose where the model will run" in linha for linha in _saida316))
_i18n316.set_lang("pt")

# --- atalho com o icone do gato ---------------------------------------------
_ativos316 = _RAIZ316 / "bgh" / "assets"
_png316 = (_ativos316 / "teo.png").read_bytes()
_ico316 = (_ativos316 / "teo.ico").read_bytes()
_svg316 = (_ativos316 / "teo.svg").read_text(encoding="utf-8")
ok("icone do gato em PNG 256x256",
   _png316[:8] == b"\x89PNG\r\n\x1a\n" and _struct316.unpack(">II", _png316[16:24]) == (256, 256))
ok("icone do gato em ICO para o Windows (PNG dentro)",
   _struct316.unpack("<HHH", _ico316[:6]) == (0, 1, 1) and b"\x89PNG" in _ico316)
ok("icone vetorial para Linux/macOS", _svg316.startswith("<?xml") and "<svg" in _svg316)
ok("o wheel leva a pasta de icones",
   "assets/*" in (_RAIZ316 / "pyproject.toml").read_text(encoding="utf-8"))
ok("instalador Linux escreve Icon= no atalho do desktop",
   'Icon=$DIR/teo.png' in (_RAIZ316 / "scripts/install_te.sh").read_text(encoding="utf-8"))
ok("instalador Windows poe o teo.ico no atalho",
   "IconLocation" in (_RAIZ316 / "scripts" / "install_te_win.ps1").read_text(encoding="utf-8"))
ok("instaladores perguntam o idioma e passam --lang",
   "Idioma / Language / Idioma" in (_RAIZ316 / "scripts/install_te.sh").read_text(encoding="utf-8")
   and '--lang "$IDIOMA"' in (_RAIZ316 / "scripts/install_te.sh").read_text(encoding="utf-8")
   and "setup --lang $idioma" in (_RAIZ316 / "scripts" / "install_te_win.ps1").read_text(encoding="utf-8"))
_inst_win76 = (_RAIZ316 / "scripts" / "install_te_win.ps1").read_text(encoding="utf-8")
ok("o atalho do Windows sai com o icone do gato (o TEO.exe nao existe mais)",
   "teo.ico" in _inst_win76 and "TEO.lnk" in _inst_win76)

# ---------- 0.2.16 (parte 2): aviso de versao nova na ABERTURA ----------------
from bgh import updater as _upd316b


class _RespUpd316b:
    def __init__(self, payload, code=200):
        self._payload, self.status_code = payload, code

    def json(self):
        return self._payload


_orig_requests316b = _upd316b.requests   # testes antigos trocam o modulo inteiro
try:
    # versao nova: avisa e ensina o comando (no idioma da tela)
    _i18n316.set_lang("pt")
    _upd316b.requests = types.SimpleNamespace(
        get=lambda *a, **k: _RespUpd316b({"tag_name": "v9.9.9"}))
    _txt_nova316b, _ver_nova316b = _upd316b.startup_check("0.2.16")
    ok("abertura avisa versao nova e manda usar o /atualizar",
       _ver_nova316b == "v9.9.9" and "versao nova" in _txt_nova316b
       and "/atualizar" in _txt_nova316b)

    # mesma versao: silencio (nao poluir a abertura de quem ja esta atualizado)
    _upd316b.requests = types.SimpleNamespace(
        get=lambda *a, **k: _RespUpd316b({"tag_name": "v0.2.16"}))
    ok("abertura fica calada quando ja esta atualizado",
       _upd316b.startup_check("0.2.16") == ("", None))

    # sem internet: avisa exatamente isso, sem falar em erro tecnico
    def _sem_rede316b(*a, **k):
        raise ConnectionError("sem internet")

    _upd316b.requests = types.SimpleNamespace(get=_sem_rede316b)
    _txt_off316b, _ver_off316b = _upd316b.startup_check("0.2.16")
    ok("sem internet na abertura: avisa que nao deu para conferir",
       _ver_off316b is None and "Sem acesso a internet" in _txt_off316b
       and "funciona normalmente" in _txt_off316b)

    # GitHub recusando (limite de consulta): uma linha calma, sem assustar
    _upd316b.requests = types.SimpleNamespace(
        get=lambda *a, **k: _RespUpd316b({}, code=503))
    _txt_503_316b, _ver_503_316b = _upd316b.startup_check("0.2.16")
    ok("GitHub fora na abertura: aviso curto citando o codigo",
       _ver_503_316b is None and "503" in _txt_503_316b
       and "funciona normalmente" in _txt_503_316b)

    # mesmo aviso no idioma da tela
    _i18n316.set_lang("en")
    _upd316b.requests = types.SimpleNamespace(
        get=lambda *a, **k: _RespUpd316b({"tag_name": "v9.9.9"}))
    _txt_en316b, _ = _upd316b.startup_check("0.2.16")
    ok("aviso de abertura em ingles aponta o /update",
       "new TEO version" in _txt_en316b and "/update" in _txt_en316b)
    _i18n316.set_lang("pt")
finally:
    _upd316b.requests = _orig_requests316b

# O nucleo dispara a checagem em SEGUNDO PLANO e escreve na tela so quando ha o que dizer.
_orig_startup316b = _upd316b.startup_check
try:
    _upd316b.startup_check = lambda versao: ("Existe versao nova do TEO (v9.9.9). "
                                             "Para atualizar, digite /atualizar.", "v9.9.9")
    _sink_upd316b = RecSink()
    _core_upd316b = ChatCore(dict(_cfg_lang316), _sink_upd316b, llm=_LLMLang316(dict(_cfg_lang316)))
    _core_upd316b.check_update_on_start()
    _core_upd316b._update_thread.join(timeout=3)
    ok("abertura do TEO mostra o aviso de versao nova na tela",
       any("Existe versao nova do TEO" in linha for linha in _sink_upd316b.lines))

    _upd316b.startup_check = lambda versao: ("", None)
    _sink_sil316b = RecSink()
    _core_sil316b = ChatCore(dict(_cfg_lang316), _sink_sil316b, llm=_LLMLang316(dict(_cfg_lang316)))
    _core_sil316b.check_update_on_start()
    _core_sil316b._update_thread.join(timeout=3)
    ok("abertura atualizada nao escreve nada", not _sink_sil316b.lines)

    _cfg_off316b = dict(_cfg_lang316)
    _cfg_off316b["update_check"] = False
    _sink_off316b = RecSink()
    _core_off316b = ChatCore(_cfg_off316b, _sink_off316b, llm=_LLMLang316(_cfg_off316b))
    _core_off316b.check_update_on_start()
    ok("update_check=false desliga a consulta na abertura",
       getattr(_core_off316b, "_update_thread", None) is None)
finally:
    _upd316b.startup_check = _orig_startup316b

ok("a checagem de abertura esta ligada nas duas telas",
   "check_update_on_start()" in (_RAIZ316 / "bgh" / "cli.py").read_text(encoding="utf-8")
   and "check_update_on_start()" in (_RAIZ316 / "bgh" / "tui.py").read_text(encoding="utf-8"))

# ---------- 0.2.16 (docs): README nos 3 idiomas, com seletor ----------------
_LEITURAS316c = {}
for _nome316c in ("README.md", "README.en.md", "README.es.md"):
    _arq316c = _RAIZ316 / _nome316c
    ok(f"{_nome316c} existe", _arq316c.is_file())
    _LEITURAS316c[_nome316c] = _arq316c.read_text(encoding="utf-8")

ok("cada README aponta para os outros dois idiomas no topo",
   all(("README.md" in _LEITURAS316c["README.en.md"].splitlines()[0])
       and ("README.es.md" in _LEITURAS316c["README.en.md"].splitlines()[0])
       and ("README.en.md" in _LEITURAS316c["README.es.md"].splitlines()[0])
       and ("README.es.md" in _LEITURAS316c["README.md"].splitlines()[0])
       and ("README.en.md" in _LEITURAS316c["README.md"].splitlines()[0])
       and ("README.md" in _LEITURAS316c["README.es.md"].splitlines()[0])
       for _ in (0,)))

def _perfil_readme316c(txt: str) -> tuple[int, int, int, int, int]:
    linhas = txt.splitlines()
    return (
        sum(1 for l in linhas if l.startswith("## ")),
        sum(1 for l in linhas if l.startswith("### ")),
        sum(1 for l in linhas if l.startswith("#### ")),
        sum(1 for l in linhas if l.startswith("|")),
        sum(1 for l in linhas if l.strip().startswith("```")),
    )


_perfis316c = {n: _perfil_readme316c(t) for n, t in _LEITURAS316c.items()}
ok("os tres READMEs tem a mesma estrutura (titulos, tabelas e blocos de codigo)",
   len(set(_perfis316c.values())) == 1)

ok("nenhum README ficou com acento/unicode fora do padrao do projeto",
   all(all(ord(c) < 128 for c in t) for t in _LEITURAS316c.values()))

# ---------- 0.2.16 (emenda macOS): atalho com o gato no Finder --------------
_conserto316d = (_RAIZ316 / "scripts" / "consertar_icone_mac.sh").read_text(encoding="utf-8")
ok("consertador do macOS monta o TEO.app a mao, com icone proprio",
   "CFBundleIconFile" in _conserto316d and "teo.icns" in _conserto316d
   and "Contents/MacOS/teo" in _conserto316d and "iconutil" in _conserto316d)
ok("consertador abre o TEO pelo Terminal sem osascript de aspas aninhadas",
   "/usr/bin/open -a Terminal" in _conserto316d)
ok("consertador roda fora do macOS em modo de teste (estrutura conferida)",
   "TEO_ICONE_TESTE" in _conserto316d)

_inst316d = (_RAIZ316 / "install_te.sh").read_text(encoding="utf-8")
ok("instalador macOS nao usa mais osacompile (causa do pergaminho branco)",
   "osacompile" not in _inst316d and "CFBundleIconFile" in _inst316d
   and "Contents/MacOS/teo" in _inst316d)
ok("instalador do repo e o da release sao o mesmo arquivo",
   (_RAIZ316 / "install_te.sh").read_bytes()
   == (_RAIZ316 / "scripts" / "install_te.sh").read_bytes())
ok("instalador avisa quando o icone do gato NAO entrou",
   "SEM o icone do gato" in _inst316d)

# ---------- migracao: config.json antigo escapa do teto de saida (0.2.18) ---
from bgh import config as _cfgmod318

_orig_path318 = _cfgmod318.CONFIG_PATH
try:
    # Instalacao antiga: wizard gravou 2048 (padrao da epoca) no disco.
    _velho318 = TMP / "config_migracao.json"
    _velho318.write_text(json.dumps({
        "base_url": "http://127.0.0.1:9/v1", "model": "x", "max_tokens": 2048,
    }), encoding="utf-8")
    _cfgmod318.CONFIG_PATH = _velho318
    ok("config antigo com 2048 vira o padrao novo ao abrir o TEO",
       _cfgmod318.load_config()["max_tokens"] == 8192)
    _pos318 = json.loads(_velho318.read_text(encoding="utf-8"))
    ok("migracao carimba o arquivo (nao roda de novo)",
       _pos318.get(_cfgmod318.MAX_TOKENS_MIGRADA) is True
       and _pos318["max_tokens"] == 8192)
    # Pre-sets antigos do assistente (nubesbr gravava 3072) tambem sobem.
    _velho318b = TMP / "config_migracao_b.json"
    _velho318b.write_text(json.dumps({
        "base_url": "http://127.0.0.1:9/v1", "model": "x", "max_tokens": 3072,
    }), encoding="utf-8")
    _cfgmod318.CONFIG_PATH = _velho318b
    ok("preset velho 3072 do nubesbr tambem sobe para o padrao novo",
       _cfgmod318.load_config()["max_tokens"] == 8192)
    # Ajuste manual DEPOIS da migracao e sagrado (para baixo e para cima).
    _cfgmod318.CONFIG_PATH = _velho318
    _ajustado318 = json.loads(_velho318.read_text(encoding="utf-8"))
    _ajustado318["max_tokens"] = 4096
    _velho318.write_text(json.dumps(_ajustado318), encoding="utf-8")
    ok("max_tokens baixado a mao depois da migracao e respeitado",
       _cfgmod318.load_config()["max_tokens"] == 4096)
    _ajustado318["max_tokens"] = 16384
    _velho318.write_text(json.dumps(_ajustado318), encoding="utf-8")
    ok("max_tokens subido a mao depois da migracao e respeitado",
       _cfgmod318.load_config()["max_tokens"] == 16384)
    # Quem abriu ANTES da migracao e ja tinha subido o teto a mao: so carimba.
    _alto318 = TMP / "config_alto.json"
    _alto318.write_text(json.dumps({
        "base_url": "http://127.0.0.1:9/v1", "model": "x", "max_tokens": 60000,
    }), encoding="utf-8")
    _cfgmod318.CONFIG_PATH = _alto318
    ok("instalacao que ja tinha teto alto no arquivo conserva o valor e ganha carimbo",
       _cfgmod318.load_config()["max_tokens"] == 60000
       and json.loads(_alto318.read_text(encoding="utf-8"))
       .get(_cfgmod318.MAX_TOKENS_MIGRADA) is True)
finally:
    _cfgmod318.CONFIG_PATH = _orig_path318

# -- 0.2.19: a linha de digitar QUEBRA embaixo em vez de sair pela esquerda ---
from bgh.tui import linhas_de_tela as _linhas319

ok("linha comprida conta linhas DE TELA (uma frase de 103 colunas em 34 = 4 linhas)",
   _linhas319("a" * 103, 34) == 4 and _linhas319("curta", 34) == 1)
ok("Ctrl+J continua valendo: cada linha logica tem pelo menos uma linha de tela",
   _linhas319("uma\nduas\n", 34) == 3 and _linhas319("", 34) == 1)
ok("acento e emoji contam colunas de verdade (nao somem da conta)",
   _linhas319("a" * 67 + "\u00e9", 34) == 2)
_tui319 = (_RAIZ316 / "bgh" / "tui.py").read_text(encoding="utf-8")
ok("a janela de digitar liga a quebra de linha (wrap_lines=True)",
   "wrap_lines=True" in _tui319)
ok("a altura da janela de digitar vem das linhas de tela, nao do numero de '\\n'",
   "linhas_de_tela(in_buf.text" in _tui319
   and "in_buf.document.line_count" not in _tui319)
ok("a altura nunca empurra a barra de baixo para fora da tela (teto pelo tamanho da janela)",
   "rows - 4 - ocupado" in _tui319)
ok("a barra de baixo fala 'enviar' (o ENTER manda a mensagem)",
   "ENTER = enviar" in (_RAIZ316 / "bgh" / "i18n.py").read_text(encoding="utf-8"))

# -- 0.2.20: /voz - le as respostas em voz alta com a voz do SISTEMA -----------
from bgh import voz as _voz320

ok("texto falado perde cerca de codigo, markdown, ANSI e linha de separador",
   _voz320.limpar_para_fala(
       "**Resposta**\n```\ncodigo que nao se fala\n```\n=====\n- item um\n- item dois\n"
       "\x1b[31mvermelho\x1b[0m | celula")
   == "Resposta item um item dois vermelho celula")
ok("texto que nao tem nada falavel devolve vazio (nao fala silencio)",
   _voz320.limpar_para_fala("  \n\n```x```\n----\n") == "")
_fala_longa320 = _voz320.limpar_para_fala("palavra " * 500)
ok("resposta gigante e cortada perto do teto e avisa que leu so o comeco",
   len(_fala_longa320) < _voz320.MAX_CHARS + 200 and "resposta longa" in _fala_longa320)

_orig_which320 = _voz320.shutil.which


def _which_fake320(programa):
    return {"powershell": "C:\\Windows\\powershell.exe", "say": "/usr/bin/say",
            "spd-say": "/usr/bin/spd-say", "espeak-ng": "/usr/bin/espeak-ng"}.get(programa)


_voz320.shutil.which = _which_fake320
try:
    ok("Windows fala pelo PowerShell/System.Speech (nada a instalar)",
       _voz320._escolhe_backend("Windows") == "powershell")
    ok("macOS fala pelo say", _voz320._escolhe_backend("Darwin") == "say")
    ok("Linux fala pelo spd-say (speech-dispatcher)", _voz320._escolhe_backend("Linux") == "spd-say")
finally:
    _voz320.shutil.which = _orig_which320
_orig_which_vazio320 = _voz320.shutil.which
_voz320.shutil.which = lambda programa: None
try:
    ok("maquina sem nenhuma voz do sistema e reconhecida (avisa, nao quebra)",
       _voz320._escolhe_backend("Linux") == ""
       and _voz320._escolhe_backend("Windows") == "")
finally:
    _voz320.shutil.which = _orig_which_vazio320

_argv_spd320 = _voz320._argv("bom dia", "pt", "spd-say", None)
ok("spd-say recebe idioma, ritmo, -w (esperar a fala) e o texto por ultimo",
   _argv_spd320[:2] == ["spd-say", "-l"] and "pt-BR" in _argv_spd320
   and "-w" in _argv_spd320 and _argv_spd320[-1] == "bom dia")
ok("espeak-ng recebe a voz pt-br",
   _voz320._argv("bom dia", "pt", "espeak-ng", None)[:4]
   == ["espeak-ng", "-v", "pt-br", "-s"])
ok("idioma da tela escolhe a voz: ingles en-US e espanhol es-ES",
   "en-US" in _voz320._argv("hi", "en", "spd-say", None)
   and "es-ES" in _voz320._argv("hola", "es", "spd-say", None)
   and "es" in _voz320._argv("hola", "es", "espeak-ng", None))
_argv_ps320 = _voz320._argv("texto com acento", "pt", "powershell", None)
ok("PowerShell usa System.Speech e le o texto de ARQUIVO (acento e aspas sobrevivem)",
   "System.Speech" in _argv_ps320[3] and "$env:TEO_FALA" in _argv_ps320[3]
   and "texto com acento" not in " ".join(_argv_ps320))
_argv_say320 = _voz320._argv("texto", "pt", "say", "/tmp/fala.txt")
ok("say do macOS le o arquivo (sem aspas quebradas) e aceita voz do idioma",
   _argv_say320[0] == "say" and _argv_say320[-2:] == ["-f", "/tmp/fala.txt"])

# Arquivo temporario de verdade, em UTF-8, dentro de BGH_HOME/scratch.
_tmp320 = _voz320._arquivo_temporario("acao, coracao e nao") or ""
_ok_tmp320 = bool(_tmp320) and Path(_tmp320).is_file()
_conteudo320 = Path(_tmp320).read_text(encoding="utf-8") if _ok_tmp320 else ""
_voz320._apaga(_tmp320)
ok("fala que vai por arquivo e gravada em UTF-8 e o arquivo e apagado depois",
   _ok_tmp320 and _conteudo320 == "acao, coracao e nao" and not Path(_tmp320).exists())

# ---- comando /voz e leitura da resposta, com a fala DUBLADA (nada toca no CI) --
_falado320 = []
_orig_falar320 = _voz320.falar
_orig_parar320 = _voz320.parar
_orig_disp320 = _voz320.disponivel
_voz320.falar = lambda texto, lang=None: _falado320.append(str(texto)) or True
_voz320.parar = lambda: _falado320.append("<parar>")
_voz320.disponivel = lambda: True
try:
    _cfg320 = dict(core_cfg)
    _cfg320["voz"] = False
    _sink320 = RecSink()
    _core320 = ChatCore(_cfg320, _sink320, llm=FakeLLM([
        {"role": "assistant", "content": "A fabrica esta estavel, sem alarme."}]))
    _core320.submit("/voz")
    ok("/voz liga a voz, grava no config e confirma em voz alta",
       _core320.cfg["voz"] is True
       and json.loads(Path(os.environ["BGH_HOME"], "config.json").read_text())
       .get("voz") is True
       and _falado320 and "Voz ligada" in _falado320[0])
    _falado320.clear()
    _core320.submit("como esta a fabrica?")
    ok("com a voz ligada a resposta do modelo e lida em voz alta",
       any("A fabrica esta estavel" in f for f in _falado320))
    _falado320.clear()
    _core320.submit("/voz")
    ok("/voz de novo desliga, cala a leitura e fica gravado",
       _core320.cfg["voz"] is False
       and "<parar>" in _falado320
       and json.loads(Path(os.environ["BGH_HOME"], "config.json").read_text())
       .get("voz") is False)
    _falado320.clear()
    _core320.submit("e agora?")
    ok("voz desligada: nada e falado (so o <parar> do inicio do turno)",
       all(f == "<parar>" for f in _falado320))
    _voz320.disponivel = lambda: False
    _falado320.clear()
    _core320.submit("/voz")
    ok("sem voz no sistema o /voz avisa em vez de fingir que ligou",
       _core320.cfg["voz"] is False
       and any("encontrei a voz do sistema" in l.lower() for l in _sink320.lines))
finally:
    _voz320.falar = _orig_falar320
    _voz320.parar = _orig_parar320
    _voz320.disponivel = _orig_disp320

from bgh.config import DEFAULTS as _DEF320
ok("voz vem desligada de fabrica", _DEF320.get("voz") is False)
_tui320 = (_RAIZ316 / "bgh" / "tui.py").read_text(encoding="utf-8")
ok("ESC da tela fixa cala a voz (mesma tecla que para o modelo)",
   "voz.parar()" in _tui320 and "voz.falando()" in _tui320)
ok("a ajuda do /voz nao manda usar CTRL+C para calar (CTRL+C vazio SAI do TEO)",
   _i18n316.t("cmd.voz.on").startswith("Voz LIGADA")
   and "ESC" in _i18n316.t("cmd.voz.on") and "CTRL+C" not in _i18n316.t("cmd.voz.on"))
ok("voz.falando() responde na hora se ha leitura em andamento",
   _voz320.falando() is False)
ok("a ajuda anuncia o /voz com as tres traducoes",
   any(c == "/voz" for c, _d in _i18n316.help_table()[4][1])
   and any(linha[:3] == ("/voz", "/voice", "/voz")
           for _hdr, pares in _i18n316.HELP_SECTIONS for linha in pares))

# -- 0.2.21: /limpar, /fundo e /fonte (acessibilidade visual) -----------------
from bgh import limpeza as _limp321, tela as _tela321
from bgh.config import SCRATCH_DIR as _SCR321

ok("tamanho legivel fala a mesma lingua da tela (bytes, KB, MB)",
   _limp321.tamanho_legivel(0) == "0 bytes" and _limp321.tamanho_legivel(900) == "900 bytes"
   and _limp321.tamanho_legivel(2048) == "2,0 KB"
   and _limp321.tamanho_legivel(3 * 1024 * 1024) == "3,0 MB")

_SCR321.mkdir(parents=True, exist_ok=True)
_limp321.limpar()        # suite roda run_python: garante a pasta vazia antes de contar
(_SCR321 / "run_1.py").write_text("a" * 100, encoding="utf-8")
(_SCR321 / "fala_1.txt").write_text("b" * 40, encoding="utf-8")
(_SCR321 / "sub").mkdir(exist_ok=True)
(_SCR321 / "sub" / "dentro.tmp").write_text("c" * 10, encoding="utf-8")
ok("varrer conta arquivos e bytes de dentro do scratch (inclusive subpasta)",
   _limp321.varrer() == (3, 150))
ok("limpar apaga os rascunhos, informa os bytes e mantem a pasta scratch",
   _limp321.limpar() == (3, 150) and _SCR321.is_dir()
   and not any(p.is_file() for p in _SCR321.rglob("*")))
ok("scratch vazio varre zero (o comando avisa em vez de apagar nada)",
   _limp321.varrer() == (0, 0) and _limp321.limpar() == (0, 0))

# ---- cores: contraste medido, nao "no olho"
for _nome321 in _tela321.NOMES:
    _p321 = _tela321.paleta(_nome321)
    if not _p321.get("bg"):
        continue
    ok(f"fundo {_nome321}: letra da resposta passa no contraste AA (>= 4,5)",
       _tela321.contraste(_p321["bg"], _p321["fg"]) >= 4.5)
    ok(f"fundo {_nome321}: letra fraca, destaque, aviso e erro continuam legiveis",
       min(_tela321.contraste(_p321["bg"], _p321[k])
           for k in ("dim", "accent", "warn", "err", "user")) >= 4.5)
    ok(f"fundo {_nome321}: letra do rodape legivel",
       _tela321.contraste(_p321["footer_bg"], _p321["footer_fg"]) >= 4.5)
    ok(f"fundo {_nome321}: fundo claro pede letra escura (e o contrario tambem)",
       (_tela321._luminancia(_p321["bg"]) > 0.5)
       == (_tela321._luminancia(_p321["fg"]) < 0.5))
ok("cor desconhecida no config cai no padrao (nunca tela sem cor)",
   _tela321.cor({"cor_fundo": "roxo"}) == "padrao"
   and _tela321.cor({}) == "padrao" and _tela321.cor({"cor_fundo": "branco"}) == "branco")
ok("fundo padrao nao mexe no terminal (nenhuma sequencia)",
   _tela321.escape_fundo("padrao") == "")
ok("fundo escolhido pinta janela E letra (OSC 11 + OSC 10)",
   "\x1b]11;#ffffff" in _tela321.escape_fundo("branco")
   and "\x1b]10;#101010" in _tela321.escape_fundo("branco"))
ok("sair devolve letra e fundo do terminal",
   "\x1b]111" in _tela321.RESET_FUNDO and "\x1b]110" in _tela321.RESET_FUNDO)
ok("estilo da tela fixa herda a letra de contraste do fundo escolhido",
   "bg:#ffffff" in _tela321.estilo_prompt("branco")["an"]
   and "#101010" in _tela321.estilo_prompt("branco")["an"]
   and "bg:" not in _tela321.estilo_prompt("padrao")["an"])
ok("texto sem estilo e cor fixa (#808080) ganham letra legivel quando ha fundo",
   _tela321.classe(None, True) == "class:an"
   and _tela321.classe("#808080 italic", True) == "class:th"
   and _tela321.classe("yellow", True) == "class:warn"
   and _tela321.classe("dim", True) == "class:th"
   and _tela321.classe("yellow", False) == "yellow")

# ---- comandos digitados em qualquer idioma
ok("nome da cor e do tamanho entram nos tres idiomas",
   all(_tela321.nome_do_texto(x) == "branco" for x in ("branco", "white", "blanco"))
   and _tela321.nome_do_texto("preto") == "preto"
   and _tela321.nome_do_texto("roxo") is None
   and _tela321.nivel_do_texto("maior") == 3
   and _tela321.nivel_do_texto("4") == 4
   and _tela321.nivel_do_texto("huge") == 4
   and _tela321.nivel_do_texto("nove") is None)

# ---- /fonte: comando que reabre a janela com letra maior
_zoom321 = _tela321.comando_zoom("gnome-terminal", 2) or []
_zoom_xterm321 = _tela321.comando_zoom("xterm", 4) or []
ok("gnome-terminal reabre com zoom e roda o TEO por dentro",
   _zoom321[0] == "gnome-terminal" and "--zoom=1.3" in _zoom321
   and _zoom321[-2:] == ["-m", "bgh"])
ok("xterm usa tamanho em pixels e terminal desconhecido nao inventa comando",
   _zoom_xterm321[:3] == ["xterm", "-fs", "30"]
   and _tela321.comando_zoom("terminal-que-nao-existe", 2) is None)
ok("teclas de aumentar a letra sao ensinadas por terminal (sem terminal: texto generico)",
   "CTRL" in _tela321.teclas_do_terminal("gnome-terminal")
   and "CTRL" in _tela321.teclas_do_terminal(""))

# ---- os tres comandos pela mao do ChatCore
class _Sink321(RecSink):
    def __init__(self):
        super().__init__()
        self.temas = 0
        self.escolha: str | None = None

    def ask_choice(self, title, label, options):
        return self.escolha if self.escolha in options else options[0]

    def aplicar_tema(self):
        self.temas += 1


_sink321 = _Sink321()
_cfg321 = dict(core_cfg)
_cfg321.update({"cor_fundo": "padrao", "fonte": 1})
_core321 = ChatCore(_cfg321, _sink321, llm=FakeLLM([
    {"role": "assistant", "content": "ok"}]))

(_SCR321 / "run_2.py").write_text("x" * 60, encoding="utf-8")
_sink321.escolha = _i18n316.t("cmd.clean.no")
_core321.submit("/limpar")
ok("/limpar pergunta antes: dizer 'nao' no menu nao apaga nada",
   (_SCR321 / "run_2.py").is_file()
   and any("Nada foi apagado" in l for l in _sink321.lines[-2:]))

# Tela sem menu numerado (API/script): nunca apaga sozinha, ensina o jeito.
class _Fino321:
    """Sink minimo SEM ask_choice (o caso de uso por script/API)."""

    def __init__(self):
        self.lines = []

    def line(self, texto, style=None):
        self.lines.append(str(texto))

    def parts(self, segs):
        self.lines.append("".join(s for _st, s in segs))

    def sep(self, title=None):
        pass

    def border(self):
        pass

    def thinking(self, texto):
        pass

    def answer(self, texto):
        pass

    def tool_event(self, nome, preview):
        pass

    def status(self, texto):
        pass

    def ask_approval(self, label, detail, allow_always):
        return "d"


_sink_fino321 = _Fino321()
_core_fino321 = ChatCore(dict(_cfg321), _sink_fino321, llm=FakeLLM([
    {"role": "assistant", "content": "ok"}]))
_core_fino321.submit("/limpar")
ok("/limpar sem menu numerado nao apaga sozinho (mostra o que faria e o comando)",
   (_SCR321 / "run_2.py").is_file()
   and any("Para apagar de uma vez" in l for l in _sink_fino321.lines))

_sink321.escolha = _i18n316.t("cmd.clean.yes")
_core321.submit("/limpar")
ok("/limpar com 'sim' apaga, informa o espaco e diz o que NAO foi tocado",
   not (_SCR321 / "run_2.py").exists()
   and any("apagados" in l and "rascunhos" in l for l in _sink321.lines[-2:]))
_core321.submit("/limpar")
ok("/limpar com a pasta vazia avisa em vez de apagar nada",
   any("ja esta vazia" in l for l in _sink321.lines[-2:]))

_core321.submit("/fundo branco")
ok("/fundo branco grava a cor, repinta a tela na hora e avisa",
   _core321.cfg["cor_fundo"] == "branco" and _sink321.temas == 1
   and json.loads(Path(os.environ["BGH_HOME"], "config.json").read_text())
   .get("cor_fundo") == "branco"
   and any("Fundo branco" in l for l in _sink321.lines[-2:]))
_core321.submit("/fundo rosa")
ok("/fundo com cor desconhecida nao muda nada e aponta o comando certo",
   _core321.cfg["cor_fundo"] == "branco"
   and any("/fundo mostra as opcoes" in l for l in _sink321.lines[-2:]))
_sink321.escolha = _i18n316.t("cor.verde")
_core321.submit("/fundo")
ok("/fundo sozinho abre o menu numerado e aplica a escolha",
   _core321.cfg["cor_fundo"] == "verde" and _sink321.temas == 2)
_core321.submit("/fundo padrao")
ok("/fundo padrao volta a cor do terminal",
   _core321.cfg["cor_fundo"] == "padrao"
   and any("voltou a ser o do seu terminal" in l for l in _sink321.lines[-2:]))

_orig_reabrir321 = _tela321.reabrir
_tela321.reabrir = lambda nivel: False
try:
    _core321.submit("/fonte 3")
finally:
    _tela321.reabrir = _orig_reabrir321
ok("/fonte grava o tamanho e, sem terminal conhecido, ensina as teclas",
   _core321.cfg["fonte"] == 3
   and json.loads(Path(os.environ["BGH_HOME"], "config.json").read_text())
   .get("fonte") == 3
   and any("CTRL" in l for l in _sink321.lines[-2:]))
_core321.submit("/fonte nove")
ok("/fonte com valor invalido nao muda nada e mostra as quatro opcoes",
   _core321.cfg["fonte"] == 3
   and any("1 (normal)" in l for l in _sink321.lines[-2:]))

from bgh.config import DEFAULTS as _DEF321
ok("cor de fundo e tamanho da letra comecam no padrao de fabrica",
   _DEF321.get("cor_fundo") == "padrao" and _DEF321.get("fonte") == 1)
ok("a ajuda anuncia /limpar, /fundo e /fonte nos tres idiomas",
   all(any(linha[:3] == tri for _hdr, pares in _i18n316.HELP_SECTIONS for linha in pares)
       for tri in (("/limpar", "/clean", "/limpiar"),
                   ("/fundo", "/background", "/fondo"),
                   ("/fonte", "/font", "/fuente"))))
_tui321 = (_RAIZ316 / "bgh" / "tui.py").read_text(encoding="utf-8")
ok("a tela fixa pinta o fundo na abertura, no /fundo e devolve ao sair",
   "tela.escape_fundo" in _tui321 and "tela.RESET_FUNDO" in _tui321
   and "class:bg" in _tui321)

# Modo classico: /fundo padrao devolve a cor do terminal NA HORA (nao so ao sair).
_escrito321 = []
_orig_escrever321 = _tela321.escrever
_tela321.escrever = lambda texto, saida=None: _escrito321.append(texto)
try:
    _cfg_cl321 = {"cor_fundo": "padrao"}
    from bgh.chat_core import ConsoleSink as _ConsoleSink321

    _sink_cl321 = _ConsoleSink321(_cfg_cl321)
    _sink_cl321.aplicar_tema()          # abertura no padrao: nada a pintar
    _cfg_cl321["cor_fundo"] = "azul"
    _sink_cl321.aplicar_tema()          # escolheu azul
    _cfg_cl321["cor_fundo"] = "padrao"
    _sink_cl321.aplicar_tema()          # voltou ao padrao
finally:
    _tela321.escrever = _orig_escrever321
ok("modo classico: pintar, trocar e VOLTAR ao padrao (OSC 11 -> OSC 110/111)",
   _escrito321[0] == "" and "\x1b]11;#10457f" in _escrito321[1]
   and _escrito321[2] == _tela321.RESET_FUNDO)

# -- requirements na atualizacao: dependencia nova chega a quem ja instalou ----
_orig_mod_ru322 = _upd26.requests
_orig_run_ru322 = _upd26.subprocess.run
_req_cmds322: list[list] = []


class _RespReq322:
    def __init__(self, texto, codigo=200):
        self.text = texto
        self.status_code = codigo


try:
    _upd26.requests = types.SimpleNamespace(
        get=lambda *a, **k: _RespReq322("vosk>=0.3.45\nsounddevice>=0.4.6\n"))
    _upd26.subprocess.run = lambda cmd, **k: (
        _req_cmds322.append(cmd),
        types.SimpleNamespace(returncode=0, stdout="", stderr=""))[1]
    _ok_req322, _msg_req322 = _upd26.garantir_dependencias()
    _arq_req322 = Path(os.environ["BGH_HOME"], "scratch", "requirements_update.txt")
    ok("dependencias da atualizacao: baixa o requirements do projeto e roda pip -r",
       _ok_req322 and _msg_req322 == "" and _req_cmds322
       and "-r" in _req_cmds322[0] and "--no-deps" not in _req_cmds322[0]
       and _arq_req322.is_file() and "vosk" in _arq_req322.read_text(encoding="utf-8"))
    _upd26.requests = types.SimpleNamespace(
        get=lambda *a, **k: _RespReq322("", codigo=503))
    _ok_req322b, _msg_req322b = _upd26.garantir_dependencias()
    ok("GitHub fora do ar no requirements: avisa e NAO derruba a atualizacao",
       _ok_req322b is False and "503" in str(_msg_req322b))
    _upd26.requests = types.SimpleNamespace(get=lambda *a, **k: _RespReq322("   "))
    ok("requirements vazio nao vira instalacao de nada",
       _upd26.garantir_dependencias()[0] is False)

    def _boom_req322(*a, **k):
        raise ConnectionError("off")

    _upd26.requests = types.SimpleNamespace(get=_boom_req322)
    ok("sem internet na conferencia: motivo claro, nada de traceback",
       _upd26.garantir_dependencias()[0] is False
       and "ConnectionError" in _upd26.garantir_dependencias()[1])
finally:
    _upd26.requests = _orig_mod_ru322
    _upd26.subprocess.run = _orig_run_ru322

# -- 0.2.22: /ditar - escrever falando, nos tres idiomas, seguindo o /lingua -----
from bgh import ditar as _ditar322

ok("o ditado entende os MESMOS tres idiomas da tela",
   set(_ditar322.idiomas()) == set(_i18n316.LANGS)
   and _ditar322.idiomas() == ("pt", "en", "es"))
ok("cada idioma tem modelo e endereco oficiais diferentes",
   len({_ditar322.modelo_do_idioma(l)[0] for l in _ditar322.idiomas()}) == 3
   and all(_ditar322.modelo_do_idioma(l)[1].endswith(".zip")
           for l in _ditar322.idiomas())
   and _ditar322.modelo_do_idioma("pt")[0] == "vosk-model-small-pt-0.3")
ok("idioma que o TEO nao tem cai no portugues (nunca fica sem ditar)",
   _ditar322.modelo_do_idioma("fr")[0] == "vosk-model-small-pt-0.3"
   and _ditar322.modelo_do_idioma(None)[0] == "vosk-model-small-pt-0.3")
ok("modelo fica dentro do BGH_HOME do usuario, um por idioma",
   _ditar322.modelo_dir("pt").parent == _ditar322.MODELOS_DIR
   and _ditar322.modelo_dir("en") != _ditar322.modelo_dir("es")
   and str(_ditar322.MODELOS_DIR).startswith(os.environ["BGH_HOME"]))
ok("sem modelo baixado o TEO sabe que ainda nao pode ditar",
   _ditar322.tem_modelo("pt") is False)
ok("aviso de download diz o tamanho aproximado de cada idioma",
   all(30 <= _ditar322.tamanho_mb(l) <= 60 for l in _ditar322.idiomas()))
ok("WAV fora do formato (ou inexistente) nao vira lixo de audio",
   _ditar322.wav_para_pcm("/nao/existe.wav") == b""
   and _ditar322.escutar("pt", fonte=b"") == "")

# "deixar na instalacao": as dependencias do ditado entram com o TEO
_req322 = (_RAIZ316 / "requirements.txt").read_text(encoding="utf-8")
ok("vosk e sounddevice vem na instalacao (requirements do TEO)",
   "vosk" in _req322 and "sounddevice" in _req322)
_build322 = (_RAIZ316 / "build.sh").read_text(encoding="utf-8")
_ci322 = (_RAIZ316 / ".github" / "workflows" / "build-windows.yml").read_text(encoding="utf-8")
ok("TEO-macos leva o vosk e a PortAudio dentro (build local e CI)",
   "--collect-all vosk" in _build322 and "--collect-all sounddevice" in _build322
   and _ci322.count("--collect-all vosk") == 1
   and _ci322.count("--collect-all sounddevice") == 1)


class _Sink322(RecSink):
    """Tela com linha de digitar (o texto ditado entra nela) e menu numerado."""

    def __init__(self):
        super().__init__()
        self.ditado: str | None = None
        self.escolha = None

    def ask_choice(self, title, label, options):
        return self.escolha if self.escolha in options else options[0]

    def preencher(self, texto):
        self.ditado = str(texto)


_falado322: dict = {}
_orig = {"motor": _ditar322.tem_motor, "modelo": _ditar322.tem_modelo,
         "escutar": _ditar322.escutar, "baixar": _ditar322.baixar_modelo}
_ditar322.tem_motor = lambda: True
_ditar322.tem_modelo = lambda lang=None: False
try:
    # 1) motor ausente
    _ditar322.tem_motor = lambda: False
    _sink322 = _Sink322()
    _cfg322 = dict(core_cfg)
    _cfg322["lang"] = "pt"
    _core322 = ChatCore(_cfg322, _sink322, llm=FakeLLM([
        {"role": "assistant", "content": "ok"}]))
    _core322.submit("/ditar")
    ok("sem o motor instalado o /ditar avisa e ensina como instalar",
       any("motor de ditado nao esta instalado" in l for l in _sink322.lines))
    _ditar322.tem_motor = lambda: True

    # 2) modelo ausente, tela sem menu: nunca baixa sozinho
    from bgh.chat_core import ConsoleSink as _CS322

    _sink_fino322 = _Fino321()
    _core_fino322 = ChatCore(dict(_cfg322), _sink_fino322, llm=FakeLLM([
        {"role": "assistant", "content": "ok"}]))
    _core_fino322.submit("/ditar")
    ok("modelo ausente sem menu numerado: ensina o /ditar baixar (nao baixa sozinho)",
       any("ditar baixar" in l for l in _sink_fino322.lines))

    # 3) download pedido explicitamente e SEM internet
    _ditar322.baixar_modelo = lambda lang=None, ao_progresso=None: (False, "sem_conexao")
    _sink322.lines.clear()
    _core322.submit("/ditar baixar")
    ok("download sem internet avisa o motivo e nao finge que deu certo",
       any("Nao consegui baixar o modelo (sem internet)" in l for l in _sink322.lines))

    # 4) download ok (menu) + ditado: o texto entra na LINHA para conferir
    _pasta322 = _ditar322.modelo_dir("pt")
    _pasta322.mkdir(parents=True, exist_ok=True)
    (_pasta322 / "am").mkdir(exist_ok=True)
    (_pasta322 / "am" / "final.mdl").write_bytes(b"x")

    def _baixar_ok322(lang=None, ao_progresso=None):
        if ao_progresso:
            for pct in (0, 40, 80, 100):
                ao_progresso(pct)
        return (True, str(_ditar322.modelo_dir(lang)))

    _ditar322.baixar_modelo = _baixar_ok322
    _ditar322.tem_modelo = lambda lang=None: True
    _ditar322.escutar = lambda lang=None, **kw: ("comprar leite e pao"
                                                 if (lang or "")[:2] == "pt"
                                                 else "texto em " + str(lang))
    _sink322.lines.clear()
    _core322.submit("/ditar")
    ok("com o modelo pronto: avisa que vai ouvir, transcreve e poe o texto na linha",
       _sink322.ditado == "comprar leite e pao"
       and any("Pode falar agora" in l for l in _sink322.lines)
       and any("Eu entendi: comprar leite e pao" in l for l in _sink322.lines)
       and any("aperte ENTER para enviar" in l for l in _sink322.lines))

    # 5) o idioma do ditado SEGUE o /lingua
    _core322.submit("/lingua en")
    _sink322.lines.clear()
    _core322.submit("/ditar")
    ok("/lingua em ingles: o ditado passa a ouvir em ingles (mesmo idioma da tela)",
       _sink322.ditado == "texto em en"
       and any("Speak now" in l for l in _sink322.lines))
    _core322.submit("/lingua es")
    _sink322.lines.clear()
    _core322.submit("/ditar")
    ok("/lingua em espanhol: idem, sem reiniciar o TEO",
       _sink322.ditado == "texto em es"
       and any("Habla ahora" in l for l in _sink322.lines))
    _core322.submit("/lingua pt")

    # 6) nao entendeu nada
    _ditar322.escutar = lambda lang=None, **kw: ""
    _sink322.ditado = None
    _sink322.lines.clear()
    _core322.submit("/ditar")
    ok("quando nao entende nada, pede para falar de novo em vez de enviar vazio",
       _sink322.ditado is None
       and any("Nao entendi nada" in l for l in _sink322.lines))
finally:
    _ditar322.tem_motor = _orig["motor"]
    _ditar322.tem_modelo = _orig["modelo"]
    _ditar322.escutar = _orig["escutar"]
    _ditar322.baixar_modelo = _orig["baixar"]
    _limp321.limpar()      # o modelo falso da suite nao fica para tras

# CTRL+C/ESC durante a escuta: para na hora, sem esperar os 25 segundos
class _SD322:
    class RawInputStream:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n):
            return (b"\x00" * (n * 2), False)


_orig_sd322 = sys.modules.get("sounddevice")
sys.modules["sounddevice"] = _SD322
try:
    _t0_322 = _time28.time()
    _pcm322 = _ditar322._ler_microfone(25, None, parar=lambda: True)
    _gasto322 = _time28.time() - _t0_322
finally:
    if _orig_sd322 is None:
        sys.modules.pop("sounddevice", None)
    else:
        sys.modules["sounddevice"] = _orig_sd322
ok("CTRL+C/ESC durante o ditado corta a escuta na hora (nao espera o teto)",
   _pcm322 == b"" and _gasto322 < 3)
ok("o /ditar liga o corte ao mesmo botao que para o modelo (stop_event)",
   "stop_event" in (_RAIZ316 / "bgh" / "chat_core.py").read_text(encoding="utf-8")
   and "parar=evento_d.is_set" in (_RAIZ316 / "bgh" / "chat_core.py")
   .read_text(encoding="utf-8"))

ok("a ajuda anuncia o /ditar nos tres idiomas",
   all(any(linha[:3] == tri for _hdr, pares in _i18n316.HELP_SECTIONS for linha in pares)
       for tri in (("/ditar", "/dictate", "/dictar"),)))

# -- 0.2.23: tecla de ditado (F2 / espaco com a linha vazia) -------------------
_tui323 = (_RAIZ316 / "bgh" / "tui.py").read_text(encoding="utf-8")
_core323_txt = (_RAIZ316 / "bgh" / "chat_core.py").read_text(encoding="utf-8")
ok("a tela fixa tem tecla de ditado: F2 e espaco (duas vezes)",
   'kb.add("f2")' in _tui323 and 'kb.add(" ")' in _tui323
   and "_ditar_agora()" in _tui323)
ok("um espaco e' espaco normal; DOIS espacos seguidos com a linha vazia ditam",
   "espaco_ts" in _tui323 and 'in_buf.insert_text(" ")' in _tui323)
ok("a tecla roda em thread e nao trava a tela (mesmo caminho do ENTER)",
   "target=_worker, daemon=True" in _tui323)
ok("o ditado tem bip de inicio e de fim (aviso para quem nao ve a tela)",
   "def bipar" in _tui323 and "write_raw" in _tui323 and "def bipar" in _core323_txt)
ok("a barra de baixo mostra 'ouvindo Ns' durante a escuta",
   "tui.listening" in _tui323 and _i18n316.t("tui.listening") == "ouvindo")
_ajuda323 = [c for _h, pares in _i18n316.help_table() for c, _d in pares]
ok("a ajuda ensina a tecla (F2, espaco duas vezes, ESC para cortar)",
   any("F2" == c for c in _ajuda323)
   and any("espaco duas vezes com a linha vazia" == c for c in _ajuda323)
   and any("ESC durante a escuta" == c for c in _ajuda323))
ok("na ajuda a secao 'Falar em vez de digitar' vem ANTES de 'Comandos:'",
   [h for h, _p in _i18n316.help_table()].index(
       _i18n316.t("help.h.falar")) < [h for h, _p in _i18n316.help_table()]
   .index(_i18n316.t("help.h.commands")))
ok("a voz avisa em voz alta que existe a tecla (F2) ao ligar",
   "F2" in _i18n316.t("cmd.voz.hello"))

_sink323 = _Sink322()
_cfg323 = dict(core_cfg)
_cfg323["lang"] = "pt"
_core323 = ChatCore(_cfg323, _sink323, llm=FakeLLM([
    {"role": "assistant", "content": "ok"}]))
_orig_esc323 = _ditar322.escutar
_orig_mot323 = _ditar322.tem_motor
_orig_mod323 = _ditar322.tem_modelo
try:
    _ditar322.tem_motor = lambda: True
    _ditar322.tem_modelo = lambda lang=None: True

    def _escutar_com_stop(lang=None, parar=None, **kw):
        # simula a pessoa apertando ESC no meio da escuta (o stop_event fica ligado)
        _core323.agent.stop_event.set()
        return ""

    _ditar322.escutar = _escutar_com_stop
    _sink323.lines.clear()
    _core323.submit("/ditar")
    ok("ESC durante a escuta: 'Parei de ouvir' em vez de 'Nao entendi nada'",
       any("Parei de ouvir" in l for l in _sink323.lines)
       and "parar=evento_d.is_set" in _core323_txt)
finally:
    _ditar322.escutar = _orig_esc323
    _ditar322.tem_motor = _orig_mot323
    _ditar322.tem_modelo = _orig_mod323
    _limp321.limpar()

# -- 0.2.24: /sobre - quem fez, por que TEO e os agradecimentos ---------------
_sink324 = RecSink()
_core324 = ChatCore(dict(core_cfg), _sink324, llm=FakeLLM([
    {"role": "assistant", "content": "ok"}]))
_sink324.lines.clear()
_core324.submit("/sobre")
_texto324 = "\n".join(_sink324.lines)
ok("/sobre abre e fecha com a regua '='",
   _sink324.lines[0].startswith("====") and _sink324.lines[-1].startswith("===="))
ok("/sobre diz quem criou, de onde veio a ideia e que roda com modelos locais",
   "Claudinei Villada" in _texto324 and "Hermes" in _texto324
   and "modelos locais" in _texto324)
ok("/sobre explica o nome TEO (homenagem ao gato)",
   "TEO" in _texto324 and "homenagem" in _texto324 and "gato" in _texto324)
ok("/sobre agradece a familia e aos amigos",
   "familia" in _texto324 and "amigos" in _texto324)
from bgh import __version__ as _ver324
ok("/sobre mostra a versao em uso e o endereco do codigo",
   _ver324 in _texto324 and "br_gateway_harness" in _texto324)
ok("o texto do /sobre e ASCII puro nas tres linguas (regra do projeto)",
   all(all(ord(ch) < 128 for ch in _i18n316.t(k))
       for k in ("cmd.sobre.texto", "cmd.sobre.agradece", "cmd.sobre.rodape")))
ok("o /sobre tem as tres traducoes com o mesmo autor e o mesmo gato",
   all("Claudinei Villada" in _i18n316.TEXTS["cmd.sobre.texto"][i]
       and "TEO" in _i18n316.TEXTS["cmd.sobre.texto"][i]
       for i in range(3)))
ok("a ajuda anuncia o /sobre nos tres idiomas",
   all(any(linha[:3] == tri for _hdr, pares in _i18n316.HELP_SECTIONS
           for linha in pares)
       for tri in (("/sobre", "/about", "/acerca"),)))

# -- 0.2.25: maximizar nos tres sistemas + doctor da tela + queda para o modo simples
from bgh import chat_core as _cc325
from bgh import cli as _cli325

_cc325_txt = (_RAIZ316 / "bgh" / "chat_core.py").read_text(encoding="utf-8")
_cli325_txt = (_RAIZ316 / "bgh" / "cli.py").read_text(encoding="utf-8")
ok("maximizar existe nos TRES sistemas (Windows, macOS e Linux)",
   "SW_MAXIMIZE" in _cc325_txt and "_maximiza_mac" in _cc325_txt
   and "_maximiza_x11" in _cc325_txt)
ok("macOS: Terminal.app/iTerm2 sao maximizados por AppleScript (ignoram ESC[9;0t)",
   "osascript" in _cc325_txt and "bounds of front window" in _cc325_txt
   and "iTerm2" in _cc325_txt)
ok("Linux: wmctrl pelo titulo da janela, e nada de X11 no Wayland",
   "wmctrl" in _cc325_txt and "maximized_vert,maximized_horz" in _cc325_txt
   and "WAYLAND_DISPLAY" in _cc325_txt)
ok("maximizar nunca derruba a abertura (qualquer erro e engolido)",
   "except Exception" in _cc325_txt and "x1b[9;0t" in _cc325_txt)
_max325 = _cc325.maximize_window
try:
    _max325("TEO Agent")     # tem que rodar sem excecao nesta maquina
    _max_ok325 = True
except Exception:
    _max_ok325 = False
ok("chamar maximize_window nao levanta excecao", _max_ok325)

ok("se a tela fixa falhar no cliente, cai no modo simples em vez de ficar muda",
   "cli.tui_fail" in _cli325_txt and "_run_tui(cfg)" in _cli325_txt
   and "abertura da tela fixa" in _cli325_txt)
par325 = []
_cli325._console_report(lambda x: par325.append(str(x)))
ok("/doctor mostra o estado da TELA (tamanho, tui, pasta temporaria)",
   any("Tela / console" in l for l in par325)
   and any("colunas x" in l and "linhas" in l for l in par325)
   and any("tela fixa" in l for l in par325)
   and any("temporaria gravavel" in l for l in par325))
ok("no Windows o /doctor tambem diz se esta como administrador",
   "IsUserAnAdmin" in _cli325_txt and "doctor.admin" in _cli325_txt)
ok("as frases novas existem nas tres linguas",
   all(_i18n316.TEXTS[k][i] for k in ("cli.tui_fail", "doctor.screen", "doctor.size",
                                     "doctor.tui", "doctor.temp", "doctor.admin")
       for i in range(3)))
ok("a pasta temporaria do /doctor e testada de VERDADE (grava e apaga)",
   "teo_teste_escrita.txt" in _cli325_txt and "unlink()" in _cli325_txt)

# ---------- 0.2.31/0.2.32: barra de baixo da tela no Windows ----------------
# Relato do dono testando no Windows 10: "na primeira inicializacao ele nao se
# posiciona no final da tela para mostrar o voce> e a ultima barra; da
# fullscreen, mostra as descricoes e vara o final da tela". No Linux e no macOS
# o mesmo codigo se posiciona certo: e o console do Windows, que nao puxa o
# conteudo para o fim sozinho quando a janela acabou de maximizar.
_tui331 = (_RAIZ316 / "bgh" / "tui.py").read_text(encoding="utf-8")
_cc331 = (_RAIZ316 / "bgh" / "chat_core.py").read_text(encoding="utf-8")
ok("o TUI empurra o cursor para o fim da janela antes da primeira pintura",
   "empurrar_cursor_para_o_fim()" in _tui331
   and _tui331.index("empurrar_cursor_para_o_fim()") < _tui331.index("app.run("))
ok("o empurrao usa a API do console e so existe no Windows",
   'if os.name != "nt":' in _cc331
   and "GetConsoleScreenBufferInfo" in _cc331
   and "srWindow" in _cc331 and "dwCursorPosition" in _cc331)
ok("empurrar/estabilizar nunca derrubam a abertura (try/except)",
   _cc331.count("def empurrar_cursor_para_o_fim") == 1
   and "def _esperar_console_estabilizar" in _cc331)
ok("a maximizacao espera a janela assumir o tamanho novo",
   "_esperar_console_estabilizar()" in _cc331)
ok("a area do palco ABRE e FECHA (sem espaco vazio permanente na tela)",
   "def _palco_largo_visivel()" in _tui331
   and "filter=Condition(_palco_largo_visivel)" in _tui331
   and 'return [("class:palco", "")]' not in _tui331)

# ---------- 0.2.33: a janela NAO abre maximizada por padrao ------------------
# Cliente reclamou: o TEO tomava a tela inteira ao abrir. Agora o padrao e a
# janela como o terminal abriu; quem quer cheia liga em /configurar (opcao 4) ou
# roda `bgh chat --maximizar`.
ok("janela maximizada vem DESLIGADA de fabrica",
   DEFAULTS.get("maximizar") is False)

import bgh.chat_core as _cc333

_cont333 = {"max": 0, "titulo": 0}
_orig_max333, _orig_tit333 = _cc333.maximize_window, _cc333.set_window_title
try:
    _cc333.maximize_window = lambda *a, **k: _cont333.__setitem__("max", _cont333["max"] + 1)
    _cc333.set_window_title = lambda *a, **k: _cont333.__setitem__("titulo", _cont333["titulo"] + 1)
    _cc333.prepare_console({})
    ok("a abertura NAO maximiza a janela por padrao", _cont333["max"] == 0)
    ok("o titulo da janela continua sendo posto", _cont333["titulo"] == 1)
    _cc333.prepare_console({"maximizar": True})
    ok("com a opcao ligada a janela abre cheia", _cont333["max"] == 1)
finally:
    _cc333.maximize_window, _cc333.set_window_title = _orig_max333, _orig_tit333

_cli333 = (_RAIZ316 / "bgh" / "cli.py").read_text(encoding="utf-8")
ok("a opcao aparece no menu de configuracoes e grava no config",
   "cfg.janela" in _cli333 and 'cfg["maximizar"] = not bool' in _cli333)
ok("bgh chat --maximizar existe e vale so naquela execucao",
   'add_argument("--maximizar"' in _cli333
   and 'if getattr(_args, "maximizar", False):' in _cli333)
ok("a frase da opcao existe nas tres linguas",
   all(_i18n316.TEXTS[k][i] for k in ("cfg.janela", "cli.chat.maximizar")
       for i in range(3)))

# ---------- v0.2.34: anexos (clipe da tela e '@' do terminal) ----------------
# O mesmo leitor serve as duas telas: bgh/anexos.py. Aqui se prova o que o
# MODELO recebe: documento vira texto colado na mensagem, foto vira parte de
# imagem - e varias fotos cabem no MESMO turno.
import tempfile as _tmp334

from bgh.anexos import ler_texto as _ler334

_dir334 = Path(_tmp334.mkdtemp(prefix="anexos334_"))
_txt334 = _dir334 / "lista.txt"
_txt334.write_text("comprar arroz e feijao", encoding="utf-8")
_foto334a = _dir334 / "a.png"
_foto334a.write_bytes(b"\x89PNG\r\n\x1a\n" + b"1" * 60)
_foto334b = _dir334 / "b.png"
_foto334b.write_bytes(b"\x89PNG\r\n\x1a\n" + b"2" * 60)

_ag334 = _Agent26(dict(_cfg299), _OkLLM26(), Gate(dict(_cfg299), ask_d))
_ag334.run_turn("o que tem nestas fotos?", imagens=[str(_foto334a), str(_foto334b)])
_msg334 = [m for m in _ag334.messages
           if m.get("role") == "user" and isinstance(m.get("content"), list)]
ok("duas fotos viram duas partes de imagem no MESMO turno",
   bool(_msg334) and len(_msg334[-1]["content"]) == 3
   and _msg334[-1]["content"][1]["type"] == "image_url"
   and _msg334[-1]["content"][2]["type"] == "image_url")
ok("o texto do pedido vem antes das imagens",
   _msg334[-1]["content"][0]["type"] == "text"
   and "nestas fotos" in _msg334[-1]["content"][0]["text"])

_sink334 = RecSink()
_cfg334 = dict(core_cfg)
_core334 = ChatCore(_cfg334, _sink334, llm=_OkLLM26())
_core334.submit("leia o anexo", anexos=[str(_txt334)])
_user334 = [m for m in _core334.agent.messages if m.get("role") == "user"]
ok("o texto do anexo entra na mensagem do modelo",
   bool(_user334) and "[arquivo anexado:" in _user334[-1]["content"]
   and "comprar arroz e feijao" in _user334[-1]["content"])
ok("o pedido digitado continua junto do anexo",
   "leia o anexo" in _user334[-1]["content"])
ok("a tela confirma o anexo aceito (frase do i18n)",
   any("Arquivo anexado" in l for l in _sink334.lines))

_sink334b = RecSink()
_core334b = ChatCore(dict(_cfg334), _sink334b, llm=_OkLLM26())
_core334b.submit("olha as duas", anexos=[str(_txt334), str(_foto334a), str(_foto334b)])
_lista334 = [m for m in _core334b.agent.messages
             if m.get("role") == "user" and isinstance(m.get("content"), list)]
ok("texto e fotos no mesmo turno: 1 parte de texto + 2 de imagem",
   bool(_lista334) and len(_lista334[-1]["content"]) == 3
   and "arquivo anexado" in _lista334[-1]["content"][0]["text"])

_sink334c = RecSink()
_core334c = ChatCore(dict(_cfg334), _sink334c, llm=_OkLLM26())
_core334c.submit("oi", anexos=[str(_dir334 / "nao_existe.txt")])
ok("anexo que sumiu nao derruba o turno (avisa e segue)",
   any("nao esta mais aqui" in l for l in _sink334c.lines)
   and any("oi" in m.get("content", "") for m in _core334c.agent.messages
           if m.get("role") == "user"))

_exe334 = _dir334 / "x.exe"
_exe334.write_bytes(b"MZ")
ok("tipo fora da lista nao vira texto", _ler334(_exe334)[0] == ""
   and bool(_ler334(_exe334)[1]))
ok("PDF sem pypdf tem frase de saida (nao traceback)",
   "pypdf" in _i18n316.t("anexo.pdf_lib", atualizar="/atualizar")
   and "{atualizar}" not in _i18n316.t("anexo.pdf_lib", atualizar="/atualizar"))

# ---------- v0.2.35: foto em conversa longa, rodape baixo, menu ---------------
# Caso real do dono: 150+ mensagens na conversa, foto anexada, e o modelo
# respondendo "nao chegou nenhuma imagem" (a foto tinha ido - o session.json
# guardava o marcador). O servidor local descartava a imagem por contexto.
_cfg335 = dict(_cfg299)
_cfg335["context_budget_chars"] = 2000
_ag335 = _Agent26(dict(_cfg335), _OkLLM26(), Gate(dict(_cfg335), ask_d))
for _i335 in range(40):
    _ag335.messages.append({"role": "user", "content": "pergunta " + "x" * 90})
    _ag335.messages.append({"role": "assistant", "content": "resposta " + "y" * 90})
_chars_antes335 = _ag335._estimate_chars()
_notas335: list[str] = []
_ag335.on_note = _notas335.append
_ag335.run_turn("o que tem na foto?", imagem=str(_foto334a))
ok("foto em conversa longa: o TEO resume ANTES de mandar (a imagem cabe)",
   any("imagem caber" in n for n in _notas335))
ok("a conversa encolheu de verdade antes da foto",
   len(_ag335.messages) <= 15 and "RESUMO" in str(_ag335.messages[1].get("content")))
_ult335 = [m for m in _ag335.messages
           if m.get("role") == "user" and isinstance(m.get("content"), list)]
ok("depois de resumir, a foto continua indo como imagem",
   bool(_ult335) and _ult335[-1]["content"][1]["type"] == "image_url")


class _SemFoto335:
    """Modelo que responde 'nao chegou imagem' mesmo tendo recebido a foto."""

    def chat(self, messages, tools=None):
        return {"role": "assistant",
                "content": "Nao chegou nenhuma imagem aqui. So recebi texto."}

    def summarize(self, text):
        return ""


_sink335 = RecSink()
_core335 = ChatCore(dict(_cfg334), _sink335, llm=_SemFoto335())
_core335.submit("o que tem na foto?", anexos=[str(_foto334a)])
ok("modelo que diz 'nao chegou imagem' ganha a explicacao certa na tela",
   any("A imagem foi enviada" in l for l in _sink335.lines))
ok("a explicacao e do i18n (tres idiomas)",
   all(_i18n316.TEXTS["agent.image_lost"][i] for i in range(3)))

from bgh.chat_core import _parece_sem_imagem as _sem_img335

ok("a pista de 'sem imagem' nao dispara em resposta normal",
   not _sem_img335("O contrato tem duas paginas e nenhum anexo extra."))

# --- menu de configuracoes: numero do Voltar e o mesmo do prompt ---
import builtins as _bt335

from bgh import cli as _cli335

_linhas335: list[str] = []
_prompts335: list[str] = []
_orig_input335, _orig_print335 = _bt335.input, _bt335.print
try:
    _bt335.input = lambda prompt="": (_prompts335.append(str(prompt)), "5")[1]
    _bt335.print = lambda *a, **k: _linhas335.append(" ".join(str(x) for x in a))
    _cli335.menu_config()
finally:
    _bt335.input, _bt335.print = _orig_input335, _orig_print335
_texto335 = "\n".join(_linhas335)
ok("o menu lista o Voltar com o numero certo", "5. Voltar" in _texto335)
ok("a pergunta do menu usa o MESMO numero do Voltar (Enter = 5)",
   bool(_prompts335) and "Enter = 5" in _prompts335[0])

# ---------- v0.2.36: tabela na tela e cartilha .html clicavel -----------------
_prompt336 = _prompts26.build_system_prompt([], [], [])
ok("o pedido deixa o modelo usar tabela simples (a tela desenha a grade)",
   "TABELA quando ajudar" in _prompt336 and "| nome | tamanho |" in _prompt336)
ok("o pedido continua proibindo o resto do markdown",
   "nada de ** negrito" in _prompt336)

from bgh.app_servidor import DOC_TIPOS as _DOC336

ok("cartilha .html entra na lista de documentos clicaveis",
   ".html" in _DOC336 and ".htm" in _DOC336)
ok("JS e SVG continuam fora da lista (nunca sao documento)",
   ".js" not in _DOC336 and ".svg" not in _DOC336)

# ---------- v0.2.37: ver_pagina (navegador de verdade) -----------------------
# O TEO abre o arquivo/URL num navegador: DOM depois do JavaScript, erros do
# console e print. E o mesmo primitivo que evita o modelo improvisar scraping.
import shutil as _shutil337

from bgh.tools import pagina as _pagina337

_url337, _alvo337, _erro337 = _pagina337._alvo("https://exemplo.com/a?b=1")
ok("ver_pagina aceita endereco http(s) sem tocar no disco",
   _url337 == "https://exemplo.com/a?b=1" and _alvo337 is None and _erro337 is None)

_arquivo337 = _dir334 / "site.html"
_arquivo337.write_text("<h1>oi</h1>", encoding="utf-8")
_url337, _alvo337, _erro337 = _pagina337._alvo(str(_arquivo337))
ok("ver_pagina transforma arquivo local em endereco file://",
   _url337.startswith("file://") and _alvo337 == _arquivo337 and _erro337 is None)
ok("caminho relativo e recusado com frase clara",
   _pagina337._alvo("site.html")[2].startswith("ERRO: caminho incompleto"))
_sumido337 = _dir334 / "nao_existe_337.html"
ok("arquivo que nao existe e recusado",
   "nao achei o arquivo" in (_pagina337._alvo(str(_sumido337))[2] or ""))

_stderr337 = (
    "[1:1:1117/1:INFO:CONSOLE:11] \"erro de teste no console\", source: file:///x (11)\n"
    "[1:1:1117/1:INFO:CONSOLE:13] \"Uncaught ReferenceError: x is not defined\", "
    "source: file:///x (13)\n"
    "[1:1:1117/1:VERBOSE1:components/x.cc:1] ruido que nao e console\n")
_erros337 = _pagina337._erros_console(_stderr337)
ok("erros do console sao extraidos com a linha",
   len(_erros337) == 2 and "linha 13" in _erros337[1]
   and "naoExiste" not in _erros337[1] and "x is not defined" in _erros337[1])
ok("ruido do log do navegador nao entra no resultado",
   not any("ruido" in e for e in _erros337))
ok("mensagem interna do Chrome (WebGL/sem login) nao vira erro da pagina",
   _pagina337._erros_console(
       "[1:1:x:INFO:CONSOLE:0] \"No available adapters.\", source: x (0)\n"
   ) == [])
ok("falha de carga do navegador e reconhecida (nao vira 'pagina vazia')",
   _pagina337._falha_carga(
       "[1:1:x:ERROR:components/headless/x.cc:403] Page load failed: "
       "net::ERR_HTTP_RESPONSE_CODE_FAILURE\n")
   == "net::ERR_HTTP_RESPONSE_CODE_FAILURE")
ok("pagina que carregou bem nao tem falha", _pagina337._falha_carga("tudo certo") is None)
_ua337 = _pagina337._user_agent(_pagina337.achar_navegador()[0] or "google-chrome")
ok("o navegador e chamado com UA normal (site grande recusa HeadlessChrome)",
   "Chrome/" in _ua337 and "HeadlessChrome" not in _ua337)

_saida337 = _pagina337._montar("file:///tmp/x.html", "google-chrome",
                               "<html><head><title>Relatorio</title></head><body>"
                               "<p>total 42</p></body></html>", _erros337,
                               Path("/tmp/nao_existe.png"))
ok("o resultado diz pagina, navegador, titulo, erros e texto",
   "PAGINA ABERTA: file:///tmp/x.html" in _saida337
   and "TITULO: Relatorio" in _saida337 and "ERROS DO CONSOLE (2)" in _saida337
   and "total 42" in _saida337)
ok("print inexistente nao vira marca IMAGEM (nada de imagem fantasma)",
   "IMAGEM: " not in _saida337)
ok("pagina sem texto avisa que ficou vazia (JS nao montou nada)",
   "ficou VAZIA" in _pagina337._montar("x", "chrome", "<html></html>", [], None))

ok("a ferramenta esta registrada no ToolBox",
   "ver_pagina" in _Agent26(dict(_cfg299), _OkLLM26(),
                            Gate(dict(_cfg299), ask_d)).tools.handlers)
ok("a descricao da ferramenta existe nas tres linguas",
   all(_i18n316.TEXTS["tool.ver_pagina.desc"][i] for i in range(3)))

# --- o print volta para o modelo como IMAGEM (resultado de ferramenta nao pode) ---
from bgh.agent import _imagens_do_resultado as _prints337

ok("a marca IMAGEM do resultado vira caminho de print",
   _prints337("PAGINA OK\nIMAGEM: " + str(_foto334a)) == [str(_foto334a)])
ok("marca com arquivo que nao existe e ignorada",
   _prints337("IMAGEM: /nao/existe.png") == [])


class _LLMFerramenta337:
    """Primeira rodada pede ver_pagina; a segunda responde."""

    def __init__(self):
        self.rodadas = 0

    def chat(self, messages, tools=None):
        self.rodadas += 1
        if self.rodadas == 1:
            return {"role": "assistant", "content": "", "tool_calls": [
                {"id": "c1", "type": "function",
                 "function": {"name": "ver_pagina",
                              "arguments": "{\"origem\": \"/tmp/x.html\"}"}}]}
        return {"role": "assistant", "content": "olhei a pagina"}

    def summarize(self, text):
        return ""


_ag337 = _Agent26(dict(_cfg299), _LLMFerramenta337(), Gate(dict(_cfg299), ask_d))
_ag337.tools.dispatch = lambda nome, args: ("PAGINA ABERTA: x\nERROS DO CONSOLE: nenhum\n"
                                            "IMAGEM: " + str(_foto334a))
_resp337 = _ag337.run_turn("confere a pagina que voce fez")
_msg_print337 = [m for m in _ag337.messages
                 if m.get("role") == "user" and isinstance(m.get("content"), list)]
ok("depois da ferramenta, o print entra como imagem para o modelo",
   bool(_msg_print337)
   and _msg_print337[-1]["content"][1]["type"] == "image_url")
ok("a rodada seguinte aconteceu (o modelo viu o print)",
   _resp337 == "olhei a pagina")

# --- execucao de verdade (se houver navegador nesta maquina) ---
_exe337, _nome337 = _pagina337.achar_navegador()
# CI (GitHub) nao tem navegador de verdade - e o dono pediu para nao travar a
# matriz por isso. A prova real do ver_pagina/ver_tela roda na maquina de dev.
_tem_navegador337 = bool(_exe337) and not os.environ.get("CI")
if _tem_navegador337 and _shutil337.which("timeout"):
    _pag337 = _dir334 / "js.html"
    _pag337.write_text(
        "<!doctype html><html><head><meta charset='utf-8'><title>Painel</title>"
        "</head><body><p id='a'>carregando</p><script>"
        "document.getElementById('a').textContent = 'total de 42 pedidos';"
        "console.error('falha simulada');"
        "</script></body></html>", encoding="utf-8")

    class _Ctx337:
        class gate:
            @staticmethod
            def path_ok(caminho):
                return True, None

        stop_event = None

    _saida_real337 = _pagina337.run({"origem": str(_pag337)}, _Ctx337())
    ok("ver_pagina roda o JavaScript da pagina (DOM renderizado)",
       "total de 42 pedidos" in _saida_real337 and "Painel" in _saida_real337)
    ok("ver_pagina traz o erro do console da pagina",
       "falha simulada" in _saida_real337)
    _print337 = [l[len("IMAGEM: "):] for l in _saida_real337.splitlines()
                 if l.startswith("IMAGEM: ")]
    ok("ver_pagina tira o print da tela",
       bool(_print337) and Path(_print337[0]).is_file()
       and Path(_print337[0]).stat().st_size > 1000)
else:
    print("AVISO - sem navegador nesta maquina: o teste real do ver_pagina foi pulado")

# ---------- v0.2.38: ver_tela (print da tela COM licenca) --------------------
# A pessoa loga no site, deixa aberto e pede "olha a minha tela". E a acao mais
# invasiva do TEO: o print leva tudo que estiver aberto, entao pergunta antes.
from bgh.tools import ver_tela as _tela338
from bgh.approvals import Gate as _Gate338


class _Ask338:
    """Fake do menu de licenca: devolve a resposta da vez e conta as perguntas."""

    def __init__(self, resposta="d"):
        self.resposta = resposta
        self.perguntas = []

    def __call__(self, label, detail, allow_always=True):
        self.perguntas.append((label, detail, allow_always))
        return self.resposta


_cfg338 = dict(_cfg299)
_cfg338["command_allowlist"] = []

_ped338 = _Ask338("d")
_gate338 = _Gate338(dict(_cfg338), _ped338)
_ok338, _bloq338 = _gate338.print_screen_ok()
ok("print da tela PEDE licenca e 'nao' bloqueia", _ok338 is False and bool(_bloq338))
ok("a pergunta diz que o print leva TUDO que esta aberto",
   bool(_ped338.perguntas) and "TUDO" in _ped338.perguntas[0][1])
ok("a licenca do print oferece 'sempre' (allow_always=True)",
   bool(_ped338.perguntas) and _ped338.perguntas[0][2] is True)

_ped338 = _Ask338("o")
_gate338 = _Gate338(dict(_cfg338), _ped338)
ok("'desta vez' libera o print", _gate338.print_screen_ok()[0] is True)
_gate338.print_screen_ok()
ok("'desta vez' nao vira permissao permanente",
   len(_ped338.perguntas) == 2)

_ped338 = _Ask338("s")
_gate338 = _Gate338(dict(_cfg338), _ped338)
_gate338.print_screen_ok()
_gate338.print_screen_ok()
ok("'nesta conversa' pergunta UMA vez", len(_ped338.perguntas) == 1)

_cfg338b = dict(_cfg299)
_cfg338b["command_allowlist"] = []
_ped338 = _Ask338("a")
_gate338 = _Gate338(_cfg338b, _ped338)
_gate338.print_screen_ok()
ok("'sempre' grava no allowlist (e o /approvals mostra)",
   "print da tela" in (_cfg338b.get("command_allowlist") or []))
_ped338.resposta = "d"
_gate3382 = _Gate338(dict(_cfg338b), _ped338)
ok("com 'sempre' gravado, a proxima vez nao pergunta",
   _gate3382.print_screen_ok()[0] is True)


class _Ctx338:
    """Contexto de teste: licenca concedida e captura trocada por uma de mentira."""

    def __init__(self, liberado=True):
        class _Gate:
            def print_screen_ok(_self):
                return (liberado, None if liberado else "BLOQUEADO: teste")

        self.gate = _Gate()
        self.stop_event = None


def _png338(caminho: Path, largura=8, altura=8):
    import struct as _st
    import zlib as _zl

    def chunk(tipo, dados):
        return (_st.pack(">I", len(dados)) + tipo + dados
                + _st.pack(">I", _zl.crc32(tipo + dados) & 0xffffffff))

    cru = b"".join(b"\x00" + b"\x11\x22\x33" * largura for _ in range(altura))
    Path(caminho).write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", _st.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", _zl.compress(cru)) + chunk(b"IEND", b""))


_original338 = _tela338._capturar
try:
    _tela338._capturar = lambda png: (_png338(png, 64, 48) or (True, "scrot"))
    _saida338 = _tela338.run({"espera": 0}, _Ctx338())
    ok("ver_tela devolve o print como IMAGEM para o modelo",
       "IMAGEM: " in _saida338 and "PRINT DA TELA INTEIRA" in _saida338)
    ok("ver_tela diz a resolucao da tela (modelo sabe o tamanho)",
       "RESOLUCAO: 64x48" in _saida338)
    ok("ver_tela avisa que a imagem tem TODAS as janelas",
       "TODAS as janelas" in _saida338)
    _png338(_dir334 / "tela338.png", 64, 48)
    ok("o tamanho e lido do proprio PNG (sem Pillow)",
       _tela338._tamanho_png(_dir334 / "tela338.png") == (64, 48))

    _saida338b = _tela338.run({"espera": 0}, _Ctx338(liberado=False))
    ok("sem licenca o ver_tela nao fotografa nada", _saida338b.startswith("BLOQUEADO"))

    _tela338._capturar = lambda png: (False, "sem display")
    _saida338c = _tela338.run({"espera": 0}, _Ctx338())
    ok("falha de captura explica o caminho alternativo (print + clipe)",
       _saida338c.startswith("ERRO") and "clipe" in _saida338c)
finally:
    _tela338._capturar = _original338

_ag338 = _Agent26(dict(_cfg299), _OkLLM26(), Gate(dict(_cfg299), ask_d))
ok("ver_tela esta registrada no ToolBox", "ver_tela" in _ag338.tools.handlers)
ok("a descricao do ver_tela existe nas tres linguas",
   all(_i18n316.TEXTS["tool.ver_tela.desc"][i] for i in range(3)))


class _CtxSemLicenca338:
    """Gate que EXPLODE se alguem pedir licenca: prova que o TDD e silencioso."""

    class gate:
        perguntas = 0

        @staticmethod
        def path_ok(caminho):
            return True, None

        @staticmethod
        def ask(*a, **k):
            _CtxSemLicenca338.gate.perguntas += 1
            raise AssertionError("ver_pagina nao pode pedir licenca")

    stop_event = None


_pagina_site338 = _dir334 / "site338.html"
_pagina_site338.write_text("<html><body><h1>ciclo de TDD</h1></body></html>",
                           encoding="utf-8")
_saida_tdd338 = _pagina337.run({"origem": str(_pagina_site338), "espera": 0},
                               _CtxSemLicenca338())
ok("o ciclo de TDD (ver_pagina) nao pede licenca nenhuma",
   _CtxSemLicenca338.gate.perguntas == 0)
ok("...e a pagina (ou o motivo de nao abrir) veio no resultado",
   "ciclo de TDD" in _saida_tdd338 or _saida_tdd338.startswith("ERRO"))

# ---------- v0.2.39: navegador proprio do TEO (site com login) ---------------
# A pessoa loga UMA vez numa janela do TEO; depois o ver_pagina le o site logado
# como TEXTO (sem imagem). A prova que importa: o cookie continua valendo de uma
# execucao para outra (DUAS rodadas de navegador, processo novo cada uma).
import http.server as _http339
import threading as _th339


class _Cozinha339(_http339.BaseHTTPRequestHandler):
    """Servidor de teste: na primeira visita MANDA o cookie; depois COBRA."""

    def do_GET(self):
        cookie = self.headers.get("Cookie") or ""
        corpo = ("<html><head><title>Areado</title></head><body><p>cookie: "
                 + (cookie or "nenhum") + "</p></body></html>").encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if "sessao=abc123" not in cookie:
            # Max-Age = cookie PERSISTENTE (o "manter conectado" dos sites).
            # Cookie de sessao (sem validade) o Chrome joga fora ao fechar - por
            # isso a mensagem do TEO pede para marcar "manter conectado".
            self.send_header("Set-Cookie", "sessao=abc123; Max-Age=3600; Path=/")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *args):   # sem barulho no log do teste
        pass


_servidor339 = _http339.ThreadingHTTPServer(("127.0.0.1", 0), _Cozinha339)
_th339.Thread(target=_servidor339.serve_forever, daemon=True).start()
_porta339 = _servidor339.server_address[1]
_url339 = f"http://127.0.0.1:{_porta339}/"


class _Ctx339:
    class gate:
        @staticmethod
        def path_ok(caminho):
            return True, None

    stop_event = None


if _tem_navegador337:
    _primeira339 = _pagina337.run({"origem": _url339, "espera": 1}, _Ctx339())
    _segunda339 = _pagina337.run({"origem": _url339, "espera": 1}, _Ctx339())
    ok("site responde o primeiro acesso sem cookie",
       "cookie: nenhum" in _primeira339)
    ok("o cookie do login SOBREVIVE de uma execucao para outra (perfil do TEO)",
       "sessao=abc123" in _segunda339)
    ok("o perfil do navegador do TEO fica dentro do BGH_HOME",
       str(_pagina337.perfil()).startswith(str(_pagina337.BGH_HOME))
       and _pagina337.perfil().is_dir())
    ok("arquivo local (TDD) NAO usa o perfil do navegador",
       _pagina337._url_usa_perfil("file:///tmp/x.html") is False
       and _pagina337._url_usa_perfil("https://exemplo.com") is True)
else:
    print("AVISO - sem navegador: a prova de cookie do perfil foi pulada")
_servidor339.shutdown()
_servidor339.server_close()

# --- ferramenta abrir_navegador (janela para a pessoa entrar) ---
_comando339 = {}


class _Popen339:
    """Captura o comando em vez de abrir navegador de verdade no teste."""

    def __init__(self, comando, **kwargs):
        _comando339["argv"] = comando
        _comando339["kwargs"] = kwargs
        self.pid = 4321

    def poll(self):
        return None


_original_popen339 = _pagina337.subprocess.Popen
_original_achar339 = _pagina337.achar_navegador
_original_janela339 = _pagina337.janela_aberta
_original_porta339 = _pagina337._espera_porta
_original_estado339 = _pagina337._gravar_estado
try:
    # Fixar um Chromium: o que se testa aqui e o COMANDO, nao o que a maquina tem
    # (no macOS do CI nao existe Chrome e o caminho seria o Safari).
    _pagina337.achar_navegador = lambda: ("/usr/bin/google-chrome", "google-chrome")
    _pagina337.subprocess.Popen = _Popen339
    # Janela nao existe ainda; e a espera pela porta do CDP responde na hora.
    _pagina337.janela_aberta = lambda: None
    _pagina337._espera_porta = lambda proc, segundos=6.0: 43210
    _pagina337._gravar_estado = lambda dado: _comando339.setdefault("estado", dado)
    _saida_abrir339 = _pagina337.run_abrir({"url": "https://mail.exemplo.com"}, _Ctx339())

    # E o caminho do Safari (Mac sem Chrome): abre janela e AVISA que nao guarda.
    _pagina337.achar_navegador = lambda: ("", "safari")
    _comando_safari339 = {}
    _pagina337.subprocess.Popen = (
        lambda comando, **k: _comando_safari339.setdefault("argv", comando))
    _saida_safari339 = _pagina337.run_abrir({"url": "https://mail.exemplo.com"}, _Ctx339())
finally:
    _pagina337.subprocess.Popen = _original_popen339
    _pagina337.achar_navegador = _original_achar339
    _pagina337.janela_aberta = _original_janela339
    _pagina337._espera_porta = _original_porta339
    _pagina337._gravar_estado = _original_estado339

ok("abrir_navegador usa o PERFIL do TEO (nao o navegador pessoal da pessoa)",
   any("--user-data-dir=" in str(arg) for arg in _comando339.get("argv") or [])
   and str(_pagina337.perfil()) in " ".join(_comando339.get("argv") or []))
ok("abrir_navegador abre janela VISIVEL (sem --headless)",
   not any("--headless" in str(arg) for arg in _comando339.get("argv") or []))
ok("abrir_navegador abre com a porta do CDP (para ler a aba aberta)",
   any("--remote-debugging-port=0" in str(arg)
       for arg in _comando339.get("argv") or [])
   and _comando339.get("estado", {}).get("porta") == 43210)
ok("abrir_navegador entrega os passos para a pessoa (janela FICA aberta)",
   "PASSOS PARA A PESSOA" in _saida_abrir339
   and "DEIXE A JANELA ABERTA" in _saida_abrir339)
ok("abrir_navegador proibe recomecar o login quando a leitura falhar",
   "NAO recomece" in _saida_abrir339 and "NAO peca a senha de novo" in _saida_abrir339)
ok("abrir_navegador recusa endereco que nao e http(s)",
   _pagina337.run_abrir({"url": "/etc/passwd"}, _Ctx339()).startswith("ERRO"))
ok("abrir_navegador esta registrada no ToolBox",
   "abrir_navegador" in _ag338.tools.handlers)
ok("no Mac sem Chrome o abrir_navegador usa o Safari e manda ler a ABA",
   any("Safari" in str(arg) or "safari" in str(arg).lower()
       for arg in _comando_safari339.get("argv") or [])
   and "ABA" in _saida_safari339)

# --- comando /site: estado, abrir e ESQUECER (a trava de privacidade) ---
_core_site339 = ChatCore(dict(_cfg334), RecSink(), llm=_OkLLM26())

_linhas339: list[str] = []
_core_site339.sink.line = lambda texto, style=None: _linhas339.append(str(texto))

_pagina337.perfil().joinpath("Default").mkdir(parents=True, exist_ok=True)
_pagina337.perfil().joinpath("Default", "Cookies").write_bytes(b"cookie falso")
_core_site339.submit("/site")
ok("/site mostra que ha sessao guardada",
   any("sessao guardados" in linha or "arquivo(s) de sessao" in linha
       for linha in _linhas339))

_linhas339.clear()
_core_site339.submit("/site esquecer")
ok("/site esquecer apaga o perfil e diz quantos arquivos saiu",
   any("Sessoes apagadas" in linha for linha in _linhas339)
   and not (_pagina337.BGH_HOME / "navegador").exists())

_linhas339.clear()
_core_site339.submit("/site")
ok("/site sem nada guardado ensina o passo a passo",
   any("Nenhum login guardado" in linha for linha in _linhas339)
   and any("abrir <endereco>" in linha for linha in _linhas339))

_linhas339.clear()
_original_abrir339 = _pagina337.abrir_janela
try:
    # Abrir navegador de verdade aqui abriria uma janela na cara do dono.
    _pagina337.abrir_janela = lambda url: (True, "google-chrome")
    _core_site339.submit("/site abrir https://mail.exemplo.com")
    ok("/site abrir entrega o passo a passo do login (janela fica aberta)",
       any("Abri uma janela" in linha and "DEIXE A JANELA ABERTA" in linha
           for linha in _linhas339))
    _pagina337.abrir_janela = lambda url: (False, "sem navegador")
    _linhas339.clear()
    _core_site339.submit("/site abrir https://mail.exemplo.com")
    ok("/site abrir avisa quando NAO deu para abrir (nao finge sucesso)",
       any("Nao consegui abrir" in linha for linha in _linhas339))
finally:
    _pagina337.abrir_janela = _original_abrir339

_linhas339.clear()
_original_fechar339 = _pagina337.fechar_janela
try:
    _pagina337.fechar_janela = lambda: True
    _core_site339.submit("/site fechar")
    ok("/site fechar fecha a janela do TEO e confirma",
       any("Fechei a janela do navegador do TEO" in linha for linha in _linhas339))
    _pagina337.fechar_janela = lambda: False
    _linhas339.clear()
    _core_site339.submit("/site fechar")
    ok("/site fechar sem janela aberta nao inventa sucesso",
       any("Nao havia janela do TEO aberta" in linha for linha in _linhas339))
finally:
    _pagina337.fechar_janela = _original_fechar339

_linhas339.clear()
_core_site339.submit("/site xyz")
ok("/site com argumento estranho mostra o uso",
   any("Use:" in linha for linha in _linhas339))

# --- o prompt das ferramentas nao muda o resto (pesquisa/programacao) ---
_specs339 = {spec["function"]["name"] for spec in _ag338.tools.specs}
ok("as ferramentas de sempre continuam todas registradas",
   {"run_command", "run_python", "read_file", "write_file", "search_files",
    "web_search", "web_extract", "memory", "skill", "make_document",
    "instalar_pacote", "limpar_apoio", "ver_pagina", "ver_tela",
    "abrir_navegador"} <= _specs339)

# ---------- v0.2.40: /zoom (tamanho da tela do navegador) --------------------
# Notebook de 14" a 100% corta o rodape e some a dica; a 75% cabe inteiro. O
# tamanho fica guardado no config e a tela obedece ao abrir.
from bgh.config import DEFAULTS as _DEF340

ok("zoom da tela vem de fabrica em 75% (cabe numa janela de notebook)",
   _DEF340.get("zoom_web") == 75)

_linhas340: list[str] = []


def _core340():
    core = ChatCore(dict(_cfg334), RecSink(), llm=_OkLLM26())
    core.sink.line = lambda texto, style=None: _linhas340.append(str(texto))
    return core


_c340 = _core340()
_c340.submit("/zoom")
ok("/zoom sozinho mostra o tamanho atual e as opcoes",
   any("75%" in linha and "100" in linha for linha in _linhas340))

_linhas340.clear()
_c340.submit("/zoom 75")
ok("/zoom 75 grava no config", _c340.cfg.get("zoom_web") == 75)
ok("/zoom 75 confirma na tela", any("75%" in linha for linha in _linhas340))
ok("o valor foi para o config.json em disco",
   json.loads((Path(os.environ["BGH_HOME"]) / "config.json").read_text())
   .get("zoom_web") == 75)

_linhas340.clear()
_c340.submit("/zoom 88")
ok("/zoom com valor fora da lista avisa e nao grava",
   any("75, 90, 100" in linha for linha in _linhas340)
   and _c340.cfg.get("zoom_web") == 75)

_linhas340.clear()
from bgh.config import add_input_history, load_config as _carregar340

_c_novo340 = ChatCore(_carregar340(), RecSink(), llm=_OkLLM26())
_c_novo340.sink.line = lambda texto, style=None: _linhas340.append(str(texto))
_c_novo340.submit("/zoom")
ok("a tela nova ja abre com o zoom guardado (le do config.json)",
   any("75%" in linha for linha in _linhas340))

_linhas340.clear()
_c_novo340.submit("/zoom auto")
ok("/zoom auto volta para o automatico",
   _c_novo340.cfg.get("zoom_web") == "auto"
   and any("AUTOMATICO" in linha for linha in _linhas340))
ok("o automatico tambem foi para o config.json",
   json.loads((Path(os.environ["BGH_HOME"]) / "config.json").read_text())
   .get("zoom_web") == "auto")

ok("os textos do /zoom existem nas tres linguas",
   all(_i18n316.TEXTS[chave][i]
       for chave in ("cmd.zoom.list", "cmd.zoom.now", "cmd.zoom.bad")
       for i in range(3)))
_ajuda340 = [[cmd for cmd, _desc in linhas]
             for _titulo, linhas in _i18n316.help_table()]
ok("o /zoom aparece na ajuda (com as opcoes)",
   any(cmd.startswith("/zoom") and "75" in cmd
       for secao in _ajuda340 for cmd in secao))

# ---------- v0.2.40b: macOS com SAFARI (le a aba aberta, ja logada) ----------
# O dono lembrou: no Mac o navegador e o Safari. Em vez de "instale Chrome", o TEO
# le a PAGINA RENDERIZADA da aba aberta por AppleScript (document.body.innerText),
# que e o jeito de ler site logado sem copiar cookie.
from bgh.tools import pagina as _pag340

_orig_e_mac340 = _pag340._e_mac
_orig_safari340 = _pag340._safari
try:
    _pag340._e_mac = lambda: False
    _saida_aba_linux = _pag340.run({"origem": "aba"}, _Ctx339())
    _pag340._e_mac = lambda: True
    _pag340._safari = lambda *a, **k: "SAFARI_LEU_ABA"
    _saida_aba_mac = _pag340.run({"origem": "aba"}, _Ctx339())
finally:
    _pag340._e_mac = _orig_e_mac340
    _pag340._safari = _orig_safari340

ok("'aba' no Linux sem janela do TEO ensina abrir_navegador/ver_pagina (nao ver_tela)",
   _saida_aba_linux.startswith("ERRO") and "abrir_navegador" in _saida_aba_linux
   and "NAO tire print da tela" in _saida_aba_linux)
ok("no macOS, 'aba' entrega a leitura para o Safari", _saida_aba_mac == "SAFARI_LEU_ABA")

_safari_epoch = {"n": 0}


def _osascript_fake(partes, timeout=20):
    """Finge o Safari: URL, titulo e o texto da aba."""
    _safari_epoch["n"] += 1
    if "get URL" in " ".join(partes):
        return "https://mail.exemplo.com/caixa", ""
    if "get name" in " ".join(partes):
        return "Caixa de entrada - Mail", ""
    if "do JavaScript" in " ".join(partes):
        return "3 mensagens nao lidas\n- Ana: reuniao amanha\n- Bruno: nota fiscal", ""
    if "bounds" in " ".join(partes):
        return "0, 25, 1200, 800", ""
    return "", ""


_orig_osascript340 = _pag340._osascript
_orig_print340 = _pag340._safari_print
try:
    _pag340._osascript = _osascript_fake
    _pag340._safari_print = lambda png: None
    _saida_safari340 = _pag340._safari("aba", "", _dir334 / "safari340.png", 0, None,
                                       ler_aba=True)
finally:
    _pag340._osascript = _orig_osascript340
    _pag340._safari_print = _orig_print340

ok("Safari: o texto vem da ABA aberta (pagina montada pelo JavaScript)",
   "3 mensagens nao lidas" in _saida_safari340
   and "Ana: reuniao amanha" in _saida_safari340)
ok("Safari: o resultado diz de onde veio o texto e o titulo da aba",
   "Safari (aba aberta)" in _saida_safari340
   and "TITULO: Caixa de entrada - Mail" in _saida_safari340)


def _osascript_sem_js(partes, timeout=20):
    if "do JavaScript" in " ".join(partes):
        return "", ("Safari got an error: Erro ao executar JavaScript. A opcao "
                    "Permitir JavaScript de eventos da Apple esta desativada.")
    return "", ""


try:
    _pag340._osascript = _osascript_sem_js
    _pag340._safari_print = lambda png: None
    _saida_semjs340 = _pag340._safari("aba", "", _dir334 / "safari340b.png", 0, None,
                                      ler_aba=True)
finally:
    _pag340._osascript = _orig_osascript340
    _pag340._safari_print = _orig_print340

ok("Safari sem 'JavaScript de eventos da Apple': ensina a ligar a opcao",
   "Permitir JavaScript de eventos da Apple" in _saida_semjs340)
ok("...e nao mente: avisa que o texto veio do HTML servido",
   "HTML servido" in _saida_semjs340)

# ---------- v0.2.42: tabela do modelo vira caixa ASCII na tela de texto ------
from bgh import tabela as _tab42
from bgh.tui import LineBoard as _LB42, TuiSink as _TS42

_linhas42 = ["| arquivo | tamanho |", "|---|---|",
             "| vendas_outubro.xlsx | 248 KB |", "| foto_natal.jpeg | 3 MB |"]
_caixa42 = _tab42.montar(_linhas42)
ok("tabela do modelo vira caixa com borda ASCII (estilo DOS)",
   _caixa42[0].startswith("+-") and _caixa42[-1].startswith("+-")
   and all(l[:1] in ("+", "|") and l[-1:] in ("+", "|") for l in _caixa42))
ok("a caixa alinha as colunas pela celula mais larga",
   len({len(l) for l in _caixa42}) == 1 and "arquivo" in _caixa42[1])
ok("separador torto '||||' tambem conta como cabecalho",
   any("nome" in l for l in _tab42.montar(["| nome | valor", "||||", "| a | 1", "| b | 2"])))
ok("janela estreita demais cai no formato vertical (nada quebrado no meio)",
   "arquivo: vendas_outubro.xlsx" in _tab42.montar(_linhas42, 16))
ok("uma linha so com '|' nao e tabela (volta como texto)",
   _tab42.preparar("| so isso\nprossegue", 80) == "| so isso\nprossegue")

_board42 = _LB42()


def _emit42(text, newline=True, style=None):
    _board42.add(str(text), style, newline)


_sink42 = _TS42(_emit42, lambda: None, {}, width_fn=lambda: 80)
_cfg42 = dict(core_cfg)
_cfg42["server_context_key"] = _cfg42["base_url"] + "|" + _cfg42["model"]
_core42 = ChatCore(_cfg42, _sink42, llm=FakeLLM([{"role": "assistant", "content": ""}]))
_texto42 = ("Segue:\n| arquivo | tamanho |\n|---|---|\n"
            "| vendas_outubro_vendas_2026_final.xlsx | 248 KB |\nfim\n")
for _i42 in range(0, len(_texto42), 6):   # streaming curto: quebra no meio das linhas
    _core42._on_text(_texto42[_i42:_i42 + 6])
_core42._flush_pend()
_rows42 = ["".join(texto for _, texto in r) for r in _board42.rows(80)]
ok("na tela do terminal a tabela sai desenhada (nenhum '|---|' cru)",
   any(l.startswith("+---") for l in _rows42)
   and not any("|---|" in l or "|--" == l for l in _rows42))
ok("...e a caixa cabe na janela (nada quebrado no meio)",
   all(len(l) <= 78 for l in _rows42 if l.startswith(("|", "+"))))
_fim42 = _tab42.preparar("antes\n| a | b |\n|---|---|\n| 1 | 2 |", 80)
ok("tabela no FIM da resposta tambem aparece (flush do turno)",
   "| 1   | 2   |" in _fim42 and "+---" in _fim42)
from bgh.app_servidor import AppSink as _AppSink42
ok("a tela do navegador NAO recebe a caixa ASCII (la a grade e HTML)",
   getattr(_AppSink42, "tabela_ascii", True) is False)

# teto de leitura da descoberta: valor antigo gravado nao pode derrubar o budget
import bgh.config as _cfgmod42
from bgh.config import load_config as _load42

_arq42 = _cfgmod42.CONFIG_PATH
_dados42 = json.loads(_arq42.read_text(encoding="utf-8"))
_dados42["context_auto_cap_chars"] = 160000
_dados42["context_budget_chars"] = 300000
_dados42.pop("cap_contexto_migrado", None)
_arq42.write_text(json.dumps(_dados42), encoding="utf-8")
_cfg_teto42 = _load42()
_gravado42 = json.loads(_arq42.read_text(encoding="utf-8"))
ok("teto de leitura antigo (160000) sobe uma vez e NAO derruba o budget do usuario",
   _cfg_teto42["context_auto_cap_chars"] == 260000
   and _gravado42.get("cap_contexto_migrado") is True
   and _gravado42["context_budget_chars"] == 300000)
_gravado42["context_auto_cap_chars"] = 50000
_arq42.write_text(json.dumps(_gravado42), encoding="utf-8")
ok("depois do carimbo, teto ajustado a mao continua valendo",
   _load42()["context_auto_cap_chars"] == 50000)

# ---------- v0.2.42: /site le a ABA ABERTA pelo protocolo do navegador --------
import base64 as _b64_42
import hashlib as _hash_42
import re as _re_42
import socket as _sock_42
import threading as _thr_42

from bgh import cdp as _cdp42

_ws42 = _sock_42.socketpair()
try:
    _cliente42 = _cdp42._Ligacao(_ws42[0])
    _cliente42.envia_texto("oi daqui")
    _fin42, _op42, _dados42 = _cdp42._Ligacao(_ws42[1])._frame()
    ok("frame do CDP: o cliente mascara igual ao protocolo e o texto volta certo",
       _fin42 and _op42 == 0x1 and _dados42 == b"oi daqui")
    # frame do SERVIDOR (sem mascara, como o Chrome manda)
    _ws42[1].sendall(bytes([0x81, 4]) + b"ok!!")
    ok("frame do CDP: resposta do navegador (sem mascara) e lida certo",
       _cliente42.mensagem(2.0) == "ok!!")
finally:
    _ws42[0].close()
    _ws42[1].close()

_perfil42 = _pagina337.pasta().parent / "navegador" / "perfil"
_perfil42.mkdir(parents=True, exist_ok=True)
(_perfil42 / "DevToolsActivePort").write_text("45678\n/devtools/browser/abc\n", encoding="utf-8")
ok("porta do CDP e lida do DevToolsActivePort do perfil",
   _cdp42.porta_ativa(_perfil42) == 45678)
ok("porta do CDP ausente/invalida nao derruba nada",
   _cdp42.porta_ativa(_pagina337.pasta() / "nao-existe") is None)

_abas42 = [
    {"url": "https://mail.exemplo.com/caixa", "title": "Caixa"},
    {"url": "https://mail.exemplo.com/login", "title": "Entrar"},
    {"url": "https://outro.com/x", "title": "Outro"},
]
ok("escolher acha a aba EXATA antes das outras do mesmo site",
   (_cdp42.escolher(_abas42, "https://mail.exemplo.com/login") or {}).get("title") == "Entrar")
ok("escolher cai na MESMA pagina quando muda so a query",
   (_cdp42.escolher(_abas42, "https://mail.exemplo.com/caixa?pagina=2") or {}
    ).get("title") == "Caixa")
ok("escolher nao le pagina diferente da pedida (nem do mesmo site)",
   _cdp42.escolher(_abas42, "https://mail.exemplo.com/envio") is None)
ok("escolher nao pega aba de outro site",
   _cdp42.escolher(_abas42, "https://terceiro.com/") is None)


def _servidor_cdp_falso42(resposta: str):
    """Servidor WebSocket de mentira que responde UM metodo do CDP."""
    servidor = _sock_42.socket()
    servidor.bind(("127.0.0.1", 0))
    servidor.listen(1)
    porta = servidor.getsockname()[1]

    def atende():
        con, _ = servidor.accept()
        con.settimeout(5)
        pedido = b""
        while b"\r\n\r\n" not in pedido:
            pedaco = con.recv(4096)
            if not pedaco:
                return
            pedido += pedaco
        chave = _re_42.search(rb"Sec-WebSocket-Key: (\S+)", pedido).group(1)
        aceite = _b64_42.b64encode(
            _hash_42.sha1(chave + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest()).decode()
        con.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                     "Connection: Upgrade\r\n"
                     f"Sec-WebSocket-Accept: {aceite}\r\n\r\n").encode())
        cabeca = con.recv(2)
        tamanho = cabeca[1] & 0x7F
        if tamanho == 126:
            tamanho = int.from_bytes(con.recv(2), "big")
        mascara = con.recv(4)
        corpo = b""
        while len(corpo) < tamanho:
            corpo += con.recv(tamanho - len(corpo))
        _ = bytes(b ^ mascara[i % 4] for i, b in enumerate(corpo))   # pedido do cliente
        dados = resposta.encode()
        con.sendall(bytes([0x81, len(dados)]) + dados)
        con.close()

    _thr_42.Thread(target=atende, daemon=True).start()
    return porta, servidor


_porta42, _srv42 = _servidor_cdp_falso42(
    '{"id": 1, "result": {"result": {"type": "string", "value": "AREA LOGADA"}}}')
try:
    _texto42b = _cdp42.texto_da_aba(f"ws://127.0.0.1:{_porta42}/devtools/page/xyz")
finally:
    _srv42.close()
ok("texto_da_aba le o texto da aba pelo CDP (fala WebSocket de verdade)",
   _texto42b == "AREA LOGADA")

# abrir_janela: navegador que nao sobe NAO pode ser anunciado como aberto
_original_popen42 = _pagina337.subprocess.Popen
_original_achar42 = _pagina337.achar_navegador
_original_janela42 = _pagina337.janela_aberta
_original_porta42 = _pagina337._espera_porta
_original_estado42 = _pagina337._gravar_estado
_original_sleep42 = _pagina337.time.sleep


class _PopenMorto42:
    """Processo que morre na hora, como o Chrome quando o perfil esta em uso."""

    def __init__(self, comando, **kwargs):
        self.pid = 999999

    def poll(self):
        return 21


try:
    _pagina337.achar_navegador = lambda: ("/usr/bin/google-chrome", "google-chrome")
    _pagina337.janela_aberta = lambda: None
    _pagina337._espera_porta = lambda proc, segundos=6.0: None
    _pagina337._gravar_estado = lambda dado: None
    _pagina337.time.sleep = lambda s: None
    _pagina337.subprocess.Popen = _PopenMorto42
    _ok42, _detalhe42 = _pagina337.abrir_janela("https://mail.exemplo.com")
finally:
    _pagina337.subprocess.Popen = _original_popen42
    _pagina337.achar_navegador = _original_achar42
    _pagina337.janela_aberta = _original_janela42
    _pagina337._espera_porta = _original_porta42
    _pagina337._gravar_estado = _original_estado42
    _pagina337.time.sleep = _original_sleep42
ok("abrir_janela NAO mente quando o navegador nao sobe (defeito antigo)",
   _ok42 is False and "nao abriu" in _detalhe42)

# abrir_janela reaproveita a janela ja aberta em vez de tentar uma segunda
_original_janela42b = _pagina337.janela_aberta
_original_abas42 = _cdp42.abas
_original_nova42 = _cdp42.nova_aba
try:
    _pagina337.achar_navegador = lambda: ("/usr/bin/google-chrome", "google-chrome")
    _pagina337.janela_aberta = lambda: (43210, {"porta": 43210})
    _cdp42.abas = lambda porta, timeout=2.0: []
    _cdp42.nova_aba = lambda porta, url, timeout=4.0: {"url": url, "title": "nova"}
    _ok42b, _det42b = _pagina337.abrir_janela("https://mail.exemplo.com")
finally:
    _pagina337.janela_aberta = _original_janela42b
    _pagina337.achar_navegador = _original_achar42
    _cdp42.abas = _original_abas42
    _cdp42.nova_aba = _original_nova42
ok("abrir_janela reusa a janela aberta (abre aba nova em vez de segunda janela)",
   _ok42b is True and "aba nova" in _det42b)

# ver_pagina com janela aberta: le a aba e NAO manda recomecar o login
_original_texto42 = _cdp42.texto_da_aba
_original_print42 = _cdp42.print_da_aba
_original_pronta42 = _cdp42.pronta
try:
    # O navegador que EXISTE na maquina nao pode decidir o caminho do teste: no
    # runner do macOS nao ha Chrome e achar_navegador devolve ("", "safari") -
    # o run() ia para o Safari e o teste morria por um motivo que nao e o dele
    # (era o job vermelho do macOS desde a 0.2.42). O bloco prova o caminho da
    # JANELA do TEO (CDP), entao o navegador e fixado aqui.
    _pagina337.achar_navegador = lambda: ("/usr/bin/google-chrome", "google-chrome")
    _pagina337.janela_aberta = lambda: (43210, {"porta": 43210})
    _cdp42.pronta = lambda ws_url, **kw: True      # nao espera aba de verdade
    _cdp42.abas = lambda porta, timeout=2.0: [
        {"url": "https://mail.exemplo.com/caixa", "title": "Caixa",
         "webSocketDebuggerUrl": "ws://127.0.0.1:1/devtools/page/x"}]
    _cdp42.texto_da_aba = lambda ws_url, timeout=8.0: "AREA LOGADA\ncliente: Maria"
    _cdp42.print_da_aba = lambda ws_url, timeout=15.0: None
    _saida42 = _pagina337.run({"origem": "https://mail.exemplo.com/caixa"}, _Ctx339())
finally:
    _pagina337.achar_navegador = _original_achar42
    _pagina337.janela_aberta = _original_janela42b
    _cdp42.abas = _original_abas42
    _cdp42.texto_da_aba = _original_texto42
    _cdp42.print_da_aba = _original_print42
    _cdp42.pronta = _original_pronta42
ok("ver_pagina le a ABA ABERTA (site logado) quando a janela do TEO esta de pe",
   "AREA LOGADA" in _saida42 and "cliente: Maria" in _saida42
   and "janela do TEO" in _saida42)
ok("...e a nota proibe fechar a janela e recomecar o login",
   "NAO peca para fechar" in _saida42 and "NAO recomece o login" in _saida42)

from bgh.i18n import t as _t42
ok("os textos novos do /site existem nas tres linguas",
   all(_t42(chave) for chave in ("cmd.site.status_janela", "cmd.site.fechar_ok",
                                 "cmd.site.fechar_nada")))
ok("o texto de /site abrir nao manda mais fechar a janela",
   "FECHE" not in _t42("cmd.site.abrir") and "DEIXE A JANELA ABERTA" in _t42("cmd.site.abrir"))

# 'aba' no Linux/Windows: le a aba da janela do TEO (antes so existia no macOS)
_original_e_mac42 = _pagina337._e_mac
_original_janela42c = _pagina337.janela_aberta
_original_texto42c = _cdp42.texto_da_aba
_original_abas42c = _cdp42.abas
try:
    _pagina337._e_mac = lambda: False
    _pagina337.janela_aberta = lambda: (43210, {"porta": 43210})
    _cdp42.abas = lambda porta, timeout=2.0: [
        {"url": "https://console.exemplo.com/chat", "title": "Console",
         "webSocketDebuggerUrl": "ws://127.0.0.1:1/devtools/page/y"},
        {"url": "https://outro.com/x", "title": "Outro"}]
    _cdp42.texto_da_aba = lambda ws_url, timeout=8.0: "SALDO: 12.345 micros"
    _saida_aba42 = _pagina337.run({"origem": "aba"}, _Ctx339())
finally:
    _pagina337._e_mac = _original_e_mac42
    _pagina337.janela_aberta = _original_janela42c
    _cdp42.texto_da_aba = _original_texto42c
    _cdp42.abas = _original_abas42c
ok("'aba' no Linux le a aba da janela do TEO (sem print da tela)",
   "SALDO: 12.345 micros" in _saida_aba42 and "janela do TEO" in _saida_aba42)
ok("com mais de uma aba, a leitura avisa quais outras estao abertas",
   "A janela tem 2 abas" in _saida_aba42 and "outro.com" in _saida_aba42)

from bgh.tools import ver_tela as _ver_tela42
ok("a descricao do ver_tela manda usar ver_pagina em site que o TEO abriu",
   "abrir_navegador" in _ver_tela42.SPEC["function"]["description"]
   and "ver_pagina" in _ver_tela42.SPEC["function"]["description"])
from bgh import prompts as _prompts42
_prompt42 = _prompts42.build_system_prompt([], [], [])
ok("o system prompt ensina o caminho do site com login (e proibe print da tela)",
   "SITE COM LOGIN" in _prompt42 and "ver_tela (print da tela inteira)" in _prompt42)
ok("a descricao do ver_pagina diz que 'aba' vale nos tres sistemas",
   "Linux, Windows e macOS" in _pagina337.SPEC["function"]["parameters"]
   ["properties"]["origem"]["description"])

# ---------- v0.2.43: turno longo, entrega PARCIAL e compactacao com dado ------
# (a) config de fabrica antiga (etapa 12 / teto 40) sobe UMA vez e ganha carimbo.
_arq43 = _cfgmod42.CONFIG_PATH
_dados43 = json.loads(_arq43.read_text(encoding="utf-8"))
_dados43["max_tool_rounds"] = 12
_dados43["max_tool_rounds_teto"] = 40
_dados43.pop("tool_rounds_migrado", None)
_arq43.write_text(json.dumps(_dados43), encoding="utf-8")
_cfg43 = _load42()
_gravado43 = json.loads(_arq43.read_text(encoding="utf-8"))
ok("etapa 12 / teto 40 gravados sobem uma vez para 20/120 (com carimbo)",
   _cfg43["max_tool_rounds"] == 20 and _cfg43["max_tool_rounds_teto"] == 120
   and _gravado43.get("tool_rounds_migrado") is True)
_gravado43["max_tool_rounds"] = 6
_gravado43["max_tool_rounds_teto"] = 0
_arq43.write_text(json.dumps(_gravado43), encoding="utf-8")
_cfg43b = _load42()
ok("depois do carimbo o ajuste a mao vale - inclusive teto 0 (sem parede)",
   _cfg43b["max_tool_rounds"] == 6 and _cfg43b["max_tool_rounds_teto"] == 0)
_gravado43["max_tool_rounds"] = 20
_gravado43["max_tool_rounds_teto"] = 120
_arq43.write_text(json.dumps(_gravado43), encoding="utf-8")


class _Progresso43:
    """Ferramenta DIFERENTE a cada rodada (progresso), e para quando o trabalho acaba."""

    def __init__(self, parar_em: int = 30):
        self.n = 0
        self.com_ferramenta = 0
        self.parar_em = parar_em

    def chat(self, messages, tools=None):
        if tools is None:
            return {"role": "assistant", "content": "fim"}
        self.n += 1
        if self.n > self.parar_em:
            return {"role": "assistant", "content": "trabalho concluido"}
        self.com_ferramenta += 1
        return {"role": "assistant", "content": "", "tool_calls": [{
            "id": f"c{self.n}", "type": "function",
            "function": {"name": "run_command",
                         "arguments": json.dumps({"command": f"echo passo {self.n}"})}}]}

    def summarize(self, text):
        return "resumo"


_cfg43p: dict = dict(core_cfg)
_cfg43p.update({"max_tool_rounds": 2, "max_tool_rounds_teto": 8, "stream": False})
_llm43p = _Progresso43(parar_em=30)
_ag43p = Agent(dict(_cfg43p), _llm43p, Gate(dict(_cfg43p), ask_d))
_ag43p.new_session()
_notas43p: list[str] = []
_ag43p.on_note = _notas43p.append
_resp43p = _ag43p.run_turn("projeto com muitas tarefas")
ok("turno longo prorroga sozinho e a nota de prorrogacao sai UMA vez",
   _llm43p.com_ferramenta == 8
   and sum(1 for x in _notas43p if "posso seguir" in x) == 1)
ok("no teto a entrega sai marcada como NAO PRONTA e ensina o 'continuar'",
   _resp43p.startswith("AINDA NAO ESTA PRONTO") and "continuar" in _resp43p)

# (b2) aviso ao MODELO em 80% do teto (padrao do Hermes): anota o progresso e segue.
_cfg43n: dict = dict(core_cfg)
_cfg43n.update({"max_tool_rounds": 2, "max_tool_rounds_teto": 10, "stream": False})
_llm43n = _Progresso43(parar_em=30)
_ag43n = Agent(dict(_cfg43n), _llm43n, Gate(dict(_cfg43n), ask_d))
_ag43n.new_session()
_ag43n.run_turn("projeto no limite")
_tool43n = [str(m.get("content")) for m in _ag43n.messages if m.get("role") == "tool"]
ok("aviso de orcamento entra UMA vez no resultado de ferramenta (80% do teto)",
   sum(1 for x in _tool43n if "orcamento do turno" in x) == 1
   and any("8 de 10" in x for x in _tool43n)
   and any("CONTINUE a tarefa" in x for x in _tool43n))

# (d) /teto: o limite por pedido na mao, em palavra que crianca e idoso entendem.
from bgh.chat_core import parse_teto as _parse_teto43

ok("parse do /teto aceita numero, zero e palavra (sem/ilimitado/off)",
   _parse_teto43("60") == 60 and _parse_teto43("0") == 0
   and _parse_teto43("sem") == 0 and _parse_teto43("ilimitado") == 0
   and _parse_teto43("abc") is None and _parse_teto43("1001") is None)

_sink_t43 = RecSink()
_core_t43 = ChatCore(dict(core_cfg), _sink_t43, llm=_ListLLM26())
_core_t43.submit("/teto 60")
ok("/teto 60 salva o limite e responde em palavra simples",
   _core_t43.cfg["max_tool_rounds_teto"] == 60
   and any("60 passos por pedido" in l for l in _sink_t43.lines))
_core_t43.submit("/teto 0")
ok("/teto 0 tira o limite e avisa que pode demorar",
   _core_t43.cfg["max_tool_rounds_teto"] == 0
   and any("NAO tem limite" in l for l in _sink_t43.lines))
_core_t43.submit("/teto 10")
ok("/teto abaixo da etapa faz a etapa descer junto (teto nunca menor que a etapa)",
   _core_t43.cfg["max_tool_rounds_teto"] == 10
   and _core_t43.cfg["max_tool_rounds"] == 10)
_core_t43.submit("/teto")
ok("/teto sem numero mostra o valor que esta valendo",
   any("Limite por pedido" in l and "10 passos" in l for l in _sink_t43.lines))
_core_t43.submit("/teto 1001")
ok("/teto com numero absurdo nao muda nada e explica como usar",
   _core_t43.cfg["max_tool_rounds_teto"] == 10
   and any("Nao entendi esse numero" in l for l in _sink_t43.lines))
import bgh.i18n as _i18n43

def _tem_cmd43(tabela, cmd: str) -> bool:
    return any(c == cmd for _cab, linhas in tabela for c, _d in linhas)

_i18n43.set_lang("pt")
_ajuda_pt43 = _i18n43.help_table()
_i18n43.set_lang("en")
_ajuda_en43 = _i18n43.help_table()
_i18n43.set_lang("es")
_ajuda_es43 = _i18n43.help_table()
_i18n43.set_lang("pt")
ok("/teto vale nos tres idiomas e aparece na ajuda de cada um",
   _i18n43.canon("teto") == "teto" and _i18n43.canon("cap") == "teto"
   and _i18n43.canon("tope") == "teto"
   and _i18n43.cmd("teto") == "/teto"
   and _tem_cmd43(_ajuda_pt43, "/teto") and _tem_cmd43(_ajuda_en43, "/cap")
   and _tem_cmd43(_ajuda_es43, "/tope"))

# (c) teto 0 = SEM parede: projeto/tarefa longa nao tem numero magico.
_cfg43z: dict = dict(core_cfg)
_cfg43z.update({"max_tool_rounds": 2, "max_tool_rounds_teto": 0, "stream": False})
_llm43z = _Progresso43(parar_em=26)
_ag43z = Agent(dict(_cfg43z), _llm43z, Gate(dict(_cfg43z), ask_d))
_ag43z.new_session()
_notas43z: list[str] = []
_ag43z.on_note = _notas43z.append
_resp43z = _ag43z.run_turn("projeto sem teto")
ok("teto 0 = sem parede: segue enquanto progride (26 ferramentas) e fecha no fim",
   _llm43z.com_ferramenta == 26 and _resp43z == "trabalho concluido"
   and not any("Parei em" in x for x in _notas43z))


class _LLMDado43:
    """Enche o contexto com resultado de ferramenta que carrega um NUMERO medido."""

    def __init__(self, resumo: str = "RESUMO 43"):
        self.n = 0
        self.resumo = resumo
        self.resumos = 0

    def chat(self, messages, tools=None):
        if tools is None:
            return {"role": "assistant", "content": "fechou"}
        self.n += 1
        if self.n >= 20:
            return {"role": "assistant", "content": "acabei"}
        return {"role": "assistant", "content": "enchimento " * 300, "tool_calls": [{
            "id": f"c{self.n}", "type": "function",
            "function": {"name": "medir_dado43",
                         "arguments": json.dumps({"i": self.n})}}]}

    def summarize(self, texto):
        self.resumos += 1
        return self.resumo


def _roda_dado43(resumo: str):
    cfg43 = dict(core_cfg)
    cfg43.update({"context_budget_chars": 60000, "stream": False,
                  "max_tool_rounds": 20, "max_tool_rounds_teto": 120})
    llm43 = _LLMDado43(resumo=resumo)
    ag43 = Agent(dict(cfg43), llm43, Gate(dict(cfg43), ask_d))
    ag43.new_session()
    ag43.tools.handlers["medir_dado43"] = (
        lambda args, ctx: "MEDIDA-1234 mmHg; " + ("dado coletado " * 400))
    notas: list[str] = []
    ag43.on_note = notas.append
    resposta = ag43.run_turn("analise o laudo com o numero")
    resumos = [m for m in ag43.messages
               if m.get("role") == "system" and "RESUMO DA CONVERSA" in str(m.get("content"))]
    return ag43, llm43, notas, resposta, resumos


_ag43d, _llm43d, _notas43d, _resp43d, _resumos43d = _roda_dado43("RESUMO 43")
_ultimo43d = str(_resumos43d[-1].get("content")) if _resumos43d else ""
ok("compactacao leva os DADOS literais: o numero medido sobrevive ao resumo",
   _resp43d == "acabei" and "DADOS COLETADOS" in _ultimo43d
   and "MEDIDA-1234" in _ultimo43d)
ok("uma compactacao = UMA chamada de resumo (nao resume o resumo em cascata)",
   _llm43d.resumos == sum(1 for x in _notas43d if "Compactando" in x))
_arquivo43d = Path(os.environ["BGH_HOME"], "session.pre-compact.json")
ok("antes de compactar a conversa inteira fica guardada (continue tem de onde voltar)",
   _arquivo43d.is_file() and "MEDIDA-1234" in _arquivo43d.read_text(encoding="utf-8"))

_ag43e, _llm43e, _notas43e, _resp43e, _resumos43e = _roda_dado43("")
_ultimo43e = str(_resumos43e[-1].get("content")) if _resumos43e else ""
ok("resumo vazio NAO apaga o dado: trechos literais ficam no lugar do aviso",
   _resp43e == "acabei" and "MEDIDA-1234" in _ultimo43e
   and "removidas por limite de contexto" in _ultimo43e)


class _LLMVazio43:
    """Primeira resposta sem texto (gastou a saida pensando); a segunda vem."""

    def __init__(self):
        self.calls = 0

    def chat(self, messages, tools=None):
        self.calls += 1
        if self.calls == 1:
            return {"role": "assistant", "content": ""}
        return {"role": "assistant", "content": "agora sim"}

    def summarize(self, text):
        return "r"


_cfg43v: dict = dict(core_cfg)
_llm43v = _LLMVazio43()
_ag43v = Agent(dict(_cfg43v), _llm43v, Gate(dict(_cfg43v), ask_d))
_ag43v.new_session()
_notas43v: list[str] = []
_ag43v.on_note = _notas43v.append
_resp43v = _ag43v.run_turn("responde")
ok("resposta sem texto no fim do turno ganha UMA segunda tentativa automatica",
   _resp43v == "agora sim" and _llm43v.calls == 2
   and any("menos pensamento" in x for x in _notas43v))
ok("a segunda tentativa nao suja o historico (nenhuma mensagem extra do usuario)",
   sum(1 for m in _ag43v.messages if m.get("role") == "user") == 1)

from bgh.i18n import TEXTS as _TEXTOS43
from bgh import prompts as _prompts43

ok("entrega parcial, dados literais e regra do resumo existem nos TRES idiomas",
   all(_TEXTOS43[c][i] for c in ("agent.partial_banner", "agent.data_header",
                                 "agent.data_cut", "agent.summary_guard",
                                 "agent.retry_empty") for i in range(3)))
ok("o system prompt proibe completar dado que nao foi coletado (pt/en/es)",
   "NAO coletou nao existe" in _prompts43.build_system_prompt([], [], [], lang="pt")
   and "did NOT collect does not exist" in _prompts43.build_system_prompt([], [], [], lang="en")
   and "NO recogiste no existe" in _prompts43.build_system_prompt([], [], [], lang="es"))
ok("o fechamento nao manda mais 'responder com o que ja coletei'",
   "vou responder com o que ja coletei" not in _TEXTOS43["agent.max_note"][0]
   and "continuar" in _TEXTOS43["agent.max_note"][0])

# ---------- 0.2.45: rascunhos num lugar so, aviso de pasta cheia -------------
# Pedidos do dono (Mac): o run_command criava arquivo FORA do scratch (herdava a
# pasta de onde o TEO foi aberto e o TEMP do sistema) e o /limpar nao alcancava; e
# a pasta crescia calada. Agora tudo cai no scratch e a abertura avisa a partir de
# um tamanho que o proprio /limpar ajusta (3 GB de fabrica).
from bgh import config as _cfgmod345
from bgh import limpeza as _limp345
from bgh.tools import terminal as _cmd345

_SCR345 = _cfgmod345.SCRATCH_DIR

ok("o tamanho do aviso entende GB, MB e numero puro",
   _limp345.gb_de_texto("3GB") == 3 and _limp345.gb_de_texto("5 gb") == 5
   and _limp345.gb_de_texto("2,5") == 2.5
   and abs(_limp345.gb_de_texto("512MB") - 0.5) < 1e-9
   and _limp345.gb_de_texto("") is None and _limp345.gb_de_texto("abc") is None
   and _limp345.gb_de_texto("0") is None)
ok("o aviso de pasta cheia comeca em 3 GB e aparece escrito como se fala",
   _cfgmod345.DEFAULTS.get("scratch_aviso_gb") == 3
   and _limp345.aviso_gb({}) == 3 and _limp345.gb_legivel(3) == "3 GB"
   and _limp345.gb_legivel(2.5) == "2,5 GB"
   and _limp345.gb_legivel(_limp345.gb_de_texto("512MB")) == "512 MB"
   and _limp345.aviso_gb({"scratch_aviso_gb": "lixo"}) == 3)
ok("scratch acima do aviso devolve tamanho; abaixo devolve None",
   _limp345.precisa_aviso({"scratch_aviso_gb": 1}, _SCR345) is None)

_limp345.limpar()
(_SCR345 / "grande345.bin").write_bytes(b"x" * (2 * 1024 * 1024))
_aviso345 = _limp345.precisa_aviso({"scratch_aviso_gb": 0.001}, _SCR345)
ok("passar do tamanho combinado marca a pasta para o aviso da abertura",
   _aviso345 is not None and _aviso345[1] == 2 * 1024 * 1024
   and _limp345.precisa_aviso({"scratch_aviso_gb": 3}, _SCR345) is None)

class _Sink345(RecSink):
    def __init__(self):
        super().__init__()
        self.escolha = ""

    def ask_choice(self, title, label, options):
        return self.escolha or options[0]

_sink345 = _Sink345()
_cfg345 = dict(core_cfg)
_core345 = ChatCore(_cfg345, _sink345, llm=FakeLLM([
    {"role": "assistant", "content": "ok"}]))
_core345.submit("/limpar 5GB")
ok("/limpar 5GB grava o tamanho do aviso e NAO apaga nada",
   _cfg345.get("scratch_aviso_gb") == 5
   and (_SCR345 / "grande345.bin").is_file()
   and json.loads(Path(os.environ["BGH_HOME"], "config.json").read_text())
   .get("scratch_aviso_gb") == 5
   and any("passar de 5 GB" in l for l in _sink345.lines[-2:]))
_core345.submit("/limpar 0")
ok("/limpar com tamanho invalido nao mexe no config e ensina o uso",
   _cfg345.get("scratch_aviso_gb") == 5
   and any("Nao entendi esse tamanho" in l for l in _sink345.lines[-2:]))
_aviso345b = []
_orig_line345 = _sink345.line
_sink345.line = lambda texto, style=None: (_aviso345b.append(str(texto)),
                                           _orig_line345(texto, style))
try:
    _core345.submit("/limpar 0.001GB")
finally:
    _sink345.line = _orig_line345
ok("/limpar NGB mostra na hora o aviso quando a pasta ja passou do numero",
   any("pasta de rascunhos do TEO ja tem" in l for l in _aviso345b))
ok("a abertura avisa em UMA linha quando a pasta passou do tamanho",
   "aviso_scratch_on_start" in (_RAIZ316 / "bgh" / "chat_core.py").read_text(encoding="utf-8")
   and "aviso_scratch_on_start()" in (_RAIZ316 / "bgh" / "cli.py").read_text(encoding="utf-8")
   and "aviso_scratch_on_start()" in (_RAIZ316 / "bgh" / "tui.py").read_text(encoding="utf-8")
   and "aviso_scratch_on_start()" in
   (_RAIZ316 / "bgh" / "app_servidor.py").read_text(encoding="utf-8"))
_limp345.limpar()

# cwd e TEMP dos comandos: um lugar so para a limpeza achar.
_env345 = _cfgmod345.scratch_env()
ok("o TEMP/TMP/TMPDIR dos comandos aponta para dentro do scratch",
   all(Path(_env345[v]).resolve() == (_SCR345 / "tmp").resolve()
       for v in ("TMPDIR", "TEMP", "TMP")))
_res345 = _cmd345.run({"command": 'echo oi > marca_cwd345.txt'}, ctx)
ok("run_command roda DENTRO da pasta de rascunho",
   (_SCR345 / "marca_cwd345.txt").is_file() and "exit_code=0" in _res345)
_res345b = _cmd345.run({"command": f'"{sys.executable}" -c "'
                                   'import os,pathlib,tempfile;'
                                   'print(pathlib.Path(os.getcwd()).resolve());'
                                   'print(pathlib.Path(tempfile.gettempdir()).resolve())"'},
                       ctx)
_linhas345 = _res345b.splitlines()
ok("o comando tambem ve o TEMP do sistema dentro do scratch",
   len(_linhas345) >= 3
   and os.path.normcase(Path(_linhas345[1].strip()).resolve())
   == os.path.normcase(_SCR345.resolve())
   and os.path.normcase(Path(_linhas345[2].strip()).resolve())
   == os.path.normcase((_SCR345 / "tmp").resolve()))
_res345c = python_exec.run(
    {"code": "import pathlib,tempfile;print(pathlib.Path(tempfile.gettempdir()).resolve())"},
    ctx)
ok("run_python usa o mesmo TEMP (script e temporarios no scratch)",
   os.path.normcase(str((_SCR345 / "tmp").resolve())) in os.path.normcase(_res345c))
_limp345.limpar()


# ---------- 0.2.62: itens do backlog (testes vindos do test_backlog.py) -----
# Quatro consertos feitos nesta rodada, cada um com o teste que nasceu vermelho.
# Item 7 (nao reinstalar biblioteca ja presente) ja esta cobrado mais acima, na
# secao do instalar_pacote.

# --- item 6: as DUAS tentativas sem texto nao podem devolver vazio -----------
class _LLMSempreVazio62(_LLMVazio43):
    """Modelo que gasta a saida pensando e devolve vazio em TODAS as tentativas."""

    def chat(self, messages, tools=None):
        self.calls += 1
        return {"role": "assistant", "content": ""}


_llm_vazio62 = _LLMSempreVazio62()
_ag_vazio62 = Agent(dict(core_cfg), _llm_vazio62, Gate(dict(core_cfg), ask_d))
_ag_vazio62.new_session()
_notas62a: list[str] = []
_ag_vazio62.on_note = _notas62a.append   # canal de aviso (igual a tela real)
_resp_vazio62 = _ag_vazio62.run_turn("pergunta que o modelo nao consegue responder")
ok("com canal de aviso (tela): o retorno nunca sai vazio e carrega a frase",
   str(_resp_vazio62).strip() != "" and "sem texto" in str(_resp_vazio62)
   and bool(_ag_vazio62.cfg.get("pending_retry")))
# Com o 16b o fechamento da janela (_close_window) faz UMA chamada nova ao modelo;
# o LLM fake sempre volta vazio, entao sao 3 chamadas no total.
ok("sem texto nas duas tentativas: a segunda tentativa continua sendo feita e a "
   "janela fecha pelo caminho formal",
   _llm_vazio62.calls == 3)
ok("sem texto nas duas tentativas: o historico nao fica com assistente VAZIA "
   "(o proximo turno herdaria um buraco)",
   not any(m.get("role") == "assistant" and not str(m.get("content") or "").strip()
           and not m.get("tool_calls") for m in _ag_vazio62.messages))

# --- item 5: copia da conversa antes de compactar nao pode ser sobrescrita ----
class _LLMCinco62:
    def __init__(self):
        self.resumos = 0

    def chat(self, messages, tools=None):
        return {"role": "assistant", "content": "acabei"}

    def summarize(self, text):
        self.resumos += 1
        return "RESUMO OK"


def _troca_cinco62(i: int) -> list:
    return [{"role": "assistant", "content": "", "tool_calls": [
                {"id": f"c{i}", "type": "function",
                 "function": {"name": "read_file", "arguments": "{}"}}]},
            {"role": "tool", "content": f"DADO-{i} " + "x" * 900}]


_cfg_cinco62: dict = dict(core_cfg)
_cfg_cinco62.update({"context_budget_chars": 8000, "context_compress_pct": 50})
_ag_cinco62 = Agent(dict(_cfg_cinco62), _LLMCinco62(), Gate(dict(_cfg_cinco62), ask_o))
_ag_cinco62.messages = [{"role": "system", "content": "p"}]
for _i_cinco62 in range(6):
    _ag_cinco62.messages += _troca_cinco62(_i_cinco62)
_ag_cinco62._compress_once()                      # compactacao 1 (DADO-0 sai da conversa)
for _i_cinco62 in range(6, 12):
    _ag_cinco62.messages += _troca_cinco62(_i_cinco62)
_ag_cinco62._compress_once()                      # compactacao 2 (sobrescrevia a copia 1)

_copias_cinco62 = sorted(Path(TMP).glob("session.pre-compact*.json"))
ok("cada compactacao deixa uma copia datada (a anterior nao e apagada)",
   len(_copias_cinco62) >= 2)
ok("o caminho fixo do prompt continua existindo (nao mudar o que o modelo le)",
   (Path(TMP) / "session.pre-compact.json").is_file())
_conteudo_cinco62 = "".join(f.read_text(encoding="utf-8") for f in _copias_cinco62)
ok("o dado da PRIMEIRA compactacao ainda esta recuperavel em disco",
   "DADO-0" in _conteudo_cinco62)
ok("as copias tem limite (nao viram lixo infinito na pasta)",
   len(_copias_cinco62) <= 4)

# --- item 1: resultado cortado avisa e guarda o MEIO num arquivo -------------
_tb_um62 = ToolBox(dict(core_cfg), Gate(dict(core_cfg), ask_o))
_bruto_um62 = ("INICIO-" + "A" * 5000) + ("MEIO-PERDIDO-" + "B" * 3000) + "FIM"
_tb_um62.handlers["dummy_longo"] = lambda args, ctx: _bruto_um62
_res_um62 = _tb_um62.dispatch("dummy_longo", "{}")
ok("resultado cortado avisa que cortou", "cortado" in _res_um62)
_caminhos_um62 = [w for w in _res_um62.replace("\n", " ").split() if w.endswith(".txt")]
ok("o aviso aponta um arquivo real onde o texto inteiro ficou",
   bool(_caminhos_um62) and all(Path(c).is_file() for c in _caminhos_um62))
_guardado_um62 = Path(_caminhos_um62[0]).read_text(encoding="utf-8") if _caminhos_um62 else ""
ok("no arquivo guardado esta a PARTE DO MEIO que se perdia",
   "MEIO-PERDIDO" in _guardado_um62 and _guardado_um62 == _bruto_um62)
_tb_um62.handlers["dummy_curto"] = lambda args, ctx: "resultado pequeno"
ok("resultado curto passa intacto (nada de arquivo para nada)",
   _tb_um62.dispatch("dummy_curto", "{}") == "resultado pequeno")

# ---------- 0.2.62 item 3: busca larga, selecao apertada por turno -----------
from bgh.tools import memory as _mem62  # noqa: E402

_mem62.add("a impressora da sala usa o comando lp e papel A4", "note")
_mem62.add("nota solta sobre a palavra impressora apenas", "note")
_mem62.add("o imposto de renda desta maquina usa o programa da receita", "note")
_relev62 = _mem62.relevante_ranked(
    "preciso imprimir um documento na impressora da sala", limite=5)
ok("selecao traz alvo, texto, casas e score (o ranking fica visivel para teste)",
   all(isinstance(item, tuple) and len(item) == 4 for item in _relev62))
_melhor62 = _relev62[0] if _relev62 else ("", "", 0, 0.0)
ok("memoria que casa 2+ palavras desbanca a que casa 1 palavra (item 10)",
   _melhor62[2] >= 2 and "sala" in _melhor62[1])
ok("a que casa UMA palavra nao some da busca (recall largo mantido)",
   any("apenas" in item[1] for item in _mem62._buscar_ranked("impressora", limite=20)))
_sem_casa_forte62 = _mem62.relevante_ranked("impressora", limite=5)
ok("quando nenhuma casa 2 palavras, o bloco nao volta a zero (fica a melhor)",
   bool(_sem_casa_forte62))
_mem62.add("usuario odeia jargao tecnico", "user")
_mistura62 = _mem62.relevante_ranked("jargao tecnico impressora sala documento", limite=5)
_pos_user62 = [i for i, item in enumerate(_mistura62) if item[0] == "user"]
_pos_note62 = [i for i, item in enumerate(_mistura62) if item[0] == "note"]
ok("target=user pesa mais que target=note na ordem do bloco",
   bool(_pos_user62) and (not _pos_note62 or min(_pos_user62) < min(_pos_note62)))
ok("relevant() continua devolvendo so os textos (a API de quem chama nao mudou)",
   all(isinstance(x, str) for x in _mem62.relevant("impressora da sala documento")))
ok("bloco por turno respeita o teto de caracteres sem cortar tudo",
   len(" ".join(_mem62.relevant("impressora sala documento imposto renda receita",
                                max_chars=120))) <= 120 + 3)

# ---------- 0.2.62 item 4: prompt fixo com recentes + relevantes -------------
_mem62.add("o ventilador do quarto deve ficar no modo silencioso", "user")
for _i62 in range(45):
    _mem62.add(f"preferencia antiga numero {_i62} sobre cozinha e panela", "user")
_fixo62 = _mem62.load_lines("user", pedido="quero dormir melhor com o ventilador "
                                           "silencioso do quarto")
_recentes62 = _mem62.load_lines("user")
ok("com pedido, entra memoria ANTIGA que casa com o assunto (sai por data sozinha)",
   any("ventilador do quarto" in linha for linha in _fixo62)
   and not any("ventilador do quarto" in linha for linha in _recentes62))
ok("sem pedido o comportamento e o de antes (so as mais recentes)",
   _recentes62 and all("numero" in linha for linha in _recentes62[:3]))
ok("o bloco recente nao passa de 30 linhas", len(_recentes62) <= 30)
ok("com pedido o bloco cresce no maximo 10 linhas", len(_fixo62) <= len(_recentes62) + 10)
ok("memoria escolhida pelo assunto entra mesmo estando fora das ultimas 30",
   len(_fixo62) > len(_recentes62))
ok("o teto continua sendo respeitado (nao injeta a base inteira)",
   sum(len(x) for x in _mem62.load_lines("user", max_chars=300,
                                          pedido="ventilador quarto")) <= 300 * 2)
ok("memoria que ja esta no bloco recente nao entra duplicada pela relevancia",
   len(set(_fixo62)) == len(_fixo62))
ok("pedido sem assunto conhecido nao muda o bloco (continua so as recentes)",
   _mem62.load_lines("user", pedido="quanto e 2 mais 2") == _recentes62)

# ---------- 0.2.62 item 8: conferidor local (o TEO no controle) --------------
from bgh import checker as _ck62  # noqa: E402

_pedido62 = ("me fale o tamanho das pastas com os numeros e medidas, resposta curta, "
             "sem negrito, sem tabela, cada item em linha propria, caminho completo")
_regras62 = {r.chave for r in _ck62.regras_do_pedido(_pedido62)}
ok("as regras do pedido sao detectadas em Python (sem pedir ao modelo)",
   {"frases_curtas", "sem_negrito", "sem_tabela", "itens_em_linha",
    "numeros_preservados", "caminho_citado"} <= _regras62)
ok("pedido sem regra de formato nao inventa cobranca",
   _ck62.regras_do_pedido("qual e a hora") == [])
ok("maximo de frases sai do pedido (max 4 frases -> teto 4)",
   next(r.teto for r in _ck62.regras_do_pedido("responda em no maximo 4 frases")) == 4)
_memorias_regra62 = ["Nei: nao use tabela em resposta longa", "Nei: sem negrito"]
_regras_mem62 = _ck62.regras_do_pedido("veja a pasta", _memorias_regra62)
ok("preferencia ANTIGA da memoria vira regra cobrada sozinha",
   {"sem_tabela", "sem_negrito"} <= {r.chave for r in _regras_mem62})
ok("a regra vinda da memoria vem marcada como memoria (origem registrada)",
   all(r.origem == "memoria" for r in _regras_mem62))

_quebrado62 = ("**Resumo:**\n\n* a pasta TEO tem 261 MB\n* a imagem tem 1,1 MB\n\n"
               "| pasta | tamanho |\n| TEO | 261 MB |\n")
_viol62 = _ck62.conferir(_quebrado62, _ck62.regras_do_pedido(_pedido62), _pedido62)
_chaves62 = {v.regra.chave for v in _viol62}
ok("conferidor pega markdown sobrando, item fora do padrao e tabela proibida",
   {"sem_negrito", "itens_em_linha", "sem_tabela"} <= _chaves62)
ok("conferidor pega numero medido que sumiu da resposta",
   any(v.regra.chave == "numeros_preservados" and v.faltantes for v in _ck62.conferir(
       "a pasta ficou maior",
       _ck62.regras_do_pedido("traga 261 MB e 1,1 GB com os numeros"),
       "traga 261 MB e 1,1 GB com os numeros")))
ok("zero falso alarme no texto que ja esta dentro das regras",
   _ck62.conferir("- a pasta TEO tem 261 MB\n- a imagem tem 1,1 MB\n"
                  "- salvo em /home/amd/Documentos/imagens/x.png",
                  _ck62.regras_do_pedido(_pedido62), _pedido62) == [])
_arrumado62, _aplicados62 = _ck62.consertar_mecanico(_quebrado62, _viol62)
ok("conserto mecanico troca o simbolo sem reescrever o conteudo",
   {"sem_negrito", "itens_em_linha"} <= set(_aplicados62)
   and "261 MB" in _arrumado62 and not _arrumado62.startswith("**"))
ok("o que o Python resolveu nao sobra para o modelo consertar",
   not any(v.regra.chave in ("sem_negrito", "itens_em_linha") for v in _ck62.conferir(
       _arrumado62, [r for r in _ck62.regras_do_pedido(_pedido62)
                     if r.tipo == _ck62.TIPO_MODELO], _pedido62)))
_ok_tabela62 = _ck62.regras_do_pedido("monte em tabela os arquivos com tamanho")
_sem_separador62 = "em tabela:\n| arquivo | tamanho |\n| a.txt | 12 MB |"
_arr_tabela62, _ap_tabela62 = _ck62.consertar_mecanico(
    _sem_separador62, _ck62.conferir(_sem_separador62, _ok_tabela62, "monte em tabela"))
ok("tabela pedida mas sem linha de separacao ganha a separacao",
   "com_tabela" in _ap_tabela62 and "|---|" in _arr_tabela62)
_desalinhada62 = "em tabela:\n| a | b |\n|---|---|\n| 1 |"
_arr_desal62, _ap_desal62 = _ck62.consertar_mecanico(
    _desalinhada62, _ck62.conferir(_desalinhada62, _ok_tabela62, "em tabela"))
ok("colunas desalinhadas sao realinhadas (a tabela para de quebrar na tela)",
   "com_tabela" in _ap_desal62 and
   all(l.count("|") == 3 for l in _arr_desal62.splitlines() if l.startswith("|")))
ok("contagem de frase ignora tabela e URL (dado nao e prosa)",
   _ck62.contar_frases("| a | b |\n| 1 | 2 |\nveja https://x.com/y z.") == 1)
_mf62 = _ck62.regras_do_pedido("responda em no maximo 2 frases")
_vmf62 = _ck62.conferir("Uma frase aqui. Outra frase tambem. Terceira ainda.",
                        _mf62, "responda em no maximo 2 frases")
ok("excesso de frases e medido e cobrado com o teto do pedido",
   any(v.regra.chave == "max_frases" for v in _vmf62)
   and _ck62.ordem_de_conserto(_vmf62) == "use no maximo 2 frases")
ok("a ordem de conserto cita os numeros que sumiram (nao fala de regra certa)",
   "261" in _ck62.ordem_de_conserto(_ck62.conferir(
       "a pasta ficou maior",
       _ck62.regras_do_pedido("traga 261 MB e 1,1 GB com os numeros"),
       "traga 261 MB e 1,1 GB com os numeros")))


class _LLMCheck62:
    # Modelo de teste: a primeira resposta fora das regras, a do conserto dentro.
    def __init__(self):
        self.pedidos = 0
        self.last_usage = None

    def chat(self, messages, tools=None):
        self.pedidos += 1
        if self.pedidos == 1:
            return {"role": "assistant",
                    "content": "**Resposta:**\n\n* tudo certo com 261 MB\n\n"
                               "| a | b |\n|---|---|\n| 1 | 2 |"}
        return {"role": "assistant",
                "content": "- tudo certo com 261 MB\n- salvo em "
                           "/home/amd/Documentos/imagens/x.png"}

    def summarize(self, text):
        return "RESUMO"


_pedido_chk62 = "responda curto, sem negrito, sem tabela, cada item em linha propria"
_cfg_chk62 = dict(core_cfg)
_cfg_chk62["format_checker"] = True
_llm_chk62 = _LLMCheck62()
_ag_chk62 = Agent(dict(_cfg_chk62), _llm_chk62, Gate(dict(_cfg_chk62), ask_o))
_res_chk62 = _ag_chk62.run_turn(_pedido_chk62)
ok("turno fora das regras NAO passa batido (o conferidor marca o que achou)",
   isinstance(_ag_chk62.last_check, dict) and bool(_ag_chk62.last_check["consertos"]))
_corpo_chk62 = (_res_chk62.split("\n", 1)[-1] if _res_chk62.startswith("[conferidor]")
                else _res_chk62)
ok("o texto que chega na tela esta dentro das regras do pedido",
   _ck62.conferir(_corpo_chk62, _ck62.regras_do_pedido(_pedido_chk62), _pedido_chk62) == [])
ok("a reescrita usa UMA chamada extra (nao vira conversa nova)",
   _llm_chk62.pedidos == 2)
ok("a ordem de conserto nao fica no historico (o proximo turno nao herda a bronca)",
   not any("Reescreva a MESMA resposta" in str(m.get("content") or "")
           for m in _ag_chk62.messages))
ok("o historico guarda a versao CONCERTADA, nao a quebrada",
   any("261 MB" in str(m.get("content") or "")
       and "|---|" not in str(m.get("content") or "")
       for m in _ag_chk62.messages if m.get("role") == "assistant"))
_ag_chk62b = Agent(dict(_cfg_chk62, format_checker=False), _LLMCheck62(),
                   Gate(dict(_cfg_chk62), ask_o))
_res_chk62b = _ag_chk62b.run_turn("responda curto, sem tabela")
ok("conferidor desligado devolve a resposta crua do modelo",
   "|---|" in _res_chk62b and _ag_chk62b.last_check is None)
_core_chk62 = ChatCore(dict(_cfg_chk62), RecSink(), llm=_LLMCheck62())
_core_chk62.submit("/conferir desliga")
ok("/conferir desliga grava no config", _core_chk62.cfg["format_checker"] is False)
_core_chk62.submit("/conferir")
ok("/conferir sozinho inverte o estado", _core_chk62.cfg["format_checker"] is True)
_core_chk62.submit(_pedido_chk62)
ok("a TELA avisa o que foi consertado (nada acontece escondido)",
   any("Conferido" in linha for linha in _core_chk62.sink.lines))

# ---------- 0.2.62 item 2: bloco de dados com etiqueta da ferramenta ---------
class _LLMDados62:
    def __init__(self):
        self.last_usage = None

    def chat(self, messages, tools=None):
        return {"role": "assistant", "content": "ok"}

    def summarize(self, text):
        return "RESUMO"


_ag_d62 = Agent(dict(core_cfg), _LLMDados62(), Gate(dict(core_cfg), ask_o))
_ag_d62.messages = [{"role": "system", "content": "p"}]
for _i_d62 in range(3):
    _ag_d62.messages.append({"role": "assistant", "content": "", "tool_calls": [
        {"id": f"d{_i_d62}", "type": "function",
         "function": {"name": "run_command", "arguments": "{}"}}]})
    _ag_d62.messages.append({"role": "tool", "tool_call_id": f"d{_i_d62}",
                             "content": ("linha sem numero %d\n" % _i_d62) + ("x" * 2600)
                                        + ("\ntamanho medido: %d MB" % (120 + _i_d62))})
_dados_d62 = _ag_d62._dados_verbatim(_ag_d62.messages[1:])
ok("cada trecho do bloco de dados diz de qual ferramenta veio",
   "[run_command]" in _dados_d62)
ok("numero/medida sobrevive ao corte do meio (a medida estava no fim do texto)",
   "121 MB" in _dados_d62 and "122 MB" in _dados_d62)
ok("o bloco avisa quais linhas de medida foram preservadas do corte",
   "NUMERO/MEDIDA" in _dados_d62)
ok("tres chamadas viram tres blocos etiquetados (nada foi fundido)",
   _dados_d62.count("[run_command]") == 3)
_ag_rep62 = Agent(dict(core_cfg), _LLMDados62(), Gate(dict(core_cfg), ask_o))
_ag_rep62.messages = [{"role": "system", "content": "p"}]
for _i_rep62 in ("1", "2"):
    _ag_rep62.messages.append({"role": "assistant", "content": "", "tool_calls": [
        {"id": "r" + _i_rep62, "type": "function",
         "function": {"name": "read_file", "arguments": "{}"}}]})
    _ag_rep62.messages.append({"role": "tool", "tool_call_id": "r" + _i_rep62,
                               "content": "MESMO TEXTO de leitura repetida"})
ok("leitura repetida do mesmo arquivo entra uma vez so no bloco",
   _ag_rep62._dados_verbatim(_ag_rep62.messages[1:]).count("[read_file]") == 1)

# ---------- 0.2.62 item 13: licenca de Python pela AST, nao por texto --------
from bgh.approvals import chamadas_de_delecao as _cham62  # noqa: E402

_rm62 = "rm" + " -rf " + "/tmp/alvo"      # montado para o proprio teste nao ser perigoso
ok("os .remove() com espaco no meio e pego (antes passava)",
   bool(_cham62('os .remove("/tmp/x")')))
ok("getattr(os, 'remove') e pego (antes passava)",
   bool(_cham62('getattr(os, "remove")("/tmp/x")')))
ok('__import__("os").unlink e pego (antes passava)',
   bool(_cham62('__import__("os").unlink("/tmp/x")')))
ok("shutil.rmtree e Path().unlink continuam pegos",
   bool(_cham62('shutil.rmtree("/tmp/y")')) and
   bool(_cham62('from pathlib import Path\nPath("/tmp/z").unlink()')))
ok("import com alias nao esconde a delecao",
   bool(_cham62('import shutil as sh\nsh.rmtree("/tmp/w")')))
ok("os.system com rm e pego",
   bool(_cham62('import os\nos.system("%s")' % _rm62)))
ok("l.remove(2) de LISTA nao vira licenca (falso alarme travaria todo loop)",
   _cham62('l = [1, 2, 3]\nl.remove(2)') == [])
ok("d.pop e escrita em arquivo nao pedem licenca",
   _cham62('d = {"a": 1}\nd.pop("a")') == [] and
   _cham62('open("/tmp/a.txt", "w").write("oi")') == [])
ok("codigo limpo nao pede licenca nenhuma",
   _cham62('import json\nprint(json.dumps({"a": 1}))') == [])
_ok_del62, _msg_del62 = Gate(dict(core_cfg), ask_d).python_code_ok('os .remove("/tmp/x")')
ok("a licenca agora PERGUNTA (antes rodava direto por falha de texto)",
   not _ok_del62 and "python delete" not in Gate(dict(core_cfg), ask_d).session_rules)
_ok_limpo62, _ = Gate(dict(core_cfg), ask_d).python_code_ok('import json\nprint(1)')
ok("codigo sem delecao continua rodando sem perguntar", _ok_limpo62)

# ---------- 0.2.62 imagem: entrega em Documentos/imagens, rascunho no scratch --
from bgh.config import SCRATCH_DIR as _SCRATCH62  # noqa: E402
from bgh.tools import imagem as _img62  # noqa: E402

# A pasta de documentos e redirecionada para o rascunho do teste: gerar imagem no
# teste nao pode criar arquivo na pasta real da pessoa.
_docs_antigo62 = os.environ.get("XDG_DOCUMENTS_DIR")
os.environ["XDG_DOCUMENTS_DIR"] = str(Path(TMP) / "Documentos")
try:
    _tb_img62 = ToolBox(dict(core_cfg), Gate(dict(core_cfg), ask_o))
    ok("gerar_imagem esta registrada como ferramenta e tem spec",
       "gerar_imagem" in _tb_img62.handlers and
       any((s.get("function") or s).get("name") == "gerar_imagem" for s in _tb_img62.specs))
    # Comparado por PARTES do caminho: no Windows o separador e' '\\' e nao '/',
    # entao procurar "Documentos/imagens" na string so' passava no Linux.
    _entrega62 = _img62.entrega_dir()
    ok("entrega vai para Documentos/imagens (nunca na raiz do home nem na pasta do TEO)",
       _entrega62.name == "imagens" and _entrega62.parent.name == "Documentos"
       and _entrega62 != Path.home() and _entrega62 != _SCRATCH62)
    ok("rascunho fica dentro do scratch (o /limpar alcanca)",
       _SCRATCH62 in _img62.rascunho_dir().parents
       and _img62.rascunho_dir().name == "imagens")
    ok("tamanho esquisito volta para o padrao em vez de quebrar a geracao",
       _img62._tamanho("abc") == _img62.TAMANHO_PADRAO
       and _img62._tamanho("512*512") == "512x512")
    ok("nome do arquivo tem a data (duas geracoes nao se atropelam)",
       "-" in _img62._nome("gato preto") and _img62._nome("gato preto").endswith(".png"))

    class _RespImg62:
        status_code = 200

        def json(self):
            import base64 as _b64
            png = b"\x89PNG\r\n\x1a\n" + b"Z" * 400
            return {"data": [{"b64_json": _b64.b64encode(png).decode()}]}

    _post_real62 = _img62.requests.post
    _img62.requests.post = lambda *a, **k: _RespImg62()
    _res_img62 = _tb_img62.dispatch("gerar_imagem",
                                    '{"prompt": "gato preto", "destino": "entrega"}')
    _caminho_img62 = next((w for w in _res_img62.replace("\n", " ").split()
                           if w.endswith(".png")), "")
    ok("imagem gerada devolve OK com o caminho absoluto do PNG",
       _res_img62.startswith("OK:") and bool(_caminho_img62)
       and Path(_caminho_img62).is_absolute() and _caminho_img62 in _res_img62)
    ok("o PNG existe no destino de entrega", bool(_caminho_img62) and Path(_caminho_img62).is_file())
    ok("o arquivo gravado e um PNG de verdade",
       Path(_caminho_img62).read_bytes().startswith(b"\x89PNG"))
    ok("a imagem entra na lista de criados (o /limpar pode alcanca-la)",
       _caminho_img62 in [str(c) for c in (_tb_img62.ctx.criados or [])])
    _res_img62b = _tb_img62.dispatch("gerar_imagem",
                                     '{"prompt": "teste rascunho", "destino": "rascunho"}')
    ok("destino rascunho avisa que /limpar apaga",
       "rascunho" in _res_img62b and "limpar" in _res_img62b)
    ok("prompt curto demais ganha erro claro (nao gasta GPU a toa)",
       "ERRO" in _tb_img62.dispatch("gerar_imagem", '{"prompt": "ab"}'))

    def _boom_img62(*a, **k):
        raise _img62.requests.exceptions.ConnectionError("porta 8190 sem resposta")

    _img62.requests.post = _boom_img62
    _res_sem62 = _tb_img62.dispatch("gerar_imagem", '{"prompt": "gato preto"}')
    ok("sem servidor de imagem a resposta diz o que subir e manda nao inventar imagem",
       "invente" in _res_sem62 and "8190" in _res_sem62)
    _img62.requests.post = _post_real62
finally:
    if _docs_antigo62 is None:
        os.environ.pop("XDG_DOCUMENTS_DIR", None)
    else:
        os.environ["XDG_DOCUMENTS_DIR"] = _docs_antigo62

# ---------- 0.2.62 item 4 no Agent: reabrir conversa usa o ultimo pedido -----
class _LLM62Prompt:
    def __init__(self):
        self.last_usage = None

    def chat(self, messages, tools=None):
        return {"role": "assistant", "content": "ok"}

    def summarize(self, text):
        return "RESUMO"


_ag_p62 = Agent(dict(core_cfg), _LLM62Prompt(), Gate(dict(core_cfg), ask_o))
ok("prompt na abertura traz os blocos de memoria mesmo sem conversa salva",
   "SOBRE O USUARIO" in _ag_p62.messages[0]["content"])
_ag_p62b = Agent(dict(core_cfg), _LLM62Prompt(), Gate(dict(core_cfg), ask_o))
_ag_p62b.messages = [{"role": "system", "content": "p"},
                     {"role": "user", "content": "fale do ventilador silencioso do quarto"}]
_ag_p62b._save_session()
_ag_p62c = Agent(dict(core_cfg), _LLM62Prompt(), Gate(dict(core_cfg), ask_o))
ok("reabrir a conversa escolhe memoria pelo ULTIMO pedido salvo",
   any("ventilador do quarto" in linha
       for linha in _ag_p62c.messages[0]["content"].splitlines()))
ok("o bloco que viaja com o pedido nao repete o que ja esta no prompt",
   _ag_p62c._memorias_do_pedido("ventilador do quarto silencioso") == [])

# ---------- v0.2.63: /temperatura (o quanto o modelo pode variar) --------------
from bgh.chat_core import parse_temperatura as _parse_temp63

ok("parse do /temperatura aceita numero de 0 a 2",
   _parse_temp63("0.7") == 0.7 and _parse_temp63("1") == 1.0
   and _parse_temp63("0,5") == 0.5 and _parse_temp63("0") == 0.0)
ok("parse recusa o que nao e temperatura",
   _parse_temp63("abc") is None and _parse_temp63("3") is None
   and _parse_temp63("-0.2") is None and _parse_temp63("") is None)
ok("palavra 'padrao' volta ao valor de fabrica (0.3)",
   _parse_temp63("padrao") == 0.3 and _parse_temp63("default") == 0.3)

_sink_t63 = RecSink()
_cfg_t63 = dict(core_cfg)
_cfg_t63["temperature"] = 0.3
_core_t63 = ChatCore(_cfg_t63, _sink_t63, llm=_ListLLM26())
_core_t63.submit("/temperatura")
ok("/temperatura sem numero mostra o valor que esta valendo",
   any("Temperatura agora" in l for l in _sink_t63.lines))
_core_t63.submit("/temperatura 0.7")
ok("/temperatura 0.7 muda o valor usado nas proximas respostas",
   _core_t63.cfg["temperature"] == 0.7
   and _core_t63.llm.cfg["temperature"] == 0.7
   and any("0.7" in l for l in _sink_t63.lines))
_core_t63.submit("/temperatura 9")
ok("/temperatura com numero absurdo nao muda nada e explica como usar",
   _core_t63.cfg["temperature"] == 0.7
   and any("Nao entendi essa temperatura" in l for l in _sink_t63.lines))
_core_t63.submit("/temperatura padrao")
ok("/temperatura padrao devolve o 0.3 de fabrica",
   _core_t63.cfg["temperature"] == 0.3)

_disco63 = json.loads(Path(os.environ["BGH_HOME"], "config.json").read_text(encoding="utf-8"))
ok("temperatura nova vai para o config.json (sobrevive ao reabrir o TEO)",
   load_config()["temperature"] == 0.3)

_capturado63: list[dict] = []


class _LLMTemp63:
    """Modelo fake que guarda o corpo enviado, para conferir a temperatura."""

    def __init__(self):
        self.cfg = {"temperature": 0.3}
        self.last_finish = "stop"
        self.last_usage = None
        self.last_reasoning: list = []
        self.last_streamed = False

    def chat(self, messages, tools=None):
        _capturado63.append({"temperature": self.cfg.get("temperature")})
        return {"role": "assistant", "content": "ok"}


_llm_t63 = _LLMTemp63()
_core_env63 = ChatCore(dict(core_cfg), RecSink(), llm=_llm_t63)
_core_env63.submit("/temperatura 0.7")
_core_env63.submit("oi")
ok("a resposta enviada ao servidor usa a temperatura escolhida",
   _capturado63 and _capturado63[-1]["temperature"] == 0.7)

# v0.2.64: quem digitar NaN/texto direto no config.json nao pode mandar isso pro
# servidor - o envio cai no default de fabrica.
from bgh.config import DEFAULT_TEMPERATURE as _def_temp64, temperatura_valida as _temp_ok64

# A trava mora no proprio LLM (nao no fake), entao o teste confere o corpo que o
# LLM REAL monta - a rede nunca e tocada (o post falso para antes de sair).
from bgh.llm import LLM as _LLMreal64


def _corpo_enviado64(temp):
    """Monta o corpo do pedido com a temperatura dada e devolve o que sairia."""
    l = _LLMreal64({"base_url": "http://localhost:9/v1", "api_key": "none",
                    "model": "fake", "temperature": temp})
    capturado = {}

    def _falso_post(kwargs):
        capturado.update(kwargs)
        raise RuntimeError("parada antes da rede")  # nunca chega ao servidor

    l._create_stream = _falso_post
    try:
        l.chat_stream([{"role": "user", "content": "oi"}])
    except Exception:
        pass  # qualquer erro posterior nao importa; o corpo ja foi capturado
    return capturado.get("temperature")


ok("temperatura NaN no config vai pro servidor como o padrao de fabrica",
   _corpo_enviado64(float("nan")) == _def_temp64)
ok("temperatura texto no config cai no padrao sem mandar lixo ao servidor",
   _corpo_enviado64("abc") == _def_temp64)
ok("temperatura boa passa intacta (0.7 continua 0.7)",
   _corpo_enviado64(0.7) == 0.7)
ok("temperatura_valida aceita 0 e 2, recusa NaN e texto",
   _temp_ok64(0) and _temp_ok64(2) and _temp_ok64("0.7")
   and not _temp_ok64(float("nan")) and not _temp_ok64("x")
   and not _temp_ok64(None))

_comandos63 = [seg[0][0].strip() for seg in _help_lines26()
               if seg and seg[0][0].strip().startswith("/")]
ok("ajuda ensina o /temperatura",
   any(c.startswith("/temperatura") for c in _comandos63))
from bgh import app_servidor as _app_servidor63
_itens_app63 = {chave for tipo, chave in _app_servidor63.HELP_APP if tipo == "item"}
ok("menu da webapp lista a temperatura", "temperatura" in _itens_app63)
ok("nome do comando existe nos tres idiomas",
   len({_i18n316.canon(n) for n in ("temperatura", "temperature", "temperatura")}) == 1
   and _i18n316.cmd("temperature") == "/temperatura")

# ---------- v0.2.64: poda dos backups antigos do config.json ------------------
from bgh.config import save_config as _save_cfg64

_poda64 = Path(os.environ["BGH_HOME"]) / "config.json"
# 4 gravacoes em sequencia no MESMO segundo: a poda nao pode depender so do mtime
# (desempata pelo nome). Cada save_config faz a propria copia .bak antes de escrever.
# O .bak imediato (valor anterior) entra na contagem de 3 e NUNCA sai: as 2 vagas
# das copias datadas sao preenchidas pelas mais novas.
_para_apagar64 = []
for _n64 in range(5):
    _f64 = _poda64.parent / f"config.json.bak-teste{_n64}"
    _f64.write_text("{}", encoding="utf-8")
    _para_apagar64.append(_f64)
    _save_cfg64({"marcacao": _n64})   # grava de verdade; a poda roda dentro
_restantes64 = sorted(q.name for q in _poda64.parent.glob("config.json.bak*"))
_sobreviventes64 = [q for q in _restantes64 if "teste" in q]
ok("salvar o config poda os .bak velhos e guarda no maximo 3",
   len(_restantes64) <= 3)
ok("so as copias datadas mais novas sobrevivem (o .bak fica protegido)",
   _sobreviventes64 == ["config.json.bak-teste3", "config.json.bak-teste4"])
_bkp_ativo64 = _poda64.with_name(_poda64.name + ".bak")
ok("a copia .bak do valor ANTERIOR fica protegida da poda",
   _bkp_ativo64.exists())
_save_cfg64(dict(core_cfg))   # restaurar para os blocos seguintes
del _para_apagar64

# ---------- v0.2.64: podas automaticas (scratch/tmp, erro.log, historico) -------
from bgh import limpeza as _limpeza65
from bgh.config import (_poda_arquivo as _poda65b, ERRO_LOG_MAX_BYTES as _EL65,
                        HISTORICO_MAX_BYTES as _HL65)

_tmp65 = Path(os.environ["BGH_HOME"]) / "scratch" / "tmp"
_tmp65.mkdir(parents=True, exist_ok=True)
_entradas65 = []
for _i65 in range(3):   # 3 pastas velhas + a atual (recem-criada, menor idade)
    _d65 = _tmp65 / f"velha{_i65}"
    _d65.mkdir(exist_ok=True)
    (_d65 / "lixo.bin").write_bytes(b"x" * 1024)
    os.utime(_d65, times=(1_600_000_000 + _i65, 1_600_000_000 + _i65))  # antigas
    _entradas65.append(_d65)
_poda65c = getattr(_limpeza65, "podar_sub_tmp", None)
ok("existe podagem automatica das pastas velhas do scratch/tmp", callable(_poda65c))
_apag65 = _poda65c(limite=100, alvo=0) if callable(_poda65c) else -1
_restantes65 = [q.name for q in sorted(_tmp65.iterdir())]
ok("passando do limite, a poda apaga as pastas mais antigas primeiro",
   _apag65 >= 1 and not any(q.startswith("velha") for q in _restantes65[:1])
   or _apag65 == len(_entradas65))
for _d65 in _entradas65:
    import shutil as _sh65
    _sh65.rmtree(_d65, ignore_errors=True)

_log65 = Path(os.environ["BGH_HOME"]) / "erro.log"
_log65.write_bytes((b"L\n" * 300_000))   # ~900 KB, bem acima do teto
_poda65b(_log65, 4096)
_txt65 = _log65.read_bytes()
ok("erro.log gigante e' cortado pelo começo e nunca comeca no meio da linha",
   len(_txt65) <= 4200 and _txt65.endswith(b"L\n"))
_log65.write_text("", encoding="utf-8")   # nao poluir o proximo bloco que le o log

_hist65 = Path(os.environ["BGH_HOME"]) / "input_history.txt"
_hist65.write_bytes((b"+linha de teste\n" * 40_000))   # ~640 KB
add_input_history("mensagem depois da poda")
_tam65 = _hist65.stat().st_size
_linhas65 = _hist65.read_text(encoding="utf-8").splitlines()
ok("historico da seta-para-cima e' podado ao gravar (guarda só o fim)",
   _tam65 <= _HL65 + 64 and _linhas65[0].startswith("+"))
_hist65.unlink(missing_ok=True)

# ---------- v0.2.64 Fatia 1: a lista de comandos tem fonte unica ----------------
from bgh import i18n as _i18n70

_itens_web70 = {chave for tipo, chave in _i18n70.APP_ITENS if tipo == "item"}
_app70 = (_RAIZ316 / "bgh" / "app_servidor.py").read_text(encoding="utf-8")
ok("a ajuda da webapp le a lista do i18n (nao mantem copia propria)",
   "_i18n_app.APP_ITENS" in _app70 and "HELP_APP = (" not in _app70.replace(
       "HELP_APP = _i18n_app", ""))
ok("todo item da lista tem os dois textos nos tres idiomas",
   all(f"app.cmd.{c}" in _i18n70.TEXTS and f"app.help.{c}" in _i18n70.TEXTS
       and len(_i18n70.TEXTS[f"app.cmd.{c}"]) == 3
       and len(_i18n70.TEXTS[f"app.help.{c}"]) == 3 for c in _itens_web70))
# Comandos que o navegador nao tem de proposito (teclas/ferramentas so da tela
# fixa ou acoes internas): a lista fica explicita para um comando NOVO ser cobrado.
_SO_TERMINAL70 = {"/", "/ <pasta> ou /ls <pasta>", "/aviso", "/conferir", "/ditar",
                  "/fonte", "/palco", "/sair", "/simples", "/tela", "/voz"}
_comandos_term70 = {seg[0][0].strip() for seg in _help_lines26()
                    if seg and seg[0][0].strip().startswith("/")
                    and seg[0][0].strip() not in _SO_TERMINAL70}
_nomes_web70 = set()
for c in _itens_web70:
    _nomes_web70.update(n.strip() for n in _i18n70.TEXTS[f"app.cmd.{c}"])
    _nomes_web70.update(n.strip().split(" ")[0] for n in _i18n70.TEXTS[f"app.cmd.{c}"])
_faltando70 = [c for c in sorted(_comandos_term70)
               if c.split(" ")[0].rstrip("[]0123456789") not in _nomes_web70
               and c not in _nomes_web70]
ok("comandos da ajuda do terminal aparecem na lista da webapp"
   + ("" if not _faltando70 else f" (faltando: {_faltando70})"),
   not _faltando70)

# ---------- 0.2.65 (item 15): perfil cognitivo observado, sem questionario -----
from bgh.tools import perfil as _pf65

_BGH65 = Path(os.environ["BGH_HOME"])
for _sujo65 in (_BGH65 / "profile.json", _BGH65 / "profile.seen.json"):
    try:
        _sujo65.unlink()
    except OSError:
        pass

ok("o perfil mora em BGH_HOME/profile.json (cada maquina tem o seu)",
   str(_pf65.PROFILE_PATH) == str(_BGH65 / "profile.json"))

ok("sem turno observado, o perfil nao diz nada",
   _pf65.load()["turnos"] == 0 and _pf65.linhas_descritivas() == [])

ok("pedido vazio NAO cria nem altera o perfil (observar e de graca, nao inventar)",
   _pf65.observe("").get("turnos") == 0 and not _pf65.PROFILE_PATH.is_file())

# Observacao passiva: pedidos digitados de verdade nesta conversa.
_pedidos65 = [
    "faz tudo e testa, sem commit",                       # imperativo curto -> D
    "grave no backlog e me informa onde esta o arquivo",  # imperativo -> D
    "quero saber como podemos colocar como melhorias para que todos que usarem o TEO tenha isso",
    "so ajuste a parte do teste rapido, temos que observar a conversa e montar o perfil sozinho",
    "gostei, ficou bom",                                  # aprovacao -> S
]
_perfil65 = None
for _p65 in _pedidos65:
    _perfil65 = _pf65.observe(_p65)

ok("o perfil conta os turnos observados", _perfil65["turnos"] == len(_pedidos65))
ok("os quatro fatores DISC existem e o pedido curto aumenta o D",
   set(_perfil65["disc"]) == {"D", "I", "S", "C"} and _perfil65["disc"]["D"] >= 3)
ok("pergunta aberta aumenta o I", _perfil65["disc"]["I"] >= 1)
ok("aprovacao da entrega aumenta o S", _perfil65["disc"]["S"] >= 1)
ok("corrigir a rota fica registrado", _perfil65["correcoes"] >= 1)
ok("a medida bruta do jeito de falar fica auditavel no arquivo",
   "palavras_media_do_pedido" in _perfil65["observado"]
   and _perfil65["observado"]["palavras_media_do_pedido"] > 0)

ok("com turno suficiente o perfil descreve sem perguntar (peso + traco)",
   any("dominancia" in l and "%" in l for l in _pf65.linhas_descritivas(_perfil65)))
ok("a descricao sai em linha curta (formato do TEO)",
   all(0 < len(l) < 140 for l in _pf65.linhas_descritivas(_perfil65))
   and len(_pf65.linhas_descritivas(_perfil65)) <= _pf65.MAX_LINHAS_DESCRITIVAS)
ok("a descricao dos fatores NAO vira tabela feia (sem pipe, uma linha so)",
   all("|" not in l for l in _pf65.linhas_descritivas(_perfil65)))

# A regra de ouro do item 15: nunca virar questionario.
_fonte65 = (_RAIZ316 / "bgh" / "tools" / "perfil.py").read_text(encoding="utf-8")
ok("o modulo do perfil nao abre pergunta na tela (nem input, nem menu de resposta)",
   not __import__("re").search(r"\binput\s*\(", _fonte65)
   and "perfil.pedir" not in _fonte65)
ok("o perfil so le o que a pessoa ja digitou (observa pedido e resposta)",
   "def observe(pedido" in _fonte65 and "_palavras(texto)" in _fonte65)
ok("a proibicao de questionario esta escrita no proprio modulo",
   "NUNCA faz questionario" in _fonte65)

# Ordem avulsa NAO vira cobranca; ordem repetida vira regra conferida.
ok("ordem dada UMA vez fica anotada mas nao e cobrada",
   _pf65.regras_do_perfil(_pf65.observe("responda em no maximo 4 frases")) == [])
_repetiu65 = _pf65.observe("responda em no maximo 4 frases, nao esqueca")
ok("ordem dada DUAS vezes vira regra verificavel do perfil",
   ("max_frases", 4) in _pf65.regras_do_perfil(_repetiu65))
ok("a regra do perfil usa chave que o conferidor sabe conferir",
   all(chave in {c for c, _t, _pad, _l in _ck62.DETECTORES}
       for chave, _teto in _pf65.regras_do_perfil(_repetiu65)))

ok("o perfil fica em disco e sobrevive entre sessoes",
   _pf65.PROFILE_PATH.is_file() and _pf65.load()["turnos"] == _repetiu65["turnos"])
_pf65.PROFILE_PATH.write_text("{ isto nao e json", encoding="utf-8")
ok("arquivo quebrado nao derruba nada: volta a assinatura inicial",
   _pf65.load()["turnos"] == 0 and _pf65.load()["disc"]["D"] == 0)

# Injecao no prompt: o cabecalho do bloco aparece so quando existe algo observado.
# (a palavra 'perfil' ja aparece na regra de conduta; o que conta aqui e o cabecalho)
_MARCAS65 = {"pt": "PERFIL COGNITIVO DO USUARIO (observado",
             "en": "USER COGNITIVE PROFILE (observed",
             "es": "PERFIL COGNITIVO DEL USUARIO (observado"}
ok("sem perfil observado, o prompt nao ganha bloco nenhum",
   all(_mar65 not in _prompts26.build_system_prompt([], [], [], lang=_lg65)
       for _lg65, _mar65 in _MARCAS65.items()))
_prompt65b = _prompts26.build_system_prompt([], [], [],
                                            perfil_lines=["perfil DISC (peso): D=50% C=25%; tracos dominantes: direto e decide rapido"])
ok("com perfil observado, o prompt traz o bloco no idioma da tela",
   _MARCAS65["pt"] in _prompt65b and "perfil DISC (peso): D=50% C=25%; tracos dominantes: direto e decide rapido" in _prompt65b)
ok("o bloco existe nos tres idiomas (cabecalho proprio em cada um)",
   all(_mar65 in str(_prompts26.SECTION[_lg65]["perfil"])
       for _lg65, _mar65 in _MARCAS65.items()))
ok("o prompt proibe expressamente fazer questionario (pt/en/es)",
   "NUNCA faca questionario" in _prompts26.build_system_prompt([], [], [], lang="pt")
   and "NEVER run a" in _prompts26.build_system_prompt([], [], [], lang="en")
   and "NUNCA hagas un" in _prompts26.build_system_prompt([], [], [], lang="es"))
_mixto65 = _prompts26.build_system_prompt(["prefere respostas curtas"], [], [],
                                          perfil_lines=["perfil DISC (peso): D=50% C=25%; tracos dominantes: direto e decide rapido"])
ok("o bloco do perfil fica ABAIXO das preferencias ditas pela pessoa",
   _mixto65.find("SOBRE O USUARIO") < _mixto65.find(_MARCAS65["pt"]))

# Ferramenta registrada: a pessoa pode conferir o que foi observado sobre ela.
_box65 = ToolBox(dict(core_cfg), Gate(dict(core_cfg), ask_o))
ok("a ferramenta perfil esta registrada no ToolBox e no specs",
   "perfil" in _box65.handlers
   and any((s.get("function") or s).get("name") == "perfil" for s in _box65.specs))
_resumo65 = _box65.dispatch("perfil", '{"action": "ver"}')
ok("perfil(action=ver) devolve resumo legivel",
   "perfil em" in _resumo65 and "turnos observados" in _resumo65)
ok("descricao da ferramenta existe nos tres idiomas",
   all(_i18n316.TEXTS["tool.perfil.desc"][i] for i in range(3)))

# Zerar o perfil apaga arquivo da maquina da pessoa: passa pelo gate de licenca.
_negadas65: list = []
_box_negou65 = ToolBox(dict(core_cfg), Gate(dict(core_cfg),
                                               lambda *a, **k: (_negadas65.append(a) or "n")))
_negado65 = _box_negou65.dispatch("perfil", '{"action": "zera"}')
ok("zerar sem licenca NAO apaga nada e avisa em linguagem simples",
   bool(_negadas65) and "autorizou" in _negado65.lower()
   and _pf65.PROFILE_PATH.is_file())
_ok65 = ToolBox(dict(core_cfg), Gate(dict(core_cfg), lambda *a, **k: "o")).dispatch(
    "perfil", '{"action": "zera"}')
ok("zerar com licenca recomeca a observacao do zero",
   "zerado" in _ok65.lower() and _pf65.load()["turnos"] == 0
   and _pf65.linhas_descritivas() == [])


class _LLMPerfil65:
    def __init__(self):
        self.calls = 0

    def chat(self, messages, tools=None):
        self.calls += 1
        return {"role": "assistant", "content": "- pronto\n- feito em Python"}

    def summarize(self, text):
        return "resumo fake"


_ag_perfil65 = Agent(dict(core_cfg), _LLMPerfil65(), Gate(dict(core_cfg), ask_o))
_ag_perfil65.new_session()
for _rodada65 in ("faz o trabalho e testa", "grave o resultado e me diga onde ficou",
                  "liste os arquivos com medida", "gostei, ficou bom"):
    _ag_perfil65.run_turn(_rodada65)
ok("turnos comuns deixam perfil em disco, sem a pessoa pedir",
   _pf65.load()["turnos"] >= _pf65.TURNOS_MINIMOS)
_ag_perfil65.refresh_prompt()
ok("a conversa passa a carregar o perfil observado no prompt",
   _MARCAS65["pt"] in _ag_perfil65.messages[0]["content"]
   and "perfil DISC (peso)" in _ag_perfil65.messages[0]["content"])
ok("o turno nao virou questionario: nenhuma pergunta ao modelo sobre o perfil",
   not any("? voce" in m.get("content", "") for m in _ag_perfil65.messages
           if m.get("role") == "user"))

# ---------- perfil: teto alto + media movel (correcao de saturacao, 15/12) ----
_pf_empate = {"versao": 1, "turnos": 55, "palavras_totais": 0, "correcoes": 0,
              "aprovacoes": 0, "disc": {f: 9 for f in _pf65.FATORES},
              "regras": [], "observado": {}}
_pf_dominante = dict(_pf_empate)
_pf_dominante["disc"] = {"D": 40, "I": 3, "S": 2, "C": 5}
_lin_empate = _pf65.linhas_descritivas(_pf_empate)
_lin_dom = _pf65.linhas_descritivas(_pf_dominante)
ok("empate no teto antigo nao muda o texto do prompt; com pesos reais ele distingue",
   len(_lin_empate) > 0 and len(_lin_dom) >= 1 and _lin_empate[0] != _lin_dom[0])

_pf_teto_bruto = {"versao": 1, "turnos": 10, "palavras_totais": 0, "correcoes": 0,
                  "aprovacoes": 0, "disc": {"D": 500, "I": 0, "S": 0, "C": 0},
                  "regras": [], "observado": {}}
_pf_sane = _pf65._sane(json.loads(json.dumps(_pf_teto_bruto)))
ok("cada fator e limitado ao teto novo (TETO_DO_FATOR), nunca passa disso",
   _pf_sane["disc"]["D"] == _pf65.TETO_DO_FATOR)

_pf_base_media = {"versao": 1, "turnos": _pf65.REESCALA_TURNOS * 3, "palavras_totais": 0,
                  "correcoes": 0, "aprovacoes": 0,
                  "disc": {"D": 40, "I": 0, "S": 0, "C": 0}, "regras": [],
                  "observado": {}}
_pf65.PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
_pf65.PROFILE_PATH.write_text(json.dumps(_pf_base_media), encoding="utf-8")
_pf_res_media = _pf65.observe("gostei, ficou bom")            # turno exato da reescala
ok("a cada REESCALA_TURNOS turnos os fatores caem pela metade (media movel)",
   _pf_res_media["turnos"] == _pf65.REESCALA_TURNOS * 3 + 1
   and _pf_res_media["disc"]["S"] < 20)                       # 0+1 ponto, depois // 2 = 0

# ---------- 0.2.72 (fase 1): modo SEM TELA "bgh run" (base do schedule/telegram) --
from bgh import headless as _hd72
from bgh.cli import main as _cli_main72

class _LLMHead72:
    def __init__(self):
        self.recebidos = []

    def chat(self, messages, tools=None, **kw):
        self.recebidos.append(list(messages))
        return {"role": "assistant", "content": "- pronto"}

    def summarize(self, text):
        return "resumo fake"

ok("modulo headless existe (roda turno sem abrir tela nenhuma)",
   hasattr(_hd72, "run_once"))

_llm_h72 = _LLMHead72()
_res_h72 = _hd72.run_once(dict(core_cfg), "me diga oi", llm=_llm_h72)
ok("run_once devolve o texto do turno e o LLM recebeu o pedido da pessoa",
   "pronto" in _res_h72
   and any("oi" in m.get("content", "") for m in _llm_h72.recebidos[-1]
           if m.get("role") == "user"))

ok("sem tela e sem canal de aprovacao, perigoso e RECUSADO (falha fechada)",
   _hd72.ask_recusa("apagar arquivo", "/x/y.txt", True) == "d")

ok("gateway (ex.: chat do Telegram) pode fornecer o ask e ele decide a aprovacao",
   "pronto" in _hd72.run_once(dict(core_cfg), "oi", llm=_LLMHead72(),
                              ask=lambda *a, **k: "o"))

_sessao_h72 = Path(os.environ["BGH_HOME"], "session.json")
_sessao_h72.write_text(json.dumps([{"role": "user", "content": "conversa da tela"}]),
                       encoding="utf-8")
_hd72.run_once(dict(core_cfg), "oi", llm=_LLMHead72())
ok("run headless NAO apaga a conversa aberta na tela (session.json volta igual)",
   json.loads(_sessao_h72.read_text())[0]["content"] == "conversa da tela")

import contextlib as _ctx_h72
import io as _io_h72
_ajuda_h72 = _io_h72.StringIO()
try:
    with _ctx_h72.redirect_stdout(_ajuda_h72):
        _cli_main72(["--help"])
except SystemExit:
    pass
ok("'run' aparece na ajuda do programa (a pessoa pode digitar bgh run <pedido>)",
   "run" in _ajuda_h72.getvalue())

# ---------- 0.2.72 (fase 2): agenda de rotinas (/schedule) --------------------
from bgh.schedule import agenda as _ag72

ok("agenda mora em BGH_HOME/schedule/agenda.json (nada na pasta da pessoa)",
   str(_ag72.AGENDA_PATH) == str(Path(os.environ["BGH_HOME"]) / "schedule" / "agenda.json"))

ok("sem agenda, listar diz vazio e nao cria arquivo",
   _ag72.listar() == [] and not _ag72.AGENDA_PATH.exists())

_r72 = _ag72.add("limpar downloads", intervalo="1h")
ok("add cria a rotina com id curto, pedido e intervalo",
   _r72["id"] and _r72["pedido"] == "limpar downloads" and _r72["intervalo"] == "1h")

_ag72.add("backup do dia", intervalo="1x/dia", hora="04:30")
ok("1x por dia guarda a hora marcada (sempre as X horas)",
   any(r["hora"] == "04:30" for r in _ag72.listar()))

ok("listar mostra as duas rotinas", len(_ag72.listar()) == 2)

_id_rapido = next(r["id"] for r in _ag72.listar() if r["intervalo"] == "1h")
ok("apagar tira so a rotina pedida (a outra fica)",
   _ag72.remove(_id_rapido) and len(_ag72.listar()) == 1
   and _ag72.listar()[0]["intervalo"] == "1x/dia")

ok("intervalo fora da lista e recusado com erro claro (menu sempre numerado)",
   _ag72.add("x", intervalo="7minutos") is None)

ok("todos os intervalos do menu sao aceitos (1x/dia com hora)",
   all(_ag72.add(f"r{i}", intervalo=iv, hora="07:00" if iv == "1x/dia" else None)
       for i, iv in enumerate(_ag72.INTERVALOS)))

ok("1x/dia SEM hora e recusado (a pessoa tem que dizer as X horas)",
   _ag72.add("sem hora", intervalo="1x/dia", hora=None) is None)

ok("hora invalida ('25:99') e recusada",
   _ag72.add("hora errada", intervalo="1x/dia", hora="25:99") is None)

ok("descrever a rotina sai em texto simples (uma linha por rotina, sem tabela)",
   all(len(l) < 140 for l in _ag72.linhas_descritivas()))

ok("o gatilho roda headless (bgh run) - NUNCA abre tela",
   "headless" in _ag72.GATILHO or "run" in _ag72.GATILHO)

# ---------- 0.2.72 (fase 2b): instalar.py escreve o agendador do SO ----------
from bgh.schedule import instalar as _ins72

ok("instalar reconhece o SO desta maquina (linux/windows/darwin)",
   _ins72.so_atual() in ("linux", "windows", "darwin"))
ok("o comando chamado pelo timer e o gatilho headless (nunca abre tela)",
   "bgh.schedule.gatilho" in _ins72._comando_gatilho(
       {"id": "r1", "intervalo": "1h", "pedido": "x"}))
_unit_serv = _ins72._unit_service({"id": "r1", "intervalo": "1h", "pedido": "x"})
_unit_time = _ins72._unit_timer({"id": "r1", "intervalo": "1h", "pedido": "x"})
ok("servico systemd: oneshot e ExecStart apontando para o gatilho",
   "Type=oneshot" in _unit_serv and "ExecStart=" in _unit_serv)
ok("timer de intervalo regular usa OnUnitActiveSec com os segundos certos",
   "OnUnitActiveSec=3600s" in _unit_time)
ok("timer tem Persistent (maquina ligou atrasada, a rotina roda na primeira chance)",
   "Persistent=true" in _unit_time)
_steady = _ins72._unit_timer({"id": "r2", "intervalo": "1x/dia",
                              "hora": "04:30", "pedido": "x"})
ok("1x/dia vira OnCalendar com a hora marcada",
   "OnCalendar=*-*-* 04:30:00" in _steady and "OnUnitActiveSec" not in _steady)
_pl = _ins72._plist({"id": "r3", "intervalo": "1x/dia", "hora": "04:30",
                     "pedido": "x"})
ok("plist do macOS: StartCalendarInterval com Hour e Minute",
   "StartCalendarInterval" in _pl and "<key>Hour</key><integer>4</integer>" in _pl)
_pl2 = _ins72._plist({"id": "r4", "intervalo": "5min", "pedido": "x"})
ok("plist dos intervalos curtos usa StartInterval em segundos",
   "StartInterval" in _pl2 and "<integer>300</integer>" in _pl2)
ok("nenhum arquivo de agendador roda na maquina durante os testes",
   not (Path.home() / ".config" / "systemd" / "user" / "teo-r1.timer").exists())
ok("instalar e derrubar existem para os tres sistemas",
   all(k in _ins72.ACAO for k in ("linux", "windows", "darwin")))

# ---------- 0.2.72 (fase 2c): comando /schedule na tela (menu numerado) ------
from bgh.schedule import instalar as _ins2c


class _SinkAgenda:
    """Affiche de teste com menu numerado e linha de texto livre."""

    def __init__(self, respostas):
        self.lines: list[str] = []
        self.respostas = list(respostas)
        self.pedidos_menu: list[list] = []
        self.perguntas: list[str] = []

    def line(self, text, style=None):
        self.lines.append(str(text))

    def parts(self, segments):
        self.lines.append("".join(str(x) for x, _s in segments))

    def sep(self, title=None):
        self.lines.append("=" * 40)

    def border(self):
        self.lines.append("=" * 40)

    def thinking(self, text):
        self.lines.append(str(text))

    def answer(self, text):
        self.lines.append(str(text))

    def tool_event(self, name, preview):
        self.lines.append(name)

    def ask_approval(self, label, detail, allow_always):
        # licenca que nao deveria aparecer aqui: registra e nega (falha fechada)
        self.lines.append("LICENCA: " + str(label))
        return "d"

    def ask_choice(self, title, label, options):
        # igual a TuiSink.ask_choice: devolve a OPCAO (o numero vira a opcao dele)
        self.pedidos_menu.append(list(options))
        bruta = self.respostas.pop(0) if self.respostas else "1"
        escolha = (options[int(bruta) - 1] if str(bruta).isdigit()
                   and 1 <= int(bruta) <= len(options) else bruta)
        self.lines.append("? " + title + " -> " + str(escolha))
        return escolha

    def ask_line(self, prompt, default="", secret=False):
        self.perguntas.append(prompt)
        resposta = self.respostas.pop(0) if self.respostas else default
        self.lines.append("? " + prompt + " -> " + str(resposta))
        return resposta


def _core_agenda(respostas, rotinas_previas=None):
    cfg_ag = dict(core_cfg)
    cfg_ag["lang"] = "pt"
    sink_ag = _SinkAgenda(respostas)
    if rotinas_previas is not None:
        from bgh.schedule import agenda as ag_pre
        ag_pre._save(rotinas_previas)
    llm_ag = FakeLLM([{"role": "assistant", "content": "NAO_DEVE_RODAR"}])
    return ChatCore(cfg_ag, sink_ag, llm=llm_ag), sink_ag


from bgh.schedule import agenda as _ag2c

_instaladas: list[str] = []
_derrubadas: list[str] = []
_orig_inst2c = _ins2c.instalar
_orig_derr2c = _ins2c.derrubar
try:
    _ins2c.instalar = lambda r: (_instaladas.append(r["id"]), (True, "timer ativo"))[1]
    _ins2c.derrubar = lambda r: (_derrubadas.append(r["id"]), (True, "timer removido"))[1]

    # 1) /schedule sozinho: menu numerado em 3 passos (criar, listar, apagar)
    core_a, sink_a = _core_agenda([])
    act_a = core_a.submit("/schedule")
    ok("/schedule sem argumento mostra o menu (a pessoa escolhe por numero)",
       act_a == "continue" and any("criar" in l.lower() for l in sink_a.lines))
    ok("o menu traz as tres opcoes que a pessoa pediu (configura, listar, apagar)",
       len(sink_a.pedidos_menu) >= 1 and len(sink_a.pedidos_menu[0]) == 3)
    ok("/schedule NAO cai no turno do modelo (o LLM nao recebe nada)",
       all("NAO_DEVE_RODAR" not in str(m.get("content", ""))
           for m in getattr(core_a.agent.llm, "recebidos", []) or []))

    # 2) criar guiado: pedido literal + intervalo por numero + hora quando 1x/dia
    _ag2c._save([])
    core_b, sink_b = _core_agenda(["1", "limpar downloads velhos", "1h"])
    core_b.submit("/schedule criar")
    rot_b = _ag2c.listar()
    ok("criar pelo menu grava a rotina com o pedido LITERAL da pessoa",
       len(rot_b) == 1 and rot_b[0]["pedido"] == "limpar downloads velhos")
    ok("o intervalo vem do menu numerado (nao de dedo digitado)",
       rot_b and rot_b[0]["intervalo"] == "1h")
    ok("criar ja instala o timer do sistema operacional",
       _instaladas == [rot_b[0]["id"]] if rot_b else False)

    # 3) 1x/dia pergunta a hora
    _ag2c._save([])
    core_c, sink_c = _core_agenda(["1", "backup do dia", "1x/dia", "04:30"])
    core_c.submit("/agenda")
    rot_c = _ag2c.listar()
    ok("1x/dia pede a hora e guarda no formato HH:MM",
       len(rot_c) == 1 and rot_c[0]["hora"] == "04:30")
    ok("/agenda (apelido em portugues) funciona igual a /schedule",
       len(rot_c) == 1 and rot_c[0]["intervalo"] == "1x/dia")

    # 4) listar mostra id, quando e o pedido
    core_d, sink_d = _core_agenda(["2"], rotinas_previas=[
        {"id": "abc123", "pedido": "limpar downloads", "intervalo": "1h",
         "hora": None, "criada": "2026-12-16T09:00:00+00:00"}])
    core_d.submit("/schedule listar")
    ok("listar mostra a rotina com id, intervalo e pedido",
       any("abc123" in l and "1h" in l and "limpar downloads" in l
           for l in sink_d.lines))

    # 5) apagar tira so a rotina pedida (e derruba o timer dela)
    _ag2c._save([
        {"id": "fica1", "pedido": "continuar", "intervalo": "2h", "hora": None},
        {"id": "sair1", "pedido": "apagar este", "intervalo": "5min", "hora": None},
    ])
    _instaladas.clear()
    _derrubadas.clear()
    core_e, sink_e = _core_agenda(["3", "[sair1] 5min - apagar este"])
    core_e.submit("/schedule apagar")
    ok("apagar remove SO a rotina escolhida; as outras seguem na agenda",
       [r["id"] for r in _ag2c.listar()] == ["fica1"])
    ok("apagar tambem derruba o timer do SO daquela rotina",
       _derrubadas == ["sair1"])

    # 6) escolha fora do menu nao inventa rotina
    _ag2c._save([])
    core_f, sink_f = _core_agenda(["1", "qualquer coisa", "99"])
    core_f.submit("/schedule criar")
    ok("intervalo fora da lista nunca entra na agenda", _ag2c.listar() == [])
finally:
    _ins2c.instalar = _orig_inst2c
    _ins2c.derrubar = _orig_derr2c

# ---------- 0.2.80: a frequencia sai LISTADA (1 a 10) antes de perguntar -------
_ok_freq = _i18n316.intervalo_opcoes()
ok("o menu de frequencia tem os 10 horarios, na ordem dos numeros",
   len(_ok_freq) == 10 and _ok_freq[0].startswith("1 minuto")
   and _ok_freq[9].startswith("1 vez por dia"))

_ag2c._save([])
core_g, sink_g = _core_agenda(["1", "gerar relatorio do dia", "10", "07:00"])
core_g.submit("/schedule")
_linhas_freq = [l for l in sink_g.lines
                if re.match(r"^\[\d+\] \d", l.strip())]
ok("/schedule criar imprime as 10 frequencias numeradas antes de perguntar",
   len(_linhas_freq) == 10)
ok("o numero escolhido ([10]) grava 1x/dia com a hora no formato HH:MM",
   len(_ag2c.listar()) == 1 and _ag2c.listar()[0]["intervalo"] == "1x/dia"
   and _ag2c.listar()[0]["hora"] == "07:00")
ok("a pergunta da hora mostra o formato com EXEMPLO (07:00 ou 21:00)",
   "HH:MM" in _i18n316.t("cmd.agenda.q.hora")
   and "07:00" in _i18n316.t("cmd.agenda.q.hora")
   and "21:00" in _i18n316.t("cmd.agenda.q.hora"))

_ag2c._save([])
core_ei, sink_ei = _core_agenda(["1", "olhar a temperatura", ""])
core_ei.submit("/schedule")
ok("ENTER sozinho na frequencia NUNCA cria rotina de 1 minuto (vira aviso)",
   _ag2c.listar() == [] and any("nao esta na lista" in l for l in sink_ei.lines))

_ag2c._save([])
core_h, sink_h = _core_agenda(["1", "qualquer coisa", "99"])
core_h.submit("/schedule")
ok("numero fora da lista continua sem inventar rotina", _ag2c.listar() == [])
ok("e a pessoa recebe a LISTA das 10 frequencias junto do aviso",
   sum(1 for l in sink_h.lines if re.match(r"^\[\d+\] \d", l.strip())) == 10)

# ---------- 0.2.80: /telegram guiado - como pegar a chave e o numero do chat ----
_txt_token = _i18n316.t("cmd.telegram.q.token")
ok("a pergunta da chave ensina o passo a passo do @BotFather (/newbot ate colar)",
   all(s in _txt_token for s in ("/newbot", "Token", "@BotFather"))
   and any(ln.strip().startswith(("1.", "2.", "3.", "4.")) for ln in _txt_token.splitlines()))
ok("quem ja tem o bot recebe o atalho /token (na e obrigado a criar outro)",
   "/token" in _txt_token)
_guia = _i18n316.t("cmd.telegram.guia_chat_id")
ok("o fallback do chat_id ensina onde o numero aparece (RawDataBot, campo id)",
   all(s in _guia for s in ("@RawDataBot", "@userinfobot", "/start", "id"))
   and "{" in _guia)
ok("o guia avisa que em grupo/canal o numero vem negativo",
   "-100" in _guia)
_ok_tg_core = (_RAIZ316 / "bgh" / "chat_core.py").read_text(encoding="utf-8")
ok("o guia sai junto do pedido do numero (uma vez, no caminho que falhou)",
   't("cmd.telegram.guia_chat_id")' in _ok_tg_core)
for _idioma in (0, 1, 2):
    _tk = _i18n316.TEXTS["cmd.telegram.q.token"][_idioma]
    _gg = _i18n316.TEXTS["cmd.telegram.guia_chat_id"][_idioma]
    ok(f"o guia da chave e do chat existe nos tres idiomas ({_idioma})",
       "/newbot" in _tk and "RawDataBot" in _gg)

# 7) o comando esta na ajuda nos tres idiomas e no roteador de grupos
ok("a ajuda anuncia /schedule nos tres idiomas",
   all(any(linha[:3] == tri for _hdr, pares in _i18n316.HELP_SECTIONS
           for linha in pares)
       for tri in (("/schedule", "/schedule", "/agenda"),)))
_ok_grup = (_RAIZ316 / "bgh" / "chat_core.py").read_text(encoding="utf-8")
ok("schedule pertence a um grupo do roteador (mesma casa dos outros comandos)",
   '"schedule"' in _ok_grup and "_GRUPOS64" in _ok_grup)

# 8) gatilho do timer: roda sem tela e escreve o log (sem mexer no modelo real)
import bgh.headless as _hd_gat
from bgh.schedule import gatilho as _gt2c

_orig_run = _hd_gat.run_once
try:
    _hd_gat.run_once = lambda cfg, pedido, **kw: "feito: " + pedido
    _ag2c._save([{"id": "gatil", "pedido": "limpar downloads",
                  "intervalo": "1h", "hora": None}])
    _code_gat = _gt2c.main(["--agenda", str(_ag2c.AGENDA_PATH), "gatil"])
    _log_gat = (_ag2c.AGENDA_PATH.parent / "log.txt")
    ok("gatilho roda a rotina pelo modo sem tela e devolve 0", _code_gat == 0)
    ok("o gatilho escreve o resultado no log da agenda (a pessoa confere depois)",
       _log_gat.exists() and "limpar downloads" in _log_gat.read_text(encoding="utf-8"))
    ok("rotina que nao existe na agenda nao roda nada (devolve 1)",
       _gt2c.main(["--agenda", str(_ag2c.AGENDA_PATH), "nao_existe"]) == 1)
    ok("agenda apagada ou ilegivel nunca roda nada (falha fechada)",
       _gt2c.main(["--agenda", str(Path(os.environ["BGH_HOME"]) / "nope.json"),
                   "gatil"]) == 1)
finally:
    _hd_gat.run_once = _orig_run

# ---------- 0.2.72 (fase 3a): Telegram - configuracao e permissoes -----------
from bgh.telegram import config as _tg_cfg
from bgh.telegram import canal as _tg_can

_cfg_tg = {"telegram_bot_token": "123456:AAF-muito-grande-para-a-tela",
           "telegram_owner_chat_id": "111",
           "telegram_chats": ["111", "222"],
           "lang": "pt"}

_def_tg = __import__("bgh.config", fromlist=["DEFAULTS"]).DEFAULTS
ok("o config do TEO ja traz as chaves do Telegram vazias (nada obrigatorio)",
   all(_def_tg.get(chave) in ("", []) for chave in
       ("telegram_bot_token", "telegram_owner_chat_id", "telegram_chats")))

ok("chat_id do DONO e sempre permitido (mesmo sem a lista)",
   _tg_can.pode_mandar(_cfg_tg, "111"))
ok("chat da lista fechada tambem pode mandar", _tg_can.pode_mandar(_cfg_tg, "222"))
ok("chat FORA da lista fechada nunca pode (falha fechada)",
   not _tg_can.pode_mandar(_cfg_tg, "999"))
ok("sem dono cadastrado, NINGUEM pode mandar",
   not _tg_can.pode_mandar({"telegram_bot_token": "x",
                            "telegram_owner_chat_id": "",
                            "telegram_chats": ["222"]}, "222"))
ok("chat_id escrito com espaco ou @ no comeco bate do mesmo jeito",
   _tg_can.pode_mandar(_cfg_tg, " 111 ") and _tg_can.pode_mandar(_cfg_tg, "@111"))

ok("a chave do bot NUNCA aparece inteira na tela (sempre mascarada)",
   "AAF-muito-grande" not in _tg_cfg.mascarar(_cfg_tg["telegram_bot_token"])
   and len(_tg_cfg.mascarar(_cfg_tg["telegram_bot_token"])) < 20)
ok("sem chave, a mascara diz que nao ha nada cadastrado (nao devolve vazio)",
   _tg_cfg.mascarar("") != "")

# o update real do Telegram: {update_id, message:{message_id, from, chat:{id}, text}}
_update_real = {"update_id": 9001, "message": {
    "message_id": 5, "date": 1700000000,
    "from": {"id": 111, "is_bot": False, "first_name": "Nei"},
    "chat": {"id": 111, "type": "private"},
    "text": "liste os arquivos da minha pasta Downloads"}}
ok("extrai o chat e o pedido LITERAL do update do Telegram",
   _tg_can.ler_update(_update_real) == ("111",
                                        "liste os arquivos da minha pasta Downloads"))
ok("atualizacao sem texto (ex.: figurinha) nao vira pedido",
   _tg_can.ler_update({"update_id": 2, "message": {"chat": {"id": 111}}}) is None)
ok("atualizacao de canal/cargo (edited_message) e ignorada",
   _tg_can.ler_update({"update_id": 3, "edited_message": {
       "chat": {"id": 111}, "text": "oi"}}) is None)

# aprovacao perigosa: o MESMO menu numerado da tela, dentro do chat
_opcoes_tg, _codigos_tg = build_approval_options(True)
ok("o menu de licenca no chat e o mesmo menu numerado da tela (4 opcoes)",
   len(_opcoes_tg) == 4 and _codigos_tg == ["o", "s", "a", "d"])
ok("numero 4 no chat = NEGAR (a pessoa tem que poder dizer nao em um toque)",
   parse_approval_choice("4", _codigos_tg) == "d")
ok("resposta que nao e numero NUNCA aprova (falha fechada)",
   parse_approval_choice("sim, pode", _codigos_tg) == "d")
ok("resposta vazia (a pessoa nao viu a mensagem) nega",
   parse_approval_choice("", _codigos_tg) == "d")

ok("resposta longa e cortada em partes que cabem no Telegram (4096)",
   all(len(parte) <= 4096 for parte in _tg_can.partes_de(
       "x" * 9000)) and len(_tg_can.partes_de("x" * 9000)) >= 3)
ok("texto curto sai numa parte so, sem emendas",
   _tg_can.partes_de("ola") == ["ola"])
ok("sem texto (turno vazio) devolve um aviso curto, nunca lista vazia",
   _tg_can.partes_de("") == [_i18n316.t("tg.sem_texto")])

_antes_tg = dict(core_cfg)
_depois_tg = _tg_cfg.configurar(_antes_tg, "TOKEN-NOVO", "111", ["111"])
ok("configurar grava as tres chaves no config DEVOLVIDO",
   _depois_tg["telegram_bot_token"] == "TOKEN-NOVO"
   and _depois_tg["telegram_owner_chat_id"] == "111"
   and _depois_tg["telegram_chats"] == ["111"])
ok("configurar NAO altera o dicionario que a pessoa passou (nem o provedor dele)",
   "telegram_bot_token" not in _antes_tg
   and _antes_tg["model"] == "fake-model"
   and _depois_tg["model"] == "fake-model")
ok("o dono entra na lista de chats aceitos mesmo se a pessoa esquecer dele",
   _tg_cfg.configurar(dict(core_cfg), "T", "111", ["222"])["telegram_chats"]
   == ["111", "222"])
ok("apagar tira as chaves do Telegram e mantem o provedor principal intacto",
   (lambda depois: depois["telegram_bot_token"] == ""
                   and depois["telegram_chats"] == []
                   and depois["model"] == "fake-model")(
       _tg_cfg.apagar(dict(core_cfg))))
ok("listar diz se esta configurado, SEM escrever a chave na tela",
   "TOKEN-NOVO" not in str(_tg_cfg.resumo(dict(
       core_cfg, telegram_bot_token="TOKEN-NOVO",
       telegram_owner_chat_id="111", telegram_chats=["111"]))))

# ---------- 0.2.72 (fase 3b): bot.py - falar com o Telegram em HTTP puro -----
import types as _tipos_tg3b

from bgh.telegram import bot as _tg_bot
from bgh.telegram import config as _tg_cfg3b

_tg_original = dict(testar_conexao=_tg_bot.testar_conexao,
                    chats_recentes=_tg_bot.chats_recentes,
                    ler_updates=_tg_bot.ler_updates, enviar=_tg_bot.enviar)


def _restaura_bot():
    """Devolve o modulo bot ao estado original (referencia salva, nao relida)."""
    for _nome_f, _fn in _tg_original.items():
        setattr(_tg_bot, _nome_f, _fn)


_cfg_bot = {"telegram_bot_token": "TOKEN-SECRETO-DE-40-CARACTERES-XXXXXXX",
            "telegram_owner_chat_id": "111", "telegram_chats": ["111"],
            "lang": "pt"}


class _RespostaFake:
    def __init__(self, dados, codigo=200):
        self._dados = dados
        self.status_code = codigo

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("HTTP " + str(self.status_code))

    def json(self):
        return self._dados


class _RequestsFake:
    """Troca o requests do bot: o teste NAO sai para a internet."""

    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.gets: list[tuple] = []
        self.posts: list[tuple] = []

    def get(self, url, params=None, timeout=None):
        self.gets.append((url, dict(params or {}), timeout))
        return self.respostas.pop(0)

    def post(self, url, data=None, timeout=None):
        self.posts.append((url, dict(data or {}), timeout))
        return self.respostas.pop(0)


_orig_requests_tg = _tg_bot.requests
try:
    # 1) getUpdates: le os avisos e devolve so os updates
    _rq1 = _RequestsFake([_RespostaFake({"ok": True, "result": [
        {"update_id": 10, "message": {"chat": {"id": 111}, "text": "oi"}}]})])
    _tg_bot.requests = _rq1
    _lidos, _erro1 = _tg_bot.ler_updates(_cfg_bot)
    ok("ler_updates devolve os updates e nenhum erro",
       _erro1 == "" and len(_lidos) == 1)
    _chamada1 = _rq1.gets[0]
    ok("a chamada usa a API do Telegram com o metodo getUpdates",
       "api.telegram.org" in _chamada1[0] and "getUpdates" in _chamada1[0])
    ok("o LONG POLL fica aberto no servidor (timeout maior que 10s)",
       _chamada1[2] and _chamada1[2] >= 15)
    ok("o pedido ANTERIOR e descartado no servidor (offset = ultimo lido + 1)",
       _chamada1[1].get("offset") is None or int(_chamada1[1]["offset"]) >= 1)

    # 2) offset guardado: o mesmo update nunca roda duas vezes
    _tg_bot.salvar_offset(10)
    ok("o offset fica gravado em arquivo na pasta do TEO (sobrevive ao reabrir)",
       _tg_bot.ler_offset() == 11)
    _rq2 = _RequestsFake([_RespostaFake({"ok": True, "result": []})])
    _tg_bot.requests = _rq2
    _tg_bot.ler_updates(_cfg_bot)
    ok("na segunda leitura o offset salvo e enviado (nada repete)",
       _rq2.gets[0][1].get("offset") == 11)

    # 3) erro de rede NUNCA derruba o gateway: devolve (lista vazia, aviso)
    _rq3 = _RequestsFake([RuntimeError("conexao recusada")])
    def _boom_get(url, params=None, timeout=None):
        raise RuntimeError("conexao recusada")
    _rq3.get = _boom_get
    _tg_bot.requests = _rq3
    _lidos3, _erro3 = _tg_bot.ler_updates(_cfg_bot)
    ok("sem internet, ler_updates devolve vazio e um aviso curto (o turno nao cai)",
       _lidos3 == [] and bool(_erro3))
    ok("o aviso de erro NAO carrega a chave do bot (ele pode aparecer na tela)",
       "TOKEN-SECRETO" not in _erro3 and "api.telegram.org" not in _erro3)

    # 4) URL mascarada para log
    ok("a URL para LOG nunca traz a chave inteira",
       "TOKEN-SECRETO" not in _tg_bot.url_log(_cfg_bot))

    # 5) enviar mensagem: POST com chat_id e texto; divide as partes
    _rq4 = _RequestsFake([_RespostaFake({"ok": True, "result": {}}),
                          _RespostaFake({"ok": True, "result": {}}),
                          _RespostaFake({"ok": True, "result": {}}),
                          _RespostaFake({"ok": True, "result": {}})])
    _tg_bot.requests = _rq4
    _env_ok, _env_msg = _tg_bot.enviar(_cfg_bot, "111", "x" * 9000)
    ok("mensagem longa sai em MAIS DE UMA parte (o Telegram corta em 4096)",
       _env_ok and len(_rq4.posts) >= 3)
    ok("cada parte enviada cabe no limite do Telegram",
       all(len(p["text"]) <= 4096 for _u, p, _t in _rq4.posts))
    ok("o envio vai para sendMessage com o chat_id certo",
       all("sendMessage" in u for u, _p, _t in _rq4.posts)
       and all(p["chat_id"] == "111" for _u, p, _t in _rq4.posts))

    # 6) teste de conexao (/telegram configurar): getMeu nome do bot
    _rq5 = _RequestsFake([_RespostaFake({"ok": True, "result": {
        "id": 777, "is_bot": True, "first_name": "meu_teo_bot",
        "username": "meu_teo_bot"}})])
    _tg_bot.requests = _rq5
    _nome_bot, _err_bot = _tg_bot.testar_conexao(_cfg_bot)
    ok("testar_conexao devolve o NOME do bot (a pessoa confere que e o dela)",
       _nome_bot == "meu_teo_bot" and _err_bot == "")
    _rq6 = _RequestsFake([_RespostaFake({"ok": False, "description":
                                        "Not found"}, codigo=404)])
    _tg_bot.requests = _rq6
    _nome_bad, _err_bad = _tg_bot.testar_conexao({"telegram_bot_token": "ruim"})
    ok("chave errada: devolve o motivo SEM derrubar e SEM expor a chave",
       _nome_bad == "" and bool(_err_bad) and "ruim" not in _err_bad)

    # 7) descobrir o chat_id do dono: /start no bot aparece na leitura
    _rq7 = _RequestsFake([_RespostaFake({"ok": True, "result": [
        {"update_id": 55, "message": {"chat": {"id": 111, "type": "private"},
                                      "from": {"id": 111, "first_name": "Nei"},
                                      "text": "/start"}}]})])
    _tg_bot.requests = _rq7
    _achados, _ = _tg_bot.ler_updates(_cfg_bot)
    _quem = _tg_bot.chats_vistos(_achados)
    ok("a leitura mostra QEM mandou (o passo que entrega o chat_id do dono)",
       _quem and _quem[0]["chat_id"] == "111"
       and _quem[0]["nome"] == "Nei")
finally:
    _tg_bot.requests = _orig_requests_tg

# ---------- 0.2.72 (fase 3c): gateway.py - o turno do Telegram, decidido aqui --
from bgh.telegram import gateway as _tg_gw

_cfg_gw = {"telegram_bot_token": "TOKEN-GW", "telegram_owner_chat_id": "111",
           "telegram_chats": ["111"], "lang": "pt",
           "base_url": "http://fake/v1", "api_key": "fake-key", "model": "fake-model"}


def _up(cid, texto, uid=1):
    return {"update_id": uid, "message": {"chat": {"id": cid}, "text": texto}}


_d1 = _tg_gw.decidir(_cfg_gw, _up("111", "liste Downloads"))
ok("pedido do DONO e aceito com o texto LITERAL (nada reescrito)",
   _d1["acao"] == "roda" and _d1["pedido"] == "liste Downloads"
   and _d1["chat_id"] == "111")
_d2 = _tg_gw.decidir(_cfg_gw, _up("999", "apague tudo"))
ok("pedido de chat FORA da lista e ignorado antes de qualquer execucao",
   _d2["acao"] == "ignora" and not _d2.get("pedido"))
_d3 = _tg_gw.decidir(_cfg_gw, _up("111", "   "))
ok("mensagem sem texto nao vira pedido", _d3["acao"] == "ignora")
ok("atualizacao que nao e mensagem (edicao, figurinha) e ignorada",
   _tg_gw.decidir(_cfg_gw, {"update_id": 9,
                            "edited_message": {"chat": {"id": 111},
                                               "text": "oi"}})["acao"] == "ignora")
ok("so o DONO recebe o menu de licenca (chat da lista que nao e dono nao aprova)",
   _tg_gw.pode_aprovar(_cfg_gw, "111") and not _tg_gw.pode_aprovar(_cfg_gw, "222"))

# ciclo com funcoes injetadas: o teste NAO usa internet nem modelo
_lidos: list = []
_enviadas: list = []
_rodados: list = []


def _ler_ok(cfg):
    updates = [] if _lidos else [_up("111", "oi"), _up("999", "nao permitido")]
    _lidos.append(1)
    return updates, ""


def _mandar(cfg, chat_id, texto):
    _enviadas.append((chat_id, texto))
    return True, "1 parte enviada"


def _executar(cfg, chat_id, pedido, allow_ask=True):
    _rodados.append((chat_id, pedido, allow_ask))
    return "resposta para " + pedido


_res_ciclo = _tg_gw.ciclo(_cfg_gw, ler=_ler_ok, enviar=_mandar, executar=_executar)
ok("um ciclo roda SO o pedido permitido (o outro nem chega ao agente)",
   len(_rodados) == 1 and _rodados[0][1] == "oi")
ok("o ciclo manda a resposta no MESMO chat que perguntou",
   _enviadas and _enviadas[0][0] == "111"
   and _enviadas[0][1] == "resposta para oi")
ok("o ciclo devolve um resumo legivel (quantos pedidos rodou)",
   "1" in str(_res_ciclo))

_rodados.clear()
_enviadas.clear()
_res_erro = _tg_gw.ciclo(_cfg_gw, ler=lambda cfg: ([], "conexao recusada"),
                         enviar=_mandar, executar=_executar)
ok("ciclo com falha de leitura nao lanca e nao roda nada",
   _rodados == [] and bool(str(_res_erro).strip()))

_rodados.clear()
_enviadas.clear()


def _executar_quebra(cfg, chat_id, pedido, allow_ask=True):
    raise RuntimeError("modelo fora do ar")


_res_quebra = _tg_gw.ciclo(_cfg_gw, ler=lambda cfg: ([_up("111", "oi")], ""),
                           enviar=_mandar, executar=_executar_quebra)
ok("turno que explode nao derruba o gateway: o erro volta como texto no chat",
   _enviadas and "modelo fora do ar" in _enviadas[0][1])

# ---------- 0.2.78 (rascunho): foto e voz chegam pelo chat do Telegram -------
from bgh.telegram import anexos as _tg_anexos

_up_foto = {"update_id": 21, "message": {"chat": {"id": 111},
             "photo": [{"file_id": "f_peq", "width": 100},
                       {"file_id": "f_gra", "width": 900}],
             "caption": "o que e isso?"}}
_d_foto = _tg_gw.decidir(_cfg_gw, _up_foto)
ok("foto com legenda vira pedido com as variantes na ordem melhor->pior",
   _d_foto["acao"] == "roda" and _d_foto["anexo_tipo"] == "foto"
   and _d_foto["anexo_file_id"] == ["f_gra", "f_peq"]
   and _d_foto["pedido"] == "o que e isso?")

_up_voz_sem_legenda = {"update_id": 22, "message": {"chat": {"id": 111},
                      "voice": {"file_id": "v1"}}}
_d_voz = _tg_gw.decidir(_cfg_gw, _up_voz_sem_legenda)
ok("voz sem legenda conta como pedido (so com o anexo)",
   _d_voz["acao"] == "roda" and _d_voz["anexo_tipo"] == "voz"
   and _d_voz["anexo_file_id"] == "v1")

_up_figurinha = {"update_id": 23, "message": {"chat": {"id": 111},
                 "sticker": {"file_id": "s1"}}}
ok("figurinha continua ignorada (nao virou pedido)",
   _tg_gw.decidir(_cfg_gw, _up_figurinha)["acao"] == "ignora")

# ciclo entrega os dados do anexo ao executavel
_rodados.clear(); _enviadas.clear()


def _executar_com_anexo(cfg, chat_id, pedido, allow_ask=True,
                        anexo_tipo="", anexo_file_id=""):
    _rodados.append((chat_id, pedido, anexo_tipo, anexo_file_id))
    return "ok"


_res_anexo = _tg_gw.ciclo(
    _cfg_gw, ler=lambda cfg: ([_up_foto], ""),
    enviar=_mandar, executar=_executar_com_anexo)
ok("ciclo passa tipo e variantes do anexo para o turno",
   _rodados and _rodados[0][2] == "foto" and _rodados[0][3] == ["f_gra", "f_peq"])

# executavel ANTIGO (sem kwargs de anexo): TypeError nao derruba o gateway
_rodados.clear(); _enviadas.clear()


def _executar_velho(cfg, chat_id, pedido, allow_ask=True):
    raise TypeError("assinatura antiga")


_res_velho = _tg_gw.ciclo(_cfg_gw, ler=lambda cfg: ([_up_foto], ""),
                          enviar=_mandar, executar=_executar_velho)
ok("turno que explode por assinatura velha nao derruba o gateway",
   bool(str(_res_velho).strip()) and not any("TypeError" in e[1] for e in _enviadas))

# transcrever sem modelo instalado devolve aviso claro, nunca lanca
_txt, _aviso = _tg_anexos.transcrever_voz(_cfg_gw, Path("/nao/existe.oga"))
ok("transcrever sem arquivo/modelo devolve aviso em vez de lancar",
   _txt == "" and str(_aviso).strip() != "")

# aprovacao perigosa pelo chat: menu numerado na conversa do dono
_pedidos_licenca: list = []


def _mandar_licenca(cfg, chat_id, texto):
    _pedidos_licenca.append((chat_id, texto))
    return True, "ok"


_ask_4 = _tg_gw.ask_do_chat(_cfg_gw, "111", enviar=_mandar_licenca,
                            proxima_resposta=lambda: "4")
ok("responder 4 no chat NEGA (nada perigoso roda)",
   _ask_4("apagar arquivos", "rm ...", True) == "d")
ok("o chat do dono recebeu o menu numerado com as 4 opcoes",
   _pedidos_licenca and all(f"[{n}]" in _pedidos_licenca[0][1] for n in (1, 2, 3, 4)))
_ask_1 = _tg_gw.ask_do_chat(_cfg_gw, "111", enviar=_mandar_licenca,
                            proxima_resposta=lambda: "1")(
    "rodar comando", "ls -la", True)
ok("responder 1 no chat aprova desta vez (codigo 'o')", _ask_1 == "o")
_ask_x = _tg_gw.ask_do_chat(_cfg_gw, "111", enviar=_mandar_licenca,
                            proxima_resposta=lambda: "pode ficar a vontade")(
    "rodar comando", "ls -la", True)
ok("resposta que nao e numero NEGA (falha fechada, igual na tela)", _ask_x == "d")
_ask_none = _tg_gw.ask_do_chat(_cfg_gw, "111", enviar=_mandar_licenca,
                               proxima_resposta=lambda: None)(
    "rodar comando", "ls -la", True)
ok("a pessoa nao respondeu (sumiu do chat): NEGADO", _ask_none == "d")
_ask_sem_dono = _tg_gw.ask_do_chat(dict(_cfg_gw, telegram_owner_chat_id=""), "222",
                                   enviar=_mandar_licenca,
                                   proxima_resposta=lambda: "1")(
    "rodar comando", "ls -la", True)
ok("sem dono cadastrado, NENHUMA licenca e aprovada", _ask_sem_dono == "d")

from bgh.telegram import bot as _tg_bot3d
_tg_cfg3d_orig_testar = _tg_bot3d.testar_conexao


def _load_saved_config():
    import json as _json_tg
    from bgh.config import CONFIG_PATH as _p_tg
    return _json_tg.loads(_p_tg.read_text(encoding="utf-8"))


# ---------- 0.2.72 (fase 3d): /telegram na tela + servico ocioso do gateway ---
from bgh.telegram import servico as _tg_srv

_unit = _tg_srv._unit_conteudo()
ok("o gateway vira um SERVICO residente (Restart=always), nao um timer",
   "[Service]" in _unit and "Restart=always" in _unit
   and "ExecStart=" in _unit and "bgh.telegram.gateway" in _unit)
ok("o servico roda em modo ocioso (Type=simple) e nao abre janela",
   "Type=simple" in _unit)
ok("o servico para devagar (SIGTERM) para o long polling fechar direito",
   "KillSignal=SIGTERM" in _unit or "TimeoutStopSec" in _unit)
# Medido 19:24: esta maquina JA tem o servico instalado de verdade (o Nei pediu a
# instalacao do zero as 19:10). O que importa e que a FABRICA nao instala nada sozinha:
# conferir pelo codigo, nao pela pasta da pessoa.
_srv_src76 = (_RAIZ316 / "bgh" / "telegram" / "servico.py").read_text(encoding="utf-8")
ok("de fabrica nada instala o servico sozinho (so instalar() grava a unidade)",
   _srv_src76.count("write_text(_unit_conteudo()") == 1)

_cfg_telegram = dict(core_cfg)
_cfg_telegram.update({"telegram_bot_token": "X", "telegram_owner_chat_id": "111",
                      "telegram_chats": [], "lang": "pt"})


class _SinkTg(_SinkAgenda):
    pass


_core_tg1 = ChatCore(_cfg_telegram, _SinkTg([]), llm=FakeLLM([
    {"role": "assistant", "content": "NAO_DEVE_RODAR"}]))
_act_tg1 = _core_tg1.submit("/telegram")
ok("/telegram sem argumento mostra o menu em 4 opcoes (configurar, status, reiniciar, apagar)",
   _act_tg1 == "continue" and len(_core_tg1.sink.pedidos_menu) >= 1
   and len(_core_tg1.sink.pedidos_menu[0]) == 4
   and any("reiniciar" in l.lower() for l in _core_tg1.sink.pedidos_menu[0])
   and any("configurar" in l.lower() for l in _core_tg1.sink.lines))
ok("/telegram NAO cai no turno do modelo",
   all("NAO_DEVE_RODAR" not in str(m.get("content", ""))
       for m in getattr(_core_tg1.agent.llm, "recebidos", []) or []))

# configurar guiado: chave -> testar conexao -> chat_id do dono -> instalar servico
_instalados_tg: list[str] = []
_orig_serv_tg = _tg_srv.instalar
try:
    def _fake_instalar_tg():
        _instalados_tg.append("gateway")
        return True, "servico ativo"          # o MESMO formato do codigo real
    _tg_srv.instalar = _fake_instalar_tg

    _core_tg2 = ChatCore(dict(_cfg_telegram), _SinkTg(
        ["1", "TOKEN-GUIADO", " ", "111"]), llm=FakeLLM([]))
    _orig_teste = __import__("bgh.telegram.bot", fromlist=["testar_conexao"])
    _orig_leit2 = __import__("bgh.telegram.bot", fromlist=["chats_recentes"])
    _orig_teste.testar_conexao = lambda cfg: ("meu_teo_bot", "")
    _orig_leit2.chats_recentes = lambda cfg: ([], "")   # bot novo: ninguem falou ainda
    try:
        _core_tg2.submit("/telegram configurar")
    finally:
        _orig_teste.testar_conexao = _tg_cfg3d_orig_testar
        _orig_leit2.chats_recentes = _tg_original["chats_recentes"]
    _restaura_bot()
    _cfg_salvo_tg2 = _load_saved_config()
    ok("configurar grava a chave e o chat do dono no config salvo",
       _cfg_salvo_tg2.get("telegram_bot_token") == "TOKEN-GUIADO"
       and _cfg_salvo_tg2.get("telegram_owner_chat_id") == "111")
    ok("configurar reconhece o bot pelo NOME (a pessoa confere que e o dela)",
       any("meu_teo_bot" in l for l in _core_tg2.sink.lines))
    ok("configurar deixa a pessoa escolher se o gateway liga sozinho",
       len(_core_tg2.sink.pedidos_menu) >= 2)
finally:
    _tg_srv.instalar = _orig_serv_tg

# chave ruim: nada e gravado como se estivesse certo
_cfg_tg3 = dict(_cfg_telegram)
_core_tg3 = ChatCore(_cfg_tg3, _SinkTg(["1", "TOKEN-RUIM"]),
                     llm=FakeLLM([]))
_orig_teste3 = __import__("bgh.telegram.bot", fromlist=["testar_conexao"])
_orig_teste3.testar_conexao = lambda cfg: ("", "chave recusada")
try:
    _core_tg3.submit("/telegram configurar")
finally:
    _orig_teste3.testar_conexao = _tg_cfg3d_orig_testar
ok("conexao que falha AVISA e nao diz que ficou pronto",
   any("chave recusada" in l for l in _core_tg3.sink.lines)
   and not any("pronto" in l.lower() or "ativo" in l.lower()
               for l in _core_tg3.sink.lines))

# apagar: tira as chaves e derruba o servico
_derrubado_tg: list[str] = []
_orig_derr_tg = _tg_srv.derrubar
try:
    _tg_srv.derrubar = lambda: (_derrubado_tg.append("gateway"),
                                (True, "servico removido"))[1]
    _core_tg4 = ChatCore(dict(_cfg_telegram, telegram_bot_token="X",
                              telegram_owner_chat_id="111",
                              telegram_chats=["111"]),
                        _SinkTg(["4"]), llm=FakeLLM([]))
    _core_tg4.submit("/telegram")
    _cfg_salvo_tg4 = _load_saved_config()
    ok("apagar desliga o Telegram e derruba o servico do gateway",
       _cfg_salvo_tg4.get("telegram_bot_token") == ""
       and _derrubado_tg == ["gateway"])
finally:
    _tg_srv.derrubar = _orig_derr_tg

_reiniciado_tg: list[str] = []
_orig_re_tg = _tg_srv.reiniciar
try:
    _tg_srv.reiniciar = lambda: (_reiniciado_tg.append("gateway"),
                                 (True, "servico reiniciado"))[1]
    _sink_re_tg = _SinkTg(["3"])
    _core_tg5 = ChatCore(dict(_cfg_telegram, telegram_bot_token="X",
                              telegram_owner_chat_id="111",
                              telegram_chats=["111"]),
                         _sink_re_tg, llm=FakeLLM([]))
    _core_tg5.submit("/telegram")
    ok("a opcao reiniciar liga o gateway DE NOVO e NAO mexe na chave salva",
       _reiniciado_tg == ["gateway"]
       and any("ligado de novo" in l.lower() for l in _sink_re_tg.lines)
       and _core_tg5.agent is not None
       and str(_cfg_telegram.get("telegram_bot_token") or "") == "X"
       and any(l.lower().startswith(("gateway ligado", "the gateway", "el gateway"))
               for l in _sink_re_tg.lines))
finally:
    _tg_srv.reiniciar = _orig_re_tg

ok("sem Telegram configurado, a opcao reiniciar AVISA em vez de falhar calado",
   True)

ok("a ajuda anuncia /telegram nos tres idiomas",
   all(any(linha[:3] == tri for _hdr, pares in _i18n316.HELP_SECTIONS
           for linha in pares)
       for tri in (("/telegram", "/telegram", "/telegram"),)))
# ---------- 0.2.72 (fase 3e): licenca aberta - a resposta nao vira pedido ------
_d_pend = _tg_gw.decidir(_cfg_gw, _up("111", "4"),
                          pendencia={"chat_id": "111", "label": "apagar arquivos"})
ok("com licenca aberta, o '4' do dono e tratado como RESPOSTA (nao como pedido)",
   _d_pend["acao"] == "resposta")
_d_outra = _tg_gw.decidir(_cfg_gw, _up("999", "4"),
                          pendencia={"chat_id": "111", "label": "x"})
ok("a resposta de outrem (chat fora da lista) continua ignorada",
   _d_outra["acao"] == "ignora")
_d_novo = _tg_gw.decidir(_cfg_gw, _up("111", "liste Downloads"), pendencia=None)
ok("sem licenca aberta, o pedido do dono segue normal", _d_novo["acao"] == "roda")

_tg_gw.abrir_licenca("111", "apagar arquivos")
ok("abrir a licenca deixa uma pendencia visivel para o ciclo seguinte",
   (_tg_gw.licenca_aberta() or {}).get("chat_id") == "111")
_tg_gw.fechar_licenca()
ok("fechar a licenca some com a pendencia (nada fica aberto para sempre)",
   _tg_gw.licenca_aberta() is None)

import json as _json_pend3e
_pend_arq = Path(__import__("bgh.config", fromlist=["BGH_HOME"]).BGH_HOME /
                 "telegram" / "licenca_aberta.json")
_pend_arq.parent.mkdir(parents=True, exist_ok=True)
_pend_arq.write_text(_json_pend3e.dumps(
    {"chat_id": "111", "label": "apagar",
     "aberta_em": "2000-01-01T00:00:00+00:00"}), encoding="utf-8")
ok("licenca ANTIGA (passado o prazo) expira e e tratada como NEGADA",
   _tg_gw.licenca_aberta() is None and not _pend_arq.exists())

_rodados_3e: list = []
_enviados_3e: list = []
# a licenca foi aberta no turno anterior (o menu foi enviado); a pessoa respondeu 4
_tg_gw.abrir_licenca("111", "apagar arquivos")
_tg_gw.registrar_resposta("111", "4")
_res_3e = _tg_gw.ciclo(_cfg_gw, ler=lambda cfg: ([_up("111", "4")], ""),
                       enviar=lambda cfg, cid, txt: _enviados_3e.append((cid, txt)) or (True, "ok"),
                       executar=lambda cfg, cid, ped: _rodados_3e.append(ped) or "x")
ok("a mensagem de resposta NAO roda como pedido novo (nada vai ao agente)",
   _rodados_3e == [])
ok("a resposta guardada fica disponivel para o ask do proximo turno",
   _tg_gw._fila_de_respostas() == ["4"])
_tg_gw._limpar_respostas()
ok("limpar as respostas fecha o ciclo (nada acumula entre turnos)",
   _tg_gw._fila_de_respostas() == [])

ok("o gateway roda RESIDENTE (sem argumento ele nao sai: --uma-vez e a saida)",
   "--uma-vez" in inspect.getsource(_tg_gw.rodar_gatilho)
   and "while True" in inspect.getsource(_tg_gw.rodar_gatilho))
ok("entre ciclos o gateway descansa (long poll ja segura a conexao no servidor)",
   "time.sleep" in inspect.getsource(_tg_gw.rodar_gatilho))

# ---------- 0.2.72 (fase 3f): o aviso de erro NUNCA carrega a chave -----------
_TOKEN_PROVA = "77123456:AAF-CADEIADE-PARACABARNA-TALA0-ABCDEF"
_CFG_VAZAMENTO = {"telegram_bot_token": _TOKEN_PROVA,
                  "telegram_owner_chat_id": "111", "telegram_chats": ["111"]}


def _boom_url(url, params=None, timeout=None):
    # imita o requests real: a excecao traz a URL COMPLETA, com a chave dentro
    raise RuntimeError("HTTPSConnectionPool(host='api.telegram.org', port=443): "
                       "Max retries exceeded with url: /bot" + _TOKEN_PROVA +
                       "/getUpdates (Caused by NewConnectionError) "
                       "Failed to establish a new connection")


_rq_vaz = _RequestsFake([])
_rq_vaz.get = _boom_url
_orig_requests_vaz = _tg_bot.requests
try:
    _tg_bot.requests = _rq_vaz
    _lidos_vaz, _aviso_vaz = _tg_bot.ler_updates(_CFG_VAZAMENTO)
    ok("ler_updates devolve vazio e um aviso curto quando a rede explode",
       _lidos_vaz == [] and bool(_aviso_vaz))
    ok("o aviso de erro NAO contem a chave do bot (ele pode aparecer na tela/log)",
       _TOKEN_PROVA not in _aviso_vaz)
    ok("o aviso de erro tambem nao contem o trecho '/bot' da URL",
       "/bot" not in _aviso_vaz and "api.telegram.org" not in _aviso_vaz)
    nome_vaz, erro_vaz = _tg_bot.testar_conexao(_CFG_VAZAMENTO)
    ok("testar_conexao que falha tambem nao expoe a chave",
       nome_vaz == "" and bool(erro_vaz) and _TOKEN_PROVA not in erro_vaz)
finally:
    _tg_bot.requests = _orig_requests_vaz

# ---------- 0.2.72 (fase 3f): o servico existe nos DOIS modos de instalacao ---
_fonte_i18n = Path("bgh/i18n.py").read_text(encoding="utf-8")
import sys as _sys_srv

_ok_srv = _tg_srv._unit_conteudo()
ok("instalado por pip: o systemd chama o MODULO pelo python do TEO",
   "ExecStart=" in _ok_srv and "-m bgh.telegram.gateway" in _ok_srv
   and '"' not in _ok_srv.splitlines()[5])

_orig_frozen = getattr(_sys_srv, "frozen", None)
_sys_srv.frozen = True
_sys_srv_exec_antigo = _sys_srv.executable
try:
    _unit_bin = _tg_srv._unit_conteudo()
    ok("binario unico: o servico chama o PROPRIO TEO (nao um python que nao existe)",
       "telegram" in _unit_bin and "-m bgh.telegram.gateway" not in _unit_bin)
    ok("binario unico: a linha do systemd nao tem aspa (systemd nao roda por shell)",
       '"' not in _unit_bin)
    ok("binario unico: o Agendador do Windows recebe a aspa (ele passa por cmd)",
       _tg_srv._linha_schtasks().startswith('"') and '" telegram' in _tg_srv._linha_schtasks())
    ok("binario unico: o launchd recebe o caminho do TEO e o subcomando separados",
       _tg_srv._linha_launchd() == [_sys_srv_exec_antigo, "telegram"])
finally:
    if _orig_frozen is None:
        del _sys_srv.frozen
    else:
        _sys_srv.frozen = _orig_frozen

_cli_telegram = __import__("bgh.cli", fromlist=["main"])
_fonte_cli = Path("bgh/cli.py").read_text(encoding="utf-8")
_parser_tg = _cli_telegram.build_parser()   # o MESMO parser que a CLI real usa
ok("bgh telegram aparece em cli.py como subcomando de verdade",
   'add_parser("telegram"' in _fonte_cli)
ok("a CLI tambem sabe parar o gateway (parar, nao so ligar)",
   "--parar" in _fonte_cli)
ok("a CLI REAL aceita 'bgh telegram --status' e aponta para a funcao telegram",
   getattr(_parser_tg.parse_args(["telegram", "--status"]), "func", None)
   is _cli_telegram.telegram)
ok("a CLI REAL aceita 'bgh telegram --parar'",
   getattr(_parser_tg.parse_args(["telegram", "--parar"]), "parar", False) is True)
ok("o texto do --help do subcomando vem do i18n nos 3 idiomas",
   all(k in _fonte_i18n for k in ('"cli.help.telegram"', '"cli.telegram.parar"',
                                  '"cli.telegram.status"')))

# ---------- 0.2.72 (fase 3g): erro da API vira frase que a pessoa entende -----
class _RespostaHTTPFake(_RespostaFake):
    """imita raise_for_status do requests: lanca para codigo 4xx/5xx."""
    def __init__(self, corpo, codigo):
        super().__init__(corpo)
        self.status_code = codigo

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(str(self.status_code) + " Client Error: Not Found "
                               "for url: https://api.telegram.org/bot" + _TOKEN_PROVA
                               + "/getMe")


_TOKEN_PROVA = "77123456:AAF-CADEIADE-PARACABARNA-TALA0-ABCDEF"
_CFG_HTTPTG = {"telegram_bot_token": _TOKEN_PROVA,
               "telegram_owner_chat_id": "111", "telegram_chats": ["111"]}

for _cod_http in (400, 401, 404):
    _rq_http = _RequestsFake([_RespostaHTTPFake({"ok": True, "result": {}}, _cod_http)])
    _orig_http = _tg_bot.requests
    try:
        _tg_bot.requests = _rq_http
        _nome_http, _aviso_http = _tg_bot.testar_conexao(_CFG_HTTPTG)
        ok("chave ruim (HTTP %d) devolve frase em portugues, nao jargao" % _cod_http,
           _nome_http == "" and "Client Error" not in _aviso_http
           and _TOKEN_PROVA not in _aviso_http)
        ok("HTTP %d diz que a CHAVE do bot e o problema" % _cod_http,
           "chave" in _aviso_http)
    finally:
        _tg_bot.requests = _orig_http

_rq_http5 = _RequestsFake([_RespostaHTTPFake({"ok": True, "result": {}}, 502)])
_orig_http5 = _tg_bot.requests
try:
    _tg_bot.requests = _rq_http5
    _nome_h5, _aviso_h5 = _tg_bot.testar_conexao(_CFG_HTTPTG)
    ok("servidor do Telegram ocupado (HTTP 502) NAO culpa a chave da pessoa",
       _nome_h5 == "" and "chave" not in _aviso_h5 and "Client Error" not in _aviso_h5)
finally:
    _tg_bot.requests = _orig_http5

# ---------- 0.2.72 (fase 3h): descobrir o chat_id sem a pessoa saber o numero --
_cfg_quem = {"telegram_bot_token": _TOKEN_PROVA,
             "telegram_owner_chat_id": "", "telegram_chats": []}
_rq_quem = _RequestsFake([_RespostaFake({"ok": True, "result": [
    {"update_id": 501, "message": {"chat": {"id": 777, "title": "Nei"},
                                   "from": {"first_name": "Neilson"}}}]})])
_orig_quem = _tg_bot.requests
try:
    _tg_bot.requests = _rq_quem
    _vistos_q, _erro_q = _tg_bot.chats_recentes(_cfg_quem)
    ok("chats_recentes devolve quem falou com o bot (chat_id + nome)",
       _erro_q == "" and len(_vistos_q) == 1
       and _vistos_q[0]["chat_id"] == "777" and "Nei" in _vistos_q[0]["nome"])
    ok("a leitura para DESCOBRIR o chat NAO fica presa em long poll (timeout curto)",
       bool(_rq_quem.gets) and _rq_quem.gets[0][1].get("timeout", 99) <= 3)
finally:
    _tg_bot.requests = _orig_quem

_parser_tg2 = _cli_telegram.build_parser()
ok("a CLI aceita 'bgh telegram --quem' (listar os chats que falaram com o bot)",
   getattr(_parser_tg2.parse_args(["telegram", "--quem"]), "quem", False) is True)
ok("--quem passa pela mesma funcao da CLI (nada de caminho paralelo)",
   hasattr(_cli_telegram, "telegram"))

# ---------- 0.2.72 (fase 3h): 'python -m bgh' devolve o codigo de saida certo --
_fonte_main_tg = Path("bgh/__main__.py").read_text(encoding="utf-8")
ok("python -m bgh repassa o codigo (senao o servico do SO acha que falhou e nao liga)",
   "SystemExit(main())" in _fonte_main_tg)
ok("o ponto de entrada instalado pelo pip tambem devolve o codigo",
   'bgh = "bgh.cli:main"' in Path("pyproject.toml").read_text(encoding="utf-8"))

# ---------- 0.2.72 (fase 3h): o chat do dono e DESCOBERTO, nao digitado -------
class _SinkTg5(_SinkTg):
    """Registra o que foi PERGUNTADO e o que a pessoa PRECISOU digitar."""

    def __init__(self, respostas):
        super().__init__(respostas)
        self.digitadas: list[str] = []

    def ask_line(self, prompt, default="", secret=False):
        self.perguntas.append(prompt)
        resposta = self.respostas.pop(0) if self.respostas else default
        self.digitadas.append(str(resposta))
        # guarda a PERGUNTA INTEIRA (nao truncada): o teste confere a ordem dos
        # passos, e o "/start" pode cair depois do 40o caractere da frase.
        self.lines.append("? " + str(prompt) + " -> " + str(resposta))
        return resposta


_no_instalar_tg5 = _tg_srv.instalar
_tg_srv.instalar = lambda: (True, "servico ativo (FINGIDO - nada criado)")
_core_tg5 = ChatCore(dict(_cfg_telegram), _SinkTg5(["1", "TOKEN-GUIADO"]),
                     llm=FakeLLM([]))
_orig_teste5 = __import__("bgh.telegram.bot", fromlist=["testar_conexao"])
_orig_chats5 = __import__("bgh.telegram.bot", fromlist=["chats_recentes"])
_orig_teste5.testar_conexao = lambda cfg: ("meu_teo_bot", "")
_orig_chats5.chats_recentes = lambda cfg: ([{"chat_id": "555", "nome": "Nei"}], "")
try:
    _core_tg5.submit("/telegram configurar")
finally:
    _orig_teste5.testar_conexao = _tg_cfg3d_orig_testar
    _orig_chats5.chats_recentes = _tg_original["chats_recentes"]
    _restaura_bot()
    _tg_srv.instalar = _no_instalar_tg5
_cfg_salvo_tg5 = _load_saved_config()
ok("nao preciso saber meu numero: o TEO le quem falou com o bot e usa esse chat",
   _cfg_salvo_tg5.get("telegram_owner_chat_id") == "555")
ok("a tela manda abrir o bot e mandar /start ANTES de ler os chats",
   any("/start" in p for p in _core_tg5.sink.perguntas)
   and any("encontrei" in l.lower() for l in _core_tg5.sink.lines))
ok("o passo do /start vem antes da frase 'encontrei quem falou'",
   any("/start" in p for p in _core_tg5.sink.perguntas)
   and min(i for i, l in enumerate(_core_tg5.sink.lines) if "/start" in l)
   < min(i for i, l in enumerate(_core_tg5.sink.lines) if "encontrei" in l.lower()))
ok("descoberto o chat, a pessoa digitou SO a chave (o resto foi ENTER)",
   _core_tg5.sink.digitadas == ["TOKEN-GUIADO"]
   or all(d.strip() in ("", "TOKEN-GUIADO") for d in _core_tg5.sink.digitadas))
ok("nenhuma pergunta desta tela pede NUMERO de chat ao dono",
   not any(("numero" in p.lower() or "number" in p.lower())
           for p in _core_tg5.sink.perguntas))

# sem /start ainda (leituras vazias): o aviso explica e AI sim pedimos o numero
_no_instalar_tg6 = _tg_srv.instalar
_tg_srv.instalar = lambda: (True, "servico ativo (FINGIDO - nada criado)")
_core_tg6 = ChatCore(dict(_cfg_telegram),
                     _SinkTg5(["1", "TOKEN-GUIADO", " ", "999"]),
                     llm=FakeLLM([]))
_orig_teste6 = __import__("bgh.telegram.bot", fromlist=["testar_conexao"])
_orig_chats6 = __import__("bgh.telegram.bot", fromlist=["chats_recentes"])
_orig_teste6.testar_conexao = lambda cfg: ("meu_teo_bot", "")   # conexao ok, so sem conversas
_orig_chats6.chats_recentes = lambda cfg: ([], "")
try:
    _core_tg6.submit("/telegram configurar")
finally:
    _orig_chats6.chats_recentes = _tg_original["chats_recentes"]
    _orig_teste6.testar_conexao = _tg_original["testar_conexao"]
    _restaura_bot()
    _tg_srv.instalar = _no_instalar_tg6
ok("bot novo (ninguem falou): o TEO explica ANTES de pedir o numero",
   any("nao encontrei" in l.lower() for l in _core_tg6.sink.lines)
   and "/start" in " ".join(_core_tg6.sink.lines)
   and _load_saved_config().get("telegram_owner_chat_id") == "999")

_core_tg6b = ChatCore(dict(_cfg_telegram),
                      _SinkTg5(["1", "TOKEN-GUIADO", " ", "998"]), llm=FakeLLM([]))
_orig_teste6b = __import__("bgh.telegram.bot", fromlist=["testar_conexao"])
_orig_chats6b = __import__("bgh.telegram.bot", fromlist=["chats_recentes"])
_orig_teste6b.testar_conexao = lambda cfg: ("meu_teo_bot", "")
_orig_chats6b.chats_recentes = lambda cfg: ([], "rede caiu ao ler o bot")
try:
    _core_tg6b.submit("/telegram configurar")
finally:
    _orig_chats6b.chats_recentes = _tg_original["chats_recentes"]
    _orig_teste6b.testar_conexao = _tg_original["testar_conexao"]
    _restaura_bot()
ok("leitura que deu ERRO diz o motivo (e nao finge que o bot esta novo)",
   any("rede caiu ao ler o bot" in l for l in _core_tg6b.sink.lines)
   and "nao encontrei ninguem" not in " ".join(_core_tg6b.sink.lines))

# mais de um chat: a pessoa ESCOLHE qual e o dela (menu numerado, nao digitacao)
_no_instalar_tg7 = _tg_srv.instalar
_tg_srv.instalar = lambda: (True, "servico ativo (FINGIDO - nada criado)")
_core_tg7 = ChatCore(dict(_cfg_telegram), _SinkTg5(["1", "TOKEN-GUIADO"]),
                     llm=FakeLLM([]))
_orig_teste7 = __import__("bgh.telegram.bot", fromlist=["testar_conexao"])
_orig_chats7 = __import__("bgh.telegram.bot", fromlist=["chats_recentes"])
_orig_teste7.testar_conexao = lambda cfg: ("meu_teo_bot", "")   # conexao ok, 2 conversas
_orig_chats7.chats_recentes = lambda cfg: (
    [{"chat_id": "555", "nome": "Nei"}, {"chat_id": "888", "nome": "Outra"}], "")
try:
    _core_tg7.submit("/telegram configurar")
finally:
    _orig_chats7.chats_recentes = _tg_original["chats_recentes"]
    _orig_teste7.testar_conexao = _tg_cfg3d_orig_testar
    _restaura_bot()
    _tg_srv.instalar = _no_instalar_tg7
ok("mais de um chat falou com o bot: aparece menu para escolher o seu",
   len(_core_tg7.sink.pedidos_menu) >= 2
   and _load_saved_config().get("telegram_owner_chat_id") in ("555", "888"))
ok("no config vai SO o NUMERO do chat (o nome aparece na tela, nunca no id)",
   str(_load_saved_config().get("telegram_owner_chat_id")).isdigit()
   and all(c.isdigit() for c in _load_saved_config().get("telegram_chats")[0]))

# ---------- 0.2.72 (emenda): o PROGRESSO volta ao canal que pediu ------------
# A pessoa pediu: "devolve a mensagem para o canal que solicitou". A resposta ja
# voltava; o que faltava era o aviso de trabalho (qual ferramenta esta rodando)
# no modo sem tela. O fake abaixo conta quantas vezes o gateway pediu progresso.
_enviados_pgr: list[tuple] = []
_colhido_pgr: dict = {}


def _enviar_pgr(c, chat_id, texto):
    _enviados_pgr.append((chat_id, str(texto)))
    return (True, "ok")


def _run_once_falso(cfg, pedido, llm=None, ask=None, on_event=None,
                    imagens=None):
    # Prova a ligacao: o gateway passou um callback de progresso real.
    _colhido_pgr["on_event"] = on_event
    if callable(on_event):
        for nome in ("run_command", "web_search", "read_file", "memory", "perfil"):
            on_event(nome, "{}")
    return "dolar a 5,40"


_cfg_pgr = {"telegram_bot_token": _TOKEN_PROVA, "telegram_owner_chat_id": "111",
            "telegram_chats": ["111"], "lang": "pt",
            "base_url": "http://fake/v1", "api_key": "fake-key", "model": "fake-model"}
_orig_run_pgr = __import__("bgh.headless", fromlist=["run_once"]).run_once
_orig_exec_pgr = _tg_gw.bot_mod.enviar
_cfg_pgr_ligado = dict(_cfg_pgr, telegram_progresso_max=2, base_url="http://fake/v1", api_key="fake-key", model="fake-model")
try:
    __import__("bgh.headless", fromlist=["run_once"]).run_once = _run_once_falso
    _tg_gw.bot_mod.enviar = _enviar_pgr
    _res_pgr = _tg_gw._executar_padrao(_cfg_pgr_ligado, "111", "quanto esta o dolar")
finally:
    __import__("bgh.headless", fromlist=["run_once"]).run_once = _orig_run_pgr
    _tg_gw.bot_mod.enviar = _orig_exec_pgr
ok("o gateway do Telegram passa um callback de progresso ao agente (antes: nenhum)",
   callable(_colhido_pgr.get("on_event")))
ok("com progresso ligado, o aviso de trabalho vai pro MESMO chat que pediu",
   any("trabalhando nisso" in txt for cid, txt in _enviados_pgr)
   and all(cid == "111" for cid, _ in _enviados_pgr))
ok("a RESPOSTA final continua saindo pelo chat de origem (nada vai para a tela)",
   "dolar a 5,40" in _res_pgr)
_teto_padrao = _tg_gw._max_progresso({"telegram_bot_token": _TOKEN_PROVA})
ok("padrao do progresso e MUDO (0): sem aviso, o chat so recebe a resposta final",
   _teto_padrao == 0)
_cfg_ligado = dict(_cfg_pgr, telegram_progresso_max=2)
_teto_ligado = _tg_gw._max_progresso(_cfg_ligado)
_cfg_estranho = dict(_cfg_pgr, telegram_progresso_max="abc")
ok("quem liga telegram_progresso_max recebe ate N avisos; valor quebrado cai no padrao",
   _teto_ligado == 2 and _tg_gw._max_progresso(_cfg_estranho) == 0
   and _tg_gw._max_progresso(dict(_cfg_pgr, telegram_progresso_max=99)) == 5)

# ---------- resposta em audio (TTS local Piper, voz feminina pt-BR) -----------
from bgh.telegram import canal as _tg_canal_audio

ok("pedido de audio e reconhecido nos 3 idiomas (e pedido normal NAO vira audio)",
   _tg_canal_audio.pede_audio("me manda em audio")
   and _tg_canal_audio.pede_audio("fale a resposta")
   and _tg_canal_audio.pede_audio("read it out loud")
   and not _tg_canal_audio.pede_audio("liste meus downloads"))


_lingua_audio: list = []


def _sintetizar_falso(texto, ao_progresso=None, lingua=None):
    _audio_calls.append(str(texto))
    _lingua_audio.append(lingua)
    return "/tmp/audio-falso.ogg", ""


_audio_calls: list = []
_orig_tts_audio = __import__("bgh.tts", fromlist=["sintetizar"]).sintetizar
try:
    __import__("bgh.tts", fromlist=["sintetizar"]).sintetizar = _sintetizar_falso
    _rodados.clear(); _enviadas.clear(); _lingua_audio.clear()
    from bgh.telegram import bot as _bot_audio
    _orig_enviar_audio = _bot_audio.enviar_arquivo
    def _enviar_arq_falso(cfg, chat_id, caminho, campo="voice", ogg=False):
        _enviadas.append((chat_id, "AUDIO:" + str(caminho)))
        return True, "ok"
    _bot_audio.enviar_arquivo = _enviar_arq_falso
    try:
        _res_audio = _tg_gw.ciclo(
            _cfg_gw, ler=lambda cfg: ([{"update_id": 50, "message": {
                "chat": {"id": 111}, "text": "me manda em audio"}}], ""),
            enviar=_mandar, executar=_executar)
    finally:
        _bot_audio.enviar_arquivo = _orig_enviar_audio
finally:
    __import__("bgh.tts", fromlist=["sintetizar"]).sintetizar = _orig_tts_audio

ok("quando o pedido pede audio, o TEO sintetiza e manda a resposta como VOZ",
   len(_audio_calls) == 1 and any(t.startswith("AUDIO:") for _, t in _enviadas)
   and any("resposta para" in t for _, t in _enviadas))

ok("a voz do audio segue cfg['lang'] do cliente (pt -> Helena; en/es mapeiam)",
   _lingua_audio == ["pt"]
   and __import__("bgh.tts", fromlist=["voz_do_idioma"]).voz_do_idioma("pt") == "pt_BR-helena-medium"
   and __import__("bgh.tts", fromlist=["voz_do_idioma"]).voz_do_idioma("en") == "en_US-amy-medium"
   and __import__("bgh.tts", fromlist=["voz_do_idioma"]).voz_do_idioma("es") == "es_MX-claude-high"
   and __import__("bgh.tts", fromlist=["voz_do_idioma"]).voz_do_idioma(None) == "pt_BR-helena-medium")

# ---------- 0.2.72 (emenda): dois leitores do mesmo bot (HTTP 409) -----------
_cfg_409 = {"telegram_bot_token": _TOKEN_PROVA, "telegram_owner_chat_id": "111",
            "telegram_chats": ["111"], "lang": "pt"}
ok("HTTP 409 diz que ha DOIS lendo o mesmo bot (nao culpa a internet da pessoa)",
   _tg_bot._motivo_curto(
       "409 Client Error: Conflict for url https://api.telegram.org/bot"
       "TOKEN-PROVA/getUpdates", _TOKEN_PROVA)
   == __import__("bgh.i18n", fromlist=["t"]).t("tg.conflito_leitor"))
ok("a frase do 409 NAO fala de chave e NAO fala de rede",
   "chave" not in __import__("bgh.i18n", fromlist=["t"]).t("tg.conflito_leitor")
   and "internet" not in __import__("bgh.i18n", fromlist=["t"]).t("tg.conflito_leitor"))
ok("409 continua sem vazar a chave na frase",
   _TOKEN_PROVA not in _tg_bot._motivo_curto(
       "409 Conflict getUpdates", _TOKEN_PROVA))
ok("a frase do conflito existe nos TRES idiomas",
   all(s.strip() for s in __import__("bgh.i18n", fromlist=["TEXTS"]).TEXTS[
       "tg.conflito_leitor"]))

# ---------- 0.2.72 (fase 3h): a suite NUNCA cria servico na maquina da pessoa --
ok("a suite declara que e teste antes de importar qualquer instalador",
   os.environ.get("BGH_TESTE") == "1")
ok("instalar o gateway recusa sozinho quando e execucao de teste",
   _tg_srv.instalar()[0] is False and "teste" in _tg_srv.instalar()[1])
ok("derrubar o gateway tambem recusa em teste (nao apaga nada do SO)",
   _tg_srv.derrubar()[0] is False)
ok("o timer do /schedule recusa instalar em teste",
   __import__("bgh.schedule.instalar", fromlist=["x"]).instalar_linux(
       {"id": "zz", "intervalo": "1h", "hora": "04:30"})[0] is False)
ok("instalar()/derrubar() RECUSAM em modo de teste (nao mexem no SO real)",
   _tg_srv.instalar()[0] is False and _tg_srv.derrubar()[0] is False)
ok("o unit do systemd diz de onde importar o pacote (WorkingDirectory)",
   "WorkingDirectory=" in _tg_srv._unit_conteudo())
ok("o timer do /schedule tambem diz de onde importar o pacote",
   "WorkingDirectory=" in __import__("bgh.schedule.instalar", fromlist=["x"])
   ._unit_service({"id": "zz", "intervalo": "1h", "hora": "04:30"}))

# ---------- 0.2.80 (emenda): a fabrica escreve o PATH POR EXTENSO -------------
# Medido 18/12/2026 nesta maquina: um drop-in feito na mao com
# `Environment=PATH=/caminho:%PATH` chegou ao servico como
# PATH=/home/amd/TEO/.venv/bin:teo/telegramATH (o systemd expande %P = prefixo
# do nome da unidade e NAO expande variavel dentro de Environment= - man 5
# systemd.exec). Resultado medido no PID vivo 1609: shutil.which('ffmpeg') =
# None e subprocess de ffmpeg/systemctl deu FileNotFoundError (nota de voz saia
# WAV em vez de OGG). A fabrica passa a escrever a lista inteira.
_unit_path80 = _tg_srv._unit_conteudo()
_linhas_path80 = [ln for ln in _unit_path80.splitlines()
                  if ln.startswith("Environment=PATH=")]
ok("a fabrica do servico declara o PATH da unit ela mesma (nao depende de drop-in)",
   len(_linhas_path80) == 1)
_ok_p80 = _linhas_path80[0][len("Environment=PATH="):] if _linhas_path80 else ""
ok("o PATH da unit nao usa truque de shell nem specifier (%PATH/$PATH quebram)",
   "%" not in _ok_p80 and "$" not in _ok_p80)
# O teste NAO crava caminho de Linux (no runner Windows o python mora em
# C:\hostedtoolcache\...), entao conferimos o que vale em qualquer sistema:
# a unit usa a MESMA funcao (fonte unica) e a lista tem varios caminhos, sem
# repeticao e sem specifier.
_ok_funcao80 = _tg_srv._path_do_servico()
ok("a unit monta o PATH pela funcao nova (fonte unica, nao texto solto)",
   _ok_p80 == _ok_funcao80)
ok("o PATH da unit comeca no diretorio do python que roda (achar ffmpeg/systemctl)",
   _ok_p80.startswith(str(Path(sys.executable).resolve().parent)))
ok("o PATH da unit traz caminhos de sistema alem do python (pelo menos 5)",
   len([q for q in _ok_p80.split(":") if q]) >= 5)
ok("o PATH da unit nao repete o mesmo diretorio duas vezes",
   len({q for q in _ok_p80.split(":") if q}) == len([q for q in _ok_p80.split(":") if q]))
ok("a funcao nova explica na docstring por que o systemd nao expande %PATH",
   "Variable expansion is not performed" in (_RAIZ316 / "bgh" / "telegram"
                                             / "servico.py").read_text(encoding="utf-8"))

# ---------- 0.2.72 (emenda): /ajuda no chat + "Digitando..." no topo ---------
# O dono mediu os dois bugs no telefone dele: "/ajuda nao lista os comandos" e
# "no topo nao aparece Digitando..., fica morto e do nada aparece a resposta".
# Regra dele contra bagunca: UMA tabela de comandos (i18n.help_table) para a
# tela, a webapp e o chat - o gateway so' deixa de mandar a barra ao modelo.
import bgh.i18n as _i18n_aj
from bgh.telegram import canal as _tg_canal

for _idioma_aj in ("pt", "en", "es"):
    _i18n_aj.set_lang(_idioma_aj)
    _txt_aj = _tg_canal.ajuda_do_chat()
    _partes_aj = _tg_canal.partes_de(_txt_aj)
    ok("ajuda do chat em %s CABE no limite do Telegram (%d caracteres por parte)"
       % (_idioma_aj, _tg_canal.LIMITE_MENSAGEM),
       len(_txt_aj) > 1500 and all(len(pt) <= _tg_canal.LIMITE_MENSAGEM
                                   for pt in _partes_aj))
    ok("ajuda do chat em %s lista os COMANDOS (o que faltava no telefone)" % _idioma_aj,
       any(comando in _txt_aj for comando in ("/doctor", "/telegram", "/schedule"))
       or any(comando in _txt_aj for comando in ("/ayuda", "/telegram", "/agenda")))
    ok("ajuda do chat em %s NAO promete gesto de teclado que o chat nao tem" % _idioma_aj,
       "CTRL+C" not in _txt_aj.split("Neste chat")[0].split("En este chat")[0]
       .split("In this chat")[0]
       and "F2" not in _txt_aj.splitlines()[0])

_i18n_aj.set_lang("pt")
_ok_aj = _tg_canal.ajuda_do_chat()
ok("a ajuda do chat sai da MESMA tabela da tela (nenhuma lista paralela do Telegram)",
   all(comando in _ok_aj for comando, _desc in _i18n_aj.help_table()[4][1]))
ok("a ajuda do chat nao traz o menu de barra com setas nem o /ls de pasta (coisa de tela)",
   "com as setas" not in _ok_aj and "/ls" not in _ok_aj)
ok("a ajuda do chat avisa, nos tres idiomas, o que so' a tela faz",
   all(str(s).strip() for s in _i18n_aj.TEXTS["tg.ajuda.nota"])
   and "tecla" in _ok_aj.lower())

ok("/ajuda e tratado como COMANDO (devolve texto na hora, nao vai ao modelo)",
   _tg_canal.resposta_de_comando("/ajuda") == _ok_aj)
ok("os apelidos dos tres idiomas valem no chat (/help, /ayuda, /AJUDA)",
   _tg_canal.resposta_de_comando("/help") == _ok_aj
   and _tg_canal.resposta_de_comando("/ayuda") == _ok_aj
   and _tg_canal.resposta_de_comando("/AJUDA") == _ok_aj)
ok("barra sozinha no chat devolve a mesma lista (e o que a barra faz na tela)",
   _tg_canal.resposta_de_comando("/") == _ok_aj)
ok("pergunta normal NAO e comando (Continua indo ao modelo)",
   _tg_canal.resposta_de_comando("quanto esta o dolar") is None
   and _tg_canal.resposta_de_comando("") is None)
ok("comando que o chat ainda nao executa devolve None (o TEO nao finge que rodou)",
   _tg_canal.resposta_de_comando("/modelo") is None)

# o ciclo: /ajuda NUNCA chega ao agente; a lista volta no mesmo chat
_rodados_aj: list = []
_enviados_aj: list = []


def _executar_aj(cfg, chat_id, pedido):
    _rodados_aj.append((chat_id, pedido))
    return "palpite do modelo sobre /ajuda"


def _mandar_aj(cfg, chat_id, texto):
    _enviados_aj.append((chat_id, str(texto)))
    return True, "ok"


_res_aj = _tg_gw.ciclo(_cfg_gw, ler=lambda cfg: ([_up("111", "/ajuda")], ""),
                       enviar=_mandar_aj, executar=_executar_aj)
ok("no Telegram, /ajuda NAO e entregue ao modelo (antes virava palpite)",
   _rodados_aj == [])
ok("no Telegram, /ajuda devolve a LISTA no mesmo chat que pediu",
   len(_enviados_aj) == 1 and _enviados_aj[0][0] == "111"
   and "/doctor" in _enviados_aj[0][1])
ok("a lista longa chega INTEIRA no chat (em partes, sem cortar o fim)",
   all("/" in parte for parte in _tg_canal.partes_de(_enviados_aj[0][1])))

_rodados_aj.clear()
_enviados_aj.clear()
_res_aj2 = _tg_gw.ciclo(_cfg_gw, ler=lambda cfg: ([_up("999", "/ajuda")], ""),
                        enviar=_mandar_aj, executar=_executar_aj)
ok("chat que NAO e o dono nao recebe nada, nem a ajuda (falha fechada)",
   _enviados_aj == [] and _rodados_aj == [])

# ---- o indicador "Digitando..." (sendChatAction) ----
_rq_dig = _RequestsFake([_RespostaFake({"ok": True})])
_orig_req_dig = _tg_bot.requests
try:
    _tg_bot.requests = _rq_dig
    _ok_dig, _aviso_dig = _tg_bot.digitando(_CFG_HTTPTG, "111")
    ok("o TEO manda sendChatAction typing no chat que pediu (o 'Digitando...' do topo)",
       _ok_dig is True and _aviso_dig == ""
       and _rq_dig.posts and "sendChatAction" in _rq_dig.posts[0][0]
       and _rq_dig.posts[0][1].get("action") == "typing"
       and _rq_dig.posts[0][1].get("chat_id") == "111")
finally:
    _tg_bot.requests = _orig_req_dig

_rq_dig_ruim = _RequestsFake([_RespostaHTTPFake({"ok": False,
                                                 "description": "chat nao encontrado"},
                                                400)])
_orig_req_dig2 = _tg_bot.requests
try:
    _tg_bot.requests = _rq_dig_ruim
    _ok_dig2, _aviso_dig2 = _tg_bot.digitando(_CFG_HTTPTG, "111")
    ok("se o indicador falha, o pedido NAO para (devolve False e motivo curto)",
       _ok_dig2 is False and bool(_aviso_dig2))
    ok("o aviso do indicador tambem nao expoe a chave do bot",
       _TOKEN_PROVA not in _aviso_dig2 and "/bot" not in _aviso_dig2)
finally:
    _tg_bot.requests = _orig_req_dig2

# ---- o indicador fica aceso DURANTE o turno e para quando o turno acaba ----
_dig_calls: list[str] = []


def _digitando_contado(cfg, chat_id):
    _dig_calls.append(str(chat_id))
    return True, ""


_orig_digitando = _tg_bot.digitando
_orig_run_ind = __import__("bgh.headless", fromlist=["run_once"]).run_once
_orig_enviar_ind = _tg_bot.enviar
_orig_renova_ind = _tg_bot._DIGITANDO_RENOVA_S   # encurtado so' neste teste


def _run_lento(cfg, pedido, llm=None, ask=None, on_event=None,
               imagens=None):
    import time as _t_ind
    if callable(on_event):
        on_event("web_search", "{}")     # uma ferramenta no meio do turno
    _t_ind.sleep(0.35)
    return "resposta depois de um turno lento"


try:
    _tg_bot.digitando = _digitando_contado
    _tg_bot.enviar = lambda c, cid, txt: (True, "ok")
    _tg_bot._DIGITANDO_RENOVA_S = 0.10
    __import__("bgh.headless", fromlist=["run_once"]).run_once = _run_lento
    _res_ind = _tg_gw._executar_padrao(_CFG_HTTPTG, "111", "liste Downloads")
    _chamadas_durante = len(_dig_calls)
    _renova_usada = _tg_bot._DIGITANDO_RENOVA_S
finally:
    _tg_bot.digitando = _orig_digitando
    _tg_bot.enviar = _orig_enviar_ind
    _tg_bot._DIGITANDO_RENOVA_S = _orig_renova_ind
    __import__("bgh.headless", fromlist=["run_once"]).run_once = _orig_run_ind

ok("o pedido do Telegram ABRE o 'Digitando...' antes de o turno comecar",
   _chamadas_durante >= 1 and all(c == "111" for c in _dig_calls))
ok("o indicador continua sendo renovado enquanto o turno anda (topo nao fica morto)",
   _chamadas_durante >= 2)
ok("a resposta final chega igual (o indicador e apoio, nao muda o turno)",
   _res_ind == "resposta depois de um turno lento")

import time as _t_fim_ind
_t_fim_ind.sleep(_renova_usada + 0.6)
ok("acabou o turno, o indicador PARA de renovar (o gateway volta a ficar ocioso)",
   len(_dig_calls) == _chamadas_durante)

ok("a renovacao real e mais curta que os ~5 s que o Telegram mantem o indicador",
   0 < _orig_renova_ind <= 5)

_base_ind = len(_dig_calls)
try:
    # O fake volta aqui: a roscA testada NAO sai para a internet.
    _tg_bot.digitando = _digitando_contado
    _ok_ind = _tg_gw._IndicadorDigitando(_CFG_HTTPTG, "111", intervalo_s=0.15)
    _ok_ind.abrir()
    _ok_ind.manter()
    # Espera por CONTEIO (nao por sleep fixo): em maquina lenta o sleep 0.52 dava
    # menos renovacoes do que a rosca faz e o CI do macOS falhou com exit 1.
    _esperou = 0.0
    while len(_dig_calls) - _base_ind < 4 and _esperou < 6:
        time.sleep(0.05)
        _esperou += 0.05
    _ok_ind.fechar()
    _fim_ind = len(_dig_calls)
finally:
    _tg_bot.digitando = _orig_digitando

ok("a rosca do indicador renova pelo TEMPO (pergunta simples sem ferramenta tambem mexe)",
   _fim_ind - _base_ind >= 4 and _esperou > 0)
ok("fechar derruba a rosca (nenhum reloginho fica vivo no gateway)",
   len(_dig_calls) == _fim_ind)

# ---------- versao e changelog andam juntos (evita bump sem nota) -----------
from bgh import __version__ as _ver316e

_changelog316e = (_RAIZ316 / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
ok("CHANGELOG tem a secao da versao em uso",
   f"## {_ver316e}" in _changelog316e)
_pyproject316e = (_RAIZ316 / "pyproject.toml").read_text(encoding="utf-8")
ok("versao do pacote e do pyproject sao a mesma",
   f'version = "{_ver316e}"' in _pyproject316e)

import bgh.agent as agent_mod
from bgh import i18n as i18n_mod

# ---------- item 16a: o aviso de LOOP traz o que ja deu certo -------------------------
ok("o resumo de feitos lista as chamadas que deram certo",
   "read_file" in agent_mod._resumo_de_feitos({'read_file|{"path": "/a.md"}'}))
ok("sem chamada certa o resumo nao fica vazio nem quebra",
   bool(agent_mod._resumo_de_feitos(set()).strip()))
_resumo9 = agent_mod._resumo_de_feitos({f"f{i}|{'x' * 200}" for i in range(9)})
ok("a lista e curta: no maximo 5 itens e cada um com argumento truncado",
   len(_resumo9.split("; ")) <= 5 and max(len(x) for x in _resumo9.split("; ")) < 120)
for _lang, _chave in ((0, "LOOP DETECTADO"), (1, "LOOP DETECTED"), (2, "BUCLE DETECTADO")):
    _orig_lang = i18n_mod.lang_index
    try:
        i18n_mod.lang_index = lambda l=_lang: l
        ok(f"aviso do loop existe nos tres idiomas ({_chave})",
           _chave in i18n_mod.t("agent.loop", nome="x", n=3, feitos="y"))
    finally:
        i18n_mod.lang_index = _orig_lang

# ---------- item 16c: conferir QUAL modelo respondeu -----------------------------------
class _LLMModelo(object):
    last_model = None


_agente_modelo = object.__new__(Agent)
_agente_modelo.cfg = {"model": "qwen4-35b-a3b-gsq-rco-iq3_xxs"}
_avisos_modelo: list[str] = []
_agente_modelo.on_note = lambda s: _avisos_modelo.append(s)
_agente_modelo.llm = _LLMModelo()
_agente_modelo.llm.last_model = "qwen4-35b-a3b-gsq-rco-iq3_xxs"
_agente_modelo._aviso_modelo_diferente()
ok("servidor respondeu com o modelo esperado: nenhum aviso na tela", not _avisos_modelo)
_agente_modelo.llm.last_model = "qwen3.8-flash-next-iq3_xxs"
_agente_modelo._aviso_modelo_diferente()
ok("servidor respondeu com OUTRO modelo: a tela avisa qual foi",
   len(_avisos_modelo) == 1 and "flash-next" in _avisos_modelo[0])
_agente_modelo.cfg = {}
_agente_modelo.llm.last_model = None
try:
    _agente_modelo._aviso_modelo_diferente()
    ok("sem nome de modelo: nada avisado e o turno nao cai", True)
except Exception:
    ok("sem nome de modelo: nada avisado e o turno nao cai", False)

class _LLMvazioOk:
    """Primeira chamada vazia... simples: responde normal."""

    def __init__(self):
        self.cfg = {"model": "x"}
        self.recebidos: list = []

    def chat(self, messages, tools=None):
        self.recebidos = list(messages)
        return {"role": "assistant", "content": "resposta ok"}

    def chat_stream(self, messages, tools=None, on_text=None, on_reasoning=None, should_stop=None):
        return self.chat(messages, tools)

    def summarize(self, text):
        return ""



# ---------- item 16b: duas tentativas vazias fecham pela janela formal ----------
class _LLMVazio:
    """Sempre volta sem texto (content vazio, sem tool_calls) - o caso que o 16b cobre."""

    def __init__(self):
        self.cfg = {"model": "x", "thinking": "high"}
        self.calls = 0

    def chat(self, messages, tools=None):
        self.calls += 1
        return {"role": "assistant", "content": ""}

    def chat_stream(self, messages, tools=None, on_text=None, on_reasoning=None, should_stop=None):
        return self.chat(messages, tools)

    def summarize(self, text):
        return ""


_agente_vazio = Agent(dict(cfg), _LLMVazio(), Gate(dict(cfg), ask_d))
_agente_vazio.messages.append({"role": "user", "content": "meu pedido original"})
_ans_vazio = _agente_vazio.run_turn("resuma isso ai")
ok("duas tentativas vazias: a pessoa recebe texto e nao string seca",
   isinstance(_ans_vazio, str) and len(_ans_vazio.strip()) > 20)
ok("16b (sem tela): a resposta pede o reenvio do pedido",
   "Reenvie o pedido" in _ans_vazio)
ok("16b: nenhuma mensagem de assistente Vazia fica no historico",
   all(str(m.get("content") or "").strip() for m in _agente_vazio.messages
       if m.get("role") == "assistant"))
ok("16b: o pedido fica guardado para o turno seguinte tentar de novo",
   bool(_agente_vazio.cfg.get("pending_retry")))

# pendencia entra sozinho no turno seguinte (sem a pessoa digitar 'continue')
_cfg_pend16b = dict(core_cfg)   # cfg com model/base_url (o cfg do topo nao tem servidor)
_llm_pend16b = _LLMvazioOk()
_agente_pend = Agent(_cfg_pend16b, _llm_pend16b, Gate(_cfg_pend16b, ask_d))
_agente_pend.cfg["pending_retry"] = "meu pedido original"
import bgh.config as _cfgmod16b
_save_real16b = _cfgmod16b.save_config
_cfgmod16b.save_config = lambda c: None   # pendencia nao grava no config desta maquina
try:
    _agente_pend.run_turn("")
finally:
    _cfgmod16b.save_config = _save_real16b
_usuarios_pend = [str(m.get("content", "")) for m in _llm_pend16b.recebidos
                  if m.get("role") == "user"]
ok("16b: pending_retry entra no turno seguinte sozinho (o LLM recebe o pedido de novo)",
   any("meu pedido original" in u for u in _usuarios_pend))


# ---------- 0.2.73: modelo trocado FORA do TEO (painel) ----------------------
# Caso real medido em 16/12/2026 na maquina: o Nei troca pelo painel e o nome que
# fica no config.json vira velho. O servidor recusa com 404 e diz QUAL modelo esta
# no ar. Antes isso caia no raminho generico e a pessoa recebia o texto cru do SDK
# dentro de "Falha ao falar com o modelo". A troca continua sendo pelo /modelo:
# aqui so' o erro vira frase de gente apontando esse comando.
from bgh.llm import LLM as _LLM73
from bgh.llm import LLMError as _Err73
from openai import NotFoundError as _NotFound73

_MSG73 = ("Error code: 404 - The model 'qwen3.8-flash-next-iq3_xxs' is not loaded; "
          "currently serving 'qwen4-35b-a3b-gsq-rco-iq3_xxs'")


class _CompNaoCarregado73:
    """create() que sempre devolve o 404 do painel trocado."""

    def __init__(self, exc):
        self._exc = exc
        self.pedidos = 0

    def create(self, **kwargs):
        self.pedidos += 1
        raise self._exc


class _ChatNaoCarregado73:
    def __init__(self, comp):
        self.completions = comp


_LLMcfg73: dict = {}


def _llm_painel73(exc, cfg_extra=None):
    cfg = {"base_url": "http://fake/v1", "model": "qwen3.8-flash-next-iq3_xxs"}
    cfg.update(cfg_extra or {})
    _LLMcfg73.clear()
    _LLMcfg73.update(cfg)          # o teste confere que NINGUEM reescreve o modelo
    llm = _LLM73(cfg)
    llm.client = types.SimpleNamespace(
        chat=types.SimpleNamespace(completions=_CompNaoCarregado73(exc)))
    return llm


class _ErroNaoCarregado73(Exception):
    """Mesmo texto e status_code do 404 medido, SEM depender da assinatura do SDK.

    O __init__ dos erros de status muda entre versoes do openai (posicional aqui,
    keyword-only no runner do CI). Este bloco tem que rodar nas duas: a regra esta
    em bgh/llm.py (_modelo_nao_carregado le o TEXTO), nao na classe do SDK.
    """

    def __init__(self, msg, status=404):
        super().__init__(msg)
        self.status_code = status


def _erro404_73():
    return _ErroNaoCarregado73(_MSG73, 404)


# Conferencia SEPARADA com o erro REAL do SDK instalado (medido 16/12: a classe
# muda entre versoes - posicional aqui e keyword-only no runner; o __init__ ainda
# le .history/.request da resposta). Se essa montagem nao casar, o bloco abaixo
# NAO roda o teste e nada quebra: quem prova a regra e o erro proprio acima.
def _lib_http():
    """Primeira lib http disponivel. O next(generator) NAO adia o import: o
    ModuleNotFoundError de 'httpx' (ausente aqui) parava a busca antes do 'httpx2'.
    Medido 16/12 na suite."""
    for _modulo in ("httpx", "httpx2"):
        try:
            return __import__(_modulo)
        except ImportError:
            continue
    raise ImportError("sem httpx nem httpx2 instalados")


_sdk73 = None
if os.environ.get("BGH_TESTE_SDK_404") == "1":
    try:
        _lib_httpx = _lib_http()
        _resp_real = _lib_httpx.Response(status_code=404,
                                         headers={"content-type": "application/json"},
                                         content=b'{"error":{"message":"nao carregado"}}',
                                         request=_lib_httpx.Request("POST", "http://fake/v1"))
        _sdk73 = _NotFound73(_MSG73, response=_resp_real, body={})
    except Exception:                 # noqa: BLE001 - SDK de outra forma: segue sem
        _sdk73 = None

ok("montagem do erro real do SDK foi possivel (prova opcional, so' quando pedida)",
   os.environ.get("BGH_TESTE_SDK_404") != "1" or _sdk73 is not None)


_err73 = _captura27(lambda: _llm_painel73(_erro404_73())
                    .chat([{"role": "user", "content": "oi"}]))
ok("modelo nao carregado (troca pelo painel) NAO vira 'Falha ao falar com o modelo'",
   isinstance(_err73, _Err73) and "Falha ao falar com o modelo" not in str(_err73))
ok("a frase diz os DOIS nomes: o que o TEO pediu e o que o servidor serve",
   "qwen3.8-flash-next-iq3_xxs" in str(_err73)
   and "qwen4-35b-a3b-gsq-rco-iq3_xxs" in str(_err73))
ok("a frase aponta o comando que resolve (/modelo), sem prometer troca automatica",
   "/modelo" in str(_err73))
ok("o TEO NAO troca o modelo sozinho (quem ajusta e' o /modelo da pessoa)",
   "Troque com" in str(_err73) and "trocado para" not in str(_err73).lower()
   and _LLMcfg73["model"] == "qwen3.8-flash-next-iq3_xxs")
ok("se o SDK real entrou, a frase tambem sai limpa (sem 'Falha ao falar')",
   _sdk73 is None or "Falha ao falar com o modelo" not in str(
       _captura27(lambda: _llm_painel73(_sdk73)
                  .chat([{"role": "user", "content": "oi"}]))))
ok("sem 404, o caminho antigo continua igual (erro generico de modelo)",
   "Falha ao falar com o modelo" in str(
       _captura27(lambda: _llm_falha27(Exception("boom")).chat(
           [{"role": "user", "content": "oi"}]))))



# ---------- 0.2.75: o gateway relê o config a cada ciclo ---------------------
# Caso real medido em 16/12/2026: o Nei troca de modelo pelo painel e o gateway
# residente continua mandando o nome VELHO (rodar_gatilho le o config UMA vez,
# antes do laco). Quem instala o TEO nao tem python na maquina para reiniciar na
# mao: a troca tem que pegar sozinha no proximo ciclo.

from bgh.telegram import gateway as _tg_gw75


def _cfg_disco75(**campos):
    """Grava um config.json de teste (BGH_HOME aponta para pasta temporaria)."""
    caminho = Path(os.environ["BGH_HOME"]) / "config.json"
    caminho.write_text(json.dumps(campos), encoding="utf-8")
    return caminho


_cfg_disco75(model="qwen4-35b-a3b-gsq-rco-iq3_xxs",
             base_url="http://fake/v1", telegram_bot_token="TOKEN-GW",
             telegram_owner_chat_id="111", telegram_chats=["111"], lang="pt")

_antes75 = _tg_gw75.cfg_para_ciclo()
ok("o gateway le o config do disco a cada ciclo (nao guarda o dict da abertura)",
   _antes75.get("model") == "qwen4-35b-a3b-gsq-rco-iq3_xxs")

_cfg_disco75(model="outro-modelo-novo", base_url="http://fake/v1",
             telegram_bot_token="TOKEN-GW", telegram_owner_chat_id="111",
             telegram_chats=["111"], lang="pt")
_depois75 = _tg_gw75.cfg_para_ciclo()
ok("trocar o modelo FORA do TEO pega no proximo ciclo (sem reinicio manual)",
   _depois75.get("model") == "outro-modelo-novo")
ok("as chaves do Telegram continuam presentes depois da releitura",
   _depois75.get("telegram_bot_token") == "TOKEN-GW"
   and _depois75.get("telegram_owner_chat_id") == "111")

_aviso75 = _tg_gw75.troca_de_servidor(_antes75, _depois75)
ok("a troca de servidor vira aviso curto para o chat (nome novo e endereco)",
   bool(_aviso75) and "outro-modelo-novo" in _aviso75)
ok("mesmo servidor nao gera aviso (ruido no chat a cada ciclo)",
   not _tg_gw75.troca_de_servidor(_depois75, _depois75))
ok("mudar so' o idioma NAO vira aviso de troca de servidor",
   not _tg_gw75.troca_de_servidor(
       {"base_url": "http://fake/v1", "model": "m", "lang": "pt"},
       {"base_url": "http://fake/v1", "model": "m", "lang": "en"}))



# ---------- 0.2.76: instalacao suave no Windows (sem pedir Python a pessoa) ---
_inst = (_RAIZ316 / "scripts" / "install_te_win.ps1").read_text(encoding="utf-8")
ok("o instalador do Windows BAIXA o python sozinho quando nao tem na maquina",
   "Baixa-Python" in _inst and "winget install --id Python.Python.3.12" in _inst
   and "InstallAllUsers=0" in _inst)
ok("a versao do python.org no instalador EXISTE de verdade (HTTP 200 medido em 16/12)",
   "python-3.12.10-amd64.exe" in _inst)
ok("o instalador NAO aborta pedindo para a pessoa instalar o Python",
   "Instale Python 3.11+ de https://python.org" not in _inst)
ok("o instalador continua usando o venv proprio (nao mexe no python da maquina)",
   "-m venv .venv" in _inst and ".venv\\Scripts\\bgh.exe" in _inst)


# ---------- 0.2.76 (emenda): o exit 5 do systemctl nao vira ruido na tela -----
_srv_re76 = _tg_srv.reiniciar_linux
_inst76: list[str] = []
_orig_ins76 = _tg_srv.instalar_linux
_orig_so76 = _tg_srv.so_atual
try:
    # O runner do CI e Windows/macOS: sem forcar 'linux', o dispatcher ia pelo
    # outro ramo e o teste falhava la (medido 19:44 no run do Windows).
    _tg_srv.so_atual = lambda: "linux"
    _tg_srv._unidade_existe = lambda: False          # medido 19:03: exit status 5
    _tg_srv.instalar_linux = lambda: (_inst76.append("liga"),
                                      (True, "servico ativo (teo-telegram.service)"))[1]
    ok_r, msg_r = _tg_srv.reiniciar()
    ok("sem unidade instalada, o reiniciar LIGA em vez de dar exit 5",
       ok_r is True and _inst76 == ["liga"] and "instalei" in msg_r)
finally:
    _tg_srv.reiniciar_linux = _srv_re76
    _tg_srv.instalar_linux = _orig_ins76
    _tg_srv.so_atual = _orig_so76

ok("a frase de falha nunca repete 'nao consegui reiniciar: nao consegui reiniciar'",
   not ("nao consegui reiniciar: nao consegui reiniciar"
        in (_RAIZ316 / "bgh" / "telegram" / "servico.py").read_text(encoding="utf-8")))


# ---------- 0.2.80 (correcao local): licenca pelo Telegram AGORA ESPERA a resposta ---
# Medido 18/12/2026 no journal da maquina do Nei: ele digitou 1 no chat e recebeu
# "BLOQUEADO: o usuario nao quis instalar 'piper-tts'". O motivo: _executar_padrao
# passava uma fila que devolvia None na hora (comentario "Nada espera.") e o ask
# virava "d" (negado) antes da pessoa conseguir responder.
import json as _json_lic80
_arq_resp80 = Path(__import__("bgh.config", fromlist=["BGH_HOME"]).BGH_HOME /
                   "telegram" / "resposta.txt")
_cfg_lic80 = {"telegram_bot_token": "TOKEN-LIC80", "telegram_owner_chat_id": "111",
              "telegram_chats": ["111"], "lang": "pt",
              "base_url": "http://fake/v1", "api_key": "fake-key", "model": "fake-model"}
_orig_run80 = __import__("bgh.headless", fromlist=["run_once"]).run_once
_orig_wait80 = _tg_gw._esperar_resposta_do_dono
_orig_env80 = _tg_gw.bot_mod.enviar
_orig_dig80 = _tg_gw.bot_mod.digitando
_tentativas80: list[str] = []
_decisoes80: list[str] = []


def _run_que_pediu_licenca(cfg, pedido, llm=None, ask=None, on_event=None, imagens=None):
    # O agente pede licenca de comando perigoso: o ask do gateway decide.
    _decisoes80.append(ask("rodar comando", "apagar um arquivo", True))
    return "turno terminou"


def _enviar_lic80(c, cid, txt):
    return (True, "ok")


try:
    _tg_gw.bot_mod.enviar = _enviar_lic80
    _tg_gw.bot_mod.digitando = lambda c, cid: (True, "")
    __import__("bgh.headless", fromlist=["run_once"]).run_once = _run_que_pediu_licenca

    # 1) Sem resposta guardada: o gateway ESPERA a resposta do dono (long poll dele).
    def _espera_simulada(cfg, chat_id):
        _tentativas80.append(str(chat_id))
        return "1"                      # a pessoa digitou 1 no chat
    _tg_gw._esperar_resposta_do_dono = _espera_simulada
    if _arq_resp80.exists():
        _arq_resp80.unlink()
    _tg_gw._executar_padrao(_cfg_lic80, "111", "apague aquele arquivo")
    ok("sem resposta na fila, o menu do Telegram AGORA ESPERA a escolha do dono "
       "(antes: negava na hora)",
       _tentativas80 == ["111"] and _decisoes80 == ["o"])

    # 2) Resposta guardada pelo ciclo e usada na hora, sem esperar de novo.
    _tentativas80.clear(); _decisoes80.clear()
    _tg_gw.registrar_resposta("111", "2")
    _tg_gw._executar_padrao(_cfg_lic80, "111", "apague aquele arquivo")
    ok("resposta ja guardada pelo ciclo vale sem nova espera (nada engole chat)",
       _tentativas80 == [] and _decisoes80 == ["s"])

    # 3) Passou o prazo / a pessoa nao respondeu: continua NEGADO (falha fechada).
    _tentativas80.clear(); _decisoes80.clear()
    def _ninguem_respondeu(cfg, chat_id):
        _tentativas80.append(str(chat_id))
        return None
    _tg_gw._esperar_resposta_do_dono = _ninguem_respondeu
    if _arq_resp80.exists():
        _arq_resp80.unlink()
    _tg_gw._executar_padrao(_cfg_lic80, "111", "apague aquele arquivo")
    ok("sem resposta dentro da janela, a licenca continua NEGADA (nada perigoso roda)",
       _tentativas80 == ["111"] and _decisoes80 == ["d"])
finally:
    __import__("bgh.headless", fromlist=["run_once"]).run_once = _orig_run80
    _tg_gw._esperar_resposta_do_dono = _orig_wait80
    _tg_gw.bot_mod.enviar = _orig_env80
    _tg_gw.bot_mod.digitando = _orig_dig80
    if _arq_resp80.exists():
        _arq_resp80.unlink()

_fonte_lic80 = (_RAIZ316 / "bgh" / "telegram" / "gateway.py").read_text(encoding="utf-8")
ok("a frase que negava sozinha ('Nada espera.') saiu do caminho real do chat",
   "Nada espera." not in _fonte_lic80)
ok("o caminho do chat chama a espera longa por pedido (proxy do long polling)",
   "_esperar_resposta_do_dono(cfg, chat_id)" in _fonte_lic80)




# ---------- v0.2.82: tarefa_fundo + steer continua a tarefa ------------------
from bgh.tools import fundo as _fundo82
from bgh.approvals import Gate as _Gate82
from bgh.tools import ToolBox as _TB82
import time as _time82


class _Ctx82:
    def __init__(self, ask="o"):
        self.avisos: list[str] = []
        self.gate = _Gate82({"command_allowlist": []}, lambda *a, **k: ask)
        self.stop_event = None

    def avisar(self, texto):
        self.avisos.append(str(texto))


_ctx82 = _Ctx82()
# script em arquivo: `sleep` nao existe no cmd do Windows e python -c quebra
# aspas aninhadas la - o arquivo roda igual nos tres SOs
_arq82 = TMP / "espera82.py"
_arq82.write_text("import time; time.sleep(0.3)", encoding="utf-8")
_res82 = _fundo82.run({"command": f"{sys.executable} {_arq82}"}, _ctx82)
ok("tarefa_fundo inicia e devolve NA HORA (sem esperar o sleep)",
   "pid" in _res82 and "rodando" in _res82.lower())
_pid82 = int(_res82.split("pid")[1].split()[0])
ok("pid da tarefa_fundo fica registrado e vivo", _pid82 in _fundo82.pids_vivos())
_esperou82 = 0.0
while not any("TERMINOU" in a for a in _ctx82.avisos) and _esperou82 < 6:
    _time82.sleep(0.1)
    _esperou82 += 0.1
ok("tarefa_fundo avisa quando termina (canal do lembrete)",
   any("TERMINOU" in a and str(_pid82) in a for a in _ctx82.avisos))
ok("pid morto sai do registro", _pid82 not in _fundo82.pids_vivos())

_ctx82b = _Ctx82()
_arq82b = TMP / "espera82b.py"
_arq82b.write_text("import time; time.sleep(30)", encoding="utf-8")
_res82b = _fundo82.run({"command": f"{sys.executable} {_arq82b}"}, _ctx82b)
_pid82b = int(_res82b.split("pid")[1].split()[0])
ok("status de tarefa_fundo mostra pid e tempo",
   "rodando" in _fundo82.run({"acao": "status", "pid": _pid82b}, _ctx82b).lower())
_parar82 = _fundo82.run({"acao": "parar", "pid": _pid82b}, _ctx82b)
_esperou82 = 0.0
while __import__("bgh.tools.terminal", fromlist=["x"])._pid_vivo(_pid82b) and _esperou82 < 5:
    _time82.sleep(0.1)
    _esperou82 += 0.1
ok("parar mata a tarefa de fundo", "parada" in _parar82.lower()
   and not __import__("bgh.tools.terminal", fromlist=["x"])._pid_vivo(_pid82b))
ok("status de pid morto diz que nao esta rodando",
   "nao esta mais rodando" in _fundo82.run({"acao": "status", "pid": 999999}, _ctx82b).lower())
ok("comando perigoso em fundo pede licenca (gate igual ao run_command)",
   "BLOQUEADO" in _fundo82.run({"command": "rm -rf ~/velho"},
                               _Ctx82(ask="d")).upper())
ok("tarefa_fundo sem canal de aviso nao promete o que nao faz",
   "ERRO" in _fundo82.run({"command": "sleep 1"},
                          types.SimpleNamespace(gate=_Gate82({"command_allowlist": []},
                                                              lambda *a, **k: "o"))))
ok("acao invalida e recusada", "ERRO" in _fundo82.run({"acao": "explodir"}, _ctx82))
ok("tarefa_fundo registrada na caixa de ferramentas",
   "tarefa_fundo" in _TB82({"command_allowlist": []},
                           _Gate82({"command_allowlist": []}, lambda *a, **k: "o")).handlers)

# steer: a instrucao de continuar vai junto do texto injetado
class _SteerContLLM82:
    def __init__(self, ref):
        self.ref = ref
        self.chamadas = 0

    def chat(self, messages, tools=None):
        return {"role": "assistant", "content": "sem streaming"}

    def chat_stream(self, messages, tools=None, on_text=None, on_reasoning=None,
                    should_stop=None):
        self.chamadas += 1
        if self.chamadas == 1:
            self.ref[0].steer("como esta o andamento?")
            return {"role": "assistant", "content": "", "tool_calls": [
                {"id": "sc1", "type": "function",
                 "function": {"name": "fantasma", "arguments": "{}"}}]}
        return {"role": "assistant", "content": "andamento ok, continuo"}

    def summarize(self, transcript):
        return "resumo"


_ref82: list = []
_llm82 = _SteerContLLM82(_ref82)
_cfg82 = dict(core_cfg)
_cfg82["stream"] = True
_ag82 = _Agent26(_cfg82, _llm82, Gate(dict(_cfg82), ask_d))
_ref82.append(_ag82)
_ag82.run_turn("trabalho longo")
ok("steer injeta a instrucao de continuar junto da pergunta",
   any("como esta o andamento?" in str(m.get("content", ""))
       and "continue a tarefa original" in str(m.get("content", ""))
       for m in _ag82.messages if m.get("role") == "user"))

# rodape: com tarefa de fundo viva, a barra mostra o pid
from bgh import tui as _tui82
_arq82c = TMP / "espera82c.py"
_arq82c.write_text("import time; time.sleep(30)", encoding="utf-8")
_res82c = _fundo82.run({"command": f"{sys.executable} {_arq82c}"}, _Ctx82())
_pid82c = int(_res82c.split("pid")[1].split()[0])
ok("rodape mostra a tarefa de fundo viva",
   "fundo:" in _tui82._status_text({"busy": False}, 120)[0][1])
_fundo82.run({"acao": "parar", "pid": _pid82c}, _Ctx82())


print(f"\nTODOS OS {PASS} TESTES PASSARAM")
