#!/usr/bin/env bash
# Empacota o Motor: roda em qualquer maquina sem clonar o repo.
#   dist/*.whl          -> pip install dist/bgh_motor-*.whl  (cria o comando 'bgh')
#   dist/motor          -> binario unico, e so copiar e rodar
set -e
cd "$(dirname "$0")"

.venv/bin/pip install -q build pyinstaller
rm -rf build dist *.egg-info
.venv/bin/python -m build --wheel
# O binario UNICO nao leva o motor de voz (Piper + onnxruntime + numpy pesam
# ~28 MB). A voz pertence ao SERVICO do Telegram, que se instala por wheel no
# venv; sem o motor o TEO avisa em texto e segue funcionando (medido 18/12/2026).
.venv/bin/pyinstaller --onefile --clean --noconfirm --log-level=WARN \
    --name TEO \
    --add-data "bgh/skills_default:bgh/skills_default" \
    --add-data "bgh/assets:bgh/assets" \
    --exclude-module piper_tts --exclude-module onnxruntime --exclude-module numpy \
    --collect-all vosk --collect-all sounddevice --hidden-import cffi \
    --collect-all pypdf \
    motor_entry.py

echo ""
echo "Artefatos gerados:"
ls -lh dist/ | grep -E "whl|motor$" || ls -lh dist/
