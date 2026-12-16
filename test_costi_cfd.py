"""
Suite di collaudo dei costi dei CFD nei trade e del money management (docs/95 §4 e §7, lavoro K4, 15/12/2026).

Si lancia da terminale, dalla cartella del progetto:

    python test_costi_cfd.py

Niente rete e niente MetaTrader 5: CSV scritti a mano in cartelle temporanee, con il profilo PEPPERSTONE_RAZOR e
valori fissati qui (commissione 3,50 $ per lotto per lato su forex e oro, 0 sugli indici). Stampa una riga per collaudo
e alla fine «RISULTATO: n/n test superati».

Cosa si collauda, con trade scritti a mano: la commissione per lotto (EURUSD 0,7 pips andata e ritorno, USDJPY a 150
1,05 pips, GER40 0) con il cambio fatto a mano; lo spread di ogni barra (il più alto fra la colonna e il pavimento; il
long paga quello della barra d'ingresso, lo short quello della barra d'uscita); lo swap (un long EURUSD aperto
mercoledì alle 16:00 di New York e chiuso giovedì alle 10:00 paga tre notti; il modo «interesse» degli indici, triplo il
venerdì); il valutatore dà gli stessi netti del motore completo (le colonne CostoExtraPips e FundingPips); la classifica
con il costo per lato; uno swap positivo riduce il costo pagato e costo massimo = EV netto + costo pagato anche con lo
swap; un valore che manca nel profilo ferma; valore del pip e lotti di EURUSD (10 $), USDJPY a 150 (6,67 $) e GER40 a
mano; leva per categoria (NZDUSD 20, EURUSD 30, XAUUSD 20) e il tetto con la leva di ogni trade. Sul crypto il dizionario
dei costi resta quello di prima (test_profili C1–C5), la foto delle celle 5, 8, 9 e il Lab restano identici
(test_vetrina_fabbrica V4–V6, PU10).
"""
from __future__ import annotations

import copy
import os
import shutil
import sys
import tempfile
import time
import warnings

import numpy as np
import pandas as pd

from engine import dati_mt5, profili
from engine.exchange import (aggiungi_commissione_lotto, aggiungi_spread_barre, aggiungi_tenuta, spread_dei_trade,
                             tenuta_per_trade)
from engine.fabbrica.valutatore import Costi, costo_massimo, netti_pips
from engine.metriche import bp_per_trade, pips_per_trade

warnings.simplefilter("ignore")
NY = "America/New_York"
P = "PEPPERSTONE_RAZOR"
ESITI: list[bool] = []


def check(nome: str, ok: bool, dettaglio: str = "") -> None:
    ESITI.append(bool(ok))
    print(f"[{'OK ' if ok else 'NO '}] {nome}" + (f"  ({dettaglio})" if dettaglio and not ok else ""))


def errore(f, tipo, testo: str) -> bool:
    try:
        f()
    except tipo as e:
        return testo in str(e)
    return False


def profilo_prova() -> dict:
    """Il profilo PEPPERSTONE_RAZOR con valori fissati per i collaudi (commissione, pavimenti, swap)."""
    p = copy.deepcopy(profili.leggi_profilo(P))
    p["mercato"]["commissione_lotto_lato"]["valore"] = {"forex": 3.5, "metalli": 3.5, "indici": 0.0}
    s = p["simboli"]
    s[f"{P}_EURUSD"]["spread_passi"]["valore"] = 2.0
    s[f"{P}_EURUSD"]["swap"]["valore"] = {"modo": "punti", "long": 0.0001, "short": -0.00002, "triplo": "mercoledì",
                                         "prezzo_riferimento": 1.10}
    s[f"{P}_USDJPY"]["spread_passi"]["valore"] = 2.0
    s[f"{P}_US500"]["swap"]["valore"] = {"modo": "interesse", "long": 0.0644, "short": -0.0144, "triplo": "venerdì"}
    s[f"{P}_XAUUSD"]["swap"]["valore"] = {"modo": "punti", "long": 0.7581, "short": -0.2329, "triplo": "mercoledì",
                                          "prezzo_riferimento": 4411.0}
    return p


