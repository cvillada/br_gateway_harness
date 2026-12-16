"""Entrada de 'python -m bgh'.

O codigo de saida e repassado (SystemExit): sem isso um servico do sistema
(systemd, Agendador, launchd) veria sempre 'sucesso' e nao perceberia falha.
""";

from bgh.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
