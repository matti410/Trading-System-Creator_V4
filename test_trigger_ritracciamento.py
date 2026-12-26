"""
Suite di collaudo dei trigger di ritracciamento E53, E54, E55 e del filtro F41_ADX_BELOW (docs/108, 25/12/2026).

Cosa verifica
-------------
A  uguali, barra per barra, a una riscrittura indipendente con un ciclo semplice;
B  nessuno sguardo al futuro: tagliando i dati, i segnali prima del taglio non cambiano; verifica_lookahead e
   verifica_degenerazione OK;
C  finestra di 4.000 barre del bot e storico intero: gli stessi valori al bit, gli stessi segnali;
D  long e short speculari su prezzi ribaltati;
E  eventi, finestra non piena, deviazione zero, NaN;
F  i blocchi: config standard da M1 a D1, F1 e F41 mai insieme, la frase della scheda, la colonna del ML.

Come si lancia (dalla cartella del progetto):  python test_trigger_ritracciamento.py
Non serve la rete ne' i dati veri. Alla fine stampa «RISULTATO: N/N test superati».
"""
from __future__ import annotations

import contextlib
import io
import sys

import numpy as np
import pandas as pd

import entry_long as EL
import entry_short as ES
import filter_conditions as FC
from bot.segnali import inizio_finestra
from engine import indicatori as ind
from engine import registry as reg
from engine.quarantena import imposta_rollover

ESITI: list[bool] = []
TRIGGER = {
    ("E53", 1): ("E53_RITRACCIAMENTO_TREND_GIU", EL.entry_ritracciamento_trend_giu),
    ("E53", -1): ("E53_SHORT_RITRACCIAMENTO_TREND_SU", ES.entry_short_ritracciamento_trend_su),
    ("E54", 1): ("E54_CANALE_REGRESSIONE_TREND_GIU", EL.entry_canale_regressione_trend_giu),
    ("E54", -1): ("E54_SHORT_CANALE_REGRESSIONE_TREND_SU", ES.entry_short_canale_regressione_trend_su),
    ("E55", 1): ("E55_CANALE_REGRESSIONE_PIATTO_GIU", EL.entry_canale_regressione_piatto_giu),
    ("E55", -1): ("E55_SHORT_CANALE_REGRESSIONE_PIATTO_SU", ES.entry_short_canale_regressione_piatto_su),
}


def check(nome, condizione, dettaglio=""):
    ESITI.append(bool(condizione))
    print(f"  [{'OK' if condizione else 'FALLITO'}] {nome}" + (f"  ({dettaglio})" if dettaglio else ""), flush=True)


def muto(f, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()):
        return f(*a, **k)


def mercato(n: int, seme: int = 0) -> pd.DataFrame:
    """Barre M15 inventate, con code grasse e un richiamo verso 100: tutti e sei i trigger trovano i loro casi."""
    rng = np.random.default_rng(seme)
    r = rng.standard_t(3, n) * 0.04
    c = np.empty(n)
    c[0] = 100.0
    for i in range(1, n):
        c[i] = c[i - 1] + r[i] - 0.004 * (c[i - 1] - 100.0)
    c = np.round(c, 3)
    o = np.r_[c[0], c[:-1]]
    m = np.abs(rng.normal(0, 0.03, (2, n)))
    idx = pd.date_range("2024-01-01", periods=n, freq="15min", tz="UTC")
    return pd.DataFrame({"Open": o, "High": np.maximum(o, c) + m[0], "Low": np.minimum(o, c) - m[1], "Close": c,
                         "Volume": rng.integers(100, 1000, n).astype(float)}, index=idx)


# ------------------------------------------------------- la riscrittura --
def stato_a_mano(c: np.ndarray, i: int, idea: str, lato: int) -> bool:
    """La condizione della barra i con le funzioni di numpy, dalla tabella dell'incarico (docs/108 §2)."""
    n = {"E53": 20, "E54": 48, "E55": 480}[idea]
    if i + 1 < (1920 if idea == "E53" else n):
        return False
    w = c[i - n + 1: i + 1]
    if idea == "E53":
        media, dev = np.mean(w), np.std(w, ddof=1)
        lunga = np.mean(c[i - 1919: i + 1])
        return bool(c[i] < media - 3 * dev and c[i] > lunga) if lato == 1 else \
            bool(c[i] > media + 3 * dev and c[i] < lunga)
    x = np.arange(n, dtype=float)
    b, a = np.linalg.lstsq(np.column_stack([x, np.ones(n)]), w, rcond=None)[0]
    retta = a + b * x
    dev = np.sqrt(np.sum((w - retta) ** 2) / (n - 2))
    r2 = np.corrcoef(x, w)[0, 1] ** 2
    if idea == "E54":
        return bool(c[i] < retta[-1] - 2.5 * dev and b > 0) if lato == 1 else \
            bool(c[i] > retta[-1] + 2.5 * dev and b < 0)
    return bool(c[i] < retta[-1] - 2 * dev and r2 < 0.3) if lato == 1 else \
        bool(c[i] > retta[-1] + 2 * dev and r2 < 0.3)


