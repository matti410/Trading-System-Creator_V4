"""
Il gemello a ingresso casuale (docs/82 §16, parte B; decisioni di Mattia del 29/11: G1 = B, G2 = 50, G3 = A).

    g = gemello(valutatore_lista, strategia, ESTRAZIONI, seme_gemello(config["seme"], id_strategia, "selezione"))
    g["ev_strategia"], g["ev_mediana"], g["meglio"]       # EV della strategia, EV mediano dei 50 gemelli, quanti fanno meglio

- Il gemello di una strategia è la stessa strategia con il trigger sostituito da ingressi a caso: stesse uscite (regola,
  durata, stop, target), stesso lato, stessi costi e funding, stesse monete, stesso pezzo di dati. Serve a leggere se la
  strategia entra meglio del caso. Non decide niente e non è una prova: non scrive niente nel conto delle prove.
- Per ogni moneta (basi): si contano i segnali della strategia (trigger, filtri, quarantena, stop e target noti alla
  barra d'ingresso: Valutatore.segnali); le barre candidate sono quelle dove la strategia potrebbe entrare: i filtri
  della strategia veri (G1 = B: il caso prende il posto del solo trigger), fuori dalla quarantena, con lo stop (e il
  target, se acceso) noto alla barra d'ingresso e con l'ATR giornaliero noto al segnale.
- Un'estrazione (pesca): per ogni moneta tanti segnali quanti quelli della strategia, fra le candidate, senza ripetere una
  barra (se le candidate sono meno, tutte). Il motore fa i trade come per la strategia (ValutatoreLista.valuta con i
  segnali dati): un trade alla volta per moneta, un segnale dentro un trade aperto si salta; EV in ATR su tutte le monete
  insieme. Con i segnali della strategia stessa il «gemello» dà i numeri della strategia, al bit.
- 50 estrazioni (G2), con un seme fisso che nasce dal seme della ricerca, dall'id della strategia e dal pezzo
  (seme_gemello): la stessa strategia ha sempre gli stessi gemelli, con 1 o 3 processi.
- Cosa si legge: l'EV mediano dei gemelli (con il 10° e il 90° percentile) e quanti gemelli fanno meglio (EV >= quello
  della strategia). Un gemello senza trade non ha EV e non fa meglio.
"""
from __future__ import annotations

import math

import numpy as np

from .generatore import seme_teoria

ESTRAZIONI = 50                       # G2 (Mattia, 29/11)
PEZZI = ("ricerca", "selezione", "cassaforte")


def seme_gemello(seme_ricerca: int, id_strategia: str, pezzo: str) -> int:
    """Il seme dei gemelli di una strategia su un pezzo: seme della ricerca + id della strategia + pezzo."""
    if pezzo not in PEZZI:
        raise ValueError(f"pezzo {pezzo!r}: uno di {PEZZI}")
    return seme_teoria(seme_ricerca, f"{id_strategia}|gemello|{pezzo}")


def basi(valutatore_lista, strategia) -> dict:
    """{symbol: (segnali della strategia, barre candidate in ordine, barre del pezzo)}: vedi la testa del file."""
    out = {}
    for m in valutatore_lista.monete:
        g = valutatore_lista.per_moneta[m].segnali(strategia)
        candidate = np.flatnonzero(g["candidate"] & (valutatore_lista.atr[m] > 0))
        out[m] = (int(g["segnale"].sum()), candidate, len(g["segnale"]))
    return out


def pesca(basi_: dict, rng: np.random.Generator) -> dict:
    """Un'estrazione: {symbol: segnale}, con tanti segnali quanti quelli della strategia, fra le candidate, senza ripetere."""
    out = {}
    for m, (n, candidate, barre) in basi_.items():
        segnale = np.zeros(barre, dtype=np.bool_)
        k = min(int(n), len(candidate))
        if k:
            segnale[rng.choice(candidate, size=k, replace=False)] = True
        out[m] = segnale
    return out


def _numero(x) -> float | None:
    return float(x) if x is not None and math.isfinite(float(x)) else None


def gemello(valutatore_lista, strategia, estrazioni: int = ESTRAZIONI, seme: int = 0) -> dict:
    """
    I gemelli di `strategia` sul pezzo del valutatore (vedi la testa del file): {"estrazioni", "seme", "ev_strategia",
    "trade_strategia", "ev_mediana", "ev_p10", "ev_p90", "meglio", "trade_mediana", "segnali", "candidate"}. EV in ATR;
    "meglio" = quanti gemelli hanno EV >= quello della strategia; "segnali" e "candidate" per moneta.
    """
    if int(estrazioni) < 1:
        raise ValueError("serve almeno un'estrazione")
    b = basi(valutatore_lista, strategia)
    propria = valutatore_lista.valuta(strategia)
    rng = np.random.default_rng(int(seme))
    ev, trade = [], []
    for _ in range(int(estrazioni)):
        m = valutatore_lista.valuta(strategia, pesca(b, rng))
        ev.append(m.ev_atr)
        trade.append(m.trade)
    ev = np.asarray(ev, dtype=float)
    finiti = ev[np.isfinite(ev)]
    rif = propria.ev_atr
    meglio = int(np.sum(finiti >= rif)) if math.isfinite(rif) else None
    return {"estrazioni": int(estrazioni), "seme": int(seme), "ev_strategia": _numero(rif),
            "trade_strategia": int(propria.trade),
            "ev_mediana": _numero(np.median(finiti)) if finiti.size else None,
            "ev_p10": _numero(np.percentile(finiti, 10)) if finiti.size else None,
            "ev_p90": _numero(np.percentile(finiti, 90)) if finiti.size else None,
            "meglio": meglio, "trade_mediana": float(np.median(trade)),
            "segnali": {m: int(x[0]) for m, x in b.items()}, "candidate": {m: int(len(x[1])) for m, x in b.items()}}


def in_parole(g: dict | None, pezzo: str) -> str:
    """
    Una riga per la scheda (docs/82 §16.5): «Ricerca: EV 0,078 ATR contro una mediana di −0,007 dei gemelli (10°–90°
    percentile −0,041 … 0,019); 0 gemelli su 50 fanno meglio (meno del 2%).»
    """
    def f(x):
        return "—" if x is None else f"{x:.3f}".replace("-", "−").replace(".", ",")

    if not g:
        return f"{pezzo.capitalize()}: non calcolato."
    n, k = g["estrazioni"], g["meglio"]
    if k is None:
        quota = "la strategia non ha trade: nessun confronto"
    else:
        perc = 100.0 / n
        quota = (f"{k} gemelli su {n} fanno meglio ("
                 + (f"meno del {perc:g}%".replace(".", ",") if k == 0 else f"il {100.0 * k / n:g}%".replace(".", ","))
                 + ")")
    return (f"{pezzo.capitalize()}: EV {f(g['ev_strategia'])} ATR contro una mediana di {f(g['ev_mediana'])} dei gemelli "
            f"(10°–90° percentile {f(g['ev_p10'])} … {f(g['ev_p90'])}); {quota}.")
