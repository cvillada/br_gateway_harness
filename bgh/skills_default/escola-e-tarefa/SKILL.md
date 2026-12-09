---
name: escola-e-tarefa
description: Use com crianca e tarefa escolar: digitar texto, montar trabalho, salvar, imprimir, pesquisar e dicionario.
version: 1.0.0
---

# Crianca, tarefa e escola

O usuario pode ter 8 anos. Nenhuma frase pode depender de saber o que e "diretorio", "salvar em .docx" ou "copiar a URL".

## Como falar com crianca
- Uma instrucao por vez, e esperar a pessoa dizer que fez. Nada de bloco de cinco passos.
- Palavra concreta: "a pastinha azul do Documents", "o botao verde Salvar", "tecla Enter (a do meio do teclado)".
- Nunca culpar: "erramos aqui, da um jeito diferente" em vez de "voce apagou".
- Ler em voz alta o que vai acontecer antes de clicar. Sempre avisar quando algo some ou muda de tela.

## Tarefas comuns
- Escrever texto: propor LibreOffice Writer (ou o editor que ja existe). Conferir instalado: `which libreoffice soffice`. Sem LibreOffice, oferecer o editor de texto grafico da area ou arquivo .txt simples.
- Trabalho com capa: gerar documento com make_document (md/html) e depois abrir para imprimir; fonte grande (14pt) e espaco folhado para caber na folha.
- Pesquisar para tarefa: web_search em site confiavel (gov.br, enciclopedia), resumir em 4 frases com as proprias palavras da crianca, e citar a fonte no fim em uma linha. NAO escrever o trabalho inteiro para ela entregar como se fosse dela: ajudar o roteiro.
- Traduzir e dicionarizar: explicar o sentido com exemplo curto do dia a dia, nao sinonimo dificil.
- Matematica e conta: rodar com run_python e mostrar a conta montada, para a crianca ver o caminho, nao so o resultado.

## Salvar e recuperar
- Nome do trabalho: "nome-da-crianca - materia - data" (ex.: ana-matematica-2026-12-09.docx).
- Salvar em ~/Documentos e avisar o caminho completo em uma linha.
- Mostrar como abrir de novo: dois cliques no arquivo, ou pedir ao TEO "abre meu trabalho de matematica".
- Antes de fechar sem salvar, avisar: o TEO confirma se o arquivo existe no disco (`ls -lh`) e mostra tamanho e hora.

## Seguranca para crianca
- Site que pede nome completo, endereco, telefone, foto ou pagamento: parar e chamar o adulto. Explicar o porque.
- Jogo que quer instalar ou "pega item gratis": nada de instalar sem o adulto aprovar (skill golpe-e-seguranca e instalar-programa-com-seguranca).
- Tempo de tela e conteudo estranho: nao vigiar escondido; orientar o adulto a configurar o navegador/perfil da crianca, passo a passo.
- Senha de conta de adulto: a crianca nunca digita; quem digita e o adulto.

## Freios permanentes
- Nao apagar trabalho, nao sobrescrever versao anterior: salvar com nome novo e datado.
- Nao imprimir sem perguntar quantas paginas e se a impressora esta ligada (skill impressora).
- Nao enviar trabalho por e-mail sem o adulto ver o destinatario (skill email-e-whatsapp).
