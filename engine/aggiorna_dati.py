"""
Aggiornamento dei dati da exchange (25/10/2026, docs/70 §1, §6, §7.1).

A COSA SERVE
------------
Fino al 25/10 i dati si scaricavano a parte con scarica_dati_crypto.py e il
Lab li leggeva dal CSV. Ora, in locale, il Lab puo' aggiornarli a ogni run,
con il timeframe scelto alla schermata 1. Le due funzioni che lo script
aveva dentro (aggiorna, aggiorna_funding) stanno qui, con la stessa logica:
lo script e il Lab usano lo stesso codice.

    aggiorna_storico(symbol, timeframe, cartella)   le candele: se il CSV c'e'
        scarica solo le barre dopo l'ultima; se non c'e', tutto dal 2/1/2020.
        Salva il CSV ogni `salva_ogni` blocchi: un download interrotto riparte
        dall'ultima barra salvata (docs/70 §1.3). (05/12/2026, docs/87 §2) Su
        Binance, se il CSV ha barre senza volume comprato (i CSV di prima, che
        non hanno la colonna), prima riscarica la storia dalla prima di quelle
        barre e ne prende SOLO la colonna: prezzi e volume del file restano al
        bit; le barre con prezzi diversi sull'exchange si contano e basta.
    aggiorna_funding(symbol, cartella, timeframe)   il funding di un perpetual,
        con i controlli confrontati con le barre del timeframe scelto (lo
        script li faceva sempre su M15).
    aggiorna_per_lab(symbol, timeframe, cartella)   quello che fa la schermata 1
        con l'interruttore acceso: candele e, sui perpetual, funding (lo spot
        della stessa coppia, per la basis, non piu' dal 29/10/2026, docs/77).
        Un errore di rete NON
        ferma: si lavora sui dati che ci sono, con un avviso. Si ferma solo
        se il CSV delle candele non c'e' e non si riesce a scaricarlo.

SOLA LETTURA: solo le funzioni pubbliche di ccxt load_markets, fetch_ohlcv,
fetch_funding_rate_history, senza chiavi API (engine/exchange.apri_exchange).
Solo barre CHIUSE (exchange.scarica_storico scarta quella in corso).

Modulo ADDITIVO: le funzioni spostate dallo script danno gli stessi file.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .exchange import (COLONNA_COMPRATO, TIMEFRAME_CCXT, apri_exchange, controlla_funding, controlla_storico,
                       controlla_volume_comprato, file_funding, ha_funding, ha_volume_comprato, leggi_csv,
                       leggi_funding, leggi_volume_comprato, parti_symbol, salva_csv, salva_funding,
                       scarica_funding, scarica_storico)

INIZIO = "2020-01-02"           # come i dati del broker (decisione di Mattia del 19/10/2026)
INIZIO_FUNDING = "2019-12-25"   # una settimana prima delle barre: i primi tassi coprono le prime barre
SALVA_OGNI = 100                # blocchi di fetch_ohlcv fra un salvataggio e l'altro (docs/70 §1.3)
LIMITE = 1000                   # barre per richiesta, come scarica_storico
SECONDI_RICHIESTA = 0.5         # una richiesta da 1.000 barre su Binance: 0,27-0,48 s misurati (docs/87 §2)
OHLCV = ["Open", "High", "Low", "Close", "Volume"]


def passo_timeframe(timeframe: str) -> pd.Timedelta:
    """La durata di una barra del timeframe (M15 -> 15 minuti)."""
    if timeframe not in TIMEFRAME_CCXT:
        raise ValueError(f"Timeframe {timeframe!r} non previsto: usa uno di {list(TIMEFRAME_CCXT)}.")
    return pd.Timedelta(TIMEFRAME_CCXT[timeframe].replace("m", "min"))


def file_storico(symbol: str, timeframe: str, cartella) -> Path:
    return Path(cartella) / f"{symbol}_{timeframe}.csv"


def _exchange(symbol: str, aperti: dict | None):
    """L'oggetto ccxt dell'exchange del symbol, aperto una volta sola (aperti: ccxt_id -> oggetto)."""
    aperti = {} if aperti is None else aperti
    p = parti_symbol(symbol)
    if p["ccxt_id"] not in aperti:
        aperti[p["ccxt_id"]] = apri_exchange(symbol)
    return aperti[p["ccxt_id"]]


def _da_riscaricare(symbol: str, comprato: pd.Series) -> int:
    """Le barre da riscaricare per il volume comprato: dalla prima senza valore alla fine; 0 se nessuna o non Binance."""
    if not ha_volume_comprato(symbol):
        return 0
    senza = np.flatnonzero(comprato.isna().to_numpy())
    return int(len(comprato) - senza[0]) if len(senza) else 0


def minuti_volume_comprato(symbol: str, timeframe: str, cartella, limite: int = LIMITE) -> float:
    """
    (05/12/2026, docs/87 §2) Quanti minuti, circa, durera' il riscaricamento
    del volume comprato al prossimo aggiornamento (0 = niente da riscaricare):
    le barre senza valore, a blocchi di `limite`, SECONDI_RICHIESTA l'uno.
    """
    f = file_storico(symbol, timeframe, cartella)
    if not f.exists() or not ha_volume_comprato(symbol):
        return 0.0
    barre = _da_riscaricare(symbol, leggi_volume_comprato(f))
    return 0.0 if barre == 0 else -(-barre // int(limite)) * SECONDI_RICHIESTA / 60.0


def volume_comprato_csv(f) -> dict:
    """I controlli del volume comprato (exchange.controlla_volume_comprato) di un CSV delle candele."""
    df = leggi_csv(f)
    df[COLONNA_COMPRATO] = leggi_volume_comprato(f)
    return controlla_volume_comprato(df)


def _riscarica_comprato(symbol: str, timeframe: str, df: pd.DataFrame, f: Path, ex, salva_ogni: int, limite: int,
                        verbose: bool, attesa: float) -> tuple[pd.DataFrame, int]:
    """
    Riempie la colonna del volume comprato di `df` riscaricando la storia dalla
    prima barra senza valore all'ultima del file, a tappe, con il CSV salvato
    dopo ogni tappa (un riscaricamento interrotto riparte da dove era). Prende
    SOLO la colonna, e solo dove manca: prezzi e volume del file non si toccano.
    Ritorna (df, ohlcv_diversi): le barre che l'exchange oggi da' con prezzi o
    volume diversi dal file, contate e lasciate come sono.
    """
    passo = passo_timeframe(timeframe)
    tappa = passo * int(limite) * int(salva_ogni)
    da = df.index[len(df) - _da_riscaricare(symbol, df[COLONNA_COMPRATO])]
    fine = df.index[-1] + passo
    diversi = 0
    while da < fine:
        a = da + tappa if tappa < fine - da else fine
        nuovo = scarica_storico(symbol, timeframe, da=da, a=a, ex=ex, limite=limite, verbose=verbose,
                                attesa=attesa)
        comuni = nuovo.index.intersection(df.index)
        if len(comuni):
            # rtol 1e-12: read_csv puo' rileggere un numero con l'ultima cifra binaria diversa; un prezzo cambiato
            # sull'exchange differisce di molto di piu'
            vecchi, nuovi = df.loc[comuni, OHLCV].to_numpy(), nuovo.loc[comuni, OHLCV].to_numpy()
            diversi += int((~np.isclose(vecchi, nuovi, rtol=1e-12, atol=0)).any(axis=1).sum())
            df[COLONNA_COMPRATO] = df[COLONNA_COMPRATO].fillna(nuovo[COLONNA_COMPRATO].reindex(df.index))
            salva_csv(df, f)
        da = a
    return df, diversi


def aggiorna_storico(symbol: str, timeframe: str, cartella, aperti: dict | None = None,
                     salva_ogni: int = SALVA_OGNI, limite: int = LIMITE, verbose: bool = True,
                     attesa: float = 2.0) -> dict:
    """
    Scarica (o completa) {cartella}/{symbol}_{timeframe}.csv e ne restituisce i
    controlli (exchange.controlla_storico), piu':
      nuove        quante barre in piu' rispetto a prima
      vecchia      l'ultima barra che c'era prima (None se il CSV non c'era)
      volume_comprato  i controlli della colonna (exchange.controlla_volume_comprato)
      ohlcv_diversi    le barre con prezzi diversi sull'exchange, viste nel riscaricamento
                       del volume comprato (0 se non c'e' stato)
    Lavora a tappe di `salva_ogni` blocchi di `limite` barre: dopo ogni tappa
    con barre nuove il CSV si salva. Se una tappa fallisce l'errore sale, ma le
    tappe prima sono gia' nel file. Su Binance, prima, il riscaricamento della
    sola colonna del volume comprato, se ci sono barre senza (docs/87 §2).
    """
    ex = _exchange(symbol, aperti)
    f = file_storico(symbol, timeframe, cartella)
    passo = passo_timeframe(timeframe)
    vecchio = leggi_csv(f) if f.exists() else None
    vuoto = vecchio is None or vecchio.empty
    diversi = 0
    if not vuoto:
        vecchio[COLONNA_COMPRATO] = leggi_volume_comprato(f)
        if _da_riscaricare(symbol, vecchio[COLONNA_COMPRATO]):
            vecchio, diversi = _riscarica_comprato(symbol, timeframe, vecchio, f, ex, salva_ogni, limite, verbose,
                                                   attesa)
    # come lo script: si riparte dall'ultima barra (riscaricata e tenuta nella versione nuova)
    da = pd.Timestamp(INIZIO, tz="UTC") if vuoto else vecchio.index[-1]
    tappa = passo * int(limite) * int(salva_ogni)
    df = None if vuoto else vecchio
    adesso = pd.Timestamp(time.time(), unit="s", tz="UTC")
    while da < adesso:
        # (09/11) la tappa si ferma ad adesso: su D1 da + tappa (100.000 giorni) andava oltre il 2262, il limite delle
        # date di pandas, e il download falliva sempre. Da M1 a H4 non cambia niente: scarica_storico si ferma ad adesso.
        a = da + tappa if tappa < adesso - da else adesso
        nuovo = scarica_storico(symbol, timeframe, da=da, a=a, ex=ex, limite=limite, verbose=verbose,
                                attesa=attesa)
        if len(nuovo):
            df = nuovo if df is None else pd.concat([df, nuovo])
            df = df[~df.index.duplicated(keep="last")].sort_index()
            salva_csv(df, f)
        da = a
    if df is None or df.empty:
        raise RuntimeError(f"{symbol} {timeframe}: l'exchange non ha restituito barre.")
    c = controlla_storico(df, timeframe)
    c["nuove"] = len(df) - (0 if vuoto else len(vecchio))
    c["vecchia"] = None if vuoto else vecchio.index[-1]
    c["volume_comprato"] = controlla_volume_comprato(df)
    c["ohlcv_diversi"] = diversi
    return c


def aggiorna_funding(symbol: str, cartella, timeframe: str = "M15", aperti: dict | None = None,
                     verbose: bool = True) -> dict:
    """
    Scarica (o completa) {cartella}/<SYMBOL>_FUNDING.csv di un perpetual e ne
    restituisce i controlli, confrontati con le barre del `timeframe` se ci sono
    (lo script li confrontava sempre con M15, che resta il predefinito).
    """
    ex = _exchange(symbol, aperti)
    f = file_funding(symbol, cartella)
    vecchio = leggi_funding(f) if os.path.exists(f) else None
    da = (INIZIO_FUNDING if vecchio is None or vecchio.empty
          else vecchio.index[-1] + pd.Timedelta(minutes=1))
    nuovo = scarica_funding(symbol, da=da, ex=ex, verbose=verbose)
    tutto = nuovo if vecchio is None else pd.concat([vecchio, nuovo])
    if tutto.empty:
        raise RuntimeError(f"{symbol}: l'exchange non ha restituito tassi del funding.")
    salva_funding(tutto, f)
    funding = leggi_funding(f)
    barre = file_storico(symbol, timeframe, cartella)
    c = controlla_funding(funding, leggi_csv(barre) if barre.exists() else None)
    c["nuovi"] = len(funding) - (0 if vecchio is None else len(vecchio))
    return c


def controlli_nuove(symbol: str, timeframe: str, cartella, vecchia) -> dict:
    """
    I controlli sulle sole barre nuove (docs/70 §6.4): dall'ultima barra che
    c'era prima (compresa, cosi' un buco fra la vecchia e la prima nuova si
    vede) alla fine. Senza barra vecchia: su tutto il file.
    """
    df = leggi_csv(file_storico(symbol, timeframe, cartella))
    pezzo = df if vecchia is None else df.loc[pd.Timestamp(vecchia):]
    return controlla_storico(pezzo, timeframe)


def aggiorna_per_lab(symbol: str, timeframe: str, cartella, aperti: dict | None = None,
                     verbose: bool = True, attesa: float = 2.0) -> dict:
    """
    L'aggiornamento della schermata 1 con l'interruttore acceso (docs/70 §1.3).
    Ritorna un dizionario con una voce per parte, "candele" e "funding" (solo
    perpetual), ciascuna:
        {"esito": "aggiornato" | "non aggiornato", "nome", "nuove", "dal", "al",
         "controlli" (sulle barre nuove), "errore" (il motivo, se non aggiornato)}
    e, sulle candele, "volume_comprato" e "ohlcv_diversi" di aggiorna_storico
    (05/12/2026, docs/87 §2; se l'aggiornamento non riesce, i controlli del
    CSV che c'e', None se non c'e').
    Un errore di rete o dell'exchange non ferma: la parte resta «non
    aggiornato» con il motivo. Si ferma (FileNotFoundError) solo se il CSV
    delle candele non c'e' e non si riesce a scaricarlo.
    """
    aperti = {} if aperti is None else aperti
    Path(cartella).mkdir(parents=True, exist_ok=True)
    out = {}

    def candele(nome):
        f = file_storico(nome, timeframe, cartella)
        c_prima = leggi_csv(f).index[-1] if f.exists() else None
        try:
            c = aggiorna_storico(nome, timeframe, cartella, aperti=aperti, verbose=verbose, attesa=attesa)
        except Exception as e:                      # rete, manutenzione, exchange giu'
            return {"esito": "non aggiornato", "nome": nome, "nuove": 0, "errore": f"{type(e).__name__}: {e}"[:300],
                    "al": c_prima, "c_esiste": f.exists(),
                    "volume_comprato": volume_comprato_csv(f) if f.exists() else None, "ohlcv_diversi": 0}
        return {"esito": "aggiornato", "nome": nome, "nuove": c["nuove"],
                "dal": c["prima"] if c["vecchia"] is None else c["vecchia"], "al": c["ultima"],
                "controlli": controlli_nuove(nome, timeframe, cartella, c["vecchia"]), "c_esiste": True,
                "volume_comprato": c["volume_comprato"], "ohlcv_diversi": c["ohlcv_diversi"]}

    out["candele"] = candele(symbol)
    if not out["candele"]["c_esiste"]:
        raise FileNotFoundError(
            f"Non trovo {file_storico(symbol, timeframe, cartella)} e non sono riuscito a scaricarlo "
            f"({out['candele']['errore']}). Controlla la connessione e riprova.")
    if ha_funding(symbol):
        try:
            c = aggiorna_funding(symbol, cartella, timeframe, aperti=aperti, verbose=verbose)
            out["funding"] = {"esito": "aggiornato", "nome": f"{symbol} funding", "nuove": c["nuovi"],
                              "al": c["ultimo"], "controlli": c}
        except Exception as e:
            f = file_funding(symbol, cartella)
            out["funding"] = {"esito": "non aggiornato", "nome": f"{symbol} funding", "nuove": 0,
                              "errore": f"{type(e).__name__}: {e}"[:300],
                              "al": leggi_funding(f).index[-1] if os.path.exists(f) else None}
    for v in out.values():
        v.pop("c_esiste", None)
    return out
