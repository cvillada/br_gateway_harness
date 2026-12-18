"""O gateway do Telegram: o processo ocioso que escuta o chat do dono.

Fluxo de UM ciclo:
  ler_updates (long polling, o servidor segura a conexao)
    -> decidir (quem pode mandar; o resto e ignorado antes de executar)
      -> comando da barra? (/ajuda, /help, /ayuda): o gateway responde na hora,
         com a MESMA tabela de comandos que a tela usa (i18n.help_table)
      -> run_once (a MESMA Agent do TEO, sem abrir janela), com o chat mostrando
         "Digitando..." enquanto o turno anda
        -> enviar (a resposta volta no mesmo chat, em partes)

Seguranca (nada aqui depende de boa vontade de quem manda):
- Chat fora da lista fechada NUNCA roda nada (decidir corta antes).
- O pedido da pessoa vai LITERAL para o agente: o gateway nao reescreve nem resume.
- Licenca de comando perigoso sai como MENU NUMERADO na conversa do DONO. Sem
  resposta, ou resposta que nao e numero: NEGADO (falha fechada).
- Turno que explode devolve o motivo como texto no chat; o processo segue vivo.

Este modulo e todo injetavel (ler/enviar/executar entram por argumento), entao a
suite cobre o comportamento inteiro sem internet e sem modelo.
"""

from __future__ import annotations

import argparse
import threading
import time

from ..i18n import t
from . import bot as bot_mod
from . import canal as canal_mod
from .config import esta_configurado, load_config_tg


def pode_aprovar(cfg: dict, chat_id) -> bool:
    """So o DONO aprova licenca: chat da lista que nao e dono nao decide nada."""
    return canal_mod.eh_dono(cfg, chat_id)


def decidir(cfg: dict, atualizacao: dict, pendencia: dict | None = None) -> dict:
    """Decide o que fazer com um update do Telegram. Devolve sempre um dict:
    {"acao": "roda"|"resposta"|"ignora", ...}. A decisao acontece ANTES de execucao.

    Com uma licenca aberta, a proxima mensagem do DONO e a RESPOSTA do menu (1/2/3/4)
    - ela nunca e tratada como pedido novo. Mensagem de outro chat continua ignorada.
    """
    msg = atualizacao.get("message") if isinstance(atualizacao, dict) else None
    tipo_anexo, file_id = ("", "")
    if isinstance(msg, dict):
        tipo_anexo, file_id = canal_mod.anexo_da_mensagem(msg)
    lido = canal_mod.ler_update(atualizacao)
    if lido is None:
        return {"acao": "ignora", "motivo": "sem nada util"}
    chat_id, pedido = lido
    if not canal_mod.pode_mandar(cfg, chat_id):
        # O bot recebe mensagem de qualquer um que achou o nome dele: aqui corta.
        return {"acao": "ignora", "motivo": "chat nao permitido"}
    alvo = canal_mod._normal(chat_id)
    if pendencia and pendencia.get("chat_id") == alvo:
        return {"acao": "resposta", "chat_id": alvo, "pedido": pedido}
    # Foto sem caption e pedido vazio: roda so com o anexo. Sem anexo nenhum,
    # texto vazio continua ignorado (enquete, figurinha).
    if not pedido.strip() and not tipo_anexo:
        return {"acao": "ignora", "motivo": "sem texto"}
    return {"acao": "roda", "chat_id": alvo, "pedido": pedido,
            "anexo_tipo": tipo_anexo, "anexo_file_id": file_id}


