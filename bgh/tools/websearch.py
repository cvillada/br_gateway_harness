"""Pesquisa web sem API paga: DuckDuckGo lite/html + extracao de pagina em texto puro."""

import html as htmllib
import re
import urllib.parse
from html.parser import HTMLParser

import requests
import tempfile
from pathlib import Path

from .guard import STOPPED_NOTE, stopped

UA = "Mozilla/5.0 (X11; Linux x86_64) bgh-motor/0.1 (agente local)"

SEARCH_SPEC = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": "Pesquisa na internet (DuckDuckGo, sem chave de API). Devolve titulo, URL e resumo dos resultados.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Termos da busca"},
                "top_k": {"type": "integer", "description": "Quantidade de resultados (padrao 6, max 10)"},
            },
            "required": ["query"],
        },
    },
}

EXTRACT_SPEC = {
    "type": "function",
    "function": {
        "name": "web_extract",
        "description": "Baixa uma pagina web e devolve o texto do conteudo (para confirmar informacao da busca).",
        "parameters": {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "URL http(s) completa"}},
            "required": ["url"],
        },
    },
}


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    return htmllib.unescape(re.sub(r"\s+", " ", text)).strip()


def _real_url(href: str) -> str:
    """DuckDuckGo envolve links em /l/?uddg=<encodado>; recupera a URL original."""
    href = htmllib.unescape(href)
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.rstrip("/").endswith("/l"):
        q = urllib.parse.parse_qs(parsed.query)
        if "uddg" in q:
            return q["uddg"][0]
    return href


def parse_lite(html_text: str, top_k: int) -> list[dict]:
    links = re.findall(
        r"<a rel=\"nofollow\" href=\"([^\"]+)\"[^>]*>(.*?)</a>", html_text, re.S
    )
    snippets = re.findall(r"<td class='result-snippet'>(.*?)</td>", html_text, re.S)
    results = []
    for i, (href, title) in enumerate(links[:top_k]):
        results.append(
            {
                "title": _clean(title),
                "url": _real_url(href),
                "snippet": _clean(snippets[i]) if i < len(snippets) else "",
            }
        )
    return results


def parse_html_page(html_text: str, top_k: int) -> list[dict]:
    links = re.findall(r"<a class=\"result__a\" href=\"([^\"]+)\">(.*?)</a>", html_text, re.S)
    snippets = re.findall(r"<a class=\"result__snippet\"[^>]*>(.*?)</a>", html_text, re.S)
    results = []
    for i, (href, title) in enumerate(links[:top_k]):
        results.append(
            {
                "title": _clean(title),
                "url": _real_url(href),
                "snippet": _clean(snippets[i]) if i < len(snippets) else "",
            }
        )
    return results


def _url_bing(href: str) -> str:
    """Recupera a URL real do link de redirect do Bing (/ck/a?...&u=a1<b64>)."""
    from urllib.parse import urlparse, parse_qs
    import base64
    href = href.replace("&amp;", "&")   # o HTML traz entidades; sem isto o parse ve um parametro so
    parsed = urlparse(href)
    if "bing.com" in parsed.netloc and "/ck/" in parsed.path:
        qs = parse_qs(parsed.query)
        bruto = (qs.get("u") or [""])[0]
        if bruto.startswith("a1"):
            bruto = bruto[2:]
        try:
            pad = bruto + "=" * (-len(bruto) % 4)
            return base64.urlsafe_b64decode(pad).decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001 - link ilegivel sai como esta
            pass
    return href


def parse_bing(html_text: str, top_k: int) -> list[dict]:
    """Parser do Bing: cada resultado vem em <li class="b_algo"> com h2>a e p."""
    blocos = re.findall(r"<li class=\"b_algo\"[^>]*>(.*?)</li>", html_text, re.S)
    results = []
    for bloco in blocos[:top_k]:
        m_link = re.search(r"<h2[^>]*>\s*<a[^>]+href=\"([^\"]+)\"[^>]*>(.*?)</a>", bloco, re.S)
        if not m_link:
            continue
        url, titulo = _url_bing(m_link.group(1)), m_link.group(2)
        m_snip = re.search(r"<p[^>]*>(.*?)</p>", bloco, re.S)
        results.append({
            "title": _clean(titulo),
            "url": url.strip(),
            "snippet": _clean(m_snip.group(1)) if m_snip else "",
        })
    return results


