"""
La cella 10 della fabbrica, «Esporta per il bot» (docs/103 §3): tutto quello che serve al bot (bot/) per far girare sul
conto demo le strategie scelte, con le stesse regole e lo stesso money management della ricerca.

    m = magic(id_strategia)                         # il numero con cui il bot riconosce le sue posizioni in MT5
    tipo_uscita(strategia)                          # «tempo_e_stop» (l'unico che il bot conosce) o il nome del blocco
    w, righe = finestra_minima(barre, esp, strategie, modelli, da)    # il riscaldamento misurato (None = storico intero)
    r = riaddestra(vl, modello)                     # il modello ML riaddestrato, tenendo fuori gli ultimi 500 casi
    cartella = esporta(...)                         # scrive <ricerca>/bot_<AAAAMMGG_HHMM>_<numeri>/bot.json

- Il magic number viene dall'id della strategia (le prime 7 cifre esadecimali): la stessa strategia ha lo stesso magic
  in ogni esportazione, così una posizione aperta non resta orfana quando si riesporta (decisione 8).
- Il tipo dell'uscita (richiesta di Mattia del 19/12): «tempo_e_stop» = l'uscita X0 (nessuna regola) a N barre con lo
  stop di emergenza acceso e il target spento, l'unica della config standard. Un'uscita diversa ha come tipo il nome
  del suo blocco (per esempio X3) e il bot non parte.
- La finestra (docs/103 §1, decisione 1): non si ricava dalle regole, si misura. Per ogni finestra provata (2.000,
  4.000, 8.000, … barre) e per ogni barra di selezione e cassaforte di ogni simbolo, il calcolo del bot (bot/segnali:
  la finestra parte dal lunedì 00:00 UTC più recente con almeno quelle barre prima della barra nuova, decisione 2)
  deve dare segnali, stop e ATR identici al bit allo storico intero (dall'inizio della ricerca); per le strategie ML
  anche i trigger del portafoglio, i filtri, le colonne di flusso e le 27 colonne continue (docs/107) del modello.
  Le barre nuove con la stessa finestra
  (lo stesso lunedì) si provano con un calcolo solo, fino all'ultima barra del gruppo: nessun valore fino alla barra
  del segnale dipende dalle barre dopo (il collaudo del lookahead, test_bot). Si tiene la più corta identica; se
  nessuna lo è, «storico intero».
- Il ML (decisione 3): i casi del lato su tutte le barre della ricerca fino alla fine della cassaforte (ml.casi sui tre
  pezzi attaccati); fuori gli ultimi 500 (tutti i simboli insieme, in ordine di barra); il modello si riaddestra
  (ml.feature, ml.addestra, stessi trigger, filtri e parametri) sui casi con il trade chiuso prima della barra del primo
  dei 500. Le probabilità del modello nuovo sui 500 sono la finestra di partenza del percentile del bot.
  `addestra_prima_di(vl, modello, inizio_selezione)` rifà il modello di ml.json al bit (collaudo: stessa strada della
  cella 6).
"""
from __future__ import annotations

import json
import os
import shutil
import time
from types import SimpleNamespace

import numpy as np
import pandas as pd

from . import ml as ml_mod
from .valutatore import Strategia, _acceso

VERSIONE_BOT = 1
TIPO_TEMPO_E_STOP = "tempo_e_stop"
TIPI_USCITA = (TIPO_TEMPO_E_STOP,)            # quelli che il bot conosce (bot/esportazione.py)
TENUTI_FUORI = ml_mod.FINESTRA                # decisione 3: gli ultimi 500 casi del lato
PRIMA_FINESTRA = 2000                         # §1: 2.000, 4.000, 8.000, … barre
CIFRE_MAGIC = 7                               # 7 cifre esadecimali: sempre sotto 2^28, un intero positivo per MT5
AVVISO_ML = "modello riaddestrato, non è quello provato in cassaforte"
FILE_BOT = "bot.json"


# ------------------------------------------------------------------ magic e tipo dell'uscita
def magic(id_strategia: str) -> int:
    """Il magic number della strategia: le prime 7 cifre esadecimali del suo id, come intero (stesso id, stesso magic)."""
    return int(str(id_strategia)[:CIFRE_MAGIC], 16)


