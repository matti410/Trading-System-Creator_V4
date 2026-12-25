"""
Il ML della fabbrica (docs/89 §3 passi 12–16, decisioni di Mattia dell'08/12/2026, docs/88 §4): un modello per lato che dà
una probabilità a ogni trade dei trigger del portafoglio; si entra dove il percentile arriva alla soglia scritta da Mattia.

    dati = costruisci(config, pezzi, id_ricerca)        # casi della ricerca, feature, un LightGBM per lato
    scrivi(cartella_ricerca, dati); dati = leggi(cartella_ricerca)     # <ricerca>/ml.json, scritto una volta
    c = valuta_casi(vl, modello, inizio)                 # i casi con probabilità e percentile (cella 6)
    tabella_decili(c["percentile"], c["netto_atr"], c["netto_bp"])    # solo da leggere
    s = strategia(dati, config, lato, soglia)            # la strategia ML del lato, con la sua soglia
    cfg = config_con_ml(config, dati, [soglia])          # la config con il blocco ML (non quella della ricerca)
    metti_segnali(vl, cfg, [s], inizio)                  # i sì/no del blocco ML, su tutte le monete insieme
    vl.valuta(s)                                         # da qui la strategia ML è una strategia come le altre

- Un caso (passo 12) = un evento di un trigger del portafoglio, per lato e moneta: le regole di sempre (quarantena,
  stop noto alla barra d'ingresso, ATR noto al segnale). Due trigger sulla stessa barra = due casi (D3). L'etichetta è
  il netto vero dello stesso trade della fabbrica, rifatto evento per evento con il ciclo del motore
  (Valutatore.trade_per_evento): uscita X0 a H barre del lato, stop di emergenza, commissioni, spread, funding / swap veri; in ATR
  (l'ATR giornaliero noto al segnale) e in bp. Un trade che non si chiude nel pezzo ha il netto vuoto: per addestrare e
  per la tabella non conta (nessun caso della ricerca esce nella selezione).
- Le feature (passo 13), alla barra del segnale, agganciate per data e ora: i filtri della config sì/no (40 sulla config
  standard), il trigger che ha dato il caso (una categoria), le 16 colonne di flusso continue (sbil, accordo, assorb, pct
  a 5, 14, 50, 200 barre, dati.indicatori_fabbrica; vuote su Bybit e sui CFD) e le 27 colonne continue di prezzo,
  volatilità, volume e orario (colonne_continue, docs/107 §2), uguali per tutti i profili. In tutto 84.
- Le 27 colonne continue si arrotondano a 6 decimali: così il valore calcolato dal bot su una finestra di barre è identico
  al bit a quello dello storico intero (docs/107 §4). Dal 25/12/2026 ml.json è alla versione 2: uno della versione 1 vale
  come se non ci fosse, e la cella 6 lo rifà.
- Il modello (passo 14, D4): LightGBM per lato, profondità 3, 8 foglie, 200 alberi, passo 0,05, almeno 200 casi per
  foglia, seme fisso; impara se il netto in ATR è sopra zero, ogni caso pesa |netto|; solo sui casi del pezzo di
  ricerca. Si salva una volta in <ricerca>/ml.json e da lì si rilegge.
- Il percentile (passo 15, D5): la quota, fra le probabilità degli ultimi FINESTRA casi dello stesso lato (le monete
  insieme, solo barre precedenti), di quelle non più alte della sua, in percento. Vuoto finché la finestra non è piena.
  La finestra parte dall'inizio della selezione (le probabilità sulla ricerca non si usano) e in cassaforte continua da
  lì. Si entra se almeno un caso della barra ha il percentile alla soglia o sopra.
- La strategia ML (passo 16, D6): una per lato, trigger «ML» (blocchi.py), nessun filtro, l'uscita X0 con
  l'H del lato. Impronta del modello e soglia sono valori della strategia: cambiarli = strategia nuova. Nessun controllo
  di qualità e nessun altopiano; in cassaforte come le altre.
"""
from __future__ import annotations

import copy
import functools
import hashlib
import json
import math
import os

