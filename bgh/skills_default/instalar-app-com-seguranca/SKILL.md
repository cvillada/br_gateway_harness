---
name: instalar-app-com-seguranca
description: Use para instalar ou remover programa, extensao ou app: origem confiavel, licenca antes e como desfazer.
version: 1.0.0
---

# Instalar e remover programa sem estragar a maquina

## Antes de instalar: three perguntas
1. De onde veio o pedido? Se foi ligacao, SMS, pop-up ou "suporte", parar e passar pela skill golpe-e-seguranca.
2. Existe no repositario oficial do sistema? `apt-cache policy <pacote>` (Debian/Ubuntu) ou a loja oficial da area de trabalho.
3. So no site do fabricante serve (Zoom, Chrome, driver de impressora)? Ai apontar o link OFICIAL conferido com web_search + web_extract e mostrar o endereco antes de baixar.

## Como instalar (nesta ordem)
1. Mostrar o comando exato e explicar em uma frase o que entra na maquina.
2. Pedir licenca (menu numerico da casa).
3. Rodar e acompanhar a saida; se pedir senha do sistema, quem digita e a pessoa (o TEO nao digita senha).
4. Conferir que entrou: `which <programa>`, `<programa> --version`, ou abrir pelo menu.
5. Avisar onde ficou e como abrir da proxima vez, em linguagem simples.

## Regras de escolha
- Preferir sempre, nesta ordem: pacote do sistema (apt/loja oficial) > site oficial do fabricante > flatpak/snap oficial > qualquer outra coisa (explicar o risco antes).
- NUNCA `curl ... | sh` ou script baixado de forum sem ler o conteudo e explicar linha a linha o que faz.
- Antivirus "detectou 47 ameacas" em pop-up do navegador e golpe: nao instalar. Antivirus extra no Linux costuma deixar a maquina lenta; o sistema ja tem o que precisa.
- Extensao de navegador: perguntar para que serve, checar quem publica e quantas pessoas usam, instalar uma por vez e testar.
- App de celular/Android ou iPhone: o TEO orienta pelo caminho da loja oficial (Play Store/App Store) e nao baixa APK de site.

## Desfazer
- Instalou e nao prestou: remover pelo mesmo canal (`sudo apt remove <pacote>`, desinstalador do fabricante, ou "desinstalar app" no menu).
- Guardar o que foi instalado para conseguir voltar atras: antes de instalar, `date -Is >> ~/Documentos/instalacoes.log` com o nome do pacote e a versao.
- Programa que sumiu depois de update: `journalctl --since today | tail -40` e `apt list --upgradable`.

## Freios permanentes
- Toda instalacao, remocao, update de sistema e mudanca de servico pedem licenca.
- Depois de instalar: nunca dizer "pronto" sem rodar o programa e colar a saida real.
- Se a pessoa nao sabe o que quer instalar, oferecer a alternativa que ja existe na maquina (ex.: LibreOffice em vez de Word pago).

## Publico tecnico
- Dev pede dependencias de projeto: usar o gerenciador do proprio projeto (pip install -r requirements.txt, npm ci) em venv, nao apt global; mostrar `python -m venv` e conferir depois.
- Pedem versao especifica: `apt-cache policy <pacote>` / `pip index versions <pacote>` antes de prometer.
- Build a partir do fonte (git clone + make): mostrar os comandos, avisar que compila na maquina e pedir licenca; nunca `sudo make install` sem avisar que sobrescreve arquivos do sistema.