def ask_do_chat(cfg: dict, chat_id, enviar=None, proxima_resposta=None,
                esperar=None):
    """Devolve a funcao `ask` do Gate: o menu numerado vai para o chat do dono.

    A pessoa responde o NUMERO no chat e o TEO ESPERA por ate _JANELA_LICENCA_S
    segundos antes de decidir (sem isso, a resposta chegaria depois que o turno ja
    acabou e o comando perigoso sairia negado sempre). Sem resposta, ou resposta
    que nao e numero: NEGADO.

    esperar(): pega a proxima mensagem do dono (padrao: leitura longa do Telegram).
    Em teste entra uma funcao pronta. Enquanto espera, mensagem que NAO e resposta
    fica guardada em pedidos pendentes - nada se perde.
    """
    from .bot import enviar as enviar_padrao

    manda = enviar or enviar_padrao
    espera = esperar or (lambda: _esperar_resposta_do_dono(cfg, chat_id))

    def ask(label: str, detail: str, allow_always: bool) -> str:
        if not pode_aprovar(cfg, chat_id):
            return "d"
        texto = canal_mod.mensagem_de_licenca(label, detail, allow_always)
        manda(cfg, chat_id, texto)
        abrir_licenca(chat_id, label)
        bruta = proxima_resposta() if proxima_resposta else espera()
        fechar_licenca()
        if bruta is None:
            return "d"          # a pessoa nao respondeu: nada roda
        return canal_mod.escolha_de_licenca(str(bruta), allow_always)

    return ask


def _esperar_resposta_do_dono(cfg: dict, chat_id: str) -> str | None:
    """Espera a resposta do dono no chat, dentro da janela de licenca.

    Usa o MESMO long polling do gateway (nenhum reloginho local). O que chegar de
    outro chat, ou pedido novo do proprio dono, vai para pedidos pendentes e e
    tratado no ciclo seguinte - a espera nao engole mensagem.
    """
    from .bot import ler_updates

    limite = time.monotonic() + _JANELA_LICENCA_S
    alvo = canal_mod._normal(chat_id)
    while time.monotonic() < limite:
        updates, aviso = ler_updates(cfg)
        for atualizacao in updates:
            escolha = decidir(cfg, atualizacao, pendencia={"chat_id": alvo})
            if escolha["acao"] == "resposta":
                return escolha["pedido"]
            if escolha["acao"] == "roda":
                registrar_pedido_pendente(escolha["chat_id"], escolha["pedido"])
        if aviso:
            time.sleep(_PAUSA_ERRO_S)   # rede falhou: espera um pouco e tenta de novo
    return None


def cfg_para_ciclo() -> dict:
    """O config LIDO DO DISCO neste momento (nao o dict guardado na abertura).

    Motivo medido em 16/12/2026: quem troca de modelo pelo painel nao tem python
    na maquina para reiniciar o gateway na mao. Reler a cada ciclo faz a troca pegar
    sozinha no proximo pedido. Se o disco estiver ilegivel no meio, devolve o que ja
    se tem em vez de matar o gateway (falha fechada, nunca roda com config vazio).
    """
    try:
        novo = load_config_tg()
    except Exception:  # noqa: BLE001 - config quebrado momentaneo nao derruba o servico
        return {}
    return novo if esta_configurado(novo) else {}


def troca_de_servidor(antes: dict, depois: dict) -> str:
    """Aviso curto quando base_url ou model mudaram ('' quando nada mudou).

    Comparado par a par: trocar o idioma ou qualquer outro campo NAO avisa, senao
    o chat receberia ruido a cada ciclo.
    """
    if not antes or not depois:
        return ""
    servidor_antes = (str(antes.get("base_url", "") or "").strip(),
                      str(antes.get("model", "") or "").strip())
    servidor_agora = (str(depois.get("base_url", "") or "").strip(),
                      str(depois.get("model", "") or "").strip())
    if servidor_antes == servidor_agora:
        return ""
    return t("tg.troca_servidor", model=servidor_agora[1], url=servidor_agora[0])


def _roda_com_ou_sem_anexo(roda, cfg, chat_id, pedido, kwargs_anexo):
    """Chama o executavel com o anexo; se ele nao conhece os argumentos, roda sem.

    So o TypeError DA CHAMADA cai aqui ('unexpected keyword argument'): qualquer
    outro erro explode normal e vira texto no chat pelo ciclo.
    """
    try:
        return roda(cfg, chat_id, pedido, **kwargs_anexo)
    except TypeError as exc:
        if "unexpected keyword argument" not in str(exc):
            raise
        return roda(cfg, chat_id, pedido)