import numpy as np
import pandas as pd

from .blocchi import blocchi_da_config
from .dati import COLONNE_FLUSSO, Confini
from .generatore import NOME_LATO, Teoria
from .valutatore import Strategia, Valutatore, id_strategia, in_atr, netti_pips

FILE_ML = "ml.json"
VERSIONE_ML = 2                         # 2 (25/12/2026, docs/107): le 27 colonne continue fra le feature
FINESTRA = 500                          # D5: gli ultimi 500 casi del lato
SEME = 0
PARAMETRI = {"objective": "binary", "max_depth": 3, "num_leaves": 8, "learning_rate": 0.05,
             "min_data_in_leaf": 200, "deterministic": True, "force_row_wise": True, "num_threads": 1,
             "verbose": -1}             # D4; deterministic, force_row_wise e un thread: stessi dati e seme = stesso modello
ALBERI = 200
FASE = "ml"                             # la riga della strategia ML nel conto delle prove (pezzo «selezione»)
COLONNE_CASI = ["moneta", "data", "barra", "pos", "trigger", "lato", "netto_atr", "netto_bp", "data_uscita"]


def colonne_flusso_ml() -> list[str]:
    """Le 16 colonne di flusso continue delle feature: sbil, accordo, assorb, pct a 5, 14, 50, 200 barre."""
    from engine.indicatori import FINESTRE_ML
    return [f"{c}_{w}" for w in FINESTRE_ML for c in COLONNE_FLUSSO]


# Le 27 colonne continue (docs/107 §2): finestre in barre, uguali su ogni timeframe, barra del segnale compresa
BARRE_MOSSA = (1, 4, 16, 48, 96, 480)
BARRE_POSIZIONE = (96, 480)
BARRE_AMPIEZZA = (16, 96)
BARRE_MEDIA = 480
COM_E = ("adx", "chop", "ker", "hurst", "vr", "rvol")     # la colonna degli indicatori, senza conti
DECIMALI_CONTINUE = 6
FUSO_ML = "America/New_York"


def nomi_continue() -> list[str]:
    """I nomi delle 27 colonne continue, nell'ordine delle feature."""
    return [*(f"mossa_{w}" for w in BARRE_MOSSA), *(f"posizione_{w}" for w in BARRE_POSIZIONE),
            *(f"ampiezza_{w}" for w in BARRE_AMPIEZZA), "volatilita_rel", "prezzo_su_atr", "volume_rel", "dist_vwap",
            "dist_ema50", "rsi_lato", "macd_lato", *COM_E, "vfi_lato", "tsmom_lato", "ora_ny", "giorno"]


def colonne_continue(df: pd.DataFrame, atr, lato: int) -> pd.DataFrame:
    """
    (docs/107 §2) Le 27 colonne continue (nomi_continue) di ogni barra di `df` (gli indicatori della fabbrica) per il
    lato (+1 long, −1 short); `atr` = l'ATR giornaliero noto alla barra (ValutatoreLista.atr). Le mosse, le distanze, la
    posizione, RSI, MACD, VFI e TSMOM sono girati per lo short: positivo (o alto) = a favore. Ora e giorno sono quelli di
    New York. Finestra non piena o valore non calcolabile = vuoto (NaN). Arrotondate a DECIMALI_CONTINUE decimali
    (testa del file). Ogni barra usa solo sé stessa e le precedenti.
    """
    s = 1.0 if int(lato) == 1 else -1.0
    close, high, low, volume = (df[c].astype(float) for c in ("Close", "High", "Low", "Volume"))
    a = pd.Series(np.asarray(atr, dtype=float), index=df.index)
    a = a.where(a > 0)
    ny = pd.DatetimeIndex(df.index).tz_convert(FUSO_ML)

    def su_media(x):
        media = x.rolling(BARRE_MEDIA).mean()
        return x / media.where(media > 0)

    out = {f"mossa_{w}": s * (close - close.shift(w)) / a for w in BARRE_MOSSA}
    for w in BARRE_POSIZIONE:
        minimo, massimo = low.rolling(w).min(), high.rolling(w).max()
        posizione = (close - minimo) / (massimo - minimo).where(massimo > minimo)
        out[f"posizione_{w}"] = posizione if s > 0 else 1.0 - posizione
    for w in BARRE_AMPIEZZA:
        out[f"ampiezza_{w}"] = (high.rolling(w).max() - low.rolling(w).min()) / a
    out["volatilita_rel"] = su_media(df["realized_vol"])
    out["prezzo_su_atr"] = close / a
    out["volume_rel"] = su_media(volume)
    out["dist_vwap"] = s * (close - df["vwap"]) / a
    out["dist_ema50"] = s * (close - df["ema50"]) / a
    out["rsi_lato"] = df["rsi"] if s > 0 else 100.0 - df["rsi"]
    out["macd_lato"] = s * df["macd_hist"] / a
    out.update({c: df[c] for c in COM_E})
    out["vfi_lato"] = s * df["vfi"]
    out["tsmom_lato"] = s * df["tsmom"]
    out["ora_ny"] = ny.hour + ny.minute / 60.0
    out["giorno"] = ny.weekday
    tab = pd.DataFrame(out, index=df.index).astype(float)[nomi_continue()]
    # + 0,0: lo zero negativo diventa zero, se no al bit sarebbero due numeri diversi
    return tab.where(np.isfinite(tab)).round(DECIMALI_CONTINUE) + 0.0


