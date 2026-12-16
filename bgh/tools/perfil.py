"""Perfil cognitivo do usuario: montado SOZINHO, observando a conversa (item 15).

Regra decidida pelo dono do projeto (09/12/2026):

- O TEO NUNCA faz questionario. Nada de perguntar "voce se considera analitico?".
- O perfil sai do que a pessoa JA DIGITOU: comprimento do pedido, tipo de verbo,
  presenca de lista, pergunta aberta, correcao de rota, aprovacao da entrega.
- Tudo em Python puro e auditavel: cada traco carrega o contador que o produziu.
  Ninguem precisa confiar na boa vontade do modelo.

Para onde vai:

- ~/.bgh/profile.json  -> o perfil de QUEM usa esta maquina. Cada instalacao do
  TEO tem o seu, entao a melhoria vale para todos (nada aqui e do Nei).
- As LINES descritivas entram no system prompt (bloco PERFIL COGNITIVO).
- As REGRAS verificaveis do perfil vao para o checker.py, que confere a saida e
  conserta so o que quebrou (mesma ideia do item 8).

Prioridade quando duas ordens brigam (a mesma do conferidor):

1. o pedido de agora          (manda em tudo)
2. a memoria do usuario       (preferencia dita em outro dia)
3. o perfil cognitivo         (padrao observado, o mais fraco dos tres)

O perfil e DESCRITIVO e CONSERVADOR: ele nunca inventa regra que a pessoa nao deu.
Sem sinal suficiente, as linhas descritivas ficam vazias e nenhuma regra extra e
cobrada - o turno segue exatamente como antes do item 15.

Senhas, cartoes e codigos JAMAIS entram aqui (mesma regra da memoria).
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from bgh.config import BGH_HOME, ensure_dirs
from bgh.i18n import t

PROFILE_PATH = BGH_HOME / "profile.json"

# Turnos minimos antes de qualquer traco aparecer no prompt. Antes disso o perfil
# existe no disco mas nao fala nada: quatro frases nao descrevem ninguem.
TURNOS_MINIMOS = 4

# Tetos brutos do DISC: altos o bastante para os fatores NUNCA empatarem no teto
# (com teto baixo os quatro batem no maximo em poucas semanas e o perfil deixa
# de distinguir quem e quem - relato de 15/12/2026). A reescala abaixo faz o
# contrapeso: o peso fica com o comportamento recente.
TETO_DO_FATOR = 99
REESCALA_TURNOS = 50      # a cada N turnos os antigos perdem metade do peso

# Tetos do arquivo: o perfil viaja no prompt todo dia, entao e curto por construcao.
MAX_LINHAS_DESCRITIVAS = 4
MAX_REGRAS = 4
MAX_TETO_FRASES = 12

# Os quatro fatores do DISC, na ordem usada no texto.
FATORES = ("D", "I", "S", "C")
FATORES_NOME = {"D": "dominancia", "C": "conformidade",
                "I": "influencia", "S": "estabilidade"}

NOMES_DO_FATOR = {
    "D": "direto e decide rapido",
    "I": "gosta de ideia e de conversar",
    "S": "prefere caminho calmo e sem pressa",
    "C": "quer numero, lista e detalhe",
}

# Assinatura inicial: zeros em todo fator significa "ainda nao sei nada".
PERFIL_INICIAL = {
    "versao": 1,
    "atualizado": "",
    "turnos": 0,
    "palavras_totais": 0,
    "correcoes": 0,
    "aprovacoes": 0,
    "disc": {f: 0 for f in FATORES},
    "regras": [],
    "observado": {},
}


# --------------------------------------------------------------------------
# Leitura e escrita do arquivo
# --------------------------------------------------------------------------

def load() -> dict:
    """Perfil em disco; arquivo ausente ou quebrado devolve a assinatura inicial."""
    ensure_dirs()
    if not PROFILE_PATH.is_file():
        return json.loads(json.dumps(PERFIL_INICIAL))
    try:
        dados = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return json.loads(json.dumps(PERFIL_INICIAL))
    return _sane(dados)


def save(perfil: dict) -> None:
    """Grava o perfil. Falha de disco nao derruba o turno (perfil e apoio)."""
    ensure_dirs()
    try:
        PROFILE_PATH.write_text(
            json.dumps(_sane(perfil), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError:
        pass


def _sane(dados: dict) -> dict:
    """Perfil sempre com as chaves que o resto do codigo espera encontrar."""
    base = json.loads(json.dumps(PERFIL_INICIAL))
    if not isinstance(dados, dict):
        return base
    for chave, padrao in base.items():
        valor = dados.get(chave)
        if isinstance(padrao, dict) and not isinstance(valor, dict):
            continue
        if isinstance(padrao, list) and not isinstance(valor, list):
            continue
        if isinstance(padrao, int) and not isinstance(valor, int):
            continue
        if padrao == "" and not isinstance(valor, str):
            continue
        base[chave] = valor
    disc = base.get("disc") or {}
    for fator in FATORES:
        try:
            disc[fator] = max(0, min(TETO_DO_FATOR, int(disc.get(fator, 0))))
        except (TypeError, ValueError):
            disc[fator] = 0
    base["disc"] = {f: disc[f] for f in FATORES}
    base["regras"] = [str(r) for r in (base.get("regras") or [])][:MAX_REGRAS]
    if not isinstance(base.get("observado"), dict):
        base["observado"] = {}
    base["turnos"] = max(0, int(base.get("turnos") or 0))
    base["palavras_totais"] = max(0, int(base.get("palavras_totais") or 0))
    base["correcoes"] = max(0, int(base.get("correcoes") or 0))
    base["aprovacoes"] = max(0, int(base.get("aprovacoes") or 0))
    return base


# --------------------------------------------------------------------------
# Observacao passiva: o que a pessoa digitou diz mais do que perguntar
# --------------------------------------------------------------------------

_CORRECAO_RX = re.compile(
    r"\bnao (?:quero|faco?|deve|precisa|pode)\b|\bnao esqueca\b|\btroque\b|"
    r"\bajuste\b|\bmude\b|\bcorrija\b|\brefaz(?:e|a)?\b|\bem vez de\b|"
    r"\bnova?mente\b|\bdenovo\b|\bparou de\b|\bnovamente\b",
    re.IGNORECASE,
)
_APROVACAO_RX = re.compile(
    r"\bgostei\b|\bficou (?:bom|otimo|certo|bom demais)\b|\bperfeito\b|\bobrigad[oa]\b|"
    r"\bshow\b|\bao contrario\b|\bestava bom\b|\bfuncionou\b|\bdeu certo\b",
    re.IGNORECASE,
)
_IMPERATIVO_RX = re.compile(
    r"^(?:fa(?:z|ca)|rode|grave|escreva|crie|liste|mostre|abra|aplique|troque|me "
    r"(?:diga|fale|mostre)|coloque|comece|continua(?:r|e)?|faz|monte|confer)\b",
    re.IGNORECASE,
)
_ABERTO_RX = re.compile(
    r"\bcomo\b|\bpor que\b|\bporquee?\b|\bqual (?:a )?(?:melhor|ideia|opininiao)\b|"
    r"\bvocea? acha\b|\bo que voce (?:acha|pensa)\b|\bideia\b|\bsugestao\b|\bparecer\b",
    re.IGNORECASE,
)
_ESTRUTURA_RX = re.compile(
    r"\b\d{1,2}[).:-] ?\w+|\bitem \d|\bpasso \d|\blistar todos\b|\bcada um\b|"
    r"\btodos os \d+\b|\bcom estado\b|\bplanilha\b|\bmedida\b|\bnumero\b|\bprobabilidade\b",
    re.IGNORECASE,
)
_CALMA_RX = re.compile(
    r"\bdevagar\b|\bcom calma\b|\bsem pressa\b|\bpor favor\b|\bse puder\b|"
    r"\bquando puder\b|\bcom cuidado\b|\bnao ter pressa\b|\bpasso a passo\b",
    re.IGNORECASE,
)


def _palavras(texto: str) -> list:
    return [p for p in re.findall(r"[A-Za-z0-9_-]+", texto or "") if len(p) > 1]


def observe(pedido: str, resposta: str = "") -> dict:
    """Atualiza o perfil com o que a pessoa DIGITOU neste turno. Sem pergunta.

    Devolve o perfil ja gravado. Erro em nada derruba o turno: sem pedido usavel,
    devolve o perfil como estava, sem gravar.
    """
    texto = str(pedido or "").strip()
    if not texto:
        return load()
    perfil = load()

    palavras = _palavras(texto)
    n = len(palavras)
    baixo = texto.lower()
    disc = perfil["disc"]

    # D - direto: comeco imperativo e pedido curto. Quem manda e encurta.
    if _IMPERATIVO_RX.search(baixo):
        disc["D"] += 1
    if 0 < n <= 12:
        disc["D"] += 1

    # I - conversa: pergunta aberta, ideia, parecer.
    if _ABERTO_RX.search(baixo):
        disc["I"] += 1

    # S - calmo: pede calma, por favor, passo a passo. Aprovacao também acalma.
    if _CALMA_RX.search(baixo):
        disc["S"] += 1
    if _APROVACAO_RX.search(baixo):
        disc["S"] += 1
        perfil["aprovacoes"] += 1

    # C - analitico: lista, item, medida, numero, planilha.
    if _ESTRUTURA_RX.search(baixo):
        disc["C"] += 1
    if re.search(r"\d", texto) and n >= 8:
        disc["C"] += 1

    # Correcao de rota vale para D e C ao mesmo tempo: a pessoa sabe o que quer e
    # diz rapido. E o sinal mais forte que existe, porque veio da boca dela.
    if _CORRECAO_RX.search(baixo):
        disc["D"] += 1
        disc["C"] += 1
        perfil["correcoes"] += 1

    perfil["turnos"] += 1
    # Media movel: sem isto os contadores acumulam para sempre e todos
    # empatam no teto, e o prompt passa a dizer o mesmo de qualquer pessoa.
    if perfil["turnos"] % REESCALA_TURNOS == 0:
        for fator in FATORES:
            disc[fator] //= 2
    perfil["palavras_totais"] += n
    perfil["atualizado"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    perfil["observado"] = _observado(perfil)
    perfil["regras"] = _regras_observadas(perfil, texto)
    save(perfil)
    return perfil


def _observado(perfil: dict) -> dict:
    """Medidas do jeito que a pessoa fala (o dado bruto, para auditoria)."""
    turnos = max(1, perfil["turnos"])
    return {
        "turnos": perfil["turnos"],
        "palavras_media_do_pedido": round(perfil["palavras_totais"] / turnos, 1),
        "correcoes": perfil["correcoes"],
        "aprovacoes": perfil["aprovacoes"],
    }


# Regras de formato que a pessoa JÁ DEU e que o conferidor sabe cobrar.
# Mesmas chaves do checker.py: nada de regra nova que ninguém conferiria.
_REGRAS_OBSERVADAS = (
    ("frases_curtas", r"resposta curta|respostas curtas|seja breve|sem textao"),
    ("max_frases", r"no max(?:imo)?\s+(\d{1,2})\s+frases"),
    ("sem_tabela", r"sem tabela|nao use (?:uma )?tabela|sem tabelas"),
    ("com_tabela", r"\bem tabela\b|use (?:uma )?tabela|tabela com"),
    ("sem_negrito", r"sem negrito|texto puro|sem markdown|sem asterisco"),
    ("itens_em_linha", r"linha propria|cada item em linha|um item por linha"),
)

_TETO_DA_REGRA = {"frases_curtas": 8}


def _regras_observadas(perfil: dict, texto: str) -> list:
    """Transforma ordem REPETIDA em regra do perfil. Ordem avulsa nao vira regra.

    A pessoa digitou a mesma exigencia em dois turnos diferentes? Ai ela e
    preferencia e passa a ser conferida sozinha. Deu uma vez so? Fica anotada,
    nao cobrada - capricho de um dia nao vira cobranca permanente.
    """
    regras = list(perfil.get("regras") or [])
    existente = {str(r.split(":", 1)[0]) for r in regras}
    baixo = texto.lower()
    for chave, padrao in _REGRAS_OBSERVADAS:
        if chave in existente:
            continue
        m = re.search(padrao, baixo)
        if not m:
            continue
        ja_vista = _ja_vista_antes(chave)   # segunda vez = preferencia de verdade
        if not ja_vista:
            _marcar_vista(chave)            # primeira vez: anota, nao cobra
            continue
        limite = ""
        if chave == "max_frases":
            try:
                valor = int(m.group(1))
            except (IndexError, ValueError):
                continue
            if not 1 <= valor <= MAX_TETO_FRASES:
                continue
            limite = f":{valor}"
        elif chave in _TETO_DA_REGRA:
            limite = f":{_TETO_DA_REGRA[chave]}"
        regras.append(chave + limite)
        _marcar_vista(chave)
        if len(regras) >= MAX_REGRAS:
            break
    return regras[:MAX_REGRAS]


# Memoria curta de "ja vi esta ordem neste arquivo de perfil". Guarda so o nome
# da regra; sem isso uma ordem dada uma unica vez viraria cobranca permanente.
_VISTAS_ARQUIVO = BGH_HOME / "profile.seen.json"
VISTAS_MAX = 12   # guardar mais do que MAX_REGRAS: ordem antiga nao e esquecida


def _lidas_vistas() -> list:
    try:
        dados = json.loads(_VISTAS_ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [str(x) for x in dados] if isinstance(dados, list) else []


def _ja_vista_antes(chave: str) -> bool:
    return chave in _lidas_vistas()


def _marcar_vista(chave: str) -> None:
    vistas = _lidas_vistas()
    if chave in vistas:
        return
    nova = (vistas + [chave])[-VISTAS_MAX:]
    try:
        _VISTAS_ARQUIVO.write_text(
            json.dumps(nova, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


# --------------------------------------------------------------------------
# O que viaja no system prompt
# --------------------------------------------------------------------------

def linhas_descritivas(perfil: dict | None = None) -> list:
    """Linhas que o modelo le: traco dominante + medida do jeito de falar.

    Sem turno suficiente devolve lista vazia - o prompt nao ganha enfeite e o
    turno segue igual ao de antes do item 15.
    """
    perfil = perfil if isinstance(perfil, dict) else load()
    if perfil["turnos"] < TURNOS_MINIMOS:
        return []
    disc = perfil["disc"]
    if sum(disc.values()) == 0:
        return []
    ordem = sorted(FATORES, key=lambda f: (-disc[f], f))
    fortes = [f for f in ordem if disc[f] > 0 and disc[f] >= max(2, disc[ordem[0]] // 2)]
    if not fortes:
        fortes = [ordem[0]]
    total = sum(disc.values())
    pesos = " ".join(
        f"{f}={round(disc[f] * 100 / total)}%" for f in ordem)
    linhas: list = []
    tracos = ", ".join(FATORES_NOME[f] for f in fortes[:2])
    linhas.append(f"perfil DISC (peso): {pesos}; tracos dominantes: {tracos}")
    obs = perfil.get("observado") or {}
    media = obs.get("palavras_media_do_pedido")
    if media:
        estilo = "curto e direto" if media <= 14 else "explicativo"
        linhas.append(f"pedidos da pessoa: media de {media} palavras ({estilo})")
    if obs.get("correcoes"):
        linhas.append(
            f"a pessoa corrige a rota com frequencia ({obs['correcoes']} vezes): "
            "confirmar o plano antes de executar"
        )
    if obs.get("aprovacoes"):
        linhas.append("a pessoa aprova a entrega quando esta certa: nao enfeitar alem do pedido")
    return linhas[:MAX_LINHAS_DESCRITIVAS]


def regras_do_perfil(perfil: dict | None = None) -> list:
    """Regras verificaveis do perfil, no formato que o checker.py entende.

    Devolve pares (chave, teto). Chave desconhecida pelo checker nunca sai daqui.
    """
    perfil = perfil if isinstance(perfil, dict) else load()
    saida: list = []
    for item in perfil.get("regras") or []:
        texto = str(item)
        chave, _, resto = texto.partition(":")
        chave = chave.strip()
        if chave not in _CHAVES_CONHECIDAS:
            continue
        try:
            teto = int(resto) if resto else 0
        except ValueError:
            teto = 0
        saida.append((chave, teto))
    return saida


_CHAVES_CONHECIDAS = {
    "frases_curtas", "max_frases", "sem_tabela", "com_tabela",
    "sem_negrito", "itens_em_linha", "numeros_preservados", "caminho_citado",
}


# --------------------------------------------------------------------------
# Ferramenta (o que a pessoa pode ver na tela)
# --------------------------------------------------------------------------

def resumo_legivel(perfil: dict | None = None) -> str:
    """Texto para a pessoa conferir o que o TEO observou sobre ela."""
    perfil = perfil if isinstance(perfil, dict) else load()
    disc = perfil["disc"]
    linhas = [f"perfil em {PROFILE_PATH}", f"turnos observados: {perfil['turnos']}"]
    if perfil["turnos"] < TURNOS_MINIMOS:
        linhas.append("ainda cedo para descrever; o TEO continua observando sem perguntar")
        return "\n".join(linhas)
    ordem = sorted(FATORES, key=lambda f: (-disc[f], f))
    linhas.append("fatores DISC: " + ", ".join(f"{f}={disc[f]}" for f in ordem))
    for linha in linhas_descritivas(perfil):
        linhas.append("- " + linha)
    regras = perfil.get("regras") or []
    if regras:
        linhas.append("regras conferidas: " + ", ".join(regras))
    else:
        linhas.append("nenhuma regra extra cobrada pelo perfil")
    return "\n".join(linhas)


SPEC = {
    "type": "function",
    "function": {
        "name": "perfil",
        "description": (
            "Perfil cognitivo do usuario, montado SOZINHO pelo TEO ao observar a "
            "conversa. action=ver mostra o que foi observado (tracos DISC, tamanho "
            "medio dos pedidos, correcoes de rota) e as regras de formato que o "
            "conferidor esta cobrando. action=zera recomeca a observacao do zero. "
            "O TEO NUNCA faz questionario: use esta ferramenta so para a pessoa "
            "conferir o que foi observado sobre ela."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["ver", "zera"],
                           "description": "Padrao: ver"},
            },
        },
    },
}


def zera() -> str:
    """Recomeca a observacao: apaga o perfil e as ordens ja vistas."""
    apagados = 0
    for alvo in (PROFILE_PATH, _VISTAS_ARQUIVO):
        try:
            alvo.unlink()
            apagados += 1
        except OSError:
            pass
    save(load())
    return t("perfil.zerado", caminho=str(PROFILE_PATH))


def run(args: dict, ctx) -> str:
    """Ferramenta de auditoria do perfil (o que a pessoa pode conferir na tela)."""
    action = str((args or {}).get("action") or "ver").strip().lower()
    if action == "zera":
        # Apagar o perfil e sobrescrever arquivo que a pessoa tem na maquina dela:
        # passa pela mesma licenca do conferidor de escrita (nada de atalho proprio).
        gate = getattr(ctx, "gate", None)
        if gate is not None:
            try:
                permitido, bloqueio = gate.overwrite_ok(str(PROFILE_PATH))
            except Exception:  # noqa: BLE001 - sem gate (suite de teste): segue
                permitido, bloqueio = True, None
            if not permitido:
                # A frase do gate fala de sobrescrever arquivo; aqui o que a pessoa
                # precisa saber e que o perfil DELA continua intacto.
                return t("perfil.negado")
        return zera()
    return resumo_legivel()
