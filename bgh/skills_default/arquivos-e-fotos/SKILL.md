---
name: arquivos-e-fotos
description: Use para achar, organizar, copiar, recuperar e dar backup de arquivos e fotos (downloads, pen drive).
version: 1.0.0
---

# Arquivos e fotos da pessoa

A pessoa leiga nao pensa em caminho e extensao: ela pensa "a foto do neto", "o documento que baixei".

## Achar: traduzir o pedido em busca real
1. Comecar pelas pastas humanas: `ls -lt ~/Downloads ~/Documentos ~/Imagens ~/Área\ de\ trabalho`.
2. Buscar por pedaco do nome, sem acento e minusculo: `find ~ -iname "*neto*" -not -path "*/.*" | head -30`.
3. Buscar por tipo: imagens `-iname "*.jpg" -o -iname "*.png" -o -iname "*.heic"`; documentos `*.pdf`, `*.docx`, `*.xlsx`.
4. Buscar por data ("a de ontem"): `-newermt "2026-12-08" ! -newermt "2026-12-09"`.
5. Mostrar na tela com tamanho e data: `ls -lh --time-style=long-iso <arquivo>` e dizer o caminho completo.

## Organizar sem destruir
- Propor nome claro e datado: `2026-12-09 conta-de-luz.pdf`. Data primeiro = ordem cronologica sozinha.
- Pastas simples e poucas: Documentos, Fotos, Contas, Saude, Impostos. Nada de arvore funda.
- Renomear em lote: rodar um script Python no scratch que COPIA com o nome novo (nao renomeia no lugar) e mostrar a lista antes de aplicar.
- Nunca mexer em pasta oculta (comeca com ponto), em /usr, /etc, /snap ou em pasta de programa.

## Recuperar o que sumiu
- Lixeira primeiro: `ls ~/.local/share/Trash/files` (e `info/` diz de onde veio). Restaurar copiando para Documentos, nunca movendo.
- Download repetido: `ls -lt ~/Downloads | grep " (1)"` - o navegador salva copia ao lado.
- Busca ampla por conteudo em PDF: `grep -l` nao serve; usar pypdf via run_python para ler texto dos PDFs e procurar a palavra.
- Pen drive: `lsblk` e `udisksctl mount -b /dev/sdb1` (montar e seguro; formatar NUNCA sem licenca explicita e aviso de perda total).
- Foto tirada do celular: pedir para a pessoa conectar cabo e aceitar "permitir acesso" no celular; entao `ls /run/media/$USER/`.

## Backup (o que evita lagrima)
- Regra 3-2-1 simplificada: 1 no PC, 1 em pen drive/HD externo, 1 na nuvem (Google Fotos, OneDrive ou similar).
- Backup de fotos: `rsync -av --ignore-existing ~/Imagens/ /media/$USER/<pen drive>/fotos/` e depois conferir a contagem dos dois lados (`find ... | wc -l`).
- Antes de qualquer apagar-em-massa: copiar a pasta inteira para o scratch do TEO ou para uma pasta `.antes-de-organizar` ao lado, e avisar onde ficou.

## Freios permanentes
- Apagar, sobrescrever, formatar, mover em massa: sempre com licenca pedida em menu numerico e backup feito antes.
- NUNCA `rm -rf` em caminho com variavel sem antes rodar `echo "$VARIAVEL"` e mostrar o resultado.
- NUNCA apagar arquivo que a pessoa ja tinha sem confirmar uma vez a mais, citando o nome do arquivo.
- Dizer sempre o caminho completo do que foi criado ou recuperado.

## Publico tecnico (mesma skill, outro tom)
- Dev/SI pede lote: entregar o comando pronto com find/rsync e explicar o efeito em uma linha, sem didatismo.
- Pedem script: escrever Python no scratch com dry-run primeiro (lista o que faria), aplicar depois do OK.
- Recuperacao avancada: `testdisk`/`photorec` so com licenca explicita e aviso de que gravar no mesmo disco pode destruir o que ainda da para salvar; primeiro copiar a particao ou trabalhar em copia.
