"""
Il registro dei trade del bot (docs/103 §5): <cartella>/registro_trade.csv, solo in aggiunta, una riga per trade
(anche per un ingresso che non è avvenuto). Mette accanto il trade teorico del motore e quello vero del broker.

    teo = teorico(calc, strategia_bot, t_segnale)      # il trade del motore per quel segnale, da solo
    riga = riga_trade(sb, simbolo, teo, chiusura, ...)
    aggiungi(percorso, riga)

- Il teorico è Valutatore.trade_per_evento sulla barra del segnale (lo stesso ciclo del motore, quel segnale da solo)
  e il suo netto netti_pips con i costi del profilo (commissione, spread della barra, swap); in % del prezzo
  d'ingresso e in ATR (l'ATR giornaliero noto al segnale, in_atr).
- Il vero: netto in % = (profitto + commissione + swap) ÷ (lotti × contratto × prezzo d'ingresso × dollari) × 100;
  in ATR = lo stesso in prezzo ÷ l'ATR del segnale.
- % e ATR a 4 decimali, dollari a 2 (decisione del 18/12: 4 decimali per ATR e %).
- Il capitale del bot (docs/104 §2.4) è quello usato per i lotti, anche per un ingresso saltato. Un registro cominciato
  prima di quella colonna continua con le sue colonne, così le righe non si sfasano.
- Il file si scrive una riga alla volta in fondo (mai riscritto): se il bot si ferma a metà resta tutto quello di prima.
"""
from __future__ import annotations

import csv
import os

import numpy as np
import pandas as pd

from engine.fabbrica.valutatore import in_atr, netti_pips

FILE = "registro_trade.csv"
COLONNE = [
    # chi
    "numero", "id_strategia", "magic", "simbolo", "lato", "ticket",
    # motore (teorico)
    "barra_segnale", "barra_ingresso_teorica", "prezzo_ingresso_teorico", "barra_uscita_teorica",
    "prezzo_uscita_teorico", "motivo_teorico", "netto_teorico_pct", "netto_teorico_atr",
    # broker (vero)
    "esito", "ora_ingresso", "prezzo_ingresso", "ora_uscita", "prezzo_uscita", "motivo", "spread_ordine_pct", "lotti",
    "capitale_bot_usd", "commissione_usd", "swap_usd", "profitto_usd", "netto_pct", "netto_atr",
    # confronto
    "diff_ingresso_pct", "diff_uscita_pct", "diff_netto_pct", "diff_netto_atr",
]


def _r(x, cifre: int):
    if x is None:
        return ""
    x = float(x)
    return "" if not np.isfinite(x) else round(x, cifre)


def _ora(t) -> str:
    return "" if t is None or pd.isna(t) else pd.Timestamp(t).tz_convert("UTC").strftime("%Y-%m-%d %H:%M:%S")


def teorico(calc, sb, t_segnale) -> dict:
    """
    Il trade del motore per il segnale della strategia `sb` alla barra `t_segnale`, da solo, sulla finestra `calc`
    (bot.segnali.Calcolo): barre e prezzi d'ingresso e d'uscita, motivo (tempo / stop), netto in % e in ATR. Vuoto
    (prezzi NaN) se nella finestra il trade non si chiude.
    """
    j = calc.posizione(t_segnale)
    if j < 0:
        raise ValueError(f"{calc.simbolo}: la barra del segnale {t_segnale} non è nella finestra.")
    calc.colonne(sb)                                   # per una strategia ML: la maschera del blocco ML nella cache
    s = sb.strategia
    b, eb, xb, ep, xp = calc.v.trade_per_evento(s, np.array([j]))
    out = {"barra_segnale": calc.indice[j], "ingresso": None, "prezzo_in": np.nan, "uscita": None,
           "prezzo_out": np.nan, "motivo": "", "netto_pct": np.nan, "netto_atr": np.nan, "atr": float(calc.atr[j]),
           "dollari": float(calc.dollari[j])}
    if eb[0] < 0:
        return out
    netti = netti_pips(calc.costi, np.array([s.lato]), eb, xb, ep, xp)
    pip = calc.costi.pip
    n = int(xb[0] - eb[0])
    out.update({"ingresso": calc.indice[eb[0]], "prezzo_in": float(ep[0]), "uscita": calc.indice[xb[0]],
                "prezzo_out": float(xp[0]), "motivo": "tempo" if n >= int(sb.durata) else "stop",
                "netto_pct": float(netti[0] * pip / ep[0] * 100.0),
                "netto_atr": float(in_atr(netti, pip, np.array([calc.atr[j]]))[0])})
    return out