def eventi_a_mano(c: np.ndarray, idea: str, lato: int) -> np.ndarray:
    prima, out = False, np.zeros(len(c), dtype=bool)
    for i in range(len(c)):
        ora = stato_a_mano(c, i, idea, lato)
        out[i] = ora and not prima
        prima = ora
    return out


def sezione_a(d: pd.DataFrame, con_ind: pd.DataFrame):
    print("\nA · Uguali a una riscrittura indipendente, barra per barra")
    c = d["Close"].to_numpy()
    for (idea, lato), (nome, f) in TRIGGER.items():
        mio, mano = f(d).to_numpy(), eventi_a_mano(c, idea, lato)
        check(f"A. {nome}", np.array_equal(mio, mano) and mio.sum() >= 5,
              f"{int(mio.sum())} eventi su {len(d)} barre, {int((mio != mano).sum())} diversi")
    f41 = FC.filter_adx_below(con_ind).to_numpy()
    mano = np.array([bool(x < 20) for x in con_ind["adx"].tolist()])
    check("A. F41_ADX_BELOW: ADX sotto 20", np.array_equal(f41, mano) and 0 < f41.sum() < len(f41),
          f"vero sul {f41.mean():.0%} delle barre")
    f1 = FC.filter_adx_above(con_ind).to_numpy()
    check("A. F1 e F41 non sono mai veri insieme", not (f1 & f41).any())


def sezione_b(d: pd.DataFrame):
    print("\nB · Nessuno sguardo al futuro")
    from engine.collaudo_catalogo import verifica_degenerazione, verifica_lookahead
    from engine.indicatori import aggiungi_indicatori
    interi = {k: f(d) for k, (_, f) in TRIGGER.items()}
    f41 = FC.filter_adx_below(muto(aggiungi_indicatori, d))
    ok = ok_f = True
    for taglio in (2500, 3333, 4100, 5555):
        ok &= all(f(d.iloc[:taglio]).equals(interi[k].iloc[:taglio]) for k, (_, f) in TRIGGER.items())
        corto = FC.filter_adx_below(muto(aggiungi_indicatori, d.iloc[:taglio]))
        ok_f &= corto.equals(f41.loc[corto.index])
    check("B1. quattro tagli: i segnali dei sei trigger prima del taglio non cambiano", ok)
    check("B2. lo stesso per F41, con gli indicatori ricalcolati sui dati tagliati", ok_f)
    reg.clear_registry()
    for (_, lato), (nome, f) in TRIGGER.items():
        reg.register_entry(nome, direction=lato)(f)
    look = muto(verifica_lookahead, d, prepara=lambda x: x.copy(), verbose=False)
    check("B3. verifica_lookahead: OK sui sei trigger", len(look) == 6 and (look["esito"] == "OK").all(),
          str(dict(zip(look["nome"], look["esito"]))) if (look["esito"] != "OK").any() else "")
    deg = muto(verifica_degenerazione, mercato(60_000, seme=4), verbose=False)     # più barre: E53 è raro
    check("B4. verifica_degenerazione: OK sui sei trigger", len(deg) == 6 and (deg["esito"] == "OK").all(),
          str(dict(zip(deg["nome"], deg["esito"]))) if (deg["esito"] != "OK").any() else "")
    reg.clear_registry()


def sezione_c(d: pd.DataFrame):
    print("\nC · La finestra di 4.000 barre del bot e lo storico intero")
    c = d["Close"].to_numpy()
    interi = {k: f(d) for k, (_, f) in TRIGGER.items()}
    valori = {n: ind._scarto_media(c, n) for n in (20, 1920)}
    rette = {n: ind._scarto_retta(c, n) for n in (48, 480)}
    bit = segnali = True
    provate = 0
    for k in range(5000, len(d), 97):
        w = d[(d.index >= inizio_finestra(d.index, k, 4000)) & (d.index <= d.index[k])]
        cw = w["Close"].to_numpy()
        j = k - 1                                              # la barra del segnale: quella appena chiusa
        for tutto, f in ((valori, ind._scarto_media), (rette, ind._scarto_retta)):
            bit &= all(a[-2].tobytes() == b[j].tobytes() for n in tutto for a, b in zip(f(cw, n), tutto[n]))
        segnali &= all(bool(f(w).iloc[-2]) == bool(interi[x].iloc[j]) for x, (_, f) in TRIGGER.items())
        provate += 1
    check("C1. medie, rette, deviazioni, pendenza e R2 identici al bit", bit, f"{provate} finestre")
    w = d.iloc[2000:]
    pieni = all(f(w).iloc[1921:].equals(interi[x].iloc[3921:]) for x, (_, f) in TRIGGER.items())
    check("C2. gli stessi segnali: alla barra di ogni finestra, e su ogni barra partendo 2.000 barre dopo",
          segnali and pieni)


def sezione_d(d: pd.DataFrame):
    print("\nD · Long e short speculari su prezzi ribaltati")
    s = pd.DataFrame({"Open": 200 - d["Open"], "High": 200 - d["Low"], "Low": 200 - d["High"],
                      "Close": 200 - d["Close"], "Volume": d["Volume"]}, index=d.index)
    for idea in ("E53", "E54", "E55"):
        su, giu = TRIGGER[(idea, 1)][1], TRIGGER[(idea, -1)][1]
        check(f"D. {idea}: il long dell'originale è lo short del ribaltato, e viceversa",
              su(d).equals(giu(s)) and giu(d).equals(su(s)) and not (su(d) & giu(d)).any())


