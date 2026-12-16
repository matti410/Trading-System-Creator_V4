"""
La classifica dei trigger su una lista di monete (docs/89 §3 passi 3–5, decisioni di Mattia dell'08/12/2026): l'event
study della cella 1 e la curva dell'orizzonte della cella 2. Prima era rosa_lista.py (la rosa dei trigger, tolta: niente
mercato della stessa ora, t, due metà, famiglie, rho, processi in parallelo).

    basi = {m: base_moneta(df, pip, [H], commissione, spread_barre, commissione_barre)}   # una moneta alla volta
    misura(basi, {m: maschera}, H)                                       # {1: {...}, -1: {...}}
    curva_orizzonte(dfs, pips, eventi, h_max, costi)                     # da 1 a h_max barre, per lato
    in_comune(eventi_in_fila)                                            # barre in comune con uno più in alto

- Il guadagno di un evento alla barra i, a H barre: ingresso all'apertura della barra i+1, uscita alla chiusura della
  barra i+H (il motore esce all'apertura della barra dopo: su un mercato 24/7 è quasi lo stesso prezzo). In ATR
  (l'ATR giornaliero a 5 giornate chiuse noto al segnale, indicatori.atr_giornaliero_chiuso) con i bp accanto. Lordo:
  prima dei costi. Long = il rendimento, short = il rendimento cambiato di segno.
- Un evento conta se la barra è fuori dalla quarantena (maschera_segnali_puliti), l'uscita sta nel pezzo e l'ATR è
  noto. Le monete si sommano: la media è su tutti gli eventi di tutte le monete insieme.
- Il costo accanto, solo da leggere: commissione taker × (prezzo d'ingresso + prezzo d'uscita) + la commissione per
  lotto dei due lati + lo spread (dal profilo, docs/95 §4: sul crypto un passo a ogni barra e niente commissione per
  lotto), la formula del valutatore (valutatore.Valutatore.netti). Il long paga lo spread della barra d'ingresso, lo
  short quello della barra d'uscita (la barra dopo la i+H, come la tenuta della curva): un costo per lato (k e ks; sul
  crypto i due sono lo stesso numero). Nella curva anche il funding / swap medio (valutatore.Costi, la colonna del lato).
- Nessun t, nessuna soglia: la classifica ordina, sceglie Mattia.
- in_fila (le barre di più monete in fila) resta: la usa la selezione per le famiglie.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

from engine.famiglie import FINESTRA
from engine.indicatori import atr_giornaliero_chiuso
from engine.quarantena_trade import maschera_segnali_puliti
from engine.stagionalita import in_unita

COLONNE_CURVA = ["lato", "H", "eventi", "lordo_atr", "lordo_bp", "costo_atr", "costo_bp", "funding_atr", "funding_bp"]


# ------------------------------------------------------------------ la base di una moneta
def _prezzi(df: pd.DataFrame) -> tuple:
    """Prezzo d'ingresso di ogni barra (l'apertura della barra dopo), chiusure, ATR al segnale, barre fuori quarantena."""
    n = len(df)
    ingresso = np.full(n, np.nan)
    ingresso[: n - 1] = df["Open"].to_numpy(dtype=float)[1:]
    close = df["Close"].to_numpy(dtype=float)
    atr = pd.Series(atr_giornaliero_chiuso(df)).reindex(df.index).to_numpy(dtype=float)
    pulito = np.asarray(maschera_segnali_puliti(df, True), dtype=bool)
    return ingresso, close, atr, pulito


def _spread_ingresso(spread_barre, n: int) -> np.ndarray:
    """Lo spread della barra d'ingresso di ogni barra (la barra dopo), in pips: `spread_barre` = lo spread di ogni barra
    (un numero solo vale per tutte); NaN sull'ultima, che non ha la barra dopo."""
    s = np.broadcast_to(np.asarray(spread_barre, dtype=float), (n,))
    out = np.full(n, np.nan)
    out[: n - 1] = s[1:]
    return out


