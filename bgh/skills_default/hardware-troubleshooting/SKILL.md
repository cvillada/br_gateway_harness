---
name: hardware-troubleshooting
description: Use when o usuario relata problema de hardware: lentidao, calor, disco cheio, USB, tela, impressora.
version: 1.0.0
---

# Diagnostico de hardware (Linux)

## Metodo: medir antes de opinar
1. Coleta basica (todas seguras, rodam direto):
   - `uname -sr && lscpu | head -10` (SO e CPU)
   - `free -h` (RAM) e `df -h` (disco)
   - `top -bn1 | head -15` (o que esta comendo CPU agora)
   - `lsblk` e `df -h ~` (particoes e espaco)
2. GPU NVIDIA: `nvidia-smi --query-gpu=name,memory.total,temperature.gpu,utilization.gpu --format=csv,noheader`
   - temperatura acima de 85 C = suspeita de poeira/ventilacao; acima de 95 = risco real.
3. Saude de disco: `smartctl -H /dev/sda` (se smartmontools instalado; senao proponha instalar).
4. USB/perifericos: `lsusb`; impressora: `lpstat -t`; audio: `pactl info`.
5. Logs do kernel: `journalctl -p err -b --no-pager | tail -30` (erros desta inicializacao).

## Regras
- Sempre apresente: sintoma -> numero medido -> causa provavel -> acao (1 unico comando por vez).
- Nunca sugere formatar, apagar particao ou mexer em BIOS sem explicar o risco e pedir confirmacao.
- O que o Motor nao faz sozinho: abrir PC, trocar peca, mexer na BIOS. Instrua passo a passo simples.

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

