"""Turno SEM TELA: a MESMA Agent, sem abrir janela nenhuma.

Canais do TEO hoje: TUI (terminal) e webapp (navegador), os dois plugados no
core por sinks. Este modulo e a base do TERCEIRO canal (gateway Telegram e do
/agendador): um canal que nao tem tela propria entrega aqui o pedido e recebe o
texto de volta. O core (agent, gate, ferramentas) NAO muda: o que existe aqui e
so o encaixe.

Regras de seguranca do modo sem tela:
- Sem canal de aprovacao, perigoso e RECUSADO (falha fechada).
- Um canal de conversa (ex.: chat do dono no Telegram) pode fornecer o `ask`:
  ele desenha o menu numerado na conversa e devolve a escolha da pessoa.
- A conversa aberta na tela (session.json) NAO e apagada nem arquivada: o turno
  sem tela roda numa conversa propria, temporaria, e restaura o arquivo no fim.
"""

from __future__ import annotations

from .approvals import Gate


def ask_recusa(label: str, detail: str, allow_always: bool) -> str:
    """Sem tela nao ha quem responder: 'd' (negar) sempre. Falha fechada."""
    return "d"


def run_once(cfg: dict, pedido: str, llm=None, ask=None, on_event=None,
             imagens: list | None = None) -> str:
    """Roda UM pedido pelo Agent inteiro e devolve o texto final ('' se vazio).

    llm: cliente a usar (padrao: LLM(cfg)). ask: funcao (label, detail,
    allow_always) -> "o"/"s"/"a"/"d"; sem ela nada perigoso roda.
    on_event: callback(nome_ferramenta, resumo) para o canal mostrar progresso.
    imagens: caminhos de fotos do turno (canal Telegram), mandados pela visao.
    """
    from . import tabela as _tabela_mod
    from .agent import Agent, SESSION_FILE
    from .llm import LLM

    # Preserva a conversa da tela: guarda, limpa para a conversa temporaria e
    # devolve igual no fim (o turno do schedule/telegram nao contamina /nova).
    backup = None
    if SESSION_FILE.exists():
        backup = SESSION_FILE.read_text(encoding="utf-8")
        SESSION_FILE.unlink()
    try:
        cfg_uso = dict(cfg)
        agent = Agent(cfg_uso, llm or LLM(cfg_uso),
                      Gate(cfg_uso, ask or ask_recusa), on_event=on_event)
        resposta = agent.run_turn(str(pedido or ""), imagens=imagens)
        # Canal sem tela (Telegram, agendador) nao tem fonte monoespacada:
        # caixa ASCII nunca alinha la. Tabelas viram registro por registro.
        try:
            resposta = _tabela_mod.preparar(str(resposta or ""), vertical=True)
        except Exception:  # noqa: BLE001 - falha no desenho nao perde a resposta
            pass
        return str(resposta or "")
    finally:
        if backup is not None:
            SESSION_FILE.write_text(backup, encoding="utf-8")
        elif SESSION_FILE.exists():
            SESSION_FILE.unlink()