def sezione_e(d: pd.DataFrame):
    print("\nE · Eventi e casi limite")
    ev = {k: f(d) for k, (_, f) in TRIGGER.items()}
    check("E1. sono eventi: mai due barre di fila", not any((e & e.shift(1, fill_value=False)).any() for e in ev.values()))
    prima = {"E53": 1919, "E54": 47, "E55": 479}
    check("E2. nessun segnale con la finestra non piena; storico più corto della finestra = tutto falso",
          not any(ev[k].iloc[:prima[k[0]]].any() for k in ev)
          and not any(f(d.iloc[:prima[k[0]]]).any() for k, (_, f) in TRIGGER.items()))
    fermo = d.iloc[:2500].assign(Close=1.23457)
    retta = d.iloc[:2500].assign(Close=100 + 0.01 * np.arange(2500))
    giu = d.iloc[:2500].assign(Close=100 - 0.01 * np.arange(2500))
    check("E3. deviazione zero (prezzo fermo o retta perfetta): nessun segnale",
          not any(f(fermo).any() for _, f in TRIGGER.values())
          and not any(TRIGGER[(i, l)][1](x).any() for i in ("E54", "E55") for l in (1, -1) for x in (retta, giu)))
    buco = d.copy()
    buco.iloc[3000, buco.columns.get_loc("Close")] = np.nan
    check("E4. un Close mancante: nessun errore e nessun segnale nelle finestre che lo contengono",
          all(not f(buco).iloc[3000:3000 + {"E53": 1920, "E54": 48, "E55": 480}[k[0]]].any()
              for k, (_, f) in TRIGGER.items()))


def sezione_f():
    print("\nF · I blocchi della fabbrica")
    from engine.fabbrica.blocchi import MINUTI_TIMEFRAME, blocchi_da_config
    from engine.fabbrica.config import config_standard
    from engine.fabbrica.generatore import Teoria, teorie_turno_2
    from engine.fabbrica.ml import filtri_ml
    from engine.fabbrica.schede import TESTI_FILTRI, TESTI_TRIGGER, durata
    ok = all({"E53", "E54", "E55", "F41_ADX_BELOW"} <= set(config_standard(["BINANCE_PERP_BTCUSDT"], tf)["blocchi"])
             for tf in MINUTI_TIMEFRAME)
    check("F1. nella config standard su ogni timeframe da M1 a D1", ok)
    cfg = config_standard(["BINANCE_PERP_BTCUSDT"], "M15")
    blocchi = [b for b in blocchi_da_config(cfg) if not b.nome.startswith("G0")]
    per_nome = {b.nome: b for b in blocchi}
    check("F2. ogni blocco prende le sue due condizioni", all(
        per_nome[i]._catalogo == (TRIGGER[(i, 1)][0], TRIGGER[(i, -1)][0]) for i in ("E53", "E54", "E55"))
        and per_nome["F41_ADX_BELOW"].neutro)
    filtri = [b.nome for b in blocchi if b.tipo == "filtro"]
    tenuti = {l: ["E53", *filtri] for l in (1, -1)}
    t2 = teorie_turno_2([Teoria(l, "E53", (f,), "X0") for l in (1, -1) for f in filtri], cfg, blocchi, tenuti)
    check("F3. F1_ADX_ABOVE e F41_ADX_BELOW non stanno mai nella stessa teoria; con gli altri filtri sì",
          t2 and not any({"F1_ADX_ABOVE", "F41_ADX_BELOW"} <= set(t.filtri) for t in t2)
          and any("F41_ADX_BELOW" in t.filtri for t in t2))
    frasi = [TESTI_TRIGGER[i]({}, lambda b: durata(b, 15), l) for i in ("E53", "E54", "E55") for l in (1, -1)]
    check("F4. la frase della regola c'è, diversa per long e short",
          len(set(frasi)) == 6 and "sotto 20" in TESTI_FILTRI["F41_ADX_BELOW"]({}, lambda b: durata(b, 15), 1))
    check("F5. il filtro entra da solo fra le colonne del ML", "F41_ADX_BELOW" in filtri_ml(blocchi))


def esegui() -> int:
    print("test_trigger_ritracciamento · E53, E54, E55 e F41 (docs/108)")
    from engine.indicatori import aggiungi_indicatori
    imposta_rollover(None)
    d = mercato(9000, seme=3)
    try:
        sezione_a(d, muto(aggiungi_indicatori, d))
        sezione_b(d)
        sezione_c(d)
        sezione_d(d)
        sezione_e(d)
        sezione_f()
    finally:
        reg.clear_registry()
    ok, tot = sum(ESITI), len(ESITI)
    print(f"\nRISULTATO: {ok}/{tot} test superati")
    return 0 if ok == tot else 1


if __name__ == "__main__":
    sys.exit(esegui())