def barre(da: str, a: str, prezzo: float, spread: int = 0) -> pd.DataFrame:
    """Barre M15 in UTC dal lunedì al venerdì, prezzo fisso, la colonna spread (punti) fissa."""
    idx = pd.date_range(da, a, freq="15min", tz="UTC", inclusive="left")
    idx = idx[idx.dayofweek < 5]
    return pd.DataFrame({"Open": prezzo, "High": prezzo, "Low": prezzo, "Close": prezzo, "Volume": 10,
                         "spread": spread}, index=idx)


def scrivi(cartella: str, nome: str, df: pd.DataFrame) -> None:
    dati_mt5.scrivi_csv(os.path.join(cartella, f"{P}_{nome}_M15.csv"), df)


def leggi(cartella: str, nome: str) -> pd.DataFrame:
    from engine.exchange import leggi_csv
    return leggi_csv(os.path.join(cartella, f"{P}_{nome}_M15.csv"))


def barra(df: pd.DataFrame, ny: str) -> int:
    """La barra che inizia all'ora di New York `ny`."""
    return int(pd.DatetimeIndex(df.index).get_loc(pd.Timestamp(ny, tz=NY).tz_convert("UTC")))


# ------------------------------------------------------------------ commissione per lotto e cambio
def _commissione(d: str, p: dict) -> None:
    print("\nLa commissione per lotto, con il cambio in dollari al momento di ogni lato")
    scrivi(d, "EURUSD", barre("2024-01-01", "2024-02-01", 1.10))
    scrivi(d, "USDJPY", barre("2024-01-01", "2024-02-01", 150.0))
    scrivi(d, "GER40", barre("2024-01-01", "2024-02-01", 17_000.0))
    e, j, g = leggi(d, "EURUSD"), leggi(d, "USDJPY"), leggi(d, "GER40")
    ce = Costi(e, profili.costi_profilo(p, f"{P}_EURUSD", e, None, d, "M15"))
    cj = Costi(j, profili.costi_profilo(p, f"{P}_USDJPY", j, None, d, "M15"))
    dg = profili.costi_profilo(p, f"{P}_GER40", g, None, d, "M15")
    cg = Costi(g, dg)
    a, b = np.array([10]), np.array([50])
    rt_e, rt_j, rt_g = (float(c.commissione_pips(a, b)[0]) for c in (ce, cj, cg))
    check("K1. EURUSD, 3,50 $ per lotto per lato: 3,50 ÷ 100.000 = 0,000035 a lato, 0,7 pips andata e ritorno "
          "(0,0064% su 1,10)", np.isclose(rt_e, 0.7, rtol=0, atol=1e-12)
          and np.isclose(profili.costo_tipico_pct(p, f"{P}_EURUSD", 1.10) - 2 * 1e-5 / 1.10 * 100, 0.00007 / 1.10 * 100),
          f"{rt_e}")
    check("K2. USDJPY a 150: 3,50 $ = 525 yen, 0,00525 a lato, 1,05 pips andata e ritorno (il cambio è 1 ÷ USDJPY, "
          "barra per barra)", np.isclose(rt_j, 1.05, rtol=0, atol=1e-9), f"{rt_j}")
    check("K3. GER40: nessuna commissione sugli indici (0), la voce non c'è nei costi",
          rt_g == 0.0 and "commissione_lotto_pips" not in dg, f"{rt_g}")
    # il cambio fatto a mano: EURUSD 1,08, la commissione in prezzo per GER40 con un valore finto per categoria
    q = copy.deepcopy(p)
    q["mercato"]["commissione_lotto_lato"]["valore"]["indici"] = 1.08
    scrivi(d, "EURUSD", barre("2024-01-01", "2024-02-01", 1.08))
    cg2 = Costi(g, profili.costi_profilo(q, f"{P}_GER40", g, None, d, "M15"))
    check("K4. GER40 (prezzo in euro) con EURUSD a 1,08: 1,08 $ per lotto = 1 € = 1 punto a lato, 2 andata e ritorno",
          np.isclose(float(cg2.commissione_pips(a, b)[0]), 2.0, rtol=0, atol=1e-12))
    # il cambio cambia fra ingresso e uscita: ogni lato con il suo
    jj = barre("2024-01-01", "2024-02-01", 150.0)
    jj.iloc[50:, :4] = 100.0
    scrivi(d, "USDJPY", jj)
    j2 = leggi(d, "USDJPY")
    cj2 = Costi(j2, profili.costi_profilo(p, f"{P}_USDJPY", j2, None, d, "M15"))
    atteso = 3.5 / 100_000 * 150 / 0.01 + 3.5 / 100_000 * 100 / 0.01
    check("K5. il cambio al momento di ogni lato: ingresso con USDJPY a 150, uscita a 100 (0,525 + 0,35 pips)",
          np.isclose(float(cj2.commissione_pips(a, b)[0]), atteso, rtol=0, atol=1e-12))
    scrivi(d, "EURUSD", barre("2024-01-01", "2024-02-01", 1.10))
    scrivi(d, "USDJPY", barre("2024-01-01", "2024-02-01", 150.0))