def riga_trade(sb, simbolo: str, teo: dict, chiusura=None, contratto: float = 1.0, esito: str = "aperto",
               spread_ordine_pct=None, lotti=None, ticket=None, capitale=None) -> dict:
    """
    La riga del registro (COLONNE). `chiusura` = bot.broker.Chiusura del trade vero (None = l'ingresso non è avvenuto:
    le colonne del broker restano vuote, `esito` dice perché).
    """
    riga = {c: "" for c in COLONNE}
    riga.update({"numero": sb.numero, "id_strategia": sb.id_strategia, "magic": sb.magic, "simbolo": simbolo,
                 "lato": "long" if sb.lato == 1 else "short", "ticket": "" if ticket is None else int(ticket),
                 "barra_segnale": _ora(teo["barra_segnale"]), "barra_ingresso_teorica": _ora(teo["ingresso"]),
                 "prezzo_ingresso_teorico": _r(teo["prezzo_in"], 10), "barra_uscita_teorica": _ora(teo["uscita"]),
                 "prezzo_uscita_teorico": _r(teo["prezzo_out"], 10), "motivo_teorico": teo["motivo"],
                 "netto_teorico_pct": _r(teo["netto_pct"], 4), "netto_teorico_atr": _r(teo["netto_atr"], 4),
                 "esito": esito, "spread_ordine_pct": _r(spread_ordine_pct, 4), "lotti": _r(lotti, 4),
                 "capitale_bot_usd": _r(capitale, 2)})
    if chiusura is None:
        return riga
    c = chiusura
    soldi = float(c.profitto) + float(c.commissione) + float(c.swap)
    base = float(c.lotti) * float(contratto) * float(c.prezzo_ingresso) * float(teo["dollari"])
    netto_pct = soldi / base * 100.0 if base > 0 else np.nan
    atr = float(teo["atr"])
    netto_atr = netto_pct / 100.0 * float(c.prezzo_ingresso) / atr if atr > 0 else np.nan
    pi, po = float(teo["prezzo_in"]), float(teo["prezzo_out"])
    riga.update({"ora_ingresso": _ora(c.ora_ingresso), "prezzo_ingresso": _r(c.prezzo_ingresso, 10),
                 "ora_uscita": _ora(c.ora_uscita), "prezzo_uscita": _r(c.prezzo_uscita, 10), "motivo": c.motivo,
                 "commissione_usd": _r(c.commissione, 2), "swap_usd": _r(c.swap, 2),
                 "profitto_usd": _r(c.profitto, 2), "netto_pct": _r(netto_pct, 4), "netto_atr": _r(netto_atr, 4),
                 "diff_ingresso_pct": _r((float(c.prezzo_ingresso) - pi) / pi * 100.0 if pi > 0 else np.nan, 4),
                 "diff_uscita_pct": _r((float(c.prezzo_uscita) - po) / po * 100.0 if po > 0 else np.nan, 4),
                 "diff_netto_pct": _r(netto_pct - teo["netto_pct"], 4),
                 "diff_netto_atr": _r(netto_atr - teo["netto_atr"], 4)})
    return riga


def aggiungi(percorso: str, riga: dict) -> None:
    """Una riga in fondo al registro (con l'intestazione se il file non c'è ancora). Mai riscritto."""
    nuovo = not os.path.exists(percorso) or os.path.getsize(percorso) == 0
    colonne = COLONNE
    if not nuovo:
        with open(percorso, newline="", encoding="utf-8") as f:
            colonne = next(csv.reader(f))              # le colonne con cui il file è cominciato
    os.makedirs(os.path.dirname(os.path.abspath(percorso)), exist_ok=True)
    with open(percorso, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=colonne)
        if nuovo:
            w.writeheader()
        w.writerow({c: riga.get(c, "") for c in colonne})
        f.flush()
        os.fsync(f.fileno())


def leggi(percorso: str) -> pd.DataFrame:
    return pd.read_csv(percorso, dtype=str, keep_default_na=False) if os.path.exists(percorso) else \
        pd.DataFrame(columns=COLONNE)