def _a_orizzonte(ingresso, close, atr, pulito, pip: float, H: int, commissione: float, spread_barre,
                 commissione_barre=0.0) -> dict:
    """Rendimento lordo (long) e costo di ogni barra a H barre, in ATR e in bp, e le barre che contano (ok).
    `spread_barre`, `commissione_barre` = lo spread e la commissione per lotto per lato di ogni barra, in pips (un
    numero solo vale per tutte). k = il costo del long (lo spread della barra d'ingresso), ks = quello dello short (lo
    spread della barra d'uscita, la barra dopo la i+H, l'ultima del pezzo al più); la commissione per lotto si paga alla
    barra d'ingresso e a quella d'uscita."""
    n = len(close)
    uscita = np.full(n, np.nan)
    if n > H:
        uscita[: n - H] = close[H:]
    pips = (uscita - ingresso) / pip
    sp = np.broadcast_to(np.asarray(spread_barre, dtype=float), (n,))
    cl = np.broadcast_to(np.asarray(commissione_barre, dtype=float), (n,))
    barra_in = np.minimum(np.arange(n) + 1, n - 1)
    barra_out = np.minimum(np.arange(n) + int(H) + 1, n - 1)
    lotto = 0.0 + (cl[barra_in] + cl[barra_out])
    base = float(commissione) * (ingresso + uscita) / pip
    costo_pips = base + (lotto + _spread_ingresso(sp, n))
    costo_short = base + (lotto + sp[barra_out])
    f = in_unita(pips, "atr", pip, atr=atr)
    ok = np.isfinite(f) & np.isfinite(ingresso) & (ingresso > 0) & pulito
    return dict(f=f, k=in_unita(costo_pips, "atr", pip, atr=atr), f_bp=in_unita(pips, "bp", pip, prezzo=ingresso),
                k_bp=in_unita(costo_pips, "bp", pip, prezzo=ingresso), ks=in_unita(costo_short, "atr", pip, atr=atr),
                ks_bp=in_unita(costo_short, "bp", pip, prezzo=ingresso), ok=ok)


def base_moneta(df: pd.DataFrame, pip: float, orizzonti, commissione: float, spread_barre,
                commissione_barre=0.0) -> dict:
    """
    Per ogni orizzonte H (in barre) i numeri di ogni barra di una moneta, come se fosse un evento: {"n": barre,
    "H": {H: {f, k, ks, f_bp, k_bp, ks_bp, ok}}}. f = rendimento lordo long, k e ks = costo di andata e ritorno del long
    e dello short, in ATR; f_bp, k_bp e ks_bp in bp; ok = la barra conta (vedi la testa del file). `spread_barre` = lo
    spread di ogni barra in pips (profili.spread_barre; un numero solo vale per tutte le barre); `commissione_barre` =
    la commissione per lotto per lato di ogni barra in pips (profili.commissione_barre; 0 sul crypto).
    """
    ingresso, close, atr, pulito = _prezzi(df)
    pip = float(pip)
    return {"n": len(df), "H": {int(H): _a_orizzonte(ingresso, close, atr, pulito, pip, int(H), commissione,
                                                     spread_barre, commissione_barre) for H in orizzonti}}


# ------------------------------------------------------------------ la misura di un trigger
def misura(basi: dict, maschere: dict, orizzonte: int) -> dict:
    """
    Una maschera (per moneta) a un orizzonte: {1: misura long, -1: misura short}, con misura = {eventi, lordo_atr,
    lordo_bp, costo_atr, costo_bp}, medie su tutti gli eventi delle monete insieme (NaN senza eventi). Il costo è
    quello del lato (k il long, ks lo short: sul crypto lo stesso numero).
    """
    H = int(orizzonte)
    eventi, s = 0, {c: 0.0 for c in ("f", "f_bp", "k", "k_bp", "ks", "ks_bp")}
    for m in basi:
        C = basi[m]["H"][H]
        e = np.flatnonzero(np.asarray(maschere[m], dtype=bool) & C["ok"])
        eventi += int(e.size)
        for c in s:
            s[c] += float(C[c][e].sum())
    medie = {c: (v / eventi if eventi else np.nan) for c, v in s.items()}
    out = {}
    for lato in (1, -1):
        k = "k" if lato == 1 else "ks"
        out[lato] = {"eventi": eventi, "lordo_atr": lato * medie["f"], "lordo_bp": lato * medie["f_bp"],
                     "costo_atr": medie[k], "costo_bp": medie[f"{k}_bp"]}
    return out


