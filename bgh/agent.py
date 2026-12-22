"""Loop do agente: mensagens -> chamadas de ferramenta -> resultados -> resposta final.

Inclui compressao de contexto (resumo automatico quando passa do orcamento) e
persistencia da conversa em ~/.bgh/session.json (retoma de onde parou).
"""

import datetime
import json
import re
import threading
from pathlib import Path
from typing import Callable

from . import i18n
from .approvals import Gate
from .config import SESSION_FILE, SESSOES_DIR, SESSOES_MAX
from .llm import ContextOverflowError, LLM, LLMError
from .i18n import t
from .prompts import build_system_prompt
from .tools import ToolBox
from .tools.memory import load_lines, relevant as memorias_relevantes
from . import checker
from .tools.skills import discover, index_lines
from .tools import perfil

# Chaves que o conferidor sabe conferir, com o tipo de conserto de cada uma.
_TIPO_DAS_REGRAS = {chave: tipo for chave, tipo, _padrao, _teto in checker.DETECTORES}

# Mensagem mostrada/quando o usuario manda parar (botao CTRL+C / ESC na UI).
STOPPED_NOTE = "(parei a resposta, como voce pediu)"

# Sinais de que o provedor recusou a IMAGEM (modelo sem visao).
VISION_MARKERS = ("image", "vision", "multimodal", "image_url", "media type",
                  "content type")

# Teto de fotos por turno: cada uma vira base64 no pedido (33% maior) e o
# contexto do modelo local e curto. Acima disso a tela avisa que ficaram de fora.
MAX_IMAGENS = 4

# Linha que uma FERRAMENTA usa para dizer "olhei e tirei este print". O resultado
# de ferramenta nao carrega imagem (servidor local recusa): o agent le esta marca
# e manda o print como mensagem do usuario, que e o unico jeito que funciona em
# qualquer provedor. Usada pelo ver_pagina (bgh/tools/pagina.py).
MARCA_IMAGEM = "IMAGEM: "
# Prints por rodada: dois bastam para "gerou, abriu, olhou" e nao incham o contexto.
MAX_PRINTS_RODADA = 2


def _resumo_de_feitos(ok_sigs: set[str], maximo: int = 5) -> str:
    """Lista curta e legivel das chamadas que JA deram certo nesta rodada de ferramentas.

    Vai junto do aviso de LOOP para o modelo mudar de rota em vez de repetir. Sem isso ele
    ve so uma negacao e tenta a mesma coisa de novo. Nome + argumento truncado: nada de
    despejar o historico inteiro na tela nem no contexto.
    """
    itens = []
    for assinatura in list(ok_sigs)[-maximo:]:
        nome, _, resto = assinatura.partition("|")
        itens.append(f"{nome}({resto[:70]})")
    return "; ".join(itens) if itens else "(nenhuma outra chamada deu certo ainda)"


def _slug(texto: str) -> str:
    """Pedaco de nome de arquivo a partir do assunto da conversa (ASCII, curto)."""
    limpo = re.sub(r"[^a-zA-Z0-9]+", "-", str(texto or "")).strip("-").lower()
    return limpo[:40].strip("-") or "sessao"


def _data_do_nome(nome: str) -> str:
    """'2026-11-27_143210-assunto' -> '27/11/2026 14:32'.

    O nome do arquivo de sessao E' a assinatura (data + hora + assunto); nao
    existe campo separado para envelhecer nem para ficar fora de sincronia.
    """
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})_(\d{2})(\d{2})(\d{2})", nome)
    if not m:
        return nome
    ano, mes, dia, hora, minuto = m.group(1, 2, 3, 4, 5)
    return f"{dia}/{mes}/{ano} {hora}:{minuto}"


def _imagens_do_resultado(resultado: str) -> list[str]:
    """Caminhos de print que uma ferramenta devolveu, na ordem."""
    achados: list[str] = []
    for linha in str(resultado or "").splitlines():
        if not linha.startswith(MARCA_IMAGEM):
            continue
        caminho = linha[len(MARCA_IMAGEM):].strip()
        try:
            if caminho and Path(caminho).is_file():
                achados.append(caminho)
        except OSError:
            continue
    return achados


def _parece_falta_de_visao(exc: BaseException) -> bool:
    texto = str(exc).lower()
    return any(marcador in texto for marcador in VISION_MARKERS)


