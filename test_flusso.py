"""
Collaudo delle colonne di flusso (docs/87 §3, lavoro 2): `indicatori.colonne_flusso`, dal volume comprato a mercato
(TakerBuyVolume, docs/87 §2) le colonne delta, sbil_W, accordo_W, assorb_W, pct_W di ogni barra.

    A  valori noti: comprato = venduto, tutto comprato, l'esempio di 5 barre con W = 3 fatto a mano, prezzi fermi,
       intervalli, colonna mancante, il df di partenza non cambia, le costanti
    B  lookahead per troncamento (verifica_lookahead) su tutte le colonne delle quattro finestre del ML e sulle
       maschere degli stati, con una trappola che guarda avanti
    C  degenerazione (verifica_degenerazione) sulle maschere degli stati con soglie di prova, su dati inventati
       realistici: nessuno stato sempre vero o mai vero
    D  buchi: barre tolte -> NaN per le W barre dopo (L + W per pct e assorb), prima e dopo il buco i valori di un
       pezzo solo; comprato mancante -> NaN solo sulle finestre che lo contengono. La somma mobile di pandas porta
       avanti la somma da inizio serie: due serie con storie diverse danno valori uguali entro 1e-16, non al bit
    E  senza unita': prezzi x 10 e volumi x 10 -> stesse sbil, accordo, assorb, pct
    F  identita' di tutto il resto: aggiungi_indicatori non ha le colonne di flusso e non cambia con la colonna
       TakerBuyVolume nel df; la strada dal CSV con exchange.leggi_volume_comprato

Come si lancia (dalla cartella del progetto):

    python test_flusso.py

Non serve la rete ne' i dati veri. Alla fine stampa «RISULTATO: N/N test superati».
"""
from __future__ import annotations

import contextlib
import io
import math
import os
import sys
import tempfile
import warnings

import numpy as np
import pandas as pd