def inizio_selezione(config: dict) -> pd.Timestamp:
    """L'inizio della selezione: da qui parte la finestra del percentile."""
    return Confini.da_config(config["confini"]).limiti()["selezione"][0]


# ------------------------------------------------------------------ i casi (passo 12)
USCITA = "X0"      # l'uscita della config standard (docs/89 §3 passo 7): a H barre del lato, con lo stop di emergenza


def _uscita(blocchi: dict):
    if USCITA not in blocchi:
        raise ValueError(f"il ML usa l'uscita {USCITA} (a H barre, con lo stop di emergenza): manca dalla config.")
    return blocchi[USCITA]


def strategia_evento(blocchi: dict, trigger: str, lato: int, durata: int) -> Strategia:
    """La strategia di un trigger del portafoglio da solo: valori centrali, l'uscita X0 con l'H del lato."""
    t, u = blocchi[trigger], _uscita(blocchi)
    valori = {trigger: t.centrali() if t.parametri else {}, u.nome: {**u.centrali(), "durata_barre": int(durata)}}
    return Strategia.da_teoria(Teoria(int(lato), trigger, (), u.nome), valori)


def casi(vl, portafoglio, lato: int, durata: int, da=None) -> pd.DataFrame:
    """
    I casi di un lato (COLONNE_CASI) sui pezzi del valutatore della lista `vl`, dalla data `da` in poi (None = dal primo):
    un caso per evento di ogni trigger di `portafoglio` (testa del file), in ordine di barra sull'orologio comune, poi di
    moneta (ordine della lista) e di trigger (ordine del portafoglio). netto_atr, netto_bp e data_uscita vuoti se il
    trade non si chiude nel pezzo. I segnali spenti prima di vl.inizio non contano: conta `da`.
    """
    parti = []
    for m in vl.monete:
        v = vl.per_moneta[m]
        v0 = Valutatore(list(v.blocchi.values()), v.cache, v.costi)          # i segnali senza l'inizio del pezzo
        idx = pd.DatetimeIndex(v.cache.df.index)
        primo = 0 if da is None else int(idx.searchsorted(pd.Timestamp(da)))
        for k, n in enumerate(portafoglio):
            s = strategia_evento(v.blocchi, n, lato, durata)
            barre = np.flatnonzero(v0.segnali(s)["segnale"])
            barre = barre[barre >= primo]
            atr = vl.atr[m][barre]
            barre = barre[np.isfinite(atr) & (atr > 0)]
            b, eb, xb, ep, xp = v0.trade_per_evento(s, barre)
            chiuso = eb >= 0
            netti = np.full(len(b), np.nan)
            netti[chiuso] = netti_pips(v.costi, np.full(int(chiuso.sum()), int(lato)), eb[chiuso], xb[chiuso],
                                       ep[chiuso], xp[chiuso])
            pip = v.costi.pip
            with np.errstate(invalid="ignore", divide="ignore"):
                bp = netti * (pip * 10_000.0 / ep)
            uscita = pd.Series(pd.NaT, index=range(len(b)), dtype="datetime64[ns, UTC]")
            uscita[chiuso] = idx[xb[chiuso]]
            parti.append(pd.DataFrame({"moneta": m, "data": idx[b], "barra": b, "pos": vl.orologi[m][b], "trigger": n,
                                       "lato": int(lato), "netto_atr": in_atr(netti, pip, vl.atr[m][b]),
                                       "netto_bp": bp, "data_uscita": uscita.to_numpy(),
                                       "_m": vl.monete.index(m), "_t": k}))
    if not parti:
        return pd.DataFrame(columns=COLONNE_CASI)
    out = pd.concat(parti, ignore_index=True).sort_values(["pos", "_m", "_t", "barra"], kind="mergesort")
    return out.drop(columns=["_m", "_t"]).reset_index(drop=True)[COLONNE_CASI]


