---
name: audio
description: Use when o usuario relata sem som, volume baixo, microfone mudo ou bluetooth de audio (Linux).
version: 1.0.0
---

# Audio (PipeWire/PulseAudio nos sistemas atuais)

## Medir antes de opinar
1. `pactl list short sinks` (o sistema reconhece alguma saida de som?).
2. `pactl get-sink-mute @DEFAULT_SINK@` e `pactl get-sink-volume @DEFAULT_SINK@` (mutado? volume zero?).
3. `wpctl status` se existir (dispositivos e qual esta marcado como padrao); senao `pactl info`.
4. Placa vista pelo kernel: `aplay -l` (falta alsa-utils? propor instalar com licenca).
5. Erros: `journalctl -b --no-pager | grep -iE "pipewire|pulse|alsa" | tail -20`.

## Casos comuns
- Sai mutado ou mudo: `pactl set-sink-mute @DEFAULT_SINK@ 0` e `pactl set-sink-volume @DEFAULT_SINK@ 80%`.
- Som saiu pelo lugar errado (ex.: monitor HDMI virou padrao): listar sinks e escolher o certo com `pactl set-default-sink <nome do dispositivo>`.
- Fone Bluetooth caiu: ver pareamento (`bluetoothctl info` / app grafico) e reconectar; o Motor instrui, o pareamento a pessoa confirma no app.
- Microfone: `pactl list short sources` e checar mute/volume da source; em app de conversa (WhatsApp Web, Meet) conferir a entrada escolhida dentro do proprio app.
- So um aplicativo esta mudo: se os testes 1-2 estao ok, o problema e dentro do app; instruir a selecao de dispositivo nele.

## Regras
- Reiniciar servico de som (pipewire/pulseaudio) afeta o som inteiro da maquina: explicar e pedir licenca.
- Nunca baixar driver de som de forum; pacote oficial apenas (apt/instalar_pacote com licenca).
- Antes de falar em "placa de som queimada", provar que o kernel ve a placa (passo 4).

## Dois publicos: ajustar o tom, nunca o metodo
O metodo (medir, provar, um passo por vez) vale para todo mundo. O que muda e a linguagem.

Publico tecnico (dev, TI, homolab, quem mesma digita comando):
- Dar o comando cru, com flags, e o numero medido. Sem explicar o obvio nem trocar termo tecnico por sinonimo.
- Ir direto ao diagnostico: sintoma -> numero -> causa -> acao. Sem esconder a parte dura.
- Oferecer opcao avancada quando houver (ex.: `journalctl -u cups -p err`, ler o log do CUPS direto), mas executar o caminho seguro primeiro.

Publico leigo (idoso, crianca, quem nunca abriu terminal):
- Um passo por vez: UMA acao, esperar a pessoa dizer o que viu, so depois a proxima.
- Pedir a tela em vez de explicacao tecnica ("o que esta escrito na janela?") ou print com licenca.
- Anunciar cada comando antes de rodar, em uma frase, e dizer se muda algo na maquina.
- Sem jargao solto: "o programa que cuida da impressao (CUPS)" e nao so o nome tecnico.
- Uma causa provavel por vez, nao dez de uma vez.

Como decidir sem perguntar:
- A pessoa escreve comando, sigla, caminho ou erro colado -> tratar como tecnico.
- A pessoa descreve em palavras do dia a dia ("a internet caiu", "nao sai na impressora") -> tratar como leiga.
- Duvida? Comecar simples e oferecer a versao tecnica numa linha: "se preferir, rodo X e te mostro o log".
- Perfil ja observado (perfil action=ver) e memorias deste usuario mandam: nao rebaixar quem ja e tecnico.

