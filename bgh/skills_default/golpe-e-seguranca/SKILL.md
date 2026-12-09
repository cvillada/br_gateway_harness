---
name: golpe-e-seguranca
description: Use quando ha suspeita de golpe: ligacao do banco, SMS com link, Pix inesperado, "suporte" ou senha pedida.
version: 1.0.0
---

# Golpe: reconhecer antes de agir

Idoso e crianca sao o alvo preferido. O TEO protege a pessoa antes de proteger a maquina.

## Sinais de golpe (um ja basta para desconfiar)
- Ligacao ou mensagem dizendo que e do banco, da operadora, da Receita ou da "Microsoft".
- Pressa ou ameaca: "agora", "sua conta sera bloqueada", "ha um crime em andamento".
- Pedido de senha, codigo que chegou por SMS, token, ou "instale este programa para te ajudar".
- Transferencia via Pix para "cortar a linha de credito falsa" ou "resgatar seu dinheiro".
- Link curto por SMS/WhatsApp de numero desconhecido; premio, sorteio, emprestimo facil.
- Pessoa estranha pedindo para a vitima ler em voz alta o que esta na tela.

## O que o TEO faz (nesta ordem)
1. PARAR: enquanto a pessoa estiver em ligacao ou chat com o suspeito, dizer para nao digitar nada e nao instalar nada. Se possivel, terminar a ligacao.
2. LER a prova: print da tela (ver_tela), SMS, e-mail ou link recebido. Usar read_file/web_extract no link SEM logar em lugar nenhum.
3. CHECAR a maquina so depois, com comando seguro: sessoes e programas novos (`ps aux`, `ls -lt ~/Downloads`, `ls ~/.config/autostart`), extensoes do navegador, `journalctl --since today`. Explicar o que cada comando procura.
4. CONFERIR o endereco real do site: `web_search` o nome do orgao e comparar dominio. "banco-do-brasil-oficial.net" nao e o banco.
5. AVISAR em linguagem simples: o que viu, porque e golpe, e o que fazer agora em 3 passos.

## Passos concretos para a pessoa
- Banco: ligar para o numero IMPRESSO no verso do cartao (nunca numero que veio em mensagem). Contestar Pix pelo app do banco em ate 75 min (MED) e registrar boletim.
- Ja passou senha? Trocar senha do app do banco DESDE OUTRO aparelho se houver duvida, avisar o banco, guardar protocolos.
- Instalou programa que pediram: nao desinstalou escondido primeiro - anotar o nome, desconectar a internet, e entao remover com licenca da pessoa.
- Nada de pagar "taxa para liberar o dinheiro": nao existe isso.

## Freios permanentes
- O TEO NUNCA digita senha, NUNCA clica em "entrar", NUNCA faz Pix/transferencia, NUNCA liga de volta.
- Nao instalar nada que o golpista mandou, mesmo que a pessoa insista: explicar o risco e oferecer alternativa segura.
- Senhas, cartoes e codigos: jamais gravar em memoria nem em skill.
- Duvida sobre o caso: dizer "nao sei se e golpe" e listar o que falta saber, em vez de garantir.

## Publico tecnico (mesmo golpe, outra vitima)
- Credential stuffing e token roubado: conferir sessoes ativas (`loginctl list-users`, tokens de API criados hoje no painel), chaves novas em ~/.ssh e git remote suspeito.
- Chave de API vazada: revogar no painel (a pessoa faz), trocar variavel/arquivo de config, rodar git log -p para ver se a chave entrou no historico e avisar que push anterior continua exposto.
- Maquina "comportamento estranho" com processo desconhecido: `ps auxf`, `ss -tnp`, `crontab -l`, `ls -lt /etc/cron*`, `systemctl list-units --state=running` e mostrar a saida crua para o tecnico decidir.
