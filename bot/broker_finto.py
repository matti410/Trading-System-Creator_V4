"""
Il broker finto dei collaudi (docs/103 §7): non parla con MT5 e non manda ordini. Ha le barre vere di ogni simbolo e
un orologio: a ogni passo la barra in corso è conosciuta solo nel primo prezzo (Open = High = Low = Close); gli
ordini si riempiono all'Open della barra in corso; lo stop si gioca sulle barre come il motore (motore_veloce._tocco:
un'apertura oltre lo stop esce all'Open, se no al livello dello stop), sulla barra d'ingresso compresa.

    b = BrokerFinto(barre, specifiche, saldo=10_000)
    b.vai(t)          # la barra che comincia a t è la barra in corso di ogni simbolo che ce l'ha
    b.gioca(t)        # la barra t è finita: gli stop toccati nella barra chiudono le posizioni

Lo stop non si arrotonda (il motore non arrotonda): i prezzi del collaudo sono quelli del motore, al bit.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from engine.motore_veloce import _tocco

from .broker import Broker, Chiusura, Esito, Posizione


class BrokerFinto(Broker):

    def __init__(self, barre: dict, contratto: dict | None = None, saldo: float = 10_000.0,
                 rifiuta: int = 0):
        self.dati = {m: df.sort_index() for m, df in barre.items()}
        self.indici = {m: pd.DatetimeIndex(df.index) for m, df in self.dati.items()}
        self.contratto = contratto or {}
        self._saldo = float(saldo)
        self.adesso = None
        self.aperte: dict[int, Posizione] = {}
        self.chiuse: dict[int, Chiusura] = {}
        self.storia: dict[int, Posizione] = {}         # ticket -> la posizione aperta (anche dopo la chiusura)
        self.prossimo = 1
        self.rifiuta = int(rifiuta)          # quanti ordini rifiutare (collaudo dei tentativi)
        self.ordini = []

    # ------------------------------------------------------------ l'orologio
    def vai(self, t) -> None:
        self.adesso = pd.Timestamp(t)

    def _k(self, simbolo: str) -> int:
        """La posizione dell'ultima barra iniziata entro adesso."""
        return int(self.indici[simbolo].searchsorted(self.adesso, side="right")) - 1

    def gioca(self, t) -> None:
        """La barra che comincia a `t` è finita: per ogni posizione del simbolo con quella barra, lo stop (motore)."""
        t = pd.Timestamp(t)
        for ticket, p in list(self.aperte.items()):
            idx = self.indici[p.simbolo]
            i = int(idx.searchsorted(t))
            if i >= len(idx) or idx[i] != t:
                continue
            r = self.dati[p.simbolo].iloc[i]
            uscita = _tocco(p.lato, float(r["Open"]), float(r["High"]), float(r["Low"]), p.stop, np.nan)
            if not np.isnan(uscita):
                self._chiudi(p, float(uscita), t, "stop")

    # ------------------------------------------------------------ il contratto
    def ora_ultima_barra(self, simbolo: str) -> pd.Timestamp:
        k = self._k(simbolo)
        return self.indici[simbolo][k] if k >= 0 else None

    def barre(self, simbolo: str, da) -> pd.DataFrame:
        k = self._k(simbolo)
        idx = self.indici[simbolo]
        a = int(idx.searchsorted(pd.Timestamp(da)))
        df = self.dati[simbolo].iloc[a:k + 1].copy()
        if len(df) and idx[k] == self.adesso:          # la barra in corso: solo il primo prezzo
            o = float(df["Open"].iloc[-1])
            for c in ("High", "Low", "Close"):
                df.iloc[-1, df.columns.get_loc(c)] = o
            df.iloc[-1, df.columns.get_loc("Volume")] = 1.0
        return df

    def posizioni(self) -> list[Posizione]:
        return list(self.aperte.values())

    def saldo(self) -> float:
        return self._saldo

    def margine_libero(self) -> float:
        return float("inf")

    def margine(self, simbolo: str, lato: int, lotti: float) -> float:
        return 0.0

    def prezzo(self, simbolo: str) -> tuple[float, float]:
        o = float(self.dati[simbolo]["Open"].iloc[self._k(simbolo)])
        return o, o

    def apri(self, simbolo: str, lato: int, lotti: float, frazione_stop: float, magic: int, commento: str) -> Esito:
        self.ordini.append(("apri", simbolo, lato, lotti, magic, commento, self.adesso))
        if self.rifiuta > 0:
            self.rifiuta -= 1
            return Esito(False, messaggio="rifiutato (collaudo)")
        prezzo = self.prezzo(simbolo)[0]
        stop = prezzo * (1 - frazione_stop) if lato == 1 else prezzo * (1 + frazione_stop)
        ticket = self.prossimo
        self.prossimo += 1
        self.aperte[ticket] = Posizione(ticket, simbolo, int(lato), float(lotti), prezzo, float(stop), int(magic),
                                        commento, self.adesso)
        self.storia[ticket] = self.aperte[ticket]
        return Esito(True, ticket, prezzo, self.adesso, float(stop))

    def _chiudi(self, p: Posizione, prezzo: float, ora, motivo: str) -> None:
        del self.aperte[p.ticket]
        profitto = (prezzo - p.prezzo) * p.lato * p.lotti * float(self.contratto.get(p.simbolo, 1.0))
        self._saldo += profitto
        self.chiuse[p.ticket] = Chiusura(p.ticket, p.prezzo, p.ora, prezzo, pd.Timestamp(ora), p.lotti, 0.0, 0.0,
                                         profitto, motivo)

    def chiudi(self, posizione: Posizione) -> Esito:
        self.ordini.append(("chiudi", posizione.simbolo, posizione.ticket, self.adesso))
        if posizione.ticket not in self.aperte:
            return Esito(False, messaggio="posizione già chiusa")
        prezzo = self.prezzo(posizione.simbolo)[0]
        self._chiudi(posizione, prezzo, self.adesso, "tempo")
        return Esito(True, posizione.ticket, prezzo, self.adesso)

    def chiusura(self, ticket: int) -> Chiusura | None:
        return self.chiuse.get(int(ticket))
