"""
Avvio del bot (docs/103_GUIDA_VM_BOT.md):

    python -m bot <cartella esportata dalla cella 10> <file delle credenziali>

Di solito lo lancia bot/avvia_bot.bat, con i percorsi scritti nel suo CONFIG.
"""
from __future__ import annotations

import sys
import warnings

from .ciclo import avvia


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Uso: python -m bot <cartella esportata> <file delle credenziali>")
        return 2
    warnings.simplefilter("ignore")
    avvia(argv[0], argv[1])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