def ciclo(cfg: dict, ler=None, enviar=None, executar=None) -> str:
    """Um ciclo do gateway. Devolve um resumo curto para o log.

    ler(): (updates, aviso) - padrao: bot.ler_updates (long polling real)
    enviar(chat_id, texto): devolve a resposta para a pessoa
    executar(chat_id, pedido, allow_ask=True, anexo_tipo='', anexo_file_id=''):
        roda o pedido sem tela e devolve o texto. A legenda da foto/voz ja vem
        dentro de `pedido`; os arquivos chegam por tipo/file_id.
    """
    le = ler or bot_mod.ler_updates
    manda = enviar or bot_mod.enviar
    roda = executar or _executar_padrao

    updates, aviso = le(cfg)
    guardados = pedidos_pendentes()
    if guardados:
        updates = guardados + list(updates)
    if aviso and not updates:
        return "ciclo: " + aviso

    feitos = 0
    for atualizacao in updates:
        escolha = decidir(cfg, atualizacao, pendencia=licenca_aberta())
        if escolha["acao"] == "resposta":
            # A mensagem e a resposta do menu de licenca: entrega ao ask, nao ao modelo.
            registrar_resposta(escolha["chat_id"], escolha["pedido"])
            fechar_licenca()
            continue
        if escolha["acao"] != "roda":
            continue
        chat_id = escolha["chat_id"]
        local = canal_mod.resposta_de_comando(escolha["pedido"])
        if local is not None:
            # Comando da barra (/ajuda, /help, /ayuda): o gateway responde na hora.
            # Nao vai ao modelo: sem isso a pessoa recebia um palpite do LLM no
            # lugar da lista, que e' o que ela pediu.
            manda(cfg, chat_id, local)
            feitos += 1
            continue
        kwargs_anexo = {"anexo_tipo": escolha.get("anexo_tipo", ""),
                        "anexo_file_id": escolha.get("anexo_file_id", "")}
        try:
            resposta = _roda_com_ou_sem_anexo(roda, cfg, chat_id, escolha["pedido"],
                                              kwargs_anexo)
        except Exception as exc:  # noqa: BLE001 - o gateway nunca morre por turno
            resposta = t("tg.falha_turno", erro=str(exc)[:200])
        manda(cfg, chat_id, resposta)
        if canal_mod.pede_audio(escolha["pedido"]):
            _enviar_resposta_em_voz(cfg, chat_id, resposta, manda)
        feitos += 1
    return "ciclo: " + str(feitos) + " pedido(s) rodado(s)"


def _enviar_resposta_em_voz(cfg: dict, chat_id: str, texto: str, manda) -> None:
    """Manda a MESMA resposta como VOZ quando o pedido pediu audio (TTS local).

    Nunca derruba o ciclo: qualquer falha vira um aviso curto no chat.
    A voz segue cfg["lang"] (pt=Helena, en=Amy, es=Claude); todas femininas, offline.
    Velocidade/bitrate ficam em bgh/tts.py (Nei escolheu a variante rapida:
    length-scale 1.0, audio 64k - 18/12/2026).
    """
    from .. import tts as _tts

    # A voz segue a lingua que o cliente setou no config (pt/en/es).
    caminho, aviso = _tts.sintetizar(str(texto or ""), lingua=cfg.get("lang"))
    if caminho is None:
        manda(cfg, chat_id, aviso or t("tg.voz_falhou"))
        return
    try:
        ok, aviso2 = bot_mod.enviar_arquivo(cfg, chat_id, caminho, campo="voice")
        if not ok:
            manda(cfg, chat_id, aviso2)
    finally:
        from . import anexos as _anexos_mod
        try:
            _anexos_mod.apagar(caminho)
        except Exception:  # noqa: BLE001
            pass


# Quanto tempo o gateway espera uma resposta de licenca no chat antes de negar.
_JANELA_LICENCA_S = 300
# Descanso entre tentativas quando a leitura falhou (sem internet, sem reloginho).
_PAUSA_ERRO_S = 5


def _arquivo_pendencia() -> "Path":
    from pathlib import Path

    from ..config import BGH_HOME
    return BGH_HOME / "telegram" / "licenca_aberta.json"