def tipo_uscita(s: Strategia) -> str:
    """«tempo_e_stop» se l'uscita è X0 con lo stop acceso e il target spento; se no il nome del blocco dell'uscita."""
    v = s.valori_di(s.uscita)
    if s.uscita == ml_mod.USCITA and _acceso(v.get("perc_stop")) and not _acceso(v.get("target")):
        return TIPO_TEMPO_E_STOP
    return s.uscita


# ------------------------------------------------------------------ la finestra (§1)
def prove_finestra(barre_prima: int) -> list[int]:
    """Le finestre da provare: 2.000, 4.000, 8.000, … finché stanno sotto le barre prima della prima barra provata."""
    out, w = [], PRIMA_FINESTRA
    while w <= int(barre_prima):
        out.append(w)
        w *= 2
    return out


def ingredienti(calc, strategie, modelli=()) -> dict:
    """
    I valori che fanno i segnali del bot su una finestra (bot.segnali.Calcolo), {nome: (array, scarto)}: scarto 0 =
    il valore alla barra del segnale j, 1 = alla barra d'ingresso k = j + 1. ATR giornaliero; per ogni strategia
    segnale e stop (Valutatore.segnali); per ogni modello ML i trigger del portafoglio (ml.strategia_evento), i filtri
    sì/no ai valori centrali, le colonne di flusso e le 27 colonne continue del lato (ml.colonne_continue).
    """
    out = {"atr": (calc.atr, 0)}
    for sb in strategie:
        g = calc.colonne(sb)
        out[f"strategia {sb.numero}: segnale"] = (g["segnale"], 0)
        out[f"strategia {sb.numero}: stop"] = (g["sl"], 1)
    blocchi, cache = calc.v.blocchi, calc.cache
    for m in modelli:
        lato = int(m["lato"])
        for t in m["trigger"]:
            s = ml_mod.strategia_evento(blocchi, t, lato, int(m["durata"]))
            out[f"ML {lato:+d} trigger {t}"] = (calc.v.segnali(s)["segnale"], 0)
        for f in m["filtri"]:
            b = blocchi[f]
            out[f"ML {lato:+d} filtro {f}"] = (b.maschera(cache, lato, b.centrali() if b.parametri else None), 0)
        for c in ml_mod.colonne_flusso_ml():
            out[f"flusso {c}"] = (calc.df[c].to_numpy(dtype=float), 0)
        for c, x in ml_mod.colonne_continue(calc.df, calc.atr, lato).items():
            out[f"ML {lato:+d} colonna {c}"] = (x.to_numpy(), 0)
    return out


def diverse(a, b) -> np.ndarray:
    """Dove due array lunghi uguali non sono identici (due NaN sono uguali; un float si confronta al bit)."""
    a, b = np.asarray(a), np.asarray(b)
    if a.dtype.kind == "f" or b.dtype.kind == "f":
        a, b = a.astype(np.float64), b.astype(np.float64)
        return ~((a.view(np.int64) == b.view(np.int64)) | (np.isnan(a) & np.isnan(b)))
    return a != b


def confronta(rif, ing_rif: dict, calc, ing: dict, tempi_j) -> str | None:
    """
    None se, alle barre del segnale `tempi_j`, ogni ingrediente della finestra (`calc`, `ing`) è identico al bit a
    quello dello storico intero (`rif`, `ing_rif`); se no il primo che non torna, in una frase.
    """
    tempi_j = pd.DatetimeIndex(tempi_j)
    pr = rif.indice.get_indexer(tempi_j)
    pw = calc.indice.get_indexer(tempi_j)
    if (pr < 0).any() or (pw < 0).any():
        manca = tempi_j[(pr < 0) | (pw < 0)][0]
        return f"la barra {manca:%d/%m/%Y %H:%M} UTC manca nella finestra"
    for nome, (a, scarto) in ing_rif.items():
        b, _ = ing[nome]
        d = np.flatnonzero(diverse(np.asarray(a)[pr + scarto], np.asarray(b)[pw + scarto]))
        if len(d):
            return f"{nome}, dalla barra del segnale {tempi_j[d[0]]:%d/%m/%Y %H:%M} UTC"
    return None


