**Portugues** | [English](README.en.md) | [Espanol](README.es.md)

# TEO (bgh) - agente CLI local para a maquina do usuario

TEO e o apelido deste harness (br_gateway_harness): o nome do gato preto do autor.

Harness enxuto em Python: loop de agente + endpoint OpenAI-compativel (local ou
API), ferramentas reais (shell, arquivos, Python, web, documentos), memoria
persistente e skills que o proprio TEO cria ao aprender. Modelo de aprovacao:
seguro roda direto, perigoso pede aprovacao humana.

<img width="1488" height="817" alt="Captura de Tela 2026-12-13 as 14 57 26" src="https://github.com/user-attachments/assets/5776d3b4-4f79-487d-b3f2-cb9a8793ae96" />

<img width="1488" height="817" alt="Captura de Tela 2026-12-13 as 14 57 10" src="https://github.com/user-attachments/assets/6aa363fe-1795-412f-9153-f1c2ae1a6d7c" />

## Instalacao por sistema operacional (pasta TEO + ambiente virtual)

O padrao e igual nos tres sistemas: criar uma pasta chamada TEO, criar um ambiente
virtual dentro dela e instalar o wheel baixado na pagina de Releases do repo.

### Windows (rota dos dois cliques - para criancas e idosos)

1. Instale antes o Python 3.11 ou mais novo: abra https://python.org, clique em
   "Download", abra o arquivo baixado e marque a caixinha "Add python.exe to PATH"
   (isso e uma vez so, na vida toda).
2. Abra esta pagina no navegador e baixe o arquivo `INSTALAR_TEO.bat`:
   https://github.com/cvillada/br_gateway_harness/releases/latest
3. De DOIS CLIQUES no arquivo `INSTALAR_TEO.bat` que esta na pasta Downloads.
   Pronto: ele baixa o TEO, cria a pasta TEO, instala, cria um icone **TEO** na area
   de trabalho e abre o programa sozinho. Da proxima vez em diante e so dar dois
   cliques no icone TEO da area de trabalho - nao precisa mexer em Prompt de Comando
   nunca mais. (Fechar a janela do TEO fecha so aquela conversa; o icone reabre tudo.)

Se o Windows mostrar o aviso azul "O Windows protegeu seu computador", clique em
"Mais informacoes" e depois no botao "Executar assim mesmo" (e porque o arquivo
ainda nao tem assinatura digital; o codigo esta neste proprio repo).

Para conversar de novo depois: dois cliques no icone **TEO** da area de trabalho.
(Se o icone nao aparecer, o atalho tambem esta em `C:\Users\SEU_USUARIO\TEO\abrir-teo.bat`.)

#### Windows (rota tecnica: 2 linhas no Prompt de Comando)

