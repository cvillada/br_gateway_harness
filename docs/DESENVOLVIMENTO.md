# Desenvolvimento do TEO - fonte unica de conhecimento

Este arquivo e A fonte de verdade para desenvolver o TEO (bgh).
Antes de mexer no codigo, leia ele inteiro. Ele consolida tudo que estava
espalhado entre o SKILL.md do Hermes (.hermes/skills/bgh-motor/, parado na
v0.2.50) e o docs/ do repo, conferido contra o codigo de hoje.

Data da consolidacao: 16/12/2026 | versao do codigo: 0.2.74 | suite: 1282 verdes

## 1. Estado medido hoje (nao deduzir, conferir)

- Versao: 0.2.72 (bgh/__init__.py E pyproject.toml - OS DOIS, sempre juntos).
- Suite local: .venv/bin/python tests/test_smoke.py -> 1282 ok.
- Config real desta maquina (~/.bgh/config.json):
  - max_tool_rounds = 20, max_tool_rounds_teto = 120 (NAO sao 12/40: isso era
    antigo; o texto do Hermes esta defasado nesse ponto).
  - context_compress_pct = 85, context_budget_chars = 700000.
  - lang = pt, provider = local, model = qwen4-35b-a3b-gsq-rco-iq3_xxs.
- Modulos atuais em bgh/: agent, anexos, approvals, app_servidor, cdp,
  chat_core, checker, cli, comandos_barra, config, ditar, i18n, limpeza, llm,
  palco, prompts, setup_wizard, tabela, tela, tui, updater, voz.
- Ferramentas em bgh/tools/: documents, files, guard, imagem, lembrete,
  memory, packages, pagina, perfil, python_exec, skills, terminal, ver_tela,
  websearch.

## 2. Regras que valem sempre (aprendidas na pratica)

- TEXTO DE TELA sai de bgh/i18n.py: frase nova = t("chave") com as tres versoes
  (pt, en, es) na mesma linha. Nada de string solta no codigo.
- Texto e ASCII puro no codigo e nos READMEs/docs (sem acento). A suite confere.
- Versionar em DOIS lugares: bgh/__init__.py e pyproject.toml. Bump os dois
  sempre; ja houve wheel saindo com versao errada por isso.
- Toda release exige nota no docs/CHANGELOG.md (a suite confere que a secao da
  versao existe).
- Testes antes do codigo quando possivel (TDD); bug relatado => teste que
  reproduz primeiro.
- Nunca dar clean/checkout -f no checkout do Strata (tem untracked valiosos).
- O padrao do projeto: medir, provar, um passo por vez; publica simples para
  idoso/crianca, numero cru para quem e de TI.

## 3. Arquitetura (resumo; detalhe completo em docs/ARQUITETURA.md)

- Python puro, sem servidor proprio: roda na maquina do usuario e fala com
  qualquer endpoint OpenAI-compativel (llama.cpp/Strata local ou API nuvem).
- tui.py = tela fixa prompt_toolkit; app_servidor.py = webapp (AppSink NAO toca
  o core); chat_core.py = nucleo compartilhado (comandos, atalhos @ e /, turnos).
- agent.py = loop de tool-calling, anti-loop, compactacao, sessao persistida,
  stop_event, conferidor de formato.
- checker.py = regras do pedido checadas em Python (frases/palavras/formato),
  conserto mecanico + reescrita so da regra quebrada.
- approvals.py = gate de seguranca em camadas (hardline blocklist, licencas
  numericas 1=desta vez 2=conversa 3=sempre 4=nao).
- prompts.py = system prompt (identidade + memoria + indice de skills + regras).
- config.py = ~/.bgh/config.json (600), presets, perfis de provedor, migracoes.

## 4. Turno: teto de ferramentas e compactacao

- Os numeros na tela vem de max_tool_rounds/max_tool_rounds_teto no config.json
  (hoje 20/120). Ao bater o teto o fechamento manda o modelo responder com o que
  ja coletou, ferramentas desligadas - esse texto NAO e resultado verificado.
- Pedido LITERAL da pessoa fica guardado (_pedido_do_turno) e entra na frente do
  resumo apos compactar - desde a 0.2.51 o objetivo nao vira adjetivo.
- Compactacao so imprime no FIM do turno (print_ctx): se "Contexto compactado"
  e a ultima linha, o turno terminou ali - investigar na compactacao.
- Compactacao acima de 85% (context_compress_pct) preservando o que importa; ha
  session.pre-compact.json como copia datada antes de compactar.
- Anti-loop: assinatura canonica nome+args; 3a chamada identica nao executa;
  o aviso lista as chamadas que JA deram certo (desde 0.2.65).
- Conferencia do campo "model" da resposta contra cfg["model"] (desde 0.2.65).

## 5. Memoria (desde 0.2.50 e 0.2.62)

- Indice FTS5 com ranking bm25; busca entende palavras fora de ordem e tenta
  prefixo de 4 letras ("imprimir" acha "impressora"). Base antiga continua no
  LIKE - nada quebra.
