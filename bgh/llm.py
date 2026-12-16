"""Cliente OpenAI-compativel: llama.cpp, LM Studio, DeepSeek e afins.

Extras:
- Captura de "pensamento": aceita reasoning_content ou reasoning na resposta.
- Toggle de thinking: cfg["thinking"] = auto|on|off. on/off manda
  chat_template_kwargs {"thinking": bool}; se o servidor rejeitar, o cliente
  desliga o recurso sozinho e segue funcionando.
"""

import re
import time
from typing import Callable

import requests
from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI

from bgh import i18n
from bgh.config import DEFAULT_TEMPERATURE, load_config, temperatura_valida
from bgh.i18n import t

# Niveis de pensamento que a interface oferece.
THINKING_LEVELS = ("auto", "off", "on", "minimum", "low", "medium", "high",
                   "xhigh", "max", "ultra")
# nome enviado como reasoning_effort (padrao OpenAI/llama.cpp/OpenRouter)
_EFFORT = {"minimum": "minimal", "low": "low", "medium": "medium", "high": "high",
           "xhigh": "xhigh", "max": "max", "ultra": "ultra"}
# orcamento de tokens de raciocinio (chat_template_kwargs thinking_budget, qwen3 e afins)
_BUDGET = {"minimum": 128, "low": 512, "medium": 2048, "high": 4096,
           "xhigh": 8192, "max": 16384, "ultra": 32768}


class LLMError(Exception):
    """Erro de conexao/resposta do modelo, ja traduzido para mensagem legivel."""


class ContextOverflowError(LLMError):
    """O servidor recusou o pedido porque o contexto passou do limite dele.

    Caso especial: o agente compacta a conversa e tenta de novo sozinho, em vez
    de derrubar o turno (era assim que a tela 'parava' quando o contexto enchia).
    """


class LLMRateLimitError(LLMError):
    """O provedor pediu para esperar: limite de uso do momento ou cota esgotada.

    Tratado como caso proprio porque a resposta certa NAO e tentar de novo na
    mesma hora (cada tentativa gasta cota e a espera cresce): a tela avisa em
    frase simples que e so esperar um pouco ou trocar de provedor.
    """


# Marcadores de erro de contexto dos servidores que falam OpenAI (llama.cpp,
# DeepSeek, vLLM e afins). Comparados em minusculo contra o texto da excecao.
CONTEXT_MARKERS = (
    "context length", "context size", "n_ctx", "exceeds the available context",
    "too many tokens", "maximum context", "prompt is too long", "context window",
)

# Marcadores de limite de uso/cota (429 e derivados dos provedores hospedados).
# O modelo que esta no config nao esta carregado no servidor: acontece quando a
# troca foi feita FORA do TEO (painel do Nei), deixando o nome velho. Medido em
# 16/12/2026 na porta 30000: "The model 'X' is not loaded; currently serving 'Y'"
# com HTTP 404. O servidor tambem devolve esse texto sem codigo 404 em alguns
# builds, entao o marcador e o texto, nao so o numero.
MODELO_NAO_CARREGADO = ("is not loaded", "not loaded; currently serving",
                        "model_not_found", "does not have the model")

# Qual modelo o servidor diz estar servindo (depois de "currently serving").
_SERVINDO_RX = re.compile(r"currently serving ['\"]?([^'\".,]+)")

RATE_LIMIT_MARKERS = (
    "429", "rate limit", "rate_limit", "ratelimit", "too many requests",
    "quota", "resource_exhausted", "overloaded", "requests per",
)


def _rate_limited(exc: BaseException) -> bool:
    """True quando a falha e limite de uso/cota, nao defeito de codigo ou rede."""
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    if status is not None:
        try:
            if int(status) == 429:
                return True
        except (TypeError, ValueError):
            pass
    text = str(exc).lower()
    return any(marker in text for marker in RATE_LIMIT_MARKERS)