# ------------------------------------------------------------------ lo spread di ogni barra
def _spread(d: str, p: dict) -> None:
    print("\nLo spread di ogni barra: il più alto fra la colonna e il pavimento; il long all'ingresso, lo short "
          "all'uscita")
    df = barre("2024-01-01", "2024-02-01", 1.10, spread=0)
    df.iloc[100, df.columns.get_loc("spread")] = 50          # la barra d'uscita di uno short, larga
    df.iloc[10, df.columns.get_loc("spread")] = 30           # la barra d'ingresso di un long, larga
    scrivi(d, "EURUSD", df)
    e = leggi(d, "EURUSD")
    c = Costi(e, profili.costi_profilo(p, f"{P}_EURUSD", e, None, d, "M15"))
    check("S1. colonna 0, pavimento 2 punti: 0,2 pips; colonna 50 punti: 5 pips",
          np.isclose(c.spread_barre[0], 0.2) and np.isclose(c.spread_barre[100], 5.0) and np.isclose(c.spread_barre[10], 3.0))
    lato = np.array([1, -1, -1])
    eb, xb = np.array([10, 10, 20]), np.array([100, 100, 100])
    sp = c.spread_pips(lato, eb, xb)
    tr = pd.DataFrame({"Size": lato.astype(float), "EntryBar": eb, "ExitBar": xb})
    check("S2. il long paga lo spread della barra d'ingresso (3 pips), lo short quello della barra d'uscita (5 pips), "
          "anche nel motore completo (exchange.spread_dei_trade)",
          np.allclose(sp, [3.0, 5.0, 5.0]) and np.array_equal(spread_dei_trade(tr, c.spread_barre), sp))
    from engine.fabbrica.classifica import base_moneta
    H = 20
    df2 = e.copy()
    df2["Open"] = df2["Close"] = df2["High"] = df2["Low"] = np.linspace(1.10, 1.12, len(df2))
    b = base_moneta(df2, 0.0001, [H], 0.0, c.spread_barre, c.commissione_barre)["H"][H]
    i = 100 - H - 1                                     # uscita alla barra dopo la i+H: la 100
    k_long = b["k_bp"][i] * df2["Open"].iloc[i + 1] / 1e-4 / 10_000
    k_short = b["ks_bp"][i] * df2["Open"].iloc[i + 1] / 1e-4 / 10_000
    check("S3. la classifica, costo per lato (in pips): il long paga lo spread della barra d'ingresso, lo short quello "
          "della barra d'uscita (la barra dopo la i+H), più la commissione per lotto dei due lati: long 0,7 + 0,2 = "
          "0,9, short 0,7 + 5 = 5,7",
          np.isclose(k_long, 0.9, atol=1e-9) and np.isclose(k_short, 5.7, atol=1e-9), f"{k_long} {k_short}")
    scrivi(d, "EURUSD", barre("2024-01-01", "2024-02-01", 1.10))