# ------------------------------------------------------------------ le feature (passo 13)
def filtri_ml(blocchi) -> list[str]:
    """I filtri della config, nel suo ordine: le feature sì/no."""
    return [b.nome for b in blocchi if b.tipo == "filtro"]


def feature(vl, casi_: pd.DataFrame, filtri, trigger) -> tuple[np.ndarray, list[str]]:
    """
    (matrice, nomi) delle feature dei casi (testa del file): i filtri sì/no, il trigger (la sua posizione in `trigger`),
    le colonne di flusso, le 27 colonne continue. Ogni caso si aggancia alla sua barra PER DATA E ORA nel df della cache
    della sua moneta.
    """
    nomi = [*filtri, "trigger", *colonne_flusso_ml(), *nomi_continue()]
    X = np.full((len(casi_), len(nomi)), np.nan)
    if not len(casi_):
        return X, nomi
    lati = set(int(x) for x in casi_["lato"])
    if len(lati) != 1:
        raise ValueError("feature: i casi di un lato alla volta.")
    lato = lati.pop()
    codice = {n: float(i) for i, n in enumerate(trigger)}
    flusso = colonne_flusso_ml()
    for m, righe in casi_.groupby("moneta", sort=False).indices.items():
        v = vl.per_moneta[m]
        cache, df = v.cache, v.cache.df
        b = pd.DatetimeIndex(df.index).get_indexer(pd.DatetimeIndex(casi_["data"].to_numpy()[righe]))
        if (b < 0).any():
            raise ValueError(f"feature: {m} non ha una barra alla data di un caso.")
        for j, f in enumerate(filtri):
            blocco = v.blocchi[f]
            X[righe, j] = blocco.maschera(cache, lato, blocco.centrali() if blocco.parametri else None)[b]
        X[righe, len(filtri)] = [codice[t] for t in casi_["trigger"].to_numpy()[righe]]
        for k, c in enumerate(flusso):
            X[righe, len(filtri) + 1 + k] = df[c].to_numpy(dtype=float)[b]
        X[righe, len(filtri) + 1 + len(flusso):] = colonne_continue(df, vl.atr[m], lato).to_numpy()[b]
    return X, nomi


# ------------------------------------------------------------------ il modello (passo 14)
def addestra(X: np.ndarray, netto_atr, seme: int = SEME, nomi=None) -> str:
    """Il LightGBM di D4 (PARAMETRI, ALBERI): impara se il netto è sopra zero, ogni caso pesa |netto|. Il modello in testo."""
    import lightgbm as lgb
    y = np.asarray(netto_atr, dtype=float)
    if not np.isfinite(y).all():
        raise ValueError("addestra: ogni caso deve avere il netto (i trade chiusi nel pezzo).")
    nomi = list(nomi) if nomi is not None else [f"f{i}" for i in range(X.shape[1])]
    categoriche = [nomi.index("trigger")] if "trigger" in nomi else "auto"
    ds = lgb.Dataset(X, label=(y > 0).astype(float), weight=np.abs(y), feature_name=nomi,
                     categorical_feature=categoriche, params={"verbose": -1}, free_raw_data=False)
    modello = lgb.train({**PARAMETRI, "seed": int(seme)}, ds, num_boost_round=ALBERI)
    return modello.model_to_string()


