## 0.2.82

Tarefa de fundo de verdade e pergunta no meio do turno nao fecha mais a tarefa.

- Nova ferramenta `tarefa_fundo`: lanca o comando solto (sessao propria, como o
  run_command) e devolve NA HORA. Uma thread vigia o pid e avisa na tela quando
  termina, pelo mesmo canal do lembrete. Acoes: iniciar, status e parar. O gate
  e o MESMO do run_command (comando perigoso pede licenca; piso duro nunca
  passa). O rodapé mostra `fundo: <pids> rodando` enquanto houver tarefa viva.
  O aviso so funciona com o TEO aberto; o processo sobrevive ao fechamento.
- Pergunta digitada no meio do turno: a instrucao "responda e continue a
  tarefa original" vai junto do texto injetado, e uma rede de seguranca faz
  uma re-tentativa quando o modelo responde curto e ia fechar o turno. O ESC
  continua parando tudo, como sempre.
- Suite: 1355 verificacoes offline verdes (13 novas), tela 191, rapido 16.

## 0.2.81

A licenca de risco pelo Telegram parou de negar sozinha. Medido ao vivo na maquina
do dono em 18/12/2026: ele digitou 1 no chat e recebeu "BLOQUEADO: o usuario nao
quis instalar 'piper-tts'". Nao foi falha de quem digitou - o menu nem esperava.

- `gateway._executar_padrao`: quando nao ha resposta guardada, o menu agora ESPERA
  a resposta do dono pelo MESMO long polling do gateway (ate 300 s), em vez de
  devolver None e virar "d" (negado) na hora. O comentario que dizia
  "Sem resposta na fila ... Nada espera." saiu do caminho real do chat.
- Resposta ja guardada pelo ciclo continua valendo na hora, sem nova espera
  (nada engole mensagem de outro chat: o que nao e resposta vai para pendentes).
- Passou o prazo ou a pessoa nao respondeu: continua NEGADO (falha fechada, como
  na tela). Sem dono cadastrado, nenhuma licenca e aprovada (regra antiga intacta).
- Voz do chat: o motor (Piper) foi instalado no venv do SERVICO (python 3.12),
  que e por onde a nota de voz roda. Antes faltava la e o aviso era "este TEO
  ainda nao tem o motor de voz instalado". Conferido ao vivo: Helena
  (pt_BR-helena-medium) gerou OGG/Opus 25160 bytes, bitrate ~71 kbps medido.
- Velocidade da fala conforme a escolha ouvida pelo dono em 18/12: length-scale 1.0
  e audio 64k (variante rapida). A variante lenta (1.45 / 48k) tinha sido preterida.
- Comentarios corrigidos para nao mentir sobre a maquina: cabecalho de `bgh/tts.py`
  dizia "miro-high" e "OGG/Opus 32 kbps" (agora Helena e 64 kbps); o docstring de
  `_enviar_resposta_em_voz` dizia "pt=Miro" (agora pt=Helena).
- Binario unico (TEO): o Piper voltou a FICAR FORA do binario. Com o motor de voz
  instalado no venv, o PyInstaller passou a embuti-lo junto com onnxruntime e numpy,
  e o arquivo foi de 34M para 62M. A voz pertence ao SERVICO do Telegram (instalacao
  por wheel, no venv), nao ao binario que o cliente copia: TEO.spec agora traz
  excludes=['piper_tts', 'onnxruntime', 'numpy'] e o binario volta a 34M. Sem o motor
  instalado, o TEO avisa em texto ('este TEO ainda nao tem o motor de voz instalado')
  em vez de falhar calado.
- Suite 1337 -> 1342 (+5 verificacoes cobrindo os tres casos da licenca: esperou e
  aprovou, resposta guardada vale sem esperar, prazo vencido nega); test_app 191;
  test_rapido 16.

## 0.2.80

Duas telas de configuracao deixam de exigir que a pessoa saiba o dado de cor:
o /schedule mostra as frequencias e o /telegram ensina como conseguir a chave
e o numero do chat. Medido ao vivo em 18/12/2026.

- `/schedule` criar: a frequencia sai LISTADA com numero antes de perguntar
  ([1] 1 minuto ate [10] 1 vez por dia), em pt/en/es. Antes a pessoa recebia
  so "com que frequencia?" e precisava saber os intervalos de memoria.
- Deliberadamente nao usamos o menu numerado pronto (ask_choice) nessa pergunta:
  la o ENTER sozinho escolheria a opcao [1] e criaria uma rotina de minuto em
  minuto por engano. Aqui ENTER ou numero fora da lista viram aviso, e a agenda
  continua vazia (teste prova isso).
- A pergunta da hora passou a mostrar o formato com exemplo:
  "formato HH:MM, exemplo 07:00 ou 21:00" (antes era "(formato 04:30)").
- Escolha invalida agora reimprime a lista das 10 frequencias junto do aviso.
- `/telegram` configurar: a pergunta da chave virou passo a passo do @BotFather
  (buscar @BotFather, /newbot, nome + usuario terminado em "bot", ler a linha
  Token, colar inteiro) mais o atalho /token para quem ja tem bot criado.
- Fallback do chat_id (bot ainda sem /start): guia com @RawDataBot e
  @userinfobot, mandando /start e lendo o campo id do JSON devolvido, com
  exemplo concreto e o aviso de que em grupo/canal o numero vem negativo.
  O guia sai UMA vez, so no caminho em que o TEO nao achou o chat sozinho.
- No webapp o guia vai dentro do cartao de pergunta (limite conferido: 11 linhas
  da lista e 7 do guia contra CONTEXTO_PERGUNTA = 14).
- Fabrica do servico do Telegram corrigida: `servico._unit_conteudo()` agora grava
  a linha `Environment=BGH_SESSION_FILE=~/.bgh/session-telegram.json` na unit. Antes
  a linha so existia quando era colocada na mao - maquina nova que usasse a opcao
  instalar do `/telegram` ficava com chat e tela dividindo a mesma conversa (medido
  nesta maquina em 18/12: a unit instalada nao tinha a linha e o teste acusou).
- Fabrica do servico tambem grava o PATH por extenso (`Environment=PATH=<python>/bin:/usr/bin:...`).
  Motivo medido em 18/12: um drop-in feito na mao com `PATH=/caminho:%PATH` virou
  `teo/telegramATH` - o systemd nao expande `%P` nem `$PATH` dentro de `Environment=`
  (man 5 systemd.exec). Sem `/usr/bin` no ambiente, `shutil.which('ffmpeg')` deu None e
  chamar ffmpeg/systemctl deu FileNotFoundError no PID vivo: nota de voz saia WAV em vez
  de OGG. Agora a fabrica escreve a lista inteira, sem truque de shell.
- Suite 1314 -> 1337 (+23); test_app 191; test_rapido 16.

## 0.2.79

O Telegram vira uma conversa de verdade: contexto entre mensagens, resposta em
voz offline e zero ruido no chat. Tudo medido ao vivo dia 17/12/2026 com o dono.

- Contexto persistente no chat: o gateway marca `canal_sem_tela=True` ANTES do
  backup do `headless.run_once`, e o `finally` nao apaga a sessao nesse caso -
  a proxima mensagem ve o historico (turno 1 vio 1 msg, turno 2 vio 2).
  TUI/webapp/agendador continuam isolados como antes.
- Sessoes separadas por canal: `config.SESSION_FILE` respeita o env
  `BGH_SESSION_FILE`; o servico teo-telegram define um arquivo proprio
  (`~/.bgh/session-telegram.json`) - o chat nunca mistura com a tela/dev.
  Instalacao nova precisa configurar esse env no servico (ver docs/DESENVOLVIMENTO).
- Resposta em voz (TTS local Piper): pedido "manda em audio" dispara
  `_enviar_resposta_em_voz` no gateway; ogg vai como nota de voz (campo voice).
  A voz segue `cfg["lang"]`: pt = Helena (feminina, escolha do dono), en = Amy,
  es = Claude - todas baixadas de uma vez e offline. Falha vira aviso curto.
- Reconhecimento ampliado: ~44 frases pedindo audio em pt/en/es
  (`canal.pede_audio`); palavras soltas que casavam com frase normal ("falar")
  foram removidas - pedido comum nao vira audio indevido.
- Gate do rm: remover SO temporarios proprios (/tmp, /var/tmp, ~/.bgh) nao pede
  licenca (era menu alarmista para limpeza do proprio ogg); piso duro intacto.
- Download oficial do anexo: `https://api.telegram.org/file/bot<TOKEN>/<path>`
  (a variante ".../download/<path>" da 404 sempre); foto tenta TODAS as variantes
  do file_id quando uma expira; log de id+size no journal.
- Progresso mudo por padrao no chat (`_MAX_PROGRESSO_PADRAO = 0`; quem quiser
  liga pelo config `telegram_progresso_max`).
- Pedido sem tela injeta a regra i18n `agent.sem_tela` nos 3 idiomas: nada de
  salvar arquivos por conta propria nem citar caminho/venv na resposta.
- Suite 1303 -> 1314 (+11); test_app 191; test_rapido 16.

## 0.2.78

Foto e voz chegam pelo chat do Telegram (antes so texto: o resto caia no chao).
- `telegram/anexos.py` (novo): baixa foto/ogg pela API do bot (getFile/download),
  converte ogg -> PCM 16 kHz com ffmpeg e transcreve com o MESMO ditado offline
  (vosk) do TEO: o audio nao sai da maquina.
- Foto vira imagem do turno pela visao (`run_once(..., imagens=[...])`, caminho
  ja existente do Agent). Caption da foto/voz entra como pedido junto.
- `canal.ler_update` reconhece photo/caption e voice/audio; `decidir`/`ciclo`
  passam tipo e file_id ao turno. Figurinha e enquete continuam ignoradas.
- Temporarios somem no fim do ciclo; falha de download/ditado vira aviso curto
  no chat (falha fechada: nada roda com anexo perdido).
- Suite 1297 -> 1303 (+6 testes do canal); test_app 191; test_rapido 16.

## 0.2.77

Tabela no Telegram deixa de chegar crua. O gateway roda o turno pelo headless
(sem tela), que pulava a conversao de tabelas do core: os pipes e tracos do modelo
iam direto para o chat, desalinhados (relato do dono dia 16/12). A fonte do
Telegram tem largura variavel, entao caixa ASCII nunca alinha la - nem no TUI nem
via terminal do celular. Agora o canal sem tela converte cada tabela com
`preparar(vertical=True)`: um registro por linha ('Registro N:' + '- coluna: valor'),
legivel em qualquer aparelho. TUI e webapp seguem iguais (caixa ASCII e grade HTML).

- `tabela.py`: `montar(..., vertical=False)` e `_montar_vertical`; `FiltroTabela(vertical=...)`.
- `headless.run_once`: prepara a resposta final em modo vertical (falha no desenho nao perde a resposta).
- Suite 1297 -> 1299+ (test_rapido ganhou as verificacoes da tabela vertical); test_app 191; tudo verde.

## 0.2.76

O Windows deixa de oferecer o `TEO.exe` e a instalacao passa a ser suave para quem
nao tem Python na maquina. Motivo medido dia 16/12/2026: o exe empacotado pelo
PyInstaller --onefile cai na detecao heuristica do Defender (`Trojan:Win32/Wacatac.B!ml`,
hash do arquivo da v0.2.75: `5316992a...ec72`). Nao era malware, mas ninguem deve ter
que clicar em "Permitir" para instalar um assistente para idoso e crianca.

- Job `windows-exe` sai do workflow build-desktop-exes (fica so' macOS). O Release do
  Windows passa a ter INSTALAR_TEO.bat + wheel (zip de Python puro, nao dispara a regra).
- `install_te_win.ps1` BAIXA o python sozinho quando a maquina nao tem: primeiro
  winget (`Python.Python.3.12`, silencioso, sem UAC), depois o instalador oficial do
  python.org 3.12.10 em modo usuario (`InstallAllUsers=0 PrependPath=1`) - URL conferida
  com HTTP 200; as versoes 3.12.11+ dao 404 no FTP. Nada de senha de administrador.
- Tudo continua dentro do venv proprio em `%USERPROFILE%\TEO`; o atalho com icone do gato
  sai na area de trabalho, e a primeira execucao abre o `setup`.
- Suite 1290 -> 1294 (+4 testes do instalador suave; os dois testes que olhavam o job do
  Windows foram reescritos para a rota nova).

Emenda da mesma versao (medida 19:03): a opcao 3 do `/telegram` dava exit status 5
do systemctl quando a unidade `teo-telegram.service` NAO esta instalada nesta maquina
(o gateway roda por `nohup`, nao como servico). Agora ela INSTALA o servico e avisa
"servico ativo (...) (nao existia como servico; eu instalei)". No Windows/macOS, sem
tarefa/agente, sai a frase "o gateway nao esta instalado nesta maquina", sem o ruido
de "nao consegui reiniciar: nao consegui reiniciar". Suite 1294 -> 1296.

## 0.2.75

O gateway do Telegram passa a pegar mudanca de config SEM reinicio na mao, e o
`/telegram` ganha a opcao de liga-lo de novo. Duas coisas medidas dia 16/12/2026:

- `rodar_gatilho()` lia o config UMA vez antes do laco; quem trocou de modelo pelo
  painel ficou com o codigo velho ate o proximo login. Agora cada ciclo rele
  (`cfg_para_ciclo()`) e a troca vira UM aviso curto para o dono do bot
  (`tg.troca_servidor`). Disco ilegivel segue com o ultimo bom config.
- Reiniciar era feito na mao (`kill` + subir de novo). `servico.reiniciar()` faz isso
  nos tres sistemas (systemctl --user restart / Agendador / launchctl kickstart), e o
  menu do `/telegram` tem agora 4 opcoes: configurar, status, REINICIAR, apagar.
  Sem Telegram configurado ele AVISA em vez de falhar calado.

Suite 1288 -> 1290 (+2: a opcao de reiniciar chama o servico e nao mexe na chave).

## 0.2.74

Trocar de modelo pelo painel nao pode virar erro cru na pessoa. Caso medido em
16/12/2026 na maquina do Nei (porta 30000): ele trocou pelo painel, o nome que
ficou gravado no config.json ficou velho e o servidor respondeu HTTP 404 "The model
X is not loaded; currently serving Y". Esse texto caia no raminho generico do
llm.py e saia como "Falha ao falar com o modelo (NotFoundError): Error code: 404 - ..."
dentro do aviso do Telegram ("deu erro nesse pedido"). Duas medias no mesmo dia
mostram por que isso precisa de caso proprio: pedir um nome EXATO de outro modelo
devolve 404, mas pedir qualquer nome FALSO devolve 200 com o que esta no ar - logo
a conferencia strict_model (_conferir_modelo) nunca dispara aqui, porque nao ha
resposta para conferir.

Correcao (bgh/llm.py, +21 linhas): MODELO_NAO_CARREGADO lista os marcadores
(is not loaded, not loaded; currently serving, model_not_found), _servindo() le
qual modelo o servidor informou e _modelo_nao_carregado() classifica pela excecao.
O raminho novo sai ANTES do 5xx e levanta LLMError com a chave i18n
"llm.modelo_trocado": os DOIS nomes (o que o TEO pediu e o que o servidor serve) e
o comando que resolve, montado por i18n.cmd("model") - "/modelo" em pt/es e
"/model" em en, entao funciona em qualquer idioma e em qualquer maquina do usuario
(local ou hospedada). Nada troca sozinho: o modelo no config permanece o antigo e
quem ajusta e' a pessoa pelo /modelo. Nao ha repeticao nem fallback neste caso.

Licao de CI medida no mesmo dia: os erros de status do openai mudam de
assinatura entre versoes (posicional na maquina local, keyword-only no
runner do GitHub), e o primeiro corte deste teste falhou nos CINCO jobs.
A regra mora em bgh/llm.py (_modelo_nao_carregado le o TEXTO da excecao),
entao o teste agora monta um erro proprio com o texto e o status_code reais
e confere, em separados, que o erro do SDK instalado tambem e reconhecido.

Testes: suite 1275 -> 1282 verdes (+7). Eles conferem o 404 MEDIDO (texto real da
porta 30000), os dois nomes na frase, o apontamento do /modelo, que o modelo no
config NAO foi reescrito, que o erro REAL do SDK instalado tambem e reconhecido e
que sem 404 o caminho antigo continua igual. test_app 191 e test_rapido 12
verdes. Catalogo i18n 825 -> 826 chaves (pt/en/es na mesma linha, ASCII puro).

## 0.2.73

O chat do telefone deixa de ficar mudo. Dois buracos medidos no uso real do gateway
(16/12/2026): o "/ajuda" nao listava nada e o topo do chat ficava morto enquanto o
turno andava, com a resposta surgindo "do nada".

Comando da barra tratado como COMANDO (bgh/telegram/canal.py, +61 linhas):
resposta_de_comando() reconhece /ajuda, /help e /ayuda pelo MESMO i18n.canon da
barra da tela, e a barra sozinha devolve a mesma lista. Antes, "/ajuda" caia em
decidir() como {"acao": "roda", "pedido": "/ajuda"} e virava palpite do modelo.
ajuda_do_chat() monta a lista a partir da MESMA i18n.help_table() da tela: nao
existe segunda tabela nem segundo parser de comandos no canal (regra da pessoa).
Da tabela saem os itens que so' a tela faz (gesto de teclado CTRL+C, ESC, F2,
roda do mouse e menu de arquivo com setas); tg.ajuda.nota, nos 3 idiomas, avisa
o que continua existindo apenas na tela. Tamanho medido: pt 4792 / en 4739 /
es 5005 caracteres, cortados em 2 partes cada, maior parte 4085/4060/4054 -
todas dentro do limite de 4096 do Telegram.

"Digitando..." vivo durante o turno (bot.py +32, gateway.py +61): digitando()
chama sendChatAction action=typing e nunca lanca excecao (falha de indicador nao
derruba o pedido, e o aviso nao expoe a chave). O Telegram apaga o indicador em
~5 s, entao _IndicadorDigitando renova por TEMPO a cada 4 s
(_DIGITANDO_RENOVA_S) numa rosca daemon com threading.Event: abrir() no inicio
do turno, manter() enquanto ele dura, fechar() derruba a rosca e join(timeout=3)
- nenhum reloginho fica vivo e o gateway volta a ficar ocioso. Renovar so' quando
uma ferramenta rodava nao bastava: pergunta simples sem ferramenta nao gera
evento nenhum (era exatamente o caso relatado).

Nada aqui muda seguranca: chat fora da lista fechada continua sem receber nada,
nem a ajuda.

Testes: suite 1244 -> 1275 verdes (+31), test_app 191 e test_rapido 12 verdes.
Suite roda com BGH_TESTE=1 (nenhum servico do SO criado). Catalogo i18n 823 ->
825 chaves (pt/en/es na mesma linha, ASCII puro). Docs: secao do Telegram nos 3
READMEs ganhou as duas linhas novas ("Digitando..." e /ajuda no chat) e a
contagem da suite passou a 1275.

## 0.2.72