# ------------------------------------------------------------------ lo swap
def _swap(d: str, p: dict) -> None:
    print("\nLo swap: ogni 17:00 di New York dal lunedì al venerdì, il giorno triplo vale 3")
    e = leggi(d, "EURUSD")
    costi = profili.costi_profilo(p, f"{P}_EURUSD", e, None, d, "M15")
    c = Costi(e, costi)
    # mercoledì 10/01/2024 16:00 New York → giovedì 11/01/2024 10:00: una notte, quella del mercoledì, vale 3
    eb, xb = barra(e, "2024-01-10 16:00"), barra(e, "2024-01-11 10:00")
    lungo = float(c.funding_pips(np.array([1]), np.array([eb]), np.array([xb]))[0])
    corto = float(c.funding_pips(np.array([-1]), np.array([eb]), np.array([xb]))[0])
    check("W1. long EURUSD aperto mercoledì alle 16:00 di New York e chiuso giovedì alle 10:00: tre notti (3 × 1 pip)",
          np.isclose(lungo, 3.0, atol=1e-12), f"{lungo}")
    check("W2. lo short dello stesso trade incassa tre notti (3 × −0,2 pips: + = pagato)",
          np.isclose(corto, -0.6, atol=1e-12), f"{corto}")
    giov = float(c.funding_pips(np.array([1]), np.array([barra(e, "2024-01-11 16:00")]),
                                np.array([barra(e, "2024-01-12 10:00")]))[0])
    fine_sett = float(c.funding_pips(np.array([1]), np.array([barra(e, "2024-01-12 16:00")]),
                                     np.array([barra(e, "2024-01-15 10:00")]))[0])
    dentro = float(c.funding_pips(np.array([1]), np.array([barra(e, "2024-01-10 09:00")]),
                                  np.array([barra(e, "2024-01-10 16:45")]))[0])
    check("W3. giovedì → venerdì una notte (1 pip); venerdì → lunedì una notte, quella del venerdì; dentro la giornata "
          "nessuna", np.isclose(giov, 1.0) and np.isclose(fine_sett, 1.0) and dentro == 0.0, f"{giov} {fine_sett} {dentro}")
    tab = profili.tabella_swap(e, costi["swap"])
    ore = pd.DatetimeIndex(tab.index).tz_convert(NY)
    check("W4. la tabella dello swap: le notti alle 17:00 di New York (22:00 UTC d'inverno), solo dal lunedì al venerdì, "
          "una colonna per lato", (ore.hour == 17).all() and (ore.dayofweek < 5).all() and list(tab.columns) == ["long", "short"]
          and (pd.DatetimeIndex(tab.index).hour == 22).all())
    # il modo «interesse» degli indici: prezzo × tasso ÷ 360, triplo il venerdì
    scrivi(d, "US500", barre("2024-01-01", "2024-02-01", 5_000.0))
    u = leggi(d, "US500")
    cu = Costi(u, profili.costi_profilo(p, f"{P}_US500", u, None, d, "M15"))
    ven = float(cu.funding_pips(np.array([1]), np.array([barra(u, "2024-01-12 16:00")]),
                                np.array([barra(u, "2024-01-15 10:00")]))[0])
    mer = float(cu.funding_pips(np.array([1]), np.array([barra(u, "2024-01-10 16:00")]),
                                np.array([barra(u, "2024-01-11 10:00")]))[0])
    check("W5. US500, modo interesse: una notte = 5.000 × 6,44% ÷ 360 = 0,894 punti; il venerdì vale 3, il mercoledì 1",
          np.isclose(mer, 5_000 * 0.0644 / 360) and np.isclose(ven, 3 * 5_000 * 0.0644 / 360), f"{mer} {ven}")
    # il valutatore = il motore completo, colonna per colonna, anche sui CFD
    r = np.random.default_rng(5)
    n = 300
    ebs = np.sort(r.integers(1, len(e) - 400, n))
    xbs = ebs + r.integers(1, 300, n)
    lati = np.where(r.random(n) < 0.5, 1, -1)
    ee = leggi(d, "EURUSD").copy()
    cammino = 1.10 + np.cumsum(r.normal(0, 1e-4, len(ee)))
    for col in ("Open", "High", "Low", "Close"):
        ee[col] = cammino
    scrivi(d, "EURUSD", ee.assign(Volume=10, spread=r.integers(0, 15, len(ee))))
    ee = leggi(d, "EURUSD")
    co = profili.costi_profilo(p, f"{P}_EURUSD", ee, None, d, "M15")
    cc = Costi(ee, co)
    ep, xp = ee["Open"].to_numpy()[ebs], ee["Open"].to_numpy()[xbs]
    corti = netti_pips(cc, lati, ebs, xbs, ep, xp)
    trades = pd.DataFrame({"EntryBar": ebs, "ExitBar": xbs, "EntryTime": ee.index[ebs], "ExitTime": ee.index[xbs],
                           "EntryPrice": ep, "ExitPrice": xp, "Size": lati.astype(float), "CostoExtraPips": 0.0})
    tenuta = profili.tenuta(ee, co)
    trades = aggiungi_tenuta(trades, ee, tenuta, cc.pip)
    trades = aggiungi_commissione_lotto(trades, profili.commissione_barre(ee, co))
    trades = aggiungi_spread_barre(trades, profili.spread_barre(ee, co))
    _, motore = pips_per_trade(trades, cc.pip, cc.commission)
    check("W6. il valutatore (netti_pips) dà i netti del motore completo (CostoExtraPips = commissione per lotto + "
          "spread, FundingPips = swap), al bit, e la tenuta è quella di exchange.tenuta_per_trade",
          np.array_equal(corti.view(np.uint64), motore.to_numpy().view(np.uint64))
          and np.array_equal(tenuta_per_trade(trades, ee, tenuta, cc.pip).to_numpy(),
                             cc.funding_pips(lati, ebs, xbs)))
    # uno swap positivo (incassato) riduce il costo pagato; costo massimo = EV netto + costo pagato
    lordi, netti = bp_per_trade(trades, cc.pip, cc.commission)
    senza = trades.drop(columns="FundingPips")
    l0, n0 = bp_per_trade(senza, cc.pip, cc.commission)
    corti_s = trades["Size"].to_numpy() < 0
    con = costo_massimo(lordi[corti_s], netti[corti_s])
    via = costo_massimo(l0[corti_s], n0[corti_s])
    check("W7. lo swap incassato dagli short (−0,2 pips a notte) riduce il costo pagato; costo massimo = EV netto + "
          "costo pagato anche con lo swap", con["pagato"] < via["pagato"]
          and np.isclose(con["massimo"], con["margine"] + con["pagato"], rtol=0, atol=1e-12)
          and np.isclose(con["margine"], float(netti[corti_s].mean()) / 100.0, rtol=0, atol=1e-15),
          f"{con} {via}")
    scrivi(d, "EURUSD", barre("2024-01-01", "2024-02-01", 1.10))


