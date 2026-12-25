"""
Suite di collaudo del profilo di mercato per le crypto (docs/95, lavoro K1).

Si lancia da terminale, dalla cartella del progetto:

    python test_profili.py

Niente rete, niente MetaTrader 5, niente file in dati/: solo tabelle del codice e dati sintetici in una cartella
temporanea. Stampa una riga per collaudo e alla fine «RISULTATO: n/n test superati».

Le impronte di IMPRONTE_DI_PRIMA sono state calcolate con il codice di main 7f07507, prima di K1 (exchange e mercato
nella cella 1, monete_da_testo): con il profilo la stessa cella 1 deve dare la stessa config, la stessa impronta, lo
stesso nome della lista e la stessa cartella delle ricerche (il conto delle prove continua a leggere quelle vecchie).
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import warnings
from types import SimpleNamespace

import numpy as np
import pandas as pd

from engine import exchange, profili
from engine.exchange import (COMMISSIONI, SPREAD_PASSI, aggiungi_funding, aggiungi_spread_barre, aggiungi_spread_passo,
                             aggiungi_tenuta, funding_per_trade, tenuta_funding, tenuta_per_trade)
from engine.fabbrica import sintetici
from engine.fabbrica.config import (cartella_asset, config_standard, confini_standard, impronta_config,
                                    impronta_studio, inizio_dati, nome_lista)
from engine.simboli import LEVA_EXCHANGE, LOTTI_EXCHANGE, SIMBOLI_EXCHANGE, pip_symbol

warnings.simplefilter("ignore")

ESITI: list[bool] = []


def check(nome: str, ok: bool, dettaglio: str = "") -> None:
    ESITI.append(bool(ok))
    print(f"[{'OK ' if ok else 'NO '}] {nome}" + (f"  ({dettaglio})" if dettaglio and not ok else ""))


# I confini del flusso di prova (scritti a mano: la cella 1 li calcola dai dati)
FLUSSO = {"sbil": [-0.08, 0.07], "pct": [0.41, 0.58], "assorb": 0.0013}
# (exchange, mercato, monete scritte nella cella 1, timeframe, ultima barra, prima barra, flusso)
PROVE = (("BINANCE", "PERP", "BTC, ETH, XRP, SOL, ADA", "M15", "2026-12-13 21:45", "2020-01-01 00:00", FLUSSO),
         ("BYBIT", "SPOT", "ETH", "H1", "2026-12-13 21:00", "2020-01-01 00:00", None),
         ("BINANCE", "PERP", "XRP", "M15", "2026-12-13 21:45", "2020-01-06 08:15", FLUSSO))
# Calcolate con il codice di prima di K1 (main 7f07507): impronta della config, della classifica, nome della lista,
# inizio della ricerca, totale del budget.
IMPRONTE_DI_PRIMA = (
    ("ab4655a8d15026f05f80ec2dcf8f4c610df2da2e6b55bd2a36b351d3ceaf277c",
     "6ce3446266d8b3cbb1b5a22d1cfd72b18e1c686c201c4253e18114d183044e2a",
     "BINANCE_PERP_BTCUSDT+ETHUSDT+XRPUSDT+SOLUSDT+ADAUSDT", "2020-01-02 00:00", 20000),
    ("b66a4034cf7202785255a8e5143fea0e01c758f86d93a6d435dbcb79ad2cb034",
     "446cb83b7b371c5d44a0402dd9228e6313d6ed1d4fdb5879bf39d211beaf73d8",
     "BYBIT_SPOT_ETHUSDT", "2020-01-02 00:00", 20000),
    ("0395c3bf040e33e1b275821a3e459b28382a38d475e132507588bac1844992b5",
     "580ac716fd73171ae093d26e37061f46d1c0d73a5113b4861619878c85932178",
     "BINANCE_PERP_XRPUSDT", "2020-01-07 00:00", 20000),
)


def _config_di_prova(monete, tf, ultima, prima, flusso, mercato, inizio=None):
    confini = confini_standard(tf, pd.Timestamp(ultima, tz="UTC"), pd.Timestamp(prima, tz="UTC"), inizio)
    return config_standard(monete, tf, processi=3, confini=confini, orizzonte=21, flusso=flusso,
                           portafoglio={"long": ["E5", "E36"], "short": [] if mercato == "SPOT" else ["E47"]},
                           durata={"long": 16, "short": 8})


def _impronte(config) -> tuple:
    """Con i valori di allora: dal 24/12 `catalogo_generato` vale 2 (incarico 106) e i trade minimi sono 50 e 30 (erano
    100 e 50); dal 25/12 ci sono quattro blocchi in più (docs/108). Nient'altro è cambiato da allora."""
    nuovi = {"E53", "E54", "E55", "F41_ADX_BELOW"}
    assert nuovi <= set(config["blocchi"])
    assert config["classifica"]["catalogo_generato"] == 2
    assert (config["qualita_1"]["trade_min"], config["qualita_2"]["trade_min"]) == (50, 30)
    config = {**config, "classifica": {**config["classifica"], "catalogo_generato": 1},
              "blocchi": {k: v for k, v in config["blocchi"].items() if k not in nuovi},
              "qualita_1": {**config["qualita_1"], "trade_min": 100},
              "qualita_2": {**config["qualita_2"], "trade_min": 50}}
    return (impronta_config(config), impronta_studio(config), nome_lista(config["monete"]),
            config["confini"]["inizio"], config["budget"]["totale"])


