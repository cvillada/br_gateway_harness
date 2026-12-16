"""Agenda de rotinas do TEO (comando /schedule).

O TEO e responsavel pelo codigo e pela decisao; quem DISPARA no horario e o
agendador nativo do sistema operacional (systemd --user no Linux, Agendador de
Tarefas no Windows, launchd no macOS). Este pacote:
  agenda.py   - registro das rotinas em ~/.bgh/schedule/agenda.json
  instalar.py - instala/derruba o timer do SO que chama o gatilho headless
O gatilho roda o MESMO turno de sempre sem tela (bgh.headless.run_once).
Nada aqui toca o core (agent, gate, ferramentas).
"""
