"""Conferidor local de saida: o TEO no controle (pedido do dono do projeto, 08/12/2026).

O modelo obedece as regras de formato na maioria das vezes, mas nao ha garantia.
Este modulo confere em Python puro as regras VERIFICAVEIS da resposta e conserta
so o que quebrou - sem reescrever o resto e sem depender da boa vontade do modelo.

Duas familias de conserto:

- MECANICO: o codigo resolve sem modelo (simbolo de markdown sobrando, item que nao
  comeca com '- ', tabela sem linha de separacao, colunas desalinhadas, caminho de
  arquivo que sumiu da resposta).
- MODELO: precisa de reescrita (numero medido que desapareceu, excesso de frases,
  tabela onde foi pedido texto puro). Vai UMA chamada extra pedindo apenas a regra
  quebrada, mantendo todos os fatos e numeros. Uma tentativa por turno.

A pessoa fica sabendo o que foi conferido e o que foi consertado: nada acontece
escondido (chaves check.* no i18n + aviso na tela do ChatCore).

As regras vem do PEDIDO LITERAL da pessoa e das memorias que vieram com ele - assim
uma preferencia ANTIGA (sem tabela, respostas curtas) passa a ser cobrada
automaticamente, sem ninguem precisar repetir a ordem.
"""

import re
from dataclasses import dataclass, field

TIPO_MECANICO = "mecanico"
TIPO_MODELO = "modelo"


@dataclass
class Regra:
    """Uma exigencia de formato que da para conferir em Python."""

    chave: str
    tipo: str
    teto: int = 0
    origem: str = "pedido"   # 'pedido' ou 'memoria'


@dataclass
class Violacao:
    """Regra nao cumprida, com o dado que prova."""

    regra: Regra
    detalhe: str = ""
    faltantes: list = field(default_factory=list)


# Padroes que denunciam uma regra de formato. ASCII puro (regra do projeto): o
# pedido chega cru da digitacao da pessoa, entao cobrimos as variantes sem acento.
DETECTORES = (
    ("sem_negrito", TIPO_MECANICO,
     r"sem negrito|nao use (?:o )?negrito|nao usar negrito|evite o negrito"
     r"|sem markdown|texto puro|sem asterisco|no bold|plain text|sin negrita", 0),
    ("itens_em_linha", TIPO_MECANICO,
     r"linha propria|cada item em linha|um item por linha|uma ideia por linha"
     r"|itens em linha", 0),
    ("max_frases", TIPO_MODELO, r"(?:no )?max(?:imo)?\s+(\d{1,2})\s+frases", 0),
    ("frases_curtas", TIPO_MODELO, r"resposta curta|respostas curtas|seja breve", 8),
    ("com_tabela", TIPO_MECANICO, r"\bem tabela\b|use (?:uma )?tabela|tabela com"
     r"|em uma tabela", 0),
    ("sem_tabela", TIPO_MODELO, r"sem tabela|nao use (?:uma )?tabela|sem tabelas", 0),
    ("numeros_preservados", TIPO_MODELO,
     r"com os numeros|com numero|numeros concretos|com a medida|com as medidas"
     r"|traga o valor|com os valores|numeros e medidas", 0),
    ("caminho_citado", TIPO_MECANICO,
     r"caminho completo|aponte o caminho|onde salvou|o caminho do arquivo"
     r"|caminho do arquivo", 0),
)

_MEDIDA_RX = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:%|GB|MB|KB|TB|GiB|MiB|tok/s|tokens|linhas|chars|bytes"
    r"|palavras|frases|minutos|segundos|horas|dias|metros|km|cm|mm|R\$)",
    re.IGNORECASE,
)
_NUMERO_RX = re.compile(r"\d[\d.,]*")


def regras_do_pedido(pedido: str, memorias: list | None = None) -> list:
    """Exigencias de formato presentes no pedido (e nas memorias que vieram com ele).

    Sem exigencia explicita devolve lista vazia: o conferidor nao age e o turno
    segue exatamente como antes (nada de cobrar regra inventada).
    """
    textos = [str(pedido or "")]
    textos.extend(str(m) for m in (memorias or []))
    achadas: dict = {}
    for indice, texto in enumerate(textos):
        baixo = texto.lower()
        for chave, tipo, padrao, teto in DETECTORES:
            if chave in achadas:
                continue
            m = re.search(padrao, baixo)
            if not m:
                continue
            limite = teto
            if chave == "max_frases":
                try:
                    limite = int(m.group(1))
                except (IndexError, ValueError):
                    limite = 0
            if chave == "max_frases" and limite <= 0:
                continue
            achadas[chave] = Regra(chave=chave, tipo=tipo, teto=limite,
                                   origem="pedido" if indice == 0 else "memoria")
    return list(achadas.values())