Requisito: Python 3.11 ou mais novo (https://python.org; marque "Add python.exe to PATH").
Abra o Prompt de Comando (cmd) e cole, uma linha de cada vez:

```batch
curl -L -o %USERPROFILE%\install_te.ps1 https://raw.githubusercontent.com/cvillada/br_gateway_harness/main/scripts/install_te_win.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File %USERPROFILE%\install_te.ps1
```

O script faz tudo sozinho: baixa o wheel do Release mais novo, cria a pasta
`%USERPROFILE%\TEO`, cria o ambiente virtual, copia o wheel para dentro dela, roda o
pip install e abre o TEO (na primeira vez, o assistente de configuracao comeca sozinho).

Para conversar outra vez: `cd %USERPROFILE%\TEO`, `.venv\Scripts\activate`, `bgh`.
Configuracoes e historico ficam em `C:\Users\SEU_USUARIO\.bgh`. Use o Windows
Terminal (ja vem no Windows 11); o Prompt de Comando antigo funciona, mas com menos
recursos visuais.

#### Windows (metodo manual, se preferir fazer passo a passo)

1. Baixe na pagina Releases o arquivo `bgh_motor-...-py3-none-any.whl` (vai para a
   pasta Downloads do seu usuario; o numero da versao aparece no meio do nome do
   arquivo).
2. Abra o Prompt de Comando (cmd) e rode, linha por linha. No comando do `pip`,
   troque `numero-da-versao` pelo numero que aparece no nome do arquivo baixado
   (ex.: 0.2.8):

```batch
mkdir TEO
cd TEO
python -m venv .venv
.venv\Scripts\activate
pip install "%USERPROFILE%\Downloads\bgh_motor-numero-da-versao-py3-none-any.whl"
bgh
```

Se o pip disser que o arquivo nao existe, descubra onde ele caiu:

```batch
dir /s /b %USERPROFILE%\Downloads\bgh_motor*
```

e use o caminho completo que aparecer na linha do comando acima (ou mova o `.whl`
para dentro da pasta TEO e instale pelo nome dele estando dentro dela).
No PowerShell, troque `%USERPROFILE%` por `$env:USERPROFILE`.

3. Para usar de novo em outra sessao: `cd TEO`, `.venv\Scripts\activate`, `bgh`.

Configuracoes e historico ficam em `C:\Users\SEU_USUARIO\.bgh`. Use o Windows
Terminal (ja vem no Windows 11); o Prompt de Comando antigo funciona, mas com menos
recursos visuais.

### macOS (instalacao pratica: 2 linhas)

Requisito: Python 3.11 ou mais novo (se falta: instale de https://python.org/downloads ou,
se tiver o brew, `brew install python@3.12`).
Abra o Terminal e cole, uma linha de cada vez:

```bash
curl -L -o install_te.sh https://raw.githubusercontent.com/cvillada/br_gateway_harness/main/scripts/install_te.sh
bash install_te.sh
```

O script faz tudo sozinho: pergunta o idioma (Portugues, English ou Espanol), baixa o
wheel do Release mais novo, cria a pasta `~/TEO`, cria o ambiente virtual, copia o
wheel para dentro dela, roda o pip install, cria um atalho com o icone do gato para
abrir o TEO sem terminal - **TEO.app** no Finder (macOS) ou lancador `TEO` com
`Icon=` (Linux) - e abre o programa (na primeira vez, o assistente de configuracao
comeca sozinho, ja no idioma escolhido).

#### macOS (metodo manual, se preferir fazer passo a passo)

```bash
mkdir TEO && cd TEO
python3 -m venv .venv
source .venv/bin/activate
pip install ~/Downloads/bgh_motor-*.whl
bgh
```

Se o pip reclamar que achou mais de um arquivo, apague os `.whl` velhos da pasta
Downloads e rode o comando de novo. Para usar de novo: `cd TEO`,
`source .venv/bin/activate`, `bgh`. Configuracoes e historico ficam em `~/.bgh`.

### Linux (instalacao pratica: 2 linhas)

Requisito: Python 3.11+ com venv (Ubuntu/Debian: `sudo apt install python3 python3-venv`).
No terminal, uma linha de cada vez:

```bash
curl -L -o install_te.sh https://raw.githubusercontent.com/cvillada/br_gateway_harness/main/scripts/install_te.sh
bash install_te.sh
```

Funciona exatamente como no macOS (mesmo script): cria `~/TEO` + venv, baixa o wheel
do Release mais novo, instala e abre o TEO.

#### Linux (alternativas)

Direto do repo clonado:

```bash
cd br_gateway_harness
bash install.sh   # instala e ja emenda o assistente de configuracao (fluxo unico)
bgh               # conversou, acabou
```

Ou o metodo manual com venv (copiando o wheel para `~/TEO`), igual ao do macOS acima.

### Sem Python (qualquer sistema)

Windows, a partir da v0.2.76: NAO ha mais `TEO.exe`. Ele caia na detecao
heuristica do Defender (`Trojan:Win32/Wacatac.B!ml`) por causa do empacotamento
PyInstaller --onefile. A rota oficial agora e o `INSTALAR_TEO.bat`: dois cliques,
ele baixa o wheel (zip de Python), cria a pasta `%USERPROFILE%\TEO`, monta o
ambiente virtual e coloca um icone TEO na area de trabalho. Se a maquina nao tem
python, o proprio instalador baixa um para voce (winget ou python.org, modo
usuario - sem senha de administrador).

Cada Release traz o binario pronto do seu sistema: `TEO-macos` (macOS, para
Macs com chip Apple - M1, M2, M3, M4) e `TEO` (Linux). No Windows a rota e o
`INSTALAR_TEO.bat` (explicado acima).
Na v0.2.69 os nomes antigos (`motor.exe`, `motor-macos`, `motor`) continuam anexados
para quem ja tinha os links salvos; a partir da v0.2.70 so vale o nome novo.
E baixar e rodar. Mac com chip Intel: use o passo a passo com Python acima (funciona
em qualquer Mac). No Linux, rode o `motor` na mesma distribuicao em que ele foi gerado
(ou use o passo a passo com Python, que funciona em qualquer uma).

O assistente pode ser refeito a qualquer momento com `bgh setup`. Se o cliente abrir
o TEO sem nunca ter configurado, o assistente comeca sozinho na hora (nao precisa
decorar comando). No assistente ele escolhe o provedor (1-4), confirma URL e nome do
modelo (Enter aceita o padrao), cola a chave se o servidor pedir - e ha teste de
conexao com auto-correcao: se der "pede chave", ele pergunta a chave na hora e testa
de novo. Tudo fica em `~/.bgh/config.json` com permissao so do usuario (600); a chave
so e enviada para a URL que o proprio usuario cadastrou.

`bgh doctor` Diagnostico a maquina do usuario e a conexao com o modelo.

## Provedores suportados (setup presets)

| Preset | O que e | base_url |
|--------|---------|----------|
| deepseek | API DeepSeek (nuvem, mais facil) | https://api.deepseek.com/v1 |
| nubesbr  | servidor de IA hospedado (publico) | https://ia.nubesbr.com/v1/ (ajustavel) |
| local    | llama.cpp / LM Studio na propria maquina | http://127.0.0.1:30000/v1 |
| outro    | qualquer endpoint OpenAI-compativel | (voce digita) |

Preparado para modelos de 27B para cima: orcamento de contexto configuravel
(`context_budget_chars`, padrao 250000), compressao automatica da conversa e
dispatch tolerante a JSON malformado de modelo quantizado. O assistente de setup
herda o limite do servidor em tres caminhos: motor llama.cpp publica `n_ctx`
(`props`), APIs estilo OpenRouter publicam `context_length`, e APIs que nada
publicam (DeepSeek, Anthropic...) saem do catalog publico models.dev. O valor e
definido sozinho - nao pergunta numero ao usuario; sem nenhuma fonte, vale o
padrao do provedor. Quando o provedor entrega mais que o teto de leitura, o
rodape avisa ("teto; o servidor entrega N tokens"). Saida por resposta ate 8192
tokens (`max_tokens`), o suficiente para escrever um documento HTML de ~28 mil
caracteres numa rodada; sessoes de redacao pesadas podem usar `/ctx 300000`.
Ajuste fino: `/ctx` na tela.

Limite de passos por pedido: um pedido pode dar muito trabalho (abrir paginas, rodar
comandos, conferir arquivos, escrever documento). Para nao passar horas sem avisar, o TEO
tem um limite de **120 passos por pedido**. Se o trabalho nao terminar, ele NAO inventa o
resto: para, mostra `AINDA NAO ESTA PRONTO`, guarda a conversa e pede para voce escrever
`continuar` - ele retoma de onde parou, com os dados que ja tinha. `/teto 60` muda o
limite, `/teto 0` tira o limite (ai pode demorar bastante; ESC ou CTRL+C param) e
`/teto` sozinho mostra o valor que esta valendo. O padrao (120) fica salvo no config.

## Conversando

O chat abre com a linha `voce>` sempre embaixo e as mensagens
entram no rolamento natural do proprio terminal - a rodinha e a barra lateral do SEU
terminal rolam a conversa, e ao sair o texto continua visivel para reler. Sem
terminal interativo (pipe/script), cai no modo classico sozinho. Para desligar a
tela interativa: `"tui": false` no `~/.bgh/config.json`.

A janela ja abre maximizada e com o nome **TEO Agent**: em janela pequena a barra
de baixo (medidor, teclas, aviso de "rodando") nao caberia inteira. No Windows a
maximizacao e feita pela API do console; no Linux e no macOS o pedido e enviado ao
terminal, e terminal que nao aceita simplesmente mantem o tamanho que estava.

Ao mandar uma pergunta, aparece por alguns instantes a trilha do pedido acima da
linha de digitar: START -> AGENTE -> FERRAMENTA -> MODELO -> TELA. A etapa acesa e a
que esta com o pedido naquele momento, com o tempo real ao lado, e a trilha recolhe
quando a resposta chega (a trilha so aparece para pedido ao agente: comando de
barra e menu de arquivo nao a desenham). Abaixo das etapas ficam os tokens de cada pedaco
(entrada sob AGENTE, saida sob MODELO, total sob TELA), abreviados: 800, 2.00k,
1.20M. Para desligar: `/palco desliga`.

Parar e reler (pensado para idoso e crianca - um toque so):

| Tecla | O que faz |
|-------|-----------|
| CTRL+C ou ESC durante a resposta | PARA de responder e do comando na hora |
| ENTER com texto durante a resposta | avisa o turno em andamento; o modelo le na proxima rodada |
| CTRL+C duas vezes seguidas | saida de seguranca se algo travar |
| Roda do mouse ou barra lateral do seu terminal | reler o texto que subiu |
| CTRL+C com a linha vazia | fecha o TEO (ESC nunca fecha sozinho) |
| Ctrl+J, ou terminar a linha com `\` e ENTER | pula linha no `voce>` (escrever em varias linhas; no cmd do Windows Alt+Enter e tela cheia) |

Barra fixa embaixo sempre diz o que apertar; durante a resposta ela mostra
"respondendo... PARA PARAR: CTRL+C ou ESC".

Atalhos rapidos (nao perguntam licenca, so mostram):

| Atalho | O que faz |
|--------|-----------|
| `/` | no COMECO da linha abre a lista de comandos (setas escolhem, digitar filtra, ENTER executa); depois de texto (ex.: `veja /`) abre o navegador de PASTAS a partir da raiz - setas andam, ENTER entra, `..` sobe; no modo simples, lista |
| `@` | com a linha vazia abre o menu de arquivos da pasta atual para anexar (setas escolhem, ENTER pega e ENTER de novo anexa); no modo simples, lista os arquivos |
| `@<arquivo>` | anexa o arquivo; depois e so perguntar sobre ele. PNG/JPG/WEBP/GIF/BMP vao como IMAGEM para a visao do modelo (ate 5 MB); escrever o caminho da imagem na mensagem tambem anexa |
| `/ls <pasta>` | lista uma pasta especifica (sem menu) |

Comandos:

| Comando | O que faz |
|---------|-----------|
| `/modelo` | lista os modelos publicados pelo servidor |
| `/modelo <nome ou numero>` | troca o modelo (fica salvo no config) |
| `/provedor` | lista os provedores cadastrados (ex.: 1 deepseek, 2 local) |
| `/provedor <nome ou numero>` | troca o provedor em uso na hora (fica salvo) |
| `/pensamento liga\|desliga` | mostra ou esconde o bloco cinza na tela (o modelo segue pensando); avancado: nivel enviado ao servidor auto off minimum low medium high xhigh max ultra |
| `/palco liga\|desliga` | mostra ou esconde a trilha do pedido durante a resposta (so na tela fixa) |
| `/ctx` | medidor do contexto; `/ctx <numero>` define o limite e salva (ex.: `/ctx 65000`; aceita 65k, 65.000, 65 mil) |
| `/teto` | quantos passos o TEO pode dar num pedido (padrao 120). `/teto 60` muda, `/teto 0` tira o limite (pode demorar; ESC/CTRL+C param), `/teto` sozinho mostra o valor. Aceita tambem `sem` e `ilimitado` |
| `/configurar` | conserta ou cadastra provedor sem sair do TEO (mesmo assistente do `bgh setup`) |
| `/doctor` | diagnostico da conexao e da maquina na propria tela |
| `/atualizar` | confere se ha versao nova no GitHub; se houver, pede licenca e instala (mesma versao: avisa que esta tudo certo) |
| `/mem <texto>` | grava uma preferencia sua na memoria |
| `/lingua` | troca o idioma da tela: 1) Portugues  2) English  3) Espanol (fica salvo). Atalhos: `/language`, `/idioma` |
| `/voz` | acessibilidade: le cada resposta em voz alta com a voz do sistema (speech-dispatcher/espeak no Linux, System.Speech no Windows, `say` no Mac); digitar de novo desliga; ESC cala. Atalhos: `/voice` |
| `/fundo` | cor de fundo da tela: branco, amarelo, verde, azul, vermelho, preto ou `padrao`; a letra muda sozinha para continuar legivel (fundo claro = letra escura). Atalhos: `/background` |
| `/fonte` | tamanho da letra: 1 normal, 2 grande, 3 maior, 4 enorme. No Windows muda na hora; no Linux/Mac reabre a janela com zoom (ou ensina as teclas do seu terminal). Atalhos: `/font` |
| `/ditar` | acessibilidade: escreva FALANDO. O TEO ouve o microfone, transcreve no idioma da tela e poe o texto na linha para conferir antes do ENTER. O modelo do idioma (pt/en/es, ~55 MB) e baixado uma vez, na primeira vez; depois funciona sem internet e o som nao sai do seu computador. Atalhos: `/dictate`, `/dictar`. Na tela fixa a tecla F2 faz o mesmo, e com a linha VAZIA DOIS espacos seguidos tambem (um espaco sozinho e' espaco normal; um bip avisa que comecou a ouvir, outro que parou; ESC corta) |
| `/limpar` | apaga os rascunhos que o TEO cria na pasta `scratch` (scripts do `run_python`, textos da voz e temporarios dos comandos) e mostra o espaco liberado; pergunta antes e nao toca em conversa, memoria nem skills. Com um tamanho (`/limpar 5GB`) muda so o aviso de pasta cheia da abertura (padrao 3 GB). Atalhos: `/clean` |
| `/sessoes` | lista as conversas guardadas (data, assunto, mensagens). `/abrir <numero>` volta numa delas; a conversa aberta tambem fica guardada. Atalhos: `/sessions`, `/sesiones`; `/open` |
| `/handoff [pasta/nome]` | salva um .md na pasta que voce escolher (ou nesta) com o que foi feito, onde paramos e os proximos passos, para continuar em outro dia; o TEO procura e le esse arquivo quando voce pedir para continuar |
| `/buscar <palavra>` | procura uma palavra na conversa e mostra os trechos (voce, TEO e ferramenta). Atalhos: `/find` |
| `/exportar [nome]` | salva a conversa em `~/Documentos` como texto simples, para mandar para alguem. Atalhos: `/export` |
| `/erro` | mostra o ultimo erro tecnico registrado, pronto para copiar e pedir ajuda. Atalhos: `/error` |
| `/aviso` | liga/desliga som e notificacao do sistema quando um turno demorado termina ou quando o TEO esta esperando sua resposta (licenca). Atalhos: `/notify` |
| `/simples` | tela simples: esconde a trilha do pedido e o nome da ferramenta - para crianca ou para quem se distrai com muita informacao. Atalhos: `/simple` |
| `/reserva <numero>` | provedor de reserva: se o principal nao responder, o TEO tenta esse UMA vez no turno e volta ao principal no seguinte; `/reserva off` desliga. Atalhos: `/reserve` |
| `/telegram` | canal do telefone: cadastrar a chave do bot, ver o estado ou apagar; o pedido chega pelo chat e a resposta volta no mesmo chat (menu numerado de licenca na conversa) |
| `/schedule` | rotinas marcadas: o TEO roda sozinho no horario (1min a 1x/dia ou hora marcada 07:30); criar, listar, desligar e apagar. Atalho: `/agenda` |
| `/nova` `/skills` `/ajuda` `/sair` | conversa nova (a atual fica guardada nas sessoes), skills, ajuda, sair (`/nov` continua valendo) |

Idioma: o TEO fala portugues (de fabrica), ingles e espanhol. O instalador pergunta
o idioma no inicio e o `/lingua` troca a qualquer momento, na hora - banner, ajuda,
menus, licenca, avisos e barra de baixo. Os comandos funcionam nos tres idiomas em
qualquer idioma de tela (`/help`, `/new`, `/model`, `/thinking`, `/exit`...), e o
modelo passa a responder no idioma escolhido (se a pessoa escrever em outro idioma,
ele responde no idioma da mensagem).

Versao nova: ao abrir, o TEO confere sozinho (uma vez, sem travar a tela) se ha
versao nova e avisa "existe versao nova do TEO (vX.Y.Z). Para atualizar, digite
`/atualizar`". Sem internet ele avisa que nao conseguiu conferir e segue
funcionando; o `update_check` no `~/.bgh/config.json` desliga a consulta.

Icone: o atalho do desktop sai com o gato do TEO - Linux (`.desktop` com `Icon=`),
Windows (atalho com `teo.ico` e o exe com icone) e macOS (app `TEO.app` montado com o
`teo.icns`). Os icones vivem em `bgh/assets/` e sao gerados por `scripts/make_icons.py`
(sem dependencias). Se no Mac o atalho aparecer como pergaminho branco (instalacao
antiga), rode `scripts/consertar_icone_mac.sh`: conserta sem reinstalar.

- Pensamento do modelo: se o servidor devolve `reasoning_content`/`reasoning`
  (llama.cpp com Qwen thinking, DeepSeek-R1 etc.), aparece como
  `pensamento> ...` antes da resposta.
- Contexto: apos cada resposta sai `contexto: NN% de 250000 chars` (verde/amarelo/
  vermelho); aos 85% a barra de baixo entra na cor de alerta e a proxima rodada
  compacta sozinha em resumo (o TEO avisa na tela enquanto compacta). Se o servidor
  recusar o tamanho, ele compacta e tenta de novo em vez de parar. O medidor anda a
  cada rodada (nao so' no fim) e, quando a conversa ja' passou do limiar, a compactacao
  roda no FIM de um turno demorado - o proximo comeca com espaco. O ponto de
  compactacao e ajustavel: `context_compress_pct` no `~/.bgh/config.json`; com
  `summary_model` um modelo menor pode fazer o resumo.

## Tela do navegador (o mesmo TEO, com botoes)

Quem abre o TEO - pelo icone da area de trabalho ou digitando `bgh` - escolhe como
quer usar:

      Como voce quer usar o TEO?
        1. Na tela do navegador (bonita, com botao)
        2. No terminal (como sempre)
        3. Configuracoes
        4. Sair

- A opcao 1 abre a MESMA conversa numa tela do navegador, em `127.0.0.1` numa
  porta livre: letra grande, botao Enviar, rascunho do modelo recolhido, painel
  "O que o TEO esta fazendo" e medidor de contexto. Nada para instalar, nada de
  internet: o navegador que a pessoa ja tem.
- Licenca: os quatro caminhos viram botoes grandes. Se ninguem responder (aba
  fechada, computador suspenso), o TEO NAO faz - falha fechada, igual ao Enter
  sozinho do terminal.
- Trocar de tela sem sair: `/tela` (ou `/screen`, `/pantalla`, `/app`,
  `/navegador`) no terminal abre o navegador; o botao **Terminal** na tela do
  navegador traz de volta.
- Documento citado na resposta vira link: o caminho que o TEO escreve (PDF, DOCX,
  XLSX, CSV, imagem, TXT...) fica clicavel e abre em outra janela, sem perder a
  conversa. So abre arquivo dentro das suas pastas e de tipo conhecido.
- A opcao 3 (Configuracoes) mexe no que antes so existia em arquivo: abrir para a
  rede (com aviso e confirmacao digitada), idioma e modelo. Fica gravado no
  `~/.bgh/config.json`; `bgh app --local` ignora a rede so naquela execucao.
- O nucleo e o mesmo: memoria, conversa, ferramentas e licencas. So a tampa muda.
- Para acesso de fora de casa use tunel SSH ou Tailscale - nao abra porta no
  roteador.
- Atalhos: `bgh app` (vai direto ao navegador), `bgh chat` (vai direto ao
  terminal).
- Tamanho da tela: abre a 75% (cabe numa janela de notebook, com o rodape e a
  dica a vista). `/zoom 100` (ou 90/110/125) aumenta; `/zoom auto` deixa a tela
  escolher. No terminal o tamanho da letra e o `/fonte`.

## Ver a tela e ler sites com login (0.2.37 a 0.2.39)

- `ver_pagina`: o TEO abre a sua pagina (arquivo .html ou endereco) num navegador
  de verdade e OLHA: o texto que so aparece depois do JavaScript, os erros do
  console e um print da tela. Serve para ele conferir o que ele mesmo acabou de
  construir (ciclo de desenvolvimento) e para ler pagina que monta o conteudo
  com JavaScript. Nao pede licenca - e a mesma coisa que abrir e olhar.
- `ver_tela`: print da SUA tela, para o caso de site com login: voce entra no
  navegador, deixa a pagina aberta e pede "olha a minha tela". Pede licenca antes
  de fotografar, porque o print leva tudo o que estiver aberto na tela.
- Sites com login, lendo o TEXTO (melhor que imagem para lista de e-mails,
  relatorios e tabelas): `/site abrir https://...` abre uma janela do navegador
  do TEO para VOCE entrar; voce fecha a janela e pede a leitura. Se o site
  oferecer "manter conectado", marque - cookie de sessao sozinho nao fica
  guardado.
- `/site` mostra se ha login guardado; `/site esquecer` apaga tudo (cookies e
  sessoes). O TEO nunca digita senha, nunca clica em "entrar" e nao automatiza
  sessao: quem entra e voce.
- O navegador do TEO usa um perfil proprio (`~/.bgh/navegador`), separado do seu
  navegador pessoal - ele nao encosta nas suas senhas e abas.
- Tabelas na resposta agora saem como tabela de verdade na tela do navegador, e
  caminho de documento (inclusive .html) vira link que abre em outra janela.

## Telefonema: o TEO no Telegram (0.2.72)

O mesmo TEO, sem tela: voce manda uma mensagem para o bot no telefone, ele roda na sua
maquina e devolve a resposta no MESMO chat que pediu. Serve para pedir algo de longe
(olhar uma pasta, achar um arquivo, mandar um aviso) sem abrir o terminal.

| O que voce faz | O que acontece |
|----------------|----------------|
| digitar `/telegram` na barra | menu numerado com 4 opcoes: cadastrar chave, ver estado, LIGAR DE NOVO, apagar |
| criar o bot no `@BotFather` e colar a chave | o TEO testa a chave na hora e avisa se ela nao vale |
| mandar `/start` no bot e depois `/telegram` (quem fala) | o TEO mostra o numero do SEU chat, voce nao precisa saber de cor |
| mandar a pergunta no bot | ele roda na maquina e responde no seu chat; o topo do chat mostra "Digitando..." enquanto o turno anda e o aviso "trabalhando nisso: ..." sai no mesmo chat |
| mandar `/ajuda` (ou `/help`, `/ayuda`) ou so' a barra `/` | o gateway devolve a lista de comandos NA HORA, no chat: sao os MESMOS comandos da tela, sem passar pelo modelo |
| responder o menu de licenca no proprio chat | 1 desta vez, 2 nesta conversa, 3 sempre, 4 nao (o mesmo menu da tela) |

Regras que valem aqui:

- So o dono e os chats da lista fechada mandam. Sem dono cadastrado, o bot fica mudo.
- Figurinha, foto e enquete nunca viram pedido.
- A chave do bot fica em `~/.bgh/config.json` (permisso 600) e na tela aparece so a
  mascara (ex.: `9266...X0`).
- O gateway RELE o `~/.bgh/config.json` a cada ciclo: quem troca de modelo pelo
  painel nao precisa reiniciar na mao; o proximo pedido ja sai no novo e o dono
  recebe UM aviso curto no chat.
- Trocar de codigo do TEO exige liga-lo de novo: use a opcao reiniciar do `/telegram`
  (`systemctl --user restart teo-telegram.service`). Sem isso o gateway continua
  rodando o codigo velho ate o proximo login.
- A sessao do chat fica num arquivo proprio: o servico do Telegram define
  `Environment=BGH_SESSION_FILE=~/.bgh/session-telegram.json`. Maquinas novas
  precisam dessa linha no servico senao o chat compartilha a conversa da tela.
- Uma janela le o bot por vez (o Telegram deixa so uma). Se aparecer "mais de uma janela
  esta lendo este bot", derrube a outra janela antes.
- Sem janela aberta, nada perigoso roda: o pedido que precisa de licenca fica parado
  esperando sua resposta no chat por 5 minutos e depois e recusado.

O comando que mantem o gateway ligado (o servico do sistema chama ele sozinho):

```bash
.venv/bin/python -m bgh telegram          # liga agora (Ctrl+C para sair)
.venv/bin/python -m bgh telegram --quem   # mostra quem falou com o bot
.venv/bin/python -m bgh telegram --status # diz se o servico esta ativo
.venv/bin/python -m bgh telegram --parar  # desliga o servico
```

## Rotinas marcadas (/schedule)

Rotina e um pedido que o TEO roda sozinho no horario, sem voce estar na frente da tela.
Intervalos possiveis: 1min, 5min, 30min, 1h, 2h, 5h, 6h, 8h, 12h, 1x/dia, ou hora marcada
no formato 07:30. Digite `/schedule` na barra para criar, listar, desligar ou apagar.

Quem marca a hora e o agendador do proprio sistema (timer do systemd no Linux, Agendador
de Tarefas no Windows, launchd no macOS); o TEO acorda quando o sistema chama e roda o
turno sem tela, sem tocar na conversa que esta aberta na sua janela.

## Seguranca (menu simples para o usuario)

- Comando seguro: executa sem perguntar.
- Apagar arquivo (ate um so), sobrescrever existente, codigo Python que apaga, disco,
  servico, sudo, pip install: sempre pedem licenca numa tela clara em portugues com menu numerico:
  `[1] Sim, desta vez  [2] Sim, e nao perguntar de novo nesta conversa  [3] Sim, sempre
  (quando faz sentido)  [4] Nao / cancelar` - Enter sozinho ou numero errado = NAO.
- "Sempre" vira regra permanente em `command_allowlist` no config.json; revise com
  `bgh approvals` (ou `bgh approvals remove <n>` / `bgh approvals clear`).
- Codigo Python que apaga arquivo e lido pela ARVORE do programa (AST), nao por texto:
  chamada esquisita de remove/unlink/rmtree e import com alias pedem licenca; `l.remove(2)`
  de LISTA nao pede (nao e apagar arquivo).
- Piso duro que nenhuma aprovacao cruza: rm -rf /, fork bomb, dd em disco fisico.
- Escrita em caminho sensivel (/etc, ~/.ssh, .env) pede aprovacao.
- Um comando que toca varias regras perigosas pede licenca UMA UNICA VEZ,
  listando as preocupacoes juntas - antes eram varias perguntas seguidas.
- Licenca pendente na tela fixa: o menu aparece na area de mensagens e o rodape muda
  para "LICENCA PENDENTE"; a pessoa responde o numero + ENTER (ou ESC = nao).

## Autonomia (resolver sozinho, sem loop infinito)

- Faltou biblioteca Python? O TEO confirma que falta, procura o nome certo se preciso,
  chama `instalar_pacote(pacote, motivo)` - a licenca aparece para o usuario com o motivo
  em linguagem simples - instala via pip e continua a tarefa. `pip install` por
  `run_command` passa pela mesma licenca (sem saida pelo lado).
- Lembrete: quando a pessoa pede "me avise em 20 minutos", o TEO marca um aviso na
  propria tela (com som e notificacao, se o `/aviso` estiver ligado) - vale enquanto o
  TEO estiver aberto, e ele avisa isso na resposta.
- Documentos em `.docx`, `.xlsx` e `.pdf`: o `make_document` cria os tres. A biblioteca
  que faltar (python-docx, openpyxl ou reportlab) e' instalada NA HORA com a mesma
  licenca - o pacote do TEO nao engorda por causa delas.
- Anti-loop (regra dura): chamada IDENTICA repetida 3 vezes e cortada antes de executar
  ("LOOP DETECTADO"); 5 falhas em sequencia fecham o turno com uma explicacao ao usuario,
  em vez de insistir para sempre. O limite de passos por pedido (120, ajustavel com
  `/teto`) continua como teto final - e quando ele chega, o TEO avisa em vez de entregar
  documento pela metade.

## Como ele aprende

- `memory` (SQLite em ~/.bgh/memory.db): target=user guarda quem o usuario e e
  como ele gosta de resposta; target=note guarda fatos da maquina. Tudo volta
  para o system prompt das proximas conversas.
- A memoria e' buscada por ASSUNTO (indice FTS5 do SQLite, com busca simples quando a
  build nao tem): a busca e' LARGA de proposito (preferencia antiga nao se perde), mas o
  bloco que viaja com cada pedido e' escolhido pelo numero de palavras em comum e pelo
  ranking do SQLite (bm25); preferencia do usuario pesa mais que nota da maquina.