# ------------------------------------------------------------------ lo swap in punti scala con il prezzo
def _swap_prezzo(d: str, p: dict) -> None:
    print("\n(Incarico 100) Lo swap in punti come frazione del prezzo: prezzo della notte × swap ÷ prezzo di riferimento")
    xau = f"{P}_XAUUSD"

    def swap_pips(prezzo, lato, da, a):
        scrivi(d, "XAUUSD", barre("2024-01-01", "2024-02-01", prezzo))
        x = leggi(d, "XAUUSD")
        c = Costi(x, profili.costi_profilo(p, xau, x, None, d, "M15"))
        return float(c.funding_pips(np.array([lato]), np.array([barra(x, da)]), np.array([barra(x, a)]))[0]) * c.pip

    lungo = swap_pips(1_800.0, 1, "2024-01-10 16:00", "2024-01-11 10:00")
    check("R1. long XAUUSD che tiene la notte di un mercoledì a 1.800, riferimento 4.411: paga 3 × 0,3094 $ per oncia "
          "(0,7581 × 1.800 ÷ 4.411)", np.isclose(lungo, 3 * 0.7581 * 1_800 / 4_411, rtol=0, atol=1e-12)
          and np.isclose(lungo / 3, 0.3094, rtol=0, atol=5e-5), f"{lungo}")
    rif = swap_pips(4_411.0, 1, "2024-01-11 16:00", "2024-01-12 10:00")
    check("R2. una notte al prezzo di riferimento paga lo swap del profilo (0,7581 $ per oncia)",
          np.isclose(rif, 0.7581, rtol=0, atol=1e-12), f"{rif}")
    corto = swap_pips(1_800.0, -1, "2024-01-10 16:00", "2024-01-11 10:00")
    check("R3. lo short con lo swap negativo incassa in proporzione: 3 × −0,2329 × 1.800 ÷ 4.411 = −0,2851",
          np.isclose(corto, -3 * 0.2329 * 1_800 / 4_411, rtol=0, atol=1e-12), f"{corto}")
    x = leggi(d, "XAUUSD")
    for nome, valore in (("R4. manca il prezzo di riferimento", None), ("R5. prezzo di riferimento 0", 0.0)):
        q = copy.deepcopy(p)
        if valore is None:
            q["simboli"][xau]["swap"]["valore"].pop("prezzo_riferimento")
        else:
            q["simboli"][xau]["swap"]["valore"]["prezzo_riferimento"] = valore
        check(f"{nome}: la cella si ferma («rilancia lo script dei costi»)",
              errore(lambda: profili.costi_profilo(q, xau, x, None, d, "M15"), ValueError,
                     "rilancia lo script dei costi"))
    # gli indici («interesse»): la stessa formula di prima, al bit
    scrivi(d, "US500", barre("2024-01-01", "2024-02-01", 5_000.0).assign(Open=lambda t: 5_000.0 + np.arange(len(t))))
    u = leggi(d, "US500")
    sw = profili.costi_profilo(p, f"{P}_US500", u, None, d, "M15")["swap"]
    tab = profili.tabella_swap(u, sw)
    S = profili.notti(u)
    volte = np.where(S.tz_convert(NY).dayofweek == 4, 3.0, 1.0)
    pos = pd.DatetimeIndex(u.index).searchsorted(S, side="left")
    prezzo = np.where(pos < len(u), u["Open"].to_numpy()[np.minimum(pos, len(u) - 1)], 0.0)
    check("R6. gli indici in «interesse» come prima, al bit: prezzo della notte × valore ÷ 360 (× 3 il venerdì)",
          np.array_equal(tab["long"].to_numpy(), prezzo * 0.0644 / 360.0 * volte)
          and np.array_equal(tab["short"].to_numpy(), prezzo * -0.0144 / 360.0 * volte))


