# TEO - Especificacao do sistema (fonte para reconstrucao)

Este arquivo descreve o que o TEO E e como ele se comporta, medido no codigo da
versao 0.2.72 (a mais recente). Serve para: (1) reconstruir o TEO do zero se a
maquina ou o repo se perderem; (2) guia de referencia permanente enquanto novas
funcionalidades saem. Toda release nova atualiza este arquivo junto com o
DESENVOLVIMENTO.md e o CHANGELOG.

Data da especificacao: 16/12/2026 | versao base: 0.2.74 | suite: 1281 verdes

## 1. Identidade

- Nome publico: TEO. Comando dentro do venv continua `bgh` (nao muda).
- O que e: assistente pessoal que roda NA MAQUINA da pessoa, fala com qualquer
  endpoint OpenAI-compativel (llama.cpp/Strata local ou API na nuvem), executa
  ferramentas reais (shell, arquivos, Python, web, documentos), tem memoria
  persistente e skills que ele proprio cria ao aprender.
- Publico-alvo: leigo - criancas e idosos. Regra de ouro: toda frase que a pessoa
  le sai de bgh/i18n.py (catalogo pt/en/es); texto ASCII puro; nada de jargao.
- Modelo de seguranca: seguro roda direto; perigoso pede aprovacao humana em menu
  numerico simples (1=desta vez, 2=nesta conversa, 3=sempre, 4=nao; padrao = nao).

## 2. Arquitetura (Python puro, sem servidor proprio)

Modulos em bgh/:
| modulo | papel |
|---|---|
| cli.py / __main__.py | entrada dos comandos: chat / setup / doctor / approvals / app |
| tui.py | tela fixa prompt_toolkit: entrada embaixo, mensagens rolaveis, barra de ajuda, botao parar |
| chat_core.py | nucleo compartilhado pelas duas telas: comandos com barra, atalhos @ e /, turnos, licencas |
| palco.py | trilha do pedido (START -> AGENTE -> FERRAMENTA -> MODELO -> TELA) acima da linha de digitar |
| agent.py | loop de tool-calling, anti-loop, compactacao, sessao persistida, stop_event, conferidor de formato |
| checker.py | regras do pedido checadas em Python (frases/palavras/formato): conserto mecanico + reescrita so da regra quebrada |
| llm.py | cliente OpenAI-compativel: chat, streaming (should_stop), reasoning_content, toggle thinking, list_models |
| approvals.py | gate de seguranca em camadas: blocklist de comandos catastroficos, licencas numericas, deletar exige licenca |
| prompts.py | system prompt: identidade + memorias + indice de skills + perfil cognitivo + regras |
| config.py | ~/.bgh/config.json (chmod 600), DEFAULTS, presets, perfis de provedor, migracoes |
| i18n.py | catalogo de textos (pt/en/es); 823 chaves na 0.2.72; comando /lingua troca na hora |
| anexos.py | @ anexa arquivo/foto; tipos fora da lista nao entram |
| cdp.py | le a janela aberta por CDP (/site, ver_pagina em aba logada) |
| app_servidor.py | webapp local (AppSink NAO toca o core; mesmo contrato do sink do TUI) |
| tabela.py | desenho de tabelas (modelo manda simples, quem desenha e o TEO) |
| limpeza.py | podagem automatica do scratch/tmp |
| ditar.py / voz.py | acessibilidade: ditado por voz (vosk) e leitura das respostas em voz alta |
| updater.py | confere versao nova no GitHub; auto-update com licenca |
| setup_wizard.py | assistente de 1 minuto com teste de conexao e auto-correcao |
| headless.py | turno SEM TELA (run_once): o encaixe dos canais sem janela; sem canal de aprovacao, perigoso e RECUSADO; preserva session.json |
| schedule/ | agenda de rotinas (/schedule): agenda.py (intervalos fechados ou HH:MM), instalar.py (timer do SO), gatilho.py (bgh-headless) |
| telegram/ | canal do telefone: bot.py (API em HTTP puro, long polling), gateway.py (ciclo residente), canal.py (menu de licenca na conversa), servico.py (mantem vivo no SO), config.py (3 chaves, 600, mascara) |

Ferramentas registradas no ToolBox (nomes oficiais, 18):
run_command, run_python, read_file, write_file, search_files, web_search,
web_extract, ver_pagina, abrir_navegador, ver_tela, memory, skill,
make_document, lembrete, instalar_pacote, limpar_apoio, gerar_imagem, perfil.