- Selecao por assunto: ate 30 memorias recentes + ate 10 escolhidas pelo pedido
  (item 4 da 0.2.62); o teto de caracteres solta primeiro a recente menos util.
- Captura automatica: pedido claramente permanente ("meu nome e...", "prefiro...")
  e gravado pelo CODIGO sem o modelo chamar memory(action=add).
- Linha "(MEMORIAS QUE JA SEI E QUE COMBINAM COM O PEDIDO: ...)" viaja junto da
  mensagem do turno, sem repetir o que o prompt ja mostra.
- Perfil cognitivo observado (0.2.65 + correcao 0.2.71): DISC com teto bruto 99
  e media movel (a cada 50 turnos os antigos caem pela metade). Maximo 4 linhas
  curtas no prompt. NUNCA faz questionario. action=zera passa pela licenca.

## 6. Tela e entrada (TUI)

- Window nasce com wrap_lines=False; frase longa sai da tela - correcao e
  wrap_lines=True + altura em LINHAS DE TELA.
- Linha vazia + "@" abre menu de arquivos da pasta atual; "/" abre menu de
  comandos montado da tabela do /ajuda, com "[ abrir uma pasta... ]" primero
  (desde 0.2.56-0.2.59). ENTER poe o comando/caminho na linha.
- Espaco e espaco (nao dispara menu com texto digitado); ESC fecha o menu e so
  limpa a linha quando nela ha apenas o gatilho.
- Menu de licenca e aprovacao e sempre numerico simples; o padrao NAO e o 1.
- Acessibilidade visual ja implementada (cores/fonte, publico idoso/crianca).

## 7. Webapp e navegador

- AppSink implementa o mesmo contrato do sink do TUI; o app NAO toca o core.
  "um faz certo e o outro nao" e diferenca de desenho/refresh, nao de motor.
- Streaming na ordem certa; rascunhos e /limpar tem teto proprio.
- Caminho de documento na resposta vira link clicavel (tela-webapp-links).
- /site le a janela aberta por CDP; ver_pagina le a aba logada por dentro do
  navegador (nao fechar a janela, nao repetir login).

## 8. Comandos e recursos novos (depois do corte do Hermes)

- /reserva <numero ou nome> escolhe perfil reserva para provedor fora do ar
  (0.2.53). Regras: sem reserva configurada nao troca; contexto estourado nao troca.
- lembrete: ferramenta de timer ("me avise em N minutos"); so toca com o TEO aberto.
- make_document gera .docx, .xlsx e .pdf (0.2.54).
- /handoff (/passar, /passagem) escreve handoff-*.md para continuar de outro dia (0.2.55).
- Temperatura: aceita virgula decimal "0,5"; parser parse_temperatura em chat_core.py;
  DEFAULT_TEMPERATURE em config.py; trava anti-NaN/inf/texto no envio (0.2.63-0.2.64).
- Busca web hibrida: DuckDuckGo falhou -> fallback Google headless extraindo
  titulo/snippet/endereco (0.2.67).
- Podagem automatica do scratch/tmp (0.2.64).

## 9. Skills de fabrica (contrato desde 0.2.69)

- Ficam em bgh/skills_default/ (NAO em skills/ do repo - README antigo dizia errado).
- Cada SKILL.md exige frontmatter (name, description), name igual a pasta,
  descricao presente e <= 110 chars (index_lines corta nesse tamanho).
- Hoje sao 19 skills de fabrica; a suite confere a tabela do README com as pastas.
- discover() tem prioridade usuario > fabrica.

## 10. Build e release (ordem que funciona)

- Bump versao nos DOIS lugares + secao nova no CHANGELOG (suite confere).
- Wheel local: .venv/bin/python -m build --wheel -> dist/bgh_motor-X.Y.Z-py3-none-any.whl.
- Binario Linux local: bash build.sh (pyinstaller --onefile --clean) -> dist/TEO.
- CI: workflow build-desktop-exes dispara sozinho no push da tag v* (gera TEO-macos;
  o job do Windows saiu na v0.2.76 porque o exe PyInstaller cai no Wacatac.B!ml
  do Defender - a rota oficial do Windows e o INSTALAR_TEO.bat, que baixa python
  sozinho quando nao tem na maquina) e
  TEO-macos); test-suite roda a suite. NENHUM workflow cria release - e manual.
- Release MANUAL: gh release create vX.Y.Z --title ... --notes ... e depois
  upload dos 4 assets: INSTALAR_TEO.bat, wheel, TEO, TEO-macos (--clobber).
- Os nomes dos binarios sao TEO* desde a 0.2.70 (antes motor*). Instaladores
  (install_te.sh / install_te_win.ps1) pegam SEMPRE o .whl de releases/latest -
  renomear binario nao afeta instalacao Python.
- Conferir sempre: gh release view --json assets e HTTP 200 nos 5 links.
- Skill propria para isso: ~/.bgh/skills/publicar-release-br-gateway-harness/.

