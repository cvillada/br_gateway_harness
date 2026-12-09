---
name: email-e-whatsapp
description: Use para ler, responder e enviar e-mail ou WhatsApp Web: anexos, encaminhamentos e mensagens de golpe.
version: 1.0.0
---

# E-mail e WhatsApp na tela da pessoa

O TEO nao tem conta de e-mail nem API do WhatsApp. O caminho e o navegador logado da pessoa.

## Fluxo obrigatorio
1. abrir_navegador com o endereco do servico (gmail.com, mail.google.com, web.whatsapp.com, outlook.com).
2. QUEM DIGA A SENHA E A PESSOA. O TEO nao pede senha, nao digita, nao clica em "entrar".
3. Esperar a pessoa avisar que entrou. Depois ler com ver_pagina (origem=aba) - a janela fica aberta, nao pedir para fechar.
4. Se a leitura vier vazia ou com aviso de seguranca, tentar ver_tela (print da tela) uma vez e explicar o que apareceu.
5. Nao repetir o login nem reabrir a janela: a aba logada continua valida.

## Ler
- Resumir em 3 linhas: quem mandou, o que quer, o que precisa de resposta (e prazo).
- Anexos: dizer o nome e o tamanho; para baixar, orientar a pessoa a clicar (o download cai em ~/Downloads) e entao abrir o arquivo pelo caminho.
- Varios e-mails do mesmo assunto: agrupar por remetente e data mais recente.
- Golpe? Comparar com a skill golpe-e-seguranca: apertar "responder" ou abrir link antes de conferir e o erro mais caro.

## Escrever
- Rascunho primeiro, sempre: mostrar o texto pronto na conversa e pedir OK antes de colar.
- Manter o jeito da pessoa (formal ou simples), nao escrever texto de advogado.
- Assunto curto e claro. Sem "Prezado Senhor," se a pessoa conversa por primeiro nome.
- Colar no navegador e tarefa da pessoa (ou do TEO via ver_pagina conferindo antes de enviar): NUNCA enviar sem a pessoa aprovar o destinatario e o texto.
- Anexar: pedir para a pessoa escolher o arquivo; conferir no disco se o arquivo existe e esta com o nome certo antes de dizer "pode enviar".

## Organizar
- Sugerir no maximo 3 pastas/filtros novos (Contas, Saude, Trabalho). Arquivo morto nao resolve ninguem.
- Desinscrever de propaganda: procurar o link "cancelar inscricao" no rodape e orientar a pessoa a clicar (o TEO nao clica por ela).
- Marcar como lida/excluir em massa: so depois de listar o que sera atingido e receber licenca.

## Freios permanentes
- Enviar, excluir, encaminhar, responder "a todos": um por vez, com o conteudo mostrado antes.
- Senha, codigo de verificacao, recuperacao de conta: jamais digitar, jamais guardar em memoria ou skill.
- Link recebido de desconhecido: abrir apenas com web_extract para ler, nunca logar por ele.
