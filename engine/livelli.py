"""
Livelli di riferimento ricavati da finestre temporali.

Serve alle entry che combinano TEMPO e PREZZO: il tempo definisce una
finestra, la finestra produce un livello, il prezzo decide quando lo rompe.

Due funzioni pubbliche:

    range_finestra(df, inizio, fine=None, quarantena=None)
    giorno_fx(df)

Il principio: niente futuro
---------------------------
Il valore alla barra `i` viene sempre da una finestra CHIUSA prima di `i`.
Finche' la finestra e' in corso, il livello resta quello precedente. E'
verificato per forza bruta nei test: sostituendo con spazzatura tutti i dati
dopo una barra, il valore in quella barra non cambia.

Confini e valori usano la quarantena in modo DIVERSO
----------------------------------------------------
- **I confini** della finestra vengono dal calendario puro, senza quarantena.
  Altrimenti `ROLLOVER` non scatterebbe mai (le sue barre sono sempre in
  quarantena) e la giornata FX non esisterebbe.

- **I valori** — massimo, minimo, prima apertura, ultima chiusura — escludono
  le barre in quarantena. E' il motivo per cui esiste lo strato 1: un massimo
  giornaliero segnato alle 17:15 di New York puo' essere un artefatto
  dell'allargamento dello spread sul bid, e romperlo non significherebbe
  niente.

Conseguenza concreta: la "chiusura della sessione americana" non e' la barra
delle 16:45, che e' in quarantena, ma l'ultima barra pulita, le 16:30 NY.
"""
from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

from engine.quarantena import quarantena as _calcola_quarantena, rollover_attivo
from engine.sessioni import barre_da_apertura

# Cache: queste funzioni vengono chiamate una volta per entry, su df identici.
# La chiave e' l'identita' dell'indice (lunghezza, prima e ultima barra) piu'
# un'impronta dei prezzi (High, Low, Close): se cambi dati, la cache si rinnova
# da sola. L'impronta c'e' dal 10/12/2026 (lavoro C): prima due monete con le
# stesse date, calcolate una dopo l'altra nello stesso processo, si scambiavano
# i livelli (OVERNIGHT_RETURN, E22, E23 della seconda moneta erano della prima).
_CACHE_Q: dict[tuple, pd.DataFrame] = {}
_CACHE_R: dict[tuple, pd.DataFrame] = {}

# Oltre questo distacco fra due barre consecutive il mercato e' in PAUSA
# (weekend, festivo, buco nello storico). Stesso valore del default di
# `soglia_interruzione_min` in engine/quarantena.py.
PAUSA_MINUTI = 60


def _chiave(df: pd.DataFrame) -> tuple:
    idx = pd.DatetimeIndex(df.index)
    prezzi = np.ascontiguousarray(df[["High", "Low", "Close"]].to_numpy(dtype=np.float64))
    return (len(idx), idx[0], idx[-1], hashlib.sha1(prezzi.tobytes()).hexdigest())


def quarantena_cached(df: pd.DataFrame) -> pd.DataFrame:
    """
    La quarantena di questo storico, calcolata una volta sola. Dal 19/10/2026
    la chiave contiene anche la finestra del rollover in uso
    (engine.quarantena.rollover_attivo: spenta sui dati da exchange).
    """
    k = _chiave(df) + (rollover_attivo(),)
    if k not in _CACHE_Q:
        _CACHE_Q[k] = _calcola_quarantena(df, verbose=False)
    return _CACHE_Q[k]


def svuota_cache() -> None:
    """Forza il ricalcolo di quarantena e finestre."""
    _CACHE_Q.clear()
    _CACHE_R.clear()


# --------------------------------------------------------------- giorno FX --
# Dove inizia la giornata (20/10/2026, docs/63 §10.1 punto 3). Sul broker la
# giornata e' quella FX, dal rollover delle 17:00 di New York. Sui symbol da
# exchange crypto (24/7) le 17:00 di New York non hanno un motivo di mercato:
# la giornata parte alle 00:00 UTC, come le candele giornaliere degli
# exchange e una delle liquidazioni del funding. Chi carica i dati da exchange
# la imposta con imposta_giornata(GIORNATA_UTC) (engine/vetrina.carica_storico),
# come imposta_rollover(None). Vale per giorno_fx, range_finestra("ROLLOVER"),
# primo_del_giorno e per i periodi H4, D, W, M di indicatori.id_periodo (ATR
# del money management, gap_trend, F36, F38, F39, E31, E23).
GIORNATA_FX = "fx"       # 17:00 New York (broker)
GIORNATA_UTC = "utc"     # 00:00 UTC (symbol da exchange)
_GIORNATA_ATTIVA = GIORNATA_FX