# ------------------------------------------------------------------ un valore che manca ferma
def _manca(d: str, p: dict) -> None:
    print("\nUn valore che manca nel profilo ferma la cella con il motivo (mai 0 da solo)")
    e, j = leggi(d, "EURUSD"), leggi(d, "USDJPY")

    def con(f):
        q = copy.deepcopy(p)
        f(q)
        return q

    senza_forex = con(lambda q: q["mercato"]["commissione_lotto_lato"]["valore"].pop("forex"))
    check("M1. manca la commissione per lotto della categoria forex: si ferma",
          errore(lambda: profili.costi_profilo(senza_forex, f"{P}_EURUSD", e, None, d, "M15"), ValueError,
                 "mercato.commissione_lotto_lato.forex"))
    modo = con(lambda q: q["simboli"][f"{P}_EURUSD"]["swap"]["valore"].update(modo="valuta"))
    check("M2. un modo dello swap diverso da «punti» e «interesse»: si ferma",
          errore(lambda: profili.costi_profilo(modo, f"{P}_EURUSD", e, None, d, "M15"), ValueError,
                 "modo dello swap non previsto"))
    vuoto = con(lambda q: q["simboli"][f"{P}_EURUSD"]["swap"]["valore"].update(long=None))
    check("M3. manca lo swap long: si ferma",
          errore(lambda: profili.costi_profilo(vuoto, f"{P}_EURUSD", e, None, d, "M15"), ValueError,
                 "simboli.PEPPERSTONE_RAZOR_EURUSD.swap.long"))
    pav = con(lambda q: q["simboli"][f"{P}_EURUSD"]["spread_passi"].update(valore=None))
    check("M4. manca il pavimento dello spread: si ferma",
          errore(lambda: profili.costi_profilo(pav, f"{P}_EURUSD", e, None, d, "M15"), ValueError, "spread_passi"))
    vuota = tempfile.mkdtemp()
    try:
        scrivi(vuota, "GER40", barre("2024-01-01", "2024-02-01", 17_000.0))
        q = con(lambda q: q["mercato"]["commissione_lotto_lato"]["valore"].update(indici=1.0))
        check("M5. il CSV del cambio manca (EURUSD per GER40): si ferma con il motivo",
              errore(lambda: profili.costi_profilo(q, f"{P}_GER40", leggi(vuota, "GER40"), None, vuota, "M15"),
                     ValueError, "serve per il cambio di EUR in dollari"))
    finally:
        shutil.rmtree(vuota, ignore_errors=True)
    check("M6. senza cartella e timeframe i costi dei CFD non si calcolano: si ferma",
          errore(lambda: profili.costi_profilo(p, f"{P}_USDJPY", j), ValueError, "servono cartella e timeframe"))


