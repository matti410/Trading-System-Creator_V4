"""
Gli attrezzi dei collaudi del bot (docs/103 §7): usati da test_bot.py (dati sintetici) e dallo script fuori dal repo
sulla ricerca di collaudo. Non mandano ordini e non parlano con MT5.

    calc = CalcoloSettimanale(esp, barre, cartella)       # il calcolo del bot, uno per settimana (lo stesso lunedì)
    bot = bot_finto(esp, broker, calc)                     # un bot da solo sul conto finto, con i suoi «attivi»
    bot, broker = rigioca(esp, barre, da, cartella, calc)  # il bot barra per barra con il BrokerFinto
    trade_bot(broker, esp)                                 # i trade del bot: strategia, simbolo, barre, prezzi

- Il calcolo per settimana: tutte le barre nuove k con la stessa finestra (lo stesso lunedì di partenza) usano un
  calcolo solo, fatto fino all'ultima barra del gruppo, con le barre intere. È lo stesso calcolo del bot: nessun
  valore fino alla barra del segnale dipende dalle barre dopo (collaudo del lookahead) e la barra in corso non entra
  nei segnali. Così la cassaforte intera si rigioca in minuti invece che in giorni; un tratto breve si rigioca anche
  con il calcolo vero del bot (la finestra scaricata dal broker finto a ogni barra, con la barra in corso a metà).
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from .attivi import Attivi
from .broker_finto import BrokerFinto
from .ciclo import Bot, Log
from .segnali import Calcolo, inizio_finestra, pezzo_cambio, simbolo_del_cambio


class CalcoloSettimanale:
    """Il calcolo del bot per la barra k (simbolo, t_k), uno per gruppo di barre con la stessa finestra."""

    def __init__(self, esp, barre: dict, cartella: str):
        self.esp, self.barre, self.cartella = esp, barre, cartella
        self.indici = {m: pd.DatetimeIndex(df.index) for m, df in barre.items()}
        self._ultimo: dict = {}
        self.calcoli = 0

    def __call__(self, simbolo: str, t_k) -> Calcolo:
        idx = self.indici[simbolo]
        k = int(idx.searchsorted(pd.Timestamp(t_k)))
        w = self.esp.finestra
        if w is None:
            inizio, fine = idx[0], len(idx) - 1
        else:
            inizio = inizio_finestra(idx, k, int(w))
            fine = min(int(idx.searchsorted(inizio + pd.Timedelta(days=7))) - 1 + int(w), len(idx) - 1)
        chiave = (inizio, fine)
        vecchio = self._ultimo.get(simbolo)
        if vecchio is None or vecchio[0] != chiave:
            raw = self.barre[simbolo].loc[inizio:idx[fine]]
            altro = simbolo_del_cambio(self.esp.profilo, simbolo)
            cambio = pezzo_cambio(self.barre[altro], raw) if altro else None
            calc = Calcolo(self.esp, simbolo, raw, os.path.join(self.cartella, "settimane"), cambio)
            self._ultimo[simbolo] = (chiave, calc)
            self.calcoli += 1
        return self._ultimo[simbolo][1]


def bot_finto(esp, broker: BrokerFinto, calcolo=None, attivi: str | None = None) -> Bot:
    """Il bot con il broker finto e il suo orologio, senza il controllo del codice. `attivi` = la cartella comune dei bot
    attivi (None = una sua: il bot è solo sul conto)."""
    def ora():
        return broker.adesso or pd.Timestamp(0, tz="UTC")

    return Bot(esp, broker, Log(None, stampa=False, orologio=ora),
               Attivi(attivi or os.path.normpath(esp.cartella) + "_attivi", esp, ora), calcolo, controlla=False)


def rigioca(esp, barre: dict, da, cartella: str, calcolo=None, saldo: float = 10_000.0, broker=None, bot=None,
            a=None, gioca=True) -> tuple:
    """
    Il bot barra per barra dalla barra dopo `da` (la prima barra nuova k ha la barra del segnale j ≥ `da`) fino ad `a`
    (None = l'ultima barra), con il BrokerFinto sulle barre `barre` ({simbolo: barre intere}). `calcolo` = None per il
    calcolo vero del bot (la finestra scaricata dal broker finto a ogni barra) o un CalcoloSettimanale. `broker` e
    `bot` per continuare un rigioco. Ritorna (bot, broker).
    """
    contratto = {m: float(esp.profilo["simboli"][m]["contratto"]["valore"]) for m in esp.simboli}
    broker = broker or BrokerFinto(barre, contratto, saldo)
    if bot is None:
        esp.cartella = cartella
        os.makedirs(cartella, exist_ok=True)
        bot = bot_finto(esp, broker, calcolo)
        for m in esp.simboli:                       # le barre fino a `da` compresa sono già passate
            idx = pd.DatetimeIndex(barre[m].index)
            i = int(idx.searchsorted(pd.Timestamp(da), side="right")) - 1
            bot.ultima[m] = idx[i] if i >= 0 else None
    tempi = sorted(set().union(*[pd.DatetimeIndex(barre[m].index) for m in esp.simboli]))
    tempi = [t for t in tempi if t > pd.Timestamp(da) and (a is None or t <= pd.Timestamp(a))]
    for t in tempi:
        broker.vai(t)
        bot.giro()
        if gioca:
            broker.gioca(t)
    return bot, broker


def trade_bot(broker: BrokerFinto, esp) -> pd.DataFrame:
    """I trade chiusi del broker finto: numero della strategia, simbolo, lato, ore e prezzi d'ingresso e d'uscita."""
    per_magic = esp.per_magic()
    out = []
    for ticket, c in sorted(broker.chiuse.items()):
        p = broker.storia[ticket]
        out.append({"numero": per_magic[p.magic].numero, "simbolo": p.simbolo, "lato": p.lato,
                    "ingresso": c.ora_ingresso, "uscita": c.ora_uscita, "prezzo_in": c.prezzo_ingresso,
                    "prezzo_out": c.prezzo_uscita, "motivo": c.motivo, "lotti": c.lotti})
    return pd.DataFrame(out, columns=["numero", "simbolo", "lato", "ingresso", "uscita", "prezzo_in", "prezzo_out",
                                      "motivo", "lotti"])


def trade_motore(valutatore, sb, simbolo: str) -> pd.DataFrame:
    """I trade del motore (Valutatore.trade) della strategia sul pezzo del valutatore, con le ore."""
    idx = pd.DatetimeIndex(valutatore.cache.df.index)
    lato, eb, xb, ep, xp = valutatore.trade(sb.strategia)
    return pd.DataFrame({"numero": sb.numero, "simbolo": simbolo, "lato": np.asarray(lato, dtype=int),
                         "ingresso": idx[eb], "uscita": idx[xb], "prezzo_in": ep, "prezzo_out": xp})


def uguali_trade(a: pd.DataFrame, b: pd.DataFrame) -> tuple[bool, str]:
    """I trade di due tabelle (numero, simbolo, lato, ingresso, uscita, prezzi) identici, prezzi al bit."""
    chiavi = ["numero", "simbolo", "ingresso"]
    a = a.sort_values(chiavi).reset_index(drop=True)
    b = b.sort_values(chiavi).reset_index(drop=True)
    if len(a) != len(b):
        return False, f"{len(a)} trade contro {len(b)}"
    for c in ["numero", "simbolo", "lato", "ingresso", "uscita"]:
        if not (a[c].to_numpy() == b[c].to_numpy()).all():
            i = int(np.flatnonzero(a[c].to_numpy() != b[c].to_numpy())[0])
            return False, f"colonna {c}, riga {i}: {a.iloc[i].to_dict()} contro {b.iloc[i].to_dict()}"
    for c in ["prezzo_in", "prezzo_out"]:
        x, y = a[c].to_numpy(dtype=np.float64), b[c].to_numpy(dtype=np.float64)
        if not (x.view(np.int64) == y.view(np.int64)).all():
            i = int(np.flatnonzero(x.view(np.int64) != y.view(np.int64))[0])
            return False, f"colonna {c}, riga {i}: {x[i]!r} contro {y[i]!r}"
    return True, f"{len(a)} trade identici"