Tres canais, um core. O TEO deixa de existir so na tela: ganha modo sem tela,
agenda de rotinas e o canal do telefone (Telegram), todos plugados no MESMO
Agent, Gate e ferramentas - nada de fork de nucleo.

Modo sem tela (bgh/headless.py, 53 linhas): run_once(cfg, pedido, llm, ask,
on_event) roda UM turno pelo Agent inteiro sem abrir janela nenhuma. Sem canal
de aprovacao, perigoso e RECUSADO (ask_recusa devolve 'd': falha fechada). A
conversa aberta na tela NAO e apagada: session.json e guardado, limpo para a
conversa temporaria e restaurado no fim (o turno do agendador/Telegram nao
contamina o /nova da pessoa).

Agenda (/schedule, pacote bgh/schedule/, 417 linhas): agenda.py guarda rotinas
com intervalo escolhido de uma lista fechada (1min, 5min, 30min, 1h, 2h, 5h, 6h,
8h, 12h, 1x/dia) ou hora marcada (HH:MM conferido por _HORA_RX); instalar.py
escreve o agendador do sistema (systemd user timer no Linux, Agendador de
Tarefas no Windows, launchd no macOS); gatilho.py e o entrada bgh-headless que
o timer chama. Os units Linux gravam WorkingDirectory: sem ele o systemd acorda
em ~ e o turno morre em ModuleNotFoundError: No module named 'bgh' (medido).