class Agent:
    def __init__(self, cfg: dict, llm: LLM, gate: Gate, on_event=None):
        self.cfg = cfg
        self.llm = llm
        self.gate = gate
        self.on_event = on_event  # callback(nome_ferramenta, resumo) para exibir atividade
        self.last_reasoning: list[str] = []
        self.last_compressed = False
        self.last_streamed = False
        # Conferidor de formato (item 8): o que foi checado e o que foi consertado
        # no texto final deste turno (a tela usa isto para avisar a pessoa).
        self.last_check: dict | None = None
        # Reserva de provedor: cliente principal guardado quando a troca acontece,
        # para voltar no turno seguinte (a reserva nao "gruda" na conversa).
        self._llm_principal: LLM | None = None
        self._reserva_usada = False
        # Compactacao que ja tentou e nao baixou o suficiente neste turno: repetir
        # seria uma chamada de modelo por rodada sem ganho (ver _compress_if_needed).
        self._compactacao_travada = False
        # Aviso ao modelo no % do teto: sai uma vez por turno (ver _aviso_orcamento).
        self._aviso_teto_dado = False
        # Tokens que o servidor informou no ultimo pedido (o palco mostra por etapa).
        self.last_usage: dict | None = None
        self.on_usage: Callable[[dict | None], None] | None = None
        self.on_text_delta = None      # callback(pedaco_de_texto) para streaming na UI
        self.on_reasoning_delta = None # callback(pedaco_de_pensamento)
        # Avisos do proprio agente (compactando, estouro de contexto) viram linha na tela.
        self.on_note: Callable[[str], None] | None = None
        # Cada chamada do modelo comeca um bloco novo na UI (reset de cabecalhos).
        self.on_round_start: Callable[[], None] | None = None
        # Mensagem do usuario digitada NO MEIO do processamento (estilo Hermes):
        # chega agora, sera entregue ao modelo na proxima fronteira de rodada.
        self.steer_queue: list[str] = []
        self._steer_lock = threading.Lock()
        # True quando um steer foi injetado e a proxima chamada do modelo ainda
        # nao foi feita: a rede de seguranca do fechamento (ver _call_model loop)
        # usa isto para nao fechar o turno apos uma resposta curta.
        self._steer_aguardando = False
        # Botao de parar: a UI seta este evento e o agente interrompe streaming,
        # ferramentas e rodadas na hora (igual ao CTRL+C do Hermes).
        self.stop_event = threading.Event()
        self.tools = ToolBox(cfg, gate, stop_event=self.stop_event)
        # O historico salvo e lido ANTES do prompt: o ultimo pedido da conversa
        # escolhida diz QUEL memorias antigas continuam valendo (item 4).
        historico = self._ler_historico()
        self.messages = [self._system_message(self._ultimo_pedido(historico))]
        self.messages.extend(historico)

    @staticmethod
    def _ler_historico() -> list:
        """Conversa salva (lista vazia se nao existe ou esta corrompida)."""
        if not SESSION_FILE.exists():
            return []
        try:
            history = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []   # sessao corrompida: comeca limpa, sem quebrar o chat
        return history if isinstance(history, list) else []

    @staticmethod
    def _ultimo_pedido(mensagens: list) -> str:
        """Ultima mensagem de usuario salva: o assunto que reabre a conversa."""
        for mensagem in reversed(mensagens):
            if isinstance(mensagem, dict) and mensagem.get("role") == "user":
                texto = mensagem.get("content")
                if isinstance(texto, str) and texto.strip():
                    return texto
        return ""

    def _load_session(self) -> None:
        """Mantido por compatibilidade: hoje o historico entra no __init__."""
        extra = self._ler_historico()
        if extra:
            self.messages.extend(extra)

    def _system_message(self, pedido: str = "") -> dict:
        """Prompt do sistema no idioma atual (tambem e o que /lingua refaz).

        Guarda quais linhas de memoria entraram AQUI: o bloco que viaja com cada
        pedido (ver `_memorias_do_pedido`) nao repete o que ja esta no prompt.
        """
        skills = discover()
        # Item 4: o bloco fixo nao e' mais so as mais recentes - sao 30 recentes
        # mais ate 10 escolhidas pelo assunto do ultimo pedido, e o teto de
        # caracteres solta primeiro a recente menos util.
        linhas_user = load_lines("user", pedido=pedido or None)
        linhas_note = load_lines("note", pedido=pedido or None)
        self._mem_no_prompt = set(linhas_user) | set(linhas_note)
        # Item 15: o perfil cognitivo observado (sem questionario) entra junto do
        # prompt fixo. Sem turno suficiente, devolve lista vazia e nada muda.
        try:
            linhas_perfil = perfil.linhas_descritivas()
        except Exception:  # noqa: BLE001 - perfil e apoio, nunca derruba a abertura
            linhas_perfil = []
        return {
            "role": "system",
            "content": build_system_prompt(
                linhas_user, linhas_note, index_lines(skills),
                perfil_lines=linhas_perfil,
            ),
        }

    def _memorias_do_pedido(self, pedido: str) -> list[str]:
        """Linhas da memoria permanente que combinam com ESTE pedido.

        Vao no texto do usuario (e nao no prompt do sistema) pelo mesmo motivo da
        linha de data: mexer no prompt a cada turno jogaria fora o cache de
        contexto do servidor. Sem memoria parecida, devolve lista vazia - o
        pedido nao ganha enfeite.
        """
        try:
            return memorias_relevantes(
                pedido, ja_no_prompt=getattr(self, "_mem_no_prompt", set()))
        except Exception:  # noqa: BLE001 - memoria e' apoio, nunca derruba o turno
            return []

    def refresh_prompt(self) -> None:
        """Refaz o pedido ao modelo depois de trocar o idioma (comando /lingua)."""
        if self.messages and self.messages[0].get("role") == "system":
            self.messages[0]["content"] = self._system_message()["content"]
        else:
            self.messages.insert(0, self._system_message())

    # ----- mensagens com imagem (visao) ---------------------------------------
    @staticmethod
    def _texto_de(mensagem: dict) -> str:
        """Texto puro da mensagem (ignora pedacos de imagem)."""
        conteudo = mensagem.get("content")
        if isinstance(conteudo, str):
            return conteudo
        partes = []
        for parte in conteudo or []:
            if isinstance(parte, dict) and parte.get("type") == "text":
                partes.append(str(parte.get("text", "")))
        return "\n".join(partes)

    @staticmethod
    def _sem_imagem(mensagem: dict) -> dict:
        """Copia da mensagem com as imagens trocadas por marcador de texto.

        Usado ao salvar a sessao e ao medir o contexto: base64 de foto nao pode
        entrar no session.json (ficaria com megabytes) nem inflar o medidor.
        """
        conteudo = mensagem.get("content")
        if not isinstance(conteudo, list):
            return mensagem
        partes = []
        for parte in conteudo:
            if isinstance(parte, dict) and parte.get("type") == "image_url":
                partes.append({"type": "text", "text": "[imagem anexada nesta conversa]"})
            else:
                partes.append(parte)
        if all(isinstance(p, dict) and p.get("type") == "text" for p in partes):
            # so texto: volta a ser string (todo servidor aceita; e o session.json fica limpo)
            return {**mensagem, "content": "\n".join(str(p.get("text", "")) for p in partes)}
        return {**mensagem, "content": partes}

    def _chave_visao(self) -> str:
        return f"{self.cfg.get('base_url', '')}|{self.cfg.get('model', '')}"

    def _anexar_imagem(self, user_text: str, caminho: str) -> None:
        """Mensagem do usuario com UMA foto (chamada antiga, mantida)."""
        self._anexar_imagens(user_text, [caminho])

    def _anexar_imagens(self, user_text: str, caminhos: list) -> None:
        """Mensagem do usuario com as fotos anexadas (clipe da tela ou '@').

        Cada foto e uma parte 'image_url' na MESMA mensagem: assim o modelo ve
        todas juntas e o historico continua com um turno so. O que nao puder ir
        (arquivo grande, formato estranho) vira aviso na tela - nunca some calado.
        """
        from .tools.files import image_data_url

        caminhos = [c for c in (caminhos or []) if c]
        bloqueados = self.cfg.get("vision_blocklist") or []
        if isinstance(bloqueados, list) and self._chave_visao() in bloqueados:
            # Este modelo ja recusou imagem antes: decide ANTES e avisa, em vez de
            # mandar de novo e tomar outro 400.
            self._note(t("agent.vision_blocked", model=i18n.cmd("model")))
            self.messages.append({"role": "user", "content": user_text})
            return
        partes: list[dict] = [{"type": "text", "text": user_text}]
        for caminho in caminhos[:MAX_IMAGENS]:
            url, _tamanho, erro = image_data_url(caminho)
            if not url:
                self._note(erro or t("agent.image_fail"))
                continue
            partes.append({"type": "image_url", "image_url": {"url": url}})
        if len(caminhos) > MAX_IMAGENS:
            self._note(t("agent.image_more", n=len(caminhos) - MAX_IMAGENS))
        if len(partes) == 1:
            self.messages.append({"role": "user", "content": user_text})
            return
        self.messages.append({"role": "user", "content": partes})

    def _tem_imagem(self) -> bool:
        for m in self.messages:
            c = m.get("content")
            if isinstance(c, list) and any(
                    isinstance(p, dict) and p.get("type") == "image_url" for p in c):
                return True
        return False

    def _tirar_imagem(self) -> bool:
        """Remove a imagem da mensagem (provedor sem visao): mantem o texto."""
        for m in reversed(self.messages):
            if m.get("role") == "user" and isinstance(m.get("content"), list):
                m["content"] = self._texto_de(m)
                return True
        return False

    # ----- sessao -------------------------------------------------------------
    def _load_session(self) -> None:
        if not SESSION_FILE.exists():
            return
        try:
            history = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
            if isinstance(history, list):
                self.messages.extend(history)
        except (json.JSONDecodeError, OSError):
            pass  # sessao corrompida: comeca limpa, sem quebrar o chat

    def _save_session(self) -> None:
        try:
            SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
            historico = [self._sem_imagem(m) for m in self.messages[1:]]
            SESSION_FILE.write_text(
                json.dumps(historico, ensure_ascii=False), encoding="utf-8"
            )
        except OSError:
            pass

    def new_session(self) -> Path | None:
        """Zera a conversa GUARDANDO a anterior em ~/.bgh/sessoes/.

        Devolve o caminho da conversa guardada (None quando nao havia nada para
        guardar). Antes, /nova apagava o session.json: a conversa de ontem ia
        embora sem volta. Agora ela fica na lista do /sessoes e o /abrir <numero>
        retoma de onde parou.
        """
        guardada = self._arquivar_atual()
        self.messages = [self._system_message()]
        self.gate.session_rules.clear()
        self.last_compressed = False   # aviso 'compactado' nao pode sobreviver ao zerar a conversa
        if SESSION_FILE.exists():
            SESSION_FILE.unlink()
        return guardada

    # ----- sessoes guardadas --------------------------------------------------
    @classmethod
    def _titulo(cls, mensagens: list) -> str:
        """Assunto da conversa: a primeira pergunta da pessoa, em uma linha curta.

        A linha (AGORA: ...) que viaja junto do pedido nao e' assunto: ela sai
        do titulo (ultima linha em parenteses).
        """
        for m in mensagens:
            if not isinstance(m, dict) or m.get("role") != "user":
                continue
            linhas = [ln for ln in cls._texto_de(m).splitlines() if ln.strip()]
            if linhas and linhas[-1].startswith("(") and linhas[-1].endswith(")"):
                linhas.pop()
            texto = " ".join(" ".join(linhas).split())
            if not texto:
                continue
            return texto if len(texto) <= 60 else texto[:57].rstrip() + "..."
        return t("cmd.sessions.untitled")

    def _arquivar_atual(self) -> Path | None:
        """Copia a conversa ATUAL para ~/.bgh/sessoes/ antes de zerar ou trocar.

        None quando a sessao so' tem o prompt de sistema (nao cria arquivo vazio).
        """
        corpo = [self._sem_imagem(m) for m in self.messages[1:]]
        if not corpo:
            return None
        try:
            SESSOES_DIR.mkdir(parents=True, exist_ok=True)
            quando = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
            assunto = _slug(self._titulo(corpo))
            alvo = SESSOES_DIR / f"{quando}-{assunto}.json"
            # Duas sessoes no mesmo segundo (teste, /nova em sequencia): nao
            # sobrescreve uma conversa com a outra.
            n = 2
            while alvo.exists():
                alvo = SESSOES_DIR / f"{quando}-{assunto}-{n}.json"
                n += 1
            alvo.write_text(json.dumps(corpo, ensure_ascii=False), encoding="utf-8")
            self._podar_sessoes()
            return alvo
        except OSError:
            return None

    @staticmethod
    def _podar_sessoes() -> None:
        """Mantem no maximo SESSOES_MAX conversas guardadas (apaga as mais velhas)."""
        try:
            arquivos = sorted(SESSOES_DIR.glob("*.json"))
        except OSError:
            return
        for velho in arquivos[:max(0, len(arquivos) - SESSOES_MAX)]:
            try:
                velho.unlink()
            except OSError:
                pass

    def sessoes_guardadas(self) -> list[dict]:
        """Conversas guardadas, da mais recente para a mais antiga.

        Cada item: {"n": 1, "caminho": Path, "data": "27/11/2026 14:32",
        "titulo": "...", "msgs": 12}. A tela so' desenha: a ordem e o numero saem
        daqui, para TUI e navegador mostrarem a mesma lista.
        """
        saida: list[dict] = []
        try:
            arquivos = sorted(SESSOES_DIR.glob("*.json"), reverse=True)
        except OSError:
            return saida
        for n, caminho in enumerate(arquivos, start=1):
            try:
                corpo = json.loads(caminho.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            if not isinstance(corpo, list) or not corpo:
                continue
            saida.append({"n": n, "caminho": caminho,
                          "data": _data_do_nome(caminho.stem),
                          "titulo": self._titulo(corpo),
                          # +1 = o prompt do sistema, que o medidor do rodape
                          # tambem conta: os dois numeros na tela batem.
                          "msgs": len(corpo) + 1})
        return saida

    def abrir_sessao(self, n: int) -> dict | None:
        """Troca a conversa atual por uma guardada; a atual tambem fica guardada.

        Devolve o item aberto (com data e assunto) ou None quando o numero nao
        existe/o arquivo esta corrompido. A sessao aberta SAI da lista: enquanto
        estiver aberta ela e' a conversa atual, e volta para a lista no proximo
        /nova (sem duplicar arquivo).
        """
        guardadas = self.sessoes_guardadas()
        if not (1 <= int(n) <= len(guardadas)):
            return None
        alvo = guardadas[int(n) - 1]
        try:
            corpo = json.loads(Path(alvo["caminho"]).read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
        if not isinstance(corpo, list):
            return None
        self._arquivar_atual()
        self.messages = [self.messages[0]] + [m for m in corpo if isinstance(m, dict)]
        self.gate.session_rules.clear()
        self.last_compressed = False
        self._save_session()
        try:
            Path(alvo["caminho"]).unlink()
        except OSError:
            pass
        return alvo

    # ----- turno --------------------------------------------------------------
    def run_turn(self, user_text: str, imagem: str | None = None,
                 imagens: list | None = None) -> str:
        # Data/hora do pedido vai JUNTO do texto da pessoa (uma linha no fim).
        # O prompt do sistema e' montado uma vez por sessao e envelhece; reescrever
        # a mensagem[0] a cada turno jogaria fora o cache de contexto do servidor
        # (no llama.cpp, reprocessar o historico inteiro a cada rodada). A mensagem
        # da pessoa ja muda em cada turno: a data vai de graca nela.
        # Mesma ideia para a memoria: o que combina com ESTE pedido viaja junto,
        # entao uma preferencia antiga volta quando o assunto aparece.
        # Item 16b: se o turno anterior fechou SEM texto nas duas tentativas, o
        # pedido ficou guardado em config.pending_retry. Ele entra sozinho na fila
        # deste turno (a pessoa nao precisa digitar 'continue') e some do config
        # para nao repetir para sempre.
        pendente = str(self.cfg.pop("pending_retry", "") or "").strip()
        if pendente and not user_text.strip():
            user_text = pendente
        elif pendente:
            self._note(t("agent.pendente_ignorado"))
        extras = [t("agent.now_line", quando=i18n.when_now())]
        if self.cfg.get("canal_sem_tela"):
            extras.append(t("agent.sem_tela"))
        lembretes = self._memorias_do_pedido(user_text)
        # Guardadas: o conferidor usa as MESMAS memorias para descobrir regra de
        # formato que a pessoa deu em outro dia ("sem tabela", "respostas curtas").
        self._memorias_do_ultimo_turno = list(lembretes)
        if lembretes:
            extras.append(t("agent.mem_block", itens=" | ".join(lembretes)))
        # Guarda o pedido LITERAL do turno: a compactacao poe ele na frente do
        # resumo, senao o objetivo da pessoa era o primeiro dado a virar adjetivo.
        self._pedido_do_turno = user_text
        # Item 15: observar sem perguntar. O que a pessoa digitou neste turno
        # atualiza o perfil cognitivo dela (DISC + jeito de falar). Nada de
        # questionario: aqui so le o que ela ja disse por conta propria.
        try:
            self._perfil_do_turno = perfil.observe(user_text)
        except Exception:  # noqa: BLE001 - perfil e apoio, nunca derruba o turno
            self._perfil_do_turno = None
        user_text = user_text + "\n\n" + "\n".join(extras)
        self.last_reasoning = []
        self.last_compressed = False
        self.last_empty = False   # turno que acabou sem texto (ver _retry_sem_texto)
        self._compactacao_travada = False   # cada turno tenta compactar de novo
        self._aviso_teto_dado = False       # aviso de orcamento ao modelo (uma vez)
        self.stop_event.clear()
        self._voltar_ao_principal()   # turno novo: a reserva do turno anterior nao gruda
        fotos = [c for c in (imagens or []) if c]
        if imagem:
            fotos.insert(0, imagem)
        if fotos:
            # Conversa longa + foto = o servidor local pode DESCARTAR a imagem em
            # silencio (o modelo entao responde "nao chegou imagem"). Abrir espaco
            # antes de enviar e o que evita esse susto.
            self._abrir_espaco_para_imagem()
            self._anexar_imagens(user_text, fotos)
        else:
            self.messages.append({"role": "user", "content": user_text})
        max_rounds = max(1, int(self.cfg.get("max_tool_rounds", 20)))   # tamanho da etapa
        teto_cfg = int(self.cfg.get("max_tool_rounds_teto", max_rounds * 6))
        # teto 0 = SEM parede: projeto/tarefa longa prorroga enquanto o turno progride
        # (os anti-loop de chamada repetida e de 5 falhas continuam valendo).
        teto = 0 if teto_cfg <= 0 else max(max_rounds, teto_cfg)
        limite = max_rounds
        rounds = 0
        sig_count: dict[str, int] = {}   # anti-loop: chamadas identicas sao contadas
        ok_sigs: set[str] = set()        # chamadas DISTINTAS que deram certo (progresso)
        feitos_antes = 0                 # progresso no comeco da etapa atual
        prorrogou = False                # a nota de prorrogacao sai UMA vez por turno
        fail_streak = 0                  # anti-loop: erros em sequencia fecham a janela
        while rounds < limite:
            if self.stop_event.is_set():
                self._save_session()
                return STOPPED_NOTE
            use_stream = bool(self.cfg.get("stream", True)) and hasattr(self.llm, "chat_stream")
            if self._compress_if_needed():
                self.last_compressed = True
            try:
                self._round_start()
                msg = self._call_model(use_stream)
            except ContextOverflowError as exc:
                # O servidor recusou o tamanho: compactar e tentar na hora.
                # Antes isso era onde a tela "parava" quando o contexto enchia.
                self._note(t("agent.overflow"))
                self._force_compress()
                self.last_compressed = True
                try:
                    self._round_start()
                    msg = self._call_model(use_stream)
                except ContextOverflowError:
                    raise LLMError(str(exc) + t("agent.overflow_still",
                                                ctx=i18n.cmd("ctx"))) from exc
            except LLMError as exc:
                # Provedor principal fora do ar / cota estourada: tenta a reserva
                # (/reserva) UMA vez, com a mesma conversa e o mesmo pedido.
                if self._trocar_para_reserva(exc):
                    self._round_start()
                    msg = self._call_model(use_stream)
                # Modelo sem visao: segue sem a foto (nunca deixa a pessoa sem resposta).
                elif not (self._tem_imagem() and _parece_falta_de_visao(exc)):
                    raise
                else:
                    self._tirar_imagem()
                    try:
                        marca = self._chave_visao()
                        lista = self.cfg.setdefault("vision_blocklist", [])
                        if marca not in lista:
                            lista.append(marca)
                            from .config import save_config
                            save_config(self.cfg)
                    except Exception:  # noqa: BLE001 - memoria de recurso nunca derruba o turno
                        pass
                    self._note(t("agent.vision_refused", model=i18n.cmd("model")))
                    self._round_start()
                    msg = self._call_model(use_stream)
            if (not msg.get("tool_calls") and not msg.get("stopped")
                    and not str(msg.get("content") or "").strip()):
                # Resposta SEM texto (o modelo gastou a saida pensando, tipico logo
                # depois de compactar): antes o turno morria aqui e a pessoa tinha de
                # digitar 'continue'. Uma segunda tentativa, sem mexer no historico.
                nova = self._retry_sem_texto(use_stream)
                if (str(nova.get("content") or "").strip() or nova.get("tool_calls")
                        or nova.get("stopped")):
                    msg = nova
                elif not self.stop_event.is_set():
                    # Item 16b: as duas tentativas voltaram sem texto. O turno fecha
                    # pelo caminho formal (_close_window): contador, aviso de modelo
                    # diferente e historico sem buraco. O pedido fica guardado em
                    # pending_retry - com TELA ele entra sozinho no turno seguinte
                    # (ninguem digita 'continue'); sem canal de aviso, a frase
                    # "duas vezes sem texto" volta JUNTO do retorno (so esse texto existe).
                    with_tela = (self.on_note is not None
                                 or getattr(self.llm, "on_note", None) is not None)
                    marca = None if with_tela else t(
                        "agent.empty_final", thinking=i18n.cmd("thinking"))
                    try:
                        saida = self._close_window(t("agent.close_empty"), marca=marca)
                    except Exception as _exc16b:  # noqa: BLE001
                        try:
                            from bgh.chat_core import log_error as _log_err16b
                            _log_err16b(_exc16b, "fechamento da janela (turno sem texto)")
                        except Exception:  # noqa: BLE001 - log nunca derruba o turno
                            pass
                        saida = t("agent.empty_final", thinking=i18n.cmd("thinking"))
                    self.cfg["pending_retry"] = user_text.strip()
                    # O historico NAO pode ficar com assistente VAZIA (o proximo turno
                    # herdaria o buraco): quando nem o fechamento produziu texto, a
                    # mensagem guardada recebe a frase. A saida devolvida repete a
                    # frase tambem para quem consome o agente sem tela ler.
                    frase = t("agent.empty_final", thinking=i18n.cmd("thinking"))
                    ultima = self.messages[-1] if self.messages else {}
                    if (ultima.get("role") == "assistant"
                            and not str(ultima.get("content") or "").strip()):
                        ultima["content"] = frase
                    saida = frase
                    if not with_tela:
                        saida += ("\n\n" + t("agent.reenvie_pedido",
                                              pedido=user_text[:200].strip()))
                    from .config import save_config
                    try:
                        save_config(self.cfg)
                    except Exception:  # noqa: BLE001 - pendencia nunca derruba o turno
                        pass
                    self.last_empty = True
                    return saida
            self.last_streamed = use_stream
            self._usage_note()
            self._aviso_modelo_diferente()
            self.messages.append(msg)
            if msg.get("stopped"):
                # Usuario parou no meio do streaming; o parcial fica guardado.
                self._save_session()
                return STOPPED_NOTE
            if msg.get("reasoning"):
                self.last_reasoning.append(str(msg["reasoning"]))
            tool_calls = msg.get("tool_calls")
            if not tool_calls:
                # Resposta curta logo apos uma pergunta do meio do turno: o
                # modelo respondeu e ia fechar o turno, abandonando a tarefa
                # original. Uma unica re-tentativa pedindo para seguir o
                # trabalho; se voltar sem ferramenta de novo, fecha como sempre.
                if self._steer_aguardando and len(str(msg.get("content") or "")) <= 600:
                    self._steer_aguardando = False
                    try:
                        msg = self._call_model(use_stream)
                    except Exception:  # noqa: BLE001 - rede de seguranca nao derruba o turno
                        pass
                    else:
                        if msg.get("tool_calls"):
                            tool_calls = msg.get("tool_calls")
                        else:
                            conteudo = self._conferir_formato(msg.get("content", ""), use_stream)
                            self._save_session()
                            return conteudo
                if not tool_calls:
                    # Sem ferramenta: a resposta ja esta na tela (streaming) ou vai sair
                    # agora - e o momento de conferir o formato (ver _conferir_formato).
                    conteudo = self._conferir_formato(msg.get("content", ""), use_stream)
                    self._save_session()
                    return conteudo
            user_stopped = False
            prints: list[str] = []
            for tc in tool_calls:
                fn = tc["function"]
                if self.stop_event.is_set():
                    # Historico continua valido: toda tool_call precisa de resposta.
                    user_stopped = True
                    self.messages.append(
                        {"role": "tool", "tool_call_id": tc["id"],
                         "content": t("agent.tool_stopped")}
                    )
                    continue
                sig = self._call_signature(fn)
                sig_count[sig] = sig_count.get(sig, 0) + 1
                if sig_count[sig] >= 3:
                    # Circuit breaker: mesmissima chamada pela 3a vez nao executa. O aviso
                    # traz o que JA DEU CERTO nesta rodada (item 16a): negar a chamada sozinha
                    # faz o modelo tentar de novo - era os "LOOP DETECTADO" em sequencia com
                    # texto final vazio medido em 09/12.
                    result = t("agent.loop", nome=fn["name"], n=sig_count[sig],
                               feitos=_resumo_de_feitos(ok_sigs))
                else:
                    if self.on_event:
                        self.on_event(fn["name"], fn.get("arguments", "")[:120])
                    result = self.tools.dispatch(fn["name"], fn.get("arguments", ""))
                    prints.extend(_imagens_do_resultado(result))
                falhou = result.startswith(("ERRO", "BLOQUEADO", "FALHOU", "LOOP"))
                fail_streak = fail_streak + 1 if falhou else 0
                if not falhou:
                    ok_sigs.add(sig)   # chamada distinta que deu certo = progresso
                self.messages.append(
                    {"role": "tool", "tool_call_id": tc["id"], "content": result}
                )
                if result.startswith("PARADO"):
                    # A ferramenta obedeceu ao 'parar': o turno fecha agora, sem
                    # emendar outra rodada de ferramentas atrasada.
                    user_stopped = True
            if user_stopped:
                self._save_session()
                return STOPPED_NOTE
            if prints:
                # Ferramenta que OLHOU uma tela: o print entra como imagem para o
                # modelo (resultado de ferramenta nao carrega imagem). Sem visao do
                # modelo, _anexar_imagens avisa e segue so com o texto.
                self._anexar_imagens(t("agent.tool_image", n=len(prints)),
                                     prints[:MAX_PRINTS_RODADA])
            self._drain_steers()  # steering do meio do turno chega entre as rodadas
            self._aviso_orcamento(rounds + 1, teto)
            rounds += 1
            if self._compress_if_needed():
                self.last_compressed = True
            if fail_streak >= 5:
                self._note(t("agent.fail_note"))
                return self._close_window(t("agent.close_fail",
                                            lang=t("agent.in_lang")))
            if rounds >= limite:
                # Limite da ETAPA: se o turno esta PROGREDINDO (chamada distinta que deu
                # certo nesta etapa e nada falhando), prorroga sozinho ate o teto. Sem
                # progresso, fecha como antes. teto 0 = sem parede (projeto/tarefa longa).
                progrediu = fail_streak == 0 and len(ok_sigs) > feitos_antes
                if progrediu and (teto == 0 or limite < teto):
                    novo = (limite + max_rounds if teto == 0
                            else min(limite + max_rounds, teto))
                    if not prorrogou:
                        # A nota sai UMA vez: a tela nao vira contador de ferramentas.
                        self._note(t("agent.extend_note", limite=limite,
                                     extra=novo - limite))
                        prorrogou = True
                    limite = novo
                    feitos_antes = len(ok_sigs)
                else:
                    break
        if rounds >= limite and teto > 0 and limite >= teto:
            # Tarefa NAO terminou: o harness marca a entrega como PARCIAL (cabecalho na
            # frente do texto, montado aqui - instrucao a modelo pequeno nao garante
            # aviso) e a conversa fica salva para o 'continue' seguir de onde parou.
            self._note(t("agent.max_note", limite=limite))
            return self._close_window(
                t("agent.close_teto", limite=limite, lang=t("agent.in_lang")),
                marca=t("agent.partial_banner", limite=limite))
        # Estourou o limite de rodadas: fecha a janela pedindo resposta com o que tem.
        self._note(t("agent.round_note"))
        return self._close_window(t("agent.close_round", lang=t("agent.in_lang")))

    # ----- janela final -------------------------------------------------------
    def _close_window(self, note: str, marca: str | None = None) -> str:
        self.messages.append({"role": "user", "content": note})
        indice_nota = len(self.messages) - 1
        self._round_start()  # fechamento e bloco novo: cabecalho 'resposta' garantido
        # Fechamento em streaming (estilo Hermes): o texto aparece ao vivo, sem
        # silencio morto no ultimo modelo quando o contexto ja esta cheio.
        use_stream = bool(self.cfg.get("stream", True)) and hasattr(self.llm, "chat_stream")
        try:
            if use_stream:
                final = self.llm.chat_stream(
                    self.messages, None,
                    on_text=self.on_text_delta,
                    on_reasoning=self.on_reasoning_delta,
                    should_stop=self.stop_event.is_set,
                )
            else:
                final = self.llm.chat(self.messages)
        except ContextOverflowError:
            # O fechamento tambem pode esbarrar no tamanho: compacta e fecha no modo normal.
            self._force_compress()
            final = self.llm.chat(self.messages)
        self._usage_note()
        self._aviso_modelo_diferente()
        if marca:
            # Fechamento com a tarefa EM ANDAMENTO: o aviso e do HARNESS (linha na tela
            # + primeira linha do texto guardado), nao do modelo. Assim um relatorio
            # pela metade nunca sai com cara de entrega concluida.
            self._note(marca)
            final = {**final, "content": marca + "\n\n" + str(final.get("content") or "")}
        self.messages.append(final)
        # A nota de fechamento e instrucao de GESTAO do turno, nao fala do usuario: sai
        # do historico depois de usada (antes ela ficava e puxava o turno seguinte para
        # "encerrar o assunto"). A compactacao pode ter reescrito a lista: confere antes.
        if (indice_nota < len(self.messages)
                and self.messages[indice_nota].get("role") == "user"
                and self.messages[indice_nota].get("content") == note):
            del self.messages[indice_nota]
        texto_final = self._conferir_formato(final.get("content", ""), use_stream)
        self._save_session()
        return texto_final

    # ----- conferidor de formato (item 8: "o TEO no controle") ----------------
    def _regras_de_formato(self) -> list:
        """Regras verificaveis do pedido LITERAL + das memorias que vieram com ele.

        A memoria entra junto porque foi decisao do dono do projeto: preferencia
        antiga ("sem tabela", "respostas curtas") passa a ser cobrada sozinha, sem
        ninguem precisar repetir a ordem. Lista vazia = nada a conferir.
        """
        try:
            regras = checker.regras_do_pedido(
                str(getattr(self, "_pedido_do_turno", "") or ""),
                list(getattr(self, "_memorias_do_ultimo_turno", []) or []))
        except Exception:  # noqa: BLE001 - conferidor e apoio, nunca derruba o turno
            return []
        # Item 15: o perfil cognitivo observado acrescenta regra que a pessoa ja deu
        # mais de uma vez. Ela fica DEPOIS das do pedido e das memorias: na cobranca,
        # quem falou manda mais do que quem foi observado.
        try:
            ja_tem = {r.chave for r in regras}
            for chave, teto in perfil.regras_do_perfil(
                    getattr(self, "_perfil_do_turno", None)):
                if chave in ja_tem:
                    continue
                regras.append(checker.Regra(
                    chave=chave, tipo=_TIPO_DAS_REGRAS.get(chave, checker.TIPO_MODELO),
                    teto=teto, origem="perfil"))
                ja_tem.add(chave)
        except Exception:  # noqa: BLE001 - perfil e apoio, nunca derruba o turno
            pass
        return regras

    def _conferir_formato(self, texto: str, use_stream: bool) -> str:
        """Confere o texto FINAL e conserta so o que quebrou (nada escondido).

        Ordem: 1) conserto MECANICO em Python (markdown sobrando, item sem '- ',
        tabela desalinhada); 2) se sobrou regra que exige reescrita, UMA chamada ao
        modelo pedindo apenas a regra quebrada, mandando manter fatos e numeros.
        O resultado e o que fica no historico, e o aviso do que foi tocado vai para
        a tela (self.last_check).
        """
        self.last_check = None
        texto = str(texto or "")
        if not texto.strip() or not bool(self.cfg.get("format_checker", True)):
            return texto
        regras = self._regras_de_formato()
        if not regras:
            return texto
        violacoes = checker.conferir(texto, regras, str(getattr(self, "_pedido_do_turno", "")))
        nomes = ", ".join(sorted(v.regra.chave for v in violacoes))
        if not violacoes:
            self.last_check = {"regras": len(regras), "consertos": [], "violacoes": []}
            return texto
        texto_consertado, aplicados = checker.consertar_mecanico(texto, violacoes)
        restantes = checker.conferir(
            texto_consertado, [r for r in regras if r.tipo == checker.TIPO_MODELO],
            str(getattr(self, "_pedido_do_turno", "")))
        if restantes:
            reescrito = self._reescrever_para(restantes)
            if reescrito:
                texto_consertado = reescrito
                aplicados.append("reescrita")
        nomes = ", ".join(sorted({v.regra.chave for v in violacoes}))
        self.last_check = {"regras": len(regras), "consertos": aplicados,
                           "violacoes": nomes}
        if aplicados and not self.last_streamed:
            # Conserto depois do texto pronto: o aviso na frente da resposta e o que
            # impede a pessoa de ler uma versao diferente da que o modelo escreveu
            # sem saber que algo foi mexido.
            return t("check.aviso_modelo", regras=nomes) + "\n" + texto_consertado
        return texto_consertado

    def _reescrever_para(self, violacoes: list) -> str:
        """UMA chamada extra, pedindo so a regra quebrada (sem ferramenta nova)."""
        ordem = checker.ordem_de_conserto(violacoes)
        if not ordem or self.stop_event.is_set():
            return ""
        self._note(t("agent.check_retry", regras=ordem))
        pedido = {"role": "user", "content": t("check.ordem", regras=ordem)}
        self.messages.append(pedido)
        indice = len(self.messages) - 1
        try:
            resposta = self.llm.chat(self.messages, None)
        except Exception:  # noqa: BLE001 - sem reescrita: fica o que ja estava certo
            resposta = None
        texto = str((resposta or {}).get("content") or "").strip()
        # A ordem de conserto nao pertence a conversa: sai do historico (mesma ideia
        # da nota de fechamento) e a versao consertada entra no lugar do texto antigo.
        if indice < len(self.messages) and self.messages[indice] is pedido:
            del self.messages[indice]
        if not texto:
            return ""
        ultimo = self.messages[-1] if self.messages else None
        if isinstance(ultimo, dict) and ultimo.get("role") == "assistant":
            self.messages[-1] = {**ultimo, "content": texto}
        return texto

    def _aviso_orcamento(self, usadas: int, teto: int) -> None:
        """Aviso ao MODELO em % do teto do turno (padrao copiado do Hermes).

        O Hermes injeta `budget_warning_ratio` no ultimo resultado de ferramenta uma
        unica vez: "checkpoint the progress now, then continue; do not stop solely
        because of this warning". Aqui o mesmo: o modelo anota o progresso e segue, em
        vez de ser surpreendido pelo teto e entregar o trabalho pela metade.
        """
        if self._aviso_teto_dado or teto <= 0:
            return
        try:
            ratio = float(self.cfg.get("tool_warning_ratio", 0.8))
        except (TypeError, ValueError):
            return
        if not 0 < ratio < 1:
            return
        if usadas < min(ratio * teto, teto - 1):
            return
        ultimo = self.messages[-1] if self.messages else None
        if not isinstance(ultimo, dict) or ultimo.get("role") != "tool":
            return
        ultimo["content"] = (str(ultimo.get("content") or "") + "\n\n"
                             + t("agent.budget_notice", usadas=usadas, teto=teto))
        self._aviso_teto_dado = True

    def _retry_sem_texto(self, use_stream: bool) -> dict:
        """Segunda tentativa quando o modelo devolve resposta sem texto nenhum.

        Caso real: modelo local com thinking, logo depois de compactar, gasta o
        `max_tokens` inteiro pensando e devolve vazio. O turno fechava sozinho e a
        pessoa tinha de digitar 'continue'. Aqui o pedido vai de novo com pensamento
        'low' (no maximo UMA vez) e o historico NAO ganha mensagem nova.
        """
        self._note(t("agent.retry_empty"))
        llm_cfg = getattr(self.llm, "cfg", None)
        alternativo = dict(llm_cfg) if isinstance(llm_cfg, dict) else None
        if alternativo is not None and isinstance(llm_cfg, dict):
            alternativo["thinking"] = "low"
            self.llm.cfg = alternativo
        try:
            if use_stream and hasattr(self.llm, "chat_stream"):
                return self.llm.chat_stream(
                    self.messages, self.tools.specs,
                    on_text=self.on_text_delta,
                    on_reasoning=self.on_reasoning_delta,
                    should_stop=self.stop_event.is_set,
                )
            return self.llm.chat(self.messages, self.tools.specs)
        except ContextOverflowError:
            return {}
        except LLMError:
            return {}
        except Exception:  # noqa: BLE001 - a segunda tentativa NAO pode derrubar o turno
            return {}
        finally:
            if alternativo is not None and isinstance(llm_cfg, dict):
                self.llm.cfg = llm_cfg

    @staticmethod
    def _call_signature(fn: dict) -> str:
        """Assinatura canonica da chamada (nome + argumentos normalizados) para detectar repeticao."""
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except (json.JSONDecodeError, TypeError):
            args = str(fn.get("arguments", "")).strip()
        return fn["name"] + "|" + json.dumps(args, sort_keys=True, ensure_ascii=False)

    # ----- contexto -----------------------------------------------------------
    def _estimate_chars(self) -> int:
        return sum(len(json.dumps(self._sem_imagem(m), ensure_ascii=False))
                   for m in self.messages)

    def ctx_usage(self) -> dict:
        """Medidor para a UI: quantos chars do orcamento ja foram usados.

        Traz tambem a equivalencia em tokens: o numero REAL que o servidor contou
        no ultimo pedido; antes do primeiro pedido, a estimativa de 3,5 caracteres
        por token (a tela marca a estimativa com '~').
        """
        chars = self._estimate_chars()
        budget = int(self.cfg.get("context_budget_chars", 250000))
        pct = min(int(100 * chars / max(budget, 1)), 999)
        uso = self.last_usage or {}
        reais = uso.get("entrada") if isinstance(uso, dict) else None
        from .setup_wizard import CHARS_POR_TOKEN

        if reais:
            tokens, tokens_reais = int(reais), True
        else:
            tokens, tokens_reais = int(chars / CHARS_POR_TOKEN), False
        return {"chars": chars, "budget": budget, "pct": pct,
                "messages": len(self.messages), "tokens": tokens,
                "tokens_reais": tokens_reais,
                "tokens_teto": int(budget / CHARS_POR_TOKEN)}

    def _compress_pct(self) -> int:
        """A partir de quanto do orcamento comeca a compactar (padrao 85%)."""
        try:
            pct = int(self.cfg.get("context_compress_pct", 85))
        except (TypeError, ValueError):
            pct = 85
        return max(50, min(pct, 100))

    def _note(self, text: str) -> None:
        if self.on_note is not None:
            try:
                self.on_note(text)
            except Exception:  # noqa: BLE001 - aviso nunca derruba o turno
                pass

    def _aviso_modelo_diferente(self) -> None:
        """Avisa na tela quando o servidor respondeu com OUTRO modelo (item 16c).

        Medido em 09/12: o Strata aceita um nome que nao esta carregado e responde com o que
        esta no ar (pedido qwen4-35b-a3b-ud-q4_k_xl devolveu model
        qwen3.8-flash-next-iq3_xxs). Sem este aviso a pessoa ve uma resposta sem saber qual
        modelo respondeu. Nunca derruba o turno.
        """
        obtido = str(getattr(self.llm, "last_model", "") or "").strip()
        esperado = str(self.cfg.get("model", "") or "").strip()
        if not obtido or not esperado or obtido == esperado:
            return
        self._note(t("agent.outro_model", obtido=obtido, esperado=esperado))

    def _usage_note(self) -> None:
        """Repassa a contagem de tokens do ultimo pedido para a tela."""
        uso = getattr(self.llm, "last_usage", None)
        self.last_usage = uso
        if self.on_usage is not None:
            try:
                self.on_usage(uso)
            except Exception:  # noqa: BLE001 - contador nunca derruba o turno
                pass

    def steer(self, text: str) -> None:
        """Mensagem do meio do turno: entra na fila, o modelo recebe apos os
        resultados de ferramenta, sem derrubar o trabalho em andamento.

        A instrucao de continuar vai JUNTO do texto: sem ela o modelo as vezes
        respondia a pergunta e encerrava o turno, deixando a tarefa original
        pela metade (caso real medido 21/12/2026)."""
        text = str(text).strip()
        if text:
            with self._steer_lock:
                self.steer_queue.append(text + "\n" + t("agent.steer_continue"))

    def pop_steer(self) -> str | None:
        """Steer que chegou tarde (turno ja fechando): vira o proximo turno."""
        with self._steer_lock:
            return self.steer_queue.pop(0) if self.steer_queue else None

    def _drain_steers(self) -> int:
        with self._steer_lock:
            pending, self.steer_queue = self.steer_queue, []
        for pedaco in pending:
            self.messages.append({
                "role": "user",
                "content": t("agent.steer_wrap", texto=pedaco),
            })
        if pending:
            self._steer_aguardando = True
        if pending:
            self._note(t("agent.steer_note", n=len(pending))
                       + " " + t("agent.steer_continue"))
        return len(pending)

    def _round_start(self) -> None:
        if self.on_round_start is not None:
            try:
                self.on_round_start()
            except Exception:  # noqa: BLE001 - reset de cabecalho nunca derruba o turno
                pass

    # ----- reserva de provedor ------------------------------------------------
    def _cfg_do_perfil(self, nome: str) -> dict | None:
        """Config temporaria de um perfil salvo (None quando o perfil nao serve)."""
        perfis = self.cfg.get("profiles") or {}
        perfil = perfis.get(nome) if isinstance(perfis, dict) else None
        if (not isinstance(perfil, dict) or not perfil.get("base_url")
                or not perfil.get("model")):
            return None
        novo = dict(self.cfg)   # copia: orcamento, thinking e o resto continuam valendo
        for chave in ("base_url", "model", "api_key", "provider"):
            if perfil.get(chave):
                novo[chave] = perfil[chave]
        return novo

    def _trocar_para_reserva(self, exc: BaseException) -> bool:
        """Troca para o primeiro perfil de reserva que responder (uma vez por turno).

        O que NAO troca: sem reserva configurada (/reserva), contexto estourado (o
        caminho e' compactar), texto ja' mostrado na tela (repetir duplicaria a
        resposta) e quando a pessoa mandou parar. Nada e' gravado no config: a
        reserva vale para ESTE turno e o principal volta no turno seguinte.
        """
        if isinstance(exc, ContextOverflowError) or self._reserva_usada:
            return False
        if self.stop_event.is_set():
            return False
        if bool(getattr(self.llm, "mostrou_texto", False)):
            return False
        lista = self.cfg.get("fallback_profiles") or []
        if not isinstance(lista, list):
            return False
        atual = (str(self.cfg.get("base_url", "")), str(self.cfg.get("model", "")))
        for nome in lista:
            novo_cfg = self._cfg_do_perfil(str(nome))
            if novo_cfg is None:
                continue
            if (str(novo_cfg.get("base_url", "")),
                    str(novo_cfg.get("model", ""))) == atual:
                continue   # e' o proprio provedor que acabou de falhar
            reserva = LLM(novo_cfg)
            # Os ganchos da tela viajam com o cliente novo: sem isso o aviso de
            # espera e a contagem de tokens sumiam justamente no turno com problema.
            reserva.on_note = getattr(self.llm, "on_note", None)
            modelo_que_falhou = str(self.cfg.get("model", ""))
            self._llm_principal = self.llm
            self.llm = reserva
            self._reserva_usada = True
            # Motivo em UMA frase (a mensagem amigavel vem comprida: corta no
            # primeiro ponto para o aviso nao virar paragrafo na tela).
            motivo = (str(exc).splitlines()[0].split(". ")[0][:120]
                      if str(exc) else type(exc).__name__)
            self._note(t("agent.fallback_on",
                         modelo=modelo_que_falhou or str(novo_cfg.get("model", "")),
                         perfil=str(nome), motivo=motivo))
            return True
        return False

    def _voltar_ao_principal(self) -> None:
        """Turno novo comeca no provedor principal (a reserva foi so' uma vez)."""
        if self._llm_principal is None:
            return
        self.llm = self._llm_principal
        self._llm_principal = None
        self._reserva_usada = False
        self._note(t("agent.fallback_back",
                     modelo=str(self.cfg.get("model", ""))))

    def _call_model(self, use_stream: bool) -> dict:
        if use_stream:
            return self.llm.chat_stream(
                self.messages,
                self.tools.specs,
                on_text=self.on_text_delta,
                on_reasoning=self.on_reasoning_delta,
                should_stop=self.stop_event.is_set,
            )
        return self.llm.chat(self.messages, self.tools.specs)

    # ----- compactacao --------------------------------------------------------
    # O que cada mensagem antiga leva para o resumo. 500 cortava no meio o resultado
    # de ferramenta (pagina, laudo, planilha): o resumo nao via o dado e o modelo
    # completava o buraco depois.
    RESUMO_POR_MENSAGEM = 4000
    # Quanto do orcamento o bloco de dados LITERAIS pode ocupar depois do resumo.
    FRACAO_DADOS = 0.25
    MAX_DADOS_CHARS = 40000

    # Copias datadas de antes da compactacao que ficam em disco (alem do arquivo
    # fixo que o prompt mostra ao modelo). Mais que isso seria lixo na pasta.
    PRE_COMPACT_COPIAS = 3

    def _guardar_pre_compactacao(self) -> None:
        """Copia a conversa ANTES de resumir (uma vez por compactacao).

        O session.json e sobrescrito pela compactacao; sem esta copia o 'continue'
        nao tinha de onde voltar e o modelo reconstruia de memoria. Alem do arquivo
        fixo (o caminho que o prompt cita), cada compactacao deixa uma copia com
        carimbo de data: antes, a compactacao seguinte apagava a unica copia e o
        dado coletado antes dela sumia para sempre. As mais velhas sao podadas.
        """
        try:
            corpo = json.dumps([self._sem_imagem(m) for m in self.messages[1:]],
                               ensure_ascii=False)
            SESSION_FILE.with_name("session.pre-compact.json").write_text(
                corpo, encoding="utf-8")
            stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
            alvo = SESSION_FILE.with_name(f"session.pre-compact-{stamp}.json")
            n = 2
            while alvo.exists():          # duas compactacoes no mesmo segundo
                alvo = SESSION_FILE.with_name(f"session.pre-compact-{stamp}-{n}.json")
                n += 1
            alvo.write_text(corpo, encoding="utf-8")
            copias = sorted(SESSION_FILE.parent.glob("session.pre-compact-*.json"))
            for velha in copias[:-max(1, self.PRE_COMPACT_COPIAS)]:
                try:
                    velha.unlink()
                except OSError:
                    pass
        except OSError:
            pass

    @staticmethod
    def _nomes_das_ferramentas(head: list) -> dict:
        """{id_da_chamada: nome} - da assistant com tool_calls para a resposta tool."""
        nomes: dict[str, str] = {}
        for mensagem in head:
            for chamada in (mensagem.get("tool_calls") or []):
                if not isinstance(chamada, dict):
                    continue
                id_chamada = str(chamada.get("id") or "")
                nome = str(((chamada.get("function") or {}).get("name")) or "")
                if id_chamada and nome:
                    nomes[id_chamada] = nome
        return nomes

    @staticmethod
    def _recorte_de_dado(texto: str, limite: int) -> str:
        """Recorte que NAO joga fora a linha onde esta o numero/medida (item 2).

        O corte antigo mantinha cabeca e cauda: se a medida estava no meio, ela ia
        embora junto com o resto. Aqui as linhas com numero+unidade tem prioridade
        sobre as demais, e o texto que sobra segue a ordem original.
        """
        if len(texto) <= limite:
            return texto
        linhas = texto.splitlines()
        importantes = [l for l in linhas if checker._MEDIDA_RX.search(l)]
        escolhidas: list[str] = []
        usados = 0
        for linha in importantes:
            if usados + len(linha) + 1 > max(200, limite // 3):
                break
            escolhidas.append(linha)
            usados += len(linha) + 1
        sobra = limite - usados - 2
        cabeca = texto[: max(0, (sobra * 2) // 3)]
        cauda = texto[-max(0, sobra // 3):]
        saida = cabeca + "\n[...]\n" + cauda
        if escolhidas:
            saida += "\n" + t("agent.data_medidas") + "\n" + "\n".join(escolhidas)
        return saida

    def _dados_verbatim(self, head: list) -> str:
        """Trechos LITERAIS dos resultados de ferramenta que saem da conversa.

        O resumo do modelo perde numero/medida mesmo quando bem instruido. Este bloco
        e montado pelo codigo (sem modelo), do mais RECENTE para o mais antigo, para o
        que estava em uso continuar visivel depois de compactar.
        """
        budget = int(self.cfg.get("context_budget_chars", 250000))
        teto = min(int(budget * self.FRACAO_DADOS), self.MAX_DADOS_CHARS)
        partes: list[str] = []
        vistos: set[str] = set()
        total = 0
        cortados = 0
        anteriores = ""
        # Compactacao em cima de compactacao: o bloco de dados do resumo anterior volta
        # LITERAL (era exatamente ele que o "resumo do resumo" apagava).
        for mensagem in head:
            if mensagem.get("role") != "system":
                continue
            texto = self._texto_de(mensagem)
            marca = t("agent.data_header")
            if marca not in texto:
                continue
            pedaco = texto.split(marca, 1)[1]
            pedaco = pedaco.split(t("agent.summary_guard"), 1)[0].strip()
            if pedaco:
                anteriores = pedaco[: min(teto, 20000)]
                total += len(anteriores)
            break
        nomes = self._nomes_das_ferramentas(head)
        for mensagem in reversed(head):
            if mensagem.get("role") != "tool":
                continue
            texto = self._texto_de(mensagem).strip()
            if not texto:
                continue
            # Etiqueta da ferramenta (item 2): sem ela, o bloco de dados vira uma
            # massa sem origem e o modelo nao sabe de onde veio cada numero.
            # Leitura repetida do MESMO arquivo (ou o mesmo comando rodado de novo)
            # entrava N vezes no bloco de dados: a mais recente basta, e o espaco
            # que sobra fica para resultados diferentes.
            impressao = " ".join(texto.split())[:400]
            if impressao in vistos:
                continue
            vistos.add(impressao)
            # Etiqueta da ferramenta (item 2): sem ela o bloco de dados vira uma
            # massa sem origem e o modelo nao sabe de onde veio cada numero.
            etiqueta = nomes.get(str(mensagem.get("tool_call_id") or ""), "")
            rotulo = f"[{etiqueta}] " if etiqueta else ""
            pedaco = self._recorte_de_dado(texto, 2000)
            if total + len(rotulo) + len(pedaco) > teto:
                cortados += 1
                continue
            partes.append(rotulo + pedaco)
            total += len(rotulo) + len(pedaco)
        if not partes and not anteriores:
            return ""
        partes.reverse()   # volta para a ordem em que foi coletado
        corpo = "\n---\n".join(partes)
        if anteriores:
            corpo = anteriores + ("\n---\n" + corpo if corpo else "")
        if cortados:
            corpo += "\n" + t("agent.data_cut", n=cortados)
        return corpo

    def _compress_once(self) -> bool:
        """Uma rodada de compactacao: o comeco da conversa vira resumo + dados.

        Uma chamada ao modelo no maximo (o resumo). O que nao couber e resolvido
        cortando resultado de ferramenta velho (_descartar_troca_antiga), nunca
        resumindo o resumo - resumo de resumo perde mais e custa outra espera.
        """
        if len(self.messages) <= 3:
            return False
        # Conversa curta com resultado gigante (poucas mensagens e ja acima do
        # orcamento): a cauda encolhe em vez de recusar a compactacao.
        keep_tail = min(8, max(2, len(self.messages) - 2))
        head, tail = self.messages[1:-keep_tail], self.messages[-keep_tail:]
        # Ferramenta no comeco da cauda perde o par 'assistant' quando este e
        # cortado; servidores rejeitam a mensagem orfa: ela vai para o resumo.
        while tail and tail[0].get("role") == "tool":
            head.append(tail.pop(0))
        if not head:
            return False
        self._guardar_pre_compactacao()
        transcript = "\n".join(
            f"{m.get('role')}: {self._texto_de(m)[:self.RESUMO_POR_MENSAGEM]}"
            for m in head
        )
        self._note(t("agent.compacting"))
        summary = self.llm.summarize(transcript)
        corpo = summary or t("agent.summary_fallback")
        dados = self._dados_verbatim(head)
        if dados:
            corpo += "\n\n" + t("agent.data_header") + "\n" + dados
        blocos: list[str] = []
        pedido = str(getattr(self, "_pedido_do_turno", "") or "").strip()
        if pedido:
            # O pedido da pessoa vai LITERAL e na frente do resumo: e' o dado que
            # mais sumia (achatado em "30 pontos") e o que o turno precisa para
            # nao entregar outra coisa depois de compactar.
            blocos.append(t("agent.pinned_header") + "\n" + pedido[:2000])
        blocos.append(t("agent.summary_header") + corpo)
        self.messages = [self.messages[0]] + [
            {"role": "system",
             "content": "\n\n".join(blocos) + "\n\n" + t("agent.summary_guard")}
        ] + tail
        self._save_session()
        return True

    def _descartar_troca_antiga(self, manter: int = 2) -> bool:
        """Tira a troca de ferramenta MAIS ANTIGA (assistant + resultados).

        Usado quando o resumo nao baixou o suficiente. Mantem as ultimas trocas
        (`manter`), que sao as que o turno esta usando agora.
        """
        trocas = [i for i, m in enumerate(self.messages)
                  if m.get("role") == "assistant" and m.get("tool_calls")]
        if len(trocas) <= manter:
            return False
        inicio = trocas[0]
        fim = inicio + 1
        while fim < len(self.messages) and self.messages[fim].get("role") == "tool":
            fim += 1
        del self.messages[inicio:fim]
        return True

    def _compress_if_needed(self) -> bool:
        """Compacta ANTES de esbarrar no teto: comeca no % configurado (85%)."""
        if self._compactacao_travada:
            # Ja compactou e nao baixou (a cauda sozinha passa do limiar): repetir e
            # uma chamada de modelo por rodada sem ganho nenhum. A barra do rodape
            # mostra o numero real; se o servidor recusar, _force_compress age.
            return False
        budget = int(self.cfg.get("context_budget_chars", 250000))
        threshold = int(budget * self._compress_pct() / 100)
        if self._estimate_chars() <= threshold:
            return False
        did = self._compress_once()
        if not did:
            return False
        for _ in range(6):
            if self._estimate_chars() <= threshold:
                break
            if not self._descartar_troca_antiga():
                break
            did = True
        if self._estimate_chars() > threshold:
            self._compactacao_travada = True
            self._note(t("agent.ctx_stuck", ctx=i18n.cmd("ctx"), new=i18n.cmd("new")))
        return did

    def compactar_no_fim_do_turno(self) -> bool:
        """Compacta ao FIM do turno quando o contexto ja passou do limiar.

        A espera do resumo passa a acontecer DEPOIS da resposta entregue, e o
        proximo turno comeca com espaco - antes a compactacao travava o meio do
        trabalho seguinte. Nada aqui pode derrubar a tela: o turno ja terminou.
        """
        try:
            if self._compactacao_travada:
                return False
            budget = max(int(self.cfg.get("context_budget_chars", 250000)), 1)
            if self._estimate_chars() * 100 // budget < self._compress_pct():
                return False
            # Alvo logo abaixo do limiar: compactar ate' 70% no fim do turno
            # jogaria fora troca de ferramenta recente sem necessidade.
            alvo = max(0.5, (self._compress_pct() - 10) / 100)
            return self._force_compress(alvo)
        except Exception:  # noqa: BLE001 - compactacao nunca derruba a tela
            return False

    def _abrir_espaco_para_imagem(self, pct: float = 0.55) -> bool:
        """Compacta ANTES de mandar foto quando a conversa ja encheu o contexto.

        Caso real medido (17/11): conversa com 150+ mensagens e uma foto. A foto foi
        enviada (o session.json guarda o marcador), mas o servidor local cortou a
        imagem para caber no contexto e o modelo respondeu "nao chegou imagem".
        Com 55% do orcamento livre a foto (que consome muitos tokens) cabe.
        """
        budget = int(self.cfg.get("context_budget_chars", 250000))
        if self._estimate_chars() <= int(budget * pct):
            return False
        did = self._force_compress(pct)
        if did:
            self.last_compressed = True
            self._note(t("agent.compressed_for_image"))
        return did

    def _force_compress(self, pct: float = 0.70) -> bool:
        """Compactacao depois que o servidor ja recusou: baixa ate pct do orcamento."""
        budget = int(self.cfg.get("context_budget_chars", 250000))
        target = int(budget * pct)
        if self._estimate_chars() <= target:
            return False
        did = self._compress_once()
        for _ in range(8):
            if self._estimate_chars() <= target:
                break
            if not self._descartar_troca_antiga():
                break
            did = True
        return did