def contar_frases(texto: str) -> int:
    """Frases de verdade: terminam em . ! ? e a proxima comeca com maiuscula.

    Tabela, bloco de codigo e URL nao contam como frase (sao dados, nao prosa).
    """
    corpo = "\n".join(l for l in texto.splitlines() if "|" not in l)
    corpo = re.sub(r"```.*?```", " ", corpo, flags=re.S)
    corpo = re.sub(r"https?://\S+", " ", corpo)
    total = 0
    for linha in (l.strip() for l in corpo.splitlines()):
        if not linha:
            continue
        partes = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\u00c0-\u00db])", linha)
        total += sum(1 for p in partes if p.strip(" .!?-"))
    return total


def _linhas_de_tabela(texto: str) -> list:
    return [l for l in texto.splitlines() if l.strip().startswith("|")]


def _colunas(linha: str) -> list:
    bruto = linha.strip()
    if bruto.startswith("|"):
        bruto = bruto[1:]
    if bruto.endswith("|"):
        bruto = bruto[:-1]
    return [c.strip() for c in bruto.split("|")]


def _eh_separador(linha: str) -> bool:
    colunas = _colunas(linha)
    return bool(colunas) and all(re.fullmatch(r":?-{2,}:?", c) for c in colunas)


def numeros_de_medida(texto: str) -> list:
    """Numeros que sao MEDIDA (unidade ao lado, decimal, ou tres digitos pra cima).

    Data, hora e id de processo nao entram: o conferidor cobra o dado medido, nao
    qualquer algarismo.
    """
    saida: list = []
    for trecho in _MEDIDA_RX.findall(texto):
        numero = _NUMERO_RX.search(trecho)
        if numero:
            bruto = numero.group(0).rstrip(".,")
            if bruto and bruto not in saida:
                saida.append(bruto)
    for bruto in _NUMERO_RX.findall(texto):
        bruto = bruto.rstrip(".,")
        if bruto in saida:
            continue
        limpo = bruto.replace(".", "").replace(",", ".")
        try:
            valor = float(limpo)
        except ValueError:
            continue
        if valor >= 100 or ("." in limpo and 0 < valor < 100):
            saida.append(bruto)
    return saida


# --------------------------------------------------------------------------
# Conserto mecanico (sem modelo)
# --------------------------------------------------------------------------

def _tirar_markdown(texto: str) -> str:
    """Negrito, italico e cabecalho viram texto puro (mesma ideia do md_clean)."""
    texto = re.sub(r"\*\*(.+?)\*\*", r"\1", texto, flags=re.S)
    texto = re.sub(r"(?<![\w/*])\*([^*\n]+?)\*(?!\w)", r"\1", texto)
    texto = re.sub(r"^#{1,6}[ ]?", "", texto, flags=re.M)
    return texto


def _arrumar_itens(texto: str) -> str:
    """Item de lista que nao comeca com '- ' passa a comecar (o pedido pede linha propria)."""
    saida: list = []
    for linha in texto.splitlines():
        bruto = linha.strip()
        m = re.match(r"^[*\u2022\u00b7][ \t]+(.*)$", bruto)
        if m:
            saida.append("- " + m.group(1))
            continue
        if re.match(r"^\d{1,2}\.\s+\S", bruto) and len(bruto) <= 120:
            saida.append("- " + re.sub(r"^\d{1,2}\.\s+", "", bruto))
            continue
        saida.append(linha)
    return "\n".join(saida)


def _arrumar_tabela(texto: str) -> list:
    """Tabela pedida mas sem linha de separacao, ou com colunas desalinhadas.

    Devolve (texto_consertado, quantas tabelas foram tocadas).
    """
    linhas = texto.splitlines()
    tocadas = 0
    i = 0
    saida: list = []
    while i < len(linhas):
        if not linhas[i].strip().startswith("|"):
            saida.append(linhas[i])
            i += 1
            continue
        bloco: list = []
        while i < len(linhas) and linhas[i].strip().startswith("|"):
            bloco.append(linhas[i])
            i += 1
        tem_separador = any(_eh_separador(l) for l in bloco)
        colunas = max(len(_colunas(l)) for l in bloco)
        novo: list = []
        cabecalho = _colunas(bloco[0])
        cabecalho += [""] * (colunas - len(cabecalho))
        novo.append("| " + " | ".join(cabecalho) + " |")
        novo.append("|" + "|".join(["---"] * colunas) + "|")
        for linha in bloco[1:]:
            if _eh_separador(linha):
                continue
            celulas = _colunas(linha)
            celulas += [""] * (colunas - len(celulas))
            novo.append("| " + " | ".join(celulas[:colunas]) + " |")
        saida.extend(novo)
        tocadas += 1
    return "\n".join(saida), tocadas