def imposta_giornata(tipo: str = GIORNATA_FX) -> None:
    """L'inizio della giornata per i calcoli che seguono: GIORNATA_FX o GIORNATA_UTC."""
    global _GIORNATA_ATTIVA
    if tipo not in (GIORNATA_FX, GIORNATA_UTC):
        raise ValueError(f"giornata {tipo!r} sconosciuta: usa {GIORNATA_FX!r} o {GIORNATA_UTC!r}")
    _GIORNATA_ATTIVA = tipo


def giornata_attiva() -> str:
    """L'inizio della giornata in uso: GIORNATA_FX (17:00 New York) o GIORNATA_UTC (00:00 UTC)."""
    return _GIORNATA_ATTIVA


# (14/12/2026, docs/95 §3, lavoro K3) Dove comincia una giornata, in parole: la cella 1 lo dice accanto alle date.
NOMI_GIORNATA = {GIORNATA_UTC: "mezzanotte UTC", GIORNATA_FX: "17:00 di New York"}


def _inizio_giornata(t, giornata: str, verso: str) -> pd.Timestamp:
    """
    L'inizio di giornata più vicino a `t` nel `verso` dato ("su": il primo da t in poi; "giu": l'ultimo fino a t), in
    UTC. Giornata UTC: le mezzanotti UTC. Giornata FX: le 17:00 di New York, con l'ora legale americana (in UTC le 22:00
    d'inverno e le 21:00 d'estate), con lo stesso trucco di _data_fx: +7 ore all'ora di New York e le 17:00 diventano
    la mezzanotte.
    """
    if giornata not in NOMI_GIORNATA:
        raise ValueError(f"giornata {giornata!r} sconosciuta: usa {GIORNATA_FX!r} o {GIORNATA_UTC!r}")
    t = pd.Timestamp(t)
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    if giornata == GIORNATA_UTC:
        return t.ceil("D") if verso == "su" else t.floor("D")
    spostato = t.tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=7)
    giorno = spostato.ceil("D") if verso == "su" else spostato.floor("D")
    # le 17:00 di New York esistono sempre e una volta sola: l'ora legale cambia alle 2 di notte
    return (giorno - pd.Timedelta(hours=7)).tz_localize("America/New_York").tz_convert("UTC")


def prima_giornata(t, giornata: str = GIORNATA_UTC) -> pd.Timestamp:
    """Il primo inizio di giornata da `t` in poi (t compreso), in UTC: crypto la mezzanotte UTC, FX le 17:00 NY."""
    return _inizio_giornata(t, giornata, "su")


def ultima_giornata(t, giornata: str = GIORNATA_UTC) -> pd.Timestamp:
    """L'ultimo inizio di giornata fino a `t` (t compreso), in UTC: la fine dell'ultima giornata chiusa a `t`."""
    return _inizio_giornata(t, giornata, "giu")


def _data_fx(idx: pd.DatetimeIndex) -> np.ndarray:
    """
    La "data FX" di ogni barra: il giorno di contrattazione che inizia al
    rollover delle 17:00 di New York (con GIORNATA_UTC: la data UTC).

    Il trucco e' sommare 7 ore all'ora di New York, cosi' le 17:00 diventano
    la mezzanotte del giorno dopo e la data cambia esattamente al rollover.
    """
    if _GIORNATA_ATTIVA == GIORNATA_UTC:
        return idx.tz_convert("UTC").date
    return (idx.tz_convert("America/New_York") + pd.Timedelta(hours=7)).date


def _aperture_giorno_fx(df: pd.DataFrame) -> np.ndarray:
    """
    Indici delle barre che aprono una giornata FX: la prima barra di ogni
    data FX presente nello storico.

    NON si usa `barre_da_apertura(df, "ROLLOVER")` per i confini della
    giornata. Quella funzione scarta i giorni non feriali locali, e la
    riapertura settimanale cade la DOMENICA alle 17:00 di New York: verrebbe
    saltata, e il venerdi' si fonderebbe col lunedi' in un'unica giornata
    lunga tre giorni. Misurato sullo storico EURUSD: 1.396 giornate invece
    di 1.770.

    Il criterio per data FX regge anche festivi, buchi e riaperture tardive:
    quale che sia la prima barra di quella giornata, e' quella.
    """
    date = _data_fx(pd.DatetimeIndex(df.index))
    cambio = np.empty(len(date), dtype=bool)
    cambio[0] = True
    cambio[1:] = date[1:] != date[:-1]
    return np.flatnonzero(cambio)


def giorno_fx(df: pd.DataFrame) -> pd.Series:
    """
    Numero progressivo della giornata FX di ogni barra.

    La giornata FX va da un rollover al successivo (17:00 New York), non da
    mezzanotte a mezzanotte: e' il giorno di contrattazione vero del forex.
    Sui symbol da exchange (GIORNATA_UTC, 20/10/2026) va da 00:00 a 00:00 UTC.

    Serve a imporre "un solo trigger al giorno": senza, una giornata che
    oscilla attorno a un livello produce molti segnali e l'indipendenza
    statistica delle osservazioni salta.
    """
    inizio = np.zeros(len(df), dtype=np.int64)
    inizio[_aperture_giorno_fx(df)] = 1
    return pd.Series(inizio.cumsum() - 1, index=df.index)