def _config_identiche() -> None:
    print("\nConfig, impronta, nome della lista e cartella identici a prima di K1 (la cella 1 con il profilo)")
    for (ex, me, testo, tf, ultima, prima, flusso), attese in zip(PROVE, IMPRONTE_DI_PRIMA):
        profilo = profili.leggi_profilo(f"{ex}_{me}")                 # il menu «profilo» della cella 1
        monete = profili.simboli_da_testo(profilo, testo)             # il campo «simboli»
        oggi = _impronte(_config_di_prova(monete, tf, ultima, prima, flusso, me, "2020-01-02"))   # il campo «inizio»
        check(f"I1. profilo {ex}_{me}, simboli «{testo}», {tf}, inizio 2020-01-02: impronta, classifica, nome, inizio "
              "e budget come prima di K1", oggi == attese, f"{oggi}")
        check(f"I2. {ex}_{me} «{testo}» {tf}: la cartella delle ricerche è quella di prima",
              cartella_asset("dati", monete, tf) == os.path.join("dati", "fabbrica", f"{attese[2]}_{tf}"))
        senza = _impronte(_config_di_prova(monete, tf, ultima, prima, flusso, me))
        check(f"I3. {ex}_{me} «{testo}»: senza il campo inizio la stessa config", senza == attese)
    check("I4. il campo inizio: «2021-03-01» → 2021-03-01 00:00; un'ora dentro il giorno → la mezzanotte dopo; i dati "
          "che partono dopo vincono (la prima mezzanotte con i dati)",
          inizio_dati(None, "2021-03-01") == "2021-03-01 00:00"
          and inizio_dati(None, "2021-03-01 10:00") == "2021-03-02 00:00"
          and inizio_dati(pd.Timestamp("2021-05-06 08:15", tz="UTC"), "2021-03-01") == "2021-05-07 00:00"
          and inizio_dati(pd.Timestamp("2019-05-06 08:15", tz="UTC"), "2021-03-01") == "2021-03-01 00:00")