# ------------------------------------------------------------------ le barre in comune (docs/89 §3 passo 4, D1)
@njit(cache=True, error_model="numpy")
def _in_comune_nb(barre, inizio, lunghezza):
    """
    Il trigger i ha le barre barre[inizio[i]:inizio[i+1]]. Rende (tot, comuni, posto): tot[i] = le sue barre diverse,
    posto[i] = il trigger più in alto (j < i) con più barre in comune (a parità il primo), comuni[i] = quante.
    Una barra ripetuta nello stesso trigger conta una volta. Solo conti fra interi.
    """
    k = inizio.shape[0] - 1
    visto = np.full(lunghezza, -1, dtype=np.int64)
    quanti = np.zeros(lunghezza + 1, dtype=np.int64)
    tot = np.zeros(k, dtype=np.int64)
    for i in range(k):                                   # quanti trigger scattano su ogni barra
        for p in range(inizio[i], inizio[i + 1]):
            b = barre[p]
            if visto[b] != i:
                visto[b] = i
                quanti[b + 1] += 1
                tot[i] += 1
    for b in range(lunghezza):
        quanti[b + 1] += quanti[b]
    chi = np.empty(quanti[lunghezza], dtype=np.int32)    # per ogni barra i suoi trigger, in ordine di classifica
    dove = quanti[:lunghezza].copy()
    visto[:] = -1
    for i in range(k):
        for p in range(inizio[i], inizio[i + 1]):
            b = barre[p]
            if visto[b] != i:
                visto[b] = i
                chi[dove[b]] = i
                dove[b] += 1
    comuni = np.zeros(k, dtype=np.int64)
    posto = np.zeros(k, dtype=np.int64)
    conta = np.zeros(k, dtype=np.int64)
    visto[:] = -1
    for i in range(1, k):                                # le barre di i, contate con ogni trigger più in alto
        for p in range(inizio[i], inizio[i + 1]):
            b = barre[p]
            if visto[b] != i:
                visto[b] = i
                for q in range(quanti[b], quanti[b + 1]):
                    t = chi[q]
                    if t >= i:
                        break
                    conta[t] += 1
        j = 0
        for t in range(1, i):
            if conta[t] > conta[j]:
                j = t
        comuni[i] = conta[j]
        posto[i] = j
        conta[:i] = 0
    return tot, comuni, posto


def in_comune(eventi: list) -> list[tuple]:
    """
    Per ogni trigger di una lista in ordine di classifica (`eventi` = le sue barre, tutte le monete in fila con
    in_fila, come indici): (quota, posto) = la quota più alta delle sue barre che sono anche barre di un trigger più in
    alto, e il posto (0, 1, …) di quel trigger (a parità il primo). Il primo ha (NaN, None). Solo da leggere.
    Un passaggio sulle barre di ogni trigger (numba, docs/91 §4 F3), senza la tabella «ogni trigger con ogni trigger».
    """
    k = len(eventi)
    if k == 0:
        return []
    barre = [np.asarray(e, dtype=np.int64).ravel() for e in eventi]
    lunghezza = max((int(e.max()) + 1 for e in barre if len(e)), default=1)
    inizio = np.zeros(k + 1, dtype=np.int64)
    inizio[1:] = np.cumsum([len(e) for e in barre])
    tot, comuni, posto = _in_comune_nb(np.concatenate(barre), inizio, lunghezza)
    out = [(np.nan, None)]
    for i in range(1, k):
        out.append((float(comuni[i] / tot[i]) if tot[i] else np.nan, int(posto[i])))
    return out


# ------------------------------------------------------------------ la curva dell'orizzonte (docs/89 §3 passo 5)
def curva_orizzonte(dfs: dict, pips: dict, eventi: dict, h_max: int, costi: dict) -> pd.DataFrame:
    """
    Per lato e per ogni H da 1 a `h_max`: il guadagno medio lordo di tutti gli eventi del portafoglio insieme, il costo
    medio (commissione e spread) e il funding / swap medio, in ATR e in bp (COLONNE_CURVA). `dfs` = {symbol: pezzo di ricerca
    con gli indicatori}; `pips` = {symbol: pip}; `eventi` = {lato: {symbol: barre dei segnali}}: una barra su cui
    scattano due trigger del lato c'è due volte e conta due volte (docs/89 §3 passo 5). `costi` = {symbol:
    valutatore.Costi}: commissione, passo e funding (Costi.funding_pips, liquidazioni fra l'ingresso alla barra i+1 e
    l'uscita alla barra i+H+1, l'ultima barra del pezzo al più). Un calcolo per ogni H, una moneta alla volta.
    """
    righe = _curve(dfs, pips, {lato: (lato, eventi[lato]) for lato in eventi}, h_max, costi)
    return pd.DataFrame([{"lato": "long" if lato == 1 else "short", **x} for lato, x in righe],
                        columns=COLONNE_CURVA)