def _busca_texto_via_navegador(query: str) -> tuple[str | None, str | None]:
    """Busca no Google via navegador headless; devolve texto util extraido e limpo.

    Usada como ULTIMO recurso quando DDG falha. Funciona em qualquer maquina com Chrome/Edge.
    O Google headless nao entrega links renderizados, mas entrega o TEXTO dos resultados
    (titulo, snippet, endereco etc.) - suficiente para o modelo responder.
    """
    try:
        from .pagina import achar_navegador, _chromium
    except ImportError:
        return None, "modulo pagina indisponivel"

    exe, tipo = achar_navegador()
    if not exe:
        return None, "nenhum navegador encontrado"

    with tempfile.TemporaryDirectory() as td:
        png = Path(td) / "shot.png"
        url = f"https://www.google.com/search?q={urllib.parse.quote(query)}&hl=pt-BR"
        html, _, erro = _chromium(exe, url, png, 1280, 800, 6000)
        if not html or erro:
            return None, erro or "navegador falhou"

        # extrair texto visivel limpo
        texto = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', html, flags=re.S)
        texto = re.sub(r'<[^>]+>', chr(10), texto)
        linhas = [l.strip() for l in texto.split(chr(10)) if l.strip()]

        # remover cabecalho do google (tudo antes de "Resultados da pesquisa")
        inicio = next((i for i, l in enumerate(linhas) if 'Resultados da pesquisa' in l), 0)
        depois = linhas[inicio:]

        # remover linhas de menu/filtro do Google
        filtro = {"Em qualquer idioma", "Pesquisar páginas em Português", "Em qualquer data",
                  "Na última hora", "Nas últimas 24 horas", "Na última semana", "No último mês",
                  "No último ano", "Intervalo personalizado...", "Período personalizado",
                  "De", "A", "Ir", "Todos os resultados", "Ao pé da letra", "Pesquisa avançada",
                  "Pressione Ctrl + Shift + X para selecionar", "Voltar", "Conversa no Modo IA",
                  "Mostrar mais", "Você quis dizer:", "Center", "Você disse: ",
                  "Resultados da pesquisa", "Visão geral criada por IA", "Pensando",
                  "Pesquisando", "Pensando um pouco mais", "Resposta do Modo IA"}
        limpas = [l for l in depois if l not in filtro and not l.startswith("&nbsp;")]

        # limpeza extra: remover &nbsp;, linhas de tempo e mensagens de indisponibilidade
        sem_nbsp = []
        for l in limpas:
            l2 = l.replace("&nbsp;", "").strip()
            if not l2:
                continue
            if l2.startswith("(") and "s)" in l2:  # "(0,36 s)" - tempo da busca
                continue
            if "não está disponível" in l2 or "Não é possível gerar" in l2:
                continue
            sem_nbsp.append(l2)
        # dedup global: remove qualquer linha ja vista (o Google repete fontes)
        vistos = set()
        dedup = []
        for l in sem_nbsp:
            if l not in vistos:
                vistos.add(l)
                dedup.append(l)

        # pegar um bloco util (nao muito grande para nao estourar o contexto)
        bloco = dedup[:100]
        return chr(10).join(bloco), None


def web_search(args: dict, ctx) -> str:
    query = str(args.get("query", "")).strip()
    if not query:
        return "ERRO: busca sem termos"
    if stopped(ctx):
        return STOPPED_NOTE
    top_k = min(int(args.get("top_k") or 6), 10)
    # DuckDuckGo primeiro; se ele expirar (medido 09/12 nos dois agentes),
    # o Bing entra como reserva - a pessoa nunca fica sem busca por causa de um site.
    endpoints = [
        ("https://lite.duckduckgo.com/lite/", parse_lite),
        ("https://html.duckduckgo.com/html/", parse_html_page),
        # Bing removido: medido 09/12 nesta rede devolve resultados sem relacao com a consulta.
    ]
    last_error = ""
    for url, parser in endpoints:
        try:
            if "{q}" in url:
                # GET com a consulta na URL (Bing nao aceita POST simples)
                resp = requests.get(
                    url.format(q=requests.utils.quote(query)),
                    headers={"User-Agent": UA},
                    timeout=15,
                )
            else:
                resp = requests.post(
                    url,
                    data={"q": query},
                    headers={"User-Agent": UA},
                    timeout=15,
                )
            if resp.ok:
                results = parser(resp.text, top_k)
                if results:
                    lines = []
                    for i, r in enumerate(results, start=1):
                        lines.append(f"{i}. {r['title']}\n   URL: {r['url']}\n   {r['snippet']}")
                    return "\n".join(lines)
            last_error = f"HTTP {resp.status_code}"
        except requests.RequestException as exc:
            last_error = str(exc)
    # Ultimo recurso: navegador headless (funciona em qualquer maquina sem servidor externo)
    texto_nav, erro_nav = _busca_texto_via_navegador(query)
    if texto_nav:
        return texto_nav[:4000]

    return f"Sem resultados para '{query}' (ultimo erro: {last_error}; navegador: {erro_nav})."


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "nav", "footer", "header", "noscript", "svg"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip_depth += 1
        elif tag in ("p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data):
        if self._skip_depth == 0 and data.strip():
            self.parts.append(data.strip())


def html_para_texto(html_text: str) -> str:
    """Texto visivel de um HTML (sem tags, sem script/style), com quebras.

    Usado pelo web_extract e pelo ver_pagina: as duas telas leem a pagina do
    mesmo jeito, e o teste da extracao vale para as duas.
    """
    parser = _TextExtractor()
    try:
        parser.feed(html_text or "")
    except Exception:  # noqa: BLE001 - HTML quebrado nao pode derrubar a ferramenta
        pass
    return re.sub(r"\n{3,}", "\n\n", "\n".join(parser.parts)).strip()


def web_extract(args: dict, ctx) -> str:
    url = str(args.get("url", "")).strip()
    if not url.startswith(("http://", "https://")):
        return "ERRO: URL invalida"
    if stopped(ctx):
        return STOPPED_NOTE
    try:
        resp = requests.get(url, headers={"User-Agent": UA}, timeout=20, allow_redirects=True)
    except requests.RequestException as exc:
        return f"ERRO ao baixar {url}: {exc}"
    ctype = resp.headers.get("content-type", "")
    if "html" not in ctype and not resp.text.lstrip().lower().startswith(("<!doctype", "<html")):
        return f"ERRO: conteudo nao e HTML ({ctype or 'desconhecido'}); use read_file para PDF/binario so com ferramenta adequada."
    parser = _TextExtractor()
    try:
        parser.feed(resp.text)
    except Exception:  # noqa: BLE001 - HTML quebrado nao deve derrubar o agente
        pass
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(parser.parts)).strip()
    if not text:
        return f"A pagina {url} nao tem texto legivel (pode exigir JavaScript)."
    if len(text) > 8000:
        return text[:8000] + f"\n...[texto cortado; {len(text)} chars no total em {url}]"
    return text
