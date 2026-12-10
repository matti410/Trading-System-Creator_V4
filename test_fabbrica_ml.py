"""
Suite di collaudo del ML della fabbrica (docs/89 §3 passi 12–16, §5, lavoro B): casi, feature, modello, percentile,
decili, segnali, cella 6, cassaforte, MM e stress, schede.

Si lancia da terminale, dalla cartella del progetto:

    python test_fabbrica_ml.py

Solo dati sintetici (engine/fabbrica/sintetici.py: due perpetual Binance H1 con il volume comprato e il funding), scritti
in cartelle temporanee: non servono i file in dati/, MetaTrader 5 o internet. I collaudi sui dati veri stanno fuori dal
repo (docs/89 §5) e si riportano nella PR. Stampa una riga per collaudo e alla fine «RISULTATO: n/n test superati».
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import tempfile
import time
import warnings
from types import SimpleNamespace

import matplotlib
import numpy as np
import pandas as pd

from engine import vetrina_fabbrica as vf
from engine.fabbrica import ml, registro, sintetici
from engine.fabbrica.blocchi import blocchi_da_config
from engine.fabbrica.config import config_standard, soglie_flusso
from engine.fabbrica.dati import Confini, carica_pezzi, imposta_mercato_crypto, indicatori_fabbrica
from engine.fabbrica.ricerca import lancia
from engine.fabbrica.schede import leggi_scheda, regole_in_parole, trade_da_scheda
from engine.fabbrica.selezione import pezzo_selezione, valutatore_lista
from engine.indicatori import FINESTRE_ML

warnings.simplefilter("ignore")
matplotlib.use("Agg")

BTC, ETH = "BINANCE_PERP_BTCUSDT", "BINANCE_PERP_ETHUSDT"
MONETE = [BTC, ETH]
DATA = "20260101"
ORA_FISSA = "2026-01-01T00:00:00+00:00"
CONFINI = {"inizio": "2024-01-01 00:00", "ricerca_ore": 6000, "selezione_ore": 4000, "cassaforte_ore": 1500}
TRIGGER = ["DONCHIAN", "E5", "RSI_RIENTRO"]
FILTRI = ("F3_VOLUME_ABOVE_AVG", "TREND_CONTEXT", "F2_MID_VOLATILITY", "ATR_RELATIVO")
H = 12
ESITI: list[bool] = []


def check(nome: str, ok: bool, dettaglio: str = "") -> None:
    ESITI.append(bool(ok))
    print(f"[{'OK ' if ok else 'KO '}] {nome}" + (f"  ({dettaglio})" if dettaglio else ""))


def errore(funzione, tipo=Exception, testo: str | None = None) -> bool:
    try:
        funzione()
    except tipo as e:
        return testo is None or testo in str(e)
    return False


def _zitto(funzione, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()):
        return funzione(*a, **k)


def _parlato(funzione, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        out = funzione(*a, **k)
    return out, buf.getvalue()


def _scrivi_dati(cartella, cambia=None):
    """I due perpetual inventati; `cambia` = (da, a) le date fra cui i prezzi si cambiano (moltiplicati per 1,07)."""
    n = int(sum(v for k, v in CONFINI.items() if k != "inizio")) + 100
    for m, seme, prezzo in ((BTC, 5, 30_000.0), (ETH, 6, 2_000.0)):
        df = sintetici.mercato_piantato(n, seme=seme, minuti=60, inizio="2024-01-01", prezzo=prezzo)
        if cambia is not None:
            dentro = (df.index >= pd.Timestamp(cambia[0])) & (df.index < pd.Timestamp(cambia[1]))
            df.loc[dentro, ["Open", "High", "Low", "Close"]] *= 1.07
        sintetici.scrivi_storico(cartella, m, "H1", df, seme=seme)
        sintetici.scrivi_funding(cartella, m, df, seme=seme)


def _config(cartella):
    """La config della ricerca: confini del flusso dal pezzo di ricerca, pochi blocchi, il portafoglio dei 3 trigger."""
    pezzi = carica_pezzi(MONETE, "H1", Confini.da_config(CONFINI), cartella)
    imposta_mercato_crypto()
    flusso = soglie_flusso({m: indicatori_fabbrica(pezzi[m].ricerca) for m in MONETE})
    cfg = config_standard(MONETE, "H1", processi=1, confini=dict(CONFINI), flusso=flusso,
                          portafoglio={"long": TRIGGER, "short": TRIGGER}, durata={"long": H, "short": H})
    tenuti = (*TRIGGER, *FILTRI, "X0")
    cfg["blocchi"] = {k: v for k, v in cfg["blocchi"].items() if k in tenuti or k.startswith("FLUSSO_")}
    cfg["qualita_1"]["trade_min"] = 30
    cfg["budget"].update({"teorie_turno_2": 3, "teorie_passo_2": 3, "totale": 100_000})
    return cfg, pezzi


def _vl_ricerca(cfg, pezzi):
    p = {m: SimpleNamespace(df=indicatori_fabbrica(pezzi[m].ricerca), inizio=0, costi=pezzi[m].costi("ricerca"))
         for m in MONETE}
    return valutatore_lista(cfg, p)


def esegui() -> int:
    t0 = time.perf_counter()
    registro_adesso = registro.adesso
    registro.adesso = lambda: ORA_FISSA
    try:
        with tempfile.TemporaryDirectory() as radice:
            A = os.path.join(radice, "A")
            _scrivi_dati(A)
            cfg, pezzi = _config(A)
            _funzioni()
            vl = _casi_e_feature(cfg, pezzi)
            _modello(radice, cfg, pezzi, vl)
            _giro(A, cfg)
    finally:
        registro.adesso = registro_adesso
        registro.imposta_macchina(None)
    print("\n" + "=" * 70)
    print(f"Durata: {time.perf_counter() - t0:.0f} s")
    ok, tot = sum(ESITI), len(ESITI)
    print(f"RISULTATO: {ok}/{tot} test superati  (pandas {pd.__version__})")
    return 0 if ok == tot else 1


# ------------------------------------------------------------------ le funzioni da sole
def _funzioni():
    print("Percentile, decili e buy & hold (docs/89 §3 passo 15, D5, D10)")
    rng = np.random.default_rng(3)
    barre = np.sort(rng.integers(0, 900, 1500))
    p = rng.random(1500)
    perc = ml.percentile_rolling(p, barre, 500)
    atteso = np.full(len(p), np.nan)
    for i in range(len(p)):
        prima = np.flatnonzero(barre < barre[i])
        if len(prima) >= 500:
            w = p[prima[-500:]]
            atteso[i] = 100.0 * (w <= p[i]).sum() / 500
    primo = int(np.flatnonzero(np.isfinite(perc))[0])
    check("1. il percentile di un caso = la quota delle 500 probabilità dei casi con barra precedente non più alte della "
          "sua (rifatto caso per caso); vuoto finché la finestra non è piena; due casi della stessa barra non si vedono",
          np.array_equal(perc, atteso, equal_nan=True) and np.isnan(perc[:500]).all()
          and (barre[primo] > barre[primo - 500 - 1] if primo > 500 else True), f"primo percentile al caso {primo}")
    futuro = p.copy()
    futuro[1200:] = rng.random(300)
    perc_f = ml.percentile_rolling(futuro, barre, 500)
    taglio = int(np.searchsorted(barre, barre[1200]))
    check("2. cambiando le probabilità future i percentili passati non cambiano",
          np.array_equal(perc[:taglio], perc_f[:taglio], equal_nan=True))
    netto = rng.normal(size=1500)
    netto[::7] = np.nan
    t = ml.tabella_decili(perc, netto, netto * 30)
    ok = np.isfinite(perc) & np.isfinite(netto)
    d = ml.decile(np.array([0.0, 9.8, 10.0, 69.8, 70.0, 99.8, 100.0]))
    check("3. la tabella dei 10 decili: le righe sommano ai casi con un percentile e un netto; i bordi (10 → decile 2, "
          "100 → decile 10)", list(t["decile"]) == list(range(1, 11)) and int(t["casi"].sum()) == int(ok.sum())
          and list(d) == [1, 1, 2, 7, 8, 10, 10])
    check("4. percentile con i casi non in ordine di barra: errore",
          errore(lambda: ml.percentile_rolling([0.1, 0.2], [5, 3]), ValueError, "ordine"))
    df = pd.DataFrame({"Close": [100.0, 110.0, 121.0]})
    bh = ml.buy_and_hold({BTC: df, ETH: df.assign(Close=[10.0, 9.0, 8.0])})
    check("5. il buy & hold: dalla prima all'ultima chiusura, in bp, per moneta più la media",
          list(bh["moneta"]) == [BTC, ETH, "media"] and np.allclose(bh["rendimento_bp"], [2100.0, -2000.0, 50.0]))


# ------------------------------------------------------------------ casi e feature
def _casi_e_feature(cfg, pezzi):
    print("\nI casi e le feature (docs/89 §3 passi 12–13)")
    vl = _vl_ricerca(cfg, pezzi)
    diversi = tot = 0
    for trig in TRIGGER:
        for lato in (1, -1):
            s = ml.strategia_evento(vl.per_moneta[BTC].blocchi, trig, lato, H)
            for m in MONETE:
                v = vl.per_moneta[m]
                eb, ep, netti = v.netti(s)
                lt, eb2, xb, ep2, xp = v.trade(s)
                b, e1, x1, p1, q1 = v.trade_per_evento(s, eb - 1)
                tot += len(eb)
                diversi += int((~((e1 == eb2) & (x1 == xb) & (p1 == ep2) & (q1 == xp))).sum())
    check("6. il trade di ogni evento da solo (Valutatore.trade_per_evento) = il trade del motore, al bit, su tutti i "
          "trade che il motore fa davvero", tot > 500 and diversi == 0, f"{tot} trade, {diversi} diversi")
    c = ml.casi(vl, TRIGGER, 1, H)
    netti_ok = True
    for m in MONETE:
        for trig in TRIGGER:
            s = ml.strategia_evento(vl.per_moneta[m].blocchi, trig, 1, H)
            v = vl.per_moneta[m]
            eb, ep, netti = v.netti(s)
            atr = vl.atr[m][eb - 1]
            x = pd.Series(netti * v.costi.pip / atr, index=eb - 1)
            sotto = c[(c["moneta"] == m) & (c["trigger"] == trig)].set_index("barra")
            comuni = x.index.intersection(sotto.index)
            netti_ok &= len(comuni) > 0 and np.array_equal(sotto.loc[comuni, "netto_atr"].to_numpy(),
                                                            x.loc[comuni].to_numpy())
    ultima = max(pezzi[m].ricerca.index[-1] for m in MONETE)
    doppie = c.duplicated(["moneta", "barra"], keep=False)
    check("7. l'etichetta di un caso = il netto in ATR del trade del motore (stessi costi, funding compreso), al bit; due "
          "trigger sulla stessa barra = due casi; nessuna uscita oltre l'ultima barra della ricerca; un trade che non si "
          "chiude nel pezzo ha il netto vuoto",
          netti_ok and doppie.any() and c["data_uscita"].max() <= ultima
          and c.loc[c["data_uscita"].isna(), "netto_atr"].isna().all() and c["netto_atr"].notna().sum() > 0,
          f"{len(c)} casi long, {int(doppie.sum())} su barre con due trigger")
    check("8. i casi sono in ordine di barra sull'orologio comune, le monete insieme",
          (np.diff(c["pos"].to_numpy()) >= 0).all() and set(c["moneta"]) == set(MONETE))
    filtri = ml.filtri_ml(blocchi_da_config(cfg))
    X, nomi = ml.feature(vl, c, filtri, TRIGGER)
    flusso = [f"{x}_{w}" for w in FINESTRE_ML for x in ("sbil", "accordo", "assorb", "pct")]
    check("9. le feature: i filtri della config sì/no, il trigger, le 16 colonne di flusso continue",
          nomi == [*filtri, "trigger", *flusso] and X.shape == (len(c), len(filtri) + 17)
          and len([f for f in filtri if f.startswith("FLUSSO_")]) == 10,
          f"{len(nomi)} feature")
    # per data: rifatte dal file grezzo, ognuna alla data del suo caso
    rng = np.random.default_rng(0)
    scelti = rng.choice(len(c), size=100, replace=False)
    uguali = True
    for i in scelti:
        m, data = c.at[i, "moneta"], c.at[i, "data"]
        grezzo = pezzi[m].ricerca
        df = indicatori_fabbrica(grezzo)
        riga = df.index.get_loc(data)
        for j, f in enumerate(filtri):
            b = vl.per_moneta[m].blocchi[f]
            from engine.fabbrica.cache import Cache
            k = Cache(df, 200)
            uguali &= float(b.maschera(k, 1, b.centrali() if b.parametri else None)[riga]) == X[i, j]
        uguali &= float(TRIGGER.index(c.at[i, "trigger"])) == X[i, len(filtri)]
        for j, col in enumerate(flusso):
            a, b = df.at[data, col], X[i, len(filtri) + 1 + j]
            uguali &= (np.isnan(a) and np.isnan(b)) or a == b
    spostato = X.copy()
    spostato[:, len(filtri) + 1:] = np.roll(spostato[:, len(filtri) + 1:], 1, axis=0)
    check("10. per 100 casi presi a caso ogni feature è quella rifatta dal file grezzo alla stessa data (e le colonne di "
          "flusso spostate di un caso non lo sono)", uguali and not np.array_equal(spostato, X, equal_nan=True))
    return vl


# ------------------------------------------------------------------ il modello
def _modello(radice, cfg, pezzi, vl):
    print("\nIl modello (docs/89 §3 passo 14, D4)")
    dati = ml.costruisci(cfg, pezzi, "x")
    dati2 = ml.costruisci(cfg, pezzi, "x")
    mod = dati["modelli"]["long"]
    check("11. un modello per lato, sui soli casi della ricerca con il trade chiuso: stessi dati e seme = stesso modello",
          set(dati["modelli"]) == {"long", "short"} and dati == dati2
          and mod["casi_addestramento"] < mod["casi_ricerca"]
          and pd.Timestamp(mod["uscita_piu_tarda"]) <= pezzi[BTC].ricerca.index[-1],
          f"long {mod['casi_addestramento']} casi, short {dati['modelli']['short']['casi_addestramento']}")
    d = os.path.join(radice, "ml")
    os.makedirs(d)
    ml.scrivi(d, dati)
    letto = ml.leggi(d)
    c = ml.casi(vl, TRIGGER, 1, H)
    X, _ = ml.feature(vl, c, mod["filtri"], TRIGGER)
    ml._booster.cache_clear()
    p1 = ml.probabilita(mod["testo"], X)
    ml._booster.cache_clear()
    p2 = ml.probabilita(letto["modelli"]["long"]["testo"], X)
    check("12. riletto da ml.json dà le stesse probabilità, al bit", letto == dati and np.array_equal(p1, p2))
    with open(os.path.join(d, ml.FILE_ML), encoding="utf-8") as f:
        testo = f.read()
    with open(os.path.join(d, ml.FILE_ML), "w", encoding="utf-8") as f:
        f.write(testo.replace('"durata":12', '"durata":13', 1))
    check("13. un ml.json toccato a mano (il modello non torna dalla sua impronta): errore",
          errore(lambda: ml.leggi(d), ValueError, "toccato"))
    # su dati inventati la feature che decide il guadagno: il modello la trova
    rng = np.random.default_rng(1)
    Xi = rng.normal(size=(6000, 5))
    yi = np.where(Xi[:, 2] > 0, 1.0, -1.0) * rng.uniform(0.5, 1.5, 6000) + rng.normal(scale=0.3, size=6000)
    testo_i = ml.addestra(Xi, yi, 0, [f"x{i}" for i in range(5)])
    import lightgbm as lgb
    imp = lgb.Booster(model_str=testo_i).feature_importance("gain")
    pi = ml.probabilita(testo_i, Xi)
    check("14. su dati inventati con una feature che decide il guadagno, il modello la trova (la più importante; "
          "probabilità alte dove la feature è alta)", int(np.argmax(imp)) == 2
          and pi[Xi[:, 2] > 0.5].mean() > 0.7 > 0.3 > pi[Xi[:, 2] < -0.5].mean())
    # cambiando la selezione il modello non cambia
    B = os.path.join(radice, "B")
    limiti = Confini.da_config(CONFINI).limiti()
    _scrivi_dati(B, cambia=(limiti["selezione"][0], limiti["cassaforte"][1]))
    pezzi_b = carica_pezzi(MONETE, "H1", Confini.da_config(CONFINI), B)
    dati_b = ml.costruisci(cfg, pezzi_b, "x")
    check("15. cambiando le barre della selezione (e della cassaforte) il modello è identico",
          pezzi_b[BTC].impronte["selezione"] != pezzi[BTC].impronte["selezione"] and dati_b == dati)
    shutil.rmtree(B)


# ------------------------------------------------------------------ il giro: ricerca, cella 6, cassaforte, MM, schede
def _giro(A, cfg):
    print("\nIl giro: ricerca, 6 · Il ML, 7 · cassaforte, 8 · MM, 9 · schede (docs/89 §3 passi 15–16)")
    r = _zitto(lancia, cfg, A, verbose=False, data=DATA)
    n_fabbrica = len(vf.numerate(r))
    prove_prima = len(registro.FileProve(r.cartella))
    check("16. senza la cella 6 una ricerca non ha strategie ML, e la 5 non cambia",
          ml.leggi(r.cartella) is None and r.finita)
    e1, testo = _parlato(vf.ml, r)
    dati = ml.leggi(r.cartella)
    check("17. la cella 6 senza soglie: addestra e salva ml.json, mostra i 10 decili per lato, nessuna strategia, "
          "nessuna prova; l'avvertenza sulla soglia",
          dati is not None and set(e1["decili"]) == {"long", "short"} and not dati["strategie"]
          and len(registro.FileProve(r.cartella)) == prove_prima and "Il giudizio è la cassaforte" in testo
          and all(int(t["casi"].sum()) > 0 for t in e1["decili"].values()))
    e2, testo = _parlato(vf.ml, r, soglia_long=70, soglia_short="60")
    num = vf.numerate(r)
    ml_righe = num[num["teoria"].str.contains(r"\|ML\|")]
    check("18. con le soglie: una strategia long e una short, con i numeri dopo quelli della 5 (che non cambiano), una "
          "prova ciascuna (pezzo selezione)",
          list(ml_righe["numero"]) == [n_fabbrica + 1, n_fabbrica + 2] and list(ml_righe["lato"]) == ["long", "short"]
          and len(registro.FileProve(r.cartella)) == prove_prima + 2
          and list(num["numero"][:n_fabbrica]) == list(range(1, n_fabbrica + 1))
          and (ml_righe["trade"] > 0).all(), f"numeri {list(ml_righe['numero'])}")
    _zitto(vf.ml, r, soglia_long=70)
    check("19. rilanciata con la stessa soglia: niente di nuovo (stessa strategia, nessuna prova in più)",
          len(vf.numerate(r)) == n_fabbrica + 2 and len(registro.FileProve(r.cartella)) == prove_prima + 2)
    # i trade della strategia ML in selezione: solo dopo i primi 500 casi, e la soglia 0 entra su ogni caso con percentile
    config = vf._config_ricerca(r)
    pezzi = carica_pezzi(MONETE, "H1", Confini.da_config(CONFINI), A)
    s70 = ml.strategia(dati, config, 1, 70)
    s0 = ml.strategia(dati, config, 1, 0)
    cfg_ml = ml.config_con_ml(config, dati, [70, 0])
    vl = valutatore_lista(cfg_ml, {m: pezzo_selezione(pezzi[m]) for m in MONETE})
    inizio = ml.inizio_selezione(config)
    c = ml.valuta_casi(vl, dati["modelli"]["long"], inizio)
    seg = ml.metti_segnali(vl, cfg_ml, [s70, s0], inizio)
    con_p = c[np.isfinite(c["percentile"])]
    tutte0 = {m: set(con_p[con_p["moneta"] == m]["barra"]) for m in MONETE}
    vere0 = {m: set(np.flatnonzero(seg[ml.chiave(s0)][m].to_numpy())) for m in MONETE}
    primi = c.iloc[:500]
    entrate70 = {m: set(np.flatnonzero(seg[ml.chiave(s70)][m].to_numpy())) for m in MONETE}
    nei_primi = any(b in entrate70[m] and not ((con_p["moneta"] == m) & (con_p["barra"] == b)).any()
                    for m, b in zip(primi["moneta"], primi["barra"]))
    check("20. nessun ingresso nei primi 500 casi della selezione; con soglia 0 si entra su tutti i casi che hanno un "
          "percentile; la tabella sulla selezione", vere0 == tutte0 and not nei_primi and len(c) > 500
          and np.isnan(c["percentile"].to_numpy()[:500]).all())
    tabella = vf.numerate(r).set_index("id_strategia")
    m70 = vl.valuta(s70)
    riga = tabella.loc[ml.riga_strategia(s70, m70, config)["id_strategia"]]
    check("21. i numeri della strategia ML nella tabella = quelli del valutatore con i suoi sì/no (trade veri del motore, "
          "uno alla volta per moneta)", riga["trade"] == m70.trade and riga["ev_atr"] == m70.ev_atr and riga["t"] == m70.t)
    check("22. il blocco ML senza i sì/no calcolati: errore che dice cosa fare",
          errore(lambda: valutatore_lista(cfg_ml, {m: pezzo_selezione(pezzi[m]) for m in MONETE}).valuta(s70),
                 ValueError, "ml.metti_segnali"))
    regole = regole_in_parole(s70, "H1")["righe"]
    check("23. la regola ML in parole", "modello ML" in regole[0] and "70° percentile" in regole[0]
          and regole[1] == "Nessun filtro.")
    # la cassaforte: entrano le due ML e una della fabbrica, se c'è
    numeri = ", ".join(str(x) for x in ml_righe["numero"])
    c7, testo7 = _parlato(vf.cassaforte, r, numeri)
    ids_ml = list(ml_righe["id_strategia"])
    t_ml = c7.tabella.set_index("id_strategia").loc[ids_ml]
    check("24. 7 · la cassaforte accetta i numeri delle strategie ML: sigillo nel registro, decide l'EV netto sopra zero "
          "(10/12, decisione B; il t solo da leggere), una prova ciascuna; accanto il buy & hold per moneta e la media",
          set(ids_ml) <= set(c7.tabella["id_strategia"]) and all(len(c7.trade[i]) == 2 for i in ids_ml)
          and (t_ml["esito"] == np.where(t_ml["ev_atr"] > 0, "passa", "non passa")).all()
          and "buy & hold" in testo7 and "media" in testo7 and len(registro.FileProve(r.cartella)) == prove_prima + 4)
    # i percentili della selezione sono gli stessi sul pezzo di selezione e su quello di cassaforte; l'ultima barra della
    # selezione no: sul suo pezzo il motore la toglie sempre (non c'è la barra dopo per entrare), sulla cassaforte no
    k = ml.chiave(s70)
    stessi = all(np.array_equal(c7.segnali_ml[ids_ml[0]][m].loc[seg[k][m].index[:-1]].to_numpy(),
                                seg[k][m].to_numpy()[:-1]) for m in MONETE)
    check("25. i sì/no del ML sulla selezione sono gli stessi calcolati sul pezzo di selezione e su quello di cassaforte "
          "(la finestra continua dalla selezione; tranne l'ultima barra della selezione, dove non si entra)", stessi)
    c7b = _zitto(vf.cassaforte, r, str(ml_righe["numero"].iloc[0]))
    check("26. una strategia ML rientra in cassaforte (nessun blocco a un secondo ingresso): stessi trade",
          all(c7b.trade[ids_ml[0]][m].equals(c7.trade[ids_ml[0]][m]) for m in MONETE))
    # 8 · MM e stress sulla strategia ML
    esito8 = _zitto(vf.mm_e_stress, r, int(ml_righe["numero"].iloc[0]), simulazioni=200, simulazioni_stress=500)
    with __import__("engine.fabbrica.sessione", fromlist=["sessioni"]).sessioni(c7, ids_ml[0]) as ss:
        is_ok = all(len(s.trades_is) > 0 and (pd.DatetimeIndex(s.trades_is["EntryTime"])
                                               >= inizio).all() for s in ss.values())
    check("27. 8 · MM e stress test sulla strategia ML come sulla fabbrica; i trade in-sample del ML sono tutti nella "
          "selezione (sulla ricerca non si entra)", esito8["mm"] is not None and is_ok
          and os.path.exists(esito8["percorso"]))
    # 9 · le schede, e gli stessi trade dalla sola scheda
    fatte = _zitto(vf.schede, r)
    js = [j for _, j in fatte if os.path.basename(j)[:-5] == ids_ml[0]][0]
    sc = leggi_scheda(js)
    rifatti = trade_da_scheda(sc, A)
    with __import__("engine.fabbrica.sessione", fromlist=["sessioni"]).sessioni(c7, ids_ml[0]) as ss:
        ins = {m: s.trades_is for m, s in ss.items()}
    with open(js[:-5] + ".md", encoding="utf-8") as f:
        md = f.read()
    check("28. 9 · la scheda ML porta dentro il modello e dalla sola scheda si rifanno gli stessi trade, al bit "
          "(in-sample e cassaforte); nel .md la regola ML, il modello e il buy & hold",
          sc["ml"]["impronta"] in sc["config_strategia"]["ml"]
          and all(rifatti["cassaforte"][m].equals(c7.trade[ids_ml[0]][m]) for m in MONETE)
          and all(rifatti["in_sample"][m].equals(ins[m]) for m in MONETE)
          and "Modello ML" in md and "buy & hold" in md and sc["esiti"][0]["passo"] == "ML in selezione")
    check("29. soglia fuori da 0–100 o non un numero: errore", errore(lambda: _zitto(vf.ml, r, soglia_long=120))
          and errore(lambda: _zitto(vf.ml, r, soglia_long="settanta")))


if __name__ == "__main__":
    raise SystemExit(esegui())