# ------------------------------------------------------------------ i file crypto uguali alle tabelle
def _file_crypto() -> None:
    print("\nI quattro profili crypto: ogni campo uguale alle tabelle di oggi")
    check("F1. profili_disponibili: i quattro profili crypto e PEPPERSTONE_RAZOR (K2), mai i file dei valori a mano",
          profili.profili_disponibili() == ["BINANCE_PERP", "BINANCE_SPOT", "BYBIT_PERP", "BYBIT_SPOT",
                                            "PEPPERSTONE_RAZOR"]
          and profili.nomi_crypto() == ["BINANCE_PERP", "BINANCE_SPOT", "BYBIT_PERP", "BYBIT_SPOT"],
          f"{profili.profili_disponibili()}")
    nel_file = {nome: profili.leggi_profilo(nome) for nome in profili.nomi_crypto()}
    check("F2. il file di ogni profilo è quello che scrive profilo_crypto dalle tabelle di oggi (nessun valore a mano)",
          all(nel_file[n] == profili.profilo_crypto(n) for n in nel_file))
    simboli = {s: (nome, r) for nome, p in nel_file.items() for s, r in p["simboli"].items()}
    check("F3. ogni symbol di SIMBOLI_EXCHANGE sta nel profilo del suo exchange e mercato, una volta",
          sorted(simboli) == sorted(SIMBOLI_EXCHANGE) and all(s.rsplit("_", 1)[0] == n for s, (n, _) in simboli.items()))
    diversi = []
    for s, (nome, r) in simboli.items():
        classe, _, contratto, valuta, cifre = SIMBOLI_EXCHANGE[s]
        ex, me = nome.split("_")
        attesi = {"categoria": classe, "valuta": valuta, "contratto": contratto, "cifre": cifre,
                  "passo": 10.0 ** -cifre, "lotti": dict(zip(("minimo", "passo", "massimo"), LOTTI_EXCHANGE[s])),
                  "leva": LEVA_EXCHANGE[s], "commissione_pct_lato": COMMISSIONI[(ex, me)]["taker"],
                  "spread_passi": SPREAD_PASSI}
        for campo, atteso in attesi.items():
            v = r[campo]["valore"]
            if v != atteso or type(v) is not type(atteso) or not r[campo]["fonte"] or not r[campo]["data"]:
                diversi.append(f"{s}.{campo}: {v!r} invece di {atteso!r}")
        spec = profili.specifiche(s, p := nel_file[nome])
        if spec["pip"] != pip_symbol(s) or spec["passo"] != exchange.passo_prezzo(s):
            diversi.append(f"{s}: pip o passo delle specifiche")
    check("F4. per ogni symbol: categoria, valuta, contratto, cifre, passo, lotti, leva, commissione % per lato (taker) "
          "e spread in passi uguali alle tabelle, ognuno con fonte e data; il pip delle specifiche è quello di "
          "engine/simboli.py (non sta nel file)", not diversi, "; ".join(diversi[:5]))
    mercato_ok = []
    for nome, p in nel_file.items():
        ex, me = nome.split("_")
        perp = me == "PERP"
        m = {k: v["valore"] for k, v in p["mercato"].items()}
        mercato_ok.append(m["giornata"] == "utc" and m["rollover"] is None and m["ora_barre"] == "UTC"
                          and m["volume_comprato"] == (ex == "BINANCE") and m["tenuta"] == ("funding" if perp else "nessuna")
                          and m["solo_long"] == (not perp) and m["commissione_lotto_lato"] == 0.0
                          and p["mercato"]["commissione_lotto_lato"]["nota"] == profili.NON_PREVISTO
                          and m["lista_base"] == [c for c in ("BTC", "ETH", "XRP", "SOL", "ADA")
                                                  if f"{nome}_{c}USDT" in SIMBOLI_EXCHANGE]
                          and all(exchange.ha_volume_comprato(s) == m["volume_comprato"]
                                  and exchange.ha_funding(s) == (m["tenuta"] == "funding")
                                  and exchange.solo_long(s) == m["solo_long"] for s in p["simboli"]))
    check("F5. le voci del mercato: giornata 00:00 UTC, nessun rollover, volume comprato solo su Binance, funding solo "
          "sui perpetual, solo long sullo spot, commissione per lotto 0 «non previsto», lista di base",
          all(mercato_ok), f"{mercato_ok}")
    with tempfile.TemporaryDirectory() as d:
        rotto = json.loads(json.dumps(nel_file["BINANCE_PERP"]))
        del rotto["simboli"]["BINANCE_PERP_BTCUSDT"]["leva"]
        with open(os.path.join(d, "BINANCE_PERP.json"), "w", encoding="utf-8") as f:
            json.dump(rotto, f)
        try:
            profili.leggi_profilo("BINANCE_PERP", d)
            fermo = ""
        except ValueError as e:
            fermo = str(e)
    check("F6. un campo che manca ferma la lettura, con il campo e il comando che riscrive il file",
          "simboli.BINANCE_PERP_BTCUSDT.leva" in fermo and profili.COMANDO in fermo, fermo)
    p = nel_file["BINANCE_PERP"]
    vuoto = profili.simboli_da_testo(p, "")
    errori = []
    for testo in ("ADA",):
        try:
            profili.simboli_da_testo(nel_file["BYBIT_PERP"], testo)
        except ValueError as e:
            errori.append(str(e))
    check("F7. i simboli: «btc, ETHUSDT» → i nomi interi; vuoto = la lista di base del profilo; ADA su Bybit si ferma",
          profili.simboli_da_testo(p, "btc, ETHUSDT") == ["BINANCE_PERP_BTCUSDT", "BINANCE_PERP_ETHUSDT"]
          and vuoto == [f"BINANCE_PERP_{c}USDT" for c in ("BTC", "ETH", "XRP", "SOL", "ADA")]
          and len(errori) == 1 and "BYBIT_PERP" in errori[0])