def consertar_mecanico(texto: str, violacoes: list) -> tuple:
    """Aplica so os consertos mecanicos das violacoes dadas. Devolve (texto, [chaves]).

    Cada regra tem seu proprio remendo: nao reescrevemos o texto inteiro, o que
    protege os numeros e as frases que ja estavam certas.
    """
    aplicado: list = []
    chaves = {v.regra.chave for v in violacoes}
    if "sem_negrito" in chaves:
        novo = _tirar_markdown(texto)
        if novo != texto:
            texto = novo
            aplicado.append("sem_negrito")
    if "itens_em_linha" in chaves:
        novo = _arrumar_itens(texto)
        if novo != texto:
            texto = novo
            aplicado.append("itens_em_linha")
    if "com_tabela" in chaves:
        novo, tocadas = _arrumar_tabela(texto)
        if tocadas:
            texto = novo
            aplicado.append("com_tabela")
    return texto, aplicado


# --------------------------------------------------------------------------
# Conferir
# --------------------------------------------------------------------------

def conferir(texto: str, regras: list, pedido: str = "") -> list:
    """Lista das violacoes. Lista vazia significa resposta dentro das regras."""
    violacoes: list = []
    for regra in regras:
        chave = regra.chave
        if chave == "sem_negrito":
            achados = re.findall(r"\*\*|(?<![\w/*])\*[^*\n]+\*(?!\w)|^#{1,6}[ ]", texto,
                                 flags=re.M)
            if achados:
                violacoes.append(Violacao(regra, detalhe=f"{len(achados)} marcadores"))
        elif chave == "itens_em_linha":
            ruins = [l.strip() for l in texto.splitlines()
                     if re.match(r"^[*\u2022\u00b7][ \t]+\S", l.strip())]
            if ruins:
                violacoes.append(Violacao(regra, detalhe=f"{len(ruins)} itens fora do padrao"))
        elif chave == "max_frases":
            n = contar_frases(texto)
            if n > regra.teto:
                violacoes.append(Violacao(regra, detalhe=f"{n} frases, o teto e {regra.teto}"))
        elif chave == "frases_curtas":
            n = contar_frases(texto)
            if n > regra.teto:
                violacoes.append(Violacao(regra, detalhe=f"{n} frases, o teto e {regra.teto}"))
        elif chave == "com_tabela":
            linhas = _linhas_de_tabela(texto)
            if not linhas:
                violacoes.append(Violacao(regra, detalhe="nenhuma tabela na resposta"))
            elif not any(_eh_separador(l) for l in linhas):
                violacoes.append(Violacao(regra, detalhe="tabela sem linha de separacao"))
            else:
                colunas = {len(_colunas(l)) for l in linhas if not _eh_separador(l)}
                if len(colunas) > 1:
                    violacoes.append(Violacao(regra, detalhe="colunas desalinhadas"))
        elif chave == "sem_tabela":
            linhas = _linhas_de_tabela(texto)
            if linhas:
                violacoes.append(Violacao(regra, detalhe=f"{len(linhas)} linhas de tabela"))
        elif chave == "numeros_preservados":
            esperados = numeros_de_medida(pedido)
            presentes = numeros_de_medida(texto)
            faltam = [n for n in esperados if n not in presentes]
            if faltam:
                violacoes.append(Violacao(regra, faltantes=faltam,
                                          detalhe="numero do pedido sumiu da resposta"))
        elif chave == "caminho_citado":
            caminhos = re.findall(r"/(?:home|tmp|etc|var)/[^\s|)]+", texto)
            sem_arquivo = [c for c in caminhos if "/" in c.rstrip("/")]
            if not sem_arquivo:
                violacoes.append(Violacao(regra, detalhe="nenhum caminho absoluto na resposta"))
    return violacoes


# --------------------------------------------------------------------------
# Ordem para o modelo consertar (uma chamada, so a regra quebrada)
# --------------------------------------------------------------------------

_TEXTO_DA_REGRA = {
    "max_frases": "use no maximo {teto} frases",
    "frases_curtas": "resposta curta: no maximo {teto} frases",
    "sem_tabela": "nao use tabela; cada item em linha propria comecando com '- '",
    "numeros_preservados": "mantenha na resposta estes numeros e medidas: {faltam}",
}


def ordem_de_conserto(violacoes: list) -> str:
    """Frase curta que pede SO o que quebrou (o resto do texto fica como esta)."""
    pedidos: list = []
    for v in violacoes:
        molde = _TEXTO_DA_REGRA.get(v.regra.chave)
        if not molde:
            continue
        pedidos.append(molde.format(teto=v.regra.teto,
                                    faltam=", ".join(v.faltantes) or "-"))
    return "; ".join(p for p in pedidos if p)
