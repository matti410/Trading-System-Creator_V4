"""
Il contratto che ogni broker del bot rispetta (docs/103 §2): il resto del bot non sa quale broker c'è dietro. Adesso
ci sono BrokerMT5 (bot/broker_mt5.py, l'unico file che parla con MetaTrader 5) e BrokerFinto (bot/broker_finto.py, per
i collaudi). Le crypto (Bybit EU) arrivano con un incarico separato, con un loro file.

Simboli sempre con il nome intero (PEPPERSTONE_RAZOR_EURUSD); ore sempre in UTC; lato 1 = long, -1 = short.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Posizione:
    ticket: int
    simbolo: str
    lato: int
    lotti: float
    prezzo: float                     # il prezzo eseguito all'ingresso
    stop: float
    magic: int
    commento: str
    ora: pd.Timestamp                 # l'apertura, in UTC


@dataclass(frozen=True)
class Esito:
    ok: bool
    ticket: int | None = None
    prezzo: float | None = None       # il prezzo eseguito
    ora: pd.Timestamp | None = None
    stop: float | None = None         # il livello dello stop messo sulla posizione
    messaggio: str = ""


@dataclass(frozen=True)
class Chiusura:
    ticket: int
    prezzo_ingresso: float
    ora_ingresso: pd.Timestamp
    prezzo_uscita: float
    ora_uscita: pd.Timestamp
    lotti: float
    commissione: float                # dollari (negativa = pagata), come i deal di MT5
    swap: float
    profitto: float
    motivo: str                       # «tempo» (chiusa dal bot) o «stop» (dal broker)


class Broker:
    """Il contratto (vedi la testa del file). Ogni metodo si ferma con un errore se il broker non risponde."""

    def ora_ultima_barra(self, simbolo: str) -> pd.Timestamp:
        """L'inizio (UTC) dell'ultima barra del simbolo, anche se è appena cominciata."""
        raise NotImplementedError

    def barre(self, simbolo: str, da) -> pd.DataFrame:
        """Le barre da `da` a adesso, barra in corso compresa: indice UTC, Open, High, Low, Close, Volume, spread."""
        raise NotImplementedError

    def posizioni(self) -> list[Posizione]:
        """Tutte le posizioni aperte del conto (il bot tiene le sue, per magic)."""
        raise NotImplementedError

    def saldo(self) -> float:
        raise NotImplementedError

    def margine_libero(self) -> float:
        raise NotImplementedError

    def margine(self, simbolo: str, lato: int, lotti: float) -> float:
        """Il margine che chiede un ingresso di `lotti`, in dollari."""
        raise NotImplementedError

    def prezzo(self, simbolo: str) -> tuple[float, float]:
        """(bid, ask) di adesso."""
        raise NotImplementedError

    def apri(self, simbolo: str, lato: int, lotti: float, frazione_stop: float, magic: int, commento: str) -> Esito:
        """Un ordine a mercato con lo stop di emergenza: prezzo eseguito × (1 − frazione) per il long, × (1 + frazione)
        per lo short (decisione 4)."""
        raise NotImplementedError

    def chiudi(self, posizione: Posizione) -> Esito:
        raise NotImplementedError

    def chiusura(self, ticket: int) -> Chiusura | None:
        """I prezzi, le ore e i soldi di una posizione chiusa (None se il broker non la trova ancora)."""
        raise NotImplementedError

    def specifiche(self, simbolo: str) -> dict | None:
        """Lotto minimo, passo, massimo e cifre di oggi, per il confronto con il profilo all'avvio (None = non le dà)."""
        return None