# ------------------------------------------------------------------ i costi dal profilo, al bit
def _costi_al_bit() -> None:
    print("\nI costi dal profilo: gli stessi di prima, al bit")
    from engine.vetrina import costi_storico
    from test_money_management import uguali_profondo
    df = sintetici.mercato_piantato(3_000, seme=3, minuti=15, inizio="2024-01-01", prezzo=2_000.0)
    f = sintetici.funding_sintetico(df, seme=3)
    diversi = []
    for s in SIMBOLI_EXCHANGE:
        p = profili.leggi_profilo(profili.nome_profilo(s))
        scala = df / 20_000.0 if s.endswith(("XRPUSDT", "ADAUSDT")) else df
        for funding in (None, f):
            oggi = profili.costi_profilo(p, s, scala, funding)
            prima = costi_storico(s, scala, funding=funding, df_prezzo=scala)[0]
            if not (list(oggi) == list(prima) and all(uguali_profondo(oggi[k], prima[k]) if k != "funding"
                                                      else oggi[k] is prima[k] for k in prima)):
                diversi.append(s)
    check("C1. costi_profilo = vetrina.costi_storico per ogni symbol, con e senza funding: stesse voci nello stesso "
          "ordine, stessi numeri al bit", not diversi, f"{diversi}")
    # la tenuta per lato = funding_per_trade di oggi
    n = 400
    r = np.random.default_rng(7)
    e = np.sort(r.integers(0, len(df) - 60, n))
    x = e + r.integers(0, 50, n)
    trades = pd.DataFrame({"EntryBar": e, "ExitBar": x, "EntryTime": df.index[e], "ExitTime": df.index[x],
                           "Size": np.where(r.random(n) < 0.5, 1.0, -1.0), "CostoExtraPips": r.normal(0, 1, n)})
    prima = funding_per_trade(trades, df, f, 0.1)
    tab = tenuta_funding(df, f)
    oggi = tenuta_per_trade(trades, df, tab, 0.1)
    a, b = prima.to_numpy(), oggi.to_numpy()
    soli_zeri = (a.view(np.uint64) != b.view(np.uint64)) & ~((a == 0) & (b == 0))
    check("C2. la tenuta con una colonna per lato (long = + importo, short = − importo) = funding_per_trade di oggi, "
          "trade per trade, al bit; l'unica differenza è il segno dello zero di uno short senza liquidazioni (−0,0 → "
          "0,0, lo stesso numero)", np.array_equal(a, b) and not soli_zeri.any() and prima.index.equals(oggi.index)
          and np.array_equal(tab["short"].to_numpy(), -tab["long"].to_numpy()),
          f"{int(soli_zeri.sum())} diversi")
    t1, t2 = aggiungi_funding(trades, df, f, 0.1), aggiungi_tenuta(trades, df, tab, 0.1)
    check("C3. aggiungi_tenuta = aggiungi_funding (colonna FundingPips); senza tenuta i trade tornano come sono",
          list(t1.columns) == list(t2.columns) and np.array_equal(t1["FundingPips"], t2["FundingPips"])
          and aggiungi_tenuta(trades, df, None, 0.1) is trades)
    s1 = aggiungi_spread_passo(trades, 1.0 / 3.0)
    s2 = aggiungi_spread_barre(trades, np.full(len(df), 1.0 / 3.0))
    check("C4. lo spread per barra con un passo a ogni barra = lo spread di un passo fisso di prima, al bit",
          uguali_profondo(s1, s2), "")
    # il valutatore: netti con la tenuta per lato = la formula di prima
    from engine.fabbrica.valutatore import Costi, netti_pips
    p = profili.leggi_profilo("BINANCE_PERP")
    costi = profili.costi_profilo(p, "BINANCE_PERP_ETHUSDT", df, f)
    c = Costi(df, costi)
    lato = trades["Size"].to_numpy()
    ep = df["Open"].to_numpy()[e]
    xp = df["Open"].to_numpy()[x]
    S, cum = exchange._importi_funding(df, f)
    pos = S.searchsorted(pd.DatetimeIndex(df.index), side="right")
    segno = np.where(lato > 0, 1, -1)
    vecchi = (xp - ep) / c.pip * segno - c.commission * (ep + xp) / c.pip
    vecchi = vecchi - (0.0 + float(costi["spread_passo_pips"]))
    vecchi = vecchi - np.where(lato > 0, 1.0, -1.0) * (cum[pos[x]] - cum[pos[e]]) / c.pip
    check("C5. il valutatore (Costi, netti_pips) con lo spread per barra e la tenuta per lato dà i netti di prima, al "
          "bit", uguali_profondo(netti_pips(c, lato, e, x, ep, xp), vecchi))


