"""
Da indicatore a trigger (docs/83 §5).

Un evento scatta quando l'indicatore ATTRAVERSA un livello, verso l'alto (SU) o verso il basso (GIU):

    ZERO      lo 0, solo per gli indicatori con segno
    MEDIA20   la media mobile dell'indicatore stesso, 20 barre (barra compresa)
    P10 ... P90   il 10°, 25°, 50°, 75°, 90° percentile mobile sulle ultime 500 barre, barra ESCLUSA

Attraversare verso l'alto: sopra il livello sulla barra, sotto o uguale sulla barra prima (come helpers._cross_up);
verso il basso al contrario. Scatta solo la prima barra (helpers._evento). Ogni attraversamento da' un trigger long
e uno short, con la stessa serie: quale lato funziona lo decide chi misura.

Un trigger e' un oggetto `TriggerGenerato`, chiamabile come le funzioni di entry_long.py: riceve il df (OHLCV) e
restituisce una Series booleana con lo stesso indice. E' un oggetto (non una funzione annidata) perche' si possa
passare ai processi della fabbrica.

Barre senza valore (24/12/2026, incarico 106): una ricetta che divide per una serie che vale 0 (per esempio sv, quando
il Close e' uguale a quello della barra prima) su quella barra non ha valore. Quella barra non da' un evento e non entra
nel conto; il livello si calcola sui valori che ci sono, se sono almeno la meta' della finestra (250 su 500 per i
percentili, 10 su 20 per MEDIA20). Il primo livello arriva quando dal primo valore dell'indicatore e' passata una
finestra intera, cosi' le ricette senza buchi danno gli stessi numeri di prima, al bit.

I cinque percentili si calcolano insieme, in un passaggio solo (percentili_mobili, numba; docs/91 §4, F3): stessi
numeri al bit di pandas, rolling(500, min_periods=250).quantile(q, interpolazione lineare).shift(1), dal punto in cui
sono passate 500 barre dal primo valore.

Cache: lo stesso indicatore serve a 24-28 trigger; il valore e i livelli si tengono in memoria per le ultime
`CACHE_RICETTE` ricette e lo stesso df (stessi dati, stesso oggetto). `svuota_cache()` la svuota (la chiama anche
il collaudo del catalogo a ogni taglio).
"""
from __future__ import annotations

import weakref
from collections import OrderedDict

import numpy as np
import pandas as pd
from numba import njit

from helpers import _evento

from . import ricette as R

MEDIA_BARRE = 20
MEDIA_MINIMO = MEDIA_BARRE // 2                   # quanti valori servono nella finestra (incarico 106): la meta'
PERCENTILI = (10, 25, 50, 75, 90)
PERCENTILI_BARRE = 500
PERCENTILI_MINIMO = PERCENTILI_BARRE // 2
NOMI_PERCENTILI = tuple(f"P{p}" for p in PERCENTILI)
LIVELLI = ("ZERO", "MEDIA20") + NOMI_PERCENTILI
VERSI = ("SU", "GIU")
CACHE_RICETTE = 2

_CACHE: OrderedDict = OrderedDict()


def svuota_cache() -> None:
    _CACHE.clear()


def _chiave_df(df: pd.DataFrame) -> tuple:
    idx = df.index
    return (id(df), len(idx), idx[0] if len(idx) else None, idx[-1] if len(idx) else None)


def _voce(ricetta: tuple, df: pd.DataFrame) -> dict:
    """La voce di cache della ricetta su questo df: {"x": indicatore, livello: serie del livello}."""
    k = (ricetta, _chiave_df(df))
    v = _CACHE.get(k)
    if v is not None and v["df"]() is df:
        _CACHE.move_to_end(k)
        return v
    v = {"df": weakref.ref(df), "x": R.calcola(ricetta, df)}
    _CACHE[k] = v
    while len(_CACHE) > CACHE_RICETTE:
        _CACHE.popitem(last=False)
    return v


@njit(cache=True, error_model="numpy")
def _percentili_nb(v, finestra, minimo, qs):
    """
    I percentili qs sulle ultime `finestra` barre, barra esclusa (out[k, i] usa le barre i-finestra .. i-1): la
    finestra si tiene in ordine (entra la barra nuova dopo i valori uguali, esce il primo valore uguale a quello
    vecchio, come la skiplist di pandas, così anche lo 0 con segno sta nello stesso posto) e i NaN non entrano. Dà NaN
    una finestra con meno di `minimo` valori o cominciata prima del primo valore di v. La formula è quella di pandas:
    posizione q × (n − 1) e, fra due valori, basso + (alto − basso) × frazione.
    """
    n = v.shape[0]
    out = np.full((qs.shape[0], n), np.nan)
    ordinati = np.empty(finestra + 1)
    m = 0
    primo = n                                            # la barra del primo valore
    for i in range(n):
        val = v[i]
        if val == val:                                   # entra: dopo i valori uguali
            primo = min(primo, i)
            lo, hi = 0, m
            while lo < hi:
                mid = (lo + hi) // 2
                if ordinati[mid] > val:
                    hi = mid
                else:
                    lo = mid + 1
            for j in range(m, lo, -1):
                ordinati[j] = ordinati[j - 1]
            ordinati[lo] = val
            m += 1
        if i >= finestra:
            vecchio = v[i - finestra]
            if vecchio == vecchio:                       # esce: il primo valore uguale
                lo, hi = 0, m
                while lo < hi:
                    mid = (lo + hi) // 2
                    if ordinati[mid] < vecchio:
                        lo = mid + 1
                    else:
                        hi = mid
                for j in range(lo, m - 1):
                    ordinati[j] = ordinati[j + 1]
                m -= 1
        if m >= minimo and i - primo + 1 >= finestra and i + 1 < n:
            for k in range(qs.shape[0]):
                pos = qs[k] * (m - 1)
                idx = np.int64(pos)
                if pos == idx:
                    out[k, i + 1] = ordinati[idx]
                else:
                    basso = ordinati[idx]
                    alto = ordinati[idx + 1]
                    out[k, i + 1] = basso + (alto - basso) * (pos - idx)
    return out