def gruppi_settimana(indice, k_da: int, finestra: int) -> list[tuple[pd.Timestamp, int, int]]:
    """
    Le barre nuove k (posizioni in `indice`, da k_da alla fine) raggruppate per inizio della finestra (bot.segnali.
    inizio_finestra): [(inizio, primo k, ultimo k)], in ordine.
    """
    from bot.segnali import lunedi
    idx = pd.DatetimeIndex(indice)
    k = np.arange(int(k_da), len(idx))
    if not len(k):
        return []
    if (k - int(finestra) < 0).any():
        raise ValueError(f"la finestra di {finestra} barre va prima della prima barra dei dati.")
    giorni = idx[k - int(finestra)].normalize()
    inizi = giorni - pd.to_timedelta(giorni.weekday, unit="D")
    nuovo = np.r_[True, inizi[1:] != inizi[:-1]]
    a = np.flatnonzero(nuovo)
    b = np.r_[a[1:], len(k)] - 1
    assert all(lunedi(idx[k[i] - int(finestra)]) == inizi[i] for i in (a[0], b[-1]))
    return [(inizi[i], int(k[i]), int(k[j])) for i, j in zip(a, b)]


def finestra_minima(barre: dict, esp, strategie, modelli, da, cartella_lavoro: str, avanzamento=None,
                    cambi: dict | None = None) -> tuple:
    """
    (§1) La finestra più corta, in barre, con cui il calcolo del bot è identico allo storico intero su ogni barra del
    segnale dalla data `da` (l'inizio della selezione) alla fine, per ogni simbolo. `barre` = {simbolo: le barre del
    CSV (bot.segnali.leggi_barre) dall'inizio della ricerca alla fine della cassaforte}; `esp` = timeframe, profilo,
    blocchi; `strategie` = numero e strategia; `modelli` = i modelli ML usati; `cambi` = le barre dei simboli del cambio
    in dollari fuori dalla lista. `avanzamento(testo)` per la cella.
    Ritorna (barre della finestra o None = storico intero, righe da mostrare, secondi per simbolo misurati).
    """
    from bot.segnali import Calcolo, pezzo_cambio, simbolo_del_cambio
    tutte = {**(cambi or {}), **barre}

    def calcolo(m, pezzo, dove):
        altro = simbolo_del_cambio(esp.profilo, m)
        return Calcolo(esp, m, pezzo, os.path.join(cartella_lavoro, dove),
                       pezzo_cambio(tutte[altro], pezzo) if altro else None)

    rif, ing_rif, secondi_rif = {}, {}, {}
    for m, raw in barre.items():
        if avanzamento:
            avanzamento(f"storico intero di {m}")
        t0 = time.perf_counter()
        rif[m] = calcolo(m, raw, "storico")
        ing_rif[m] = ingredienti(rif[m], strategie, modelli)
        secondi_rif[m] = time.perf_counter() - t0
    primi = {m: int(pd.DatetimeIndex(raw.index).searchsorted(pd.Timestamp(da))) + 1 for m, raw in barre.items()}
    prove = prove_finestra(min(primi.values()))
    righe = []
    for w in prove:
        motivo, secondi, n = None, [], 0
        for m, raw in barre.items():
            gruppi = gruppi_settimana(raw.index, primi[m], w)
            for g, (inizio, k1, k2) in enumerate(gruppi):
                if avanzamento:
                    avanzamento(f"finestra di {w:,} barre · {m} · settimana {g + 1} di {len(gruppi)}".replace(",", "."))
                pezzo = raw.loc[inizio:raw.index[k2]]
                t0 = time.perf_counter()
                calc = calcolo(m, pezzo, "finestra")
                ing = ingredienti(calc, strategie, modelli)
                secondi.append(time.perf_counter() - t0)
                diverso = confronta(rif[m], ing_rif[m], calc, ing, raw.index[k1 - 1:k2])
                n += k2 - k1 + 1
                if diverso is not None:
                    motivo = f"{m}: {diverso}"
                    break
            if motivo:
                break
        righe.append({"finestra (barre)": w, "identica": motivo is None, "barre provate": n,
                      "cosa non torna": motivo or "", "secondi per simbolo": float(np.mean(secondi)) if secondi else
                      float("nan")})
        if motivo is None:
            return w, righe, float(np.mean(secondi))
    righe.append({"finestra (barre)": "storico intero", "identica": True, "barre provate": 0, "cosa non torna": "",
                  "secondi per simbolo": float(np.mean(list(secondi_rif.values())))})
    return None, righe, float(np.mean(list(secondi_rif.values())))