Skills de fabrica: 19 pastas em bgh/skills_default/ (cada SKILL.md com frontmatter,
nome igual a pasta, descricao <= 110 chars; discover() prioriza usuario > fabrica).

## 3. Configuracao (~/.bgh/config.json)

Chaves com default no codigo (DEFAULTS em config.py, 37 chaves):
provider, base_url, api_key, model, strict_model (True desde 0.2.66), temperature
(0.3), max_tokens (8192), max_tool_rounds (20), max_tool_rounds_teto (120),
context_compress_pct (85), context_budget_chars (700000), context_auto_cap_chars
(260000), lang (pt), stream, show_thinking/thinking, palco, notify, voz, fonte,
cor_fundo, zoom_web, tela_simples, format_checker (False), imagens_url,
imagens_timeout_s (180), search_max_files, search_time_limit_s, tool_warning_ratio,
request_timeout_s, scratch_aviso_gb, command_allowlist, fallback_profiles,
maximizar, update_check, vision_blocklist.

Maquina de referencia (Nei, medido 16/12/2026): provider=local, base_url
http://192.168.0.220:30000/v1, model qwen4-35b-a3b-gsq-rco-iq3_xxs, max_tool_rounds
20 / teto 120, compress 85%, budget 700000.

Config NUNCA guarda senha/cartao/chave de acesso em memoria ou skills. A chave
fica so' no config.json (600). Migracoes rodam dentro do load_config (cap_contexto,
max_tokens carimbados).

## 4. Comandos da barra (tabela viva = /ajuda em i18n.help_table())

Atalhos rapidos (sem permissao): / (menu de comandos com setas, digito filtra),
/ <pasta> ou /ls <pasta>, @ (menu de arquivos da pasta atual), @<arquivo> (anexa
arquivo ou foto).
Multilinha no voce>: Ctrl+J; terminar linha com \ + ENTER; Alt+Enter.
Parar/reler: CTRL+C ou ESC para; ENTER durante resposta avisa o turno; roda do
mouse/PageUp/PageDown rele; CTRL+C com linha vazia fecha; setas repetem historico.
Voz: F2 ou espaco duplo com linha vazia comeca a ouvir; ESC para de ouvir.
Comandos: /ajuda, /nova, /sessoes, /abrir N, /mem <texto>, /modelo [nome],
/provedor [nome], /pensamento, /palco, /ctx [numero], /teto [N], /temperatura
[0-2] (aceita virgula "0,5"), /configurar, /doctor, /atualizar, /skills, /zoom,
/site, /lingua, /voz, /aviso, /conferir, /buscar <palavra>, /exportar, /erro,
/simples, /reserva <numero>, /handoff [pasta/nome], /limpar, /fundo, /fonte,
/ditar, /sobre, /tela, /sair.

## 5. Turno: comportamento central

- Loop de tool-calling com teto: max_tool_rounds passos por pedido (padrao 20),
  renova ate max_tool_rounds_teto (120); ao bater o teto o fechamento pede resposta
  final com ferramentas desligadas - esse texto nao e resultado verificado.
- Pedido LITERAL guardado (_pedido_do_turno) entra na frente do resumo apos
  compactar (desde 0.2.51).
- Compactacao acima de 85% preservando pedido literal e leituras uteis; copia datada
  em session.pre-compact.json antes de compactar (nao e UM arquivo unico).
- Anti-loop: assinatura canonica nome+args; 3a chamada identica nao executa; aviso
  lista as chamadas que JA deram certo (0.2.65). fail_streak >= 5 fecha o turno.
- Conferencia do campo "model" da resposta contra cfg["model"] (strict_model=True
  desde 0.2.66): se o servidor respondeu com outro modelo, avisa.
- Retry passageiro num lugar so' (LLM._pedido, SDK max_retries=0); /reserva troca
  de provedor quando o principal falha (regras: sem reserva configurada nao troca;
  contexto estourado nao troca).
- Conferidor de formato (checker.py): regras detectadas do pedido (frases, palavras,
  caixa, tabela, item "- ") checadas em Python; conserto mecanico primeiro; depois
  UMA reescrita so' da regra quebrada.

## 6. Memoria e perfil cognitivo

- Base SQLite em ~/.bgh/memory.db com indice FTS5 (bm25); busca entende palavras
  fora de ordem; prefixo de 4 letras como radical ("imprimir" acha "impressora").
  Base antiga continua no LIKE - nada quebra.
- Selecao por assunto no prompt: ate 30 memorias recentes + ate 10 escolhidas pelo
  pedido; teto de caracteres solta primeiro a recente menos util.