def percentili_mobili(x: pd.Series) -> dict:
    """
    I cinque livelli P10 … P90 dell'indicatore x in un passaggio: {"P10": serie, …, "P90": serie}, ognuno uguale al
    bit a x.rolling(500, min_periods=250).quantile(q).shift(1) di pandas da 500 barre dopo il primo valore di x, NaN prima
    (±infinito contano come NaN, come in pandas).
    """
    v = x.to_numpy(dtype=np.float64, copy=True)
    v[np.isinf(v)] = np.nan
    qs = np.array([p / 100.0 for p in PERCENTILI], dtype=np.float64)
    out = _percentili_nb(v, PERCENTILI_BARRE, PERCENTILI_MINIMO, qs)
    return {nome: pd.Series(out[k], index=x.index, name=x.name) for k, nome in enumerate(NOMI_PERCENTILI)}


def livello(x: pd.Series, nome: str) -> pd.Series | float:
    """Il livello `nome` dell'indicatore x, barra per barra (ZERO: il numero 0)."""
    if nome == "ZERO":
        return 0.0
    if nome == "MEDIA20":
        passate = x.notna().cummax().shift(MEDIA_BARRE - 1, fill_value=False)      # 20 barre dal primo valore
        return x.rolling(MEDIA_BARRE, min_periods=MEDIA_MINIMO).mean().where(passate)
    if nome in NOMI_PERCENTILI:
        return percentili_mobili(x)[nome]
    raise ValueError(f"livello sconosciuto: {nome!r}")


def attraversa(x: pd.Series, liv, verso: str) -> pd.Series:
    """Evento: x attraversa il livello verso l'alto (SU) o verso il basso (GIU). Solo la prima barra."""
    lv = liv if isinstance(liv, pd.Series) else pd.Series(liv, index=x.index)
    if verso == "SU":
        m = (x > lv) & (x.shift(1) <= lv.shift(1))
    elif verso == "GIU":
        m = (x < lv) & (x.shift(1) >= lv.shift(1))
    else:
        raise ValueError(f"verso sconosciuto: {verso!r}")
    return _evento(m)


def evento(ricetta: tuple, nome_livello: str, verso: str, df: pd.DataFrame) -> pd.Series:
    """La serie booleana dell'attraversamento, con la cache dell'indicatore e del livello."""
    v = _voce(ricetta, df)
    if nome_livello not in v:
        if nome_livello in NOMI_PERCENTILI:              # i cinque percentili insieme, in un passaggio
            v.update(percentili_mobili(v["x"]))
        else:
            v[nome_livello] = livello(v["x"], nome_livello)
    return attraversa(v["x"], v[nome_livello], verso)


class TriggerGenerato:
    """
    Un trigger generato: chiamabile come le funzioni di entry_long.py (df -> Series booleana).

    nome      es. «G0003_P25_SU» (long) o «G0003_SHORT_P25_SU» (short)
    ricetta   l'albero della ricetta (engine.generatore.ricette)
    livello   ZERO, MEDIA20, P10, P25, P50, P75, P90
    verso     SU o GIU
    lato      1 = long, -1 = short
    famiglia  la famiglia dichiarata (ricette.famiglia)
    """

    def __init__(self, nome: str, ricetta: tuple, livello: str, verso: str, lato: int, famiglia: str):
        if livello not in LIVELLI or verso not in VERSI or lato not in (1, -1):
            raise ValueError(f"trigger {nome}: livello {livello!r}, verso {verso!r}, lato {lato!r} non validi")
        self.nome, self.ricetta, self.livello, self.verso, self.lato, self.famiglia = (
            nome, ricetta, livello, verso, lato, famiglia)
        self.__name__ = nome
        self.__doc__ = (f"{R.testo(ricetta)}: attraversa {livello} verso {'l alto' if verso == 'SU' else 'il basso'}"
                        f" -> {'long' if lato == 1 else 'short'}")

    def __call__(self, df: pd.DataFrame) -> pd.Series:
        return evento(self.ricetta, self.livello, self.verso, df)

    def __repr__(self) -> str:
        return f"TriggerGenerato({self.nome}: {self.__doc__})"

    def __reduce__(self):
        return (TriggerGenerato, (self.nome, self.ricetta, self.livello, self.verso, self.lato, self.famiglia))


def nome_trigger(id_ricetta: str, livello: str, verso: str, lato: int) -> str:
    return f"{id_ricetta}_{livello}_{verso}" if lato == 1 else f"{id_ricetta}_SHORT_{livello}_{verso}"


def livelli_ricetta(con_segno: bool) -> tuple[str, ...]:
    """I livelli di una ricetta: lo zero solo se l'indicatore ha segno."""
    return LIVELLI if con_segno else LIVELLI[1:]


def ha_segno(x: pd.Series) -> bool:
    """L'indicatore va da negativo a positivo (sul dataset sintetico)."""
    v = x.to_numpy(dtype=float)
    v = v[np.isfinite(v)]
    return bool(len(v) and v.min() < 0 < v.max())
