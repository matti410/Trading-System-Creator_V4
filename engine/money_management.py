"""
Money management — quanto rischiare su ogni trade (16/10/2026, fase 1 di docs/61).

Fonte: Andrea Unger, «The Successful Trader's Guide to Money Management»,
Wiley 2021. Metodo di base: RISCHIO FISSO IN PERCENTUALE (fixed fractional,
cap. 4.1): a ogni trade si rischia la frazione f del capitale di quel momento,

    lotti = capitale x f / (rischio del trade in unita' x valore di 1 unita' per 1 lotto)

arrotondati PER DIFETTO al passo del broker (p. 39-43). La f si sceglie con
il Monte Carlo e una regola del trader sul drawdown (secure f, cap. 4.3 e 6).
Kelly (cap. 2-3) e optimal f (cap. 4.2) sono solo numeri di riferimento.

QUESTO MODULO NON SA NIENTE DI FOREX
------------------------------------
Usa solo numpy, pandas e numba (dal 11/12/2026, docs/91 F2: il nucleo del
Monte Carlo a giorni) e da engine/ solo montecarlo.gruppi_giorni. Lavora su una TABELLA DI TRADE, una riga per trade in ordine di
uscita, con queste colonne (le costruisce l'adattatore del repo, nel V4
engine/mm_adattatore.py):

    pips_netti       risultato del trade con 1 lotto, in unita' del symbol
                     (pip nel forex, punto negli indici, dollaro in BTC), netto
    rischio_pips     rischio del trade nelle stesse unita' (distanza dallo stop
                     piu' i costi), noto PRIMA dell'ingresso. NaN = ignoto:
                     il trade si salta
    valore_entrata   valore di 1 unita' per 1 lotto, nella valuta del conto,
                     al momento della decisione (serve ai lotti)
    valore_uscita    lo stesso all'uscita (serve al guadagno in valuta)
    nozionale_lotto  facoltativa: valore di 1 lotto, nella valuta del conto,
                     al momento della decisione (serve al tetto della leva)

I LIMITI DEI LOTTI (dizionario `limiti`, ogni voce facoltativa)
---------------------------------------------------------------
    minimo   lotto minimo: sotto, il trade si SALTA (libro p. 235-236)
    passo    passo dei lotti: arrotondamento per difetto. None/0 = continuo
    massimo  lotto massimo per ordine: sopra, si taglia al massimo
    leva     leva massima: nozionale <= capitale x leva; se interviene i lotti
             scendono (e se finiscono sotto il minimo il trade si salta)

Con limiti vuoti (o tutti None) i lotti sono continui e nessun trade si salta:
e' il caso dei test di identita' (regola di Mattia del 16/10/2026).

PIU' MONETE INSIEME (20/11/2026, docs/82 §14.4; colonne facoltative)
--------------------------------------------------------------------
Senza queste colonne tutto come prima. La fabbrica su piu' monete le aggiunge:
    ingresso, uscita   istanti d'ingresso e d'uscita; la tabella e' in ordine
                       d'INGRESSO. ripercorri: ogni trade prende i lotti dal
                       capitale dei trade gia' chiusi in quel momento (un trade
                       ancora aperto non conta finche' non chiude); la leva
                       somma il nozionale delle posizioni aperte in quel momento
                       (se il trade nuovo supera il tetto, i suoi lotti scendono).
                       Un trade chiuso nello stesso istante in cui un altro entra
                       conta come chiuso. Senza trade sovrapposti = come prima,
                       al bit.
    giorno             il giorno d'ingresso: il Monte Carlo ripesca GIORNI interi
                       (tutti i trade che si aprono quel giorno, su qualunque
                       moneta), con la stessa regola dentro il giorno; alla fine
                       del giorno i suoi trade sono tutti chiusi. Con un trade per
                       giorno = come prima, al bit.
    lotto_minimo, lotto_passo, lotto_massimo
                       i limiti dei lotti della moneta di ogni trade, al posto di
                       quelli del dizionario `limiti` (che resta per la leva).
    lotto_leva         (15/12/2026, docs/95 §7) facoltativa: la leva di ogni
                       trade (CFD di categorie diverse nello stesso conto), al
                       posto di quella del dizionario; il tetto resta quello di
                       sempre, nozionale <= capitale x leva del trade - aperto.

NESSUN LOOKAHEAD: i lotti del trade k usano solo il capitale dopo il trade
k-1 e le colonne «al momento della decisione» del trade k.

Modulo ADDITIVO.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

# esito di ogni trade
OK = "ok"
RIDOTTO_LEVA = "ridotto dalla leva"
RIDOTTO_MASSIMO = "tagliato al lotto massimo"
SALTATO_MINIMO = "saltato: sotto il lotto minimo"
SALTATO_LEVA = "saltato: la leva lo porta sotto il minimo"
SALTATO_RISCHIO = "saltato: rischio ignoto"

_CODICI = [OK, RIDOTTO_LEVA, RIDOTTO_MASSIMO, SALTATO_MINIMO, SALTATO_LEVA, SALTATO_RISCHIO]
_SALTATI = (3, 4, 5)
_LEVA = (1, 4)

# griglia delle percentuali di rischio provate da `calibra` (frazioni)
GRIGLIA = tuple(np.round(np.r_[np.arange(0.0025, 0.0501, 0.0025),
                               np.arange(0.055, 0.1001, 0.005)], 6))
COLONNE = ("pips_netti", "rischio_pips", "valore_entrata", "valore_uscita")


# ========================================================================
# 1 · I numeri di riferimento: Kelly e optimal f
# ========================================================================

def kelly(r) -> float:
    """
    Frazione di Kelly (cap. 2, p. 22): K = W - (1 - W) / R, con W la quota di
    trade vincenti e R = vincita media / perdita media. `r` sono i risultati
    dei trade (nel tool in multipli di rischio). NaN senza vincite o perdite.
    """
    x = np.asarray(r, dtype=float)
    x = x[np.isfinite(x)]
    vinc, perd = x[x > 0], x[x <= 0]
    if vinc.size == 0 or perd.size == 0 or perd.mean() == 0:
        return float("nan")
    w = vinc.size / x.size
    rr = vinc.mean() / abs(perd.mean())
    return float(w - (1.0 - w) / rr)


def twr(r, f: float) -> float:
    """Moltiplicatore finale del capitale con frazioni continue (p. 61-63):
    prodotto di (1 + f x r), con r in multipli del rischio. 0 se si azzera."""
    hpr = 1.0 + float(f) * np.asarray(r, dtype=float)
    if (hpr <= 0).any():
        return 0.0
    return float(np.exp(np.log(hpr).sum()))


def optimal_f(r, griglia=None) -> tuple[float, float]:
    """
    Optimal f di Ralph Vince (cap. 4.2): la f che massimizza il TWR, con r in
    multipli del rischio (nel libro: risultato / perdita peggiore). Ritorna
    (f, TWR). `griglia` predefinita: passi di 0,1% fino a dove il trade
    peggiore azzererebbe il conto. (nan, nan) senza perdite; (0, 1) se nessuna
    frazione fa crescere il capitale (TWR mai sopra 1: niente da rischiare).
    """
    x = np.asarray(r, dtype=float)
    x = x[np.isfinite(x)]
    if x.size == 0 or x.min() >= 0:
        return float("nan"), float("nan")
    if griglia is None:
        tetto = 1.0 / abs(x.min())
        griglia = np.arange(0.001, tetto, 0.001)
    griglia = np.asarray(griglia, dtype=float)
    valori = np.array([twr(x, f) for f in griglia])
    i = int(np.argmax(valori))
    if valori[i] <= 1.0:
        return 0.0, 1.0
    return float(griglia[i]), float(valori[i])


# ========================================================================
# 2 · I lotti di un trade
# ========================================================================

def _limite(limiti, nome):
    v = (limiti or {}).get(nome)
    if isinstance(v, np.ndarray):                 # 20/11/2026: un limite per trade (colonne lotto_*)
        return v.astype(float)
    return None if v is None or (isinstance(v, (int, float)) and v <= 0) else float(v)


COLONNE_LIMITI = {"minimo": "lotto_minimo", "passo": "lotto_passo", "massimo": "lotto_massimo",
                  "leva": "lotto_leva"}     # 15/12/2026 (docs/95 §7): la leva di ogni trade, se la tabella la porta


def _limiti_tabella(tabella: pd.DataFrame, limiti: dict | None) -> dict | None:
    """I limiti di ogni trade: le colonne lotto_* della tabella (20/11/2026) al posto delle voci del dizionario."""
    if not any(c in tabella.columns for c in COLONNE_LIMITI.values()):
        return limiti
    out = dict(limiti or {})
    for voce, colonna in COLONNE_LIMITI.items():
        if colonna in tabella.columns:
            out[voce] = tabella[colonna].to_numpy(dtype=float)
    return out


def _limiti_di(limiti: dict | None, indici) -> dict | None:
    """I limiti dei trade `indici`: le voci per trade (array) prese a quegli indici, le altre come sono."""
    if limiti is None or not any(isinstance(v, np.ndarray) for v in limiti.values()):
        return limiti
    return {k: (v[indici] if isinstance(v, np.ndarray) else v) for k, v in limiti.items()}


def _lotti(capitale, f, rischio_unita, valore, nozionale, limiti, aperto=None):
    """
    Versione vettoriale (array numpy) di `lotti_rischio_fisso`: (lotti, codice). `aperto` (20/11/2026): il nozionale
    delle posizioni gia' aperte, che il tetto della leva toglie; None = nessuna, come prima.
    """
    capitale = np.asarray(capitale, dtype=float)
    rischio_usd = np.asarray(rischio_unita, dtype=float) * np.asarray(valore, dtype=float)
    minimo, passo = _limite(limiti, "minimo"), _limite(limiti, "passo")
    massimo, leva = _limite(limiti, "massimo"), _limite(limiti, "leva")

    def giu(x):
        if passo is None:
            return x
        return np.round(np.floor(x / passo + 1e-9) * passo, 10)

    ignoto = ~np.isfinite(rischio_usd) | (rischio_usd <= 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        grezzi = np.where(ignoto, 0.0, np.maximum(capitale, 0.0) * float(f) / rischio_usd)
    lotti = giu(grezzi)
    codice = np.zeros(lotti.shape, dtype=np.int8)
    if minimo is not None:
        codice = np.where(lotti < minimo - 1e-12, 3, codice)
    if massimo is not None:
        sopra = (codice == 0) & (lotti > massimo)
        lotti = np.where(sopra, giu(np.full(lotti.shape, massimo)), lotti)
        codice = np.where(sopra, 2, codice)
    if leva is not None and nozionale is not None:
        noz = np.asarray(nozionale, dtype=float)
        disponibile = np.maximum(capitale, 0.0) * leva
        if aperto is not None:
            disponibile = np.maximum(disponibile - np.asarray(aperto, dtype=float), 0.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            tetto = giu(np.where(noz > 0, disponibile / noz, np.inf))
        sopra = (codice != 3) & (lotti > tetto + 1e-12)
        lotti = np.where(sopra, tetto, lotti)
        sotto = sopra & (minimo is not None) & (lotti < (0.0 if minimo is None else minimo) - 1e-12)
        codice = np.where(sopra, np.where(sotto, 4, 1), codice)
    codice = np.where(ignoto, 5, codice)
    lotti = np.where(np.isin(codice, _SALTATI), 0.0, lotti)
    return lotti, codice


def lotti_rischio_fisso(capitale: float, f: float, rischio_unita: float, valore_unita_lotto: float,
                        limiti: dict | None = None, nozionale_lotto: float | None = None,
                        aperto: float | None = None) -> tuple[float, str]:
    """
    I lotti di UN trade col rischio fisso in percentuale (cap. 4.1).

        capitale            capitale prima del trade, nella valuta del conto
        f                   frazione rischiata (0,01 = 1%)
        rischio_unita       rischio del trade in unita' del symbol (es. pips allo stop)
        valore_unita_lotto  valore di 1 unita' per 1 lotto, nella valuta del conto
        limiti              {"minimo", "passo", "massimo", "leva"} (vedi testa del modulo)
        nozionale_lotto     valore di 1 lotto (serve solo se c'e' la leva)
        aperto              (19/12/2026, docs/103, il bot) il nozionale delle posizioni
                            gia' aperte, che il tetto della leva toglie, come nel MM
                            della lista (_ripercorri_ingressi); None = nessuna, come prima

    Ritorna (lotti, esito): esito e' una delle costanti OK, RIDOTTO_LEVA, ...
    Esempio del libro (p. 54): 100.000, 5%, stop 1.250 per contratto, passo 1
    -> 4 contratti.
    """
    lotti, codice = _lotti(np.array([capitale]), f, np.array([rischio_unita]),
                           np.array([valore_unita_lotto]),
                           None if nozionale_lotto is None else np.array([nozionale_lotto]), limiti,
                           aperto=None if aperto is None else np.array([float(aperto)]))
    return float(lotti[0]), _CODICI[int(codice[0])]


# ========================================================================
# 3 · La storia vera: una percentuale applicata alla sequenza dei trade
# ========================================================================

def _controlla_tabella(tabella: pd.DataFrame) -> None:
    mancano = [c for c in COLONNE if c not in tabella.columns]
    if mancano:
        raise ValueError(f"tabella dei trade senza le colonne {mancano} (vedi la testa del modulo).")


def ripercorri(tabella: pd.DataFrame, capitale: float, f: float,
               limiti: dict | None = None) -> pd.DataFrame:
    """
    Applica la frazione f alla sequenza vera dei trade, nell'ordine dato.

    Ritorna una tabella con una riga per trade (stesso indice di `tabella`):
        capitale_prima, lotti, esito, guadagno (valuta del conto),
        capitale_dopo, massimo (capitale massimo fin li'), drawdown_pct,
        perdita_pct_conto (perdita del trade in % del capitale prima)
    Il capitale non scende sotto zero; a zero i trade successivi si saltano.
    Con le colonne `ingresso` e `uscita` (20/11/2026, piu' monete): vedi la testa del modulo.
    """
    _controlla_tabella(tabella)
    limiti = _limiti_tabella(tabella, limiti)
    if "ingresso" in tabella.columns:
        return _ripercorri_ingressi(tabella, capitale, f, limiti)
    pips = tabella["pips_netti"].to_numpy(dtype=float)
    rischio = tabella["rischio_pips"].to_numpy(dtype=float)
    v_in = tabella["valore_entrata"].to_numpy(dtype=float)
    v_out = tabella["valore_uscita"].to_numpy(dtype=float)
    noz = tabella["nozionale_lotto"].to_numpy(dtype=float) if "nozionale_lotto" in tabella else None
    n = len(tabella)
    out = {k: np.empty(n) for k in ("capitale_prima", "lotti", "guadagno", "capitale_dopo",
                                    "massimo", "drawdown_pct", "perdita_pct_conto")}
    esiti = []
    c, picco = float(capitale), float(capitale)
    for i in range(n):
        lt, cod = _lotti(np.array([c]), f, rischio[i:i + 1], v_in[i:i + 1],
                         None if noz is None else noz[i:i + 1], _limiti_di(limiti, slice(i, i + 1)))
        lt, cod = float(lt[0]), int(cod[0])
        g = lt * pips[i] * v_out[i]
        out["capitale_prima"][i] = c
        out["lotti"][i] = lt
        out["guadagno"][i] = g
        out["perdita_pct_conto"][i] = (max(-g, 0.0) / c * 100.0) if c > 0 else 0.0
        c = max(c + g, 0.0)
        picco = max(picco, c)
        out["capitale_dopo"][i] = c
        out["massimo"][i] = picco
        out["drawdown_pct"][i] = (picco - c) / picco * 100.0 if picco > 0 else 0.0
        esiti.append(_CODICI[cod])
    r = pd.DataFrame(out, index=tabella.index)
    r.insert(2, "esito", esiti)
    return r


def _ripercorri_ingressi(tabella: pd.DataFrame, capitale: float, f: float, limiti) -> pd.DataFrame:
    """
    ripercorri con piu' monete (20/11/2026, docs/82 §14.4): i trade in ordine d'ingresso; prima di ogni ingresso si
    chiudono i trade usciti fino a quell'istante (in ordine d'uscita), poi i lotti dal capitale dei soli trade chiusi,
    con la leva sul nozionale gia' aperto. capitale_dopo, massimo e drawdown_pct di un trade sono quelli dopo la sua
    chiusura. Stesse operazioni di ripercorri, nello stesso ordine quando nessun trade e' aperto all'ingresso di un
    altro: senza trade sovrapposti i numeri sono quelli di prima, al bit.
    """
    import heapq
    ingresso = pd.DatetimeIndex(tabella["ingresso"]).asi8
    uscita = pd.DatetimeIndex(tabella["uscita"]).asi8
    if (np.diff(ingresso) < 0).any():
        raise ValueError("tabella dei trade con la colonna ingresso: serve l'ordine d'ingresso.")
    pips = tabella["pips_netti"].to_numpy(dtype=float)
    rischio = tabella["rischio_pips"].to_numpy(dtype=float)
    v_in = tabella["valore_entrata"].to_numpy(dtype=float)
    v_out = tabella["valore_uscita"].to_numpy(dtype=float)
    noz = tabella["nozionale_lotto"].to_numpy(dtype=float) if "nozionale_lotto" in tabella else None
    n = len(tabella)
    out = {k: np.empty(n) for k in ("capitale_prima", "lotti", "guadagno", "capitale_dopo",
                                    "massimo", "drawdown_pct", "perdita_pct_conto")}
    esiti = []
    c, picco = float(capitale), float(capitale)
    aperti, aperto = [], {}            # (uscita, riga) in un heap; riga -> nozionale aperto

    def chiudi(i):
        nonlocal c, picco
        c = max(c + out["guadagno"][i], 0.0)
        picco = max(picco, c)
        out["capitale_dopo"][i] = c
        out["massimo"][i] = picco
        out["drawdown_pct"][i] = (picco - c) / picco * 100.0 if picco > 0 else 0.0
        aperto.pop(i)

    for i in range(n):
        while aperti and aperti[0][0] <= ingresso[i]:
            chiudi(heapq.heappop(aperti)[1])
        gia = sum(aperto.values()) if aperto else 0.0
        lt, cod = _lotti(np.array([c]), f, rischio[i:i + 1], v_in[i:i + 1],
                         None if noz is None else noz[i:i + 1], _limiti_di(limiti, slice(i, i + 1)),
                         aperto=np.array([gia]))
        lt, cod = float(lt[0]), int(cod[0])
        g = lt * pips[i] * v_out[i]
        out["capitale_prima"][i] = c
        out["lotti"][i] = lt
        out["guadagno"][i] = g
        out["perdita_pct_conto"][i] = (max(-g, 0.0) / c * 100.0) if c > 0 else 0.0
        esiti.append(_CODICI[cod])
        aperto[i] = lt * noz[i] if noz is not None else 0.0
        heapq.heappush(aperti, (uscita[i], i))
    while aperti:
        chiudi(heapq.heappop(aperti)[1])
    r = pd.DataFrame(out, index=tabella.index)
    r.insert(2, "esito", esiti)
    return r


def sintesi_percorso(percorso: pd.DataFrame, capitale: float) -> dict:
    """I numeri riassuntivi di `ripercorri`."""
    fatti = percorso["lotti"] > 0
    esiti = percorso["esito"]
    finale = float(percorso["capitale_dopo"].iloc[-1]) if len(percorso) else float(capitale)
    return {
        "trade": int(len(percorso)),
        "fatti": int(fatti.sum()),
        "saltati": int(esiti.isin([SALTATO_MINIMO, SALTATO_LEVA, SALTATO_RISCHIO]).sum()),
        "leva_interviene": int(esiti.isin([RIDOTTO_LEVA, SALTATO_LEVA]).sum()),
        "capitale_iniziale": float(capitale),
        "capitale_finale": finale,
        "rendimento_pct": (finale / float(capitale) - 1.0) * 100.0,
        "drawdown_max_pct": float(percorso["drawdown_pct"].max()) if len(percorso) else 0.0,
        "perdita_peggiore_pct": float(percorso["perdita_pct_conto"].max()) if len(percorso) else 0.0,
        "lotti_min": float(percorso.loc[fatti, "lotti"].min()) if fatti.any() else 0.0,
        "lotti_medi": float(percorso.loc[fatti, "lotti"].mean()) if fatti.any() else 0.0,
        "lotti_max": float(percorso.loc[fatti, "lotti"].max()) if fatti.any() else 0.0,
    }


# ========================================================================
# 4 · Monte Carlo con money management (cap. 6)
# ========================================================================

def montecarlo_mm(tabella: pd.DataFrame, capitale: float, frazioni, n_trade: int,
                  n_sim: int = 10_000, limiti: dict | None = None, seed: int = 0,
                  percorsi: bool = False, indici: np.ndarray | None = None) -> dict:
    """
    Migliaia di sequenze di `n_trade` trade ripescati CON reimmissione dalla
    tabella (come engine/montecarlo.py), con il capitale che si moltiplica e i
    lotti ricalcolati a ogni trade. Le stesse sequenze per tutte le frazioni
    (le curve per f restano confrontabili).

    Ritorna {f: dict} con array lunghi n_sim:
        finale, drawdown_pct (massimo della sequenza), saltati, leva,
        bloccato (alla fine il capitale non basta per il lotto minimo con il
        rischio mediano della tabella)
        e se percorsi=True anche "percorsi": capitale dopo ogni trade
        (n_sim x (n_trade + 1)).
    `indici` (facoltativo) fissa le sequenze a mano: serve ai test.
    Con la colonna `giorno` (20/11/2026, piu' monete): si ripescano giorni interi (vedi la testa del modulo e
    _montecarlo_giorni); `indici` sono allora giorni.
    """
    _controlla_tabella(tabella)
    limiti = _limiti_tabella(tabella, limiti)
    if "giorno" in tabella.columns:
        return _montecarlo_giorni(tabella, capitale, frazioni, n_trade, n_sim, limiti, seed, percorsi, indici)
    pips = tabella["pips_netti"].to_numpy(dtype=float)
    rischio = tabella["rischio_pips"].to_numpy(dtype=float)
    v_in = tabella["valore_entrata"].to_numpy(dtype=float)
    v_out = tabella["valore_uscita"].to_numpy(dtype=float)
    noz = tabella["nozionale_lotto"].to_numpy(dtype=float) if "nozionale_lotto" in tabella else None
    if len(tabella) == 0:
        raise ValueError("tabella dei trade vuota.")
    if indici is None:
        rng = np.random.default_rng(seed)
        indici = rng.integers(0, len(tabella), size=(int(n_sim), int(n_trade)))
    indici = np.asarray(indici)
    m, lung = indici.shape
    ok = np.isfinite(rischio) & (rischio > 0)
    rischio_med = float(np.median(rischio[ok] * v_in[ok])) if ok.any() else np.nan
    minimo = _limite(limiti, "minimo")

    risultati = {}
    for f in np.atleast_1d(frazioni):
        f = float(f)
        c = np.full(m, float(capitale))
        picco = c.copy()
        dd = np.zeros(m)
        saltati = np.zeros(m, dtype=int)
        leva = np.zeros(m, dtype=int)
        storia = np.empty((m, lung + 1)) if percorsi else None
        if percorsi:
            storia[:, 0] = c
        for t in range(lung):
            j = indici[:, t]
            lt, cod = _lotti(c, f, rischio[j], v_in[j], None if noz is None else noz[j], _limiti_di(limiti, j))
            c = np.maximum(c + lt * pips[j] * v_out[j], 0.0)
            picco = np.maximum(picco, c)
            with np.errstate(divide="ignore", invalid="ignore"):
                dd = np.maximum(dd, np.where(picco > 0, (picco - c) / picco, 0.0))
            saltati += np.isin(cod, _SALTATI)
            leva += np.isin(cod, _LEVA)
            if percorsi:
                storia[:, t + 1] = c
        if minimo is not None and np.isfinite(rischio_med):
            bloccato = c * f / rischio_med < minimo - 1e-12
        else:
            bloccato = c <= 0
        risultati[f] = {"finale": c, "drawdown_pct": dd * 100.0, "saltati": saltati,
                        "leva": leva, "bloccato": bloccato}
        if percorsi:
            risultati[f]["percorsi"] = storia
    return risultati


class _Giorni:
    """
    I giorni della tabella (colonna `giorno`, trade in ordine d'ingresso) come liste di eventi, per _montecarlo_giorni:
    per ogni giorno le aperture e le chiusure dei suoi trade con la regola di _ripercorri_ingressi (prima di ogni
    ingresso si chiudono i trade usciti fino a quell'istante, in ordine d'uscita); alla fine del giorno si chiudono
    tutti quelli rimasti. Il giorno in piu',
    in fondo, e' vuoto: e' il -1 degli indici (un tratto di storia vera che finisce).
    """

    def __init__(self, tabella: pd.DataFrame):
        from .montecarlo import gruppi_giorni
        if "ingresso" not in tabella.columns or "uscita" not in tabella.columns:
            raise ValueError("la colonna giorno vuole anche le colonne ingresso e uscita.")
        self.primo, self.quanti = gruppi_giorni(tabella["giorno"])
        ingresso = pd.DatetimeIndex(tabella["ingresso"]).asi8
        uscita = pd.DatetimeIndex(tabella["uscita"]).asi8
        self.n = int(self.primo.size)
        self.posti = int(self.quanti.max()) if self.n else 0
        e_max = 2 * self.posti
        self.tipo = np.zeros((self.n + 1, e_max), dtype=np.int8)          # 0 niente, 1 apre, 2 chiude
        self.riga = np.zeros((self.n + 1, e_max), dtype=np.int64)
        self.posto = np.zeros((self.n + 1, e_max), dtype=np.int64)
        self.eventi = np.zeros(self.n + 1, dtype=np.int64)
        import heapq
        for d in range(self.n):
            ev, aperti = [], []            # la regola di _ripercorri_ingressi, dentro il giorno
            for k, r in enumerate(range(self.primo[d], self.primo[d] + self.quanti[d])):
                while aperti and aperti[0][0] <= ingresso[r]:
                    _, kk, rr = heapq.heappop(aperti)
                    ev.append((2, rr, kk))
                ev.append((1, r, k))
                heapq.heappush(aperti, (uscita[r], k, r))
            while aperti:
                _, kk, rr = heapq.heappop(aperti)
                ev.append((2, rr, kk))
            for e, (tipo, r, k) in enumerate(ev):
                self.tipo[d, e], self.riga[d, e], self.posto[d, e] = tipo, r, k
            self.eventi[d] = len(ev)

    def tratti(self, n_trade: int) -> tuple[np.ndarray, int]:
        """
        I tratti di storia vera per controlla_storia: da ogni giorno, i giorni dopo di fila finche' ci sono `n_trade`
        trade; senza abbastanza trade, un tratto solo da tutta la storia. Ritorna (indici con -1 in fondo, lunghezza).
        """
        tot = int(self.quanti.sum())
        lung = min(int(n_trade), tot)
        dopo = np.cumsum(self.quanti[::-1])[::-1]                    # trade dal giorno d alla fine
        inizi = np.flatnonzero(dopo >= lung) if lung == int(n_trade) else np.array([0])
        cum = np.r_[0, np.cumsum(self.quanti)]
        fine = np.searchsorted(cum, cum[inizi] + lung, side="left")  # il giorno dopo l'ultimo che serve
        k = int((fine - inizi).max())
        indici = inizi[:, None] + np.arange(k)[None, :]
        indici = np.where(indici < fine[:, None], indici, -1)
        return indici, lung


def _montecarlo_giorni(tabella, capitale, frazioni, n_trade, n_sim, limiti, seed, percorsi, indici) -> dict:
    """
    montecarlo_mm a giorni interi (20/11/2026, docs/82 §14.4): ogni sequenza e' fatta di giorni pescati con
    reimmissione (rng.integers come i trade di prima); dentro il giorno la regola di ripercorri con ingresso e uscita
    (capitale dai trade chiusi, leva sul nozionale aperto); la sequenza finisce alla chiusura numero `n_trade`.
    Con un trade per giorno le operazioni sono quelle di prima, nello stesso ordine: stessi numeri, al bit.
    """
    pips = tabella["pips_netti"].to_numpy(dtype=float)
    rischio = tabella["rischio_pips"].to_numpy(dtype=float)
    v_in = tabella["valore_entrata"].to_numpy(dtype=float)
    v_out = tabella["valore_uscita"].to_numpy(dtype=float)
    noz = tabella["nozionale_lotto"].to_numpy(dtype=float) if "nozionale_lotto" in tabella else None
    if len(tabella) == 0:
        raise ValueError("tabella dei trade vuota.")
    G = _Giorni(tabella)
    if indici is None:
        rng = np.random.default_rng(seed)
        indici = rng.integers(0, G.n, size=(int(n_sim), int(n_trade)))
    indici = np.ascontiguousarray(np.where(np.asarray(indici) < 0, G.n, np.asarray(indici)), dtype=np.int64)
    m, k = indici.shape
    n_trade = int(n_trade)
    ok = np.isfinite(rischio) & (rischio > 0)
    minimo = _limite(limiti, "minimo")
    if isinstance(minimo, np.ndarray):
        soglia_blocco = float(np.median((minimo * rischio * v_in)[ok])) if ok.any() else np.nan
    else:
        rischio_med = float(np.median(rischio[ok] * v_in[ok])) if ok.any() else np.nan
    n = len(tabella)
    lim = [x for nome in ("minimo", "passo", "massimo", "leva") for x in _per_riga(limiti, nome, n)]
    colonne = [np.ascontiguousarray(x, dtype=np.float64) for x in (pips, rischio, v_in, v_out)]
    ha_noz = noz is not None
    noz_c = np.ascontiguousarray(noz if ha_noz else np.zeros(n), dtype=np.float64)
    risultati = {}
    for f in np.atleast_1d(frazioni):
        f = float(f)
        c = np.empty(m)
        dd = np.empty(m)
        saltati = np.zeros(m, dtype=int)
        leva = np.zeros(m, dtype=int)
        # una sequenza che finisce prima (un tratto di storia vera corto) tiene l'ultimo capitale: lo fa il nucleo
        storia = np.full((m, n_trade + 1), np.nan) if percorsi else np.empty((0, 0))
        _mc_giorni_nb(indici, n_trade, float(capitale), f, *colonne, ha_noz, noz_c, *lim,
                      G.tipo, G.riga, G.posto, G.eventi, max(G.posti, 1),
                      c, dd, saltati, leva, bool(percorsi), storia)
        if isinstance(minimo, np.ndarray):
            bloccato = c * f < soglia_blocco - 1e-12 if np.isfinite(soglia_blocco) else c <= 0
        elif minimo is not None and np.isfinite(rischio_med):
            bloccato = c * f / rischio_med < minimo - 1e-12
        else:
            bloccato = c <= 0
        risultati[f] = {"finale": c, "drawdown_pct": dd * 100.0, "saltati": saltati,
                        "leva": leva, "bloccato": bloccato}
        if percorsi:
            risultati[f]["percorsi"] = storia
    return risultati


def _per_riga(limiti, nome: str, n: int) -> tuple:
    """(c'è, valori per riga) di un limite dei lotti, per il nucleo: un numero solo diventa lo stesso numero su ogni
    riga (stesso valore, stessi conti); None = assente."""
    v = _limite(limiti, nome)
    if v is None:
        return False, np.zeros(n)
    if isinstance(v, np.ndarray):
        return True, np.ascontiguousarray(v, dtype=np.float64)
    return True, np.full(n, v)


# ------------------------------------------------------------------ il nucleo compilato (docs/91 §3, F2)
# Le operazioni di _lotti e del ciclo di _montecarlo_giorni di prima, una simulazione alla volta, nello stesso ordine:
# niente fastmath, niente somme riordinate. np.maximum come numpy (tiene il NaN), np.round(x, 10) come numpy
# (moltiplica per 10^10, arrotonda all'intero pari, divide), divisioni per zero come numpy (error_model="numpy").
@njit(cache=True, error_model="numpy")
def _massimo_nb(a, b):
    if a >= b or a != a:
        return a
    return b


@njit(cache=True, error_model="numpy")
def _giu_nb(x, ha_passo, passo):
    if not ha_passo:
        return x
    return np.rint(np.floor(x / passo + 1e-9) * passo * 1e10) / 1e10


@njit(cache=True, error_model="numpy")
def _lotti_nb(capitale, f, rischio_unita, valore, ha_noz, nozionale, ha_min, minimo, ha_passo, passo,
              ha_max, massimo, ha_leva, leva, aperto):
    rischio_usd = rischio_unita * valore
    ignoto = (not np.isfinite(rischio_usd)) or rischio_usd <= 0
    if ignoto:
        grezzi = 0.0
    else:
        grezzi = _massimo_nb(capitale, 0.0) * f / rischio_usd
    lotti = _giu_nb(grezzi, ha_passo, passo)
    codice = 0
    if ha_min and lotti < minimo - 1e-12:
        codice = 3
    if ha_max and codice == 0 and lotti > massimo:
        lotti = _giu_nb(massimo, ha_passo, passo)
        codice = 2
    if ha_leva and ha_noz:
        disponibile = _massimo_nb(capitale, 0.0) * leva
        disponibile = _massimo_nb(disponibile - aperto, 0.0)
        if nozionale > 0:
            tetto = _giu_nb(disponibile / nozionale, ha_passo, passo)
        else:
            tetto = _giu_nb(np.inf, ha_passo, passo)
        if codice != 3 and lotti > tetto + 1e-12:
            lotti = tetto
            if ha_min and lotti < minimo - 1e-12:
                codice = 4
            else:
                codice = 1
    if ignoto:
        codice = 5
    if codice == 3 or codice == 4 or codice == 5:
        lotti = 0.0
    return lotti, codice


@njit(cache=True, error_model="numpy")
def _mc_giorni_nb(indici, n_trade, capitale, f, pips, rischio, v_in, v_out, ha_noz, noz,
                  ha_min, minimo, ha_passo, passo, ha_max, massimo, ha_leva, leva,
                  tipo, riga, posto, eventi, posti, finale, dd_out, saltati, leva_out, percorsi, storia):
    m, k = indici.shape
    g_aperto = np.zeros(posti)
    n_aperto = np.zeros(posti)
    for s in range(m):
        c = capitale
        picco = c
        dd = 0.0
        chiusi = 0
        aperto = 0.0
        sa = 0
        le = 0
        g_aperto[:] = 0.0
        n_aperto[:] = 0.0
        if percorsi:
            storia[s, 0] = c
        for t in range(k):
            if chiusi >= n_trade:
                break
            d = indici[s, t]
            for e in range(eventi[d]):
                if chiusi >= n_trade:
                    break
                ti = tipo[d, e]
                if ti == 1:
                    r = riga[d, e]
                    p = posto[d, e]
                    lt, cod = _lotti_nb(c, f, rischio[r], v_in[r], ha_noz, noz[r], ha_min, minimo[r],
                                        ha_passo, passo[r], ha_max, massimo[r], ha_leva, leva[r], aperto)
                    g_aperto[p] = lt * pips[r] * v_out[r]
                    n_aperto[p] = lt * noz[r] if ha_noz else 0.0
                    aperto = aperto + n_aperto[p]
                    if cod == 3 or cod == 4 or cod == 5:
                        sa += 1
                    if cod == 1 or cod == 4:
                        le += 1
                elif ti == 2:
                    p = posto[d, e]
                    c = _massimo_nb(c + g_aperto[p], 0.0)
                    aperto = aperto - n_aperto[p]
                    picco = _massimo_nb(picco, c)
                    x = (picco - c) / picco if picco > 0 else 0.0
                    dd = _massimo_nb(dd, x)
                    chiusi += 1
                    if percorsi:
                        storia[s, chiusi] = c
        finale[s] = c
        dd_out[s] = dd
        saltati[s] = sa
        leva_out[s] = le
        if percorsi:                      # come pandas ffill: un vuoto prende l'ultimo capitale scritto
            for j in range(1, storia.shape[1]):
                if storia[s, j] != storia[s, j]:
                    storia[s, j] = storia[s, j - 1]


def calibra(tabella: pd.DataFrame, capitale: float, drawdown_max_pct: float, n_trade: int,
            frazioni=GRIGLIA, percentile: int = 95, n_sim: int = 10_000,
            limiti: dict | None = None, seed: int = 0) -> tuple[pd.DataFrame, float | None]:
    """
    La scelta della frazione (secure f, cap. 4.3 + Monte Carlo del cap. 6).

    Per ogni frazione della griglia: drawdown mediano e al `percentile`,
    rendimento mediano, probabilita' di chiudere in perdita e di restare
    bloccati, trade saltati e interventi della leva (in % dei trade).

    La frazione scelta e' la piu' alta della griglia il cui drawdown al
    `percentile` resta entro `drawdown_max_pct`, contando dal basso senza
    salti (si ferma alla prima frazione che supera il limite). None se
    nemmeno la prima resta entro il limite.

    Ritorna (tabella, frazione scelta).
    """
    mc = montecarlo_mm(tabella, capitale, frazioni, n_trade, n_sim=n_sim, limiti=limiti, seed=seed)
    righe = []
    for f, r in mc.items():
        rend = (r["finale"] / float(capitale) - 1.0) * 100.0
        righe.append({
            "f": f,
            "drawdown_p50": float(np.percentile(r["drawdown_pct"], 50)),
            f"drawdown_p{int(percentile)}": float(np.percentile(r["drawdown_pct"], percentile)),
            "rendimento_p50": float(np.median(rend)),
            "p_perdita": float((rend < 0).mean() * 100.0),
            "p_bloccato": float(r["bloccato"].mean() * 100.0),
            "saltati_pct": float(r["saltati"].mean() / max(n_trade, 1) * 100.0),
            "leva_pct": float(r["leva"].mean() / max(n_trade, 1) * 100.0),
        })
    t = pd.DataFrame(righe)
    scelta = None
    for _, riga in t.iterrows():
        if riga[f"drawdown_p{int(percentile)}"] <= float(drawdown_max_pct):
            scelta = float(riga["f"])
        else:
            break
    return t, scelta


def tratti_storia(n: int, lunghezza: int) -> np.ndarray:
    """
    Gli indici di tutti i tratti di `lunghezza` trade CONSECUTIVI di una
    storia di `n` trade, uno per riga (il primo dal trade 0, l'ultimo che
    finisce all'ultimo trade). Con meno trade della lunghezza: un solo tratto,
    tutta la storia.
    """
    if n <= 0:
        raise ValueError("storia senza trade.")
    lung = min(int(lunghezza), int(n))
    return np.arange(n - lung + 1)[:, None] + np.arange(lung)[None, :]


def controlla_storia(tabella: pd.DataFrame, capitale: float, drawdown_max_pct: float, n_trade: int,
                     f_montecarlo: float | None, frazioni=GRIGLIA,
                     limiti: dict | None = None) -> dict:
    """
    P1 (23/10/2026): la secure f controllata anche sulla STORIA VERA.

    La storia vera dei trade (in-sample, nel loro ordine) si taglia in tutti i
    tratti consecutivi lunghi quanto l'orizzonte del Monte Carlo (`n_trade`
    trade); ogni tratto parte da `capitale`, con i lotti ricalcolati a ogni
    trade e gli stessi limiti, proprio come una sequenza simulata. Il
    drawdown della storia vera, per ogni frazione, e' il peggiore fra i tratti.

    Partendo da `f_montecarlo` (la scelta di `calibra`) si scende lungo la
    griglia finche' il drawdown della storia vera resta entro
    `drawdown_max_pct`. None se nessun gradino lo rispetta (o se il Monte
    Carlo non aveva scelto niente).

    Ritorna un dict:
        f           la frazione scelta (None = nessuna)
        deciso      "Monte Carlo" (la storia vera non ha cambiato niente, o il
                    Monte Carlo non aveva scelto niente) oppure "storia vera"
        tabella     per ogni frazione: f, drawdown_storia (%), tratto (riga del
                    tratto peggiore), inizio, fine (posizione nella tabella dei
                    trade del primo e dell'ultimo trade di quel tratto)
        f_montecarlo, lunghezza (trade per tratto), tratti (quanti tratti)
    """
    _controlla_tabella(tabella)
    if "giorno" in tabella.columns:            # 20/11/2026: tratti di giorni interi (docs/82 §14.4)
        G = _Giorni(tabella)
        tratti, lung = G.tratti(n_trade)
        mc = montecarlo_mm(tabella, capitale, frazioni, lung, limiti=limiti, indici=tratti)
        inizio = G.primo[tratti[:, 0]]
        bordi = np.c_[inizio, inizio + lung - 1]
    else:
        tratti = tratti_storia(len(tabella), n_trade)
        lung = tratti.shape[1]
        mc = montecarlo_mm(tabella, capitale, frazioni, lung, limiti=limiti, indici=tratti)
        bordi = np.c_[tratti[:, 0], tratti[:, -1]]
    righe = []
    for f, r in mc.items():
        j = int(np.argmax(r["drawdown_pct"]))
        righe.append({"f": f, "drawdown_storia": float(r["drawdown_pct"][j]), "tratto": j,
                      "inizio": int(bordi[j, 0]), "fine": int(bordi[j, 1])})
    t = pd.DataFrame(righe)
    scelta = None
    if f_montecarlo is not None:
        sotto = t[t["f"] <= float(f_montecarlo) + 1e-12].iloc[::-1]
        for _, riga in sotto.iterrows():
            if riga["drawdown_storia"] <= float(drawdown_max_pct):
                scelta = float(riga["f"])
                break
    deciso = ("Monte Carlo" if f_montecarlo is None
              or (scelta is not None and abs(scelta - float(f_montecarlo)) < 1e-12) else "storia vera")
    if deciso == "Monte Carlo" and f_montecarlo is not None:
        scelta = f_montecarlo                       # identica al bit alla scelta del Monte Carlo
    return {"f": scelta, "deciso": deciso, "tabella": t, "f_montecarlo": f_montecarlo,
            "lunghezza": int(lung), "tratti": int(tratti.shape[0])}


def _unita_fissa(tabella, per_nozionale):
    u = tabella["pips_netti"].to_numpy(dtype=float) * tabella["valore_uscita"].to_numpy(dtype=float)
    if per_nozionale:
        if "nozionale_lotto" not in tabella:
            raise ValueError("per_nozionale=True richiede la colonna nozionale_lotto.")
        noz = tabella["nozionale_lotto"].to_numpy(dtype=float)
        with np.errstate(divide="ignore", invalid="ignore"):
            u = np.where(np.isfinite(noz) & (noz > 0), u / noz, np.nan)
    return np.where(np.isfinite(u), u, 0.0)


def _percorsi_fissi(guadagni_unitari, capitale, esposizione):
    c = capitale + esposizione * np.cumsum(guadagni_unitari, axis=1)
    morto = np.maximum.accumulate(c <= 0, axis=1)
    c = np.where(morto, 0.0, c)
    c = np.concatenate([np.full((c.shape[0], 1), capitale), c], axis=1)
    picco = np.maximum.accumulate(c, axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        dd = np.where(picco > 0, (picco - c) / picco, 0.0).max(axis=1)
    return {"finale": c[:, -1], "drawdown_pct": dd * 100.0}


def montecarlo_fisso(tabella: pd.DataFrame, capitale: float, esposizione: float, n_trade: int,
                     n_sim: int = 10_000, seed: int = 0, per_nozionale: bool = False,
                     indici: np.ndarray | None = None) -> dict:
    """
    P3 (23/10/2026): lo stesso Monte Carlo di `montecarlo_mm` (stesse
    sequenze a parita' di seme), ma con la STESSA ESPOSIZIONE a ogni trade:

        per_nozionale=False   `esposizione` lotti a ogni trade:
                              guadagno = lotti x pips_netti x valore_uscita
        per_nozionale=True    `esposizione` dollari di nozionale a ogni trade
                              (crypto, coerente con il bp):
                              guadagno = dollari x pips_netti x valore_uscita / nozionale_lotto

    Esposizione continua: niente passo, minimo o leva. Il capitale non scende
    sotto zero (da li' resta a zero). Ritorna {"finale", "drawdown_pct"}.
    """
    _controlla_tabella(tabella)
    u = _unita_fissa(tabella, per_nozionale)
    if indici is None:
        rng = np.random.default_rng(seed)
        indici = rng.integers(0, _quanti_da_pescare(tabella), size=(int(n_sim), int(n_trade)))
    return _percorsi_fissi(_guadagni_pescati(tabella, u, indici, int(n_trade)), float(capitale), float(esposizione))


def _quanti_da_pescare(tabella: pd.DataFrame) -> int:
    """I trade, o i giorni con la colonna `giorno` (20/11/2026)."""
    if "giorno" in tabella.columns:
        from .montecarlo import gruppi_giorni
        return int(gruppi_giorni(tabella["giorno"])[0].size)
    return len(tabella)


def _guadagni_pescati(tabella: pd.DataFrame, u: np.ndarray, indici, n_trade: int) -> np.ndarray:
    """I guadagni unitari delle sequenze: u[indici], o con la colonna `giorno` i trade dei giorni pescati, in ordine
    d'ingresso, tagliati a n_trade (20/11/2026)."""
    if "giorno" not in tabella.columns:
        return u[np.asarray(indici)]
    from .montecarlo import gruppi_giorni, sequenze_giorni
    primo, quanti = gruppi_giorni(tabella["giorno"])
    pos = sequenze_giorni(primo, quanti, indici, n_trade)
    return np.where(pos >= 0, u[np.maximum(pos, 0)], 0.0)


def confronto_esposizione_fissa(tabella: pd.DataFrame, capitale: float, f: float, n_trade: int,
                                n_sim: int = 10_000, limiti: dict | None = None, seed: int = 0,
                                per_nozionale: bool = False, percentile: int = 95) -> pd.DataFrame:
    """
    P3 (23/10/2026): rischio in percentuale contro stessa esposizione a ogni
    trade, A PARITA' DI DRAWDOWN SFORTUNATO. L'esposizione fissa si cerca per
    bisezione: quella il cui drawdown al `percentile`, sulle stesse storie
    simulate (stesso seme, stessi trade ripescati, stessa lunghezza), e'
    uguale a quello della frazione f (il drawdown cresce con l'esposizione).

    Ritorna due righe: modo, esposizione (f, oppure lotti o dollari per
    trade), rendimento_p50, drawdown_p50, drawdown_p<percentile> (in %).
    Solo da leggere: non decide niente. Esposizione NaN se il drawdown della
    frazione e' zero o se nessun trade perde.
    """
    _controlla_tabella(tabella)
    rng = np.random.default_rng(seed)
    indici = rng.integers(0, _quanti_da_pescare(tabella), size=(int(n_sim), int(n_trade)))
    perc = montecarlo_mm(tabella, capitale, [f], int(n_trade), limiti=limiti, indici=indici)[float(f)]
    obiettivo = float(np.percentile(perc["drawdown_pct"], percentile))
    g = _guadagni_pescati(tabella, _unita_fissa(tabella, per_nozionale), indici, int(n_trade))

    def dd(e):
        return float(np.percentile(_percorsi_fissi(g, float(capitale), e)["drawdown_pct"], percentile))

    esposizione = float("nan")
    if obiettivo > 0 and (g < 0).any():
        basso, alto = 0.0, float(capitale) if per_nozionale else 1.0
        for _ in range(200):
            if dd(alto) >= obiettivo:
                break
            basso, alto = alto, alto * 2.0
        for _ in range(50):                     # fino a uno scarto dello 0,01 % sull'esposizione
            if alto - basso <= 1e-4 * alto:
                break
            medio = (basso + alto) / 2.0
            if dd(medio) < obiettivo:
                basso = medio
            else:
                alto = medio
        esposizione = (basso + alto) / 2.0
    if np.isfinite(esposizione):
        fisso = _percorsi_fissi(g, float(capitale), esposizione)
    else:
        fisso = {"finale": np.full(len(g), np.nan), "drawdown_pct": np.full(len(g), np.nan)}
    righe = []
    for modo, esp, r in (("rischio in percentuale", float(f), perc),
                         ("stessa esposizione a ogni trade", esposizione, fisso)):
        rend = (r["finale"] / float(capitale) - 1.0) * 100.0
        righe.append({"modo": modo, "esposizione": esp,
                      "rendimento_p50": float(np.median(rend)),
                      "drawdown_p50": float(np.percentile(r["drawdown_pct"], 50)),
                      f"drawdown_p{int(percentile)}": float(np.percentile(r["drawdown_pct"], percentile))})
    return pd.DataFrame(righe)


def zscore(risultati) -> dict:
    """
    z-score della sequenza dei trade (cap. 5.7, p. 110-112): misura se vincite
    e perdite tendono ad alternarsi (z positivo) o ad arrivare in serie (z
    negativo). Una "serie" e' un blocco di trade consecutivi dello stesso esito;
    i trade a zero contano fra i perdenti, come nel libro.

        z = (N (R - 0,5) - X) / sqrt(X (X - N) / (N - 1)),   X = 2 W L

    Ritorna {z, n, serie, vincenti, perdenti}. z NaN se mancano vincite o
    perdite. Fase 2 di docs/61: serve solo come AVVISO sul Monte Carlo (con z
    sotto -1,96 le perdite arrivano a grappoli e i drawdown simulati, che
    trattano i trade come indipendenti, sono ottimisti).
    """
    x = np.asarray(risultati, dtype=float)
    x = x[np.isfinite(x)]
    vince = x > 0
    n = int(x.size)
    w = int(vince.sum())
    l = n - w
    serie = int(1 + np.count_nonzero(vince[1:] != vince[:-1])) if n else 0
    xx = 2.0 * w * l
    if n < 2 or w == 0 or l == 0 or xx - n <= 0:
        z = float("nan")
    else:
        z = float((n * (serie - 0.5) - xx) / np.sqrt(xx * (xx - n) / (n - 1)))
    return {"z": z, "n": n, "serie": serie, "vincenti": w, "perdenti": l}


def tabella_controllo(tabella: pd.DataFrame, capitale: float, f: float, orizzonti: dict,
                      n_sim: int = 10_000, limiti: dict | None = None, seed: int = 0,
                      percentili=(50, 95, 99)) -> pd.DataFrame:
    """
    La tabella di controllo per il live in percentuale (cap. 7, piano di
    lavoro): con la frazione f, per ogni orizzonte {nome: numero di trade} i
    percentili del drawdown massimo, il rendimento sfortunato (5°) e tipico
    (50°) e la probabilita' di essere in perdita. Percentili veri delle
    simulazioni, come lo stress test (decisione di Mattia, docs/61 §13.6).

    Colonne: periodo, trade, drawdown_p50 ... , rendimento_p5, rendimento_p50,
    p_perdita.
    """
    righe = []
    for nome, n in orizzonti.items():
        r = montecarlo_mm(tabella, capitale, [f], int(n), n_sim=n_sim, limiti=limiti,
                          seed=seed)[float(f)]
        rend = (r["finale"] / float(capitale) - 1.0) * 100.0
        riga = {"periodo": nome, "trade": int(n)}
        for p in percentili:
            riga[f"drawdown_p{p}"] = float(np.percentile(r["drawdown_pct"], p))
        riga["rendimento_p5"] = float(np.percentile(rend, 5))
        riga["rendimento_p50"] = float(np.median(rend))
        riga["p_perdita"] = float((rend < 0).mean() * 100.0)
        righe.append(riga)
    return pd.DataFrame(righe)


def percentile_drawdown(tabella: pd.DataFrame, capitale: float, f: float, n_trade: int,
                        drawdown_pct: float, n_sim: int = 10_000, limiti: dict | None = None,
                        seed: int = 0) -> float:
    """
    In che percentile cade un drawdown osservato (es. quello out-of-sample)
    fra le sequenze simulate della STESSA lunghezza con la frazione f:
    quota delle simulazioni con drawdown minore o uguale, in %.
    """
    r = montecarlo_mm(tabella, capitale, [f], int(n_trade), n_sim=n_sim, limiti=limiti,
                      seed=seed)[float(f)]
    return float((r["drawdown_pct"] <= float(drawdown_pct) + 1e-12).mean() * 100.0)


def banda(tabella: pd.DataFrame, capitale: float, f: float, n_trade: int,
          n_sim: int = 10_000, limiti: dict | None = None, seed: int = 0,
          percentili=(5, 50, 95)) -> pd.DataFrame:
    """
    Il capitale atteso trade dopo trade con la frazione f: percentili delle
    sequenze simulate dopo 0, 1, ..., n_trade trade. Serve a vedere dove cade
    la storia vera (out-of-sample) rispetto al piano fatto sull'in-sample.
    """
    r = montecarlo_mm(tabella, capitale, [f], n_trade, n_sim=n_sim, limiti=limiti,
                      seed=seed, percorsi=True)[float(f)]["percorsi"]
    return pd.DataFrame({f"p{p}": np.percentile(r, p, axis=0) for p in percentili})