# ------------------------------------------------------------ range finestra --
def range_finestra(
    df: pd.DataFrame,
    inizio: str,
    fine: str | None = None,
    quarantena=None,
) -> pd.DataFrame:
    """
    Massimo, minimo, prima apertura e ultima chiusura dell'ULTIMA FINESTRA
    CONCLUSA, riportati su ogni barra.

    Parametri
    ---------
    inizio : nome di sessione del catalogo (`engine.sessioni.SESSIONI`). La
        finestra parte dalla sua barra di apertura.
    fine : nome di sessione dove la finestra si chiude, ESCLUSA la sua barra.
        Se prima della fine arriva una pausa di mercato (weekend, festivo,
        buco di piu' di PAUSA_MINUTI), la finestra si chiude li'.
        `None` significa "fino alla prossima occorrenza di `inizio`", cioe'
        una finestra che copre l'intero ciclo (qui la pausa NON chiude).
    quarantena : il DataFrame di `quarantena()`, una Series, o None per
        calcolarla da sola (con cache).

    Esempi
    ------
        range_finestra(df, "TOKYO", "LONDRA")   il range asiatico
        range_finestra(df, "ROLLOVER")          la giornata FX intera
        range_finestra(df, "NEW_YORK")          la sessione americana

    Restituisce
    -----------
    DataFrame con lo stesso indice e cinque colonne:

        massimo        il massimo degli High della finestra
        minimo         il minimo dei Low
        primo_open     l'Open della prima barra utile
        ultimo_close   il Close dell'ultima barra utile
        pronto         False finche' non esiste una finestra conclusa

    Una finestra senza nessuna barra utile (tutte in quarantena, o un buco
    nello storico) produce NaN: non si inventa un livello che non c'e'.
    """
    idx = pd.DatetimeIndex(df.index)
    chiave = (_chiave(df), inizio, fine, id(quarantena), _GIORNATA_ATTIVA)
    if chiave in _CACHE_R:
        return _CACHE_R[chiave]

    n = len(idx)
    posizioni = np.arange(n)

    # --- confini: dal calendario PURO, senza quarantena ------------------
    # ROLLOVER e' un caso a se': i suoi confini sono le giornate FX, non gli
    # eventi di sessione, perche' la riapertura settimanale cade di domenica.
    if inizio == "ROLLOVER":
        i_start = _aperture_giorno_fx(df)
    else:
        i_start = np.flatnonzero(barre_da_apertura(df, inizio).values)
    if len(i_start) < 2:
        raise ValueError(
            f"Servono almeno due aperture di '{inizio}' per avere una "
            f"finestra conclusa; trovate {len(i_start)}."
        )

    ultimo_start = np.searchsorted(i_start, posizioni, side="right") - 1

    if fine is None:
        dentro = ultimo_start >= 0
        # la finestra k si chiude quando parte la k+1
        chiusure = i_start[1:]
        n_finestre = len(i_start) - 1
    else:
        i_fine = np.flatnonzero(barre_da_apertura(df, fine).values)
        if len(i_fine) == 0:
            raise ValueError(f"Nessuna apertura di '{fine}' trovata.")

        # Una finestra si chiude alla sua FINE oppure alla prima PAUSA di
        # mercato, se viene prima.
        #
        # FIX (24/9/2026, pomeriggio): senza la pausa, una finestra la cui
        # fine cade a mercato chiuso restava aperta fino alla fine successiva.
        # Caso reale: NEW_YORK->ROLLOVER del venerdi', che non trova il
        # rollover delle 17:00 (il mercato e' gia' chiuso) e si allungava fino
        # al rollover di LUNEDI'. Il lunedi' F21 usava cosi' la chiusura di
        # giovedi' (345 lunedi' su 346 su EURUSD).
        #
        # La pausa e' la prima barra dopo un buco di piu' di PAUSA_MINUTI:
        # si riconosce su quella barra stessa, quindi nessun lookahead.
        #
        # Assorbe anche il FIX della mattina (stesso giorno): una finestra
        # che non ha ancora ne' fine ne' pausa e' APERTA e le sue barre non
        # appartengono a nessuna finestra. Prima finivano nella finestra
        # precedente, gia' chiusa (lookahead trovato da
        # engine/collaudo_catalogo.py su E22 e F21).
        salto = pd.Series(idx).diff().dt.total_seconds().to_numpy()
        i_pausa = np.flatnonzero(salto > PAUSA_MINUTI * 60)
        mai = n + 1                       # "nessuna chiusura nello storico"

        def _prossima(eventi: np.ndarray) -> np.ndarray:
            """Per ogni apertura, il primo evento DOPO di essa (o `mai`)."""
            if len(eventi) == 0:
                return np.full(len(i_start), mai)
            j = np.searchsorted(eventi, i_start, side="right")
            return np.where(j < len(eventi), eventi[np.clip(j, 0, len(eventi) - 1)], mai)

        chiusura = np.minimum(_prossima(i_fine), _prossima(i_pausa))
        valide = chiusura < mai
        i_start = i_start[valide]
        chiusure = chiusura[valide]
        ultimo_start = np.searchsorted(i_start, posizioni, side="right") - 1
        k = np.clip(ultimo_start, 0, None)
        # dentro la finestra k: dalla sua apertura fino alla barra prima
        # della sua chiusura (esclusa)
        dentro = (ultimo_start >= 0) & (
            posizioni < (chiusure[k] if len(chiusure) else 0)
        )
        n_finestre = len(chiusure)

    if n_finestre == 0:
        raise ValueError("Nessuna finestra conclusa nello storico.")

    gruppo = np.where(dentro, ultimo_start, -1)

    # --- valori: le barre in quarantena NON contribuiscono ---------------
    if quarantena is None:
        q = quarantena_cached(df)["totale"].values
    elif isinstance(quarantena, pd.DataFrame):
        q = quarantena["totale"].reindex(idx).fillna(False).values.astype(bool)
    else:
        q = pd.Series(quarantena).reindex(idx).fillna(False).values.astype(bool)

    utile = (gruppo >= 0) & ~q
    g = gruppo[utile]

    agg = pd.DataFrame(
        {
            "g": g,
            "High": df["High"].values[utile],
            "Low": df["Low"].values[utile],
            "Open": df["Open"].values[utile],
            "Close": df["Close"].values[utile],
        }
    ).groupby("g")

    vuoto = np.full(n_finestre, np.nan)
    v_max, v_min = vuoto.copy(), vuoto.copy()
    v_open, v_close = vuoto.copy(), vuoto.copy()

    presenti = agg["High"].max()
    dentro_range = presenti.index[presenti.index < n_finestre]
    v_max[dentro_range] = presenti.loc[dentro_range].values
    v_min[dentro_range] = agg["Low"].min().loc[dentro_range].values
    v_open[dentro_range] = agg["Open"].first().loc[dentro_range].values
    v_close[dentro_range] = agg["Close"].last().loc[dentro_range].values

    # --- propagazione: alla barra i vale l'ultima finestra CHIUSA --------
    k = np.searchsorted(chiusure, posizioni, side="right") - 1
    pronto = k >= 0
    k_safe = np.clip(k, 0, n_finestre - 1)

    out = pd.DataFrame(
        {
            "massimo": np.where(pronto, v_max[k_safe], np.nan),
            "minimo": np.where(pronto, v_min[k_safe], np.nan),
            "primo_open": np.where(pronto, v_open[k_safe], np.nan),
            "ultimo_close": np.where(pronto, v_close[k_safe], np.nan),
            "pronto": pronto,
        },
        index=idx,
    )

    _CACHE_R[chiave] = out
    return out


