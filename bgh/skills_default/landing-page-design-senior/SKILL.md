---
name: landing-page-design-senior
description: Use para landing pagina com visual profissional: paleta com personalidade, textura, marquee, selo giratorio.
version: 1.0.0
---

# Landing page nível designer sênior (HTML único, offline)

Lição aprendida 09/12/2026: Claudinei comparou minha landing com uma feita por outro modelo
(anexei arquivo dele) e a dele era muito superior. Receitas abaixo. NUNCA entregar landing
com visual genérico (gradiente arco-íris, emoji solto, card redondo colorido).

## Fundações visuais (o que separa amador de profissional)
- PALETA COM PERSONALIDADE, extraída da essência do negócio. Exemplo vencedor:
  pinheiro #1f3b34 + terracota #c96f4a + dourado #d9a441 + kraft #f0e3d3 + creme #fbf6ef.
  Regra: 1 neutro dominante (creme/kraft), 1 escuro (tinta/pinheiro), 2 acentos quentes.
- TEXTURA DE FUNDO sutil: background-image radial-gradient(rgba(acento,.05) 1px,transparent 1px);
  background-size:22px 22px; (papel kraft). Dá profundidade sem imagem.
- TIPOGRAFIA: Georgia serif para títulos (peso editorial), system-ui sans para corpo.
  Kicker (rótulo minúsculo, letter-spacing 3px, uppercase, cor de acento) antes de cada H2.
- Botões radius BAIXO (4px) = sofisticado. Pills/redondão 999px = infantil, evitar em brands premium.

## Elementos que elevam (usar 2-4 por página, não todos)
1. MARQUEE infinito: faixa escura, trilha display:flex width:max-content, animation translateX(-50%),
   conteúdo DUPLICADO dentro da trilha para loop contínuo. Separadores = mini SVGs.
2. SELO GIRATÓRIO: SVG position:absolute no hero, <path id="arco"> circular + <textPath href="#arco">
   "FEITO À MÃO • COM CARINHO •", animation rotate 22s linear infinite. Esconder no mobile.
3. CARDS POSTAL: nth-child(odd) rotate(-1.4deg), even rotate(1.4deg); hover vira rotate(0)+translateY.
   Fita washi no topo via ::before (retângulo translúcido girado -2deg, bordas dashed brancas).
4. LINHA DO TEMPO vertical: ::before com repeating-linear-gradient(tracejado), bolinhas .etapa::before.
5. FAQ: <details>/<summary> nativo (zero JS), marker escondido, svg chevron girando quando [open].
6. DEPOIMENTOS: cards com aspas SVG grandes opacity .18, estrela dourada, avatar circular, leve rotação.

## Interatividade SEM JavaScript (CSS puro) — assinatura forte
Montador de produto: radio inputs invisíveis (position:absolute opacity:0) + labels no formulário
+ palco ao lado. Seletores irmãos: #cor-x:checked ~ .palco { --mug:#hex } muda variável do SVG;
.face{opacity:0} e #face-y:checked ~ .palco .f-y{opacity:1} troca estampas. Labels do grupo ativo
recebem classe .on via mesmo padrão :checked. Testar com ver_pagina.

## Ilustração SVG herói (substitui foto)
- Cenário de bancada/ateliê: mesa madeira (2 retângulos + veios stroke opacity .5),
  produtos principais (caneca com alça path, pincel rotacionado, carretel, papel),
  faíscas/estrelas 4 pontas com animate opacity, coração flutuando com animateTransform translate.
- Gradientes: radialGradient luz central opacity .28->0; círculo tracejado decorativo (dasharray 4 8).
- Detalhes vivos: tinta escorrendo na borda da caneca (paths stroke-linecap round), linha saindo do carretel.

## Estrutura de seções recomendada
header sticky translúcido -> hero (texto + ilustração + selo) -> marquee -> catálogo (postais)
-> montador interativo fundo escuro -> ocasiões -> processo timeline -> depoimentos -> FAQ -> CTA final
fundo terracota -> footer escuro com ícones SVG.

## Entrega
- Arquivo único, zero CDN/JS obrigatório, responsivo (@media 880px: grids 1 coluna, nav some, rotações off).
- Testar SEMPRE com ver_pagina antes de entregar; corrigir texto colado (ex.: "lembrou" sem espaço).

<!-- criada pelo Motor em 2026-12-09 -->