## 11. Testes e sondas

- Suite oficial: tests/test_smoke.py (maior parte), test_app.py, test_rapido.py.
  Rodar: .venv/bin/python tests/test_smoke.py (BGH_HOME aponta para pasta temporaria).
- Sondas que existem no Hermes (.hermes/skills/bgh-motor/scripts/) e o status MEDIDO:
  - probe_tui_pty.py: FUNCIONA (roda comando em pty de tamanho fixo, manda teclas).
  - pty_tui_check.py: FUNCIONA (mostra o que a pessoa ve no pty).
  - perfil_readmes.py: precisa rodar na raiz do repo (confere estrutura/ASCII dos 3 READMEs).
  - sonda_turno_bgh.py: DA TRACEBACK hoje - defasado; revisar antes de usar.
- Sonda in-process (sem modelo nem tela) e receitas de prova: ver references do Hermes.

## 12. O que mudou desde o corte do Hermes (v0.2.51 -> v0.2.72)

| versao | resumo |
|---|---|
| 0.2.51 | compactacao preserva pedido literal; leitura repetida; compressao no fim do turno; summary_model opcional |
| 0.2.52 | /buscar e /exportar na ajuda das duas telas |
| 0.2.53 | /reserva (perfil reserva contra provedor fora do ar) |
| 0.2.54 | lembrete (timer); documentos .docx/.xlsx/.pdf |
| 0.2.55 | /handoff (continuar de outro dia) |
| 0.2.56-0.2.59 | menus "@" e "/" na linha vazia; espaco; ESC; comandos no menu do "/" |
| 0.2.60-0.2.61 | correcoes de CI; conteudo funcional = 0.2.59 |
| 0.2.62 | memoria por assunto (30+10); prompt fixo maior; pre-compact.json |
| 0.2.63 | temperatura aceita virgula decimal |
| 0.2.64 | DEFAULT_TEMPERATURE em config; trava anti-NaN; podagem de scratch/tmp |
| 0.2.65 | aviso LOOP lista chamadas que deram certo; confere campo model da resposta; perfil cognitivo entra no prompt |
| 0.2.66 | fecha item 16 do backlog (retry_sem_texto com close_window; strict_model) |
| 0.2.67 | busca web hibrida (DDG -> Google headless) |
| 0.2.68 | skill landing-page-design-senior |
| 0.2.69 | skills 13 -> 19; contrato de SKILL.md; teste anti-regressao |
| 0.2.70 | binarios renomeados TEO.exe / TEO-macos / TEO; 5 assets limpos |
| 0.2.71 | perfil DISC sem saturacao (teto 99 + media movel); suite 1070 |
| 0.2.72 | tres canais num core: headless (run_once), agenda (/schedule) e Telegram; suite 1244 |
| 0.2.73 | /ajuda no chat tratado como comando (mesma help_table); "Digitando..." renovado por tempo (4 s) |
| 0.2.74 | modelo trocado fora do TEO vira frase que aponta o /modelo; suite 1280 |

Detalhe completo de cada versao: docs/CHANGELOG.md (fonte viva, ate a 0.2.74).

## 13. Onde ficam os detalhes profundos

- Este arquivo = fonte unica do DESENVOLVIMENTO.
- Detalhes de tema ainda vivem como backup INTACTO em
  /home/amd/.hermes/skills/bgh-motor/references/ (30 arquivos, parados na v0.2.50):
  anexos-clipe, build-e-release, config-e-migracao, ditado-vosk, entrega-ci-e-readme,
  estado-de-tela-e-sonda-headless, historico-versoes, i18n-e-icone, instaladores-multios,
  leitura-de-paginas-web, migracoes-config, orcamento-contexto, palco-e-tokens,
  readmes-e-entrega, release, retry-aviso-e-memoria, sessoes-data-e-historico,
  sondas-de-prova, sondas-e-suite, suite-e-sondas, tela-cores-e-fonte, tela-navegador,
  tela-webapp-links, tui-linha-de-digitar, tui-windows-e-release,
  turno-teto-e-compactacao, ver-pagina, visao-e-arquivos, voz-acessibilidade,
  webapp-streaming-e-rascunhos.
  Usar como consulta profunda; em duvida, o codigo e a suite mandam.
- Arquitetura completa: docs/ARQUITETURA.md.
- Historico de entregas: docs/CHANGELOG.md.

## 14. Regra de manutencao deste arquivo

Toda release nova atualiza este DESENVOLVIMENTO junto com README e CHANGELOG:
- numero novo na secao 1 (versao, suite, config medido);
- recurso/comando novo ganha linha na secao 8 ou 9;
- tabela da secao 12 ganha a versao lancada;
- nada aqui sai do lugar sem conferir no codigo antes (medir, nao deduzir).

Se algo deste arquivo contradisser o codigo, vale o codigo + a suite, e este
arquivo deve ser corrigido no mesmo dia.