Telegram (pacote bgh/telegram/, 1075 linhas): bot.py fala com a API em HTTP puro
(long polling 25 s, sem biblioteca de terceiros); gateway.py e o ciclo residente
(ler > decidir > rodar > responder) ocioso entre ciclos porque o proprio
Telegram segura a conexao; config.py guarda as tres chaves no MESMO config.json
com permissao 600 e mascara na tela (a chave nunca sai inteira); servico.py
mantem o gateway vivo no SO, inclusive no BINARIO UNICO, onde nao existe python
nem 'python -m bgh...' (congelado() troca o comando por '<exe> telegram');
canal.py desenha na conversa o MESMO menu numerado de licenca da tela (1 desta
vez, 2 nesta conversa, 3 sempre, 4 nao) e devolve a escolha ao gate.
Seguranca medida: so o dono e os chats da lista fechada mandam (sem dono
cadastrado, o bot fica mudo); mensagem que nao e texto (figurinha, foto,
enquete) nunca vira pedido; a resposta do menu NAO roda como pedido novo.
Erro traduzido para a pessoa: 400/401/403/404 viram "a chave nao vale", 5xx
viram "o servidor do Telegram esta ocupado" (sem citar a chave da pessoa),
jargao de biblioteca (connectionpool, NewConnectionError, getUpdates, port=443)
nunca aparece na tela, e HTTP 409 ganhou frase propria ("mais de uma janela
esta lendo este bot ao mesmo tempo") em vez de virar falsa "falha de rede".
_motivo_curto() apaga URL, host e bot<chave> de qualquer log antes de escrever.
Chats_recentes() descobre o chat do dono pela mensagem /start: a pessoa nao
precisa saber nem digitar o numero do proprio chat.

Roteamento por canal (pedido da pessoa: "devolver a mensagem para o canal que
solicitou"): a resposta final ja saia no chat de origem; faltava o progresso.
No modo sem tela o callback on_event nao ia para lugar nenhum - agora o aviso
"trabalhando nisso: <ferramenta>" volta ao MESMO chat que pediu, com teto de 3
avisos por pedido (_MAX_PROGRESSO), senao um pedido com muitas ferramentas
virava dezenas de mensagens no telefone da pessoa.

CLI nova: subcomando "bgh telegram" (--parar, --status, --quem) e "bgh run",
com build_parser() separado de main() para o parser poder ser conferido em teste
sem rodar nada. Existe por causa do binario unico: o servico do sistema chama
este subcomando, porque quem instalou o TEO nao tem python na maquina.

Fusao anti-teste (bug real medido nesta maquina): a suite respondeu "sim" ao
convite de autostart e criou teo-telegram.service de verdade (~/.config/
systemd/user, 256 bytes, enabled, 78 restarts em ModuleNotFoundError). Agora
BGH_TESTE=1 (gravado na abertura da suite) + em_teste()/recusar_teste() em
bgh/config.py bloqueiam os SEIS instaladores de servico: teste nenhum cria ou
derruba servico na maquina da pessoa, e a HOME da suite e pasta temporaria.

Corrigidos no caminho: "SyntaxError: unterminated f-string literal" em
schedule/instalar.py linha 143 e "unterminated string literal" em
schedule/gatilho.py linha 39 (impediam importar o pacote); chat_id gravado como
"555 (Nei)" em vez de "555" quando a pessoa escolhia entre dois chats; fakes de
instalar/derrubar devolvendo string simples onde o core espera (ok, msg)
(ValueError: too many values to unpack).

Prova de ponta a ponta nesta maquina: mensagem do chat do dono foi lida pelo
gateway, rodou pelo Agent contra o modelo local (porta 30000) e a resposta
voltou ao MESMO chat - "DEVOLVIDO AO CHAT 1011818704", duracao do ciclo 33,1 s,
resposta "telegram-ok".

Testes: suite 1070 -> 1244 verdes (+174). Catalogo i18n 757 -> 823 chaves
(pt/en/es juntas na mesma linha, ASCII puro). Docs novos no repo:
docs/DESENVOLVIMENTO.md (fonte unica do desenvolvimento) e docs/TEO_SPEC.md
(especificacao para reconstrucao).

## 0.2.71

Perfil cognitivo deixa de saturar (correcao do empate DISC). Com teto antigo de 9 por
fator, os quatro contadores empatavam no maximo em ~145 turnos e o prompt passava a dizer
o mesmo de qualquer pessoa. Agora o teto bruto e 99 e ha media movel: a cada 50 turnos os
fatores antigos perdem metade do peso, entao o comportamento recente manda e nada trava.
Simulacao com 200 mil turnos: fatores ficam parados (~16), sem crescer nem empatar; o que
vai para o prompt continua limitado a 4 linhas curtas (sem encher a conversa nem atrasar).
Testes: +3 na suite (empate nao distingue mais, teto 99 respeitado, reescala cai pela
metade); suite total 1070 verdes. READMEs nos tres idiomas com as capturas novas
(ajuste de ASCII nas alt-texts das imagens).

## 0.2.70

Renome dos binarios para o nome que a pessoa ve na tela: motor.exe -> TEO.exe,
motor-macos -> TEO-macos e motor (Linux) -> TEO. Motivo: a rota dos dois cliques e
para criancas e idosos, que leem "Baixar TEO.exe" na pagina; "motor" nao diz nada para
quem nunca abriu um terminal. O comando dentro do venv continua `bgh` (nao muda).
Os binarios antigos (motor.exe, motor-macos, motor) foram removidos da propria v0.2.70
no mesmo dia: a landing so oferece TEO.exe, TEO-macos e TEO, e a duplicata poluia a
pagina de Releases. Quem tinha link salvo cai em 404 e acha o nome novo na mesma tag.
Final: 5 assets na v0.2.70 (TEO.exe, TEO-macos, TEO, INSTALAR_TEO.bat e o .whl).
Nenhum instalador baixa o binario por nome - install_te.sh e install_te_win.ps1 pegam
sempre o .whl de releases/latest, entao a renome nao afeta a instalacao Python.
README nos tres idiomas e docs atualizados. Testes: suite confere as flags
(--collect-all vosk/sounddevice no build local e CI), nao o nome do arquivo.

## 0.2.69

Skills de fabrica revisadas e ampliadas (13 -> 19).
Corrigido: a skill landing-page-design-senior entrou sem frontmatter, entao o indice do
prompt nao tinha nome nem descricao dela; 4 descriacoes (dev, dev-web, spec, tdd) passavam
de 110 caracteres e o index_lines cortava no meio da frase, perdendo o gatilho de uso.
Novas: golpe-e-seguranca, arquivos-e-fotos, email-e-whatsapp, videochamada-e-camera,
escola-e-tarefa, instalar-app-com-seguranca.
Reforco nas existentes: cada skill de diagnostico agora tem a secao "Dois publicos", que
mantem o mesmo metodo (medir, provar, um passo por vez) e muda so a linguagem - comando cru
e numero para quem e de TI, uma acao por vez e palavra concreta para idoso/crianca, com o
criterio de decidir qual publico sem perguntar.
Teste anti-regressao em tests/test_smoke.py: percorre todas as SKILL.md de fabrica e exige
frontmatter, nome igual a pasta, descricao presente e <= 110 chars. Total: 1067 verdes.
Documentacao: README.md, README.es.md e README.en.md ganharam a tabela das 19 skills de
fabrica e o contrato de uma SKILL.md (frontmatter + descricao ate 110 chars, com o motivo:
o index_lines corta a descricao nesse tamanho). Corrigido nos tres idiomas: diziam que as
skills de fabrica ficavam em `skills/` do repo, quando o caminho real e `bgh/skills_default/`.
docs/ARQUITETURA.md ganhou o contrato e a prioridade usuario > fabrica no discover().
Teste novo confere que a tabela do README bate com as pastas do repo (a doc nao envelhece
sozinha). Total: 1067 verdes.

## 0.2.68

Skill de fabrica nova: landing-page-design-senior (receitas visuais aprendidas com a
comparacao da landing do Claudinei - paleta com personalidade, textura kraft, marquee
infinito, selo giratorio). Entra no pacote via skills_default/**/* e vem de fabrica em
qualquer instalacao. Bump de versao; sem outra mudanca de codigo.

## 0.2.67

Busca web hibrida: quando o DuckDuckGo falha (medido 09/12 nesta rede: dominio resolve
para IP da Microsoft que nao responde), o Bing entra como reserva mas medido tambem devolve
resultados sem relacao com a consulta; por isso foi REMOVIDO dos endpoints. O ultimo recurso
agora e o NAVEGADOR headless (Chrome/Edge, ja presente em qualquer maquina): o TEO abre o
Google em modo headless, extrai o texto visivel dos resultados (titulo, snippet, endereco,
horario) e devolve ao modelo. Funciona sem servidor externo, sem docker, sem chave de API -
serve para as maquinas dos usuarios finais (idosos e criancas) plugadas em qualquer API de
modelo (DeepSeek, OpenRouter etc.). Medida com a pergunta real do Nei ("Xcenter 3D shopping
Boulevard metro tatuape"): saiu o endereco (Rua Goncalves Crespo, 78), horario e lojas;
com "PETR4 cotacao hoje" saiu a cotação (40,98 BRL). Testes: 951 verdes.

## 0.2.66

Itens 16b e 16d do backlog (fecham o item 16): quando as duas tentativas voltam sem texto,
o turno fecha pelo caminho formal com o pedido guardado para entrar sozinho no proximo
turno; strict_model (ligado por padrao) confere o nome devolvido pelo servidor antes de
gravar qualquer coisa no historico.

## 0.2.65

Item 16 do backlog: o anti-loop do harness e a conferencia de quem respondeu.

- Aviso de LOOP passa a listar as chamadas que JA deram certo na rodada, para o modelo
  mudar de rota em vez de repetir a mesma chamada (antes ele recebia so uma negacao de
  196 chars; medido em 09/12: 18 avisos num turno e texto final vazio).
- O TEO confere o campo `model` da resposta do servidor contra cfg["model"] e avisa na
  tela quando o servidor respondeu com OUTRO modelo (medido: um pedido com nome nao
  carregado devolve HTTP 200 com o modelo que esta no ar).
- 9 testes novos cobrem os dois pontos (total 946 no smoke, 191 na tela).

# Changelog

## 0.2.64

Revisao interna pedida pelo Nei depois do lancamento do /temperatura: o numero da
fabrica mora num lugar so, temperatura invalida nao viaja para o servidor e os
backups antigos do config.json se podam sozinhos.

- DEFAULT_TEMPERATURE agora vive em bgh/config.py ao lado dos DEFAULTS; chat_core
  parou de manter a propria copia (o llm.py tambem nao digita mais o 0.3 na mao -
  eram dois lugares com o mesmo numero).
- Trava anti-NaN/inf/texto no envio: quem editar o config.json na mao e gravar um
  valor que nao e numero real de 0 a 2 recebe o padrao de fabrica na requisicao,
  em vez de mandar NaN ao servidor. A trava e `temperatura_valida()` em
  bgh/config.py, usada nos dois caminhos (chat e chat_stream). O valor no arquivo
  NAO e reescrito: o comando continua mostrando o que esta la.
- save_config agora faz ele mesmo a copia .bak do valor ANTERIOR antes de gravar
  (antes quem copiava era mao, por isso existiam .bak velhos sem dono) e poda os
  config.json.bak*: guarda no maximo CONFIG_BAK_MAX (3), contando o .bak imediato -
  que fica sempre protegido - e as copias datadas mais novas. Na maquina do Nei
  (08/12) havia 5 copias antigas de novembro; a primeira gravacao ja deixa so 3.
  Desempate por nome quando duas gravacoes caem no mesmo segundo (mtime igual).
- Podagem automatica do scratch/tmp (item da revisao das 15h): quando o conjunto
  passa de 300 MB, `limpeza.podar_sub_tmp()` apaga as pastas mais antigas ate'
  sobrar menos de 150 MB; roda uma vez por sessao, no arranque do ChatCore. Na
  maquina do Nei (08/12) estavam acumuladas 676 MB em 414 pastas de teste.
- Teto nos arquivos que crescem para sempre: erro.log guarda os ultimos 512 KB e
  o historico da seta-para-cima os ultimos 256 KB (um bug em laco nao pode encher
  o disco). A poda corta pelo começo, nunca no meio de uma linha, e falhar aqui
  nunca derruba o turno.
- Fatia 1 do item 3 (revisao das 15h): a lista de comandos da ajuda do navegador
  passou a morar em bgh/i18n.py (APP_ITENS), ao lado dos proprios textos - o
  app_servidor so' le, nao mantem mais copia. Quatro comandos que existiam no
  terminal e faltavam na webapp entraram na lista (/ajuda, /abrir, /mem, /erro).
  Teste novo amarra as duas pontas: todo comando da ajuda do terminal (fora os
  que sao so da tela fixa) precisa estar na lista da webapp, com traducao nos
  tres idiomas - comando novo esquecido para de passar batido.
- Fatia 2 do item 3 (revisao das 15h): o submit() tinha 974 linhas com 35
  comandos empilhados em elif; agora ele so roteia para quatro metodos por
  assunto (_cmd_conversa, _cmd_memoria_e_arquivos, _cmd_ajustes,
  _cmd_manutencao) e o miolo caiu para ~330 linhas. O codigo de cada comando e
  o MESMO, movido sem mudar comportamento - a suíte inteira (905 + tela 191)
  passou igual antes e depois. Bug achado no caminho e corrigido no mesmo
  passo: o dispatch novo perdia o 'return continue' do fim do bloco "/" e todo
  comando caía no turno do modelo (imprimindo contexto e resposta depois do
  /ajuda); os testes pegaram na hora.
- Fatia 3 do item 3: as pecas puras dos comandos (help_lines, parse_temperatura,
  parse_teto, parse_budget, build_approval_options, parse_approval_choice)
  mudaram para bgh/comandos_barra.py (modulo novo de 111 linhas); o chat_core
  re-exporta os mesmos nomes, entao tui.py, cli.py, a webapp e os testes nao
  mudaram nenhum import.
- Fatia 4 do item 3 verificada: nao ha frase solta fora do i18n nos dois
  arquivos - os unicos textos literais que sobraram sao tracinhos e linhas em
  branco (estrutura da tela), que nao precisam de traducao. Nada a fazer.
- tests/test_rapido.py novo: as verificacoes criticas (versao/changelog, podas,
  temperatura e trava anti-NaN, piso duro dos approvals, ajuda unificada) rodam
  em ~0.2 s para conferir cada mudanca pequena; a suite cheia (902 + tela 191)
  continua sendo a prova final antes de commitar.
- Testes novos no smoke: NaN cai no padrao no corpo enviado, texto no config cai no
  padrao sem quebrar o turno, temperatura_valida recusa o que tem que recusar, e a
  poda deixa no maximo 3 .bak preservando o backup imediato anterior.

## 0.2.63

Comando novo de tela: `/temperatura`, para escolher o quanto o modelo pode variar
sem editar arquivo nem reiniciar o TEO.

- `/temperatura` mostra o valor que vale agora; `/temperatura 0.7` muda e salva no
  config.json (vale tambem para as proximas respostas, porque o LLM le do mesmo
  dicionario); `/temperatura padrao` volta ao 0.3 de fabrica sem a pessoa precisar
  lembrar qual e. Numero fora de 0 a 2 nao muda nada e explica como usar.
- Aceita virgula decimal ("0,5"), porque em portugues se escreve assim.
- O parser mora em `bgh/chat_core.py` (`parse_temperatura`) ao lado do
  `parse_teto`, com a mesma ideia: palavra que crianca e idoso entendem.
- Aparece na ajuda (`/ajuda`) e no menu da tela do navegador, nos tres idiomas
  (pt/en/es), com o mesmo id canonico - o teste que exige isso continua verde.
- Motivo: a temperatura vinha fixa em 0.3 do DEFAULTS e so mudava editando
  ~/.bgh/config.json. Medicao do dia (Qwen4-35B-A3B no Strata): em formato facil
  e tool calling as temperaturas 0.0/0.3/0.7/1.0 empataram; com teto apertado o
  1.0 foi o unico que falhou (gastou a saida pensando e devolveu vazio). O
  comando existe para experimentar na pratica, nao porque 0.7 seja melhor.
- Testes: 12 verificacoes novas em tests/test_smoke.py (parser, comando,
  persistencia em disco, corpo enviado ao servidor, ajuda e menu). Suite geral
  891 verificacoes; suite da tela 191. Nenhuma regressao.

## 0.2.62

Itens do backlog (Documentos/backlog-teo-melhorias.md): resultado cortado que
recupera, memoria escolhida por assunto, conferidor de formato em Python, licenca
de Python pela AST e ferramenta de imagem com destino certo.

- truncate(): todo resultado de ferramenta maior que 6000 chars era cortado em
  cabeca + cauda, e o MEIO - onde costumam estar os numeros - se perdia sem aviso.
  Agora o texto INTEIRO e gravado em ~/.bgh/scratch/cortados/<carimbo>.txt e o aviso
  aponta o caminho, para o modelo ler a parte que faltou em vez de improvisar.
- Memoria, selecao por turno (item 3): a BUSCA continua larga (OR de todas as
  palavras uteis), para preferencia antiga nao se perder. O aperto aconteceu na
  SELECAO: entram as memorias que casam 2 ou mais palavras diferentes do pedido;
  se nenhuma casar 2, ficam as 2 melhores pelo bm25 (nunca volta a zero);
  target=user pesa mais que target=note. Novo `relevante_ranked()` devolve
  (alvo, texto, casas, score) - o ranking ficou visivel para teste (achado 10).
- Memoria, prompt fixo (item 4): entravam so as 40 mais recentes, e preferencia
  antiga saia por data. Agora o bloco e 30 recentes + ate 10 escolhidas pelo
  assunto do pedido; target=user tem teto de caracteres dobrado; quando nao cabe,
  solta primeiro a recente menos util e so depois caem as extras.
- Compactacao (item 5 + achado 9): session.pre-compact.json era UM arquivo
  sobrescrito a cada compactacao - a segunda compactacao apagava a primeira. Agora
  existem copias datadas (session.pre-compact-<carimbo>.json) com poda em 3, e o
  teste confere o CONTEUDO do arquivo (o dado da primeira compactacao continua
  recuperavel em disco).
- Resposta sem texto (item 6 + achado 11): quando as DUAS tentativas voltavam sem
  texto, o turno fechava com o assistente VAZIO no historico. Agora o agente
  devolve a frase "o modelo terminou sem texto de resposta" e a tela mostra um
  unico aviso amarelo (sem duplicar a frase).
- instalar_pacote (item 7 + achado 12): conferido com importlib.util.find_spec
  antes de rodar o pip. Biblioteca ja instalada devolve "JA INSTALADO" e nao chama
  o pip (antes, rich instalado mesmo assim chamou o pip uma vez).
- Conferidor de formato (item 8, novo bgh/checker.py): as regras de formato do
  pedido (sem negrito, item em linha propria, maximo de frases, frase curta, com
  ou sem tabela, numeros preservados, caminho citado) sao checadas em PYTHON no
  texto final, sem pedir ao modelo. O que tem conserto mecanico (asterisco
  sobrando, bullet virando '- ', tabela sem linha de separacao, coluna desalinhada)
  e consertado na hora; o que exige reescrita vira UMA chamada extra pedindo
  somente a regra quebrada (com o teto e os numeros que sumiram). A ordem de
  conserto nao entra no historico - entra a versao concertada. Liga/desliga com
  /conferir (ou /check, /revisar); no config: format_checker.
- Bloco de dados da compactacao (item 2): cada trecho ganha a etiqueta da
  ferramenta que o produziu ([run_command], [read_file], ...) e o recorte preserva
  primeiro a linha que tem numero/medida. Leitura repetida do mesmo arquivo entra
  uma vez so.
- Licenca de Python (item 13): a delecao era bloqueada por texto literal, entao
  `os .remove("...")`, `getattr(os, "remove")(...)`, `__import__("os").unlink(...)`
  e import com alias passavam sem perguntar. Agora `chamadas_de_delecao()` le a AST
  (nomes reais de funcao/metodo, alias resolvido, os.system com rm) e nao confunde
  `l.remove(2)` de lista com apagar arquivo.
- Imagem (item 14, nova ferramenta gerar_imagem): entrega em ~/Documentos/imagens
  (destino 'entrega', nome <ano>-<mes>-<dia>-<assunto>.png) ou rascunho em
  ~/.bgh/scratch/imagens (destino 'rascunho', coberto pelo /limpar). Devolve o
  caminho absoluto do PNG. Sem servidor de imagem no ar, a resposta diz o que
  subir e manda nao inventar imagem. Config novos: imagens_url (padrao
  http://127.0.0.1:8190/v1) e imagens_timeout_s (180).
- Reabrir conversa: o ultimo pedido salvo escolhe as memorias relevantes do prompt
  de abertura (antes o prompt fixo vinha sem pedido nenhum).
- Teste da imagem no Windows: a checagem procurava "Documentos/imagens" dentro da
  string do caminho, e no Windows o separador e' barra invertida - o teste passava no
  Linux e falhava la. Agora compara as PARTES do caminho (nome da pasta e pai) e usa
  Path.is_absolute(), validos nos tres sistemas.
- Suite local: 879 verificacoes gerais (tests/test_smoke.py, 6561 linhas) + 191 da
  tela (tests/test_app.py). CI verde nos tres sistemas (Linux, Windows e macOS,
  Python 3.11 e 3.12).

## 0.2.61

Os testes que deixaram o CI vermelho no macOS e no Windows (o programa nao mudou).

- macOS: o teste do aviso dizia "o corpo 'pronto' esta na lista" comparando o texto
  com a LISTA de argumentos; no osascript o texto vai dentro do `-e` e o teste usava
  igualdade, nao "contem". Agora procura o texto dentro de cada argumento.
- Windows: o teste da navegacao por caminho usava "/home/am", que so' existe no
  Linux. Agora usa uma pasta REAL do sistema (a mesma nos tres), e o caso de
  caminho inexistente continua valendo em qualquer SO.
- Memoria: os testes de FTS5 (palavras fora de ordem e radical) agora so' rodam
  quando o SQLite da maquina tem FTS5; sem ele o teste cobra o que vale de fato
  (busca pelo texto exato, via LIKE).
- Nada no programa mudou: 0.2.60 e 0.2.61 sao o mesmo conteudo da 0.2.59.
  Suite local: 797 verificacoes gerais + 191 da tela.

## 0.2.60

Correcao do TESTE que deixou o CI vermelho na 0.2.59 (o programa nao mudou).

- A 0.2.59 NAO saiu: todos os jobs do CI falharam por um detalhe do teste novo do
  retry (0.2.48). O teste montava as excecoes do SDK com um objeto falso; na versao
  do openai que o CI instala, o `__init__` de `APIConnectionError` monta a mensagem
  a partir do pedido e exige um request de verdade (metodo, URL, cabecalhos, corpo).
  Na maquina local o openai instalado nao faz essa chamada, entao passava aqui e
  quebrava la'.
- AGORA o teste cria um request de verdade da biblioteca HTTP disponivel (httpx no
  CI, httpx2 aqui) e so' cai no objeto simples se nenhuma existir.
- Conteudo funcional desta versao = o da 0.2.59 (menu do "/" com comandos no comeco
  da linha e pastas depois de texto, espaco/espaco para ditar, ESC preservando o
  texto). Suite local: 797 verificacoes gerais + 191 da tela.

## 0.2.59

"/" igual ao Hermes: no comeco da linha sao os COMANDOS; depois de texto (ou de um
espaco) sao as PASTAS, a partir da raiz.

- "/" na linha vazia: menu de comandos (como na 0.2.57), primeira linha
  "[ abrir uma pasta... ]" para quem quer o navegador.
- "/" DEPOIS de texto ("veja /" ou so' um espaco e "/"): abre o navegador de pastas
  a partir da RAIZ, com pastas primeiro e depois arquivos, igual ao Hermes. E
  navegador de verdade: digitar "/home/am" ja' filtra a pasta /home por "am";
  ENTER numa pasta TROCA o caminho na linha ("/home/" -> "/home/maria/"), ENTER num
  arquivo fecha o menu e deixa o caminho completo na linha; ".." sobe (sem virar
  "//" na raiz).
- ESPACO mudou: um espaco e' espaco (antes, com a linha vazia, ele comecava o
  ditado e era impossivel comecar uma linha com espaco - e sem isso o " /" nao
  existia). DOIS espacos seguidos com a linha vazia comecam a ouvir; F2 continua
  igual. Ajuda atualizada nos tres idiomas.
- ESC no menu: fecha e limpa a linha SO' quando nela ha apenas o gatilho; com texto
  antes ("veja /ho") o texto fica.
- Suite local: 797 verificacoes gerais (3 novas: "/" depois de texto vira caminho,
  divisao caminho/pasta+filtro, e caminho inexistente voltando para a raiz) + 191
  da tela. Alem disso, bateria no TUI de verdade (pty, 14 casos): /, " /", " /ho",
  ENTER no caminho, " /home/am", ESC com texto, @, espaco/espaco, espaco sozinho,
  "/modelo" executando, arquivo escolhido no caminho, "..", porta das pastas e
  navegador do "/".

## 0.2.58

As pastas voltam ao menu do "/": primeira linha "[ abrir uma pasta... ]".

- O que faltava depois da 0.2.57 (relatado pelo dono): o "/" virou lista de
  comandos e nao havia mais como NAVEGAR nas pastas por ali (o "@" navega, mas
  escolhendo o arquivo ele ANEXA - nao serve para so' olhar).
- AGORA: o menu do "/" abre com a primeira linha "[ abrir uma pasta... ]"; ENTER
  nela vira o navegador de antes: ".." sobe, pastas com "/" entram, setas andam,
  digitar filtra, e ENTER num arquivo poe "/ <caminho>" na linha (ENTER de novo
  mostra o arquivo). "@" continua sendo o menu de ANEXAR.
- Suite local: 794 verificacoes gerais (2 novas: a porta das pastas e' a primeira
  linha do menu do /, e no navegador do / o arquivo escolhido vai como
  '/ <caminho>') + 191 da tela.

## 0.2.57

Correcao do menu: "/" lista COMANDOS, e o comando digitado inteiro executa.

- BUG (relatado pelo dono): digitar "/" abria o menu e "/modelo" + ENTER nao
  executava nada - o ENTER do menu engolia o texto, e o menu do "/" era o navegador
  de PASTAS (nao a lista de comandos, que e' o que a pessoa espera ver ali).
- AGORA: "/" abre o menu de COMANDOS, montado da propria tabela do /ajuda (comando
  novo entra na ajuda e aparece no menu sozinho), com o nome e a explicacao curta,
  filtro pelo nome enquanto se digita e setas para escolher. "@" continua sendo o
  menu de arquivos/pastas (com ".." e subpastas).
- ENTER no menu de comandos POE o comando na linha ("/modelo " com espaco, para
  digitar o argumento) - mas se a pessoa ja digitou o comando inteiro, o ENTER
  EXECUTA: "/modelo" + ENTER roda o /modelo, e "/handoff notas/x" + ENTER roda com
  o argumento. Reconhecido pelos apelidos dos tres idiomas (`tui.eh_comando`).
- Lista de itens vazia (texto que nao e' comando nem arquivo, ex.: "/ notas/")
  agora FECHA o menu e deixa o ENTER seguir para o nucleo; antes a linha era
  apagada.
- Ajuda do "/" e do "@" atualizada nos tres idiomas (menu com setas, nao numerado).
- Suite local: 792 verificacoes gerais (5 novas: lista de comandos vinda da ajuda e
  ordenada, filtro por nome, ENTER que poe o comando na linha, "/modelo" e
  "/handoff notas/x" reconhecidos como comando, e "/", texto comum e comando
  inventado NAO reconhecidos) + 191 da tela.

## 0.2.56

Menu de arquivos e pastas com as SETAS: "@" e "/" abrem na hora em que se digita.

- ANTES: "@" e ENTER (ou "/" e ENTER) abria um menu NUMERADO; era preciso enviar a
  linha vazia e digitar o numero da opcao.
- AGORA: com a linha VAZIA, digitar "@" abre o menu de arquivos da pasta atual e
  digitar "/" abre o mesmo navegador em modo abrir/listar. Setas cima/baixo andam
  (dando a volta no fim), ENTER entra na pasta / sobe no ".." / escolhe o arquivo,
  ESC fecha e limpa a linha, e qualquer letra digitada FILTRA pelo nome (sem ligar
  maiuscula). Ao escolher um arquivo: "@" poe "@<caminho>" na linha (ENTER seguinte
  anexa, como sempre) e "/" poe "/ <caminho>" (ENTER mostra o arquivo).
- O menu desenha numa faixa propria acima da linha de digitar (mesmo esquema do
  palco, sem popup): primeira linha com a pasta atual, itens marcados com ">",
  rolagem que mantem o escolhido visivel (6 por vez) e a barra de baixo ensinando
  as teclas. A altura da linha de digitar desconta o menu, para nada sair da tela.
- Com texto ja' digitado, "@" e "/" continuam sendo o caractere normal (nao abrem
  menu). Com o TEO trabalhando ou licenca pendente, tambem nao abrem.
- Corrigido junto: "/ <arquivo>" (o que o menu poe na linha) agora mostra o
  ARQUIVO; antes ele tentava listar o arquivo como pasta e respondia "nao encontrei
  a pasta".
- Suite local: 787 verificacoes gerais (7 novas do modelo do menu: ordem dos itens,
  filtro sem maiuscula, filtro sem resultado, setas com volta, rolagem, o que vai
  para a linha no @ e no /, e a dica na barra) + 191 da tela.

## 0.2.55

/handoff: um .md na pasta do projeto para continuar o trabalho no dia seguinte.

- Comando novo: `/handoff` (apelidos /passar, /passagem) escreve o documento na
  pasta que a pessoa escolher e com o nome que ela quiser: `/handoff` vai na pasta
  atual como `handoff-AAAAMMDD-HHMM.md`; `/handoff meu-nome` salva
  `meu-nome.md`; `/handoff ~/projetos/x/nota` cria a pasta e salva `nota.md`;
  `/handoff sub/` entra na pasta e usa o nome padrao. Cabecalho com data, modelo e
  pasta; o documento em si vem do MODELO a partir da conversa: "## O que foi
  feito", "## Onde paramos", "## Proximos passos", "## Arquivos e comandos
  importantes", "## Cuidados". Transcricao limitada (30 ultimas falas, corte por
  fala) para nao depender do tamanho da conversa.
- Se o modelo falhar, o arquivo SAI mesmo assim com o registro das perguntas da
  pessoa (marcado como resumo automatico indisponivel) - handoff pobre e' melhor
  que nenhum, e a tela diz o que aconteceu.
- A resposta na tela diz o caminho e o que dizer amanha ("leia handoff-... e
  continue de onde paramos"). O prompt ganhou a regra de procurar o handoff-*.md
  mais recente quando a pessoa pedir para continuar um trabalho de outro dia.
- Ajuda das duas telas nos tres idiomas.
- Suite local: 780 verificacoes gerais (7 novas: arquivo na pasta com data,
  cabecalho e resumo, mensagem com caminho e "amanha", o caminho de reserva quando
  o modelo falha, e os tres casos de pasta/nome escolhidos) + 191 da tela.

## 0.2.54

Lembrete ("me avise em 20 minutos") e documentos em .docx, .xlsx e .pdf.

- LEMBRETE: ferramenta nova. "Me lembre do remedio em 20 minutos" vira um timer do
  proprio TEO: quando a hora chega, aparece uma linha na conversa e toca o aviso
  (som + notificacao do /aviso, quando a tela sabe). Vale ENQUANTO O TEO ESTIVER
  ABERTO - decisao do dono: nada de cron/systemd, que exigiria tres implementacoes
  (Linux/Windows/macOS) e um processo escondido. Fechou o TEO, o lembrete se perde;
  a resposta da ferramenta diz isso ao modelo, que repete para a pessoa. Teto de 20
  lembretes pendentes (modelo em loop nao enche a memoria); aceita de 0,01 a 1440
  minutos. O aviso sai pelo canal do nucleo (`ctx.avisar`), o mesmo da tela.
- DOCUMENTOS em .docx, .xlsx e .pdf: `make_document` ganhou os tres formatos.
  Decisao do dono: a biblioteca NAO entra no pacote - o TEO instala na hora com
  licenca (`instalar_pacote`). Faltando a biblioteca, a resposta diz exatamente
  qual instalar e manda chamar de novo (python-docx, openpyxl, reportlab).
  .xlsx le as tabelas markdown (| item | valor |) e monta a planilha, com cabecalho
  em negrito e largura de coluna util; .docx monta titulos, listas, paragrafos e
  tabela de verdade; .pdf usa o mesmo markdown (A4, titulo, listas).
- Suite local: 773 verificacoes gerais (9 novas: lembrete marcado, timer tocando de
  verdade, argumentos invalidos, canal do lembrete ligado pela tela, formato
  desconhecido, e docx/xlsx/pdf - gera quando a biblioteca existe, ensina a
  instalar quando falta) + 191 da tela.

## 0.2.53

Reserva de provedor: se o principal nao responde, o TEO tenta outro perfil salvo
uma vez, avisa na tela e volta ao principal no turno seguinte.

- O BURACO: provedor fora do ar, 5xx insistente ou cota estourada encerravam o
  turno com erro - mesmo quando a pessoa tinha um segundo provedor configurado
  (local + nuvem, por exemplo).
- AGORA: `/reserva <numero ou nome>` escolhe um perfil salvo como reserva (sem
  argumento mostra a lista do /provedor com o atual; `off` desliga; fica salvo no
  config). Quando o principal falha, o Agent cria o cliente do perfil de reserva
  com a MESMA conversa e o MESMO pedido, tenta UMA vez e avisa:
  "Nao consegui falar com <modelo> (<motivo>). Tentando pelo perfil de reserva
  \"<perfil>\"."
- Regras (o que NAO troca): sem reserva configurada; contexto estourado (o
  caminho e' compactar, nao trocar de provedor); texto ja' mostrado na tela
  (repetir duplicaria meia resposta); e quando a pessoa mandou parar. Nada e'
  gravado no config: a troca vale para o turno e o principal volta no seguinte,
  com aviso ("De volta ao provedor principal: <modelo>").
- A reserva herda os ganchos da tela do cliente principal (aviso de espera e
  contagem de tokens continuam funcionando no turno com problema).
- Ajuda das duas telas nos tres idiomas (o navegador ganhou a linha do /reserva).
- Suite local: 764 verificacoes gerais (8 novas: cai e a resposta chega, troca
  avisada na tela, reserva nao gruda no turno seguinte, texto ja' mostrado nao
  troca, contexto estourado nao troca, /reserva lista, define e desliga) + 191 da
  tela.

## 0.2.52

Conforto no terminal: buscar na conversa, exportar para mandar a alguem, ver o
ultimo erro e uma tela simples.

- `/buscar <palavra>`: procura na conversa atual (falas e resultados de
  ferramenta) e mostra ate 15 trechos, do mais antigo para o mais novo, com o
  rotulo de quem falou (voce/TEO/ferramenta). Antes so' existia a rolagem do
  terminal - que nao pesquisa nada depois que a tela passou.
- `/exportar` (aceita um nome: `/exportar carta`): salva o dialogo em
  ~/Documentos/teo-conversa-<data>.txt, com cabecalho (data e modelo). So' as
  falas: resultado de ferramenta nao vai, e as marcas internas que o TEO pendura
  no pedido ((AGORA: ...), memorias) sao removidas - o arquivo e' para uma pessoa
  ler, nao para o modelo.
- `/erro`: mostra o ultimo bloco do erro.log dentro da tela, pronto para copiar e
  mandar para quem da suporte. A tela continua sem traceback por conta propria.
- `/simples` (liga/desliga, sem argumento inverte; fica salvo): tela para crianca
  ou para quem se distrai com muita informacao - esconde a trilha do pedido e o
  nome da ferramenta (inclusive o caminho do arquivo), e a barra de baixo fica so'
  com o relogio da espera, o aviso de parar e o medidor. Troca na hora, sem
  reiniciar.
- Ajuda das duas telas (a do navegador ganhou a linha do /buscar e do /exportar)
  nos tres idiomas.
- Suite local: 756 verificacoes gerais (11 novas: buscar acha e avisa quando nao
  acha, exportar cria o arquivo com as falas e sem as marcas, /erro mostra o
  bloco, /simples liga e desliga, tela simples esconde a ferramenta e a barra de
  baixo, aplicar_simples troca na hora, barra nos dois modos) + 191 da tela.

## 0.2.51

Compactacao: o pedido da pessoa fica literal, leitura repetida nao ocupa espaco e
o resumo acontece depois da resposta.

- PEDIDO FIXADO: a compactacao transformava tudo em resumo - inclusive o que a
  pessoa pediu. Agora o pedido do turno entra LITERAL e na FRENTE do resumo
  ("PEDIDO ATUAL DA PESSOA (literal, continua valendo): ..."), ate 2000
  caracteres. Era o dado que mais se perdia e o que define o que o turno tem de
  entregar.
- LEITURA REPETIDA: o mesmo resultado de ferramenta (ler o mesmo arquivo tres
  vezes, rodar o mesmo comando de novo) entrava varias vezes no bloco de dados
  literais. Agora a impressao digital do resultado deduplica: fica a ocorrencia
  mais recente e o espaco sobra para resultados diferentes.
- COMPACTACAO NO FIM DO TURNO: quando a conversa ja passou do limiar (85%), o
  resumo roda DEPOIS de a resposta ser entregue, mirando 10 pontos abaixo do
  limiar - em vez de travar o meio do turno seguinte. Se nao precisa, nao roda;
  se falhar, o turno que ja terminou nao perde nada.
- MODELO DEDICADO AO RESUMO (opcional): `"summary_model": "<nome>"` no
  config.json faz o resumo com um modelo menor/mais rapido; se ele falhar, cai no
  modelo principal em vez de perder a compactacao. Sem a chave, nada muda.
- Suite local: 745 verificacoes gerais (7 novas: compactacao encolhe a conversa,
  pedido literal na frente do resumo, dedupe da leitura repetida, compactar no fim
  do turno quando passa do limiar, nao compactar quando nao precisa, resumo com
  modelo dedicado, e a queda para o modelo principal quando o dedicado falha)
  + 191 da tela.

## 0.2.50

Memoria por assunto: o que importa volta na hora do pedido (e uma rede de
seguranca grava o pedido obvio que o modelo esqueceu).

- O BURACO: o prompt levava as 40 memorias mais RECENTES. Depois de 40 gravacoes,
  uma preferencia antiga ("nao gosto de jargao", "meu nome e...") sumia para
  sempre - e a busca da ferramenta memory era LIKE '%texto%': so' achava com a
  palavra exata.
- AGORA, duas coisas. (1) Indice FTS5 com ranking bm25 (a base antiga e' indexada
  na primeira abertura; base sem FTS5 continua no LIKE de sempre - nada quebra).
  A busca entende palavras fora de ordem e ignora palavra de ligacao ("para",
  "como", "quero"...). Quando a palavra exata nao existe, tenta uma vez por
  prefixo de 4 letras: "imprimir" acha "impressora" (o FTS5 nao tem radical em
  portugues). (2) A cada turno, as memorias que COMBINAM com o pedido
  viajam junto da mensagem da pessoa, numa linha "(MEMORIAS QUE JA SEI E QUE
  COMBINAM COM O PEDIDO: ...)": ate 5 linhas / 600 caracteres, sem repetir o que
  o prompt ja mostra. E' assim que uma preferencia de semanas atras volta quando
  o assunto aparece - e sem mexer no prompt do sistema (que custaria o cache de
  contexto do servidor a cada turno).
- REDE DE SEGURANCA DA CAPTURA: modelo pequeno esquece de chamar memory(action=add).
  Agora, quando a frase da pessoa e' claramente um pedido permanente ("meu nome
  e...", "me chame de...", "prefiro...", "de agora em diante...", "nao gosto de...",
  "tenho N anos", "moro em..."), o CODIGO grava - frase curta (ate 300 caracteres),
  uma por turno, sem duplicar e sem repetir o que o modelo ja gravou no mesmo
  turno. A tela mostra em linha discreta o que ficou guardado, para a pessoa
  corrigir na hora.
- Prompt ganhou a regra da linha de memorias nos tres idiomas (usar sem perguntar
  de novo; se o pedido de agora contradisser, vale o pedido e a memoria e'
  atualizada).
- Suite local: 738 verificacoes gerais (13 novas: indice ativo, busca por assunto
  com 50 gravacoes na frente, palavras fora de ordem, radical (imprimir->impressora),
  sem-resultado, selecao por pedido, pedido sem assunto, nao repetir o prompt, bloco
  na mensagem do turno, captura do pedido permanente, sem duplicar, pedido comum nao
  capturado, captura calada quando o modelo gravou) + 191 da tela.

## 0.2.49

O TEO avisa quando para e espera voce (som + notificacao do sistema).

- O QUE FALTAVA: o menu de licenca para o turno e fica em `ev.wait()` sem avisar
  nada, e o fim de um turno longo era so' o palco se recolhendo. Quem saiu da
  frente da tela (ou quem nao enxerga bem) nao tinha sinal nenhum - e leitura de
  "travou" e' a reclamacao classica.
- AGORA: som (BEL do terminal) + notificacao do sistema (`notify-send` no Linux,
  `osascript` no macOS; no Windows fica o bip, que e' o que da' para garantir sem
  instalar nada). Dois momentos: (1) a licenca aparece - o TEO avisa na hora,
  porque dali para frente ele esta parado esperando; (2) um turno que demorou
  15s ou mais termina - avisa que a resposta esta pronta. Turno curto continua
  mudo de proposito: som a cada pergunta viraria enfeite.
- Novo comando `/aviso` (liga/desliga, sem argumento inverte; fica salvo no
  config). Vem LIGADO de fabrica: quem esta na frente da tela tem o aviso como
  confirmacao, quem saiu tem o unico sinal que existe.
- O comando do aviso roda numa thread com teto de 5s: a tela nunca espera por ele
  e uma area de trabalho sem notificador nao quebra nada (so' fica o bip).
- Textos novos nos tres idiomas (aviso de licenca, aviso de fim de turno e a
  ajuda do /aviso).
- Suite local: 725 verificacoes gerais (9 novas: regra do turno curto/demorado,
  aviso desligado, padrao de fabrica, comando do SO, sem notificador, entrega do
  aviso pela tela, licenca disparando o aviso de verdade numa thread, /aviso
  desliga e /aviso liga) + 191 da tela.

## 0.2.48

Repeticao curta de falha passageira do servidor do modelo, com aviso na tela.

- CAUSA: um timeout, um 502/503 ou a queda da conexao no meio de uma rodada
  derrubavam o turno inteiro - e num turno de seis minutos isso joga fora a
  espera e assusta quem nao e' tecnico. O cliente OpenAI era criado com
  max_retries do SDK, que repete as escuras (inclusive 429, gastando cota) e nao
  distingue um timeout de 300s de uma queda rapida de rede.
- AGORA: `LLM._pedido()` e' o unico lugar que repete. Orcamento = 1 +
  cfg["max_retries"] (padrao: duas tentativas). Repete SO o que e' passageiro:
  conexao caiu, servidor sumiu, 5xx. NAO repete timeout (a espera ja foi inteira;
  repetir custa outra), 4xx (pedido errado devolve o mesmo erro), 429/cota (cada
  tentativa gasta cota) nem contexto estourado (o caminho e' compactar - e o
  llama.cpp responde 500 quando o contexto passa, entao essa checagem vem antes
  do 5xx).
- Cada nova tentativa avisa na tela ("O servidor do modelo nao respondeu; tentando
  de novo (tentativa 2 de 2)"): silencio de meio minuto numa repeticao e' lido
  como programa travado.
- Mensagens em linguagem de gente no lugar do nome da excecao: servidor fora do
  ar vira "Nao consegui falar com o servidor do modelo em <url>. Confira se ele
  esta ligado..." e 5xx vira "O servidor do modelo esta com problema agora (erro
  503). Costuma ser passageiro...".
- O cliente OpenAI passa a ser criado com max_retries=0: quem decide repetir e'
  o codigo do TEO, num lugar so'.
- Suite local: 716 verificacoes gerais (7 novas: repete e recupera, avisa a tela,
  timeout nao repete, offline com o endereco, duas tentativas e desiste, 5xx com o
  codigo, contexto estourado nao gasta repeticao) + 191 da tela.

## 0.2.47

Conversas guardadas (/sessoes + /abrir), data/hora no pedido e historico de
entrada valendo para as duas telas.

- SESSOES GUARDADAS: o /nova nao apaga mais a conversa. Ele ARQUIVA o dialogo em
  ~/.bgh/sessoes/<data>_<hora>-<assunto>.json e o aviso na tela diz como voltar.
  Dois comandos novos: `/sessoes` lista as ultimas conversas com numero, data,
  assunto (a primeira pergunta da pessoa) e quantidade de mensagens; `/abrir
  <numero>` troca a conversa atual por aquela e avisa de qual sessao se trata.
  Trocar de sessao tambem guarda a que estava aberta: nada se perde ao voltar.
  A sessao aberta sai da lista (nao duplica arquivo) e volta nela no proximo
  /nova. Lista limitada a 50 arquivos, as mais antigas sao podadas. Mesma lista e
  mesmo numero nas duas telas, porque quem decide a ordem e' o nucleo
  (Agent.sessoes_guardadas), nao a tela.
- DATA E HORA NO PEDIDO: o prompt do sistema e' montado uma vez por sessao e
  envelhecia - numa sessao aberta o dia todo, "hoje", "amanha" e "semana que
  vem" saiam errados. Agora cada mensagem da pessoa termina com uma linha
  "(AGORA: sexta-feira, 27/11/2026, 14:32 (-03))", com o dia da semana no idioma
  da sessao (i18n.WEEKDAYS: strftime depende do locale da maquina e devolveria
  "Friday" em pt). A linha vai no texto do usuario DE PROPOSITO: reescrever a
  mensagem do sistema a cada turno jogaria fora o cache de contexto do servidor
  (no llama.cpp, reprocessar o historico inteiro toda rodada). O prompt ganhou a
  regra "use a linha mais recente, nunca deduza a data de memoria". O assunto da
  sessao ignora essa linha.
- HISTORICO DE ENTRADA NUM LUGAR SO': a seta-para-cima lia ~/.bgh/
  input_history.txt, mas so' a tela fixa gravava (FileHistory, no ENTER). Conversa
  feita pelo navegador nao aparecia no terminal. Agora o nucleo grava
  (config.add_input_history, mesmo formato do prompt_toolkit) quando a tela avisa
  que nao grava sozinha (`historico_proprio`, que a tela fixa declara) - uma
  linha so', sem texto dobrado.
- Ajuda das duas telas atualizada nos tres idiomas (o /nova agora diz que guarda
  a conversa; /sessoes e /abrir entraram na lista).
- Suite local: 709 verificacoes gerais (12 novas) + 191 da tela.

## 0.2.46

Medidor de contexto anda DURANTE o turno, nao so no fim.

- SINTOMA (relatado pelo dono no terminal): num turno longo a linha amarela de
  baixo mostrava o relogio subindo (383s, read_file 62s) e o medidor CONGELADO
  em "ctx 3% de 450k (~4.19k/128.57k toks) (1 msg)" - o valor do inicio do turno,
  muitas vezes o do prompt de sistema apenas.
- CAUSA: a barra do terminal e' repintada a cada 0,3 s (tarefa `spin` do
  prompt_toolkit), mas ela so' DESENHA o que esta guardado em `state["ctx"]`.
  Quem escreve nesse campo e' `ChatCore.print_ctx()`, e ele so' era chamado na
  abertura, no `/novo`, no `/ctx`, na troca de idioma e na SAIDA do laco de
  turnos. Dentro de `Agent.run_turn` (as rodadas de ferramenta) nao existia
  nenhuma atualizacao: medido com um modelo falso de 3 rodadas, o medidor era
  atualizado UMA vez, no fim do turno, ja com todas as mensagens.
- CONSERTO: `ChatCore.refresh_ctx()` faz so' a parte do medidor (sem repetir as
  linhas de "Contexto enchendo/compactado") e passou a ser chamado em
  `_reset_stream_state()`, que o agente dispara no inicio de CADA chamada do
  modelo. O numero anda por rodada, junto com a saida da ferramenta que acabou
  de entrar no historico, e a contagem real de tokens do servidor acompanha.
  `print_ctx()` usa o mesmo metodo, entao o texto e o "extra" continuam morando
  num lugar so.
- A TELA DO NAVEGADOR usa o mesmo evento (`set_ctx` -> "ctx"): o painel lateral
  passa a andar no meio do turno pelo mesmo caminho, sem codigo proprio.
- Suite local: dois testes novos (medidor atualiza a cada rodada e mostra numero
  novo no meio do turno) - falhavam antes do conserto.

## 0.2.45

Rascunho num lugar so, aviso de pasta cheia e a resposta nao muda de lugar.

- TELA DO NAVEGADOR: quando o TEO avisa algo no MEIO do turno (a linha amarela de
  "Compactando a conversa", "voce ja usou 20 de 120 ferramentas" etc.), o resto da
  resposta continuava sendo colado no cartao que ja estava ACIMA do aviso: o aviso
  ficava sozinho embaixo, com um vazio grande depois dele. Agora a linha do sistema
  fecha o cartao aberto (`fecharCartoes()` no app.js) e o texto seguinte abre um
  cartao NOVO abaixo do aviso - a leitura segue de cima para baixo, como no
  terminal. O fim do turno usa o mesmo fechamento (a regra mora num lugar so).
- RUN_COMMAND E RUN_PYTHON num lugar so: o `run_command` herdava a pasta de onde o
  TEO foi aberto e o TEMP do sistema (no Mac, /var/folders...), entao criava
  arquivo FORA da pasta de rascunho e o `/limpar` nao alcancava. Agora o comando
  roda com `cwd` no `~/.bgh/scratch` e com TMPDIR/TEMP/TMP apontando para
  `~/.bgh/scratch/tmp`; o `run_python` recebe o mesmo ambiente. Um lugar so para
  criar e um lugar so para apagar.
- AVISO DE PASTA CHEIA: na abertura (terminal, tela fixa e navegador) o TEO mostra
  UMA linha amarela quando a pasta de rascunhos passou do tamanho combinado - o
  mesmo espirito do aviso de versao nova. O tamanho padrao e 3 GB e o proprio
  comando ajusta: `/limpar 5GB` (ou 10GB, 500MB) grava o numero e continua sendo
  `/limpar` sozinho que apaga. Nada de conversa, memoria, skills ou configuracao
  mora ali - a frase do aviso diz isso.
- Textos novos na tela nos tres idiomas (pt/en/es) e a descricao da ferramenta
  `run_command` passa a dizer que o comando roda na pasta de rascunho (caminho
  absoluto para tocar os arquivos do usuario).

Suite local: 695 verificacoes gerais + 191 da tela.

## 0.2.44

O /configurar na tela do navegador mostra as opcoes da pergunta.

- No navegador o cartao de pergunta cobre o historico: as linhas que o assistente
  escrevia antes ("Escolha onde o modelo vai rodar" e a lista 1) DeepSeek ...
  4) Outro) chegavam invisiveis e so sobrava a palavra "Opcao" - quem abria o
  /configurar nao via o que escolher. Agora o que foi dito DESDE a pergunta
  anterior viaja dentro do cartao (ate 14 linhas, sem as reguas) e a pergunta
  seguinte comeca limpa, sem repetir a lista da anterior.
- O cartao do /configurar ganhou titulo proprio ("Configuracao do TEO"); antes
  usava o titulo da licenca, que nao tem nada a ver com configurar o provedor.
- O valor padrao virou dica DENTRO do campo (o "1" da opcao, o "s" do manter) e
  campo vazio/Enter devolve o padrao, igual ao Enter do terminal. Antes o campo
  vazio voltava vazio e a pergunta seguinte perdia o padrao.
- O terminal continua igual: la as linhas ja aparecem no historico e o
  assistente e o mesmo.

Suite local: 683 verificacoes gerais + 188 da tela.

CI: testes verdes em ubuntu e windows (Python 3.11 e 3.12) e os dois executaveis
(windows-exe e macos-binary) gerados a partir do commit da tag. O job de TESTES do
macOS falha em 'ver_pagina le a ABA ABERTA' - defeito ANTERIOR a esta versao (o
mesmo job ja estava vermelho na 0.2.43). CAUSA achada e corrigida logo depois desta
versao, so no teste: o runner do macOS nao tem Chrome, o achar_navegador devolvia
("", "safari") e o teste ia pelo caminho do Safari em vez do caminho da janela do
TEO (CDP). O bloco passou a fixar o navegador; a rodada seguinte ficou com os 5
jobs verdes, macOS incluido.

## 0.2.43

Turno longo nao entrega mais documento pela metade, e compactar nao apaga o dado.

- TETO DE FERRAMENTAS: a etapa subiu de fabrica para 20 e o teto do turno para 120,
  com MIGRACAO (`tool_rounds_migrado`): quem tem 12/40 gravado no config.json sobe
  UMA vez e o ajuste a mao depois disso vale - inclusive `max_tool_rounds_teto: 0`,
  que significa SEM parede (projeto/tarefa longa segue enquanto progride, com os
  anti-loop de chamada repetida e de 5 falhas valendo).
- PROGRESSO DE VERDADE: a prorrogacao agora exige chamada DISTINTA que deu certo na
  etapa (antes bastava a ultima nao ter falhado). A nota "vou continuar por mais N"
  sai UMA vez por turno, nao a cada etapa: a tela nao vira contador.
- ENTREGA PARCIAL: ao bater o teto com a tarefa em andamento, o modelo nao recebe mais
  "responda com o que ja coletou". Ele recebe ordem de dizer o que esta feito, o que
  falta e o proximo passo, sem escrever documento final e sem preencher dado nao
  coletado; e o HARNESS escreve o cabecalho "ENTREGA PARCIAL" na frente do texto (e
  avisa em linha propria na tela), porque instrucao a modelo pequeno nao garante aviso.
- COMPACTACAO QUE GUARDA DADO: cada mensagem antiga entra no resumo com 4000
  caracteres (era 500 - cortava no meio resultado de ferramenta), o prompt do resumo
  manda preservar numeros/medidas/citacoes literalmente, e um bloco de DADOS LITERAIS
  (montado pelo codigo, sem modelo) volta junto: numero medido sobrevive a compactar.
  Resumo vazio nao apaga mais a conversa sozinho - o bloco literal fica no lugar.
- `session.pre-compact.json`: a conversa inteira e copiada ANTES de compactar, para o
  "continue" ter de onde voltar (o session.json e sobrescrito pela compactacao).
- UMA compactacao = UMA chamada de resumo: se o resumo nao baixou o suficiente, o TEO
  corta resultado de ferramenta velho em vez de resumir o resumo (eram ate 3 + 4
  passadas). Se nem isso baixa, ele segue com a conversa atual e avisa (com `/ctx` e
  `/nova` na dica) em vez de repetir resumo a cada rodada.
- RESPOSTA VAZIA no fim do turno (o modelo gastou a saida pensando, tipico logo depois
  de compactar) ganha UMA segunda tentativa automatica com pensamento "low". Antes o
  turno morria e a pessoa tinha de digitar "continue".
- System prompt (pt/en/es): regra dura de nao completar numero/medida/citacao que nao
  foi coletado; se a conversa foi resumida ou a coleta parou, dizer o que faltou.
- A instrucao de fechamento do turno (teto/etapa) nao fica mais no historico: ela e
  usada na hora e sai, em vez de puxar o turno seguinte para "encerrar o assunto".
- AVISO AO MODELO em 80% do teto (`tool_warning_ratio`, padrao do Hermes
  `budget_warning_ratio`): entra UMA vez no ultimo resultado de ferramenta "anote o
  progresso e continue; nao pare so por causa deste aviso". O modelo deixa de ser
  surpreendido pelo teto. 0 ou 1 desliga.
- O system prompt passa a dizer que a conversa de ANTES da compactacao esta em
  `~/.bgh/session.pre-compact.json`: se faltar um dado, o modelo PROCURA ali com
  search_files antes de dizer que faltou (mesma ideia do "look it up, do not guess"
  do compressor do Hermes).
- `/teto` na tela: mostra o limite de passos do pedido, `/teto 60` muda, `/teto 0` tira o
  limite (aceita "sem", "ilimitado", "off"). Fica salvo no config e vale no proximo pedido.
  Se o numero for menor que a etapa interna, a etapa desce junto (nao existe numero que
  "nao vale na pratica"). Apelidos: `/cap` e `/tope`.
- Texto de tela do limite reescrito para quem usa o TEO (crianca e pessoa idosa): "passos"
  em vez de "ferramentas", "AINDA NAO ESTA PRONTO" em vez de "ENTREGA PARCIAL", e o convite
  e "escreva continuar". As instrucoes ao MODELO (que nao aparecem na tela) continuam
  tecnicas de proposito.
- README nos tres idiomas explica o limite de passos em linguagem simples e ganhou a linha
  do `/teto` na tabela de comandos.

Suite local: 683 verificacoes gerais + 181 da tela.

CI: testes verdes em ubuntu e windows (Python 3.11 e 3.12) e os dois executaveis
(windows-exe e macos-binary) gerados a partir do commit da tag. O job de TESTES do
macOS falha em 'ver_pagina le a ABA ABERTA' - defeito ANTERIOR a esta versao (o mesmo
job ja estava vermelho na 0.2.42), nao bloqueia o run; fica na fila para conserto.

## 0.2.42

Tabela desenhada no terminal, mais contexto por padrao e site com login lido
com a janela aberta.

- TABELA NO TERMINAL: quando a resposta traz tabela (| nome | tamanho |), o TEO
  desenha a grade em caixa ASCII (+---+), com as colunas alinhadas, em vez de
  mostrar os "|" crus que a quebra de linha da tela partia em pedacos. A tela do
  navegador continua com a grade em HTML. Janela estreita: a coluna comprida
  encurta com "~" e, se nem assim couber, cada item sai como "campo: valor".
- CONTEXTO PADRAO DE 250000 caracteres (~71 mil tokens) em instalacao nova, com
  o teto da descoberta automatica em 260000. A compressao passa a comecar por
  volta de 212 mil caracteres em vez de 132 mil: menos compactacao no meio de
  uma tarefa longa. Config que ja tem o numero salvo nao muda.
- O teto de leitura tambem fica salvo no config: uma migracao sobe o valor
  antigo (160000) para o novo UMA vez, senao o assistente de setup derrubaria o
  orcamento de quem ja tinha ajustado com `/ctx`.
- SITE COM LOGIN lido na ABA ABERTA (Linux e Windows): a janela do navegador do
  TEO abre, a pessoa entra com a conta dela e DEIXA ABERTA - o TEO le o texto da
  aba por dentro do navegador. Nao precisa mais fechar a janela para ler; fechar
  cedo perdia o login (o navegador grava cookie em lote, com 10 a 40 segundos de
  atraso - medido).
- `ver_pagina(origem="aba")` passa a valer nos tres sistemas; no Mac continua
  sendo a aba do Safari.
- `/site` mostra a janela aberta e as abas; `/site fechar` fecha a janela do
  TEO; `/site esquecer` fecha antes de apagar o perfil.
- O TEO nao repete o login quando a leitura falha, e a descricao do `ver_tela`
  avisa: para site que o proprio TEO abriu, use `ver_pagina` (nao fotografe a
  tela inteira).
- Assistente de setup: local, custom e deepseek com 120000 de orcamento quando o
  servidor nao publica o proprio teto (nubesbr continua com o valor medido).

Suite local: 658 verificacoes gerais + 181 da tela.

CI: testes verdes em ubuntu e windows (Python 3.11 e 3.12) e os executaveis
(windows-exe e macos-binary) gerados. O job de TESTES do macOS ainda estava na
fila do runner na hora da publicacao - ele nao bloqueia o run (mesma regra da
0.2.41).

## 0.2.41

No Mac o navegador e o Safari - e o TEO agora le a pagina de verdade nele.

- `ver_pagina` no macOS usa o SAFARI (nao precisa instalar Chrome): abre a pagina
  (ou usa a que ja esta aberta) e pede `document.body.innerText` por AppleScript.
  Resultado: o texto que o JavaScript montou e o conteudo de site COM LOGIN - a
  sessao e a da propria pessoa no Safari, sem copiar cookie nem criar perfil.
- `ver_pagina(origem="aba")`: le a aba que a pessoa deixou aberta no Safari. E o
  caminho mais curto no Mac: ela entra no site no Safari e pede "le a minha aba".
- Sem a opcao "Permitir JavaScript de eventos da Apple" o texto cai para o HTML
  servido e o resultado ENSINA a ligar (Safari > Preferencias > Avancado >
  "Mostrar recursos de desenvolvimento" e menu Desenvolvedor).
- `/site` no Mac passa a explicar essa rota, em vez de mandar instalar Chrome.
- O print continua sendo o da REGIAO da janela do Safari (nao da tela inteira).

Suite local: 623 verificacoes gerais + 181 da tela. O Safari foi provado com
osascript falso (texto da aba, titulo e a permissao desligada); o Safari REAL so
se prova no Mac.

CI: os 5 jobs (ubuntu/windows em 3.11 e 3.12, macOS em 3.12) e os executaveis
windows/macos verdes.

## 0.2.40

Tela do navegador no tamanho que cabe no seu notebook - ja na abertura.

- 75% POR PADRAO: a tela do navegador ja abre reduzida a 75%, que e o tamanho
  que cabe numa janela de notebook sem o rodape sair da tela nem sumir com a
  dica. Nada a digitar. Em monitor grande quem preferir letra maior digita
  `/zoom 100` (ou 110/125).
- `/zoom 75|90|100|110|125` fixa um tamanho (fica guardado no config) e
  `/zoom auto` volta ao automatico; se a tela ja estiver aberta, o ajuste chega
  em ate 12 segundos pelo sinal de vida, sem recarregar.
- A dica do rodape ("ENTER envia...") NAO some mais em tela baixa: antes ela era
  escondida para ganhar altura (0.2.35) e o dono reclamou de perde-la. Agora ela
  encolhe e corta com "...", numa linha so.
- `/zoom` e da TELA do navegador; no terminal o tamanho da letra continua sendo
  o `/fonte` (o proprio comando avisa isso).

Suite local: 617 verificacoes gerais + 181 da tela (todas verdes). CI: os 6 jobs
(ubuntu/windows/macos, Python 3.11 e 3.12) e os executaveis windows/macos verdes.

## 0.2.39

Site com login: o TEO tem o navegador DELE, e quem entra e a pessoa.

- O `ver_pagina` passou a usar um perfil proprio do navegador do TEO
  (~/.bgh/navegador/perfil) para endereco http(s). Consequencia: site em que a
  pessoa entrou uma vez abre JA logado, e o TEO le o TEXTO da pagina - sem print,
  sem depender da tela estar na frente, funcionando tambem com modelo sem visao.
  Arquivo local (o ciclo de TDD) NAO usa esse perfil.
- Ferramenta `abrir_navegador(url)`: abre uma janela visivel do navegador do TEO
  para a PESSOA entrar na conta. O TEO nao digita senha, nao clica em "entrar" e
  nao automatiza sessao. O resultado traz os passos: entrar, FECHAR a janela e
  pedir a leitura (com a janela aberta o perfil fica em uso e a leitura recusa,
  com frase clara).
- Comando `/site`: sem argumento mostra o estado; `/site abrir <endereco>` faz o
  mesmo da ferramenta pelo teclado; `/site esquecer` APAGA o perfil inteiro
  (cookies e sessoes) - a trava de privacidade, e e comando (a pessoa digita),
  nunca ferramenta que o modelo possa chamar sozinho.
- Nada muda no resto: pesquisa, programacao, documentos, memoria, skills e as
  ferramentas de antes continuam iguais (ha teste listando todas).
- macOS: sem Chrome/Edge o Safari abre a janela, mas o login NAO fica guardado -
  o TEO avisa isso em vez de prometer o que nao entrega.

Suite local: 606 verificacoes gerais + 177 da tela (todas verdes). CI: os 6 jobs
(ubuntu/windows/macos, Python 3.11 e 3.12) e os executaveis windows/macos verdes.

## 0.2.38

O TEO pode OLHAR a tela da pessoa - com licenca.

- Ferramenta nova `ver_tela`: tira um print da tela inteira e devolve a imagem
  para o modelo com visao. Serve para o caso mais comum de site com login: a
  pessoa loga no navegador dela, deixa a pagina aberta e pede "olha a minha
  tela". O TEO nao digita senha, nao clica em "entrar" e nao automatiza sessao -
  ele so olha os pixels.
- LICENCA: e a acao mais invasiva do TEO (o print leva tudo que estiver aberto,
  inclusive o que nao tem a ver com o pedido). Antes de fotografar aparece o
  menu de sempre - desta vez / nesta conversa / sempre / nao - com a frase
  dizendo exatamente o risco. "Sempre" fica no allowlist (o /approvals mostra e
  permite remover).
- O `ver_pagina` (arquivo/URL) continua SEM licenca: o ciclo de TDD tem que ser
  silencioso. So o print da tela pergunta.
- Captura por sistema: scrot / gnome-screenshot / grim / import no Linux,
  PowerShell no Windows, screencapture no macOS. Quando a sessao nao herdou
  DISPLAY (SSH/servico), tenta :0 com ~/.Xauthority - sem isso o print falhava
  com "Can't open X display" mesmo com a pessoa na frente do micro.
- O resultado diz a resolucao, avisa que a imagem tem TODAS as janelas e lembra
  que tela bloqueada aparece so como tela de bloqueio.
- Falha de captura explica o caminho alternativo: a pessoa tira o print e anexa
  no clipe. Prints em ~/.bgh/telas, apagados em 2h.

## 0.2.37

O TEO abre a pagina num navegador de verdade e OLHA o que apareceu.

- Ferramenta nova `ver_pagina`: recebe o caminho de um .html local ou um endereco
  http(s), abre no Chrome/Chromium/Edge/Brave em modo headless e devolve:
  o texto que so existe DEPOIS do JavaScript rodar, os erros do console (com a
  linha) e um print da tela.
- O print entra no turno como IMAGEM para o modelo (resultado de ferramenta nao
  carrega imagem): e o mesmo caminho da foto anexada, com aviso quando o modelo
  nao tem visao. Serve para o TEO conferir o que ele mesmo construiu e para ler
  pagina que monta o conteudo por JavaScript - sem o modelo improvisar scraping.
- Sem visao tambem vale: DOM em texto + erros de console provam o que a pagina
  mostra ("o botao existe", "deu ReferenceError na linha 13", "a pagina ficou
  vazia").
- Windows usa o Edge que ja existe; Linux usa o Chrome/Chromium do PATH. No macOS
  sem Chrome/Edge o TEO usa o SAFARI (janela visivel + print da regiao da janela)
  e diz no resultado o que ele NAO consegue ler (console e JS de pagina remota).
- Print vai para ~/.bgh/paginas, apagado 24h depois; navegador tem teto de 60s e
  e morto com os filhos (nada de processo orfao no cliente).

## 0.2.36

Tabela de verdade na tela e cartilha .html clicavel (achados testando a 0.2.35).

- TABELA NA RESPOSTA: quando o modelo manda linhas com "|", a tela do navegador
  desenhava os pipes crus. Agora a resposta e remontada em blocos - texto
  (com caminho que existe virando link) e tabela com cabecalho, bordas e rolagem
  propria quando e larga. Aceita o separador torto que o modelo as vezes manda
  ("||||" no lugar de |---|---|).
- O pedido ao modelo passou a PERMITIR tabela simples (so ela; ** negrito, ## e
  tracos continuam proibidos) e a dizer que a tela desenha a grade.
- CARTILHA .html VIRA LINK: o arquivo .html que o TEO cria era recusado pelo
  servidor para nao rodar na mesma origem da tela. Agora abre - e continua sem
  poder nada: todo documento sai com `Content-Security-Policy: sandbox` (origem
  opaca, sem script, sem cookie). .js e .svg seguem fora da lista.
- Link e tabela agora saem da MESMA passada: antes o link reescrevia o texto do
  cartao e teria apagado a tabela.

## 0.2.35

Tres ajustes que o dono achou testando a 0.2.34.

- IMAGEM EM CONVERSA LONGA: a foto era enviada, mas com 150+ mensagens o
  servidor local descartava a imagem e o modelo respondia "nao chegou nenhuma
  imagem" (o `session.json` guardava o marcador, provando que a foto saiu daqui).
  Agora, antes de mandar foto, o TEO compacta a conversa se ela passou de 55% do
  orcamento - a imagem cabe e o modelo enxerga. Se mesmo assim o modelo disser
  que nao viu, aparece em amarelo: a imagem foi enviada, o servidor descartou,
  tente /nova.
- Foto recusada por tamanho agora aparece em amarelo na hora (era aviso discreto)
  e o teto subiu de 5 MB para 12 MB (screenshot 4K e foto de celular).
- Anexo que sumiu (outra janela, sessao reiniciada) NAO chama mais o modelo so
  com o texto: o TEO avisa e pede para mandar de novo, em vez de deixar o modelo
  responder "nao recebi nada".
- RODAPE MAIS BAIXO: a dica ("ENTER envia...") saiu da linha propria e divide a
  linha do clipe; em tela baixa (ate 640 px de altura) ela some, o campo e o
  botao encolhem e a conversa ganha altura.
- MENU DE CONFIGURACOES: com "5. Voltar" na lista, a pergunta dizia "Enter = 4".
  Agora o numero do Voltar e calculado da propria lista e o prompt usa o mesmo
  numero (nao desencontra se entrar uma opcao nova).

## 0.2.34

O TEO agora recebe arquivo pela tela, e o link de documento funciona no Windows.

- CLIPE DE ANEXO na tela do navegador: botao de clipe embaixo da caixa de
  digitar (e CTRL+V de captura de tela, e arrastar o arquivo para a janela).
  Entram foto (png/jpg/webp/gif/bmp), PDF, Word, Excel, PowerPoint e texto
  (txt/md/csv/tsv/json/log/codigo). Imagem vai para a visao do modelo; os
  outros viram texto colado na mensagem. Limite de 15 MB por arquivo e 5
  arquivos por turno - a tela avisa antes e o servidor confere de novo.
- O arquivo sobe para ~/.bgh/anexos e e apagado no fim da sessao (e o que
  sobrou de sessao antiga some 24h depois). Tipo fora da lista nao entra: a
  lista e fechada, igual a dos documentos que a tela abre.
- PDF precisa de pypdf (novo no requirements; o /atualizar instala). Sem ele o
  TEO avisa com frase clara e segue. Word/Excel/PowerPoint sao lidos com a
  biblioteca padrao do Python, sem dependencia nova.
- O '@' do terminal passou a usar o MESMO leitor: PDF, Word e Excel agora
  entram no chat de texto tambem (antes virava lixo de bytes).
- LINK DE DOCUMENTO NO WINDOWS: o caminho C:\Users\... na resposta nao virava
  link (o reconhecedor so entendia caminho /unix). Agora aceita /home, ~/,
  C:\ e \\servidor.
- Ajuda da tela: a linha do anexo agora fala do clipe (era "@arquivo", que so
  existe no terminal).

## 0.2.33

O TEO nao toma mais a tela inteira ao abrir.

- A janela deixou de abrir maximizada por padrao (reclamacao de cliente: quem usa
  o TEO ao lado de outro programa perdia a tela toda). Agora abre do tamanho que
  o terminal abriu.
- Quem gosta da janela cheia: menu de Configuracoes (`bgh` -> 3) -> opcao
  "Janela maximizada" (4), que fica gravada; ou `bgh chat --maximizar`, que vale
  so naquela execucao.
- Em janela estreita a barra de baixo ja se protege sozinha: o medidor de
  contexto sai primeiro e o aviso "rodando / CTRL+C para parar" e as teclas ficam
  inteiros (regra antiga, coberta pela suite).
- Windows: o empurrao do cursor para a ultima linha continua, entao quem liga a
  janela cheia tambem fica posicionado certo.

## 0.2.32

A tela do terminal se posiciona no fim da janela no Windows - e o espaco do
palco volta a abrir e fechar, sem linha vazia sobrando.

- Windows 10: na primeira abertura a tela fixa desenhava o bloco "voce> + barra"
  no MEIO da janela (o console nao puxa o conteudo para o fim como o xterm,
  principalmente quando a janela acabou de ser maximizada). Agora, depois do
  banner, o TEO desce o cursor ate a ULTIMA linha da janela antes da primeira
  pintura. Nada muda quando o cursor ja esta no fim.
- A maximizacao espera a janela assumir o tamanho novo (janela ja maximizada
  segue na hora): desenhar antes disso deixava o layout calculado para a janela
  antiga.
- Volta o comportamento pedido: a area do palco ABRE acima da linha de digitar
  so enquanto o TEO trabalha. Na 0.2.31 ela ficava reservada (5 linhas vazias
  entre a regua e o "voce>"), o que o dono reprovou na tela real.
- Linux e macOS seguem exatamente como estavam (la o terminal ja puxa o conteudo
  para cima quando a barra precisa de espaco).

## 0.2.31

A barra de baixo da tela do terminal nao sai mais do lugar - e o documento
citado na resposta abre com um clique.

- A area do palco (a trilha do pedido, com "rodando... 0s | PARA PARAR: CTRL+C")
  passou a ter altura CONSTANTE. Antes ela aparecia e sumia a cada resposta;
  quando sumia, o bloco fixo de baixo encolhia 5 linhas. No Windows isso jogava
  a barra de status para fora da tela (relato do teste em Windows: "a parte de
  baixo sumia"). Agora, entre um turno e outro, a area fica reservada e vazia: a
  linha de digitar e a barra de status ficam sempre no mesmo lugar.
- A altura da linha de digitar desconta essa area reservada, entao mensagem
  comprida continua quebrando em varias linhas sem empurrar a barra para fora.

## 0.2.30

Os comandos passaram a valer nos tres idiomas de verdade - e o aviso de "TEO
trabalhando" nao corta mais a ultima linha da sua mensagem.

- Em portugues a conversa nova e `/nova` (antes `/nov`). Quem ja tem o costume
  digitar `/nov` continua funcionando: virou apelido, como ja era `/nova`.
  Ingles e espanhol seguem `/new` e `/nuevo`.
- `/screen` e `/pantalla` agora abrem a tela do navegador. Antes so `/tela` (e os
  antigos `/app`, `/navegador`, `/webapp`) funcionavam: a ajuda em ingles e em
  espanhol escrevia `/screen` e `/pantalla`, a pessoa digitava e recebia
  "comando desconhecido". A lista de apelidos passou a sair do catalogo de
  idiomas (`i18n.ALIASES["screen"]`), entao nao tem mais uma segunda lista
  escrita a mao para ficar para tras.
- Com a tela do navegador aberta, digitar `/tela` (ou `/screen`) responde que
  voce ja esta nela e que o botao Terminal, no topo, volta para o terminal - em
  vez de "comando desconhecido".
- A conversa nao perde mais o fim quando a faixa de "O TEO esta trabalhando"
  aparece. A faixa aumenta a altura do rodape e a conversa encolhe alguns
  pixels: sem devolver a rolagem, a ultima linha da mensagem da pessoa ficava
  cortada no meio pela borda de baixo (acontecia com a mensagem recem-enviada,
  inclusive quando ela tinha lista de marcadores). Agora, quem esta lendo o fim
  da conversa continua no fim; quem esta relendo o comeco nao e puxado.
- A rolagem para o fim virou um salto instantaneo: com animacao suave, o reflow
  seguinte (a faixa entrando, a caixa de escrever crescendo) cortava a animacao
  no meio e deixava a linha cortada do mesmo jeito.
- Mesmo cuidado quando a caixa de escrever cresce (mensagem de varias linhas):
  ela tambem come altura da conversa.
- Documento citado na resposta virou LINK: quando o TEO cria um arquivo e escreve
  o caminho (PDF, DOCX, XLSX, CSV, imagem, TXT...), o caminho aparece sublinhado
  na tela do navegador e um clique abre o documento em OUTRA janela - a conversa
  fica onde esta. O endereco que serve o arquivo (`/api/arquivo`) exige a sessao
  da tela, so aceita os tipos de documento de uma lista fechada e so arquivos
  dentro das pastas da pessoa (home, pasta do TEO e temporaria). HTML, SVG e JS
  NAO sao servidos de proposito: rodariam na mesma origem do TEO, com acesso ao
  cookie da sessao. Acima de 200 MB a tela manda abrir pela pasta.
- Caminho com ESPACO no nome - o caso comum numa maquina de verdade - tambem vira
  link: `/home/ana/Meus Documentos/Relatorio Final.pdf`. Antes de oferecer o
  clique, a tela pergunta ao servidor se aquele arquivo existe ali (204/404), entao
  nao aparece link quebrado: o que o TEO escreveu mas nao existe fica texto normal.
  Para crianca e idoso, link que nao abre e pior que nenhum link.

## 0.2.29

Da para ver, de longe, que o TEO esta trabalhando - e a barra "/" virou a
porta de entrada dos comandos na tela do navegador.

- Aviso de "trabalhando" bem mais visivel na tela do navegador: acima do campo
  de escrever aparece uma faixa com rodinha girando, a frase "O TEO esta
  trabalhando", um contador de segundos (vira "1:12" depois do primeiro minuto)
  e uma barra correndo. O campo de escrever fica com a borda da cor do TEO e o
  botao fica vermelho escrito "Parar". A frase pequena do rodape continua, mas
  agora so lembra que o recado escrito durante o turno chega no meio do
  caminho (antes ela repetia "o TEO esta trabalhando" duas vezes na tela).
- Digitar so "/" no campo de mensagem abre a lista de opcoes do TEO, igual ao
  "/" do terminal (que la abre a pasta). Apertar ENTER com a barra sozinha ja
  abre a lista; nada e enviado ao modelo.
- Na lista de opcoes, os comandos que apareciam sem a barra ("ditar, voz, fonte,
  palco") agora aparecem como "/ditar, /voz, /fonte, /palco".
- Voz: a instalacao padrao continua nascendo com a voz DESLIGADA (o padrao mora
  em `bgh/config.py`). Quem ligou a voz no /voz mantem a escolha gravada no
  config.json - inclusive depois de atualizar.
- Suite local: 511 testes do nucleo + 109 da tela do navegador verdes.

## 0.2.28

Fechar com CTRL+C nao mostra mais traceback - e a tela do navegador passou a ser
testada nos tres sistemas.

- Bug real no macOS: apertar CTRL+C mais de uma vez durante o fechamento
  interrompia o proprio encerramento e o TEO terminava com um traceback na tela.
  Motivo: `except Exception` NAO pega KeyboardInterrupt (ele herda de
  BaseException). Agora todo ponto de espera do encerramento e a prova de CTRL+C,
  inclusive o shutdown do servidor e a espera final.
- Teste de regressao que simula exatamente o caso (espera interrompida no meio do
  encerramento).
- A suite da tela do navegador entrou no CI: ubuntu, windows e macOS, cada um com
  Python 3.11 e 3.12 (seis combinacoes). No macOS ela pegou outro defeito: o
  http.client guardava parte do corpo do SSE e o teste lia zero eventos - a
  leitura passou a ser por socket cru.
- Release com binarios dos tres sistemas: motor (Linux), motor.exe (Windows) e
  motor-macos.
- Suite local: 511 testes do nucleo + 96 da tela do navegador verdes nesta
  maquina.

## 0.2.27

Ajuda da tela completa e memoria da conversa sempre visivel.

- A ajuda do navegador agora cobre tudo o que existe ali, em secoes: "do dia a
  dia", "ajustes", "quando precisar", "tela" e "so no terminal". Entraram
  /provedor, /configurar, /ctx, /pensamento, /skills, /doctor e /atualizar.
- "So no terminal" e uma linha honesta: ditar, voz, fonte e palco nao funcionam
  no navegador - o manual completo continua no /ajuda do terminal.
- O painel lateral nao rola mais inteiro: so a lista "o que o TEO esta fazendo"
  tem rolagem propria, e o medidor de memoria da conversa fica fixo no pe do
  painel, visivel o tempo todo (mesmo com 20 ferramentas na lista).
- Tela estreita (celular): os tres botoes do topo ficavam por cima do titulo TEO;
  agora descem para uma linha propria, com um terco da largura cada.
- Suite local: 511 testes do nucleo + 94 da tela do navegador verdes nesta
  maquina; o CI (ubuntu, windows, macos) roda no push, junto do build.

## 0.2.26

Uma tela para quem nao vive no terminal: o TEO no navegador.

- `bgh app` (ou a opcao 1 do menu) abre a mesma conversa numa tela do navegador:
  letra grande, botao Enviar, rascunho do modelo recolhido, painel do que o TEO
  esta fazendo e medidor de contexto. Nada para instalar e nada de internet.
- O nucleo NAO mudou: a tela nova e uma tampa que implementa os mesmos metodos
  que a tela do terminal (chat_core.py, agent.py, tools/ e approvals.py sem uma
  linha alterada). Ha teste que compara as assinaturas metodo a metodo.
- Licenca no navegador: os quatro caminhos viram botoes grandes e o foco nasce em
  "Nao". Se ninguem responder (aba fechada, computador suspenso) o TEO NAO faz.
- Menu de entrada nos tres sistemas: 1 navegador, 2 terminal, 3 configuracoes,
  4 sair (Enter = 1). Sem terminal interativo o menu nao aparece: vai direto ao
  terminal, para nao travar automacao. `bgh chat` e `bgh app` pulam o menu.
- Configuracoes no menu: abrir para a rede (aviso de tres linhas + SIM digitado),
  idioma e modelo - gravados no config.json. `--local` e `--rede` forcam so
  aquela execucao.
- Trocar de tela sem sair: `/tela` (`/app`, `/navegador`) no terminal e o botao
  Terminal no navegador. O comando e interceptado na tela, nao no nucleo.
- Ajuda propria da tela: 12 linhas com o que existe no navegador, sem falar de
  Ctrl+J, Alt+Enter ou "voce>". O /ajuda do terminal continua completo.
- Seguranca: escuta so em 127.0.0.1, token sorteado por execucao, cookie HttpOnly
  + SameSite, Host e Origin conferidos (DNS rebinding e CSRF) e CSP fechada. Para
  fora de casa, tunel SSH ou Tailscale - nao port forwarding.
- Suite local: 511 testes do nucleo + 92 da tela do navegador verdes nesta
  maquina; o CI (ubuntu, windows, macos) roda no push, junto do build.

## 0.2.25

Janela maximizada nos TRES sistemas - e uma tela que nunca fica muda.

- Windows: ja funcionava pela API do console (continua igual).
- macOS: o Terminal.app e o iTerm2 ignoram a sequencia de maximizar do xterm
  (`ESC[9;0t`), por isso a janela abria no tamanho padrao. Agora o TEO pede ao
  proprio app, por AppleScript. Na primeira vez o macOS mostra o pedido de
  permissao de Automacao (uma vez so).
- Linux: a sequencia `ESC[9;0t` continua para xterm/kitty e, em X11, o TEO
  maximiza pelo titulo da janela com `wmctrl`. No Wayland nao existe caminho de
  dentro do programa (a janela abre no tamanho que o terminal/atalho definiu) -
  limitacao do sistema, nao do TEO.
- Tela fixa que falha nao deixa mais a janela muda: se a tela nao conseguir abrir
  num console exotico, o TEO avisa em uma linha e segue no modo simples
  (rolagem), que faz a mesma coisa.
- O `/doctor` ganhou um bloco de TELA que roda nos tres sistemas: tamanho da
  janela, se a tela fixa esta ligada, se a pasta temporaria e gravavel (o
  executavel precisa dela para descompactar) e, no Windows, se esta rodando como
  administrador. E o que permite descobrir por que "a tela nao roda" na maquina
  do cliente.
- Suite local: 511 testes verdes nesta maquina; o CI (ubuntu, windows, macos)
  roda no push, junto do build.

## 0.2.24

Uma tela de apresentacao: `/sobre`.

- `/sobre` (`/about`, `/acerca`) mostra quem fez o TEO, de onde veio a ideia e por
  que esse nome - "Este harness foi criado por Claudinei Villada, inspirado no
  agente Hermes e construido para rodar com modelos locais. Recebeu o nome de TEO
  em homenagem ao gato dele." - com os agradecimentos a familia e aos amigos, a
  versao em uso e o endereco do codigo.
- Nas tres linguas, como o resto da tela, e fechado pela regua `=` (a mesma da
  ajuda), entao fica facil de achar rolando para tras.
- Suite local: 500 testes verdes nesta maquina; o CI (ubuntu, windows, macos)
  roda no push, junto do build.

## 0.2.23

Uma TECLA para falar em vez de digitar - o `/ditar` continua existindo.

- F2, na tela fixa, faz exatamente o que o `/ditar` faz: ouve o microfone,
  transcreve no idioma da tela e poe o texto na linha para conferir antes do
  ENTER. Com a linha VAZIA, a barra de ESPACO faz o mesmo - e a tecla mais facil
  de achar no teclado para quem nao enxerga a tela.
- Dois bips do terminal marcam o comeco e o fim da escuta (nao depende de audio
  do sistema). O TEO nunca fala por cima do microfone: a voz e calada antes de
  comecar a ouvir.
- A barra de baixo mostra "ouvindo Ns" durante a escuta. ESC (ou CTRL+C) corta na
  hora e a resposta e "Parei de ouvir" - e nao "nao entendi nada", que era o que
  aparecia antes.
- Segurar a tecla para falar NAO existe em terminal (nao ha evento de soltar
  tecla, so repeticao): por isso a parada e automatica, quando a pessoa cala.
- A ajuda ganhou a secao "Falar em vez de digitar" e ela aparece LOGO ACIMA de
  "Comandos:" (a tecla tem que estar a vista antes da lista grande). Ao ligar a
  voz (`/voz`), o TEO avisa em voz alta que a tecla existe.
- Suite local: 492 testes verdes nesta maquina; o CI (ubuntu, windows, macos)
  roda no push, junto do build.

## 0.2.22

Agora da para ESCREVER FALANDO: `/ditar`, nos tres idiomas, sem internet.

- `/ditar` (`/dictate`, `/dictar`): a pessoa fala e o TEO escreve. O texto entra
  na linha de digitar para conferir (e corrigir) antes do ENTER - nada e enviado
  so porque foi falado.
- Reconhecimento LOCAL (vosk/Kaldi, roda na CPU): o som NAO sai do computador e
  nao precisa de chave nem de conta. Importa quando o publico e crianca e idoso.
- Os tres idiomas da tela, de fabrica: portugues, ingles e espanhol. O ditado
  SEGUE o `/lingua`: trocou a lingua da tela, o reconhecedor troca junto, sem
  reiniciar (e os avisos tambem mudam de idioma).
- O modelo de cada idioma (~40-55 MB) e baixado UMA vez, na primeira vez que a
  pessoa dita naquele idioma, com aviso de tamanho e permissao; depois funciona
  offline. Fica em `~/.bgh/models/vosk/` e NAO e apagado pelo `/limpar` (o
  `/limpar` mexe so na pasta de rascunhos).
- Vem na instalacao: `vosk` e `sounddevice` entram no `requirements.txt` (o
  instalador ja roda `pip install -r`), e o `/atualizar` passou a conferir o
  `requirements.txt` depois de trocar o wheel - sem isso, quem ja tinha instalado
  nunca receberia a dependencia nova. Os binarios (`motor.exe`, `motor-macos`)
  levam o vosk e a PortAudio dentro.
- Se o pacote nao estiver instalado, o `/ditar` avisa em vez de falhar calado; se
  o microfone estiver ocupado ou negado, avisa e a conversa continua.
- O log tecnico do reconhecedor (Kaldi/Vosk) nao vaza mais para a tela: ele some
  do terminal (era texto de depuracao no meio da conversa).
- CTRL+C ou ESC durante a escuta corta a gravacao na hora, em vez de esperar o
  fim da fala ou o teto de 25 segundos.
- Correcao de usabilidade: quem cala a leitura e o **ESC**, nao o CTRL+C. Na
  tela fixa o CTRL+C com a linha vazia FECHA o TEO, entao a ajuda que mandava usar
  CTRL+C para calar a voz mandava a pessoa fechar o programa sem querer. O ESC
  cala a voz e, quando o que estava tocando era a voz, nao apaga o que ja foi
  digitado na linha; o CTRL+C continua com o papel dele (parar o modelo / sair).
- Suite local: 483 testes verdes nesta maquina; o CI (ubuntu, windows, macos)
  roda no push, junto do build.

## 0.2.21

Tres comandos novos: limpar os rascunhos, trocar a cor de fundo e aumentar a letra.

- `/limpar` (`/clean`, `/limpiar`): apaga os arquivos que o TEO cria na pasta
  `scratch` - os scripts da ferramenta `run_python` e os textos que a voz grava -
  e diz quantos arquivos e quanto espaco foram liberados. Pergunta antes num menu
  (1 apagar / 2 deixar), nunca apaga por conta propria e NAO toca em conversa,
  memoria, skills nem configuracao, que ficam um nivel acima em `~/.bgh`.
- `/fundo` (`/background`, `/fondo`): cor de fundo da tela - branco, amarelo,
  verde, azul, vermelho, preto e "padrao" (a cor do seu terminal). A letra muda
  sozinha para continuar legivel: fundo claro usa letra escura e fundo escuro usa
  letra clara, inclusive nas cores de aviso/erro e no rodape. O contraste de cada
  par e MEDIDO pela suite (regra WCAG AA), nao escolhido no olho.
- A cor e aplicada pelo padrao do proprio terminal (OSC 11 para o fundo, OSC 10
  para a letra): pinta a janela inteira, inclusive o que ja rolou. A tela do TEO
  tambem se pinta, entao terminal que nao aceita a sequencia continua legivel.
  Ao sair, o TEO devolve a cor do terminal - ele nao sequestra a janela.
- `/fonte` (`/font`, `/fuente`): tamanho da letra em quatro passos (normal,
  grande, maior, enorme). No Windows o console tem API e a letra muda na hora e
  fica guardada para as proximas aberturas. No Linux/macOS a letra pertence ao
  terminal: o TEO reabre uma janela nova com zoom (`gnome-terminal --zoom`,
  `xterm -fs`, `kitty`, `alacritty`, `xfce4-terminal`) e avisa que a conversa
  continua la; quando nao reconhece o terminal, ensina as teclas (CTRL e +).
- A ajuda (`/ajuda`) ganhou os tres comandos nos tres idiomas.
- Suite local: 457 testes verdes nesta maquina; o CI (ubuntu, windows, macos)
  roda no push, junto do build.

## 0.2.20

A linha de digitar nao some mais pela direita, o ENTER se chama "enviar" e o TEO
passou a LER as respostas em voz alta (`/voz`) - pensando em quem enxerga pouco.

- Frase longa no `voce>`: quando o texto chegava no canto direito da tela, a
  linha era empurrada para a esquerda e o comeco da frase desaparecia (a janela
  de digitar rolava na horizontal em vez de quebrar). Agora o texto desce para a
  linha de baixo, alinhado embaixo do `voce>`, e a janela cresce ate 8 linhas -
  sem nunca empurrar a barra de baixo para fora da tela.
- A correcao tem duas partes que so funcionam juntas: a janela de digitar passa
  a QUEBRAR a linha (`wrap_lines=True`) e a altura dela passa a contar linhas de
  TELA (uma frase de 103 colunas ocupa 4 linhas numa janela de 34), nao o numero
  de ENTERs que a pessoa deu.
- Barra de baixo: `ENTER = falar` virou `ENTER = enviar` (em ingles `ENTER =
  send`, em espanhol `ENTER = enviar`) - a tecla manda a mensagem.
- Ctrl+J e a barra invertida no fim da linha continuam quebrando linha como
  antes; as setas cima/baixo continuam chamando o que ja foi digitado.
- Acessibilidade: `/voz` liga e desliga a leitura em voz alta das respostas,
  usando a voz do PROPRIO sistema - nada de instalar nada. Linux: `spd-say`
  (speech-dispatcher) e, se ele nao responder, `espeak-ng`; Windows:
  PowerShell + `System.Speech` (funciona offline; voz pt-BR se o pacote de
  idioma estiver na maquina); macOS: `say` com a voz pt_BR instalada.
- A voz le so a RESPOSTA final: pensamento (cinza), trilha das ferramentas,
  avisos e mensagens de erro continuam calados - quem ouve quer a resposta, nao
  o rascunho. Antes de falar, o texto perde cerca de codigo, markdown, cores e
  linhas de separador, e resposta gigante e resumida em voz alta (o resto fica
  na tela).
- ESC cala a voz na hora (mesma tecla que para o modelo); mandar uma
  pergunta nova tambem cala a leitura anterior; sair do TEO cala. No Linux quem
  fala e o speech-dispatcher, entao o corte usa o comando de cancelar dele
  (`spd-say -C`) - matar o cliente nao calaria nada.
- O estado da voz fica gravado no `config.json`, comeca DESLIGADA (quem nao
  precisa nao ouve nada) e, se a maquina nao tiver voz do sistema, o `/voz`
  avisa em vez de fingir que ligou.
- Suite local: 405 testes verdes nesta maquina; o CI (ubuntu, windows, macos)
  roda no push, junto do build.

## 0.2.18

O aviso amarelo do "continue" acaba tambem para quem instalou antes.

- Limite de saida das instalacoes antigas: desde que o padrao subiu para 8192,
  so quem instalava do zero recebia o valor novo - o `config.json` do cliente
  antigo tinha 2048 gravado pelo assistente da epoca, e o valor gravado manda
  sobre o padrao. Resultado: resposta longa cortada no meio com o aviso
  "diga 'continue'" para sempre, ate reinstalar.
- Agora, na primeira execucao do TEO 0.2.18, o valor antigo (2048 ou 3072)
  sobe sozinho para o padrao atual e o arquivo ganha um carimbo
  (`max_tokens_migrado`). Uma vez so: ajuste manual depois da migracao no
  `config.json`, para baixo ou para cima, continua sendo respeitado.
- Quem ja tinha subido o teto a mao no `config.json` antes da migracao
  conserva o valor escolhido e so ganha o carimbo. Instalacao do zero ja
  vinha em 8192 e nao muda nada.
- CI: 377 testes verdes (ubuntu, windows e macos; Python 3.11 e 3.12).

## 0.2.17

O atalho do Mac agora sai com o gato do TEO - e o README fala as tres linguas.

- macOS: o atalho da Area de trabalho saia como um pergaminho branco (icone
  generico de applet) quando o sistema nao aceitava o icone copiado por cima.
  Agora o `TEO.app` e montado arquivo por arquivo, com o icone no nome que o
  proprio app aponta (`teo.icns`), e o instalador avisa na tela quando o icone
  NAO entrou (em vez de dizer que deu tudo certo).
- Quem ja instalou nao precisa reinstalar: `scripts/consertar_icone_mac.sh`
  conserta o atalho em dez segundos e mostra, antes de mexer, se o `TEO.app`
  existe e se o `TEO.command` (o pergaminho) esta na Area de trabalho.
- README em tres idiomas: `README.md` (portugues), `README.en.md` e
  `README.es.md`, com o seletor de idioma no topo dos tres. A suite confere que
  os tres continuam com a mesma estrutura (titulos, tabelas e exemplos).
- CI: 369 testes verdes (ubuntu, windows e macos; Python 3.11 e 3.12).

## 0.2.16

O TEO agora fala portugues, ingles e espanhol - e o atalho do desktop ganhou o gato.

- Idioma da tela: portugues (de fabrica), ingles e espanhol. O instalador pergunta
  o idioma antes de tudo e o assistente ja abre nele. A qualquer momento dentro do
  TEO o comando `/lingua` (ou `/language`, `/idioma`) troca o idioma na hora:
  banner, lista de ajuda, menus numericos, licenca, avisos e a barra de baixo -
  sem fechar e abrir o programa.
- Os comandos aceitam os tres idiomas em qualquer idioma de tela: `/ajuda`/`/help`/
  `/ayuda`, `/nov`/`/new`/`/nuevo`, `/modelo`/`/model`/`/modelo`, `/pensamento`/
  `/thinking`/`/pensamiento`, `/palco`/`/stage`/`/escenario`, `/configurar`/`/setup`,
  `/atualizar`/`/update`/`/actualizar`, `/skills`/`/habilidades`,
  `/sair`/`/exit`/`/salir`, `/lingua`/`/language`/`/idioma`. Quem ja decorou os
  comandos em portugues nao perde nada.
- O modelo tambem passa a responder no idioma escolhido (o pedido dele e as
  descricoes das ferramentas vao traduzidas); se a pessoa escrever em outro
  idioma, ele responde no idioma da mensagem.
- Aviso de versao nova na abertura: ao abrir o TEO ele confere (uma vez, em
  segundo plano, sem segurar a tela) se ha versao nova e avisa em uma linha
  "existe versao nova do TEO (vX.Y.Z). Para atualizar, digite /atualizar". Se nao
  houver internet, avisa que nao deu para conferir e que o TEO funciona
  normalmente; se o GitHub responder um codigo (limite/fora do ar), a frase cita
  o codigo em vez de culpar a conexao do usuario. Ja atualizado = silencio total.
- Icone do gato no atalho do desktop: Linux (atalho .desktop com Icon=), Windows
  (atalho com o .ico e o proprio motor.exe com icone) e macOS (app TEO com o gato
  no Finder, mantendo o atalho de terminal como reserva). O icone vem DENTRO do
  pacote instalado - nada extra para baixar - e o `scripts/make_icons.py` gera os
  tres formatos sem dependencias.
- Detalhe tecnico: catalogo unico em `bgh/i18n.py` (cada frase guarda as tres
  versoes na mesma entrada, e a suite confere isso), `cfg["lang"]` no config.json,
  `bgh/assets/` no wheel e nos binarios (PyInstaller `--add-data`/`--icon`).

## 0.2.15

O TEO reconhece sozinho quando a pessoa esta falando de uma imagem.

- Caso real (Mac): o usuario escreveu o caminho completo de uma captura de tela na
  mensagem ("nesse arquivo /Users/.../Captura de Tela ....png pode analisar?") e o
  TEO tentou ler como texto - chegou a instalar Pillow. So mandava a foto para o
  modelo quando o arquivo era anexado com `@`.
- Agora, caminho de imagem escrito na propria mensagem e reconhecido (inclusive com
  espaco no nome, como "Captura de Tela 2026-06-14 as 11.24.21.png") e a foto vai
  para o modelo ver; a tela avisa "vi uma imagem na sua mensagem".
- Memoria por modelo: se o provedor recusar a imagem, o TEO guarda que aquele
  modelo nao le imagem e, na proxima vez, avisa ANTES em vez de mandar de novo -
  decisao tomada antes, como deve ser. Trocar de modelo limpa essa memoria.
- Quando nao da para ver a imagem, a mensagem oferece o caminho alternativo (ler
  por OCR, com instalacao de biblioteca) em vez de so recusar.
- Menu de pasta pagina de verdade: pasta com muita coisa mostra 18 itens por vez e
  a opcao "mais itens (mais N)" mostra o resto (antes ela aparecia mas CANCELAVA a
  escolha - quem digitava o numero dela voltava para a conversa sem entender). Em
  qualquer pagina existe "voltar ao inicio da lista".

## 0.2.14


Duas coisas que faziam falta no dia a dia: o TEO le imagem de verdade e nao deixa lixo na pasta do usuario.

- Ler imagem (visao): `@foto.png` (ou escolher a foto no menu do `@`) manda a imagem
  para o modelo em vez de tentar adivinhar o conteudo. Antes ele instalava biblioteca
  e fazia OCR caseiro. Aceita png, jpg, jpeg, webp, gif e bmp ate 5 MB; foto maior
  recebe uma frase clara pedindo para diminuir.
- Modelo sem visao: se o provedor recusar a imagem, o TEO avisa em uma linha
  ("o modelo deste provedor nao le imagem; vou seguir sem a foto") e responde com o
  texto - nunca deixa a pessoa sem resposta nem mostra erro tecnico.
- A foto nao vai para o `session.json` (fica um marcador "[imagem anexada]") nem
  entra na conta do medidor de contexto: base64 no arquivo deixaria a sessao com
  megabytes e o medidor mentiria.
- Pasta do usuario limpa: secao nova no prompt separando RASCUNHO de ENTREGA -
  codigo de teste e arquivo de apoio vao para o `run_python`, que roda na pasta de
  rascunho do TEO; `write_file`/`make_document` ficam so para o arquivo final.
- Ferramenta nova `limpar_apoio(pasta, manter)`: apaga SOMENTE os arquivos que o
  proprio TEO criou nesta conversa (ele passa a registrar cada `write_file`),
  preservando o entregavel. Nunca toca em arquivo que ja era do usuario - para
  esses continua valendo a licenca.

## 0.2.13


O instalador nao trava mais em cima de uma instalacao anterior quebrada.

- Caso real (maquina do cliente): a reinstalacao parava com "Cannot uninstall
  bgh-motor None / uninstall-no-record-file" - o pacote antigo estava sem o arquivo
  RECORD, entao o pip nao conseguia desinstalar e o `--force-reinstall` falhava,
  deixando a pessoa sem o TEO.
- Os dois instaladores (Windows e Linux/macOS) passam a instalar com
  `--ignore-installed`: o pip sobrescreve os arquivos em vez de tentar desinstalar.
  Se ainda assim falhar, limpam os restos de metadados e tentam outra vez; a
  mensagem final mostra o comando exato para resolver na mao.
- Instaladores usam `python -m pip` (o pip.exe do ambiente reclamava "To modify pip,
  please run..." ao se atualizar) e mostram a versao lida do proprio pacote
  (`import bgh`), que e a prova de que a instalacao realmente aconteceu.
- `/atualizar` tambem instala com `--ignore-installed`, pelo mesmo motivo.

## 0.2.12

A tela nao trava mais em turno longo com muita saida.

- Causa (medida em maquina de cliente): a tela re-quebrava TODAS as linhas da
  conversa a cada pedaco de texto recebido (`textwrap` sobre o texto inteiro). Num
  turno de 600 segundos, com raciocinio e saida de ferramenta acumulados, cada
  quadro ficava mais caro ate congelar - e o CTRL+C caia dentro do `textwrap`,
  virando traceback na tela. O turno longo em si era a prorrogacao funcionando.
- Agora as linhas ja fechadas ficam em cache (sao quebradas uma vez) e so a cauda
  que ainda esta chegando e refeita. Medido: 6000 linhas + 300 quadros de
  streaming fizeram 300 quebras em vez de 1,8 milhao.
- CTRL+C durante o desenho fecha limpo, sem traceback.
- Desenho a prova de falha: erro de quebra de linha vai para o `erro.log` e a tela
  continua, em vez de derrubar o programa.
- O palco mostra "rodada N" quando o turno prorroga alem da primeira etapa, para
  a espera longa ter progresso visivel.
- Escrever em varias linhas no `voce>`: **Ctrl+J** pula linha, e terminar a linha
  com `\` + ENTER continua na linha de baixo (regra de shell, funciona ate no cmd do
  Windows). **Alt+Enter** tambem pula linha onde o terminal entrega a tecla (Linux;
  no macOS so com "Use Option as Meta"; no cmd do Windows Alt+Enter e tela cheia,
  entao fica de fora). A caixa de entrada cresce ate 8 linhas e volta a uma depois
  de enviar. Tudo isso aparece no `/ajuda`, na secao "Escrever em varias linhas".

## 0.2.11

O streaming voltou ao normal em provedores cujo gateway recusa campos extras.

- Causa: para contar tokens o TEO passou a enviar `stream_options` (0.2.9). O gateway
  do nubesbr recusa qualquer campo fora da lista dele com 400 generico, sem citar o
  nome do campo - e o fallback so removia o campo quando a mensagem citava
  "stream_options". Resultado: cada rodada anunciava "o servidor nao aceitou a
  resposta em pedacos" e caia para responder de uma vez, perdendo o streaming.
- Correcao: se o pedido de streaming falhar, o TEO repete na hora SEM o campo (sem
  perder o streaming) e memoriza a recusa - nas proximas rodadas o campo nem e
  enviado. Em provedor que aceita, a contagem de tokens continua funcionando.
- Limite de uso (429) continua sem retentativa, para nao gastar cota repetindo.

## 0.2.10

O limite de ferramentas deixou de ser uma parede: se o trabalho esta rendendo, o
TEO continua sozinho ate um teto seguro.

- Ao chegar em 20 ferramentas num mesmo pedido, se o turno esta progredindo
  (nenhuma falha em sequencia), o TEO avisa na tela - "ja usei 20 ferramentas
  neste pedido; vou continuar por mais 20 (CTRL+C ou ESC para parar)" - e segue
  trabalhando sozinho.
- Teto de 40 por pedido. Ao chegar nele, responde com o que ja tem e avisa que a
  pessoa pode escrever "continue" para seguir de onde parou.
- Se o turno estiver falhando, NAO prorroga: fecha na etapa, como antes. As duas
  travas antigas continuam valendo (chamada identica 3 vezes e 5 falhas seguidas)
  e sao elas que impedem loop de verdade.
- Nada de loop infinito: o teto e sempre respeitado e CTRL+C/ESC interrompe em
  qualquer rodada.
- Ajustavel no config.json: `max_tool_rounds` (tamanho da etapa, padrao 20) e
  `max_tool_rounds_teto` (padrao 40).
- Resposta vazia ou cortada nao fica mais em silencio: quando o modelo gasta o
  limite de saida pensando (`finish_reason` = length) e volta sem texto, a tela
  avisa e ensina o caminho (/pensamento low ou max_tokens maior). O aviso antigo
  so valia para o modo SEM streaming - por isso, com streaming, a tela ficava
  muda depois da pergunta (visto em maquina Windows com o nubesbr). Resposta
  cortada no meio agora avisa e sugere "continue".

## 0.2.9

O TEO passa a mostrar, enquanto trabalha, o caminho do pedido - e o desenho segue
os eventos reais, nunca um relogio.

- Palco: durante o processamento aparece, acima da linha de digitar, a trilha
  START -> AGENTE -> FERRAMENTA -> MODELO -> TELA. A etapa acesa (fundo ciano,
  como item de menu selecionado) e a que esta com o pedido naquele momento, e o
  marcador azul embaixo aponta o ponto exato. Quando a resposta chega, a trilha
  recolhe e o historico continua onde estava (a rolagem do terminal nao muda).
- O numero de segundos e o tempo real do turno e da ferramenta: se uma ferramenta
  trava 30 segundos, a trilha fica parada nela em vez de fingir progresso.
- Liga por padrao; `/palco desliga` (ou `"palco": false` no config.json) devolve a
  tela exatamente como era antes.
- Janela estreita (menos de 70 colunas): a trilha vira uma unica linha no rodape
  do palco, para nao tomar 4 linhas da conversa.
- ASCII puro: terminal de Windows com fonte raster desenha igual, sem emoji.
- Tokens por etapa: embaixo de AGENTE aparece o que o modelo leu (entrada),
  embaixo de MODELO o que ele escreveu (saida) e embaixo de TELA o total, sempre
  abreviado (800, 2.00k, 1.20M). Sao os numeros que o proprio servidor informa;
  FERRAMENTA fica sem numero porque nao existe contagem propria de ferramenta.
  O palco ainda fica 1,6 segundo na tela depois da resposta para mostrar a
  entrega e os numeros finais (o servidor manda a contagem no fim do pedido).
- Palco so aparece quando existe PEDIDO ao agente/modelo: `/ajuda`, `/modelo`,
  `/doctor`, `/ctx` e o menu de arquivo nao desenham mais a trilha (antes ela
  ficava na tela durante comandos, poluindo a leitura).
- Rodape: o medidor de contexto mostra a equivalencia em tokens com usado E
  teto - "contexto: 27% de 250000 chars (19.34k de 71.43k toks) (102 mensagens)".
  O numero antes era ambiguo (parecia que o teto em chars valia os tokens).
  Depois do primeiro pedido o valor usado e o que o servidor contou; antes disso
  e a estimativa de 3,5 caracteres por token, marcada com "~". Em janela estreita
  vira "ctx 27% de 250k (19.34k/71.43k toks) (102 msg)".

- Menu numerado de pasta e arquivo: na tela fixa, `/` abre o menu da pasta atual
  (escolher uma pasta entra nela; escolher um arquivo mostra nome e tamanho) e
  `@` abre o menu de arquivos para anexar. Nada de digitar caminho - a pessoa
  escolhe pelo numero, como no menu de licenca. A opcao 1 e sempre "cancelar",
  entao Enter ou ESC nunca escolhem nada por engano. Em script/pipe continua
  listando como antes (menu so onde ha tela).

## 0.2.8

O TEO avisa em palavra simples quando o provedor pede para esperar, e a entrega
ficou mais confiavel por dentro: todo push roda a suite antes de virar release.

- Limite de uso ou cota esgotada no provedor (erro 429): a tela agora explica o
  que aconteceu e o que fazer - "o provedor pediu para esperar: espere um pouco e
  mande a pergunta de novo; se acontecer sempre, use /provedor". Antes esse caso
  chegava como "Falha ao falar com o modelo" e parecia programa quebrado.
- Quando o servidor informa quantos segundos esperar, a mensagem mostra o numero.
  O aviso sai em amarelo (aviso), nao em vermelho (erro), e a dica aponta para
  `/provedor` em vez de mandar reconferir URL e chave.
- O TEO nao insiste sozinho depois desse aviso: um pedido, sem repetir na fila.
  Cada repeticao gastaria mais cota e aumentaria a espera.
- Erro comum de servidor (500, queda de rede) continua como antes: o limite de
  uso nao e confundido com defeito.
- Todo push no GitHub roda a suite offline em Linux, Windows e macOS (Python 3.11
  e 3.12). Antes o unico CI era o empacotamento: o binario saia mesmo com teste
  vermelho.
- README: as instrucoes manuais de instalacao nao citam mais numero de versao
  fixo (o texto mandava baixar um arquivo que ja nao existia na pagina de
  Releases) e a numeracao dos passos do Windows foi corrigida.
- Chave de provedor corrigida no assistente agora fica TAMBEM no perfil salvo:
  antes so o topo do config recebia a chave nova e o `/provedor` restaurava a
  antiga, devolvendo 401 no mesmo provedor que tinha acabado de ser testado com
  sucesso (visto em maquina Windows com OpenRouter).
- `/modelo` tambem atualiza o perfil salvo: trocar de provedor nao desfaz mais a
  troca de modelo sem avisar.
- Barra de baixo: o aviso (rodando/parar, licenca pendente, teclas) nunca cai. O
  medidor de contexto e o primeiro a encolher ("ctx 29% de 500k (88 msg)") e sai
  da barra se ainda nao couber; a largura passa a vir da JANELA do app, nao do
  buffer do console (no Windows as duas medidas divergem e a linha quebrava).
- A janela abre maximizada e com o nome TEO Agent (no Windows pela API do
  console; Linux e macOS recebem a sequencia do xterm, que terminal sem suporte
  simplesmente ignora).
- O prompt do modelo ganhou a secao "onde ficam as coisas" (config.json com a
  chave, session.json, memory.db, skills, erro.log) e a proibicao de inventar
  lugar: perguntado onde a chave mora, o modelo respondia "registro do Windows".

## 0.2.7

O TEO aprende a se atualizar sozinho e a falar mais claro com quem nao e tecnico.

- `/atualizar` (apelido `/update`): confere a versao em uso com a release "latest"
  do GitHub oficial do TEO. Mesma versao: avisa "ja esta atualizado" e segue.
  Versao nova: pede sua licenca na tela e instala o `.whl` da propria release com
  `pip install --no-deps --force-reinstall`. Quem abriu pelo icone (arquivo
  executavel) e orientado a rodar o INSTALAR_TEO.bat de novo. Sem internet, aviso
  simples - nunca pilha de erro na tela.
- Erros tecnicos nunca mais aparecem crus: qualquer falha inesperada vira uma
  frase humana na tela e a pilha completa e gravada em `~/.bgh/erro.log` (para
  quem der suporte ler depois).
- `/pensamento liga|desliga` (substitui `/thinking`, apelido antigo continua
  valendo): liga/desliga controlam a TELA - o bloco cinza aparece ou nao, e o
  trabalho do modelo nao muda. Niveis avancados (auto off minimum low medium high
  xhigh max ultra) continuam sendo o nivel enviado ao servidor, com o aviso
  honesto de que provedores hospedados podem ignorar o pedido. Nova chave
  `show_thinking` no config.
- Ajuda unificada, um comando por linha: `/modelo` lista e escolhe, `/provedor`
  lista e troca, `/ctx` mede e define (apelidos antigos `/modelos` e
  `/provedores` seguem funcionando para quem ja os usava).
- Lista de modelos agora marca `(em uso)` igual a dos provedores; quando o
  provedor renomeia o ID do modelo, uma linha discreta explica qual esta em uso
  e que escolher um numero da lista alinha o nome.
- Rodape do contexto em janela estreita: a explicacao curta entra primeiro, o
  trecho "teto; o servidor entrega..." e descartado antes de qualquer corte, e o
  medidor nunca e cortado no meio de um numero.
- Janela do terminal ganha nome "TEO Agent" na abertura (no Windows pela API da
  propria janela), facilitando achar o TEO entre outras janelas.
- No Windows, o system prompt passa a exigir comandos no formato cmd.exe desde a
  primeira tentativa (dir, findstr, type, %VAR%) e veta sintaxe de bash - menos
  tentativa-e-erro visivel e tarefas mais rapidas na maquina do cliente.
- Skills de fabrica novas: `spec` (transformar ideia em especificacao pronta para
  desenvolvedor), `dev` (trabalho de codigo com backup e passos pequenos),
  `dev-web` (pagina/painel HTML comecando por arquivo unico, testado de verdade)
  e `tdd` (teste antes do codigo, ciclo vermelho-verde-refatorar).
- Corrigido no mesmo dia: depois do `/nov` o medidor do rodape mostrava a leitura
  velha (ex.: 40% com 20 mensagens) ate a proxima resposta. Agora o `/nov` redesenha
  a barra na hora (1 mensagem, so o prompt do sistema) e derruba o aviso
  'Contexto compactado' herdado da conversa zerada.
- A barra de contexto agora segue o servidor de verdade: troca de provedor ou de
  modelo re-sonda o teto publicado e assume o valor dele; servidor que nao publica
  nada retira o numero antigo (barra nunca mostra teto emprestado de outro
  servidor). O teto gravado passa a carregar a procedencia (servidor+modelo); na
  abertura, re-sonda so quando a procedencia nao bate. Servidor com teto menor
  reduz o orcamento na hora, para comprimir antes de quebrar o turno.
- README ganhou a sessao de apoio ao projeto antes da licenca: assinatura
  ia.nubesbr.com mantem o servidor que faz o TEO pensar.

## 0.2.6

A configuracao agora se conserta dentro do proprio TEO, e o contexto pega o limite
de quem entrega sem parar mais a tela.

- `/configurar` entrou na tela: quem instalou, esqueceu a chave e ficou no `voce>`
  pode consertar o provedor atual ou cadastrar um novo sem sair do TEO e sem
  aprender comando fora (e o mesmo assistente do `bgh setup`, perguntando uma
  linha de cada vez na tela fixa; os provedores antigos continuam salvos).
  Mensagem que falha por conexao agora aponta `/configurar`, nao `bgh doctor`.
- `/doctor` na tela tambem: maquina, GPU e conexao diagnostica sem fechar a conversa.
- Limite de contexto vem do que o SERVIDOR entrega (igual ao Hermes), em tres
  caminhos: o motor local publica (`props` com `n_ctx`), a API publica (lista de
  modelos com `context_length`, estilo OpenRouter) e, quando nenhuma API publica
  (DeepSeek, Anthropic...), o assistente consulta o catalog publico models.dev
  (mesma fonte de metadados que o Hermes usa). Converte para caracteres com folga
  de saida/ferramentas e define o orcamento sozinho - sem nunca perguntar numero
  ao usuario leigo (ajuste fino depois com `/ctx`). Teto de leitura de 160000 chars
  protege maquina simples (ler contexto grande custa tempo na GPU); `/ctx` passa
  desse teto por escolha.
- Preset DeepSeek atualizado: `deepseek-chat`/`deepseek-reasoner` foram aposentados
  pelo provedor em 24/07/2026; o preset agora vem com `deepseek-v4-flash` (mesma
  URL). Quem tinha o nome antigo no config deve rodar `/configurar` (ou editar o
  config.json) para voltar a funcionar.
- Teto de saida por resposta (`max_tokens`) subiu de 2048 para 8192: escrever
  documento (write_file/make_document leva o texto inteiro na resposta da
  ferramenta) parava em ~7 mil caracteres por rodada; agora comporta ~28 mil.
  Configs antigos sem a chave herdam o valor novo sozinhos.
- Rodape deixa explicito quando o numero exibido e teto do TEO, nao limite do
  servidor: "contexto: 3% de 160000 chars | teto; o servidor entrega 1.048.576
  tokens". O valor descoberto no setup fica salvo (`server_context_tokens`).
- Fechamento de turno visivel e ao vivo (estilo Hermes): ao bater o limite de
  rodadas de ferramenta ou 5 falhas em sequencia, agora aparece um aviso na tela
  explicando o motivo, a resposta final chega em streaming (sem silencio morto
  com contexto cheio) e a instrucao interna de fechamento passou a ser em
  portugues - o modelo local parou de responder em ingles no fim do turno. Se o
  servidor recusar o tamanho ate no fechamento, ele compacta e fecha mesmo assim.
- Limite de rodadas de ferramenta por turno subiu de 12 para 20 (pesquisa e
  redacao longa nao caem mais no fechamento no meio do trabalho; o anti-loop real
  continua sendo chamada identica 3x / 5 falhas em sequencia). Regra nova no
  system prompt: nunca encerrar turno prometendo acao futura ("depois eu faco").
- Cabecalho "resposta" agora vale por chamada do modelo, nao por turno: em turnos
  com varias rodadas de ferramenta a resposta final saia colada no bloco de
  pensamento porque o cabecalho da primeira rodada ficava preso na tela.
- Steering no meio do processamento (estilo Hermes): digitar texto e dar ENTER
  enquanto o TEO trabalha entrega a mensagem ao modelo na proxima rodada de
  ferramenta (eco na tela + aviso de entrega), sem derrubar o turno. Mensagem que
  chega tarde demais vira o proximo turno automaticamente; nada se perde. Comandos
  de barra continuam valendo somente quando o turno termina, e um turno que o usuario
  mandou parar nao emenda as mensagens guardadas. No modo classico sem tela o
  input bloqueia - steering e exclusivo da tela interativa.
- Sugestao do servidor hospedado subiu de 45000 para 156000 chars (~45 mil tokens;
  o motor la aceita 262144 tokens; leitura medida: 125 mil chars custam ~77 s).
  Config novo comeca em 156000 (antes 60000). Modelo local continua em 60000.
- Compactacao comecou ANTES do teto: dispara a 85% do orcamento e roda antes de
  mandar o pedido (antes so depois da rodada de ferramentas, entao o proximo
  pedido chegava ao servidor ja estourado -> tela parava). O aviso "contexto
  enchendo" e a barra amarela sairao exatamente nesse mesmo ponto (antes o aviso
  aparecia em 70% e a compactacao em outro lugar, o que parecia compactar cedo
  demais). O ponto fica em `context_compress_pct` no config.json.
- Servidor recusando o tamanho: o TEO compacta a conversa e tenta de novo sozinho;
  se ainda nao couber, a mensagem de erro ja ensina `/ctx 60000`. Durante a
  compactacao sai "Compactando a conversa em resumo..." na tela - espera longa nao
  e mais lida como programa travado.
- Barra de baixo fica na cor de alerta (amarelo) quando o contexto passa do ponto
  de compactacao (85%), mesmo com o TEO parado.
- Ferramenta cortada no comeco da cauda da compactacao (sem o `assistant` parceiro)
  vai para o resumo: alguns servidores rejeitam a mensagem orfa.

## 0.2.5

Silencio deixou de parecer trava, e "parar" passou a valer dentro das ferramentas.

- Espera do modelo virou numero na tela: a barra de baixo mostra "rodando... 47s"
  e a ferramenta em andamento ha quantos segundos ("search_files 12s").
- Teto de espera por perfil: 120 s para modelo na propria maquina, 300 s para
  servidor remoto (contexto grande demora ate 1 minuto so para ser lido). Ajustavel
  com `request_timeout_s` no config.json.
- Uma pergunta nao vira fila no servidor: `max_retries` caiu de 2 para 1 (antes, um
  timeout injetava 4 pedidos identicos na fila de quem divide o mesmo motor).
- Queda sem streaming agora avisa na tela em vez de repetir escondido.
- Modelo que gasta tudo no pensamento e devolve texto vazio ganha aviso ("apenas
  pensou; pergunte de novo ou suba max_tokens") em vez de tela muda.
- "Parar" (CTRL+C / ESC) agora derruba a ferramenta no meio: leitura de arquivo,
  busca, comando e run_python param na hora e o turno fecha sem nova rodada.
- Busca em arquivos ganhou teto (`search_time_limit_s` 20 s, `search_max_files`
  20000) e ignora pastas gigantes (AppData, Library, snap, venv, caches); ao bater
  o teto ela diz onde parou e pede uma pasta mais especifica.
- Assistente de configuracao sugere orcamento de contexto por provedor (45000 para
  servidor remoto NubesBR) e sobe `max_tokens` para 3072 nesse perfil.
- `/ctx 65000` agora define o limite de contexto na hora e salva no config.json
  (aceita 65k, 65.000 e 65 mil). Antes o numero era ignorado em silencio, o que na
  maquina do cliente parecia comando quebrado. `/ctx` sozinho segue sendo so o
  medidor; numero invalido ganha aviso com o uso correto.

## 0.2.4

- Preset NubesBR (opcao 2 do assistente) passou a vir com a URL publica
  https://ia.nubesbr.com/v1/ no lugar do endereco interno de rede.
- Repo tornou-se publico; o instalador pratico de 2 linhas do Windows passou a
  funcionar para qualquer pessoa (baixa o wheel do Release mais novo sozinho).

## 0.2.3

- Compatibilidade com Windows: matar comando parado agora usa taskkill /T la
  (a API POSIX de grupos nao existe no Windows); o resto ja era portavel.
- README ganhou instalacao nos tres sistemas: pasta TEO + ambiente virtual
  (PowerShell no Windows; bash no Linux/macOS) e binarios por sistema.
- Workflow do GitHub Actions passou a gerar motor.exe (Windows) e motor-macos
  (macOS) em cada tag, anexados ao Release. TEO roda em Windows, macOS e Linux.

## 0.2.2

- O harness agora se chama TEO (nome do gato preto do autor). Todos os textos
  visiveis passaram a usar TEO (ajuda, licenca, diagnostico, assistant).
- A abertura comeca com uma linha em branco, o gatinho ASCII com o nome TEO
  embaixo da boquinha, outra linha em branco e ai sim o divisor "=" para o
  restante das frases.

## 0.2.1

- O bloco de boas-vindas da abertura agora comeca e termina com uma linha
  de "=" ate perto da borda da tela (igual ao divisor "-").
- O /ajuda tambem vem entre dois divisores "=".
- Os divisores se ajustam a largura da janela (com folga de 2 colunas).

## 0.2.0

- A tela passou a usar o historico natural do proprio terminal (igual aos
  programas de sempre (pedido dos usuarios): as mensagens sobem para o
  rolamento DE VERDADE do terminal. A rodinha do mouse e a barra lateral
  que rolam a conversa sao as DO PROPRIO TERMINAL - sem tela isolada,
  sem rolagem interna, sem pedir nada ao terminal.
- Ao sair, a conversa continua visivel na janela (da para reler depois).
- Barra de baixo nunca mais embrulha: ela se corta sozinha na largura da
  janela (com o medidor de contexto ela encurta a explicacao).
- Removida a barra '#' interna e os controles de rolagem antigos (ja nao
  ha area fechada para rolar por dentro).

## 0.1.8

- Corrigido de vez a roda na linha do "voce>": alguns terminais mandam a
  roda como tecla especial sem posicao (ESC[62~ / ESC[63~) e a biblioteca
  transformava isso em setinha, andanto o historico digitado. Agora essas
  teclas tambem rolam o texto da tela e nunca mexem na linha de digitacao.

## 0.1.7

- A roda do mouse sobre a linha do "voce>" nao rola mais a conversa
  (ali sao so as setas para cima/baixo, que recuperam o que foi
  digitado). Rolagem com a roda e no centro da tela, na area de
  mensagens, e na barra lateral da direita.

## 0.1.6

- Barra lateral na area de mensagens: um pegador '#' na borda direita.
  Clique ou arraste para subir e rever as mensagens que sairam da tela.
  Nada e apagado: a conversa inteira fica guardada; barra, roda do mouse
  e PageUp/PageDown mostram o que ja passou. Roda tambem funciona sobre
  a barra.

## 0.1.5

- A roda do mouse voltou a rolar a tela. O app estava com o suporte a
  mouse desligado, entao a roda era tratada pelo proprio terminal (por
  isso so a barra de rolagem funcionava). Agora a roda rola em qualquer
  lugar da area de mensagens e tambem sobre a linha do "voce>".
- As setas para cima/baixo recuperam o que foi digitado ate em sessoes
  novas (historico salvo em ~/.bgh/input_history.txt). A carga do
  historico agora comeca junto com a abertura da tela, entao a primeira
  seta ja acha as entradas anteriores.

## 0.1.4

- Niveis de pensamento: auto, off, minimum, low, medium, high, xhigh, max, ultra
  (o antigo "on" continua aceito).
- Ao trocar de modelo (/modelo) ou de provedor (/provedor), abre menu na tela:
  [1] manter atual [2] off [3] minimum ... [10] auto. Enter sozinho ou ESC =
  manter atual (nunca escolhe por engano).
- /thinking <nivel> define na hora; /thinking sozinho mostra o nivel atual e a lista.
- No envio ao servidor o nivel vira reasoning_effort e/ou thinking_budget
  (OpenAI/llama.cpp/OpenRouter/qwen3). Queda em escada: se o servidor rejeitar um
  campo, ele e removido e o chat continua funcionando normalmente.

## 0.1.3

- Eco imediato: ao dar ENTER a fala da pessoa aparece na hora na tela (azul-claro),
  antes mesmo do modelo comecar a pensar - a tela nunca fica muda.
- Fim do texto "corrido": as quebras de linha do modelo viram linhas reais; listas
  aparecem um item por linha com "- ". Simbolos de markdown (**, #, ```) saem da
  resposta.
- System prompt agora exige legibilidade para idoso/crianca: uma ideia por linha,
  lista com "- " por item, sem markdown, frases curtas.
- Margem estilo Hermes: o texto para 2 colunas antes da borda da tela e pula linha
  quando necessario (nunca encosta na borda).
- Streaming ja era vivo (medido: conteudo novo a cada 0.25s durante o turno); o que
  atrasava a sensacao era a tela sem o seu proprio texto nos primeiros segundos.

## 0.1.2

- Ajuda: SO os comandos ficam em roxo suave; a explicacao continua branca e tudo
  cabe numa linha unica com colunas alinhadas.
- Medidor de contexto passa para a ULTIMA linha da tela (barra de baixo), junto
  das instrucoes: "contexto: X% de N chars (M mensagens) | ENTER = falar | ...".
- Processando: barra mostra bonequinho girando "| / - \" + "rodando..." e o
  contexto, separados por " | ": "\ | rodando... | contexto: ... | PARA PARARR...".
- Linha "-" tambem abaixo do "voce>" (entrada entre duas linhas iguais).

## 0.1.1

- Tela fixa agora mostra TODAS as cores que o nucleo envia (antes
  saia tudo branco): itens da ajuda em roxo suave, avisos em ciano/amarelo,
  erros em vermelho, medidor de contexto verde.
- Pensamento do modelo em CINZA ESCURO e resposta em BRANCO CLARO, na tela fixa
  e no modo classico; eventos de ferramenta em azul suave.

## 0.1.0

Primeira versao publicada do Motor (agente CLI local para maquina do usuario).

Nucleo:
- Chat com TELA FIXA (estilo Hermes): entrada sempre embaixo, mensagens rolaveis
  (roda do mouse / PageUp/PageDown), barra de ajuda permanente no rodape.
- BOTAO DE PARAR: CTRL+C/ESC interrompe a resposta do modelo, cancela ferramenta
  antes de executar e mata comando em andamento; segunda pressao = saida de seguranca.
- Streaming da resposta e do "pensamento" do modelo em blocos separados.
- Modo classico de rolagem preservado para pipe/script (sem terminal interativo).

Ferramentas reais:
- run_command (interrumpivel), run_python, ler/escrever/procurar arquivos,
  pesquisa web sem API paga, documentos (md/html em ~/Documentos),
  instalacao de biblioteca Python com licenca e motivo em linguagem simples.

Seguranca (menu numerico em portugues, publico idoso/crianca):
- Seguro roda direto; perigoso pede licenca [1 desta vez / 2 nesta conversa /
  3 sempre / 4 nao]; Enter sozinho = nao.
- Uma unica licenca por comando que toca varias regras.
- Piso duro inegociavel (rm -rf /, fork bomb, dd em disco).
- `bgh approvals` revisa as permissoes "sempre".

Modelo e contexto:
- Perfis multiplos de provedor (deepseek/nubesbr/local/outro) com troca no chat
  (`/provedores`, `/provedor`) e migracao automatica de config antigo.
- Anti-loop: chamada identica cortada na 3a repeticao; 5 falhas em sequencia
  fecham o turno com explicacao.
- Compressao automatica de contexto + medidor visual por resposta.

Interface do usuario:
- Assistente de configuracao embutido na instalacao (fluxo unico, teste de conexao
  com auto-correcao de chave).
- Atalhos `/`, `/ls`, `@arquivo` (listar/anexar), `/ajuda`, `/nov`, `/mem`,
  `/modelos`, `/modelo`, `/thinking`, `/ctx`, `/skills`, `/sair`.
- `bgh doctor` (diagnostico da maquina + conexao).

Skills de fabrica (escritas para as ferramentas do Motor):
- document-writing, hardware-troubleshooting, software-troubleshooting,
  internet-research, python-best-practices, impressora, wifi, audio.

Distribuicao:
- Wheel (`pip install bgh_motor-*.whl` -> comando `bgh`) e binario unico `motor`.
- Instalador `install.sh` que emenda o assistente de configuracao.