def abrir_licenca(chat_id: str, label: str) -> None:
    """Marca que existe UMA licenca esperando resposta do dono (ate _JANELA_LICENCA_S)."""
    import json
    from datetime import datetime, timezone

    alvo = _arquivo_pendencia()
    try:
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text(json.dumps(
            {"chat_id": chat_id, "label": label[:200],
             "aberta_em": datetime.now(timezone.utc).isoformat(timespec="seconds")},
            ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def licenca_aberta() -> dict | None:
    """A licenca que ainda espera resposta (expirada conta como negada e sai)."""
    import json
    from datetime import datetime, timezone

    alvo = _arquivo_pendencia()
    if not alvo.exists():
        return None
    try:
        dados = json.loads(alvo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        fechar_licenca()
        return None
    try:
        aberta = datetime.fromisoformat(str(dados.get("aberta_em")))
    except ValueError:
        fechar_licenca()
        return None
    agora = datetime.now(timezone.utc)
    if aberta.tzinfo is None:
        aberta = aberta.replace(tzinfo=timezone.utc)
    if (agora - aberta).total_seconds() > _JANELA_LICENCA_S:
        fechar_licenca()   # a pessoa nao respondeu: expirou, nada roda
        return None
    return dados


def fechar_licenca() -> None:
    alvo = _arquivo_pendencia()
    try:
        if alvo.exists():
            alvo.unlink()
    except OSError:
        pass


def registrar_pedido_pendente(chat_id: str, pedido: str) -> None:
    """Guarda um pedido que chegou enquanto o TEO esperava uma licenca.

    Assim a espera nunca engole mensagem: o ciclo seguinte trata o que ficou.
    Uma linha por pedido: 'chat_id<TAB>pedido'.
    """
    alvo = _arquivo_pedidos()
    try:
        alvo.parent.mkdir(parents=True, exist_ok=True)
        with alvo.open("a", encoding="utf-8") as fh:
            fh.write(str(chat_id) + chr(9) + str(pedido) + chr(10))
    except OSError:
        pass


def pedidos_pendentes() -> list[dict]:
    """Os pedidos guardados (e some com eles: cada um roda UMA vez)."""
    alvo = _arquivo_pedidos()
    if not alvo.exists():
        return []
    try:
        linhas = alvo.read_text(encoding="utf-8").splitlines()
        alvo.unlink()
    except OSError:
        return []
    out: list[dict] = []
    for ln in linhas:
        chat_id, _, pedido = ln.partition(chr(9))
        if chat_id.strip() and pedido.strip():
            out.append({"update_id": 0, "message": {
                "chat": {"id": chat_id.strip()}, "text": pedido.strip()}})
    return out


def _arquivo_pedidos() -> "Path":
    from pathlib import Path

    from ..config import BGH_HOME
    return BGH_HOME / "telegram" / "pendentes.txt"


def registrar_resposta(chat_id: str, resposta: str) -> None:
    """Guarda a resposta do menu (1/2/3/4) para o ask do turno em andamento."""
    alvo = _arquivo_respostas()
    try:
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text(str(resposta).strip(), encoding="utf-8")
    except OSError:
        pass


def _arquivo_respostas() -> "Path":
    from pathlib import Path

    from ..config import BGH_HOME
    return BGH_HOME / "telegram" / "resposta.txt"


def _fila_de_respostas() -> list[str]:
    """A resposta gravada (uma linha). Sem arquivo: fila vazia e nada roda."""
    alvo = _arquivo_respostas()
    try:
        texto = alvo.read_text(encoding="utf-8").strip()
    except OSError:
        return []
    return [texto] if texto else []


def _limpar_respostas() -> None:
    alvo = _arquivo_respostas()
    try:
        if alvo.exists():
            alvo.unlink()
    except OSError:
        pass


# Quantos avisos de trabalho o chat recebe por pedido. Sem teto, um pedido com
# muitas ferramentas virava dezenas de mensagens no telefone da pessoa.
# Quantas mensagens de progresso o chat recebe por turno. O topo "Digitando..."
# ja mostra que o TEO esta vivo, entao o padrao e MUDO (0): quem quiser ver as
# ferramentas uma a uma liga telegram_progresso_max no config.
_MAX_PROGRESSO_PADRAO = 0


def _max_progresso(cfg: dict) -> int:
    try:
        valor = int(cfg.get("telegram_progresso_max", _MAX_PROGRESSO_PADRAO))
    except (TypeError, ValueError):
        return _MAX_PROGRESSO_PADRAO
    return max(0, min(valor, 5))


def _executar_padrao(cfg: dict, chat_id: str, pedido: str,
                     anexo_tipo: str = "", anexo_file_id: str = "") -> str:
    """Roda o pedido pelo Agent inteiro, sem tela, com a licenca indo para o chat.

    Tudo que o turno produz volta para o MESMO canal que pediu: o progresso das
    ferramentas, o menu de licenca e a resposta final (ciclo envia no chat_id).
    Foto vira imagem do turno (visao); voz vira texto pelo ditado offline.
    """
    from ..headless import run_once
    from . import anexos as _anexos

    fila = _fila_de_respostas()
    posicao = {"i": 0}

    def proxima() -> str | None:
        # 1) Ja existe resposta guardada pelo ciclo (menu de um turno anterior)?
        #    Ela e' usada na hora, sem esperar.
        if posicao["i"] < len(fila):
            valor = fila[posicao["i"]]
            posicao["i"] += 1
            return valor
        # 2) Senao, ESPERA a resposta do dono no proprio chat (ate
        #    _JANELA_LICENCA_S segundos, pelo MESMO long polling do gateway).
        #    Antes isto devolvia None e o ask virava "d" (negado) na hora: a
        #    pessoa digitava 1 no Telegram e recebia "o usuario nao quis
        #    instalar" (reclamacao do Nei, 18/12/2026 - medida no journal).
        #    O que chegar de outro chat, ou pedido novo, vai para pendentes.
        return _esperar_resposta_do_dono(cfg, chat_id)

    ask = ask_do_chat(cfg, chat_id, proxima_resposta=proxima)

    # Anexo recebido: baixa e prepara ANTES do turno. Falha devolve o motivo em
    # texto simples (o ciclo manda no chat); nada roda com anexo perdido.
    imagens: list[str] = []
    temporario = None
    if anexo_tipo == "foto":
        temporario, aviso_anexo = _anexos.baixar_arquivo(cfg, anexo_file_id, ".jpg")
        if aviso_anexo:
            return aviso_anexo
        if temporario is not None:
            imagens.append(str(temporario))
    elif anexo_tipo == "voz":
        temporario, aviso_anexo = _anexos.baixar_arquivo(cfg, anexo_file_id, ".oga")
        if aviso_anexo:
            return aviso_anexo
        if temporario is not None:
            texto_voz, aviso_voz = _anexos.transcrever_voz(cfg, temporario)
            if aviso_voz:
                return aviso_voz
            if texto_voz.strip():
                pedido = f"{pedido}\n[audio transcrito: {texto_voz}]".strip()

    teto_progresso = _max_progresso(cfg)

    def progresso(nome: str, resumo: str) -> None:
        # O canal sem tela nao tem barra de atividade: o aviso pode ir para o chat.
        # Padrao MUDO (0): o indicador "Digitando..." ja prova que o turno anda.
        if posicao["progresso"] < teto_progresso:
            posicao["progresso"] += 1
            bot_mod.enviar(cfg, chat_id, t("tg.trabalhando", nome=str(nome)))
    posicao["progresso"] = 0
    indicador = _IndicadorDigitando(cfg, chat_id)
    indicador.abrir()          # o topo do chat mexe na hora que o pedido comeca
    indicador.manter()         # e continua mexendo enquanto o turno anda
    # Canal sem tela: o historico persiste entre mensagens do chat (contexto).
    cfg_chat = dict(cfg, canal_sem_tela=True)
    try:
        return run_once(cfg_chat, pedido, ask=ask, on_event=progresso,
                        imagens=imagens or None)
    finally:
        indicador.fechar()     # acabou o turno: para de renovar (gateway ocioso)
        _limpar_respostas()
        _anexos.apagar(temporario)   # arquivo do chat nunca fica guardado


class _IndicadorDigitando:
    """Mantem o "Digitando..." do chat aceso DURANTE o turno.

    O Telegram apaga o indicador sozinho em cerca de 5 segundos. Renovar so'
    quando uma ferramenta roda nao bastava: pergunta simples (o caso que a pessoa
    relatou - topo morto e resposta do nada) nao gera evento nenhum, entao a
    renovacao vem do TEMPO, numa rosca curta que morre quando o turno acaba.
    Fora do turno nada roda: o gateway segue ocioso como sempre foi.
    """

    def __init__(self, cfg: dict, chat_id: str, intervalo_s: float | None = None):
        self._cfg = cfg
        self._chat_id = str(chat_id)
        self._intervalo = float(intervalo_s if intervalo_s is not None
                                else bot_mod._DIGITANDO_RENOVA_S)
        self._parou = threading.Event()
        self._rosca: threading.Thread | None = None

    def abrir(self) -> tuple[bool, str]:
        """O primeiro aviso: o topo mexe assim que o pedido comeca."""
        return bot_mod.digitando(self._cfg, self._chat_id)

    def manter(self) -> None:
        """Renova por tempo enquanto o turno dura (rosca daemon, nunca bloqueia)."""
        if self._rosca is not None:
            return
        self._rosca = threading.Thread(target=self._renovar, daemon=True)
        self._rosca.start()

    def _renovar(self) -> None:
        # Event.wait devolve True quando o turno mandou parar: sem reloginho local.
        while not self._parou.wait(self._intervalo):
            bot_mod.digitando(self._cfg, self._chat_id)

    def fechar(self) -> None:
        """Desliga a renovacao e espera a rosca sair (o gateway nao deixa sobra)."""
        self._parou.set()
        rosca = self._rosca
        if rosca is not None and rosca.is_alive():
            rosca.join(timeout=3)
        self._rosca = None


def rodar_gatilho(argv=None) -> int:
    """O gateway em si. Residente por padrao (o servico do SO mantem vivo).

    O long polling ja deixa o servidor do Telegram segurando a conexao, entao o
    processo fica OCISO entre ciclos: nenhuma repeticao local de segundo em segundo.
    """
    ap = argparse.ArgumentParser(prog="teo-telegram")
    ap.add_argument("--uma-vez", action="store_true",
                    help="roda um ciclo e sai (para conferir na mao)")
    ap.add_argument("--pausa", type=int, default=2,
                    help="segundos de descanso entre ciclos (o gateway fica ocioso)")
    args = ap.parse_args(argv)
    try:
        cfg = load_config_tg()
    except Exception as exc:  # noqa: BLE001 - o servico nao pode morrer por config
        print("telegram nao configurado:", exc)
        return 1
    if not esta_configurado(cfg):
        print(t("tg.nao_configurado"))
        return 1
    if args.uma_vez:
        print(ciclo(cfg))
        return 0
    while True:
        # Relê o config a cada ciclo (medido 16/12/2026): quem troca de modelo pelo
        # painel nao tem python na maquina para reiniciar na mao. A troca pega no
        # proximo pedido e vira UM aviso curto no chat dos chats da lista fechada.
        agora = cfg_para_ciclo()
        if agora and not esta_configurado(agora):
            print(t("tg.nao_configurado"), flush=True)
            time.sleep(max(1, args.pausa))
            continue
        aviso_troca = ""
        if agora and esta_configurado(agora):
            aviso_troca = troca_de_servidor(cfg, agora)
            cfg = agora
        else:
            aviso_troca = ""   # disco ilegivel: segue com o ultimo bom config
        print(ciclo(cfg), flush=True)
        if aviso_troca:
            try:
                bot_mod.enviar(cfg, str(cfg.get("telegram_owner_chat_id")), aviso_troca)
            except Exception as exc:  # noqa: BLE001 - aviso falho nao derruba o gateway
                print("aviso de troca nao saiu:", exc, flush=True)
        time.sleep(max(1, args.pausa))


if __name__ == "__main__":
    raise SystemExit(rodar_gatilho())