# ------------------------------------------------------------------ il money management
def _mm(d: str, p: dict) -> None:
    print("\nIl money management: valore del pip, lotti e leva dal profilo")
    from engine import money_management as mm
    from engine.mm_adattatore import limiti_symbol, tabella_trade
    scrivi(d, "EURUSD", barre("2024-01-01", "2024-02-01", 1.08))
    out = {}
    for nome, prezzo in (("EURUSD", 1.10), ("USDJPY", 150.0), ("GER40", 17_000.0)):
        df = barre("2024-01-01", "2024-02-01", prezzo)
        scrivi(d, nome, df) if nome != "EURUSD" else None
        df = leggi(d, nome) if nome != "EURUSD" else df.drop(columns="spread")
        m = f"{P}_{nome}"
        spec = {**profili.specifiche(m, p), "dollari": profili.in_dollari(profili.specifiche(m, p)["valuta"], p, d,
                                                                         "M15")}
        tr = pd.DataFrame({"EntryTime": [df.index[20]], "ExitTime": [df.index[40]], "EntryPrice": [prezzo],
                           "ExitPrice": [prezzo], "Size": [1.0], "SL": [prezzo * 0.99], "EntryBar": [20],
                           "ExitBar": [40]})
        t = tabella_trade(tr, df, m, spec["pip"], perc_sl=90.0, specifiche=spec)
        out[nome] = (float(t["valore_entrata"].iloc[0]), limiti_symbol(m, specifiche=spec))
    check("MM1. valore del pip per 1 lotto: EURUSD 100.000 × 0,0001 = 10 $", np.isclose(out["EURUSD"][0], 10.0))
    check("MM2. USDJPY a 150: 100.000 × 0,01 ÷ 150 = 6,67 $", np.isclose(out["USDJPY"][0], 1000 / 150), f"{out['USDJPY'][0]}")
    check("MM3. GER40 con EURUSD a 1,08: 1 × 1 × 1,08 = 1,08 $", np.isclose(out["GER40"][0], 1.08), f"{out['GER40'][0]}")
    lim = out["EURUSD"][1]
    check("MM4. lotti dal profilo (minimo, passo, massimo) e la leva della categoria",
          lim == {"minimo": 0.01, "passo": 0.01, "massimo": 100.0, "leva": 30}, f"{lim}")
    leve = profili.leva_scelta(p, [f"{P}_NZDUSD", f"{P}_EURUSD", f"{P}_XAUUSD"])
    check("MM5. leva per categoria: NZDUSD 20 (altre coppie), EURUSD 30 (coppie principali), XAUUSD 20 (oro)",
          list(leve.values()) == [20, 30, 20], f"{leve}")
    check("MM6. una leva scelta oltre la massima di un simbolo della lista si ferma (25 su NZDUSD)",
          errore(lambda: profili.leva_scelta(p, [f"{P}_EURUSD", f"{P}_NZDUSD"], 25), ValueError, "NZDUSD")
          and set(profili.leva_scelta(p, [f"{P}_EURUSD", f"{P}_NZDUSD"], 10).values()) == {10.0})
    # il tetto di sempre con la leva di ogni trade: nozionale ≤ capitale × leva del trade − nozionale aperto
    tab = pd.DataFrame({"lotto_minimo": [0.01, 0.01], "lotto_passo": [0.01, 0.01], "lotto_massimo": [100.0, 100.0],
                        "lotto_leva": [30.0, 20.0]})
    limiti = mm._limiti_tabella(tab, {"minimo": 0.01, "passo": 0.01, "massimo": 100.0, "leva": 30})
    lotti, cod = mm._lotti(np.array([10_000.0, 10_000.0]), 1.0, np.array([1.0, 1.0]), np.array([10.0, 10.0]),
                           np.array([110_000.0, 110_000.0]), limiti)
    check("MM7. il tetto della leva con la leva di ogni trade (colonna lotto_leva): 10.000 $ × 30 ÷ 110.000 = 2,72 "
          "lotti, × 20 = 1,81 lotti", np.allclose(lotti, [2.72, 1.81]) and list(cod) == [1, 1], f"{lotti} {cod}")
    scrivi(d, "EURUSD", barre("2024-01-01", "2024-02-01", 1.10))


def esegui() -> int:
    t0 = time.perf_counter()
    d = tempfile.mkdtemp()
    try:
        p = profilo_prova()
        _commissione(d, p)
        _spread(d, p)
        _swap(d, p)
        _swap_prezzo(d, p)
        _manca(d, p)
        _mm(d, p)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n" + "=" * 70)
    print(f"Tempo: {time.perf_counter() - t0:.1f} s")
    print(f"RISULTATO: {sum(ESITI)}/{len(ESITI)} test superati  (pandas {pd.__version__})")
    return 0 if all(ESITI) else 1


if __name__ == "__main__":
    sys.exit(esegui())