# ------------------------------------------------------------------ il ML riaddestrato (decisione 3)
def _addestra(vl, chiusi: pd.DataFrame, modello: dict, seme: int) -> dict:
    """Il modello del lato di `modello` (stessi trigger, filtri, durata) addestrato sui casi `chiusi`."""
    X, nomi = ml_mod.feature(vl, chiusi, modello["filtri"], modello["trigger"])
    m = {"lato": int(modello["lato"]), "trigger": list(modello["trigger"]), "filtri": list(modello["filtri"]),
         "durata": int(modello["durata"]), "testo": ml_mod.addestra(X, chiusi["netto_atr"].to_numpy(dtype=float),
                                                                     int(seme), nomi)}
    m["impronta"] = ml_mod.impronta_modello(m)
    return m


def _chiusi_prima(c: pd.DataFrame, fine) -> pd.DataFrame:
    """I casi con il netto e il trade chiuso prima di `fine` (data d'uscita < fine)."""
    netto = c["netto_atr"].to_numpy(dtype=float)
    uscita = pd.DatetimeIndex(c["data_uscita"])
    ok = np.isfinite(netto) & np.asarray(uscita < pd.Timestamp(fine))
    return c[ok].reset_index(drop=True)


def addestra_prima_di(vl, modello: dict, fine, seme: int = ml_mod.SEME) -> dict:
    """(collaudo) Il modello addestrato sui casi di `vl` con il trade chiuso prima di `fine`: con `fine` = l'inizio della
    selezione e `vl` sui tre pezzi attaccati è il modello di ml.json, al bit."""
    c = ml_mod.casi(vl, modello["trigger"], int(modello["lato"]), int(modello["durata"]))
    return _addestra(vl, _chiusi_prima(c, fine), modello, seme)


def riaddestra(vl, modello: dict, seme: int = ml_mod.SEME, tenuti: int = TENUTI_FUORI) -> dict:
    """
    (decisione 3) Il modello del lato riaddestrato su tutti i casi di `vl` (i tre pezzi attaccati, fino alla fine della
    cassaforte) tranne gli ultimi `tenuti`; un caso entra solo se il suo trade è chiuso prima della barra del primo dei
    tenuti fuori. Ritorna {"modello", "impronta_provato", "addestramento" (quanti, primo, ultimo), "tenuti_fuori" (data,
    simbolo, trigger, probabilità)}.
    """
    c = ml_mod.casi(vl, modello["trigger"], int(modello["lato"]), int(modello["durata"]))
    if len(c) <= tenuti:
        raise ValueError(f"il lato {modello['lato']:+d} ha {len(c)} casi: ne servono più di {tenuti} per tenerne fuori "
                         f"{tenuti}.")
    fuori = c.iloc[-tenuti:].reset_index(drop=True)
    chiusi = _chiusi_prima(c.iloc[:-tenuti], fuori["data"].iloc[0])
    m = _addestra(vl, chiusi, modello, seme)
    X, _ = ml_mod.feature(vl, fuori, m["filtri"], m["trigger"])
    p = ml_mod.probabilita(m["testo"], X)
    return {"modello": m, "impronta_provato": modello["impronta"],
            "addestramento": {"casi": int(len(chiusi)), "primo": pd.Timestamp(chiusi["data"].iloc[0]).isoformat(),
                              "ultimo": pd.Timestamp(chiusi["data"].iloc[-1]).isoformat(),
                              "uscita_piu_tarda": pd.Timestamp(chiusi["data_uscita"].max()).isoformat()},
            "tenuti_fuori": [{"data": pd.Timestamp(d).isoformat(), "simbolo": s, "trigger": t, "probabilita": float(x)}
                             for d, s, t, x in zip(fuori["data"], fuori["moneta"], fuori["trigger"], p)],
            "avviso": AVVISO_ML}


