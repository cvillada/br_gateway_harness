---
name: impressora
description: Use when o usuario fala de impressora: nao imprime, papel atolado, falta tinta, instalar nova.
version: 1.0.0
---

# Impressora (Linux)

## Medir antes de opinar
1. `lpstat -t` (filas e status) e `lpq` (o que esta engavetado).
2. `lsusb | grep -iE "print|hp|canon|epson|brother"` (o PC esta vendo a impressora?).
3. `systemctl status cups --no-pager | head -8` (servico de impressao vivo?).
4. `journalctl -u cups -b --no-pager | tail -30` (erros desta inicializacao).

## Casos comuns
- PC nao ve a impressora: primeiro cabos e botao liga/desliga; depois tirar e colocar o USB de novo. Sem USB: parear pela rede (instruir pelo painel da propria impressora).
- Fila engavetada: mostrar os trabalhos com `lpq`; apagar um com `lprm <numero>` (pedira licenca).
- Servico morto: `sudo systemctl restart cups` (pede licenca; avise que afeta a impressao de todos na maquina).
- Driver faltando: descobrir o MODELO EXATO escrito na impressora, procurar so no site oficial do fabricante (web_search + web_extract) e seguir o passo oficial. HP: `hp-setup` quando hplip existir; senao proponha instalar hplip (com licenca).
- Tinta/papel: o Motor nao consegue ver consumivel de longe; orientar a pessoa a olhar a impressora e imprimir a pagina de teste do fabricante.

## Regras
- Testar sempre com uma pagina simples primeiro: criar um txt curto (write_file em ~/Documentos) e mandar com `lp -d <fila> <arquivo>`.
- Nunca rodar "fix/limpeza de impressora" baixado de forum sem mostrar o conteudo inteiro e pedir licenca.
- Um diagnostico por vez: fila -> visao USB -> servico -> driver.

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