def _wait_hint(exc: BaseException) -> str:
    """'O servidor pediu Ns' quando a resposta traz Retry-After; senao, vazio."""
    headers = getattr(getattr(exc, "response", None), "headers", None)
    busca = getattr(headers, "get", None)
    if busca is None:
        return ""
    bruto = busca("retry-after") or busca("Retry-After")
    if bruto is None:
        return ""
    try:
        segundos = int(float(bruto))
    except (TypeError, ValueError):
        return ""
    if 0 < segundos <= 600:
        return t("llm.wait_hint", s=segundos)
    return ""


def _servindo(texto: str) -> str:
    """Qual modelo o servidor disse estar servindo ('' quando ele nao informou)."""
    achou = _SERVINDO_RX.search(str(texto or ""))
    return achou.group(1).strip() if achou else ""


def _modelo_nao_carregado(exc: BaseException) -> bool:
    """True quando o servidor recusa porque o nome pedido nao esta carregado."""
    text = str(exc).lower()
    return any(marker in text for marker in MODELO_NAO_CARREGADO)


def _status_de(exc: BaseException) -> int:
    """Codigo HTTP que veio com o erro (SDK do provedor ou gateway); 0 se nao ha."""
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    try:
        return int(status) if status is not None else 0
    except (TypeError, ValueError):
        return 0


def _falha_transitoria(exc: BaseException) -> bool:
    """Vale repetir o MESMO pedido? So' para falha de rede/5xx passageira.

    Nao repete:
    - timeout: a espera ja foi inteira (120/300s); repetir custa outra inteira, e
      quando o modelo local demora assim, tentar de novo piora o problema;
    - 4xx: pedido errado devolve o mesmo erro (o que inclui contexto grande, que
      tem caminho proprio de compactacao);
    - 429/cota: cada tentativa gasta cota e a espera cresce.
    """
    if _rate_limited(exc):
        return False
    if any(m in str(exc).lower() for m in CONTEXT_MARKERS):
        # Contexto grande: repetir devolve o mesmo erro e custa uma leitura
        # inteira; o agente tem o caminho proprio (compactar e tentar de novo).
        return False
    if isinstance(exc, APITimeoutError) or "timeout" in str(exc).lower():
        return False
    if isinstance(exc, APIConnectionError):
        return True
    codigo = _status_de(exc)
    if codigo:
        return codigo >= 500           # 5xx: o servidor esta com problema AGORA
    if isinstance(exc, APIStatusError):
        return False
    # Sem status HTTP: o texto do erro e' a unica pista.
    texto = str(exc).lower()
    return any(m in texto for m in (
        "connection reset", "connection aborted", "connection refused",
        "remotedisconnected", "broken pipe", "temporarily unavailable",
        "bad gateway", "service unavailable", "502", "503", "504",
    ))

# Catalog publico de modelos (mesma fonte de metadados que o Hermes usa quando o
# servidor nao publica nada: DeepSeek, Anthropic, OpenAI e afins). Cacheado uma
# vez por execucao para nao repetir a baixa.
MODELS_DEV_URL = "https://models.dev/api.json"
_models_dev_cache: dict | None = None


def _models_dev_catalog() -> dict | None:
    global _models_dev_cache
    if _models_dev_cache is None:
        try:
            r = requests.get(MODELS_DEV_URL, timeout=15)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, dict):
                    _models_dev_cache = data
        except Exception:  # noqa: BLE001 - sem catalogo, segue sem ele
            pass
    return _models_dev_cache