# ------------------------------------------------------------------ la cartella per il bot
def nome_cartella(numeri, quando: pd.Timestamp) -> str:
    return f"bot_{quando:%Y%m%d_%H%M}_" + "-".join(str(int(n)) for n in numeri)


def scrivi(cartella_ricerca: str, dati: dict, profilo_file: str, quando: pd.Timestamp) -> str:
    """Scrive <ricerca>/bot_<AAAAMMGG_HHMM>_<numeri>/ con bot.json e la copia del profilo. Ritorna la cartella."""
    from . import registro
    cartella = os.path.join(cartella_ricerca, nome_cartella([s["numero"] for s in dati["strategie"]], quando))
    os.makedirs(cartella, exist_ok=True)
    percorso = os.path.join(cartella, FILE_BOT)
    with open(percorso + ".tmp", "w", encoding="utf-8") as f:
        f.write(json.dumps(json.loads(registro.json_riga(dati)), ensure_ascii=False, indent=1) + "\n")
    os.replace(percorso + ".tmp", percorso)
    shutil.copyfile(profilo_file, os.path.join(cartella, os.path.basename(profilo_file)))
    return cartella


def strategie_numerate(righe: list[dict], monete, timeframe: str) -> list[tuple]:
    """[(riga, Strategia, magic)]: le strategie delle righe (selezione.strategia_da_riga, che si ferma se l'id non
    torna), con il magic; si ferma se due hanno lo stesso magic."""
    from .selezione import strategia_da_riga
    out, magici = [], {}
    for r in righe:
        s = strategia_da_riga(r, monete, timeframe)
        mg = magic(r["id_strategia"])
        if mg in magici:
            raise ValueError(f"le strategie {magici[mg]} e {r['numero']} hanno lo stesso magic number ({mg}): "
                             "esportale in due cartelle diverse.")
        magici[mg] = r["numero"]
        out.append((r, s, mg))
    return out


def componi(config: dict, profilo: dict, righe: list[dict], finestra: dict, rischio: float, modello_mm: str,
            leva: float, ml_bot: dict, id_ricerca: str, quando: pd.Timestamp) -> dict:
    """Il contenuto di bot.json (docs/103 §3). `finestra` = {"barre", "prove", "secondi_per_simbolo"}; `ml_bot` =
    {lato: riaddestra(...)} dei lati con una strategia ML."""
    from engine.profili import leva_scelta, percorso_profilo, simboli_cambio, simbolo_mt5

    from .config import impronta_config
    from .dati import Confini
    from .schede import commit_software
    monete, timeframe = list(config["monete"]), config["timeframe"]
    lim = Confini.da_config(config["confini"]).limiti()
    leve = leva_scelta(profilo, monete, leva)
    return {
        "versione": VERSIONE_BOT, "quando": pd.Timestamp(quando).isoformat(timespec="seconds"),
        "commit": commit_software(), "id_ricerca": id_ricerca, "impronta_config": impronta_config(config),
        "profilo": profilo["profilo"], "file_profilo": os.path.basename(percorso_profilo(profilo["profilo"])),
        "simboli": [{"nome": m, "mt5": simbolo_mt5(profilo, m)} for m in monete],
        "simboli_cambio": [{"nome": m, "mt5": simbolo_mt5(profilo, m)} for m in simboli_cambio(profilo, monete)],
        "timeframe": timeframe, "inizio_dati": lim["ricerca"][0].isoformat(),
        "fine_dati": lim["cassaforte"][1].isoformat(),
        "mm": {"modello": modello_mm, "rischio": float(rischio), "leva": {m: float(x) for m, x in leve.items()}},
        "finestra": dict(finestra),
        "config": config,
        "strategie": [{"numero": int(r["numero"]), "id_strategia": r["id_strategia"], "magic": mg,
                       "lato": "long" if s.lato == 1 else "short", "teoria": r["teoria"],
                       "valori": r["valori"] if isinstance(r["valori"], dict) else json.loads(r["valori"]),
                       "uscita": {"tipo": tipo_uscita(s), "blocco": s.uscita,
                                  "durata_barre": int(s.valori_di(s.uscita)["durata_barre"]),
                                  "perc_stop": s.valori_di(s.uscita).get("perc_stop")},
                       "regole": r.get("regole", ""),
                       **({"ml": {"soglia": float(s.valori_di("ML")["soglia"]),
                                  "lato": "long" if s.lato == 1 else "short"}} if s.trigger == "ML" else {})}
                      for r, s, mg in strategie_numerate(righe, monete, timeframe)],
        "ml": ml_bot,
    }