# ------------------------------------------------------------------ la copia del profilo nella ricerca
def _copia() -> None:
    print("\nLa copia del profilo nella ricerca: se manca si scrive, se c'è si usa")
    import engine.vetrina_fabbrica as vf
    base = tempfile.mkdtemp()
    try:
        vecchia = os.path.join(base, "fabbrica", "BINANCE_PERP_BTCUSDT_M15", "20261201_abcdef123456")
        os.makedirs(vecchia)                                   # una ricerca fatta prima di K1: niente copia
        attuale = profili.leggi_profilo("BINANCE_PERP")
        primo = profili.profilo_ricerca(vecchia, ["BINANCE_PERP_BTCUSDT"])
        scritta = os.path.exists(os.path.join(vecchia, "BINANCE_PERP.json"))
        cambiato = json.loads(json.dumps(attuale))
        cambiato["simboli"]["BINANCE_PERP_BTCUSDT"]["commissione_pct_lato"]["valore"] = 0.0004
        cambiato["data"] = "01/12/2026"
        profili.scrivi_profilo(cambiato, os.path.join(vecchia, "BINANCE_PERP.json"))     # la copia di un'altra data
        dopo = profili.profilo_ricerca(vecchia, ["BINANCE_PERP_BTCUSDT"])
        costi = profili.costi_profilo(dopo, "BINANCE_PERP_BTCUSDT",
                                      sintetici.mercato(200, prezzo=30_000.0), None)
        check("P1. una ricerca senza copia (fatta prima di K1): alla prima apertura la copia si scrive dal profilo di "
              "oggi; poi vale la copia, anche se il profilo di oggi è diverso, e i costi vengono dalla copia",
              scritta and primo == attuale and dopo == cambiato and costi["commission"] == 0.0004)
        copia_nuova = profili.copia_profilo(os.path.join(base, "nuova"), cambiato)
        check("P2. copia_profilo in una cartella nuova scrive il profilo dato (la cella 3 dà quello della classifica)",
              copia_nuova == cambiato and profili.leggi_profilo("BINANCE_PERP", os.path.join(base, "nuova")) == cambiato)
        df = sintetici.mercato(300, prezzo=30_000.0)
        st = SimpleNamespace(profilo=cambiato, config={"monete": ["BINANCE_PERP_BTCUSDT"]},
                             pezzi={"BINANCE_PERP_BTCUSDT": SimpleNamespace(ricerca=df)})
        testi = {}
        for nome, s in (("cambiato", st), ("uguale", SimpleNamespace(**{**vars(st), "profilo": attuale}))):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                vf._profilo(s, attuale)
            testi[nome] = buf.getvalue()
        check("P3. cella 1: se il profilo è cambiato dopo la copia salvata, una riga di avviso con la data (non ferma "
              "niente); se è lo stesso, nessun avviso; il profilo in una sezione chiusa con costo, leva e data",
              f"profilo è cambiato dal {attuale['data']}: questa ricerca usa la copia salvata" in testi["cambiato"]
              and "è cambiato" not in testi["uguale"] and "Profilo BINANCE_PERP, valori del" in testi["uguale"]
              and f"{profili.costo_tipico_pct(attuale, 'BINANCE_PERP_BTCUSDT', float(df['Close'].median())):.3f}"
              .replace(".", ",") in testi["uguale"],
              testi["cambiato"][:300])
        tipico = profili.costo_tipico_pct(attuale, "BINANCE_PERP_BTCUSDT", 40_000.0)
        check("P4. il costo tipico di andata e ritorno in %: commissione taker sui due lati più un passo al prezzo "
              "(BTC perp a 40.000: 0,1% + 0,1 $)", abs(tipico - (0.1 + 0.1 / 40_000 * 100)) < 1e-12, f"{tipico}")
    finally:
        shutil.rmtree(base, ignore_errors=True)


def esegui() -> int:
    t0 = time.perf_counter()
    _config_identiche()
    _file_crypto()
    _costi_al_bit()
    _copia()
    print("\n" + "=" * 70)
    print(f"Durata: {time.perf_counter() - t0:.0f} s")
    ok, tot = sum(ESITI), len(ESITI)
    print(f"RISULTATO: {ok}/{tot} test superati  (pandas {pd.__version__})")
    return 0 if ok == tot else 1


if __name__ == "__main__":
    sys.exit(esegui())
