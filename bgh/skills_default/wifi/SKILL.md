---
name: wifi
description: Use when o usuario relata internet caindo, Wi-Fi fraco ou nao conecta (Linux).
version: 1.0.0
---

# Wi-Fi e rede local (Linux)

## Medir antes de opinar (um teste por vez)
1. `nmcli device status` (o que aparece conectado: wifi, cabo, modem).
2. `ip -brief address` e `ip route` (tem IP valido? tem saida?).
3. Ate o roteador: `ping -c 3 <IP do gateway do passo 2>`.
4. Ate a internet: `ping -c 3 8.8.8.8` (se o 3 passou e o 4 nao, o corte e no roteador/provedor).
5. Forca do sinal: `nmcli -f SSID,SIGNAL,SECURITY device wifi list | head -15`.
6. Erros do servico: `journalctl -u NetworkManager -b --no-pager | tail -30`.

## Casos comuns
- IP 169.254.* (sem DHCP): reconectar a interface (`nmcli device disconnect/connect <nome>`) ou relogar no app de rede do desktop.
- Conectado ao Wi-Fi mas sem internet: confirmar no celular; se so neste PC, reiniciar NetworkManager (pede licenca).
- Sinal fraco/caindo: listar redes com forca e sugerir trocar o canal do roteador pelo painel dele (a pessoa faz; o Motor so instrui).
- Senha da rede salva que a pessoa esqueceu: `nmcli connection show "<nome>" | grep psk` mostra a senha guardada; mostrar APENAS se o dono da maquina pedir.

## Regras
- Primeiro provar ate onde chega (roteador), depois onde corta (internet); nunca culpar o provedor sem o ping 3.
- Trocar DNS ou mexer em configuracao de rede: explicar o impacto no uso principal e pedir licenca antes.
- Sem `nmcli` no sistema: propor instalar network-manager (com licenca) ou usar o app grafico de rede da pessoa.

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