def esporta(esito, cartella_ricerca: str, cartella_dati: str, id_ricerca: str, righe: list[dict], rischio: float,
            modello_mm: str, leva: float, cartella_lavoro: str, avanzamento=None, quando=None) -> tuple[str, dict]:
    """
    Scrive la cartella per il bot (testa del file). `esito` = l'esito della cassaforte della ricerca (cassaforte.
    esito_cassaforte: config, pezzi attaccati, ml.json); `righe` = [{numero, id_strategia, teoria, valori, regole}] delle
    strategie (entrate in cassaforte); `rischio` = frazione del saldo a trade (0,005 = 0,50%); `modello_mm` e `leva` =
    quelli del riassunto della cella 8 (leva 0 = la massima di ogni simbolo). Ritorna (cartella, bot.json).
    """
    from bot.segnali import leggi_barre
    from engine.profili import percorso_profilo, simboli_cambio

    from .blocchi import blocchi_da_config
    from .dati import Confini
    from .selezione import valutatore_lista
    config, profilo = esito.config, esito.pezzi.profilo
    monete, timeframe = list(config["monete"]), config["timeframe"]
    quando = pd.Timestamp.now(tz="UTC") if quando is None else pd.Timestamp(quando)
    strategie = strategie_numerate(righe, monete, timeframe)
    # il ML: per ogni lato con una strategia ML, il modello riaddestrato (decisione 3)
    ml_bot, modelli_provati, soglie = {}, [], []
    lati_ml = sorted({s.lato for _, s, _ in strategie if s.trigger == "ML"}, reverse=True)
    if lati_ml:
        vl = valutatore_lista(config, esito.pezzo)
        for lato in lati_ml:
            nome = ml_mod.NOME_LATO[lato]
            impronte = {s.valori_di("ML")["modello"] for _, s, _ in strategie if s.trigger == "ML" and s.lato == lato}
            if len(impronte) != 1:
                raise ValueError(f"le strategie ML del lato {nome} usano modelli diversi: {sorted(impronte)}.")
            provato = ml_mod.modello_di(esito.ml, impronte.pop())
            if avanzamento:
                avanzamento(f"ML {nome}: riaddestramento")
            ml_bot[nome] = riaddestra(vl, provato, int(esito.ml.get("seme", ml_mod.SEME)))
            modelli_provati.append(provato)
        soglie = [s.valori_di("ML")["soglia"] for _, s, _ in strategie if s.trigger == "ML"]
    cfg = ml_mod.config_con_ml(config, esito.ml, soglie) if soglie else config
    esp = SimpleNamespace(timeframe=timeframe, profilo=profilo, blocchi=blocchi_da_config(cfg))
    lim = Confini.da_config(config["confini"]).limiti()
    barre = {}
    for m in [*monete, *simboli_cambio(profilo, monete)]:
        raw = leggi_barre(os.path.join(cartella_dati, f"{m}_{timeframe}.csv"))
        barre[m] = raw[(raw.index >= lim["ricerca"][0]) & (raw.index < lim["cassaforte"][1])]
    numerate = [SimpleNamespace(numero=r["numero"], strategia=s) for r, s, _ in strategie]
    w, righe_w, secondi = finestra_minima({m: barre[m] for m in monete}, esp, numerate, modelli_provati,
                                          lim["selezione"][0], cartella_lavoro, avanzamento,
                                          {m: x for m, x in barre.items() if m not in monete})
    dati = componi(config, profilo, righe, {"barre": w, "prove": righe_w, "secondi_per_simbolo": secondi}, rischio,
                   modello_mm, leva, ml_bot, id_ricerca, quando)
    return scrivi(cartella_ricerca, dati, percorso_profilo(profilo["profilo"], cartella_ricerca), quando), dati
