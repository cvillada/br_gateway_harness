"""Terceiro canal do TEO: Telegram (TUI, webapp e agora o chat do telefone).

O core (agent, gate, ferramentas) NAO muda. Este pacote traz o encaixe:
  config.py - as tres chaves do Telegram no config.json (politica da api_key)
  canal.py  - quem pode mandar, o texto que volta e o menu de licenca no chat
  bot.py    - a fila de leitura (getUpdates) e o envio, em HTTP puro
  gateway.py- o processo ocioso que roda como servico do sistema

Regras de seguranca (decisao do dono, 15/12/2026):
- So o DONO do bot pode mandar; a lista de chats e fechada, sem excecao.
- Chave do bot e chat_id moram no config.json (arquivo 600), nunca na tela inteira.
- Comando perigoso pedido pelo Telegram passa pelo MESMO menu numerado de licenca,
  impresso na conversa do dono. Sem resposta = negado (falha fechada).
- O gateway fica ocioso: so consulta o Telegram quando a pessoa mandou algo.
"""