@functools.lru_cache(maxsize=8)
def _booster(testo: str):
    import lightgbm as lgb
    return lgb.Booster(model_str=testo)


def probabilita(modello: str, X: np.ndarray) -> np.ndarray:
    """La probabilità (netto sopra zero) di ogni riga di X, dal modello in testo."""
    if not len(X):
        return np.zeros(0)
    return np.asarray(_booster(modello).predict(X), dtype=float)


def impronta_modello(m: dict) -> str:
    """L'impronta di un modello: lato, trigger, filtri, durata e testo."""
    testo = json.dumps([m["lato"], list(m["trigger"]), list(m["filtri"]), int(m["durata"]), m["testo"]],
                       ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(testo.encode("utf-8")).hexdigest()[:20]


# ------------------------------------------------------------------ il percentile e i decili (passo 15)
def percentile_rolling(probabilita_, barre, finestra: int = FINESTRA) -> np.ndarray:
    """
    Il percentile di ogni caso (D5): la quota, fra le probabilità degli ultimi `finestra` casi con barra precedente, di
    quelle non più alte della sua, in percento (0–100). NaN finché la finestra non è piena. `barre` = la barra di ogni
    caso sull'orologio comune, non decrescente (i casi di casi()).
    """
    p = np.asarray(probabilita_, dtype=float)
    b = np.asarray(barre, dtype=np.int64)
    if len(b) and (np.diff(b) < 0).any():
        raise ValueError("percentile_rolling: i casi devono essere in ordine di barra.")
    out = np.full(len(p), np.nan)
    inizi = np.flatnonzero(np.r_[True, b[1:] != b[:-1]]) if len(b) else np.zeros(0, dtype=np.int64)
    fini = np.r_[inizi[1:], len(b)]
    for s, e in zip(inizi, fini):
        if s < finestra:
            continue
        w = np.sort(p[s - finestra: s])
        out[s:e] = 100.0 * np.searchsorted(w, p[s:e], side="right") / finestra
    return out


def decile(percentile) -> np.ndarray:
    """Il decile (1–10) di ogni percentile: 0 ≤ p < 10 → 1, …, 90 ≤ p ≤ 100 → 10; NaN dove non c'è."""
    p = np.asarray(percentile, dtype=float)
    out = np.full(len(p), np.nan)
    ok = np.isfinite(p)
    out[ok] = np.minimum(np.floor(p[ok] / 10.0) + 1, 10)
    return out


def tabella_decili(percentile, netto_atr, netto_bp) -> pd.DataFrame:
    """Per decile (1–10) i casi con un percentile e un netto, e il netto medio in ATR e in bp. Solo da leggere."""
    d = decile(percentile)
    a, b = np.asarray(netto_atr, dtype=float), np.asarray(netto_bp, dtype=float)
    ok = np.isfinite(d) & np.isfinite(a)
    righe = []
    for k in range(1, 11):
        x = ok & (d == k)
        n = int(x.sum())
        righe.append({"decile": k, "casi": n, "netto_atr": float(a[x].mean()) if n else math.nan,
                      "netto_bp": float(b[x].mean()) if n else math.nan})
    return pd.DataFrame(righe, columns=["decile", "casi", "netto_atr", "netto_bp"])


def tabella_percentili(percentile, netto_atr, netto_bp) -> pd.DataFrame:
    """
    (12/12, docs/93 §7, D5) La tabella dei decili della cella 6 come si mostra: righe «percentile 0–10» … «90–100»,
    i casi, il netto medio in ATR e in % (i bp ÷ 100), e «da qui in su» = il netto medio in ATR di tutti i casi con il
    percentile uguale o sopra il limite basso della riga (il risultato con quella soglia). Solo da leggere.
    """
    t = tabella_decili(percentile, netto_atr, netto_bp)
    p, a = np.asarray(percentile, dtype=float), np.asarray(netto_atr, dtype=float)
    ok = np.isfinite(p) & np.isfinite(a)
    su = []
    for k in t["decile"]:
        x = ok & (p >= 10.0 * (int(k) - 1))
        su.append(float(a[x].mean()) if x.any() else math.nan)
    return pd.DataFrame({"percentile": [f"{10 * (int(k) - 1)}–{10 * int(k)}" for k in t["decile"]],
                         "casi": t["casi"].to_numpy(), "netto (ATR)": t["netto_atr"].to_numpy(),
                         "netto (%)": t["netto_bp"].to_numpy() / 100.0, "da qui in su (ATR)": su})


def valuta_casi(vl, modello: dict, inizio) -> pd.DataFrame:
    """I casi del lato del modello dalla data `inizio`, con «probabilita» e «percentile» accanto."""
    c = casi(vl, modello["trigger"], int(modello["lato"]), int(modello["durata"]), da=inizio)
    X, _ = feature(vl, c, modello["filtri"], modello["trigger"])
    c["probabilita"] = probabilita(modello["testo"], X)
    c["percentile"] = percentile_rolling(c["probabilita"].to_numpy(), c["pos"].to_numpy(), FINESTRA)
    return c


def segnali_ml(vl, modello: dict, soglia: float, inizio) -> dict:
    """{moneta: maschera}: le barre dove almeno un caso del lato ha il percentile alla soglia o sopra."""
    c = valuta_casi(vl, modello, inizio)
    out = {m: np.zeros(len(vl.per_moneta[m].cache.df), dtype=bool) for m in vl.monete}
    with np.errstate(invalid="ignore"):
        entra = (c["percentile"].to_numpy(dtype=float) >= float(soglia))
    for m, b in zip(c["moneta"].to_numpy()[entra], c["barra"].to_numpy()[entra]):
        out[m][int(b)] = True
    return out


def chiave(strategia: Strategia) -> tuple:
    """La chiave dei sì/no di una strategia ML nella cache: (lato, impronta del modello, soglia)."""
    v = strategia.valori_di("ML")
    return int(strategia.lato), str(v["modello"]), float(v["soglia"])


def metti_maschera(cache, strategia: Strategia, serie: pd.Series) -> None:
    """Mette nella cache i sì/no di una strategia ML dati per data (agganciati alle barre del df della cache)."""
    a = serie.reindex(pd.DatetimeIndex(cache.df.index), fill_value=False).to_numpy(dtype=bool)
    a.flags.writeable = False
    cache.segnali_ml[chiave(strategia)] = a


def metti_segnali(vl, config: dict, strategie, inizio=None) -> dict:
    """
    Per ogni strategia ML di `strategie` (le altre si saltano): i sì/no del blocco ML su tutte le monete insieme
    (segnali_ml), messi nella cache di ogni moneta. `config` = quella di config_con_ml; `inizio` = l'inizio della
    finestra (None = l'inizio della selezione della config). Ritorna {chiave: {moneta: Series per data}}.
    """
    inizio = inizio_selezione(config) if inizio is None else inizio
    out = {}
    for s in strategie:
        if s.trigger != "ML":
            continue
        k = chiave(s)
        if k in out:
            continue
        modello = config["ml"][k[1]]
        if int(modello["lato"]) != k[0]:
            raise ValueError(f"il modello {k[1]} è del lato {modello['lato']}, la strategia del lato {k[0]}.")
        maschere = segnali_ml(vl, modello, k[2], inizio)
        out[k] = {}
        for m in vl.monete:
            cache = vl.per_moneta[m].cache
            a = maschere[m]
            a.flags.writeable = False
            cache.segnali_ml[k] = a
            out[k][m] = pd.Series(a, index=pd.DatetimeIndex(cache.df.index))
    return out


# ------------------------------------------------------------------ costruire, scrivere, leggere
def _valutatore_ricerca(config: dict, pezzi):
    from types import SimpleNamespace

    from engine.profili import imposta_mercato

    from .dati import indicatori_pezzo
    from .selezione import valutatore_lista
    imposta_mercato(pezzi.profilo)
    p = {m: SimpleNamespace(df=indicatori_pezzo(pezzi[m], "ricerca"), inizio=0, costi=pezzi[m].costi("ricerca"))
         for m in config["monete"]}
    return valutatore_lista(config, p)


def costruisci(config: dict, pezzi, id_ricerca: str = "", seme: int = SEME) -> dict:
    """
    I modelli dei due lati (passi 12–14), sul solo pezzo di ricerca: casi, feature, LightGBM. Un lato senza trigger nel
    portafoglio non ha modello. Ritorna il contenuto di ml.json (senza strategie).
    """
    from .config import impronta_config
    vl = _valutatore_ricerca(config, pezzi)
    filtri = filtri_ml(blocchi_da_config(config))
    modelli = {}
    for nome in ("long", "short"):
        trigger = list(config["portafoglio"].get(nome) or [])
        if not trigger:
            continue
        lato, durata = (1 if nome == "long" else -1), int(config["durata"][nome])
        c = casi(vl, trigger, lato, durata)
        chiusi = c[np.isfinite(c["netto_atr"].to_numpy(dtype=float))].reset_index(drop=True)
        X, nomi = feature(vl, chiusi, filtri, trigger)
        m = {"lato": lato, "trigger": trigger, "filtri": filtri, "durata": durata,
             "testo": addestra(X, chiusi["netto_atr"].to_numpy(dtype=float), seme, nomi)}
        m["impronta"] = impronta_modello(m)
        m["casi_ricerca"], m["casi_addestramento"] = int(len(c)), int(len(chiusi))
        m["uscita_piu_tarda"] = (pd.Timestamp(chiusi["data_uscita"].max()).isoformat() if len(chiusi) else None)
        modelli[nome] = m
    return {"versione": VERSIONE_ML, "id_ricerca": id_ricerca, "impronta_config": impronta_config(config),
            "seme": int(seme), "parametri": {**PARAMETRI, "alberi": ALBERI}, "finestra": FINESTRA,
            "modelli": modelli, "strategie": []}


def scrivi(cartella_ricerca: str, dati: dict) -> str:
    from . import registro
    percorso = os.path.join(cartella_ricerca, FILE_ML)
    with open(percorso + ".tmp", "w", encoding="utf-8") as f:
        f.write(registro.json_riga(dati) + "\n")
    os.replace(percorso + ".tmp", percorso)
    return percorso


def _apri(cartella_ricerca: str) -> dict | None:
    percorso = os.path.join(cartella_ricerca, FILE_ML)
    if not os.path.exists(percorso):
        return None
    with open(percorso, encoding="utf-8") as f:
        return json.loads(f.read())


def vecchio(cartella_ricerca: str) -> bool:
    """True se <ricerca>/ml.json è della versione 1 (senza le 27 colonne continue): le celle lo dicono con un avviso."""
    dati = _apri(cartella_ricerca)
    return dati is not None and dati.get("versione") == 1


def leggi(cartella_ricerca: str) -> dict | None:
    """Il contenuto di <ricerca>/ml.json, o None se il ML di questa ricerca non è ancora fatto. (docs/107 §3) Uno della
    versione 1 vale come se non ci fosse: None, e la cella 6 lo rifà."""
    percorso = os.path.join(cartella_ricerca, FILE_ML)
    dati = _apri(cartella_ricerca)
    if dati is None or dati.get("versione") == 1:
        return None
    if dati.get("versione") != VERSIONE_ML:
        raise ValueError(f"{percorso}: versione {dati.get('versione')!r}, attesa {VERSIONE_ML}.")
    for m in dati["modelli"].values():
        if impronta_modello(m) != m["impronta"]:
            raise ValueError(f"{percorso}: il modello {m['impronta']} non torna dal suo testo: il file è stato toccato.")
    return dati


def modello_di(dati: dict, impronta: str) -> dict:
    for m in dati["modelli"].values():
        if m["impronta"] == impronta:
            return m
    raise ValueError(f"il modello {impronta} non è in ml.json.")


def config_con_ml(config: dict, dati: dict, soglie=()) -> dict:
    """
    Una copia della config con il blocco ML (valori: le impronte dei modelli e le soglie) e i modelli (campo «ml»:
    {impronta: modello}). La config della ricerca e la sua impronta non cambiano.
    """
    if not dati or not dati.get("modelli"):
        raise ValueError("il ML di questa ricerca non è fatto: lancia la cella 6.")
    cfg = copy.deepcopy(config)
    modelli = {m["impronta"]: dict(m) for m in dati["modelli"].values()}
    cfg["blocchi"]["ML"] = {"modello": sorted(modelli), "soglia": sorted({float(x) for x in soglie}) or [0.0]}
    cfg["ml"] = modelli
    return cfg


def strategia(dati: dict, config: dict, lato: int, soglia: float) -> Strategia:
    """La strategia ML del lato con la soglia di percentile: trigger ML, nessun filtro, l'uscita X0 con l'H del lato."""
    nome = NOME_LATO[int(lato)]
    if nome not in dati["modelli"]:
        raise ValueError(f"nessun modello {nome}: il portafoglio {nome} è vuoto.")
    soglia = float(soglia)
    if not 0.0 <= soglia <= 100.0:
        raise ValueError(f"soglia {soglia}: un percentile da 0 a 100.")
    m = dati["modelli"][nome]
    u = _uscita({b.nome: b for b in blocchi_da_config(config)})
    valori = {"ML": {"modello": m["impronta"], "soglia": soglia},
              u.nome: {**u.centrali(), "durata_barre": int(m["durata"])}}
    return Strategia.da_teoria(Teoria(int(lato), "ML", (), u.nome), valori)


def riga_strategia(s: Strategia, misure, config: dict) -> dict:
    """La riga della strategia ML, con le colonne della tabella della selezione (selezione.COLONNE): nessun controllo
    in selezione; esito «scelta», così la 7 la accetta."""
    return {"teoria": s.teoria_id, "id_strategia": id_strategia(s, config["monete"], config["timeframe"]),
            "lato": NOME_LATO[s.lato], **misure.come_dict(), "qualita_2": None, "motivo_q2": "",
            "famiglia": None, "esito": "scelta",
            "motivo": f"ML: soglia al {s.valori_di('ML')['soglia']:g}° percentile, nessun controllo di qualità",
            "valori": json.dumps(s.come_dict()["valori"], ensure_ascii=False, sort_keys=True)}


def con_righe_ml(tabella: pd.DataFrame, cartella_ricerca: str) -> pd.DataFrame:
    """La tabella della selezione con in fondo le righe delle strategie ML (ml.json), se ce ne sono."""
    dati = leggi(cartella_ricerca)
    if not dati or not dati["strategie"]:
        return tabella
    return pd.concat([tabella, pd.DataFrame(dati["strategie"])], ignore_index=True)


# ------------------------------------------------------------------ il buy & hold accanto (D10)
def buy_and_hold(pezzi: dict) -> pd.DataFrame:
    """
    Il buy & hold di ogni moneta sul suo pezzo ({moneta: df}), in bp: comprata alla prima chiusura e tenuta fino
    all'ultima (la formula di equity_plot._buy_hold_pieno), più la media a parti uguali. Solo da leggere.
    """
    righe = []
    for m, df in pezzi.items():
        c = df["Close"].to_numpy(dtype=float)
        righe.append({"moneta": m, "rendimento_bp": (c[-1] / c[0] - 1.0) * 10_000.0 if len(c) else math.nan})
    if righe:
        righe.append({"moneta": "media", "rendimento_bp": float(np.mean([r["rendimento_bp"] for r in righe]))})
    return pd.DataFrame(righe, columns=["moneta", "rendimento_bp"])
