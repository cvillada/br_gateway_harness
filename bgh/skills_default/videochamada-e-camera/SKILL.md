---
name: videochamada-e-camera
description: Use se a pessoa nao ve ou nao e vista em chamada (Meet, Zoom, Teams): camera, microfone, luz e internet.
version: 1.0.0
---

# Videochamada sem drama (Linux)

## Medir antes de opinar
1. Camera vista pelo sistema: `lsusb | grep -iE "webcam|camera"` e `v4l2-ctl --list-devices` (sem v4l-utils, propor instalar com licenca).
2. Camera travada em outro app: `fuser /dev/video0` diz quem esta segurando (Teams aberto em outra janela e a causa mais comum).
3. Microfone e saida: `pactl list short sources`, `pactl get-source-mute @DEFAULT_SOURCE@` (skill audio).
4. Internet firme o suficiente: `ping -c 20 1.1.1.1` (perda acima de 2% ou tempo acima de 150 ms = imagem congela) e `speedtest-cli` se existir.
5. Sinais de kernel: `dmesg | tail -20` e `journalctl -k -b | grep -iE "usb|uvc"`.

## Causas comuns (da mais provavel para a menos)
- Camera coberta por fita/tampa fisica, ou lente suja: pedir para olhar a camera e tirar a tampa.
- App errado escolhido dentro da reuniao: orientar a pessoa a abrir Configuracoes > Video/Audio do proprio app e trocar a camera e o microfone na lista.
- Permissao negada no navegador: no Meet/Zoom Web, clicar no cadeado da barra de endereco e liberar camera e microfone; recarregar a pagina.
- Outra programa segurando a camera ( OBS, Teams, gravador): fechar e testar de novo.
- Portatil velho com camera USB fraca em hub: ligar direto na porta traseira do PC.
- Rede por Wi-Fi longe do roteador: para chamada, cabo e o melhor; sem cabo, aproximar e desligar download de video em outra TV do mesmo Wi-Fi.
- Tecla Fn que desliga camera/microfone em notebook: procurar o icone de camera no F1-F12.

## Melhorar sem gastar (efeito real)
- Luz na frente do rosto (abajur, lampada atras do monitor), nunca janela atras das costas.
- Fone com microfone ganha muito da camera embutida do notebook.
- Desligar video dos outros participantes alivia internet fraca.

## Freios permanentes
- Reiniciar servico de som/camera, atualizar driver ou mexer em BIOS: explicar e pedir licenca.
- Nao baixar "driver de camera" de forum: so site oficial do fabricante ou pacote do sistema.
- Chamada de video com estranho: conferir quem chamou antes de aceitar; suspeita de golpe passa pela skill golpe-e-seguranca.
