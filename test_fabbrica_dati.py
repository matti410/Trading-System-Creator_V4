"""
Suite di collaudo di dati e config della fabbrica (docs/82 P1, P2 e §6, lavoro L3a).

Si lancia da terminale, dalla cartella del progetto:

    python test_fabbrica_dati.py

Solo dati sintetici (engine/fabbrica/sintetici.py), scritti in una cartella temporanea: non servono i file in dati/,
MetaTrader 5 o internet. Stampa una riga per collaudo e alla fine «RISULTATO: n/n test superati».
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import sys
import tempfile
import time
import warnings

import numpy as np
import pandas as pd

from engine.fabbrica import sintetici
from engine.fabbrica.blocchi import trigger_generati
from engine.fabbrica.config import (CAMPI, budget_massimo, cartella_asset, confini_standard, config_standard,
                                    controlla_budget, controlla_config, impronta_config, leggi_config, salva_config,
                                    tetto_budget)
from engine.fabbrica.dati import Confini, PermessoCassaforte, Pezzi, carica_pezzi, impronta_pezzo
from engine.vetrina import carica_storico, costi_storico

warnings.simplefilter("ignore")

PERP, SPOT = "BINANCE_PERP_BTCUSDT", "BYBIT_SPOT_ETHUSDT"
STANDARD = {"inizio": "2020-01-02 00:00", "ricerca_ore": 30624, "selezione_ore": 17177.75, "cassaforte_ore": 11779.5}
PICCOLI = {"inizio": "2024-01-01 00:00", "ricerca_ore": 300.25, "selezione_ore": 200.5, "cassaforte_ore": 90.75}
T = pd.Timestamp


N_GENERATI = len(trigger_generati())         # docs/82 §13: i trigger generati nella config standard

def _uno(symbol, timeframe, confini, cartella):
    """I pezzi di una moneta sola (docs/82 §14: carica_pezzi vuole la lista)."""
    return carica_pezzi([symbol], timeframe, confini, cartella)[symbol]


def _utc(testo: str) -> pd.Timestamp:
    return pd.Timestamp(testo, tz="UTC")


def _dataframe_dentro(oggetto, visti=None):
    """Tutti i DataFrame raggiungibili dagli attributi di un oggetto (per cercare barre della cassaforte)."""
    visti = set() if visti is None else visti
    if id(oggetto) in visti:
        return []
    visti.add(id(oggetto))
    if isinstance(oggetto, pd.DataFrame):
        return [oggetto]
    figli = []
    if isinstance(oggetto, dict):
        figli = list(oggetto.values())
    elif isinstance(oggetto, (list, tuple)):
        figli = list(oggetto)
    elif hasattr(oggetto, "__dict__") and not isinstance(oggetto, (pd.Series, pd.Index, np.ndarray, type)):
        figli = list(vars(oggetto).values())
    out = []
    for f in figli:
        out.extend(_dataframe_dentro(f, visti))
    return out



def uguali_al_bit(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    """Due DataFrame uguali al bit: stesse colonne nello stesso ordine, stessi tipi, stesso indice (fuso e frequenza
    compresi), ogni colonna decimale con gli stessi 64 bit (NaN e segno dello zero compresi)."""
    if list(a.columns) != list(b.columns) or list(a.dtypes) != list(b.dtypes):
        return False
    ia, ib = pd.DatetimeIndex(a.index), pd.DatetimeIndex(b.index)
    if ia.dtype != ib.dtype or ia.freq != ib.freq or not np.array_equal(ia.asi8, ib.asi8) or a.index.name != b.index.name:
        return False
    for c in a.columns:
        x, y = a[c].to_numpy(), b[c].to_numpy()
        if x.dtype.kind == "f":
            if not np.array_equal(np.ascontiguousarray(x).view(np.uint64), np.ascontiguousarray(y).view(np.uint64)):
                return False
        elif not np.array_equal(x, y):
            return False
    return True


def _indicatori_su_disco(check, errore, base):
    """docs/91 §2, F1: gli indicatori salvati su disco e riletti."""
    from types import SimpleNamespace

    from engine.fabbrica import dati as dati_mod
    from engine.livelli import GIORNATA_FX, imposta_giornata
    from engine.quarantena import imposta_rollover
    print("\nGli indicatori salvati su disco (docs/91 §2, F1)")
    cartella = os.path.join(base, "indicatori")
    prima_env = os.environ.get(dati_mod.VARIABILE_CARTELLA)
    os.environ[dati_mod.VARIABILE_CARTELLA] = cartella
    vero_calcolo, vera_impronta = dati_mod.indicatori_fabbrica, dati_mod.impronta_codice
    calcoli = []

    def contato(grezzo):
        calcoli.append(len(grezzo))
        return vero_calcolo(grezzo)

    dati_mod.indicatori_fabbrica = contato
    try:
        cart = os.path.join(base, "f1")
        d = sintetici.mercato(2400, seme=8, minuti=15, inizio="2024-01-01", prezzo=30_000)
        sintetici.scrivi_storico(cart, PERP, "M15", d)
        sintetici.scrivi_funding(cart, PERP, d)
        conf = Confini.da_config(PICCOLI)
        p = _uno(PERP, "M15", conf, cart)
        dati_mod.imposta_mercato_crypto()
        cas = p.apri_cassaforte(PermessoCassaforte(PERP, "M15", conf.tratto_cassaforte))["df"]
        grezzi = {"ricerca": p.ricerca, "ricerca+selezione": pd.concat([p.ricerca, p.selezione]),
                  "tutto": pd.concat([p.ricerca, p.selezione, cas])}
        attesi = {t: vero_calcolo(g) for t, g in grezzi.items()}
        primi = {t: dati_mod.indicatori_pezzo(p, t, cassaforte=cas if t == "tutto" else None) for t in grezzi}
        n_primi = len(calcoli)
        riletti = {t: dati_mod.indicatori_pezzo(p, t, cassaforte=cas if t == "tutto" else None) for t in grezzi}
        file_attesi = sorted(f"{PERP}_M15_{n}.pkl" for n in ("ricerca", "ricerca_selezione", "tutto"))
        check("54. F1: la prima volta si calcola e si scrive (un file per tipo), la seconda si rilegge senza calcolare; "
              "il DataFrame riletto è uguale al bit a indicatori_fabbrica (colonne, tipi, ordine, indice in UTC) per "
              "ricerca, ricerca + selezione e tutto",
              n_primi == 3 and len(calcoli) == 3 and sorted(os.listdir(cartella)) == file_attesi
              and all(uguali_al_bit(primi[t], attesi[t]) and uguali_al_bit(riletti[t], attesi[t]) for t in grezzi),
              f"{len(attesi['ricerca'].columns)} colonne, {len(attesi['tutto'])} barre in «tutto»")

        def con(df_ricerca):
            return SimpleNamespace(symbol=PERP, timeframe="M15", ricerca=df_ricerca, selezione=p.selezione)

        def ricalcola(df_ricerca) -> bool:
            n = len(calcoli)
            out = dati_mod.indicatori_pezzo(con(df_ricerca), "ricerca")
            dopo = dati_mod.indicatori_pezzo(con(df_ricerca), "ricerca")      # ora si rilegge
            return len(calcoli) == n + 1 and uguali_al_bit(out, vero_calcolo(df_ricerca)) and uguali_al_bit(dopo, out)

        prezzo = p.ricerca.copy()
        prezzo.iloc[700, prezzo.columns.get_loc("Close")] += 0.5
        comprato = p.ricerca.copy()
        comprato.iloc[900, comprato.columns.get_loc("TakerBuyVolume")] += 1.0
        data = p.ricerca.drop(p.ricerca.index[1000])
        casi = [ricalcola(prezzo), ricalcola(comprato), ricalcola(data), ricalcola(p.ricerca)]
        check("55. una barra cambiata (un prezzo, un volume comprato, una data che manca): si ricalcola, il file si "
              "sovrascrive e il giro dopo si rilegge; tornando ai dati di prima si ricalcola di nuovo", all(casi), str(casi))

        dati_mod.impronta_codice = lambda: vera_impronta() + "-codice cambiato"
        try:
            n = len(calcoli)
            cambiato = dati_mod.indicatori_pezzo(p, "ricerca")
            n_cambiato = len(calcoli) - n
        finally:
            dati_mod.impronta_codice = vera_impronta
        n = len(calcoli)
        dati_mod.indicatori_pezzo(p, "ricerca")
        check("56. il codice cambiato (impronta del codice diversa): si ricalcola; tornato il codice di prima, si "
              "ricalcola ancora (il file era dell'altro codice)", n_cambiato == 1 and len(calcoli) == n + 1
              and uguali_al_bit(cambiato, attesi["ricerca"]))

        imposta_giornata(GIORNATA_FX)
        try:
            impronta_fx = dati_mod.impronta_codice()
            n = len(calcoli)
            fx = dati_mod.indicatori_pezzo(p, "ricerca")
            n_fx = len(calcoli) - n
            atteso_fx = vero_calcolo(p.ricerca)
        finally:
            dati_mod.imposta_mercato_crypto()
        imposta_rollover()                      # il rollover del broker (quello di prima della fabbrica)
        try:
            impronta_rollover = dati_mod.impronta_codice()
            n = len(calcoli)
            dati_mod.indicatori_pezzo(p, "ricerca")
            n_rollover = len(calcoli) - n
        finally:
            dati_mod.imposta_mercato_crypto()
        n = len(calcoli)
        crypto = dati_mod.indicatori_pezzo(p, "ricerca")
        check("57. le impostazioni globali del motore entrano nell'impronta del codice: con la giornata FX o con il "
              "rollover attivo l'impronta cambia e si ricalcola (con quelle impostazioni); tornate quelle crypto, "
              "si ricalcola ancora: un file calcolato con altre impostazioni non si rilegge mai",
              len({impronta_fx, impronta_rollover, dati_mod.impronta_codice()}) == 3 and n_fx == 1 and n_rollover == 1
              and uguali_al_bit(fx, atteso_fx) and len(calcoli) == n + 1 and uguali_al_bit(crypto, attesi["ricerca"]))

        percorso = dati_mod.percorso_indicatori(PERP, "M15", "ricerca")
        rotti = []
        for guasto in ("troncato", "spazzatura", "non un dizionario"):
            with open(percorso, "rb") as f:
                byte = f.read()
            with open(percorso, "wb") as f:
                if guasto == "troncato":
                    f.write(byte[: len(byte) // 2])
                elif guasto == "spazzatura":
                    f.write(b"non sono un pickle")
                else:
                    import pickle
                    pickle.dump([1, 2, 3], f)
            n = len(calcoli)
            out = dati_mod.indicatori_pezzo(p, "ricerca")
            rotti.append(len(calcoli) == n + 1 and uguali_al_bit(out, attesi["ricerca"])
                         and dati_mod.leggi_indicatori(percorso, dati_mod.impronta_indicatori(p, "ricerca")) is not None)
        check("58. file troncato, illeggibile o con dentro altro: si ricalcola senza errore e il file torna buono",
              all(rotti), str(rotti))

        n = len(calcoli)
        prima = sorted(os.listdir(cartella))
        os.remove(dati_mod.percorso_indicatori(PERP, "M15", "tutto"))
        fermo = errore(lambda: dati_mod.indicatori_pezzo(p, "tutto"), PermissionError)
        check("59. «tutto» senza le barre della cassaforte: si ferma prima di ogni lettura, calcolo o scrittura",
              fermo and len(calcoli) == n and sorted(os.listdir(cartella)) == [x for x in prima if "tutto" not in x])

        d2 = d.copy()
        d2[["Open", "High", "Low", "Close"]] *= 1.01
        cart2 = os.path.join(base, "f1_altri")
        sintetici.scrivi_storico(cart2, PERP, "M15", d2)
        sintetici.scrivi_funding(cart2, PERP, d2)
        p2 = _uno(PERP, "M15", conf, cart2)
        cas2 = p2.apri_cassaforte(PermessoCassaforte(PERP, "M15", conf.tratto_cassaforte))["df"]
        for t in grezzi:
            dati_mod.indicatori_pezzo(p2, t, cassaforte=cas2 if t == "tutto" else None)
            dati_mod.indicatori_pezzo(p, t, cassaforte=cas if t == "tutto" else None)
        check("60. due giri con dati diversi: resta un file solo per moneta, timeframe e tipo (sovrascritto), nessun .tmp",
              sorted(os.listdir(cartella)) == file_attesi, str(sorted(os.listdir(cartella))))

        del os.environ[dati_mod.VARIABILE_CARTELLA]
        predefinita = dati_mod.cartella_indicatori()
        os.environ[dati_mod.VARIABILE_CARTELLA] = cartella
        progetto = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(progetto, ".gitignore"), encoding="utf-8") as f:
            ignorati = f.read().split()
        check("61. la cartella: dati_indicatori/ nella cartella del progetto (fuori da Drive), fuori da GitHub "
              "(.gitignore); i collaudi ne usano una loro (TSC_INDICATORI)",
              predefinita == os.path.join(progetto, "dati_indicatori") and "dati_indicatori/" in ignorati
              and dati_mod.cartella_indicatori() == cartella and errore(
                  lambda: dati_mod.percorso_indicatori(PERP, "M15", "cassaforte")))
    finally:
        dati_mod.indicatori_fabbrica, dati_mod.impronta_codice = vero_calcolo, vera_impronta
        dati_mod.imposta_mercato_crypto()
        if prima_env is None:
            os.environ.pop(dati_mod.VARIABILE_CARTELLA, None)
        else:
            os.environ[dati_mod.VARIABILE_CARTELLA] = prima_env


def esegui() -> int:
    ESITI = []
    t0 = time.perf_counter()

    def check(nome, condizione, dettaglio=""):
        ESITI.append(bool(condizione))
        print(f"[{'OK ' if condizione else 'KO '}] {nome}" + (f"  ({dettaglio})" if dettaglio else ""), flush=True)

    def errore(f, tipi=(ValueError, KeyError, FileNotFoundError, PermissionError)) -> bool:
        try:
            f()
        except tipi:
            return True
        return False

    base = tempfile.mkdtemp()
    try:
        # ------------------------------------------------------------------ i confini
        print("I confini come durate (docs/82 P1 e §6)")
        conf = Confini.da_config(STANDARD)
        lim = conf.limiti()
        check("1. la prima finestra: ricerca fino al 01/07/2023, selezione fino al 15/06/2025 17:45, cassaforte fino al "
              "19/10/2026 13:15 (esclusi)", lim["ricerca"] == (_utc("2020-01-02"), _utc("2023-07-01"))
              and lim["selezione"] == (_utc("2023-07-01"), _utc("2025-06-15 17:45"))
              and lim["cassaforte"] == (_utc("2025-06-15 17:45"), _utc("2026-10-19 13:15")))
        check("2. confini sbagliati: errore", errore(lambda: Confini.da_config({**STANDARD, "ricerca_ore": 0}))
              and errore(lambda: Confini.da_config({**STANDARD, "cassaforte_ore": -1}))
              and errore(lambda: Confini.da_config({**STANDARD, "inizio": "ieri"}))
              and errore(lambda: Confini.da_config({k: v for k, v in STANDARD.items() if k != "selezione_ore"}))
              and errore(lambda: Confini.da_config({**STANDARD, "fine": "2026-01-01"})))

        # ------------------------------------------------------------------ i pezzi sulla prima finestra, H1
        print("\nI pezzi della prima finestra, su barre H1 sintetiche dal 01/01/2020")
        cart = os.path.join(base, "h1")
        df_h1 = sintetici.mercato(59_700, seme=3, minuti=60, inizio="2020-01-01", prezzo=30_000)
        sintetici.scrivi_storico(cart, PERP, "H1", df_h1)
        sintetici.scrivi_funding(cart, PERP, df_h1)
        p = _uno(PERP, "H1", conf, cart)
        check("3. ricerca dalle 00:00 del 02/01/2020 alle 23:00 del 30/06/2023; selezione dal 01/07/2023 alle 17:00 del 15/06/2025",
              (p.ricerca.index[0], p.ricerca.index[-1], p.selezione.index[0], p.selezione.index[-1])
              == (_utc("2020-01-02"), _utc("2023-06-30 23:00"), _utc("2023-07-01"), _utc("2025-06-15 17:00")))
        cass = p.apri_cassaforte(PermessoCassaforte(PERP, "H1", conf.tratto_cassaforte))["df"]
        fuori_prima = (df_h1.index < lim["ricerca"][0]).sum()
        fuori_dopo = (df_h1.index >= lim["cassaforte"][1]).sum()
        unione = pd.concat([p.ricerca, p.selezione, cass])
        check("4. i pezzi non si sovrappongono e non lasciano barre fuori fra inizio e fine",
              unione.index.is_monotonic_increasing and not unione.index.duplicated().any()
              and len(unione) + fuori_prima + fuori_dopo == len(df_h1) and cass.index[0] == _utc("2025-06-15 18:00"),
              f"{len(p.ricerca)} + {len(p.selezione)} + {len(cass)} barre, {fuori_prima} prima e {fuori_dopo} dopo")
        check("5. le barre prima dell'inizio e dopo la fine restano fuori", fuori_prima == 24 and fuori_dopo > 0
              and unione.index[-1] < lim["cassaforte"][1])
        frame = _dataframe_dentro(p)
        tocca = [len(f) for f in frame if len(f) and pd.DatetimeIndex(f.index).max() >= lim["cassaforte"][0]]
        check("6. la cassaforte è sigillata: nessuna barra né tasso del funding della cassaforte resta in memoria",
              len(frame) >= 4 and not tocca, f"{len(frame)} tabelle controllate")
        check("7. il funding di ogni pezzo sta dentro il pezzo", all(
              lim[n][0] <= p.funding[n].index.min() and p.funding[n].index.max() < lim[n][1] for n in ("ricerca", "selezione")))
        check("8. senza permesso, o con il permesso di un altro tratto, la cassaforte non si apre",
              errore(lambda: p.apri_cassaforte(None)) and errore(lambda: p.apri_cassaforte("aprimi"))
              and errore(lambda: p.apri_cassaforte(PermessoCassaforte(PERP, "H1", (lim["selezione"][0], lim["selezione"][1]))))
              and errore(lambda: p.apri_cassaforte(PermessoCassaforte(PERP, "M15", conf.tratto_cassaforte))))
        dentro = (df_h1.index >= lim["cassaforte"][0]) & (df_h1.index < lim["cassaforte"][1])
        uguale = (cass.drop(columns="TakerBuyVolume").equals(df_h1[dentro])
                  and np.array_equal(cass["TakerBuyVolume"].to_numpy(), sintetici.volume_comprato(df_h1)[dentro]))
        check("9. con il permesso giusto la cassaforte si rilegge dal disco, uguale al file (con il volume comprato a "
              "mercato, docs/89 §3 passo 1)", uguale)

        # ------------------------------------------------------------------ il veleno, in piccolo
        print("\nLa cassaforte non pesa su ricerca e selezione (il veleno completo è di L4)")
        avvelenato = df_h1.copy()
        dentro = (avvelenato.index >= lim["cassaforte"][0])
        avvelenato.loc[dentro, ["Open", "High", "Low", "Close"]] *= 1000.0
        avvelenato.loc[dentro, "Volume"] = 1e15
        cart_v = os.path.join(base, "h1_veleno")
        sintetici.scrivi_storico(cart_v, PERP, "H1", avvelenato)
        shutil.copy(os.path.join(cart, f"{PERP}_FUNDING.csv"), cart_v)
        p_v = _uno(PERP, "H1", conf, cart_v)
        costi_a = {k: v for k, v in p.costi("ricerca").items() if k != "funding"}
        costi_b = {k: v for k, v in p_v.costi("ricerca").items() if k != "funding"}
        check("10. cassaforte alterata: ricerca, selezione, impronte, funding, costi e controlli identici",
              p_v.ricerca.equals(p.ricerca) and p_v.selezione.equals(p.selezione) and p_v.impronte == p.impronte
              and p_v.funding["ricerca"].equals(p.funding["ricerca"]) and costi_a == costi_b
              and str(p_v.controlli) == str(p.controlli))

        # ------------------------------------------------------------------ le impronte
        print("\nLe impronte dei pezzi")
        copia = p.ricerca.copy()
        una_barra = copia.copy()
        una_barra.iloc[1000, una_barra.columns.get_loc("Close")] += 0.1
        un_istante = copia.copy()
        un_istante.index = un_istante.index.delete(5).insert(5, un_istante.index[5] + pd.Timedelta(minutes=1))
        check("11. impronta uguale sulla copia, diversa se cambia un prezzo o un istante",
              impronta_pezzo(copia) == p.impronte["ricerca"] and impronta_pezzo(una_barra) != p.impronte["ricerca"]
              and impronta_pezzo(un_istante) != p.impronte["ricerca"])
        p.verifica_impronte()
        p.ricerca.iloc[3, 0] = p.ricerca.iloc[3, 0] + 1.0
        check("12. un pezzo cambiato dopo la lettura: verifica_impronte si ferma", errore(p.verifica_impronte))

        # ------------------------------------------------------------------ costi
        print("\nI costi sul pezzo tagliato")
        p = _uno(PERP, "H1", conf, cart)
        atteso = costi_storico(PERP, p.ricerca, funding=p.funding["ricerca"], df_prezzo=p.ricerca)[0]
        costi = p.costi("ricerca")
        check("13. costi del pezzo = vetrina.costi_storico sul pezzo, con il funding del pezzo",
              {k: v for k, v in costi.items() if k != "funding"} == {k: v for k, v in atteso.items() if k != "funding"}
              and costi["funding"] is p.funding["ricerca"] and costi["spread"] == 0.0 and costi["commission"] > 0)
        check("14. la cassaforte non ha costi da qui", errore(lambda: p.costi("cassaforte")))

        # ------------------------------------------------------------------ timeframe, symbol, file
        print("\nTimeframe, symbol e file")
        cart_t = os.path.join(base, "tf")
        bar = {}
        for tf, minuti, n in (("M1", 1, 1700), ("M15", 15, 2400), ("D1", 1440, 40)):
            d = sintetici.mercato(n, seme=4, minuti=minuti, inizio="2024-01-01", prezzo=2_000)
            sintetici.scrivi_storico(cart_t, SPOT, tf, d)
            bar[tf] = d
        piccoli_m1 = Confini.da_config({"inizio": "2024-01-01 00:00", "ricerca_ore": 15, "selezione_ore": 8, "cassaforte_ore": 5})
        piccoli_d1 = Confini.da_config({"inizio": "2024-01-01 00:00", "ricerca_ore": 480, "selezione_ore": 240, "cassaforte_ore": 192})
        m1, d1 = _uno(SPOT, "M1", piccoli_m1, cart_t), _uno(SPOT, "D1", piccoli_d1, cart_t)
        check("15. M1 e D1 si leggono (vetrina.carica_storico li rifiuta: accetta solo da M5 a H4)",
              len(m1.ricerca) == 900 and len(d1.ricerca) == 20 and len(d1.selezione) == 10
              and errore(lambda: carica_storico(SPOT, cart_t, "M1")) and errore(lambda: carica_storico(SPOT, cart_t, "D1")))
        check("16. spot: nessun funding", m1.funding == {"ricerca": None, "selezione": None} and "funding" not in m1.costi("ricerca"))
        sintetici.scrivi_storico(cart_t, SPOT, "H1", bar["M15"])
        check("17. un file con barre di un altro timeframe: errore", errore(lambda: _uno(SPOT, "H1", piccoli_m1, cart_t)))
        check("18. symbol fuori tabella o del broker: errore", errore(lambda: _uno("BINANCE_PERP_DOGEUSDT", "M15", piccoli_m1, cart_t))
              and errore(lambda: _uno("EURUSD", "M15", piccoli_m1, cart_t)))
        check("19. file mancante o timeframe non previsto: errore", errore(lambda: _uno(SPOT, "M30", piccoli_m1, cart_t))
              and errore(lambda: _uno(SPOT, "W1", piccoli_m1, cart_t)))
        oltre = Confini.da_config({"inizio": "2024-01-01 00:00", "ricerca_ore": 15, "selezione_ore": 8, "cassaforte_ore": 50})
        prima = Confini.da_config({"inizio": "2023-12-31 00:00", "ricerca_ore": 15, "selezione_ore": 8, "cassaforte_ore": 5})
        check("20. i dati non coprono la cassaforte, o un pezzo resta senza barre: errore",
              errore(lambda: _uno(SPOT, "M1", oltre, cart_t)) and errore(lambda: _uno(SPOT, "M1", prima, cart_t)))
        giovane = Confini.da_config({"inizio": "2023-12-31 20:00", "ricerca_ore": 19, "selezione_ore": 8, "cassaforte_ore": 5})
        pg = _uno(SPOT, "M1", giovane, cart_t)
        check("20b. docs/82 §14.1: dati che partono dopo l'inizio della ricerca (una moneta più giovane): solo meno barre",
              pg.ricerca.index[0] == _utc("2024-01-01 00:00") and len(pg.ricerca) == 15 * 60)
        pc = _uno(SPOT, "M15", Confini.da_config(PICCOLI), cart_t)
        check("21. confini a quarti d'ora: la barra delle 12:15 cade nel pezzo che inizia alle 12:15",
              pc.ricerca.index[-1] == _utc("2024-01-13 12:00") and pc.selezione.index[0] == _utc("2024-01-13 12:15"))

        # ------------------------------------------------------------------ il funding
        cart_f = os.path.join(base, "funding")
        d = sintetici.mercato(2400, seme=5, minuti=15, inizio="2024-01-01", prezzo=30_000)
        sintetici.scrivi_storico(cart_f, PERP, "M15", d)
        check("22. perpetual senza il file del funding: errore", errore(lambda: _uno(PERP, "M15", Confini.da_config(PICCOLI), cart_f)))
        corto = sintetici.funding_sintetico(d.iloc[:500])
        from engine.exchange import file_funding, salva_funding
        salva_funding(corto, file_funding(PERP, cart_f))
        check("23. un funding che non copre i pezzi: errore", errore(lambda: _uno(PERP, "M15", Confini.da_config(PICCOLI), cart_f)))

        # ------------------------------------------------------------------ la config
        print("\nLa config (docs/82 P2 e §6)")
        cfg = config_standard([PERP], "M15")
        check("28. la config standard ha i campi di §6 e passa i controlli", tuple(cfg) == CAMPI and controlla_config(cfg) is cfg
              and len(cfg["blocchi"]) == 76 + N_GENERATI and cfg["versione"] == 10 and cfg["lati"] == ["long", "short"]
              and cfg["monete"] == [PERP] and "ev_min" in cfg["qualita_1"] and "p_ev_neg_max" not in cfg["qualita_2"]
              and cfg["classifica"] == {"orizzonte": 21, "min_eventi": 200, "catalogo_generato": 1}
              and cfg["portafoglio"] == {"long": [], "short": []} and cfg["durata"] == {"long": 21, "short": 21}
              and cfg["confini"] == STANDARD and cfg["budget"] == {"totale": cfg["budget"]["totale"],
                                                                   "teorie_turno_2": 150, "teorie_passo_2": 150}
              and cfg["blocchi"]["X0"] == {"perc_stop": [90], "target": [None]}
              and [n for n in cfg["blocchi"] if n.startswith("X")] == ["X0"])
        rovesciata = json.loads(json.dumps(cfg, sort_keys=True))
        rovesciata = {k: rovesciata[k] for k in reversed(list(rovesciata))}
        check("29. stesso contenuto con le chiavi in altro ordine: stessa impronta", impronta_config(rovesciata) == impronta_config(cfg))
        diverse = []
        for cambia in (lambda c: c.update(seme=1), lambda c: c["blocchi"]["RSI_RIENTRO"]["soglia"].__setitem__(0, 16),
                       lambda c: c["confini"].update(ricerca_ore=30623), lambda c: c["qualita_1"].update(trade_min=101),
                       lambda c: c["classifica"].update(orizzonte=22), lambda c: c["durata"].update(short=8),
                       lambda c: c["portafoglio"].update(long=["E47"])):
            c2 = copy.deepcopy(cfg)
            cambia(c2)
            diverse.append(impronta_config(c2) != impronta_config(cfg))
        check("30. un valore cambiato (seme, una griglia, un confine, una condizione, l'H teorico, la durata, il portafoglio): "
              "impronta diversa",
              all(diverse))
        spot = config_standard([SPOT], "M15")
        check("31. spot: solo long; short nei lati: errore", spot["lati"] == ["long"]
              and errore(lambda: controlla_config({**spot, "lati": ["long", "short"]})))
        sbagliate = {
            "un campo che manca": {k: v for k, v in cfg.items() if k != "budget"},
            "un campo in più": {**cfg, "commento": "x"},
            "un sottocampo che manca": {**cfg, "qualita_1": {k: v for k, v in cfg["qualita_1"].items() if k != "peso_max"}},
            "versione": {**cfg, "versione": 1},
            "moneta fuori tabella": {**cfg, "monete": ["BINANCE_PERP_DOGEUSDT"]},
            "monete vuote": {**cfg, "monete": []},
            "una moneta scritta come testo": {**cfg, "monete": PERP},
            "una moneta due volte": {**cfg, "monete": [PERP, PERP]},
            "monete di due mercati": {**cfg, "monete": [PERP, "BINANCE_SPOT_ETHUSDT"]},
            "il campo symbol di prima": {**{k: v for k, v in cfg.items() if k != "monete"}, "symbol": PERP},
            "timeframe": {**cfg, "timeframe": "M2"},
            "blocco sconosciuto": {**cfg, "blocchi": {**cfg["blocchi"], "E99": {}}},
            "parametro sconosciuto": {**cfg, "blocchi": {**cfg["blocchi"], "ADX": {"finto_ore": [1]}}},
            "niente uscite": {**cfg, "blocchi": {"E47": {}, "ADX": {}}},
            "lati vuoti": {**cfg, "lati": []},
            "versione 3": {**cfg, "versione": 3},
            "versione 4": {**cfg, "versione": 4},
            "versione 5": {**cfg, "versione": 5},
            "versione 6 (con lo zoom)": {**cfg, "versione": 6, "budget": {**cfg["budget"], "giri_zoom": 3, "prove_per_giro": 90}},
            "lo zoom nel budget": {**cfg, "budget": {**cfg["budget"], "giri_zoom": 3, "prove_per_giro": 90}},
            "la durata scritta nell'uscita": {**cfg, "blocchi": {**cfg["blocchi"], "X0": {"durata_barre": [16], "perc_stop": [90],
                                                                                         "target": [None]}}},
            "la rosa di prima al posto della classifica": {**{k: v for k, v in cfg.items() if k != "classifica"},
                                                          "rosa": {"orizzonti_barre": [4, 16, 32]}},
            "H teorico 0": {**cfg, "classifica": {**cfg["classifica"], "orizzonte": 0}},
            "H teorico non intero": {**cfg, "classifica": {**cfg["classifica"], "orizzonte": 2.5}},
            "catalogo generato 2": {**cfg, "classifica": {**cfg["classifica"], "catalogo_generato": 2}},
            "durata 0": {**cfg, "durata": {**cfg["durata"], "long": 0}},
            "durata non intera": {**cfg, "durata": {**cfg["durata"], "short": "21"}},
            "portafoglio con un trigger sconosciuto": {**cfg, "portafoglio": {**cfg["portafoglio"], "long": ["E999"]}},
            "portafoglio con un filtro": {**cfg, "portafoglio": {**cfg["portafoglio"], "long": ["ADX"]}},
            "portafoglio con un doppione": {**cfg, "portafoglio": {**cfg["portafoglio"], "long": ["E47", "E47"]}},
            "portafoglio scritto come testo": {**cfg, "portafoglio": {**cfg["portafoglio"], "long": "E47"}},
            "due valori di un parametro (una teoria è un punto)": {**cfg, "blocchi": {**cfg["blocchi"], "RSI_RIENTRO":
                                                                  {**cfg["blocchi"]["RSI_RIENTRO"], "soglia": [15, 20]}}},
            "filtri oltre 2": {**cfg, "modelli": [{"trigger": 1, "filtri": [0, 3], "uscite": 1}]},
            "processi 0": {**cfg, "processi": 0},
            "budget negativo": {**cfg, "budget": {**cfg["budget"], "totale": -1}},
            "peso oltre 1": {**cfg, "qualita_1": {**cfg["qualita_1"], "peso_max": 1.5}},
            "confini": {**cfg, "confini": {**STANDARD, "ricerca_ore": -5}},
            "E47 su H1": {**cfg, "timeframe": "H1"},
        }
        passate = [nome for nome, c in sbagliate.items() if not errore(lambda c=c: controlla_config(c))]
        check(f"32. {len(sbagliate)} config sbagliate: tutte ferme", not passate, f"passate: {passate}")
        ammessi = []
        for tf in ("M1", "M5", "M15", "M30", "H1", "H4", "D1"):
            c = config_standard([PERP], tf)
            controlla_config(c)
            ammessi.append((tf, len(c["blocchi"])))
        d1 = config_standard([PERP], "D1")
        check("33. da M1 a D1 la config standard tiene solo i blocchi che scattano sul timeframe",
              dict(ammessi)["M15"] == 76 + N_GENERATI and "F20_SESSION_OVERLAP" not in d1["blocchi"] and "E36" not in d1["blocchi"]
              and "E5" in d1["blocchi"], str(ammessi))
        tetto = {**cfg, "budget": {**cfg["budget"], "totale": tetto_budget(17_310)}}
        check("34. budget (docs/89 §3 passo 6, una prova per teoria): turno 1 di 4.860 teorie, 4.644 T+F, 22 filtri sul "
              "lato più largo fanno 4.860 + 150 × 21 + 150 × 60 + 2 × 150 = 17.310 prove; il tetto è 20.000 (D6); con 820 "
              "teorie e 41 filtri 820 + 150 × 40 + 150 × 60 + 300 = 16.120", budget_massimo(4860, cfg, 4644, 22) == 17_310
              and tetto_budget(17_310) == 20_000 and tetto_budget(40_000) == 40_000
              and controlla_budget(4860, tetto, 4644, 22) == 17_310
              and budget_massimo(820, cfg, 800, 41) == 16_120)
        largo = {**tetto, "budget": {**tetto["budget"], "totale": 17_309}}
        check("35. massimi oltre il totale: si ferma prima di partire", errore(lambda: controlla_budget(4860, largo, 4644, 22)))

        # ------------------------------------------------------------------ il salvataggio
        print("\nIl salvataggio")
        dati = os.path.join(base, "dati_config")
        id1 = salva_config(cfg, dati, data="20261107")
        percorso = os.path.join(cartella_asset(dati, [PERP], "M15"), id1, "config.json")
        with open(percorso, "rb") as f:
            prima_byte = f.read()
        check("36. dati/fabbrica/<SYMBOL>_<TIMEFRAME>/<data>_<impronta>/config.json",
              os.path.exists(percorso) and id1 == "20261107_" + impronta_config(cfg)[:12]
              and os.path.normpath(percorso).split(os.sep)[-4:-2] == ["fabbrica", "BINANCE_PERP_BTCUSDT_M15"])
        id2 = salva_config(rovesciata, dati, data="20261108")
        with open(percorso, "rb") as f:
            dopo_byte = f.read()
        check("37. stessa config un altro giorno: stessa ricerca, nessuna scrittura", id2 == id1 and dopo_byte == prima_byte
              and len(os.listdir(cartella_asset(dati, [PERP], "M15"))) == 1)
        check("38. letta dal file è la stessa config", leggi_config(percorso) == json.loads(json.dumps(cfg)))
        id3 = salva_config({**cfg, "seme": 5}, dati, data="20261107")
        check("39. config diversa: ricerca nuova, in una cartella nuova", id3 != id1 and len(os.listdir(cartella_asset(dati, [PERP], "M15"))) == 2)
        with open(percorso, "w", encoding="utf-8") as f:
            f.write(json.dumps({**cfg, "seme": 9}))
        check("40. una cartella con la stessa impronta ma un config.json cambiato: errore, nessuna sovrascrittura",
              errore(lambda: salva_config(cfg, dati)) and json.load(open(percorso, encoding="utf-8"))["seme"] == 9)
        check("41. una config sbagliata non si salva", errore(lambda: salva_config({**cfg, "lati": []}, dati)))
        p3 = os.path.join(cartella_asset(dati, [PERP], "M15"), id3, "config.json")
        with open(p3, "rb") as f:
            byte_3 = f.read()
        id4 = salva_config({**cfg, "seme": 5, "processi": 1}, dati, data="20261108")
        with open(p3, "rb") as f:
            check("42. processi diversi: stessa impronta, stessa ricerca, config.json intatto (08/11)",
                  impronta_config({**cfg, "processi": 1}) == impronta_config(cfg) and id4 == id3
                  and f.read() == byte_3 and len(os.listdir(cartella_asset(dati, [PERP], "M15"))) == 2)

        # ------------------------------------------------------------------ i confini sui dati (09/11)
        print("\nI confini standard calcolati fino all'ultima mezzanotte UTC chiusa (09/11)")
        giorno = [confini_standard("M15", t) for t in ("2026-10-18 23:45", "2026-10-19 00:00", "2026-10-19 13:00",
                                                      "2026-10-19 23:30")]
        oggi = giorno[0]
        fine_oggi = Confini.da_config(oggi).limiti()["cassaforte"][1]
        check("43. M15: ogni ultima barra che chiude il 19/10/2026 (dalla 23:45 del 18 alla 23:30 del 19) dà gli stessi "
              "confini, con la fine alla mezzanotte del 19/10; la barra delle 23:45 del 19 sposta la fine al 20/10",
              all(g == oggi for g in giorno) and fine_oggi == _utc("2026-10-19 00:00")
              and Confini.da_config(confini_standard("M15", "2026-10-19 23:45")).limiti()["cassaforte"][1]
              == _utc("2026-10-20 00:00"), str(oggi))
        quote = np.array([30624, 17177.75, 11779.5]) / 59581.25
        giusti = []
        for tf, minuti, ultima in (("M1", 1, "2026-11-09 08:41"), ("M15", 15, "2026-11-09 08:30"),
                                   ("H4", 240, "2026-11-09 04:00"), ("D1", 1440, "2026-11-08 00:00")):
            c = confini_standard(tf, ultima)
            lim = Confini.da_config(c).limiti()
            passo = pd.Timedelta(minutes=minuti)
            fine = (_utc(ultima) + passo).floor("D")                 # l'ultima mezzanotte UTC chiusa
            barre = (fine - _utc(STANDARD["inizio"])) / passo
            pezzi = np.array([(lim[p][1] - lim[p][0]) / passo for p in ("ricerca", "selezione", "cassaforte")])
            giusti.append(lim["ricerca"][0] == _utc(STANDARD["inizio"]) and lim["cassaforte"][1] == fine
                          and all((lim[p][0] - _utc(STANDARD["inizio"])) % passo == pd.Timedelta(0) for p in lim)
                          and pezzi.sum() == barre
                          and np.all(np.abs(np.cumsum(pezzi)[:2] - np.cumsum(quote)[:2] * barre) <= 0.5))
        check("44. da M1 a D1: inizio fisso, fine = l'ultima mezzanotte UTC chiusa (su D1 la chiusura dell'ultima "
              "barra), confini all'inizio di una barra, pezzi nelle proporzioni di oggi a meno di mezza barra",
              all(giusti) and Confini.da_config(confini_standard("D1", "2026-11-08 00:00")).limiti()["cassaforte"][1]
              == _utc("2026-11-09 00:00"), str(giusti))
        check("45. un'ultima barra fuori dalla griglia del timeframe, o troppo poche barre: errore",
              errore(lambda: confini_standard("H4", "2026-11-09 05:00"))
              and errore(lambda: confini_standard("D1", "2020-01-03 00:00")))

        # ------------------------------------------------------------------ l'inizio dai dati (14/11, scelta B)
        print("\nL'inizio della ricerca: il 02/01/2020, o la prima mezzanotte UTC con i dati se viene dopo (14/11)")
        ultima = "2026-11-14 13:15"
        prima_btc = confini_standard("M15", ultima)
        stessi = [confini_standard("M15", ultima, p) for p in ("2019-09-08 17:45", "2020-01-01 00:00",
                                                               "2020-01-02 00:00")]
        cfg_a = config_standard([PERP], "M15", confini=prima_btc)
        cfg_b = config_standard([PERP], "M15", confini=stessi[0])
        check("46. BTC, dati dal 02/01/2020 o da prima: confini e impronta della config uguali a prima (senza la prima "
              "barra)", all(x == prima_btc for x in stessi) and prima_btc["inizio"] == "2020-01-02 00:00"
              and impronta_config(cfg_a) == impronta_config(cfg_b), str(prima_btc))
        giusti = []
        for tf, minuti, prima, attesa in (("M5", 5, "2020-01-06 08:15", "2020-01-07 00:00"),
                                          ("M15", 15, "2020-01-06 00:00", "2020-01-06 00:00"),
                                          ("H4", 240, "2021-03-10 20:00", "2021-03-11 00:00"),
                                          ("D1", 1440, "2020-02-01 00:00", "2020-02-01 00:00")):
            ultima_tf = {"M5": "2026-11-14 13:35", "M15": ultima, "H4": "2026-11-14 08:00", "D1": "2026-11-13 00:00"}[tf]
            c = confini_standard(tf, ultima_tf, prima)
            lim = Confini.da_config(c).limiti()
            passo = pd.Timedelta(minutes=minuti)
            fine = (_utc(ultima_tf) + passo).floor("D")
            barre = (fine - _utc(attesa)) / passo
            pezzi = np.array([(lim[p][1] - lim[p][0]) / passo for p in ("ricerca", "selezione", "cassaforte")])
            giusti.append(c["inizio"] == attesa and lim["ricerca"][0] == _utc(attesa) and lim["cassaforte"][1] == fine
                          and pezzi.sum() == barre
                          and np.all(np.abs(np.cumsum(pezzi)[:2] - np.cumsum(quote)[:2] * barre) <= 0.5))
        check("47. dati che partono dopo il 02/01/2020: la ricerca parte dalla prima mezzanotte UTC con i dati (06/01 "
              "08:15 → 07/01; una mezzanotte con i dati resta quella) e i tre pezzi stanno nelle proporzioni di oggi, "
              "calcolate dal nuovo inizio", all(giusti), str(giusti))

        # ------------------------------------------------------------------ il flusso (docs/89 §3 passi 1 e 8, §5)
        print("\nIl flusso: colonne della fabbrica e confini dei filtri (docs/89 §3 passi 1 e 8, §5)")
        from engine.fabbrica.blocchi import FILTRI_FLUSSO, MOTIVO_SENZA_FLUSSO
        from engine.fabbrica.config import blocchi_esclusi, impronta_studio, soglie_flusso
        from engine.fabbrica.dati import COLONNE, COMPRATO, indicatori_fabbrica
        from engine.indicatori import FINESTRE_ML, aggiungi_indicatori, colonne_flusso
        cart_x = os.path.join(base, "flusso")
        d = sintetici.mercato(2400, seme=6, minuti=15, inizio="2024-01-01", prezzo=30_000)
        sintetici.scrivi_storico(cart_x, PERP, "M15", d)
        sintetici.scrivi_funding(cart_x, PERP, d)
        g = _uno(PERP, "M15", Confini.da_config(PICCOLI), cart_x).ricerca
        ind = indicatori_fabbrica(g)
        vecchie = aggiungi_indicatori(g[list(COLONNE)])
        nomi = [f"{c}_{w}" for w in FINESTRE_ML for c in ("sbil", "accordo", "assorb", "pct")]
        attese = colonne_flusso(g[["Close", "Volume", COMPRATO]], FINESTRE_ML)[nomi].loc[ind.index]

        def stessi(a, b):
            return a.shape == b.shape and np.array_equal(a.to_numpy(dtype=float), b.to_numpy(dtype=float), equal_nan=True)
        check("48. indicatori_fabbrica: le colonne di prima identiche ad aggiungi_indicatori, stesse barre; le colonne di "
              "flusso e il volume comprato agganciati per data (aggiungi_indicatori toglie le prime barre)",
              ind.index.equals(vecchie.index) and ind[list(vecchie.columns)].equals(vecchie)
              and stessi(ind[nomi], attese) and stessi(ind[[COMPRATO]], g[[COMPRATO]].loc[ind.index])
              and ind[nomi].notna().any().all(), f"barre {len(ind)} di {len(g)}")
        corto = indicatori_fabbrica(g.iloc[:-150])
        check("49. togliendo le ultime 150 barre le colonne di flusso delle barre rimaste non cambiano (niente sguardo "
              "avanti)", stessi(corto[nomi + [COMPRATO]], ind.loc[corto.index, nomi + [COMPRATO]]))
        sog = soglie_flusso({PERP: ind})
        cfg_f = controlla_config(config_standard([PERP], "M15", confini=PICCOLI, flusso=sog))
        b = cfg_f["blocchi"]
        check("50. confini del flusso: i terzili di sbil_14 e pct_14 e la mediana di assorb_14 del pezzo di ricerca, "
              "scritti nei 10 filtri della config", sog["sbil"] == [float(x) for x in np.nanquantile(ind["sbil_14"], [1 / 3, 2 / 3])]
              and sog["pct"] == [float(x) for x in np.nanquantile(ind["pct_14"], [1 / 3, 2 / 3])]
              and sog["assorb"] == float(np.nanmedian(ind["assorb_14"]))
              and all(n in b for n in FILTRI_FLUSSO) and len(b) == len(cfg["blocchi"]) + len(FILTRI_FLUSSO) == 86 + N_GENERATI
              and b["FLUSSO_SBIL_BASSO"] == {"sotto": [sog["sbil"][0]]}
              and b["FLUSSO_SBIL_MEDIO"] == {"da": [sog["sbil"][0]], "a": [sog["sbil"][1]]}
              and b["FLUSSO_SBIL_ALTO"] == {"da": [sog["sbil"][1]]} and b["FLUSSO_ASSORB_ALTO"] == {"da": [sog["assorb"]]},
              str(sog))
        # la selezione cambia (prezzi e volume comprato dopo la fine della ricerca), i confini no
        fine_ric = Confini.da_config(PICCOLI).limiti()["ricerca"][1]
        d2 = d.copy()
        dopo = d2.index >= fine_ric
        d2.loc[dopo, ["Open", "High", "Low", "Close"]] *= 1.3
        d2[COMPRATO] = sintetici.volume_comprato(d, 0)
        d2.loc[dopo, COMPRATO] = d2.loc[dopo, "Volume"] * 0.9
        cart_y = os.path.join(base, "flusso_2")
        sintetici.scrivi_storico(cart_y, PERP, "M15", d2)
        sintetici.scrivi_funding(cart_y, PERP, d2)
        p2 = _uno(PERP, "M15", Confini.da_config(PICCOLI), cart_y)
        check("51. cambiando la selezione (prezzi e volume comprato) i confini del flusso e la config non cambiano",
              soglie_flusso({PERP: indicatori_fabbrica(p2.ricerca)}) == sog
              and impronta_config(config_standard([PERP], "M15", confini=PICCOLI,
                                                  flusso=soglie_flusso({PERP: indicatori_fabbrica(p2.ricerca)})))
              == impronta_config(cfg_f) and not p2.selezione[COMPRATO].equals(_uno(PERP, "M15", Confini.da_config(PICCOLI),
                                                                                   cart_x).selezione[COMPRATO]))
        bybit = "BYBIT_PERP_BTCUSDT"
        esclusi_b = {e["blocco"]: e["motivo"] for e in blocchi_esclusi("M15", [bybit])}
        check("52. Bybit: nessun filtro di flusso nella config standard, i 10 tolti con il motivo; Binance: nessuno tolto",
              not any(n in config_standard([bybit], "M15")["blocchi"] for n in FILTRI_FLUSSO)
              and all(esclusi_b.get(n) == MOTIVO_SENZA_FLUSSO for n in FILTRI_FLUSSO)
              and not any(e["blocco"] in FILTRI_FLUSSO for e in blocchi_esclusi("M15", [PERP]))
              and errore(lambda: soglie_flusso({bybit: ind.assign(sbil_14=np.nan)})))
        base_s = impronta_studio(cfg_f)
        uguali_s = [impronta_studio({**cfg_f, "portafoglio": {"long": ["E47"], "short": []}}),
                    impronta_studio({**cfg_f, "durata": {"long": 8, "short": 30}}),
                    impronta_studio({**cfg_f, "budget": {**cfg_f["budget"], "totale": 1}}),
                    impronta_studio({**cfg_f, "processi": 1}), impronta_studio({**cfg_f, "seme": 3})]
        diverse_s = [impronta_studio({**cfg_f, "classifica": {**cfg_f["classifica"], "orizzonte": 22}}),
                     impronta_studio({**cfg_f, "blocchi": {**b, "FLUSSO_SBIL_BASSO": {"sotto": [0.0]}}})]
        check("53. l'impronta della classifica non cambia con portafoglio, durata, budget, processi e seme; cambia con l'H "
              "teorico e con un confine", all(x == base_s for x in uguali_s) and all(x != base_s for x in diverse_s))

        _indicatori_su_disco(check, errore, base)
    finally:
        shutil.rmtree(base, ignore_errors=True)

    print("\n" + "=" * 70)
    print(f"Durata: {time.perf_counter() - t0:.0f} s")
    ok, tot = sum(ESITI), len(ESITI)
    print(f"RISULTATO: {ok}/{tot} test superati  (pandas {pd.__version__})")
    return 0 if ok == tot else 1


if __name__ == "__main__":
    sys.exit(esegui())
