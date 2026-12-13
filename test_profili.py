"""
Suite di collaudo del profilo di mercato per le crypto (docs/95, lavoro K1).

Si lancia da terminale, dalla cartella del progetto:

    python test_profili.py

Niente rete, niente MetaTrader 5, niente file in dati/: solo tabelle del codice e dati sintetici in una cartella
temporanea. Stampa una riga per collaudo e alla fine «RISULTATO: n/n test superati».

Le impronte di IMPRONTE_DI_PRIMA sono state calcolate con il codice di main 7f07507, prima di K1 (exchange e mercato
nella cella 1, monete_da_testo): con il profilo la stessa cella 1 deve dare la stessa config, la stessa impronta, lo
stesso nome della lista e la stessa cartella delle ricerche (il conto delle prove continua a leggere quelle vecchie).
"""
from __future__ import annotations

import os
import sys
import time
import warnings

import pandas as pd

from engine.fabbrica.config import (cartella_asset, config_standard, confini_standard, impronta_config,
                                    impronta_studio, nome_lista)

warnings.simplefilter("ignore")

ESITI: list[bool] = []


def check(nome: str, ok: bool, dettaglio: str = "") -> None:
    ESITI.append(bool(ok))
    print(f"[{'OK ' if ok else 'NO '}] {nome}" + (f"  ({dettaglio})" if dettaglio and not ok else ""))


# I confini del flusso di prova (scritti a mano: la cella 1 li calcola dai dati)
FLUSSO = {"sbil": [-0.08, 0.07], "pct": [0.41, 0.58], "assorb": 0.0013}
# (exchange, mercato, monete scritte nella cella 1, timeframe, ultima barra, prima barra, flusso)
PROVE = (("BINANCE", "PERP", "BTC, ETH, XRP, SOL, ADA", "M15", "2026-12-13 21:45", "2020-01-01 00:00", FLUSSO),
         ("BYBIT", "SPOT", "ETH", "H1", "2026-12-13 21:00", "2020-01-01 00:00", None),
         ("BINANCE", "PERP", "XRP", "M15", "2026-12-13 21:45", "2020-01-06 08:15", FLUSSO))
# Calcolate con il codice di prima di K1 (main 7f07507): impronta della config, della classifica, nome della lista,
# inizio della ricerca, totale del budget.
IMPRONTE_DI_PRIMA = (
    ("ab4655a8d15026f05f80ec2dcf8f4c610df2da2e6b55bd2a36b351d3ceaf277c",
     "6ce3446266d8b3cbb1b5a22d1cfd72b18e1c686c201c4253e18114d183044e2a",
     "BINANCE_PERP_BTCUSDT+ETHUSDT+XRPUSDT+SOLUSDT+ADAUSDT", "2020-01-02 00:00", 20000),
    ("b66a4034cf7202785255a8e5143fea0e01c758f86d93a6d435dbcb79ad2cb034",
     "446cb83b7b371c5d44a0402dd9228e6313d6ed1d4fdb5879bf39d211beaf73d8",
     "BYBIT_SPOT_ETHUSDT", "2020-01-02 00:00", 20000),
    ("0395c3bf040e33e1b275821a3e459b28382a38d475e132507588bac1844992b5",
     "580ac716fd73171ae093d26e37061f46d1c0d73a5113b4861619878c85932178",
     "BINANCE_PERP_XRPUSDT", "2020-01-07 00:00", 20000),
)


def _config_di_prova(monete, tf, ultima, prima, flusso, mercato):
    confini = confini_standard(tf, pd.Timestamp(ultima, tz="UTC"), pd.Timestamp(prima, tz="UTC"))
    return config_standard(monete, tf, processi=3, confini=confini, orizzonte=21, flusso=flusso,
                           portafoglio={"long": ["E5", "E36"], "short": [] if mercato == "SPOT" else ["E47"]},
                           durata={"long": 16, "short": 8})


def _impronte(config) -> tuple:
    return (impronta_config(config), impronta_studio(config), nome_lista(config["monete"]),
            config["confini"]["inizio"], config["budget"]["totale"])


def _config_identiche() -> None:
    print("\nConfig, impronta, nome della lista e cartella identici a prima di K1")
    from engine.vetrina_fabbrica import monete_da_testo
    for (ex, me, testo, tf, ultima, prima, flusso), attese in zip(PROVE, IMPRONTE_DI_PRIMA):
        monete = monete_da_testo(ex, me, testo)
        oggi = _impronte(_config_di_prova(monete, tf, ultima, prima, flusso, me))
        check(f"I1. {ex} {me} «{testo}» {tf}: impronta, classifica, nome, inizio e budget come prima di K1",
              oggi == attese, f"{oggi}")
        check(f"I2. {ex} {me} «{testo}» {tf}: la cartella delle ricerche è quella di prima",
              cartella_asset("dati", monete, tf) == os.path.join("dati", "fabbrica", f"{attese[2]}_{tf}"))


def esegui() -> int:
    t0 = time.perf_counter()
    _config_identiche()
    print("\n" + "=" * 70)
    print(f"Durata: {time.perf_counter() - t0:.0f} s")
    ok, tot = sum(ESITI), len(ESITI)
    print(f"RISULTATO: {ok}/{tot} test superati  (pandas {pd.__version__})")
    return 0 if ok == tot else 1


if __name__ == "__main__":
    sys.exit(esegui())