- No prompt fixo de abertura entram 30 memorias recentes + ate 10 escolhidas pelo ultimo
  pedido - preferencia antiga volta pelo assunto, nao por data.
- Pedido permanente ("meu nome e...", "prefiro...", "de agora em diante...") fica
  gravado mesmo se o modelo esquecer.
- `skill` (SKILL.md em ~/.bgh/skills): ao descobrir um procedimento que
  funcionou, o TEO cria/atualiza a skill dela. Skills de fabrica ficam em
  `bgh/skills_default/` no repo: viajam dentro do wheel e do binario, e viram a
  base de toda instalacao (o TEO da maquina ainda pode criar as suas por cima).

### Skills de fabrica (19) - o que cada uma cobre

| grupo | skills |
|---|---|
| Reparos da maquina | audio, wifi, impressora, hardware-troubleshooting, software-troubleshooting, videochamada-e-camera |
| Arquivos e documentos | arquivos-e-fotos, document-writing, instalar-app-com-seguranca |
| Trabalho com codigo | dev, dev-web, tdd, python-best-practices, spec, landing-page-design-senior |
| Pessoas e comunicacao | email-e-whatsapp, escola-e-tarefa, golpe-e-seguranca |
| Informacao | internet-research |

Cada SKILL.md comeca com cabecalho (frontmatter) com `name:` igual ao nome da
pasta e `description:` de ate 110 caracteres. A descricao e o gatilho: e ela que
aparece no indice do system prompt e faz o modelo chamar `action=load` antes do
assunto. Passar de 110 caracteres faz o indice cortar a frase no meio (o
modelo perde o gatilho); ficar sem frontmatter deixa a skill invisivel. As duas
coisas sao cobradas por teste em `tests/test_smoke.py`, que percorre todas as
skills do repo.