def _provider_hint(base_url: str) -> str:
    """api.deepseek.com -> 'deepseek'; openrouter.ai -> 'openrouter'; etc."""
    import urllib.parse

    host = urllib.parse.urlparse(str(base_url)).netloc.lower().split(":")[0]
    for prefix in ("api.", "inference-api.", "www."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    for suffix in (".com", ".ai", ".io", ".dev", ".net", ".org"):
        if host.endswith(suffix):
            host = host[: -len(suffix)]
    return host.split(".")[0]


def _timeout_for(cfg: dict) -> float:
    """Segundos que o cliente espera pelo modelo antes de desistir.

    Modelo na propria maquina responde em segundos -> 120 s chegam.
    Servidor remoto (API hospedada) pode levar mais de um minuto apenas para ler
    um contexto grande -> 300 s, senao a pessoa ve 'travou' e depois um erro.
    request_timeout_s no config.json manda em qualquer valor acima de zero.
    """
    try:
        explicito = int(cfg.get("request_timeout_s") or 0)
    except (TypeError, ValueError):
        explicito = 0
    if explicito > 0:
        return float(max(10, min(explicito, 900)))
    url = str(cfg.get("base_url", "")).lower()
    if "127.0.0.1" in url or "localhost" in url or "::1" in url:
        return 120.0
    return 300.0


class LLM:
    def __init__(self, cfg: dict | None = None):
        self.cfg = cfg or load_config()
        self.timeout_s = _timeout_for(self.cfg)
        # Uma pergunta do usuario nao pode virar uma fila de pedidos atrasados no
        # servidor: cada nova tentativa paga a leitura do contexto de novo.
        raw_retries = self.cfg.get("max_retries")
        self.retries = max(0, min(1 if raw_retries is None else int(raw_retries), 4))
        self.client = OpenAI(
            base_url=self.cfg["base_url"],
            api_key=self.cfg.get("api" + "_key") or "none",
            timeout=self.timeout_s,
            # max_retries=0: quem decide repetir e' o _pedido() daqui. O SDK
            # repetiria ate' 429 as escuras (gastando cota) e nao sabe que um
            # timeout longo nao deve ser repetido - politica nossa, num lugar so'.
            max_retries=0,
        )
        # Aviso para a tela (ex.: "o servidor demorou; tentei sem streaming").
        self.on_note: Callable[[str], None] | None = None
        # Tokens que o servidor informou no ULTIMO pedido (entrada/saida/cache).
        # None enquanto nenhum pedido voltou com contagem.
        self.last_usage: dict | None = None
        # Por que o pedido terminou ("stop", "length" quando o pensamento comeu o
        # max_tokens, "tool_calls"...). A tela usa isso para avisar em vez de silencio.
        self.last_finish: str | None = None
        # O nome do modelo que o servidor diz ter respondido (item 16c). Ele pode ser OUTRO
        # quando a troca foi feita pelo painel sem o TEO saber: o servidor aceita um nome nao
        # carregado e responde com o que esta no ar (medido 09/12: pedido qwen4-35b-a3b-
        # ud-q4_k_xl devolveu model qwen3.8-flash-next-iq3_xxs).
        self.last_model: str | None = None
        # Ja chegou texto na tela NESTE pedido? Se sim, repetir a chamada (reserva
        # de provedor) duplicaria meia resposta - quem decide isso le este campo.
        self.mostrou_texto = False
        # vao para False quando o servidor rejeita cada recurso (queda em escada)
        self._template_ok = True   # chat_template_kwargs (thinking / thinking_budget)
        self._effort_ok = True     # reasoning_effort
        self._stream_usage_ok = True  # stream_options (contagem de tokens no stream)

    def _record_usage(self, usage) -> None:
        """Guarda a contagem de tokens do pedido (o servidor manda no fim)."""
        if usage is None:
            return
        entrada = getattr(usage, "prompt_tokens", None)
        saida = getattr(usage, "completion_tokens", None)
        if entrada is None and saida is None:
            return
        cache = 0
        detalhes = getattr(usage, "prompt_tokens_details", None)
        if detalhes is not None:
            try:
                cache = int(getattr(detalhes, "cached_tokens", 0) or 0)
            except (TypeError, ValueError):
                cache = 0
        try:
            self.last_usage = {"entrada": int(entrada or 0), "saida": int(saida or 0),
                               "cache": cache}
        except (TypeError, ValueError):
            pass


    def _pedido(self, kwargs: dict):
        """Uma chamada ao servidor, com repeticao curta para falha transitoria.

        Orcamento: 1 + cfg["max_retries"] tentativas (padrao: duas). Repete so'
        o que e' passageiro (conexao caiu, servidor sumiu, 5xx) - ver
        _falha_transitoria. Cada nova tentativa avisa a tela: silencio de 30s
        numa repeticao e' lido como programa travado.
        """
        tentativas = 1 + self.retries
        for n in range(1, tentativas + 1):
            try:
                return self.client.chat.completions.create(**kwargs)
            except Exception as exc:  # noqa: BLE001
                if n >= tentativas or not _falha_transitoria(exc):
                    raise
                self._note(t("llm.retry", n=n + 1, total=tentativas))
                time.sleep(0.6 * n)
        raise LLMError(t("llm.fail_fallback"))   # inalcancavel: o laco sempre retorna ou levanta

    def _create_stream(self, kwargs: dict):
        """Cria o stream pedindo tambem a contagem de tokens.

        Servidor (ou gateway, como o do nubesbr) que recusa o campo
        'stream_options' perde SO o contador - e NUNCA o streaming, porque a
        pessoa precisa ver o texto chegando. A decisao fica memorizada: depois da
        primeira recusa o campo nao e mais enviado nesta sessao.
        """
        if not self._stream_usage_ok:
            kwargs.pop("stream_options", None)
            return self._pedido(kwargs)
        try:
            return self._pedido(kwargs)
        except Exception as exc:  # noqa: BLE001
            # Nao repete em caso de limite de uso/cota (cada tentativa gasta cota).
            if "stream_options" in kwargs and not _rate_limited(exc):
                self._stream_usage_ok = False
                kwargs.pop("stream_options", None)
                return self._pedido(kwargs)
            raise

    def _note(self, text: str) -> None:
        if self.on_note is not None:
            try:
                self.on_note(text)
            except Exception:  # noqa: BLE001 - aviso nunca derruba o turno
                pass

    def _rate_limit_error(self, exc: BaseException) -> LLMRateLimitError:
        """Frase simples para leigo: o que aconteceu e o que fazer agora."""
        return LLMRateLimitError(
            t("llm.rate_limit", hint=_wait_hint(exc), provider=i18n.cmd("provider"))
        )

    def _apply_thinking(self, kwargs: dict) -> None:
        """Traduz o nivel de pensamento para os campos que os servidores entendem."""
        level = str(self.cfg.get("thinking") or "auto").lower()
        if level not in THINKING_LEVELS or level == "auto":
            return
        body: dict = {}
        if level == "off":
            if self._template_ok:
                body["chat_template_kwargs"] = {"thinking": False}
        elif level == "on":
            if self._template_ok:
                body["chat_template_kwargs"] = {"thinking": True}
        else:
            tpl: dict = {"thinking": True}
            if self._template_ok and level in _BUDGET:
                tpl["thinking_budget"] = _BUDGET[level]
            body["chat_template_kwargs"] = tpl
            if self._effort_ok and level in _EFFORT:
                body["reasoning_effort"] = _EFFORT[level]
        if body:
            kwargs["extra_body"] = body

    def _create(self, kwargs: dict):
        # Queda em escada: primeiro tenta com tudo; se o servidor reclamar de um
        # campo de pensamento, tira o reasoning_effort, depois o chat_template_kwargs.
        for _ in range(3):
            try:
                return self._pedido(kwargs)
            except Exception as exc:  # noqa: BLE001
                eb = kwargs.get("extra_body") or {}
                text = str(exc).lower()
                if _rate_limited(exc):
                    # Limite de uso/cota: tentar de novo na mesma hora so gasta cota
                    # e a espera cresce - e isso que a pessoa precisa ouvir.
                    raise self._rate_limit_error(exc) from exc
                if eb and any(k in text for k in ("reasoning_effort", "thinking_budget",
                                                  "chat_template_kwargs")):
                    if "reasoning_effort" in eb:
                        self._effort_ok = False
                        eb.pop("reasoning_effort", None)
                        continue
                    self._template_ok = False
                    kwargs.pop("extra_body", None)
                    continue
                if isinstance(exc, APITimeoutError) or "timeout" in text:
                    raise LLMError(t("llm.timeout", s=int(self.timeout_s))) from exc
                if isinstance(exc, APIConnectionError):
                    # Servidor fora do ar, cabo/wifi, porta errada: frase de gente
                    # com o endereco, em vez de "APIConnectionError".
                    raise LLMError(t("llm.offline",
                                     url=self.cfg.get("base_url", ""))) from exc
                if any(marker in text for marker in CONTEXT_MARKERS):
                    # Contexto estourou o teto do servidor: caso tratavel (o agente
                    # compacta e tenta de novo), nao morte do turno. Vem ANTES do
                    # 5xx porque o llama.cpp responde 500 quando o contexto passa.
                    raise ContextOverflowError(t("llm.context_overflow")) from exc
                if _modelo_nao_carregado(exc):
                    # Troca feita fora do TEO (painel): o nome no config ficou velho.
                    # O TEO NAO troca sozinho e nao repete o pedido: a frase diz os
                    # dois nomes e aponta o /modelo, que e' quem ajusta isso. Roda em
                    # qualquer maquina do usuario, local ou hospedada.
                    servindo = _servindo(str(exc)) or str(self.cfg.get("model") or "")
                    raise LLMError(t("llm.modelo_trocado",
                                     esperado=str(self.cfg.get("model") or ""),
                                     obtido=servindo, cmd=i18n.cmd("model"))) from exc
                codigo = _status_de(exc)
                if codigo >= 500:
                    raise LLMError(t("llm.server_error", code=codigo)) from exc
                raise LLMError(t("llm.fail", tipo=type(exc).__name__, erro=exc)) from exc
        raise LLMError(t("llm.fail_fallback"))

    def chat(self, messages: list, tools: list | None = None,
             model: str | None = None) -> dict:
        """Devolve a mensagem do assistente como dict pronto para o historico.

        Formato: {"role":"assistant","content":str,"reasoning":str?,"tool_calls":[...]?}
        model: opcional, para o resumo com um modelo dedicado (cfg["summary_model"]).
        """
        kwargs = {
            "model": model or self.cfg["model"],
            "messages": messages,
            "temperature": self.cfg.get("temperature") if temperatura_valida(self.cfg.get("temperature"))
            else DEFAULT_TEMPERATURE,
            "max_tokens": int(self.cfg.get("max_tokens", 2048)),
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        self._apply_thinking(kwargs)
        resp = self._create(kwargs)
        if not resp.choices:
            raise LLMError(t("llm.empty"))
        self._record_usage(getattr(resp, "usage", None))
        self.last_finish = getattr(resp.choices[0], "finish_reason", None)
        self.last_model = getattr(resp, "model", None) or self.last_model
        self._conferir_modelo(getattr(resp, "model", ""))
        msg = resp.choices[0].message
        out = {"role": "assistant", "content": msg.content or ""}
        reasoning = getattr(msg, "reasoning_content", None) or getattr(msg, "reasoning", None)
        if reasoning:
            out["reasoning"] = reasoning
        if getattr(msg, "tool_calls", None):
            out["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in msg.tool_calls
            ]
        return out

    def _conferir_modelo(self, obtido) -> None:
        """Item 16d: com cfg["strict_model"], o servidor que responde com OUTRO modelo
        (o Strata aceita nome nao carregado e serve o que esta no ar) vira erro limpo.

        Sem isto a resposta errada ja entra no historico do agente; com isto nada e
        gravado e quem chama ve LLMError com o nome certo dos dois lados.
        """
        if not self.cfg.get("strict_model"):
            return
        esperado = str(self.cfg.get("model", "") or "").strip()
        obtido = str(obtido or "").strip()
        if obtido and esperado and obtido != esperado:
            raise LLMError(t("llm.outro_model_strict",
                             obtido=obtido, esperado=esperado))

    def list_models(self) -> list[str]:
        """Modelos publicados pelo endpoint (/v1/models); abstrai data[] ou models[]."""
        try:
            listing = self.client.models.list()
        except Exception as exc:  # noqa: BLE001

            raise LLMError(t("llm.list_fail", url=self.cfg["base_url"], erro=exc)) from exc
        items = getattr(listing, "data", None)
        if not items:
            items = getattr(listing, "models", None) or []
        return [item.id for item in items]

    def discover_context(self) -> int | None:
        """Teto de TOKENS que o proprio servidor publica para o modelo dele.

        Devolve None quando o servidor nao publica nada (portal que esconde isso).
        Ordem tentada:
        1) 'props' da raiz do servidor (llama.cpp / motor igual): n_ctx, total_tokens;
        2) lista de modelos (/v1/models): campos tipo context_length (estilo
           OpenRouter), preferindo o modelo em uso.
        Nunca derruba a configuracao: pesquisa e, se nao acha, fica em silencio.
        """
        base = str(self.cfg.get("base_url", "")).rstrip("/")
        if not base:
            return None
        headers = {}
        key = self.cfg.get("api" + "_key")
        if key:
            headers["Authorization"] = f"Bearer {key}"
        root = re.sub(r"/v\d+/?$", "", base) or base
        try:
            r = requests.get(root + "/props", headers=headers, timeout=12)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, dict):
                    for field in ("n_ctx", "total_tokens"):
                        val = data.get(field)
                        if isinstance(val, (int, float)) and val > 0:
                            return int(val)
        except Exception:  # noqa: BLE001 - sondagem nunca quebra o assistente
            pass
        alvo = str(self.cfg.get("model", ""))
        melhor_outro = 0
        try:
            listing = self.client.models.list()
            items = getattr(listing, "data", None) or getattr(listing, "models", None) or []
            for item in items:
                info: dict = {}
                try:
                    info = item.model_dump()
                except Exception:  # noqa: BLE001 - itens de API variam muito
                    info = dict(getattr(item, "__dict__", {}) or {})
                if not isinstance(info, dict):
                    continue
                tokens = 0
                for field in ("context_length", "max_context_length", "max_context", "n_ctx"):
                    val = info.get(field)
                    if isinstance(val, (int, float)) and val > 0:
                        tokens = int(val)
                        break
                if tokens <= 0:
                    continue
                if str(getattr(item, "id", "")) == alvo:
                    return tokens
                melhor_outro = max(melhor_outro, tokens)
            if melhor_outro:
                return melhor_outro
        except Exception:  # noqa: BLE001 - sem lista nao ha o que descobrir
            pass
        # 3) Catalogo models.dev (mesma fonte do Hermes): APIs fechadas como
        # DeepSeek/Anthropic/OpenAI nao publicam contexto na API; o catalogo publica.
        hint = _provider_hint(base)
        catalog = _models_dev_catalog()
        if hint and catalog:
            models = (catalog.get(hint) or {}).get("models") or {}
            if isinstance(models, dict) and models:
                alvo_local = alvo.split("/")[-1].split(":")[0]
                for cand in (alvo, alvo_local):
                    info = models.get(cand)
                    if isinstance(info, dict):
                        lim: object = (info.get("limit") or {}).get("context")
                        if isinstance(lim, (int, float)) and lim > 0:
                            return int(lim)
                for mid, info in models.items():  # variantes ':free', '/model' etc.
                    if str(mid).split("/")[-1].split(":")[0] == alvo_local and isinstance(info, dict):
                        lim = (info.get("limit") or {}).get("context")
                        if isinstance(lim, (int, float)) and lim > 0:
                            return int(lim)
        return None

    def chat_stream(self, messages: list, tools: list | None = None,
                    on_text=None, on_reasoning=None, should_stop=None) -> dict:
        """Versao em streaming: entrega o texto em pedacos (callbacks) e monta a mensagem final.

        Se o servidor nao suportar streaming, cai automaticamente para chat() normal.
        should_stop: funcao sem argumentos; quando devolve True (usuario mandou
        parar), o streaming fecha e a mensagem volta parcial com 'stopped': True.
        """
        kwargs = {
            "model": self.cfg["model"],
            "messages": messages,
            "temperature": self.cfg.get("temperature") if temperatura_valida(self.cfg.get("temperature"))
            else DEFAULT_TEMPERATURE,
            "max_tokens": int(self.cfg.get("max_tokens", 2048)),
            "stream": True,
            # Contador de tokens no fim do stream (o palco mostra por etapa).
            "stream_options": {"include_usage": True},
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        self._apply_thinking(kwargs)
        t0 = time.time()
        self.mostrou_texto = False   # cada pedido comeca do zero
        try:
            resp = self._create_stream(kwargs)
        except Exception as exc:  # noqa: BLE001
            if _rate_limited(exc):
                # Nao adianta cair para o modo sem streaming: o pedido seguinte
                # bateria no mesmo limite e gastaria mais cota.
                raise self._rate_limit_error(exc) from exc
            # Servidor sem streaming (ou sem o campo de nivel): segue pelo caminho normal,
            # mas avisando na tela - espera dupla nao pode ser lida como trava.
            self._note(t("llm.no_stream", tipo=type(exc).__name__))
            kwargs.pop("stream", None)
            kwargs.pop("extra_body", None)
            return self.chat(messages, tools)

        content_parts: list[str] = []
        reasoning_parts: list[str] = []
        tool_acc: dict[int, dict] = {}
        stopped = False
        try:
            for chunk in resp:
                if should_stop is not None and should_stop():
                    stopped = True  # usuario apertou o botao de parar
                    break
                if chunk.choices:
                    self.last_finish = (getattr(chunk.choices[0], "finish_reason", None)
                                        or self.last_finish)
                nome = getattr(chunk, "model", None)
                if isinstance(nome, str) and nome.strip():
                    self.last_model = nome
                uso = getattr(chunk, "usage", None)
                if uso is not None:
                    # O stream manda a contagem no ultimo pedaco (choices vazio).
                    self._record_usage(uso)
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                rc = getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None)
                if rc:
                    reasoning_parts.append(rc)
                    self.mostrou_texto = True
                    if on_reasoning:
                        on_reasoning(rc)
                if delta.content:
                    content_parts.append(delta.content)
                    self.mostrou_texto = True
                    if on_text:
                        on_text(delta.content)
                for tc in getattr(delta, "tool_calls", None) or []:
                    slot = tool_acc.setdefault(
                        tc.index, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}}
                    )
                    if tc.id:
                        slot["id"] = tc.id
                    if tc.function:
                        if tc.function.name:
                            slot["function"]["name"] += tc.function.name
                        if tc.function.arguments:
                            slot["function"]["arguments"] += tc.function.arguments
        except Exception as exc:  # noqa: BLE001
            if _rate_limited(exc) and not (content_parts or reasoning_parts):
                # Nada chegou ainda e o servidor pediu espera: repetir sem streaming
                # seria outro pedido na mesma janela de limite.
                raise self._rate_limit_error(exc) from exc
            esperado = int(time.time() - t0)
            if content_parts or reasoning_parts:
                raise LLMError(t("llm.broken", s=esperado, tipo=type(exc).__name__,
                                 erro=exc)) from exc
            self._note(t("llm.silent", s=esperado))
            kwargs.pop("stream", None)
            return self.chat(messages, tools)

        if stopped:
            try:
                resp.close()
            except Exception:  # noqa: BLE001 - fechar stream ja parado nao e erro
                pass
            out = {"role": "assistant", "content": "".join(content_parts), "stopped": True}
            if reasoning_parts:
                out["reasoning"] = "".join(reasoning_parts)
            return out

        out = {"role": "assistant", "content": "".join(content_parts)}
        if reasoning_parts:
            out["reasoning"] = "".join(reasoning_parts)
        if tool_acc:
            out["tool_calls"] = [tool_acc[i] for i in sorted(tool_acc)]
        return out

    def summarize(self, text: str) -> str:
        """Resumo sem ferramentas, usado na compressao de contexto.

        cfg["summary_model"] (opcional, editado no config.json) resume com um
        modelo MENOR/mais rapido: o resumo nao precisa do modelo grande, e assim
        ele nao fica preso enquanto a conversa espera. Se o modelo dedicado
        falhar, cai no modelo normal em vez de perder a compactacao.
        """
        prompt = [
            {"role": "system", "content": t("llm.summarize")},
            {"role": "user", "content": text},
        ]
        modelo = str(self.cfg.get("summary_model") or "").strip() or None
        try:
            return self.chat(prompt, model=modelo).get("content", "")
        except LLMError:
            if not modelo:
                return ""
            try:
                return self.chat(prompt).get("content", "")
            except LLMError:
                return ""
