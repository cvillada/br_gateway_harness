[Portugues](README.md) | **English** | [Espanol](README.es.md)

# TEO (bgh) - local CLI agent for the user's machine

TEO is the nickname of this harness (br_gateway_harness): the name of the author's
black cat.

A lean harness in Python: agent loop + any OpenAI-compatible endpoint (local or
API), real tools (shell, files, Python, web, documents), persistent memory and
skills that TEO itself creates as it learns. Approval model:
safe commands run directly, dangerous ones ask for human permission.

<img width="1488" height="817" alt="Captura de Tela 2026-12-13 as 14 57 26" src="https://github.com/user-attachments/assets/5776d3b4-4f79-487d-b3f2-cb9a8793ae96" />

<img width="1488" height="817" alt="Captura de Tela 2026-12-13 as 14 57 10" src="https://github.com/user-attachments/assets/6aa363fe-1795-412f-9153-f1c2ae1a6d7c" />

## Installation by operating system (TEO folder + virtual environment)

The pattern is the same on all three systems: create a folder called TEO, create a
virtual environment inside it and install the wheel downloaded from the repo's
Releases page.

### Windows (two-click route - for children and elders)

1. First install Python 3.11 or newer: open https://python.org, click "Download",
   open the downloaded file and tick the box "Add python.exe to PATH" (that is once
   in a lifetime).
2. Open this page in the browser and download the file `INSTALAR_TEO.bat`:
   https://github.com/cvillada/br_gateway_harness/releases/latest
3. DOUBLE-CLICK the `INSTALAR_TEO.bat` file in your Downloads folder.
   Done: it downloads TEO, creates the TEO folder, installs, creates a **TEO** icon
   on the desktop and opens the program by itself. From then on it is just two
   clicks on the TEO icon - no need to touch the Command Prompt ever again.
   (Closing the TEO window closes only that conversation; the icon reopens everything.)

If Windows shows the blue warning "Windows protected your PC", click "More info"
and then the "Run anyway" button (it is because the file has no digital signature
yet; the code is in this very repo).

To chat again later: two clicks on the **TEO** icon on the desktop.
(If the icon does not appear, the shortcut is also at
`C:\Users\YOUR_USER\TEO\abrir-teo.bat`.)

#### Windows (technical route: 2 lines in the Command Prompt)