Escrever uma skill nova do zero: criar a pasta com o mesmo nome do `name:`,
cabecalho de tres linhas, secoes comecando por "medir antes de opinar" quando for
diagnostico, e terminar com "Freios permanentes" (o que o TEO nao faz sozinho ou
so com licenca). Skill de fabrica serve os dois publicos do Motor: para quem e de
TI, comando cru com flags e o numero medido; para idoso e crianca, uma acao por
vez, palavra concreta e nenhuma sigla sem explicao. O criterio para escolher sem
perguntar esta nas proprias skills de diagnostico.

## Conferidor de formato (o TEO no controle)

As regras de formato que a pessoa da (sem negrito, item em linha propria, maximo de
frases, resposta curta, com ou sem tabela, numeros concretos, caminho citado) sao
checadas em PYTHON no texto final - nao depende o modelo obedecer.

- O que tem conserto mecanico (asterisco sobrando, bullet virando '- ', tabela sem
  linha de separacao, coluna desalinhada) e consertado na hora, sem reescrever conteudo.
- O que exige reescrita (frase demais, tabela proibida, numero que sumiu) vira UMA
  chamada extra pedindo SO a regra quebrada - com o teto e os numeros que sumiram.
- A tela avisa o que foi consertado. O historico guarda a versao concertada (a ordem
  de conserto nao entra na conversa).