def curve_gruppi(dfs: dict, pips: dict, gruppi: dict, h_max: int, costi: dict) -> pd.DataFrame:
    """
    (12/12, docs/93 §10) Come curva_orizzonte, ma un gruppo di eventi per chiave: `gruppi` = {chiave: (lato, {symbol:
    barre dei segnali})}, per esempio un gruppo per trigger. Colonne: «gruppo» (la chiave) e COLONNE_CURVA senza «lato».
    Solo da leggere, nessuna prova.
    """
    righe = _curve(dfs, pips, gruppi, h_max, costi)
    return pd.DataFrame([{"gruppo": g, **x} for g, x in righe], columns=["gruppo", *COLONNE_CURVA[1:]])


def _curve(dfs: dict, pips: dict, gruppi: dict, h_max: int, costi: dict) -> list:
    """Il calcolo di curva_orizzonte per i `gruppi` ({chiave: (lato, {symbol: barre})}): [(chiave, riga)] per ogni H,
    nell'ordine dei gruppi. Un calcolo per ogni H, una moneta alla volta."""
    prezzi = {m: _prezzi(df) for m, df in dfs.items()}
    righe = []
    for H in range(1, int(h_max) + 1):
        somme = {g: dict.fromkeys(("n", "f", "f_bp", "k", "k_bp", "u", "u_bp"), 0.0) for g in gruppi}
        for m, df in dfs.items():
            c = costi[m]
            ingresso, close, atr, pulito = prezzi[m]
            C = _a_orizzonte(ingresso, close, atr, pulito, float(pips[m]), H, c.commission, c.spread_barre,
                             c.commissione_barre)
            n = len(df)
            for g, (lato, barre) in gruppi.items():
                e = np.asarray(barre.get(m, ()), dtype=np.int64)
                e = e[C["ok"][e]]
                u = c.funding_pips(np.full(len(e), lato), e + 1, np.minimum(e + H + 1, n - 1))
                x = somme[g]
                x["n"] += e.size
                x["f"] += lato * float(C["f"][e].sum())
                x["f_bp"] += lato * float(C["f_bp"][e].sum())
                k = "k" if lato == 1 else "ks"
                x["k"] += float(C[k][e].sum())
                x["k_bp"] += float(C[f"{k}_bp"][e].sum())
                x["u"] += float(in_unita(u, "atr", float(pips[m]), atr=atr[e]).sum())
                x["u_bp"] += float(in_unita(u, "bp", float(pips[m]), prezzo=ingresso[e]).sum())
        for g, x in somme.items():
            q = x["n"]
            media = (lambda v: v / q if q else np.nan)        # noqa: E731
            righe.append((g, {"H": H, "eventi": int(q), "lordo_atr": media(x["f"]), "lordo_bp": media(x["f_bp"]),
                              "costo_atr": media(x["k"]), "costo_bp": media(x["k_bp"]), "funding_atr": media(x["u"]),
                              "funding_bp": media(x["u_bp"])}))
    return righe


# ------------------------------------------------------------------ le monete in fila
def in_fila(maschere) -> np.ndarray:
    """
    Le barre vere di più monete messe in fila, una dopo l'altra, con FINESTRA["entry"] barre vuote fra una moneta e
    l'altra: famiglie.py allarga ogni evento di quelle barre, e così due monete non si toccano (docs/82 §14.2). Con una
    moneta, la sua maschera.
    """
    vuoto = np.zeros(FINESTRA["entry"], dtype=bool)
    pezzi = []
    for k, m in enumerate(maschere):
        if k:
            pezzi.append(vuoto)
        pezzi.append(np.asarray(m, dtype=bool))
    return np.concatenate(pezzi)
