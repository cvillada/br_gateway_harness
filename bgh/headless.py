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

    # Canal sem tela (gateway do Telegram) vem com canal_sem_tela=True no cfg:
    # NESSE caso o historico PERSISTE entre mensagens (contexto como TUI/webapp),
    # sem backup/restaura. Os demais chamadores (tela, agendador) continuam isolados.
    sem_backup = bool(cfg.get("canal_sem_tela", False))
    backup = None
    if SESSION_FILE.exists() and not sem_backup:
        backup = SESSION_FILE.read_text(encoding="utf-8")
        SESSION_FILE.unlink()
    try:
        cfg_uso = dict(cfg)
        # Canal sem tela (Telegram, agendador): marca para o agente saber que 
        # a resposta so sai no chat e nao espalha arquivos nem detalhe tecnico.
        cfg_uso["canal_sem_tela"] = True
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
            # Chamador isolado (tela/agendador): restaura a conversa da tela.
            SESSION_FILE.write_text(backup, encoding="utf-8")
        elif not sem_backup and SESSION_FILE.exists():
            # Sem sessao previa e sem contexto persistente: limpa o rastro.
            SESSION_FILE.unlink()
        # com sem_backup (canal Telegram): a sessao DO turno FICA guardada -
        # e' o historico que a proxima mensagem do chat vai ler (contexto).