- Liga/desliga: `/conferir` (tambem `/check`, `/revisar`). No config: `format_checker`.

## Perfil cognitivo do usuario (observado, nunca perguntado)

- O TEO monta sozinho o perfil de quem usa a maquina: ele OBSERVA o que a pessoa
  digita e nao faz questionario. Nada de perguntar "voce se considera analitico?".
- O que sai da observacao: os quatro fatores do DISC (D dominio, I influencia, S
  estabilidade, C conformidade), o tamanho medio dos pedidos, quantas vezes a pessoa
  corrige a rota e quantas vezes aprova a entrega.
- Arquivo: `~/.bgh/profile.json` (+ `profile.seen.json`). Cada instalacao do TEO tem
  o seu, entao a melhoria vale para qualquer pessoa que usar o assistente.
- As linhas descritivas entram no system prompt, no bloco PERFIL COGNITIVO DO USUARIO,
  logo abaixo das preferencias que a pessoa falou.
- Ordem dada duas vezes vira regra conferida (ex.: "resposta curta"). Ordem dada uma
  vez so fica anotada e nao e cobrada - capricho de um dia nao vira cobranca.
- Prioridade na cobranca: o pedido de agora > a memoria da pessoa > o perfil observado.
- Ferramenta `perfil(action=ver)` mostra o que foi observado; `perfil(action=zera)`
  recomeca do zero e pede licenca antes de apagar.