# ------------------------------------------------------------- utilita' ----
def al_ultima_apertura(df: pd.DataFrame, sessione: str, serie: pd.Series) -> pd.Series:
    """
    Il valore di `serie` letto sull'ULTIMA barra di apertura della sessione,
    e portato avanti fino all'apertura successiva.

    Serve a "fotografare" una grandezza al momento dell'apertura e tenerla
    ferma per tutto il ciclo. Senza questo, una grandezza che si aggiorna da
    sola cambia significato a meta' giornata: la variazione notturna
    calcolata alle 03:00 di New York userebbe la chiusura americana
    sbagliata e diventerebbe il rendimento intraday del giorno prima, con
    il segno rovesciato. Nessun errore, numero senza senso.

    Non c'e' lookahead: si legge solo su barre gia' passate.
    """
    aperture = barre_da_apertura(df, sessione).values  # confini: niente quarantena
    fotografia = pd.Series(np.nan, index=df.index)
    fotografia[aperture] = pd.Series(serie).reindex(df.index).values[aperture]
    return fotografia.ffill()


def primo_del_giorno(mask: pd.Series, df: pd.DataFrame) -> pd.Series:
    """
    Tiene solo la PRIMA barra vera di ogni giornata FX.

    Trasforma una condizione che puo' ripetersi in un evento a singola
    occorrenza giornaliera.
    """
    mask = mask.fillna(False).astype(bool)
    giorno = giorno_fx(df)
    progressivo = mask.groupby(giorno).cumsum()
    return mask & (progressivo == 1) & (giorno >= 0)