Requirement: Python 3.11 or newer (https://python.org; tick "Add python.exe to PATH").
Open the Command Prompt (cmd) and paste, one line at a time:

```batch
curl -L -o %USERPROFILE%\install_te.ps1 https://raw.githubusercontent.com/cvillada/br_gateway_harness/main/scripts/install_te_win.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File %USERPROFILE%\install_te.ps1
```

The script does everything alone: downloads the wheel from the newest Release,
creates the folder `%USERPROFILE%\TEO`, creates the virtual environment, copies the
wheel into it, runs pip install and opens TEO (the first time, the setup assistant
starts by itself).

To chat again: `cd %USERPROFILE%\TEO`, `.venv\Scripts\activate`, `bgh`.
Settings and history live in `C:\Users\YOUR_USER\.bgh`. Use Windows Terminal (it
comes with Windows 11); the old Command Prompt works, but with fewer visual
resources.

#### Windows (manual method, if you prefer step by step)

1. On the Releases page download the file `bgh_motor-...-py3-none-any.whl` (it goes
   to your user's Downloads folder; the version number appears in the middle of the
   file name).
2. Open the Command Prompt (cmd) and run, line by line. In the `pip` command,
   replace `version-number` with the number in the downloaded file name
   (e.g. 0.2.8):

```batch
mkdir TEO
cd TEO
python -m venv .venv
.venv\Scripts\activate
pip install "%USERPROFILE%\Downloads\bgh_motor-version-number-py3-none-any.whl"
bgh
```

If pip says the file does not exist, find out where it landed:

```batch
dir /s /b %USERPROFILE%\Downloads\bgh_motor*
```

and use the full path that appears in the command line above (or move the `.whl`
into the TEO folder and install it by name from inside it).
In PowerShell, replace `%USERPROFILE%` with `$env:USERPROFILE`.

3. To use it again in another session: `cd TEO`, `.venv\Scripts\activate`, `bgh`.

Settings and history live in `C:\Users\YOUR_USER\.bgh`. Use Windows Terminal (it
comes with Windows 11); the old Command Prompt works, but with fewer visual
resources.

### macOS (practical install: 2 lines)

Requirement: Python 3.11 or newer (if missing: install from
https://python.org/downloads or, if you have brew, `brew install python@3.12`).
Open Terminal and paste, one line at a time:

```bash
curl -L -o install_te.sh https://raw.githubusercontent.com/cvillada/br_gateway_harness/main/scripts/install_te.sh
bash install_te.sh
```

The script does everything alone: downloads the wheel from the newest Release,
creates the folder `~/TEO`, creates the virtual environment, copies the wheel into
it, runs pip install, creates a shortcut to open TEO without a terminal - an icon
called **TEO** on the desktop (on macOS, `TEO.app` in the Finder; on Linux, a `TEO`
launcher) - and opens the program (the first time, the setup assistant starts by
itself). The installer also asks the language (Portuguese, English or Spanish) and
the whole screen starts in it.

#### macOS (manual method, if you prefer step by step)

```bash
mkdir TEO && cd TEO
python3 -m venv .venv
source .venv/bin/activate
pip install ~/Downloads/bgh_motor-*.whl
bgh
```

If pip complains that it found more than one file, delete the old `.whl` files from
the Downloads folder and run the command again. To use it again: `cd TEO`,
`source .venv/bin/activate`, `bgh`. Settings and history live in `~/.bgh`.

### Linux (practical install: 2 lines)

Requirement: Python 3.11+ with venv (Ubuntu/Debian:
`sudo apt install python3 python3-venv`). In the terminal, one line at a time:

```bash
curl -L -o install_te.sh https://raw.githubusercontent.com/cvillada/br_gateway_harness/main/scripts/install_te.sh
bash install_te.sh
```

It works exactly as on macOS (same script): creates `~/TEO` + venv, downloads the
wheel from the newest Release, installs, creates the desktop shortcut with the cat
icon and opens TEO.

#### Linux (alternatives)

Straight from the cloned repo:

```bash
cd br_gateway_harness
bash install.sh   # installs and goes straight into the setup assistant (single flow)
bgh               # chatted, done
```

Or the manual method with venv (copying the wheel to `~/TEO`), same as macOS above.

### Without Python (any system)

Since v0.2.76 there is NO `TEO.exe`: it tripped the Defender heuristic alert
(`Trojan:Win32/Wacatac.B!ml`) because of the PyInstaller --onefile packaging. The
official Windows route is `INSTALAR_TEO.bat`: two clicks download the wheel (a plain
Python zip), create `%USERPROFILE%\TEO`, build the virtual environment and put a TEO
icon on the desktop. If the machine has no python, the installer fetches one for you
(winget or python.org, per-user mode - no administrator password).

Each Release brings the ready binary for your system: `TEO-macos` (macOS, for Macs
with Apple chip - M1, M2, M3, M4) and `TEO` (Linux). On Windows the route is the bat.
In v0.2.69 the old names (`motor.exe`, `motor-macos`, `motor`) stay attached too, for
anyone who already had those links saved; from v0.2.70 only the new name counts.
Just download and run. Intel Mac: use the step by step with Python above
(works on any Mac). On Linux, run `TEO` on the same distribution where it was
built (or use the Python route, which works on any of them).

The assistant can be redone at any moment with `bgh setup`. If the person opens TEO
without ever having configured it, the assistant starts by itself right away (no
command to memorize). In the assistant they choose the provider (1-4), confirm URL
and model name (Enter accepts the default), paste the key if the server asks - and
there is a connection test with self-correction: if it says "asks for a key", it
asks for the key right there and tests again. Everything lives in
`~/.bgh/config.json` with permission only for the user (600); the key is only sent
to the URL the user registered.

`bgh doctor` Diagnoses the user's machine and the connection to the model.

## Supported providers (setup presets)

| Preset | What it is | base_url |
|--------|------------|----------|
| deepseek | DeepSeek API (cloud, easiest) | https://api.deepseek.com/v1 |
| nubesbr  | hosted AI server (public) | https://ia.nubesbr.com/v1/ (adjustable) |
| local    | llama.cpp / LM Studio on this machine | http://127.0.0.1:30000/v1 |
| other    | any OpenAI-compatible endpoint | (you type it) |

Ready for 27B and larger models: configurable context budget
(`context_budget_chars`, default 250000), automatic conversation compression and a
tolerant dispatch for malformed JSON from quantized models. The setup assistant
inherits the server limit in three ways: a llama.cpp engine publishes `n_ctx`
(`props`), OpenRouter-style APIs publish `context_length`, and APIs that publish
nothing (DeepSeek, Anthropic...) come from the public models.dev catalog. The value
is set by itself - it never asks the user for a number; with no source at all, the
provider default applies. When the provider delivers more than the reading cap, the
footer warns ("cap; the server delivers N tokens"). Output per answer up to 8192
tokens (`max_tokens`), enough to write a ~28 thousand character HTML document in one
round; heavy writing sessions can use `/ctx 300000`. Fine tuning: `/ctx` on screen.

Step limit per request: one request can take a lot of work (open pages, run commands,
check files, write a document). So the TEO does not run for hours without telling you: it
has a limit of **120 steps per request**. If the work is not over, it does NOT invent the
rest: it stops, shows `NOT DONE YET`, keeps the conversation and asks you to write
`continue` - it resumes from where it stopped, with the data it already had. `/cap 60`
changes the limit, `/cap 0` removes it (it can take long then; ESC or CTRL+C stop) and
`/cap` alone shows the value in use. The default (120) is saved in the config.

## Chatting

The chat opens with the `you>` line always at the bottom and the
messages go into the terminal's own natural scrollback - the mouse wheel and the
scrollbar of YOUR terminal scroll the conversation, and when you leave the text is
still there to re-read. Without an interactive terminal (pipe/script) it falls back
to classic mode by itself. To turn the interactive screen off: `"tui": false` in
`~/.bgh/config.json`.

The window opens maximized and titled **TEO Agent**: in a small window the bottom
bar (meter, keys, "running" sign) would not fit. On Windows the maximization uses
the console API; on Linux and macOS the request is sent to the terminal, and a
terminal that does not accept it simply keeps its current size.

When you send a question, the request trail appears for a moment above the input
line: START -> AGENT -> TOOL -> MODEL -> SCREEN. The lit step is the one holding the
request at that moment, with the real time beside it, and the trail folds away when
the answer arrives (the trail only appears for a request to the agent: slash
commands and the file menu do not draw it). Below the steps are the tokens of each
piece (input under AGENT, output under MODEL, total under SCREEN), abbreviated:
800, 2.00k, 1.20M. To turn it off: `/stage off`.

Stopping and re-reading (designed for elders and children - a single touch):

| Key | What it does |
|-----|--------------|
| CTRL+C or ESC while answering | STOPS answering and gives the prompt back at once |
| ENTER with text while answering | warns the current turn; the model reads it on the next round |
| CTRL+C twice in a row | safety exit if something gets stuck |
| Mouse wheel or your terminal scrollbar | re-read the text that scrolled up |
| CTRL+C with an empty line | closes TEO (ESC never closes by itself) |
| Ctrl+J, or ending the line with `\` and ENTER | new line at the `you>` prompt (write on several lines; in Windows cmd Alt+Enter is full screen) |

The fixed bottom bar always says what to press; while answering it shows
"answering... TO STOP: CTRL+C or ESC".

Quick shortcuts (they do not ask permission, they only show):

| Shortcut | What it does |
|----------|--------------|
| `/` | at the START of the line opens the command list (arrows choose, typing filters, ENTER runs it); after some text (e.g. `veja /`) opens the FOLDER browser from the root - arrows move, ENTER enters, `..` goes up; in simple mode, lists |
| `@` | with an empty line opens the file menu of the current folder to attach (arrows choose, ENTER picks and ENTER again attaches); in simple mode, lists the files |
| `@<file>` | attaches the file; then just ask about it. PNG/JPG/WEBP/GIF/BMP go as an IMAGE to the model's vision (up to 5 MB); writing the image path in the message also attaches it |
| `/ls <folder>` | lists a specific folder (no menu) |

Commands:

| Command | What it does |
|---------|--------------|
| `/model` | lists the models published by the server |
| `/model <name or number>` | switches the model (saved in the config) |
| `/provider` | lists the registered providers (e.g. 1 deepseek, 2 local) |
| `/provider <name or number>` | switches the provider in use right now (saved) |
| `/thinking on\|off` | shows or hides the gray block on screen (the model keeps thinking); advanced: level sent to the server auto off minimum low medium high xhigh max ultra |
| `/stage on\|off` | shows or hides the request trail while answering (fixed screen only) |
| `/ctx` | context meter; `/ctx <number>` sets the limit and saves it (e.g. `/ctx 65000`; accepts 65k) |
| `/cap` | how many steps the TEO may take in one request (default 120). `/cap 60` changes it, `/cap 0` removes the limit (it can take long; ESC/CTRL+C stop), `/cap` alone shows the value. Also accepts `off` and `unlimited` |
| `/setup` | fixes or registers a provider without leaving TEO (same assistant as `bgh setup`) |
| `/doctor` | connection and machine diagnosis on the screen itself |
| `/update` | checks for a new version on GitHub; if there is one, asks permission and installs (same version: says everything is fine) |
| `/mem <text>` | saves a preference of yours in the memory |
| `/language` | switches the screen language: 1) Portugues  2) English  3) Espanol (saved). Shortcuts: `/lingua`, `/idioma` |
| `/voz` | accessibility: reads every answer out loud with the system voice (speech-dispatcher/espeak on Linux, System.Speech on Windows, `say` on macOS); type it again to turn off; ESC silences. Shortcut: `/voice` |
| `/fundo` | screen background color: white, yellow, green, blue, red, black or `default`; the letters change on their own to stay readable (light background = dark letters). Shortcut: `/background` |
| `/fonte` | letter size: 1 normal, 2 large, 3 larger, 4 huge. On Windows it changes right away; on Linux/macOS it reopens the window with zoom (or teaches your terminal keys). Shortcut: `/font` |
| `/ditar` | accessibility: write by SPEAKING. TEO listens to the microphone, transcribes in the screen language and puts the text on the line for you to check before ENTER. The language model (pt/en/es, ~55 MB) is downloaded once on first use; after that it works offline and the sound never leaves your computer. Shortcuts: `/ditar`, `/dictar`. On the fixed screen F2 does the same, and with an EMPTY line TWO spaces in a row also do it (a single space is a normal space; one beep means it started listening, another that it stopped; ESC cancels) |
| `/limpar` | deletes the drafts TEO creates in the `scratch` folder (run_python scripts, voice texts and command temporary files) and reports the space freed; it asks first and never touches conversation, memory or skills. With a size (`/clean 5GB`) it only changes the startup full-folder warning (default 3 GB). Shortcut: `/clean` |
| `/sessoes` | lists the saved conversations (date, subject, messages). `/abrir <number>` goes back to one; the open conversation is saved too. Shortcuts: `/sessions`, `/sesiones`; `/open` |
| `/handoff [folder/name]` | saves a .md in the folder you choose (or this one) with what was done, where we stopped and the next steps, to continue another day; TEO finds and reads that file when you ask to continue |
| `/buscar <word>` | looks for a word in the conversation and shows the snippets (you, TEO and tool). Shortcut: `/find` |
| `/exportar [name]` | saves the conversation in `~/Documentos` as plain text, to send to someone. Shortcut: `/export` |
| `/erro` | shows the last recorded technical error, ready to copy and ask for help. Shortcut: `/error` |
| `/aviso` | turns on/off the beep and system notification when a long turn ends or when TEO is waiting for your answer (license). Shortcut: `/notify` |
| `/simples` | simple screen: hides the request trail and the tool name - for a child or anyone distracted by too much information. Shortcut: `/simple` |
| `/reserva <number>` | backup provider: if the main one does not answer, TEO tries this one ONCE in the turn and goes back to the main one next turn; `/reserva off` turns it off. Shortcut: `/reserve` |
| `/telegram` | telephone channel: register the bot key, see the state or delete; the request arrives in the chat and the answer goes back to the same chat (numeric permission menu in the conversation) |
| `/schedule` | scheduled routines: TEO runs by itself at the time (1min to 1x/day or a set hour 07:30); create, list, turn off and delete. Shortcut: `/agenda` |
| `/new` `/skills` `/help` `/exit` | new conversation (the current one is saved in sessions), skills, help, quit |

Language: TEO speaks Portuguese (factory default), English and Spanish. The installer
asks the language at the start and `/language` switches it at any moment, right away
- banner, help, menus, permission, warnings and the bottom bar. Commands work in the
three languages on any screen language (`/ajuda`, `/nova`, `/modelo`, `/pensamento`,
`/sair`...), and the model starts answering in the chosen language (if the person
writes in another language, it answers in the language of the message).

New version: on startup TEO checks by itself (once, without blocking the screen)
whether there is a new version and says "a new TEO version is available (vX.Y.Z). To
update, type `/update`". With no internet it says it could not check and keeps
working; `update_check` in `~/.bgh/config.json` turns the check off.

Icon: the desktop shortcut comes with the TEO cat - Linux (`.desktop` with `Icon=`),
Windows (shortcut with `teo.ico` and the exe with the icon) and macOS (`TEO.app` built
with `teo.icns`). The icons live in `bgh/assets/` and are generated by
`scripts/make_icons.py` (no dependencies). If on macOS the shortcut shows up as a
white scroll (older install), run `scripts/consertar_icone_mac.sh`: it fixes it
without reinstalling.

- Model thinking: if the server returns `reasoning_content`/`reasoning` (llama.cpp
  with Qwen thinking, DeepSeek-R1 etc.), it appears as `thinking> ...` before the
  answer.
- Context: after each answer comes `context: NN% of 250000 chars`
  (green/yellow/red); at 85% the bottom bar turns to the alert color and the next
  heavy round compacts the conversation into a summary by itself (TEO says so on
  screen while compacting). If the server refuses the size, it compacts and tries
  again instead of stopping. The meter moves at every round (not only at the end) and,
  when the conversation is already past the threshold, compaction runs at the END of a
  long turn - the next one starts with room. The compaction point is adjustable:
  `context_compress_pct` in `~/.bgh/config.json`; with `summary_model` a smaller model
  can do the summary.

## Browser screen (the same TEO, with buttons)

Whoever opens TEO - from the desktop icon or typing `bgh` - chooses how to use it:

      How do you want to use TEO?
        1. On the browser screen (pretty, with buttons)
        2. In the terminal (as always)
        3. Settings
        4. Quit

- Option 1 opens the SAME conversation on a browser screen at `127.0.0.1` on a
  free port: big letters, a Send button, the model draft collapsed, a "What TEO
  is doing" panel and the context meter. Nothing to install, no internet: the
  browser the person already has.
- Permission: the four paths become big buttons. If nobody answers (tab closed,
  computer asleep), TEO does NOT do it - fail closed, like the lone Enter in the
  terminal.
- Switch screens without leaving: `/tela` (or `/screen`, `/pantalla`, `/app`,
  `/navegador`) in the terminal opens the browser; the **Terminal** button on the
  browser screen takes you back.
- A quoted document becomes a link: the path TEO writes (PDF, DOCX, XLSX, CSV,
  image, TXT...) is clickable and opens in another window, without losing the
  conversation. Only files inside your folders and of a known type open.
- Option 3 (Settings) changes what used to live only in the file: open to the
  network (warning plus typed confirmation), language and model. It is saved in
  `~/.bgh/config.json`; `bgh app --local` ignores the network for that run only.
- Same core: memory, conversation, tools and permissions. Only the shell changes.
- For access from outside the house use an SSH tunnel or Tailscale - do not open
  a port on the router.
- Shortcuts: `bgh app` (straight to the browser), `bgh chat` (straight to the
  terminal).
- Screen size: opens at 75% (fits a notebook window, with the footer and the
  hint visible). `/zoom 100` (or 90/110/125) makes it bigger; `/zoom auto` lets
  the screen choose. In the terminal the letter size is `/font`.

## Seeing the screen and reading sites with login (0.2.37 to 0.2.39)

- `ver_pagina`: TEO opens your page (a .html file or an address) in a real browser
  and LOOKS at it: the text that only appears after JavaScript runs, the console
  errors and a screenshot. It serves to check what TEO itself just built (the
  development loop) and to read a page that builds its content with JavaScript.
  No permission needed - it is the same as opening and looking.
- `ver_tela`: a screenshot of YOUR screen, for the logged-in site case: you sign
  in with your browser, leave the page open and ask "look at my screen". It asks
  permission first, because the shot takes everything open on the screen.
- Logged-in sites, reading the TEXT (better than an image for mail lists,
  reports and tables): `/site open https://...` opens a TEO browser window for
  YOU to sign in; close the window and ask for the reading. If the site offers
  "keep me signed in", tick it - a session cookie alone is not kept.
- `/site` shows whether a login is stored; `/site forget` erases everything
  (cookies and sessions). TEO never types a password, never clicks "sign in" and
  never automates a session: you are the one who signs in.
- The TEO browser uses its own profile (`~/.bgh/navegador`), separate from your
  personal browser - it does not touch your passwords or tabs.
- Tables in the answer now come out as a real table on the browser screen, and a
  document path (including .html) becomes a link that opens in another window.

## Telephone: TEO on Telegram (0.2.72)

The same TEO, no screen: you send a message to the bot on your phone, it runs on your
machine and answers back in the SAME chat that asked. Useful to ask for something from
afar (check a folder, find a file, send a notice) without opening the terminal.

| What you do | What happens |
|-------------|--------------|
| type `/telegram` in the bar | numeric menu with 4 options: register key, see state, START AGAIN, delete |
| create the bot at `@BotFather` and paste the key | TEO tests the key right away and says if it is not valid |
| send `/start` to the bot, then `/telegram` (who talks) | TEO shows the number of YOUR chat, you do not need to know it by heart |
| send the question to the bot | it runs on the machine and answers in your chat; the top of the chat shows "typing..." while the turn runs and the notice "working on it: ..." goes to the same chat |
| type `/ajuda` (or `/help`, `/ayuda`) or just the bar `/` | the gateway sends the command list back RIGHT AWAY, in the chat: those are the SAME commands as on screen, without going through the model |
| answer the permission menu in the chat itself | 1 this time, 2 in this conversation, 3 always, 4 no (the same menu as on screen) |

Rules that apply here:

- Only the owner and the closed list of chats may send. With no owner registered the bot stays mute.
- Stickers, photos and polls never become a request.
- The bot key lives in `~/.bgh/config.json` (permission 600) and on screen only the mask
  shows (example: `9266...X0`).
- The gateway RE-READS `~/.bgh/config.json` every cycle: switching models from
  the panel needs no manual restart; the next request already uses the new one and
  the owner gets ONE short notice in the chat.
- Changing the TEO code requires starting it again: use the START AGAIN option of
  `/telegram`. Otherwise the gateway keeps running old code until the next login.
- One window reads the bot at a time (Telegram allows only one). If "more than one window
  is reading this bot" appears, take the other window down first.
- With no window open nothing dangerous runs: a request that needs permission stays stopped
  waiting for your answer in the chat for 5 minutes and is then refused.

The command that keeps the gateway on (the system service calls it by itself):

```bash
.venv/bin/python -m bgh telegram          # turns on now (Ctrl+C to leave)
.venv/bin/python -m bgh telegram --quem   # shows who talked to the bot
.venv/bin/python -m bgh telegram --status # tells whether the service is active
.venv/bin/python -m bgh telegram --parar  # takes the service down
```

## Scheduled routines (/schedule)

A routine is a request TEO runs by itself at the time, without you being in front of the
screen. Possible intervals: 1min, 5min, 30min, 1h, 2h, 5h, 6h, 8h, 12h, 1x/day, or a set
hour in the format 07:30. Type `/schedule` in the bar to create, list, turn off or delete.

The system scheduler itself keeps the time (systemd timer on Linux, Task Scheduler on
Windows, launchd on macOS); TEO wakes when the system calls and runs the turn without a
screen, without touching the conversation open in your window.

## Security (simple menu for the user)

- Safe command: runs without asking.
- Deleting a file (even a single one), overwriting an existing one, Python code that
  deletes, disk, service, sudo, pip install: they always ask permission in a clear
  screen with a numeric menu:
  `[1] Yes, this time  [2] Yes, and do not ask again in this conversation  [3] Yes,
  always (when it makes sense)  [4] No / cancel` - Enter alone or a wrong number =
  NO.
- "Always" becomes a permanent rule in `command_allowlist` in config.json; review it
  with `bgh approvals` (or `bgh approvals remove <n>` / `bgh approvals clear`).
- Python code that deletes a file is read from the program SYNTAX TREE (AST), not from
  the text: odd ways of calling remove/unlink/rmtree and aliased imports ask permission;
  `l.remove(2)` on a LIST does not (it is not deleting a file).
- Hard floor no approval can cross: rm -rf /, fork bomb, dd onto a physical disk.
- Writing to a sensitive path (/etc, ~/.ssh, .env) asks for permission.
- A command that touches several dangerous rules asks for permission ONCE, listing
  the concerns together - before it was several questions in a row.
- Permission pending on the fixed screen: the menu appears in the message area and
  the footer changes to "PERMISSION PENDING"; the person answers the number + ENTER
  (or ESC = no).

## Autonomy (solving alone, without infinite loops)

- Missing a Python library? TEO confirms it is missing, looks up the right name if
  needed, calls `instalar_pacote(pacote, motivo)` - the permission appears to the user
  with the reason in simple words - installs via pip and goes on with the task.
  `pip install` through `run_command` goes through the same permission (no side door).
- Reminder: when the person asks "warn me in 20 minutes", TEO sets a notice on its own
  screen (with beep and notification, if `/aviso` is on) - it works while TEO is open,
  and TEO says that in the answer.
- Documents in `.docx`, `.xlsx` and `.pdf`: `make_document` creates all three. A missing
  library (python-docx, openpyxl or reportlab) is installed ON THE SPOT with the same
  permission - the TEO package does not grow because of them.
- Anti-loop (hard rule): an IDENTICAL call repeated 3 times is cut before running
  ("LOOP DETECTED"); 5 failures in a row close the turn with an explanation to the
  user, instead of insisting forever. The round limit per turn stays as the final cap.

## How it learns

- `memory` (SQLite in ~/.bgh/memory.db): target=user keeps who the user is and how
  they like answers; target=note keeps machine facts. Everything comes back into the
  system prompt of the next conversations.
- Memory is looked up by SUBJECT (SQLite FTS5 index, with a plain search when the build
  lacks it): the SEARCH is deliberately WIDE (an old preference is never lost), but the
  block that travels with each request is chosen by how many words it shares and by the
  SQLite ranking (bm25); a user preference weighs more than a machine note.
- The fixed opening prompt takes 30 recent memories + up to 10 chosen by the last request
  - an old preference comes back by subject, not by date.
- A permanent request ("my name is...", "I prefer...", "from now on...") is saved even
  if the model forgets.
- `skill` (SKILL.md in ~/.bgh/skills): when it finds a procedure that worked, TEO
  creates/updates its skill. Factory skills live in `bgh/skills_default/` in the
  repo: they travel inside the wheel and the binary and are the base of every
  install (the machine's TEO can still add its own on top).

### Factory skills (19) - what each one covers

| group | skills |
|---|---|
| Machine repairs | audio, wifi, impressora, hardware-troubleshooting, software-troubleshooting, videochamada-e-camera |
| Files and documents | arquivos-e-fotos, document-writing, instalar-app-com-seguranca |
| Coding work | dev, dev-web, tdd, python-best-practices, spec, landing-page-design-senior |
| People and communication | email-e-whatsapp, escola-e-tarefa, golpe-e-seguranca |
| Information | internet-research |

Every SKILL.md starts with a header (frontmatter) whose `name:` matches the folder
and whose `description:` is at most 110 characters. The description is the trigger:
it is what shows up in the system prompt index and makes the model call
`action=load` before the subject. Going over 110 characters gets the phrase cut in
the middle of the index; missing frontmatter makes the skill invisible. Both are
covered by tests in `tests/test_smoke.py`, which walks every skill in the repo.

## Format checker (TEO in control)

The format rules the person gives (no bold, one item per line, a maximum number of
sentences, short answer, with or without a table, concrete numbers, the file path) are
checked in PYTHON on the final text - it does not depend on the model obeying.

- What has a mechanical fix (leftover asterisk, bullet becoming '- ', a table without a
  separator row, misaligned columns) is fixed on the spot, without rewriting content.
- What needs rewriting (too many sentences, a forbidden table, a number that vanished)
  becomes ONE extra call asking ONLY for the broken rule - with the cap and the numbers
  that went missing.
- The screen reports what was fixed. The history keeps the repaired version (the repair
  order never enters the conversation).
- On/off: `/conferir` (also `/check`, `/revisar`). In config: `format_checker`.

## User cognitive profile (observed, never asked)

- TEO builds the profile of whoever uses the machine by ITSELF: it WATCHES what the
  person types and never runs a questionnaire. No asking "do you consider yourself
  analytical?".
- What the observation produces: the four DISC factors (D dominance, I influence, S
  steadiness, C compliance), the average length of the requests, how often the person
  corrects the route and how often she approves the delivery.
- Files: `~/.bgh/profile.json` (+ `profile.seen.json`). Every TEO installation has its
  own, so the improvement works for anyone using the assistant.
- The descriptive lines go into the system prompt, in the USER COGNITIVE PROFILE block,
  right below the preferences the person stated.
- An order given twice becomes an enforced rule (example: "short answer"). An order
  given once stays noted and is not charged - a one day whim does not become a demand.
- Enforcement priority: the current request > the user's memory > the observed profile.
- Tool `perfil(action=ver)` shows what was observed; `perfil(action=zera)` restarts from
  scratch and asks permission before deleting.
- With not enough turns (fewer than 4) the profile exists on disk but says nothing: the
  turn runs exactly as it did before.

## Images generated on the machine

- The tool `gerar_imagem(prompt, tamanho, destino)` talks to the image server
  (`imagens_url` in config; default http://127.0.0.1:8190/v1).
- destino='entrega' saves into `~/Documentos/imagens` named `2026-12-08-subject.png`
  (the file stays there for the person to take; nothing is deleted from it).
- destino='rascunho' saves into `~/.bgh/scratch/imagens` (covered by `/limpar`).
- The answer returns the ABSOLUTE PATH of the PNG. With no server up, TEO says what to
  start and does not invent an image.

## Layout

```
bgh/                agent package
  cli.py            command entry (chat / setup / doctor / approvals)
  i18n.py           every on-screen phrase in the 3 languages (pt/en/es)
  tui.py            FIXED SCREEN (prompt_toolkit): input at the bottom, scrolling, stop button
  chat_core.py      chat core shared by both screens (commands, turns)
  agent.py          loop + streaming + compression + session + stop button
  llm.py            OpenAI-compatible client (stream + reasoning + thinking toggle)
  approvals.py      permission gate (numeric menu)
  prompts.py        system prompt per language (identity + memory + skills)
  palco.py          request trail drawn while TEO works
  assets/           the cat icon (png/ico/svg) used by the desktop shortcut
  checker.py        format checker (the request's rules verified in Python)
  tools/perfil.py   cognitive profile observed from the talk (no questionnaire)
  tools/            run_command (interruptible), run_python, read/write/search, web, memory,
                    skill, document, reminder, gerar_imagem, perfil
  skills_default/   factory skills (copied to ~/.bgh/skills at setup)
  headless.py       turn WITHOUT A SCREEN (runs the request with no window; no permission, dangerous is refused)
  schedule/         marked routines (/schedule): agenda + system scheduler + trigger
  telegram/         telephone channel: bot, resident gateway, permission menu in the chat, service
tests/test_smoke.py offline tests (no model)
pyproject.toml      packaging (wheel)
build.sh            builds wheel + single binary
scripts/            installers for Windows/macOS/Linux + make_icons.py
```

All user state lives in `~/.bgh/` (config.json 600, memory.db, skills/, session.json).

## Tests

```bash
.venv/bin/python tests/test_smoke.py
```

## Distributing without cloning the repo

```bash
bash build.sh
```

It generates in dist/:
- `bgh_motor-<version>-py3-none-any.whl` (works on Windows, macOS and Linux) - on the
  client machine: `pip install bgh_motor-*.whl` and the `bgh` command exists.
- `TEO` - single binary for Linux (same machine/architecture): copy it to the
  client and run `./TEO`. The `TEO-macos` (macOS)
  binaries are built by GitHub Actions on each tag and attached to the Release.

## Documentation

- `docs/ARQUITETURA.md` - how TEO works inside (modules, security, stop button, tests, packaging).
- `docs/CHANGELOG.md` - what each version delivers.
- `docs/DESENVOLVIMENTO.md` - the single source for whoever edits the code (measured state, rules, release cycle).
- `docs/TEO_SPEC.md` - system specification, written to rebuild TEO from scratch.

## Next round roadmap

- Permission menu also in non-interactive mode (cron/-q) with `--yes`.
- Package for other distributions (the `TEO` binary is built on the target machine).

===============================================================================
>>>>  READ THIS BEFORE CLOSING THE PAGE  <<<<
===============================================================================

TEO was born from the hands of a Brazilian developer, built from scratch, and it
stays his and yours: the program is open, the code is yours, forever.

But there is an invisible cost behind the screen: the brain that makes TEO think
when the user's local server cannot handle it. If TEO has already helped you write
an e-mail, fix a folder, turn a photo into an invoice or solve whatever on your
machine, there is a simple and direct way to give back:

              >>>>  SUBSCRIBE IA.NUBESBR.COM  <<<<

              https://ia.nubesbr.com

Your subscription pays for the server that makes TEO think and keeps this project
alive - no ads, no selling your data, no tricks. Subscribers use the server model
side by side with TEO: just register the provider (TEO asks for the key once) and
talk.

Each subscription funds the next version. Thank you for reaching the end of the
README - whoever reads everything deserves to know who keeps the light on.

===============================================================================

## License

MIT (file `LICENSE` at the root): use, study, modify and distribute.