warnings.simplefilter("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine import registry as reg                                           # noqa: E402
from engine.collaudo_catalogo import verifica_degenerazione, verifica_lookahead  # noqa: E402
from engine.exchange import COLONNA_COMPRATO, leggi_csv, leggi_volume_comprato  # noqa: E402
from engine.indicatori import (COLONNE_INDICATORI, FINESTRA_LUNGA, FINESTRE_FABBRICA, FINESTRE_ML,  # noqa: E402
                               aggiungi_indicatori, colonne_flusso)

ESITI: list[bool] = []
L = FINESTRA_LUNGA


def check(nome, condizione, dettaglio=""):
    ESITI.append(bool(condizione))
    print(f"  [{'OK' if condizione else 'FALLITO'}] {nome}" + (f"  ({dettaglio})" if dettaglio else ""))


def _uguali(a, b, tolleranza=0.0) -> bool:
    """Stessi valori (NaN == NaN), al bit o entro la tolleranza relativa."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if a.shape != b.shape or not np.array_equal(np.isnan(a), np.isnan(b)):
        return False
    m = ~np.isnan(a)
    return bool(np.array_equal(a[m], b[m]) if tolleranza == 0 else np.allclose(a[m], b[m], rtol=tolleranza, atol=0))


def _mercato(barre=6000, seme=0, inizio="2024-01-01") -> pd.DataFrame:
    """
    Dati inventati realistici, M15 24/7: la quota comprata segue un AR(1) attorno a 0,5 e spinge un po' il prezzo,
    volume lognormale. Colonne OHLCV e TakerBuyVolume.
    """
    rng = np.random.default_rng(seme)
    idx = pd.date_range(inizio, periods=barre, freq="15min", tz="UTC")
    x = np.zeros(barre)
    e = rng.normal(0, 0.06, barre)
    for i in range(1, barre):
        x[i] = 0.7 * x[i - 1] + e[i]
    quota = np.clip(0.5 + x, 0.03, 0.97)
    volume = rng.lognormal(np.log(1000.0), 0.6, barre)
    r = 0.004 * (quota - 0.5) + rng.normal(0, 0.003, barre)
    close = 100 * np.exp(np.cumsum(r))
    op = np.r_[100.0, close[:-1]]
    return pd.DataFrame({"Open": op, "High": np.maximum(op, close) * 1.001, "Low": np.minimum(op, close) * 0.999,
                         "Close": close, "Volume": volume, COLONNA_COMPRATO: quota * volume}, index=idx)


@contextlib.contextmanager
def registro_vuoto():
    """Dentro il blocco il registro del motore e' vuoto (per registrare solo le maschere di prova); poi torna com'era."""
    nomi = ("_ENTRY_REGISTRY", "_EXIT_REGISTRY", "_FILTER_REGISTRY", "_BIDIR_ENTRY_REGISTRY", "_ENTRY_DIRECTION",
            "_FILTER_DIRECTION", "_FILTER_PAIR", "_EXIT_DIRECTION", "_EXIT_PAIR")
    copia = {k: dict(getattr(reg, k)) for k in nomi}
    reg.clear_registry()
    try:
        yield
    finally:
        reg.clear_registry()
        for k in nomi:
            getattr(reg, k).update(copia[k])


def registra_stati(soglie: dict) -> list[str]:
    """Le maschere degli stati con W = 14 come filtri: 3 di sbil, 3 di pct, accordo si'/no, assorb sopra/sotto 1."""
    s1, s2 = soglie["sbil"]
    p1, p2 = soglie["pct"]
    stati = {
        "SBIL_FORTE_SELL": lambda d: d["sbil_14"] <= s1,
        "SBIL_NEUTRO": lambda d: (d["sbil_14"] > s1) & (d["sbil_14"] < s2),
        "SBIL_FORTE_BUY": lambda d: d["sbil_14"] >= s2,
        "PCT_BASSO": lambda d: d["pct_14"] <= p1,
        "PCT_MEDIO": lambda d: (d["pct_14"] > p1) & (d["pct_14"] < p2),
        "PCT_ALTO": lambda d: d["pct_14"] >= p2,
        "ACCORDO_SI": lambda d: d["accordo_14"] > 0,
        "ACCORDO_NO": lambda d: d["accordo_14"] < 0,
        "ASSORB_ALTO": lambda d: d["assorb_14"] > 1,
        "ASSORB_BASSO": lambda d: d["assorb_14"] <= 1,
    }
    for nome, f in stati.items():
        reg.register_filter(nome, 0)(f)
    return list(stati)


def soglie_di_prova(df: pd.DataFrame) -> dict:
    """Soglie di prova: i terzili di sbil_14 e di pct_14 sui dati inventati (nel progetto le fissa la Fase B)."""
    c = colonne_flusso(df, FINESTRE_FABBRICA, L)
    return {"sbil": tuple(c["sbil_14"].quantile([1 / 3, 2 / 3])), "pct": tuple(c["pct_14"].quantile([1 / 3, 2 / 3]))}


# ------------------------------------------------------------ sezione A --
def sezione_a():
    print("\nA · Valori noti")
    df = _mercato(1200, seme=1)
    meta = df.copy()
    meta[COLONNA_COMPRATO] = meta["Volume"] / 2
    c = colonne_flusso(meta, FINESTRE_ML, L)
    vive = {w: c[f"sbil_{w}"].notna() for w in FINESTRE_ML}
    check("A1. comprato = venduto: delta = 0, sbil = 0 e accordo = 0 su ogni finestra",
          (c["delta"] == 0).all() and all((c.loc[vive[w], f"sbil_{w}"] == 0).all()
                                         and (c.loc[vive[w], f"accordo_{w}"] == 0).all() for w in FINESTRE_ML)
          and all(vive[w].sum() == len(df) - w for w in FINESTRE_ML))

    tutto = df.copy()
    tutto[COLONNA_COMPRATO] = tutto["Volume"]
    c = colonne_flusso(tutto, FINESTRE_ML, L)
    check("A2. tutto comprato: sbil = 1 su ogni finestra, e delta = volume",
          all((c[f"sbil_{w}"].dropna() == 1).all() and c[f"sbil_{w}"].notna().sum() == len(df) - w
              for w in FINESTRE_ML) and (c["delta"] == tutto["Volume"]).all())

    # l'esempio di 5 barre con W = 3 e L = 1, fatto a mano
    idx = pd.date_range("2024-01-01", periods=5, freq="15min", tz="UTC")
    cinque = pd.DataFrame({"Close": [100.0, 101.0, 99.0, 102.0, 103.0], "Volume": [10.0, 20.0, 10.0, 20.0, 10.0],
                           COLONNA_COMPRATO: [6.0, 15.0, 3.0, 12.0, 2.0]}, index=idx)
    c = colonne_flusso(cinque, (3,), lunga=1)
    # delta = 2 x comprato - volume = 2, 10, -4, 4, -6
    # barra 3: sbil = (10 - 4 + 4) / (20 + 10 + 20) = 0,2; ln(102/100) > 0 -> accordo +1
    # barra 4: sbil = (-4 + 4 - 6) / (10 + 20 + 10) = -0,15; ln(103/101) > 0 -> accordo -1 (divergenza)
    r = [abs(math.log(b / a)) for a, b in zip(cinque["Close"][:-1], cinque["Close"][1:])]   # |r| delle barre 1-4
    grezzo3 = 10 / (r[0] + r[1] + r[2])        # |somma delta| / somma |r| sulle barre 1-3
    grezzo4 = 6 / (r[1] + r[2] + r[3])         # sulle barre 2-4
    attese = {
        "delta": [2.0, 10.0, -4.0, 4.0, -6.0],
        "sbil_3": [np.nan, np.nan, np.nan, 0.2, -0.15],
        "accordo_3": [np.nan, np.nan, np.nan, 1.0, -1.0],
        "assorb_3": [np.nan, np.nan, np.nan, np.nan, grezzo4 / grezzo3],   # la mediana di 1 barra prima = grezzo3
        "pct_3": [np.nan, np.nan, np.nan, np.nan, 0.0],                    # 0,2 <= -0,15? no -> 0
    }
    diversi = [k for k, v in attese.items() if not _uguali(c[k], v, 1e-12)]
    check("A3. l'esempio di 5 barre, W = 3, L = 1, fatto a mano: delta, sbil, accordo, assorb, pct",
          not diversi and list(c.columns) == list(attese),
          f"assorb_3 barra 4 = {grezzo4 / grezzo3:.6f}" if not diversi else f"diversi: {diversi}\n{c.T}")

    fermi = df.copy()
    fermi[["Open", "High", "Low", "Close"]] = 100.0
    c = colonne_flusso(fermi, FINESTRE_ML, L)
    check("A4. prezzi fermi: assorb tutto NaN (somma dei |rendimenti| zero), accordo 0, sbil invariato",
          all(c[f"assorb_{w}"].isna().all() for w in FINESTRE_ML)
          and all((c[f"accordo_{w}"].dropna() == 0).all() for w in FINESTRE_ML)
          and all(_uguali(c[f"sbil_{w}"], colonne_flusso(df, FINESTRE_ML, L)[f"sbil_{w}"]) for w in FINESTRE_ML))

    c = colonne_flusso(df, FINESTRE_ML, L)
    in_range = all(c[f"sbil_{w}"].dropna().between(-1, 1).all() and c[f"pct_{w}"].dropna().between(0, 1).all()
                   and set(c[f"accordo_{w}"].dropna().unique()) <= {-1.0, 0.0, 1.0}
                   and (c[f"assorb_{w}"].dropna() > 0).all() for w in FINESTRE_ML)
    med = {w: round(float(c[f"assorb_{w}"].median()), 2) for w in FINESTRE_ML}
    check("A5. sbil fra -1 e +1, pct fra 0 e 1, accordo in {-1, 0, +1}, assorb positivo e attorno a 1",
          in_range and all(0.7 < m < 1.4 for m in med.values()), f"mediane di assorb {med}")

    colonne = ["delta"] + [f"{k}_{w}" for w in FINESTRE_ML for k in ("sbil", "accordo", "assorb", "pct")]
    prima = df.copy()
    c = colonne_flusso(df, FINESTRE_ML, L)
    check("A6. colonne nell'ordine dichiarato, stesso indice del df; il df di partenza non cambia",
          list(c.columns) == colonne and c.index.equals(df.index) and df.equals(prima))

    try:
        colonne_flusso(df.drop(columns=[COLONNA_COMPRATO]))
        errore = ""
    except ValueError as e:
        errore = str(e)
    check("A7. senza la colonna TakerBuyVolume si ferma con un errore che dice da dove leggerla",
          "leggi_volume_comprato" in errore, errore)

    check("A8. le costanti: FINESTRE_FABBRICA = (14,), FINESTRE_ML = (5, 14, 50, 200), FINESTRA_LUNGA = 200; "
          "il default della funzione e' la vista della fabbrica",
          FINESTRE_FABBRICA == (14,) and FINESTRE_ML == (5, 14, 50, 200) and FINESTRA_LUNGA == 200
          and list(colonne_flusso(df).columns) == ["delta", "sbil_14", "accordo_14", "assorb_14", "pct_14"])


# ------------------------------------------------------------ sezione B --
def sezione_b():
    print("\nB · Lookahead per troncamento")
    df = _mercato(3000, seme=2)
    soglie = soglie_di_prova(df)

    def prepara(d: pd.DataFrame) -> pd.DataFrame:
        out = pd.concat([d, colonne_flusso(d, FINESTRE_ML, L)], axis=1)
        out["trappola"] = d["Close"].shift(-1) > d["Close"]     # guarda la barra dopo
        return out

    with registro_vuoto():
        stati = registra_stati(soglie)
        reg.register_filter("TRAPPOLA", 0)(lambda d: d["trappola"])
        with contextlib.redirect_stdout(io.StringIO()):
            rep = verifica_lookahead(df, prepara=prepara, tagli_per_condizione=8, riscaldamento=500,
                                     verbose=False).set_index("nome")
    colonne = ["delta"] + [f"{k}_{w}" for w in FINESTRE_ML for k in ("sbil", "accordo", "assorb", "pct")]
    esiti = {k: rep.loc[k, "esito"] for k in colonne + stati}
    check("B1. la trappola (guarda la barra dopo) e' LOOKAHEAD: il controllo vede",
          rep.loc["TRAPPOLA", "esito"] == "LOOKAHEAD" and rep.loc["trappola", "esito"] == "LOOKAHEAD")
    check(f"B2. le {len(colonne)} colonne delle finestre 5, 14, 50, 200 e le {len(stati)} maschere degli stati: OK "
          f"su {int(rep.loc['delta', 'tagli'])} tagli",
          all(e == "OK" for e in esiti.values()), "" if all(e == "OK" for e in esiti.values()) else str(esiti))


# ------------------------------------------------------------ sezione C --
def sezione_c():
    print("\nC · Degenerazione delle maschere degli stati")
    ricerca, altro = _mercato(20000, seme=3), _mercato(20000, seme=4, inizio="2025-01-01")
    soglie = soglie_di_prova(ricerca)
    for nome, dati in (("dati delle soglie", ricerca), ("altri dati, stesse soglie", altro)):
        d = pd.concat([dati, colonne_flusso(dati, FINESTRE_FABBRICA, L)], axis=1)
        with registro_vuoto():
            stati = registra_stati(soglie)
            rep = verifica_degenerazione(d, verbose=False).set_index("nome")
        esiti = {k: (rep.loc[k, "esito"], round(float(rep.loc[k, "copertura"]), 2)) for k in stati}
        check(f"C. {nome}: i 10 stati (3 sbil, 3 pct, accordo si'/no, assorb sopra/sotto 1) tutti OK",
              all(e == "OK" for e, _ in esiti.values()), str({k: v[1] for k, v in esiti.items()}))


# ------------------------------------------------------------ sezione D --
def sezione_d():
    print("\nD · Buchi e comprato mancante")
    pieno = _mercato(1500, seme=5)
    tolte = list(range(700, 710))
    bucato = pieno.drop(pieno.index[tolte])
    c = colonne_flusso(bucato, FINESTRE_ML, L)
    dopo = np.arange(len(bucato)) - 700                    # 0 sulla prima barra dopo il buco
    ok_nan = True
    for w in FINESTRE_ML:
        for col, portata in ((f"sbil_{w}", w), (f"accordo_{w}", w), (f"assorb_{w}", L + w), (f"pct_{w}", L + w)):
            nan = c[col].isna().to_numpy()
            ok_nan &= bool(nan[(dopo >= 0) & (dopo < portata)].all() and not nan[dopo >= portata].any())
    check("D1. barre tolte: NaN esattamente sulle W barre dopo il buco (L + W per assorb e pct), poi valori",
          ok_nan)
    solo_prima = colonne_flusso(pieno.iloc[:700], FINESTRE_ML, L)
    solo_dopo = colonne_flusso(bucato.iloc[700:], FINESTRE_ML, L)
    check("D2. prima del buco i valori della serie troncata (al bit); dopo, quelli del pezzo dopo il buco da solo "
          "(entro gli arrotondamenti della somma mobile, 1e-9): nessuna finestra attraversa il buco",
          all(_uguali(c[k].iloc[:700], solo_prima[k]) and _uguali(c[k].iloc[700:], solo_dopo[k], 1e-9)
              for k in c.columns))
    check("D3. sulla serie senza buchi solo le prime W barre (L + W) sono NaN",
          all(colonne_flusso(pieno, FINESTRE_ML, L)[f"{k}_{w}"].isna().sum() == (w if k in ("sbil", "accordo")
                                                                                 else L + w)
              for w in FINESTRE_ML for k in ("sbil", "accordo", "assorb", "pct")))

    manca = pieno.copy()
    m = 900
    manca.iloc[m, manca.columns.get_loc(COLONNA_COMPRATO)] = np.nan
    a, b = colonne_flusso(manca, FINESTRE_ML, L), colonne_flusso(pieno, FINESTRE_ML, L)
    pos = np.arange(len(pieno)) - m
    ok = bool(np.isnan(a["delta"].iloc[m])) and _uguali(a["delta"].drop(a.index[m]), b["delta"].drop(b.index[m]))
    for w in FINESTRE_ML:
        for col, portata in ((f"sbil_{w}", w), (f"accordo_{w}", w), (f"assorb_{w}", L + w), (f"pct_{w}", L + w)):
            dentro = (pos >= 0) & (pos < portata)
            ok &= bool(a[col][dentro].isna().all() and _uguali(a[col][~dentro], b[col][~dentro], 1e-9))
    check("D4. comprato mancante su una barra: NaN sulle W barre che la contengono (L + W per assorb e pct), "
          "tutte le altre come senza (entro 1e-9)", ok)


# ------------------------------------------------------------ sezione E --
def sezione_e():
    print("\nE · Senza unita'")
    df = _mercato(3000, seme=6)
    x10 = df.copy()
    x10[["Open", "High", "Low", "Close"]] *= 10
    x10[["Volume", COLONNA_COMPRATO]] *= 10
    a, b = colonne_flusso(df, FINESTRE_ML, L), colonne_flusso(x10, FINESTRE_ML, L)
    senza = [f"{k}_{w}" for w in FINESTRE_ML for k in ("sbil", "accordo", "assorb", "pct")]
    diversi = [k for k in senza if not _uguali(a[k], b[k], 1e-9)]
    check("E1. prezzi x 10 e volumi x 10: stesse sbil, accordo, assorb, pct sulle quattro finestre",
          not diversi, str(diversi))
    check("E2. delta e' nella moneta base: x 10", _uguali(b["delta"], 10 * a["delta"], 1e-9))


# ------------------------------------------------------------ sezione F --
def sezione_f():
    print("\nF · Identita' di tutto il resto e strada dal CSV")
    df = _mercato(3000, seme=7)
    nomi = {"delta"} | {f"{k}_{w}" for w in FINESTRE_ML for k in ("sbil", "accordo", "assorb", "pct")}
    con = aggiungi_indicatori(df)
    senza = aggiungi_indicatori(df.drop(columns=[COLONNA_COMPRATO]))
    check("F1. aggiungi_indicatori non ha le colonne di flusso (ne' COLONNE_INDICATORI)",
          not (nomi & set(con.columns)) and not (nomi & set(COLONNE_INDICATORI)))
    check("F2. aggiungi_indicatori non cambia in nessun numero con la colonna TakerBuyVolume nel df",
          con.drop(columns=[COLONNA_COMPRATO]).equals(senza))

    with tempfile.TemporaryDirectory() as cartella:
        f = os.path.join(cartella, "BINANCE_PERP_BTCUSDT_M15.csv")
        scritto = df.copy()
        scritto.index = scritto.index.tz_localize(None)
        scritto.index.name = "Date"
        scritto.to_csv(f)
        letto = leggi_csv(f)
        letto[COLONNA_COMPRATO] = leggi_volume_comprato(f)
        check("F3. dal CSV: leggi_csv senza la colonna, leggi_volume_comprato la aggiunge, colonne_flusso uguale "
              "a quella sui dati di partenza",
              COLONNA_COMPRATO not in leggi_csv(f).columns
              and all(_uguali(colonne_flusso(letto, FINESTRE_ML, L)[k], colonne_flusso(df, FINESTRE_ML, L)[k], 1e-9)
                      for k in nomi))


def esegui() -> int:
    print("=" * 70)
    print("test_flusso · le colonne di flusso (docs/87 §3)")
    print("=" * 70)
    sezione_a()
    sezione_b()
    sezione_c()
    sezione_d()
    sezione_e()
    sezione_f()
    print("\n" + "=" * 70)
    ok, tot = sum(ESITI), len(ESITI)
    print(f"RISULTATO: {ok}/{tot} test superati  (pandas {pd.__version__})")
    print("=" * 70)
    return 0 if ok == tot else 1


if __name__ == "__main__":
    sys.exit(esegui())
