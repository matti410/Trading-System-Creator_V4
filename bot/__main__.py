"""
Avvio del bot (docs/103_GUIDA_VM_BOT.md):

    python -m bot <cartella esportata dalla cella 10> <file delle credenziali> <cartella comune dei bot attivi>

Di solito lo lancia bot/avvia_bot.bat (una copia per bot), con i percorsi scritti nel suo CONFIG.
"""
from __future__ import annotations

import sys
import warnings

from .ciclo import avvia


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("Uso: python -m bot <cartella esportata> <file delle credenziali> <cartella comune dei bot attivi>\n"
              "Se lo lanci con un .bat, rifallo da bot\\avvia_bot.bat: ha un percorso in più (ATTIVI).")
        return 2
    warnings.simplefilter("ignore")
    avvia(argv[0], argv[1], argv[2])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