- Sem turno suficiente (menos de 4) o perfil existe no disco mas nao fala nada: o
  turno segue exatamente como era antes.

## Imagem gerada na maquina

- Ferramenta `gerar_imagem(prompt, tamanho, destino)` fala com o servidor de imagens
  (`imagens_url` no config; padrao http://127.0.0.1:8190/v1).
- destino='entrega' salva em `~/Documentos/imagens` com nome `2026-12-08-assunto.png`
  (o arquivo fica para a pessoa pegar; nada e apagado de la).
- destino='rascunho' salva em `~/.bgh/scratch/imagens` (o `/limpar` alcanca).
- A resposta devolve o CAMINHO ABSOLUTO do PNG. Sem servidor no ar, o TEO diz o que
  subir e nao inventa imagem.

## Layout

```
bgh/                pacote do agente
  cli.py            entrada dos comandos (chat / setup / doctor / approvals)
  i18n.py           toda frase da tela nos 3 idiomas (pt/en/es)
  tui.py            TELA FIXA (prompt_toolkit): entrada embaixo, rolagem, botao parar
  chat_core.py      nucleo do chat compartilhado pelas duas telas (comandos, turnos)
  agent.py          loop + streaming + compressao + sessao + botao de parar
  llm.py            cliente OpenAI-compativel (stream + reasoning + thinking toggle)
  approvals.py      gate de licencas (menu numerico)
  prompts.py        system prompt por idioma (identidade + memoria + skills)
  palco.py          trilha do pedido desenhada enquanto o TEO trabalha
  assets/           o icone do gato (png/ico/svg) usado pelo atalho do desktop
  checker.py        conferidor de formato (regras do pedido checadas em Python)
  tools/perfil.py   perfil cognitivo observado da conversa (sem questionario)
  tools/            run_command (interrumpivel), run_python, read/write/search, web, memory, skill,
                    documento, lembrete, gerar_imagem, perfil
  skills_default/   skills de fabrica (copiadas para ~/.bgh/skills no setup)
  headless.py       turno SEM TELA (roda o pedido sem abrir janela; sem licenca, perigoso e recusado)
  schedule/         rotinas marcadas (/schedule): agenda + agendador do sistema + gatilho
  telegram/         canal do telefone: bot, gateway residente, menu de licenca no chat, servico
tests/test_smoke.py testes offline (sem modelo)
pyproject.toml      empacotamento (wheel)
build.sh            gera wheel + binario unico
scripts/            instaladores (Windows/macOS/Linux) + make_icons.py
```

Estado do usuario fica todo em `~/.bgh/` (config.json 600, memory.db, skills/, session.json).

## Testes

```bash
.venv/bin/python tests/test_smoke.py   # 1314 verificacoes offline (FakeLLM, sem rede)
.venv/bin/python tests/test_app.py     # tela do navegador (socket/loopback)
.venv/bin/python tests/test_rapido.py  # checagens de abertura em 0.3s
```

A suite percorre todas as `SKILL.md` de fabrica e exige o contrato (frontmatter,
nome igual a pasta, descricao ate 110 caracteres, corpo com conteudo): skill mal
formada nao passa despercebida nem sai no pacote.

## Distribuir sem clone de repo

```bash
bash build.sh
```

Gera em dist/:
- `bgh_motor-<versao>-py3-none-any.whl` (vale para Windows, macOS e Linux) - na
  maquina do cliente: `pip install bgh_motor-*.whl` e o comando `bgh` passa a existir.
- `TEO` - binario unico para Linux (mesma maquina/arquitetura): copiar para o
  cliente e rodar `./TEO`. O binario `TEO-macos`
  (macOS) sao gerados pelo GitHub Actions em cada tag e anexados ao Release.

## Documentacao

- `docs/ARQUITETURA.md` - como o TEO funciona por dentro (modulos, seguranca, botao de parar, testes, empacotamento).
- `docs/CHANGELOG.md` - o que cada versao entrega.
- `docs/DESENVOLVIMENTO.md` - fonte unica de quem mexe no codigo (estado medido, regras, ciclo de release).
- `docs/TEO_SPEC.md` - especificacao do sistema, feita para reconstruir o TEO do zero.

## Roadmap proximo round

- Menu de permissoes tambem no modo nao-interativo (cron/-q) com `--yes`.
- Empacotar para outras distribuicoes (o binario `TEO` e gerado na maquina alvo).

===============================================================================
>>>>  LE ISTO ANTES DE FECHAR A PAGINA  <<<<
===============================================================================

O TEO nasceu das maos de um desenvolvedor brasileiro, feito do zero, e
continua dele pra voce: o programa e aberto, o codigo e seu, para sempre.

Mas existe um custo invisivel atras da tela: o cerebro que faz o TEO
pensar quando o servidor local do usuario nao da conta. Se o TEO ja te
ajudou a escrever um e-mail, arrumar uma pasta, tirar nota fiscal de
uma foto ou resolver o que quer que seja na sua maquina, ha um jeito
simples e direto de retribuir:

              >>>>  ASSINE IA.NUBESBR.COM  <<<<

              https://ia.nubesbr.com

Sua assinatura paga o servidor que faz o TEO pensar e mantem este
projeto vivo - sem propaganda, sem venda dos seus dados, sem pegadinha.
Quem assina usa o modelo do servidor lado a lado com o TEO: e so
cadastrar o provedor (o TEO pergunta a chave uma vez) e conversar.

Cada assinatura financia a proxima versao. Obrigado por chegar ate o fim
do README - quem le tudo merece saber quem mantem a luz acesa.

===============================================================================

## Licenca

MIT (arquivo `LICENSE` na raiz): use, estude, modifique e distribua.