- Captura automatica: pedido claramente permanente gravado pelo CODIGO (ate 300
  chars, uma por turno, sem duplicar).
- Linha "(MEMORIAS QUE JA SEI E QUE COMBINAM COM O PEDIDO: ...)" viaja junto da
  mensagem do turno.
- Perfil cognitivo observado (0.2.65 + correcao 0.2.71): DISC, teto bruto 99 por
  fator + media movel (a cada 50 turnos os antigos caem pela metade); maximo 4
  linhas curtas no prompt; NUNCA questionario; zera passa pela licenca.

## 7. Tela e acessibilidade

- TUI fixa: entrada sempre embaixo; mensagens rolaveis; wrap_lines=True (altura em
  LINHAS DE TELA); trilha do palco ligada por padrao (/palco liga/desliga).
- Menus numericos simples em toda licenca; o padrao NAO e a primeira opcao.
- Acessibilidade visual: /fundo (branco/azul/amarelo/verde/vermelho), /fonte
  (normal/grande/maior/enorme), /zoom (75-125/auto), /simples esconde trilha.
- Voz: /ditar (ditado vosk) e /voz (le respostas em voz alta); F2 ou espaco duplo.
- Idiomas: /lingua troca pt/en/es na hora; frases novas = t("chave") no catalogo.

## 8. Seguranca (camadas)

- Blocklist de comandos catastroficos: comandos que apagam ou danificam o sistema
  nunca rodam sem licenca (ex.: remover arvore inteira, forcar escrita em disco).
- Deletar/sobrescrever arquivo da pessoa sempre pede licenca (menu numerico).
- Apropriacao: leitura e tarefas normais rodam direto; comando perigoso pede.
- Licencas: 1=desta vez, 2=nesta conversa, 3=sempre, 4=nao; padrao = nao.
- Senhas/cartoes/codigos NUNCA na memoria nem em skills.
- Arquivos de apoio do TEO ficam na pasta scratch (~/.bgh/scratch); pasta da pessoa
  recebe so' o arquivo final pedido; /limpar apaga rascunhos.

## 9. Build, release e CI

- Versao em DOIS lugares: bgh/__init__.py e pyproject.toml (suite confere igualdade).
- Toda release exige secao nova no docs/CHANGELOG.md (suite confere existencia).
- Wheel local: .venv/bin/python -m build --wheel -> dist/bgh_motor-X.Y.Z-py3-none-any.whl.
- Binario Linux local: bash build.sh (pyinstaller --onefile --clean) -> dist/TEO.
- CI: workflow build-desktop-exes dispara no push da tag v* (gera TEO.exe e
  TEO-macos); test-suite roda a suite. Nenhum workflow cria release (e manual).
- Release manual: gh release create vX.Y.Z + upload dos 5 assets: INSTALAR_TEO.bat,
  wheel, TEO, TEO.exe, TEO-macos (--clobber). Instaladores pegam SEMPRE o .whl de
  releases/latest (renome nao afeta instalacao Python).
- nomes dos binarios sao TEO* desde a 0.2.70 (antes motor*).
- Skill propria: ~/.bgh/skills/publicar-release-br-gateway-harness/.

## 10. Testes (prova de que a spec esta certa)

- Suite oficial: tests/test_smoke.py (principal), test_app.py, test_rapido.py.
  Rodar: .venv/bin/python tests/test_smoke.py (BGH_HOME aponta para pasta temporaria).
- Estado medido 16/12/2026: 1281 ok (suite cresceu 1070 -> 1244 -> 1275 -> 1281 ate a 0.2.74).
- Regras conferidas por teste: versao nos dois lugares, CHANGELOG com a secao,
  ASCII puro nos READMEs/docs, estrutura dos 3 READMEs igual, tabela das skills
  bate com as pastas, contrato das SKILL.md (frontmatter, nome=pasta, <=110 chars),
  flags do build (--collect-all vosk/sounddevice), perfil sem saturacao, etc.
- Para reconstruir: o codigo + esta spec + a suite devem bater. Se algo divergir,
  vale o codigo e a suite mandam; corrigir a spec no mesmo dia.

## 11. Manutencao desta especificacao

Toda release nova atualiza:
- secao 1 (versao base) e estado medido (suite, config da maquina de referencia);
- secao 2 quando modulo/ferramenta/skill novo entra;
- secao 4 quando comando novo sai;
- secoes 5-8 quando comportamento muda;
- nada aqui sai do lugar sem conferir no codigo antes (medir, nao deduzir).
Se algo desta spec contradisser o codigo, vale o codigo + a suite.
