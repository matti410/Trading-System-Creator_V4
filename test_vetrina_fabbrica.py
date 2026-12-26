"""
Suite di collaudo delle funzioni delle celle del notebook della fabbrica (engine/vetrina_fabbrica.py, docs/82 §7,
lavoro L5a; dal 08/12 le celle 1–3 di docs/89: classifica, curva, ricerca): ogni cella su una cartella sintetica,
rieseguita, con campi sbagliati.

Si lancia da terminale, dalla cartella del progetto:

    python test_vetrina_fabbrica.py

Solo dati sintetici (engine/fabbrica/sintetici.py), scritti in cartelle temporanee: non servono i file in dati/,
MetaTrader 5 o internet. Stampa una riga per collaudo e alla fine «RISULTATO: n/n test superati».
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import time
import warnings

import matplotlib
import numpy as np
import pandas as pd

from engine import vetrina
from engine import vetrina_fabbrica as vf
from engine.fabbrica import registro, sintetici
from engine.fabbrica.blocchi import LIMITE_LOGICO
from engine.fabbrica.cassaforte import ESITO, INGRESSO
from engine.fabbrica.config import blocchi_esclusi, cartella_asset, config_standard
from engine.fabbrica.generatore import stato_registro
from engine.fabbrica.dati import Confini
from engine.fabbrica.ricerca import FASE_CLASSIFICA, Studio, lancia

warnings.simplefilter("ignore")
# (14/12, K3) l'Avvio mostra i simboli del broker se MetaTrader 5 è aperto sul PC: la suite non chiede MT5
from engine import dati_mt5 as _dati_mt5  # noqa: E402
_dati_mt5.mt5_aperto = lambda: False
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SPOT = "BYBIT_SPOT_ETHUSDT"
DATA = "20260101"
ORA_FISSA = "2026-01-01T00:00:00+00:00"
CONFINI = {"inizio": "2024-01-01 00:00", "ricerca_ore": 3000, "selezione_ore": 2000, "cassaforte_ore": 500}
# docs/82 §12: con i valori standard ADX 14 sopra 25 è vero quasi sempre sul mercato sintetico ed esce come degenere;
# TREND_CONTEXT dà il secondo filtro al turno 2. X3 non è più nella config standard (docs/89 §3 passo 7): scritta a mano
BLOCCHI = ("DONCHIAN", "RSI_RIENTRO", "E5", "F3_VOLUME_ABOVE_AVG", "ADX", "TREND_CONTEXT", "X0", "X3")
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


def _ridotta(cfg, blocchi=BLOCCHI):
    """La config della cella 1 ridotta per il collaudo: solo i blocchi di `blocchi`, 30 trade, budget piccoli."""
    cfg = dict(cfg, blocchi={**{k: v for k, v in cfg["blocchi"].items() if k in blocchi},
                             **{k: {} for k in blocchi if k not in cfg["blocchi"]}})
    cfg["qualita_1"] = dict(cfg["qualita_1"], trade_min=30)
    cfg["budget"] = dict(cfg["budget"], teorie_turno_2=4, teorie_passo_2=4)
    return cfg


@contextlib.contextmanager
def _cella_1(confini=CONFINI, blocchi=BLOCCHI, ritocchi=None):
    """
    La cella 1 con i confini scritti (`confini`; None = quelli calcolati da confini_standard sull'ultima barra) e la
    config ridotta ai blocchi di `blocchi` (None = la config standard intera). `ritocchi` = {sezione: {chiave: valore}}
    sulla config. Solo per il collaudo: il notebook non ha questi campi.
    """
    import engine.fabbrica.config as cfg_mod
    from engine.fabbrica.config import controlla_config
    veri_confini, vero_studio = cfg_mod.confini_standard, vf._studio

    def studio(*a, **k):
        config, pezzi, dfs = vero_studio(*a, **k)
        if blocchi is not None:
            config = _ridotta(config, blocchi)
        for sezione, valori in (ritocchi or {}).items():
            config = dict(config, **{sezione: {**config[sezione], **valori}})
        return controlla_config(config), pezzi, dfs

    if confini is not None:
        cfg_mod.confini_standard = lambda *a, **k: dict(confini)
    vf._studio = studio
    try:
        yield
    finally:
        cfg_mod.confini_standard, vf._studio = veri_confini, vero_studio


def _classifica(d, tf="M15", **k):
    """La cella 1 come la scrive il notebook: BYBIT SPOT ETH, H teorico 16 barre, 1 processo."""
    return vf.classifica(d, "BYBIT_SPOT", "ETH", tf, orizzonte=k.pop("orizzonte", 16), processi=1)


def _mercato(minuti=15, confini=CONFINI, extra=100):
    n = int((confini["ricerca_ore"] + confini["selezione_ore"] + confini["cassaforte_ore"]) * 60 / minuti) + extra
    return sintetici.mercato_piantato(n, seme=5, minuti=minuti, inizio="2024-01-01", prezzo=2_000.0)


class _Exchange:
    """
    Un exchange come ccxt, senza rete (09/11): con `df` dà le sue barre da `since` in avanti; senza, non risponde
    (ogni richiesta fallisce). La cella 1 aggiorna i dati a ogni avvio: nella suite passa sempre da qui.
    """

    def __init__(self, df=None):
        self.df, self.chiamate = df, 0

    def load_markets(self):
        return {}

    def fetch_ohlcv(self, simbolo, tf, since=None, limit=1000):
        self.chiamate += 1
        if self.df is None:
            raise ConnectionError("NetworkError: exchange irraggiungibile (collaudo)")
        ms = pd.DatetimeIndex(self.df.index).as_unit("ns").asi8 // 1_000_000
        v = self.df[["Open", "High", "Low", "Close", "Volume"]].to_numpy()
        dentro = [k for k in range(len(ms)) if ms[k] >= since][:limit]
        return [[int(ms[k]), *map(float, v[k])] for k in dentro]

    def fetch_funding_rate_history(self, simbolo, since=None, limit=None, params=None):
        self.chiamate += 1
        raise ConnectionError("NetworkError: exchange irraggiungibile (collaudo)")


class _Exchange12(_Exchange):
    """(05/12, docs/87 §2) Come Binance con la risposta grezza: righe a 12 campi, il volume comprato (metà del volume) al
    decimo."""

    def fetch_ohlcv(self, simbolo, tf, since=None, limit=1000):
        righe = super().fetch_ohlcv(simbolo, tf, since=since, limit=limit)
        self.last_json_response = [[r[0], *map(repr, r[1:]), r[0] + 1, "0", 1, repr(r[5] / 2), "0", "0"] for r in righe]
        return righe


def _con_exchange(ex):
    """Il download della cella 1 (vf._scarica) con l'exchange finto `ex`: lo stesso aggiorna_per_lab, nessuna rete."""
    from engine.aggiorna_dati import aggiorna_per_lab
    from engine.exchange import CCXT_ID

    def scarica(symbol, timeframe, cartella):
        return aggiorna_per_lab(symbol, timeframe, cartella, aperti={k: ex for k in set(CCXT_ID.values())},
                                verbose=False, attesa=0.0)
    return scarica


def _eventi(d, tipo):
    return [e for e in registro.leggi_registro(cartella_asset(d, [SPOT], "M15")) if e.get("tipo") == tipo]


def _registro_bytes(d):
    base = cartella_asset(d, [SPOT], "M15")
    out = {}
    for n in sorted(os.listdir(base)):
        if n.startswith("registro_"):
            with open(os.path.join(base, n), "rb") as f:
                out[n] = f.read()
    return out


def esegui() -> int:
    t0 = time.perf_counter()
    registro_adesso = registro.adesso
    registro.adesso = lambda: ORA_FISSA
    scarica_vero = vf._scarica
    vf._scarica = _con_exchange(_Exchange())          # la suite non va in rete: l'exchange non risponde
    try:
        with tempfile.TemporaryDirectory() as radice:
            r, st = _celle(radice)
            _d1(radice)
            _dati_e_confini(radice)
            _volume_comprato(radice)
            _c2(radice, r, st)
            _s3(radice)
            _velocita(radice)
            _foto_celle(radice)
            _portafoglio(radice, r)
            _pulizia_cella_1(radice)
            _pulizia_percentili()
            _pulizia_cella_8(r)
            _costo_massimo_a_mano()
            _costo_massimo(radice, r)
    finally:
        registro.adesso = registro_adesso
        vf._scarica = scarica_vero
        registro.imposta_macchina(None)
    print("\n" + "=" * 70)
    print(f"Durata: {time.perf_counter() - t0:.0f} s")
    ok, tot = sum(ESITI), len(ESITI)
    print(f"RISULTATO: {ok}/{tot} test superati  (pandas {pd.__version__})")
    return 0 if ok == tot else 1


def _celle(radice):
    print("Avvio e 1 · Dati e classifica")
    d = os.path.join(radice, "M15")
    df = _mercato()
    sintetici.scrivi_storico(d, SPOT, "M15", df)
    a = _zitto(vf.avvio, d, "PC2")
    check("1. Avvio: il nome della macchina scritto nel campo (pc2) è quello dei file; trova il CSV e la sua ultima "
          "barra; nessuna ricerca ancora", a["macchina"] == "pc2" and registro.macchina() == "pc2"
          and len(a["dati"]) == 1 and a["dati"]["ultima barra (UTC)"].iloc[0] == df.index[-1] and len(a["ricerche"]) == 0)
    check("2. un nome della macchina con caratteri non ammessi: errore", errore(lambda: vf.avvio(d, "pc 2/x")))

    vuota = os.path.join(radice, "vuota")
    os.makedirs(vuota)
    corta = os.path.join(radice, "corta")
    sintetici.scrivi_storico(corta, SPOT, "M15", df.iloc[: len(df) // 2])
    with _cella_1():
        ferma = errore(lambda: _zitto(_classifica, vuota), ValueError, "La cella si ferma")
        ferma_corta = errore(lambda: _zitto(_classifica, corta), ValueError, "La cella si ferma")
    check("3. senza dati, o con dati che non coprono la cassaforte: la cella 1 si ferma e dice perché; nessuna cartella "
          "scritta", ferma and ferma_corta and _nessuna_ricerca(vuota) and _nessuna_ricerca(corta))
    check("4. un profilo che non c'è, un simbolo fuori dal profilo, un timeframe non previsto o un H teorico non intero: "
          "errore", errore(lambda: vf.classifica(d, "KRAKEN_SPOT", "ETH", "M15"))
          and errore(lambda: vf.classifica(d, "BYBIT_SPOT", "ADA", "M15"))
          and errore(lambda: vf.classifica(d, "BYBIT_SPOT", "ETH", "M2"))
          and errore(lambda: vf.classifica(d, "BYBIT_SPOT", "ETH", "M15", orizzonte=2.5)))

    with _cella_1():
        st, testo_1 = _parlato(_classifica, d)
        st2 = _zitto(_classifica, d)
    prove_cella_1 = _prove_studio(st)
    sopra = st.classifica[st.classifica["posto"] > 0]
    check("5. 1 · Dati e classifica: lo studio nuovo, poi la stessa cella rieseguita lo rilegge (stessa cartella, stessa "
          "classifica); la classifica sul solo lato long dello spot, H teorico 16 barre; i blocchi tolti sono quelli "
          "del timeframe e i filtri di flusso (Bybit)",
          not st.letto and st2.letto and st.cartella == st2.cartella and st.classifica.equals(st2.classifica)
          and len(st.classifica) > 0 and set(st.classifica["lato"]) == {"long"} and len(sopra) > 0
          and st.config["classifica"]["orizzonte"] == 16 and st.esclusi == blocchi_esclusi("M15", [SPOT])
          and "Classifica a 16 barre, pezzo di ricerca, prima dei costi: " in testo_1 and "(riletta)" not in testo_1,
          f"{len(st.classifica)} misurati, {len(sopra)} sopra zero")
    check("5b. docs/89 §6: la cella 1 scrive nel conto una prova per trigger e lato misurato; rieseguita non le "
          "scrive due volte", prove_cella_1 == len(st.classifica) > 0 and _prove_studio(st2) == prove_cella_1,
          f"{prove_cella_1} prove della classifica")
    senza_u = tuple(b for b in BLOCCHI if b not in ("X0", "X3"))
    with _cella_1(blocchi=senza_u):
        ferma_u = errore(lambda: _zitto(_classifica, d), ValueError, "un'uscita")
    check("6. se non resta un'uscita la cella 1 si ferma", ferma_u)

    print("\n2 · Portafoglio e curva")
    pf, testo_2 = _parlato(vf.curva, st, quanti_long=2, quanti_short=0)
    H = st.config["classifica"]["orizzonte"]
    file_curva = os.path.join(st.cartella, f"curva_L{len(pf.portafoglio[1])}_S0.csv")
    letta = pd.read_csv(file_curva) if os.path.exists(file_curva) else pd.DataFrame()
    check("6b. il portafoglio = i primi 2 long sopra zero della classifica; la curva da 1 a 2 × H barre, salvata nella "
          "cartella dello studio; sotto, chiusa, la curva in numeri (docs/93 voce 25)",
          pf.portafoglio[1] == list(sopra["blocco"].head(2)) and not pf.portafoglio.get(-1)
          and list(pf.curva["H"]) == list(range(1, 2 * H + 1)) and len(letta) == len(pf.curva)
          and "[dettaglio] La curva in numeri" in testo_2, str(pf.portafoglio))
    check("6c. un portafoglio vuoto (0 long e 0 short): la cella 2 si ferma e dice perché",
          errore(lambda: _zitto(vf.curva, st, quanti_long=0, quanti_short=0), ValueError, "il portafoglio è vuoto"))

    print("\n3 · La ricerca")
    righe = []
    vero = vf._stampa_avanzamento

    def spia():
        f = vero()

        def avanza(x):
            righe.append(x)
            f(x)
        return avanza

    vf._stampa_avanzamento = spia
    try:
        r, testo_3 = _parlato(vf.ricerca, pf, orizzonte_long=16, orizzonte_short=8, data=DATA)
    finally:
        vf._stampa_avanzamento = vero
    with open(os.path.join(r.cartella, vf.FILE_RIEPILOGO), encoding="utf-8") as f:
        riep = json.load(f)
    check("7. la ricerca finisce; l'avanzamento arriva teoria per teoria (turno 1, turno 2, altopiano, prove che crescono)",
          r.finita and righe and [x["fase"] for x in righe] == (["turno 1"] * r.imbuto["turno_1"]
                                                                + ["turno 2"] * r.imbuto["turno_2"]
                                                                + ["altopiano"] * r.imbuto["passo_2"])
          and r.imbuto["turno_2"] > 0
          and [x["prove"] for x in righe] == sorted(x["prove"] for x in righe)
          and righe[-1]["prove"] + r.imbuto["altopiano"] == r.prove
          and max(x["numero"] for x in righe if x["fase"] == "turno 1") == r.imbuto["turno_1"],
          "le ultime prove sono quelle della selezione, una per sopravvissuta")
    check("8. riepilogo.json: imbuto, prove, lo stesso elenco dei blocchi tolti della cella 1, la classifica, il "
          "portafoglio e la durata dei due lati",
          riep["imbuto"] == r.imbuto and riep["prove"] == r.prove and riep["blocchi_esclusi"] == st.esclusi
          and riep["finita"] and riep["classifica"] == {"orizzonte": 16, "misurati": len(st.classifica)}
          and riep["portafoglio"] == {"long": pf.portafoglio[1], "short": []}
          and riep["durata"] == {"long": 16, "short": 8}
          and "Durata 16 barre long, 8 short · " in testo_3 and "Ricerca finita: " in testo_3)
    righe.clear()
    r2 = _zitto(vf.ricerca, pf, orizzonte_long=16, orizzonte_short=8, data="20270101")
    check("9. rieseguita (anche un altro giorno): riprende da dove era, nessuna prova in più, stesso imbuto; le prove "
          "della classifica sono ancora quelle della cella 1",
          r2.id_ricerca == r.id_ricerca and r2.prove == r.prove and r2.imbuto == r.imbuto and not righe
          and _prove_studio(st) == prove_cella_1)
    e_ref = lancia(vf.config_ricerca(pf, 16, 8), os.path.join(radice, "senza_avanzamento"), verbose=False,
                   data=DATA) if _copia(d, os.path.join(radice, "senza_avanzamento")) else None
    check("10. avanzamento non cambia la ricerca: la stessa senza avanzamento ha le stesse tabelle",
          e_ref is not None and e_ref.passo_1.equals(r.passo_1) and e_ref.passo_2.equals(r.passo_2)
          and e_ref.selezione.tabella.equals(r.selezione.tabella))
    check("10b. H di un lato non intero: la cella 3 si ferma prima di ogni calcolo",
          errore(lambda: _zitto(vf.ricerca, pf, orizzonte_long=0, orizzonte_short=8), ValueError, "H long"))

    print("\n4 · L'imbuto e 5 · Le strategie rimaste")
    imb = _zitto(vf.imbuto, r)
    check("11. l'imbuto ha la classifica e il portafoglio in testa, poi i passi della ricerca, con i due turni, e la "
          "cassaforte ancora a zero",
          list(imb["quante"])[:10] == [r.imbuto[k] for k in ("classifica", "portafoglio", "turno_1",
                                                               "turno_1_tenute", "turno_2", "turno_2_tenute",
                                                               "passo_2", "altopiano", "selezione", "scelte")]
          and list(imb["passo"])[:4] == ["classifica: trigger misurati", "portafoglio: trigger", "turno 1: teorie",
                                         "turno 1: tenute"]
          and r.imbuto["classifica"] == len(st.classifica) and r.imbuto["portafoglio"] == len(pf.portafoglio[1])
          and list(imb["quante"])[10:] == [0, 0])
    # (15/11) i motivi di scarto della 4 raggruppati per tipo: una riga per tipo, con il numero
    # sul mercato sintetico le scartate possono mancare: la selezione di prova ha i motivi di XRP perp H1 del 15/11
    import dataclasses
    from types import SimpleNamespace
    prova = ["condizione 2: totale / drawdown 0.31, sotto 0.5"] * 2 + [
        "condizione 2: totale / drawdown -0.94, sotto 0.5", "condizione 2: 40 trade, meno di 50",
        "condizione 2: 12 trade, meno di 50", "EV netto -0.0123 ATR, non sopra zero"]
    finta = pd.concat([r.selezione.tabella, pd.DataFrame({"esito": ["scartata"] * len(prova), "motivo": prova})],
                      ignore_index=True)
    r_prova = dataclasses.replace(r, selezione=SimpleNamespace(tabella=finta))
    visti_dettagli, vero_dettaglio = [], vf._dettaglio
    vf._dettaglio = lambda titolo, *tabelle: visti_dettagli.append((titolo, tabelle))
    try:
        _zitto(vf.imbuto, r_prova)
    finally:
        vf._dettaglio = vero_dettaglio
    scarti = next(t[0][1] for titolo, t in visti_dettagli if titolo == "I motivi di scarto")
    sel = scarti[scarti["passo"] == "selezione"]
    scartate = finta[finta["esito"] == "scartata"]
    casi = {"condizione 2: 40 trade, meno di 50": "condizione 2, meno di 50 trade",
            "condizione 2: il trade migliore pesa il 17.2% dei guadagni, oltre il 15%":
                "condizione 2, il trade migliore pesa oltre il 15% dei guadagni",
            "condizione 2: totale / drawdown 0.31, sotto 0.5": "condizione 2, totale / drawdown sotto 0,5",
            "EV netto -0.0123 ATR, non sopra zero": "EV netto in ATR non sopra zero",
            "nessuna delle 3 candidate regge l'altopiano": "nessuna candidata regge l'altopiano",
            "budget dell'altopiano finito (60 prove)": "budget dell'altopiano finito (60 prove)",
            "nessuna strategia passa la condizione 1": "nessuna strategia passa la condizione 1"}
    sbagliati = {k: vf.tipo_motivo(k) for k, v in casi.items() if vf.tipo_motivo(k) != v}
    check("11b. (15/11) i motivi di scarto della 4 per tipo: una riga per tipo con il numero (per esempio «condizione 2, "
          "meno di 50 trade»), non una per valore; la somma è il numero delle scartate (dal 20/11, docs/82 §14.3, "
          "senza P(EV<0))",
          not sbagliati and sel["motivo"].is_unique and int(sel["quante"].sum()) == len(scartate)
          and set(sel["motivo"]) == set(scartate["motivo"].map(vf.tipo_motivo)),
          f"{len(scartate)} scartate in {len(sel)} righe; sbagliati {sbagliati}")
    tab = _zitto(vf.strategie_rimaste, r)
    ordine = [vf.ORDINE_ESITI[x] for x in tab["esito"]]
    check("12. le strategie rimaste numerate da 1, prima le scelte; ogni riga ha la regola in parole",
          list(tab["numero"]) == list(range(1, len(tab) + 1)) and ordine == sorted(ordine)
          and all(x.startswith("Entra ") for x in tab["regola"]))
    check("12b. (docs/88 §2) il gemello non c'è più: nessuna colonna del gemello nella 5",
          not any("gemell" in c for c in tab.columns))
    mostrate, chiuse = [], {}
    vero_m, vero_d = vf._mostra, vf._dettaglio
    vf._mostra = lambda *t, **k: mostrate.extend(df for _, df in t)
    vf._dettaglio = lambda titolo, *t: chiuse.update({titolo: t[0][1]})
    try:
        _zitto(vf.strategie_rimaste, r)
    finally:
        vf._mostra, vf._dettaglio = vero_m, vero_d
    principale = mostrate[0] if mostrate else pd.DataFrame()
    fam_sel = r.selezione.tabella.set_index("id_strategia")["famiglia"]
    attesi = [int((fam_sel == fam_sel[i]).sum()) - 1 for i in tab.loc[tab["esito"] == "scelta", "id_strategia"]]
    stessa = next((v for k, v in chiuse.items() if k.startswith("Stessa famiglia")), pd.DataFrame())
    num_di = dict(zip(tab["id_strategia"], tab["numero"]))
    di_quale = [num_di[fam_sel[i]] for i in tab.loc[tab["esito"] == "stessa famiglia", "id_strategia"]]
    check("V6b. (docs/92 §2, docs/93 §6) la cella 5 mostra solo le «scelta», con «simili» = quante altre strategie "
          "della sua famiglia passano la selezione (D1), senza «esito» e senza i numeri della ricerca; niente sezioni "
          "«stessa famiglia» e scartate; i numeri sono quelli di numerate; la tabella ritornata ha ancora tutte le righe",
          len(principale) and list(principale["numero"]) == list(tab.loc[tab["esito"] == "scelta", "numero"])
          and list(principale["simili"]) == attesi and "esito" not in principale
          and not any("ricerca" in col for col in principale.columns) and not stessa.columns.size
          and not any(k.startswith("Le scartate") for k in chiuse) and len(di_quale) == len(tab[tab["esito"] == "stessa famiglia"])
          and list(tab["numero"]) == list(vf.numerate(r)["numero"]) and "simili" in tab.columns,
          f"simili {list(principale.get('simili', []))}, colonne {list(principale.columns)}")
    sc = tab[tab["esito"] == "scelta"]
    check("PU11. (D1) la cella 5: «EV selezione (%)» = l'EV in bp della tabella ritornata diviso 100, al bit",
          len(principale) and np.array_equal(principale["EV selezione (%)"].to_numpy(),
                                             sc["EV selezione (bp)"].to_numpy(dtype=float) / 100.0))

    print("\n7 · La cassaforte")
    prima = _registro_bytes(d)
    vuoto = _zitto(vf.cassaforte, r, "")
    check("13. campo vuoto: non entra niente, il registro non cambia", vuoto is None and _registro_bytes(d) == prima)
    import inspect
    check("14. (10/11) nessuna frase di conferma: la cella 7 ha solo il campo dei numeri",
          list(inspect.signature(vf.cassaforte).parameters) == ["r", "strategie"] and not hasattr(vf, "FRASE_CONFERMA"))
    fam = tab[tab["esito"] != "scelta"]
    non_scelta = (errore(lambda: _zitto(vf.cassaforte, r, str(int(fam["numero"].iloc[0]))))
                  if len(fam) else True)
    check("15. numeri sbagliati (lettere, fuori tabella) o una strategia non «scelta»: errore; il registro non cambia",
          errore(lambda: vf.cassaforte(r, "uno")) and errore(lambda: vf.cassaforte(r, "99")) and non_scelta and _registro_bytes(d) == prima)
    c, m7, c7, _, _ = _spia(vf.cassaforte, r, "tutte le scelte")
    v7 = next((t for _, t in m7 if "EV cassaforte (%)" in t.columns), pd.DataFrame())
    pm7 = next(iter(c7.get("Simbolo per simbolo (solo da leggere: la strategia vale per tutta la lista)", ())), ("", None))[1]
    ordine = c.tabella.assign(n=c.tabella["id_strategia"].map(dict(zip(tab["id_strategia"], tab["numero"])))) \
        .sort_values("n")
    check("PU12. (D1, docs/93 voce 50) la cella 7: «La cassaforte · dal … al …»; «EV cassaforte (%)» e l'EV per moneta "
          "in % = i bp ÷ 100, al bit", len(v7) and np.array_equal(v7["EV cassaforte (%)"].to_numpy(),
                                                                 ordine["ev_bp"].to_numpy(dtype=float) / 100.0)
          and pm7 is not None and np.array_equal(np.sort(pm7["EV cassaforte (%)"].to_numpy()),
                                                 np.sort(c.per_moneta["ev_bp"].to_numpy(dtype=float) / 100.0)))
    scelte = list(tab[tab["esito"] == "scelta"]["id_strategia"])
    n_ingressi = len(_eventi(d, INGRESSO))
    check("16. «tutte le scelte»: entrano le scelte, un ingresso e un esito nel registro; niente gemello (docs/88 §2)",
          c is not None and sorted(c.trade) == sorted(scelte) and n_ingressi == 1 and len(_eventi(d, ESITO)) == 1
          and not any("gemell" in x for x in c.tabella.columns)
          and not any("gemelli_meglio" in x for x in _eventi(d, ESITO)[0]["risultati"]))
    c2 = _zitto(vf.cassaforte, r, "tutte le scelte")
    dopo = _registro_bytes(d)
    c3 = _zitto(vf.cassaforte, r, "")
    check("17. (10/11) rieseguita con i numeri: un ingresso e un esito in più, stesso esito; con il campo vuoto: "
          "nessun ingresso, registro identico, stesso esito",
          len(_eventi(d, INGRESSO)) == 2 and len(_eventi(d, ESITO)) == 2 and c2.tabella.equals(c.tabella)
          and _registro_bytes(d) == dopo and c3.tabella.equals(c.tabella))
    imb2 = _zitto(vf.imbuto, r)
    check("18. l'imbuto legge la cassaforte dal registro: entrate e passate",
          list(imb2["quante"])[10] == len(scelte) and list(imb2["quante"])[11] == int((c.tabella["esito"] == "passa").sum()))

    print("\n8 · MM, stress test e verifica dei trade")
    catalogo = stato_registro()
    numero = int(tab[tab["id_strategia"] == scelte[0]]["numero"].iloc[0])
    check("19. un trade da vedere scritto male, o una strategia non entrata: errore prima di ogni calcolo",
          errore(lambda: vf.mm_e_stress(r, numero, trade_da_vedere="tre")) and (
              errore(lambda: vf.mm_e_stress(r, int(fam["numero"].iloc[0]))) if len(fam) else True)
          and stato_registro() == catalogo)
    lab_prima = _testi_lab()
    aiutanti = {n: getattr(vetrina, n) for n in vf._AIUTANTI}
    schermo = io.StringIO()
    with contextlib.redirect_stdout(schermo):
        out = vf.mm_e_stress(r, numero, simulazioni=200, simulazioni_stress=500, trade_da_vedere="1")
    visto = schermo.getvalue()
    with open(out["percorso"], encoding="utf-8") as f:
        salvato = json.load(f)
    check("20. money management, stress test e sempre la verifica: le regole tutte OK; il riassunto è salvato; il "
          "catalogo torna com'era", (out["verifica"]["regole"]["Esito"] == "OK").all()
          and salvato["verifica"]["regole"] and salvato["mm"]["percentuale"] == out["mm"]["f"]
          and salvato["stress"]["controllo"] and stato_registro() == catalogo,
          f"{len(out['verifica']['regole'])} regole")
    check("21. nella 8 nessun rimando alle schermate del Lab e nessun nome FAB_SES_…: la lente dice il nome del blocco",
          "schermat" not in visto.lower() and "FAB_SES" not in visto and "Trigger scattato" in visto
          and any(x in visto for x in ("Donchian", "RSI ", "E5 ·")))
    from engine.fabbrica import sessione as ses_mod
    vero_stress = ses_mod.stress_test

    def rotto(*a, **k):
        raise RuntimeError("errore a metà della cella 8")

    ses_mod.stress_test = rotto
    try:
        fermata = errore(lambda: _zitto(vf.mm_e_stress, r, numero, simulazioni=200), RuntimeError)
    finally:
        ses_mod.stress_test = vero_stress
    check("22. dopo la 8, anche fermata da un errore a metà, le funzioni del Lab sono le stesse e stampano esattamente "
          "i testi di prima; il catalogo è pulito", fermata and all(getattr(vetrina, n) is f for n, f in aiutanti.items())
          and _testi_lab() == lab_prima and stato_registro() == catalogo)
    # (15/11) il valore di 1 pip e di 1 bp con 1 lotto mai «0,00 $»; ogni testo che non era zero resta identico
    fz, f2 = vetrina._fmt_non_zero, vetrina._fmt
    valori = [float(x) for x in np.concatenate([np.geomspace(1e-9, 1e7, 4001), -np.geomspace(1e-9, 1e7, 401),
                                                 [0.0, 0.005, 0.0049, 0.015, 0.1, 9.0, 0.91 / 10_000]])]
    diversi = [v for v in valori if f2(v) not in ("0,00", "-0,00") and fz(v) != f2(v)]
    altri = [None, float("nan"), 3, True, "testo", np.float64(9.123)]
    check("22b. (15/11) il valore di 1 pip e di 1 bp con 1 lotto: 0,000091 e 0,0001 invece di «0,00»; ogni numero che "
          "non si leggeva zero è scritto identico (il Lab e la Grid Search non cambiano); nella 8 nessun «0,00 $»",
          fz(0.91 / 10_000) == "0,000091" and fz(0.0001) == "0,0001" and fz(-0.0000123) == "-0,000012"
          and fz(0.0) == "0,00" and not diversi and all(fz(x) == f2(x) for x in altri)
          and "(0,00 $ per pip)" not in visto and "con 1 lotto                                                    0,00 $"
          not in visto, f"{len(valori)} valori, diversi {diversi[:3]}")

    print("\n9 · Le schede")
    fatte = _zitto(vf.schede, r)
    testi = {}
    for m, j in fatte:
        with open(m, encoding="utf-8") as f:
            testi[os.path.basename(m)[:-3]] = f.read()
    con_mm = testi.get(scelte[0], "")
    check("23. una scheda .md e .json per ogni strategia entrata; quella con la 8 porta verifica e money management, "
          "le altre dicono «esegui la 8»", len(fatte) == len(scelte) and "Rischio a ogni trade" in con_mm
          and "esegui la 8" not in con_mm.split("## Blocchi")[0]
          and all("esegui la 8" in t for k, t in testi.items() if k != scelte[0]))
    import re
    from engine.fabbrica.schede import _virgola
    cammino = con_mm.split("## Il cammino")[1].split("Decide l'EV netto")[0]
    motivi = [r_.split("|")[-2].strip() for r_ in cammino.strip().splitlines()[2:]]
    from engine.fabbrica.schede import leggi_scheda, testo_md
    sc_mm = leggi_scheda(next(j for m, j in fatte if os.path.basename(m)[:-3] == scelte[0]))
    due_anni = testo_md({**sc_mm, "parametri_mm": {**(sc_mm.get("parametri_mm") or {}), "anni": 2}})
    check("23b. (15/11) scheda .md: «1 anno» al singolare (2 anni al plurale)",
          ", 1 anno, modello" in con_mm and "1 anni" not in con_mm and ", 2 anni, modello" in due_anni)
    check("23c. (15/11) scheda .md: i numeri dei motivi del cammino con la virgola («EV netto -0,0123 ATR»); il .json "
          "resta com'è", _virgola("EV netto -0.0123 ATR") == "EV netto -0,0123 ATR"
          and _virgola("92 prove di zoom, 1 di altopiano") == "92 prove di zoom, 1 di altopiano"
          and _virgola(None) == "" and motivi and not any(re.search(r"\d\.\d", m_) for m_ in motivi),
          f"motivi {motivi}")
    a2 = _zitto(vf.avvio, d, "pc2")
    riga = a2["ricerche"].iloc[0]
    check("24. Avvio dopo la cassaforte: la ricerca, le strategie entrate e la fine dell'ultima cassaforte usata "
          "(09/11: niente più «barre dopo», la finestra scorrevole non c'è più)",
          riga["ricerca"] == r.id_ricerca and riga["entrate in cassaforte"] == len(scelte)
          and riga["ultima cassaforte usata fino al"] == vf._data(c.tratto["a"])
          and "barre dopo" not in a2["ricerche"].columns, riga["ultima cassaforte usata fino al"])
    check("25. i file di questa macchina hanno il nome scritto nell'Avvio (registro_pc2.jsonl, prove_pc2.csv)",
          os.path.exists(os.path.join(cartella_asset(d, [SPOT], "M15"), "registro_pc2.jsonl"))
          and os.path.exists(os.path.join(r.cartella, "prove_pc2.csv")))
    return r, st


def _testi_lab() -> str:
    """Quello che stampano gli aiutanti del Lab con testi che la fabbrica riscriverebbe (rimandi e nomi FAB_SES_…)."""
    t = "Poi vai alla schermata 9. Trigger FAB_SES_1_DONCHIAN; drawdown dalla schermata 7."
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        vetrina._riquadro(t, t, t)
        vetrina._nota(t)
        vetrina._avviso(t)
        vetrina._spiegazione(t, t)
        vetrina._titolo(t)
        vetrina._mostra((t, pd.DataFrame({"a": [t]})))
        vetrina._dettaglio(t, (t, pd.DataFrame({"a": [t]})))
    return buf.getvalue()


def _prove_studio(st) -> int:
    """Le righe della classifica (fase «classifica») nel file delle prove dello studio, su questa macchina."""
    p = registro.FileProve(st.cartella).percorso
    if not os.path.exists(p):
        return 0
    return int((pd.read_csv(p, dtype=str, keep_default_na=False)["fase"] == FASE_CLASSIFICA).sum())


def _nessuna_ricerca(cartella) -> bool:
    base = cartella_asset(cartella, [SPOT], "M15")
    return not os.path.isdir(base) or not os.listdir(base)


def _copia(da, a) -> bool:
    """Lo stesso CSV in un'altra cartella, per una ricerca da capo (lancia rifà lo studio)."""
    os.makedirs(a, exist_ok=True)
    with open(os.path.join(da, f"{SPOT}_M15.csv"), "rb") as f, open(os.path.join(a, f"{SPOT}_M15.csv"), "wb") as g:
        g.write(f.read())
    return True


def _d1(radice):
    print("\nD1: mostra i blocchi tolti e prosegue")
    d = os.path.join(radice, "D1")
    # 1.300 giornate di ricerca, come i dati veri (circa 1.276)
    confini = {"inizio": "2024-01-01 00:00", "ricerca_ore": 24 * 1300, "selezione_ore": 24 * 300,
               "cassaforte_ore": 24 * 100}
    sintetici.scrivi_storico(d, SPOT, "D1", _mercato(1440, confini, extra=5))
    with _cella_1(confini=confini, blocchi=None):
        st = _zitto(_classifica, d, "D1")
    tolti = {e["blocco"]: e["tipo"] for e in st.esclusi}
    check("26. D1 con la config standard: la cella 1 elenca i 24 blocchi tolti con il motivo (F20 limite logico) e i 10 "
          "filtri di flusso (Bybit), e prosegue: la classifica c'è", len(st.classifica) > 0 and len(tolti) == 34
          and tolti.get("F20_SESSION_OVERLAP") == LIMITE_LOGICO and "F20_SESSION_OVERLAP" not in st.config["blocchi"]
          and "FLUSSO_SBIL_BASSO" in tolti, f"{len(st.classifica)} misurati, {len(tolti)} tolti")


def _parlato(funzione, *a, **k):
    """(risultato, testo stampato); se si ferma, (l'errore, testo stampato)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            return funzione(*a, **k), buf.getvalue()
        except Exception as e:  # noqa: BLE001
            return e, buf.getvalue()


def _dati_e_confini(radice):
    print("\n1 · Dati e classifica: i dati a ogni avvio e i confini sull'ultima barra (09/11)")
    from engine.fabbrica.config import confini_standard
    d = os.path.join(radice, "giu")
    df = _mercato()
    p = sintetici.scrivi_storico(d, SPOT, "M15", df)
    with open(p, "rb") as f:
        prima = f.read()
    giu = _Exchange()
    vf._scarica = _con_exchange(giu)
    with _cella_1():
        st, testo = _parlato(_classifica, d)
    with open(p, "rb") as f:
        dopo = f.read()
    fino = vf._data(df.index[-1] + pd.Timedelta(minutes=15))
    check("27. exchange irraggiungibile: avviso «exchange non raggiungibile: uso i dati fino a …» con la chiusura "
          "dell'ultima barra, il CSV resta quello di prima ed è letto: la classifica c'è",
          isinstance(st, Studio) and giu.chiamate > 0 and dopo == prima and len(st.classifica) > 0
          and f"Exchange non raggiungibile: uso i dati fino a {fino} UTC" in testo, fino)

    nuova = os.path.join(radice, "nuova", "dati")             # la cartella non c'è: la cella la crea
    with _cella_1():
        _, testo_n = _parlato(_classifica, nuova)
    check("28. cartella dei dati che non c'è e exchange irraggiungibile: la cartella si crea, la cella si ferma perché "
          "il CSV non c'è e non si scarica", os.path.isdir(nuova) and isinstance(_, ValueError)
          and "La cella si ferma" in str(_) and not os.listdir(nuova))

    print("\nD1 dal 02/01/2020, l'exchange dà 6 barre nuove; config standard (confini calcolati)")
    d1 = os.path.join(radice, "D1_standard")
    tutto = sintetici.mercato_piantato(2_500, seme=5, minuti=1440, inizio="2020-01-02", prezzo=2_000.0)
    sintetici.scrivi_storico(d1, SPOT, "D1", tutto.iloc[:-6])
    vf._scarica = _con_exchange(_Exchange(tutto))
    st, testo = _parlato(_classifica, d1, "D1")
    ultima = tutto.index[-1]
    attesi = confini_standard("D1", ultima)
    ok = isinstance(st, Studio)
    lim = Confini.da_config(st.config["confini"]).limiti() if ok else {}
    check("29. dati aggiornati: «dati aggiornati fino a …» con la chiusura dell'ultima barra nuova; i confini della "
          "config sono quelli calcolati su quella barra, con le ore nella config; la cella mostra le date dei tre pezzi",
          ok and st.config["confini"] == attesi and lim["cassaforte"][1] == ultima + pd.Timedelta(days=1)
          and f"Dati aggiornati al {vf._data(ultima + pd.Timedelta(days=1))} UTC, 1 simbolo." in testo
          and all(vf._data(lim[x][0]) in testo for x in ("ricerca", "selezione", "cassaforte")),
          f"{attesi}" if ok else repr(st)[:300])

    print("\nH4: due lanci della cella 1 nello stesso giorno UTC, con barre nuove in mezzo (09/11, correzione PR #109)")
    from engine.fabbrica.config import impronta_config
    h4 = os.path.join(radice, "H4_stesso_giorno")
    ultima = pd.Timestamp("2026-11-05 16:00", tz="UTC")                 # chiude alle 20:00: stesso giorno
    n = int((ultima - pd.Timestamp("2020-01-02", tz="UTC")) / pd.Timedelta(hours=4)) + 1
    # 2 decimali sui prezzi e 3 sul volume, come i CSV veri: lo studio si rilegge solo se il pezzo di ricerca è lo
    # stesso al bit, e con decimali lunghi il CSV riscritto dall'aggiornamento non rilegge al bit
    tutto = sintetici.mercato_piantato(n, seme=11, minuti=240, inizio="2020-01-02", prezzo=2_000.0).round(
        {"Open": 2, "High": 2, "Low": 2, "Close": 2, "Volume": 3})
    sintetici.scrivi_storico(h4, SPOT, "H4", tutto.iloc[:-3])           # fino alla barra delle 04:00
    vf._scarica = _con_exchange(_Exchange())                            # primo lancio: exchange irraggiungibile
    primo, _t1 = _parlato(_classifica, h4, "H4")
    vf._scarica = _con_exchange(_Exchange(tutto))                       # secondo: arrivano le barre fino alle 16:00
    secondo, t2 = _parlato(_classifica, h4, "H4")
    ok = isinstance(primo, Studio) and isinstance(secondo, Studio)
    check("31. stesso giorno UTC, barre nuove fra i due lanci: stessi confini (fine alla mezzanotte del 05/11), stessa "
          "impronta, stesso studio: il secondo lancio lo rilegge",
          ok and "Dati aggiornati al 05/11/2026 20:00 UTC, 1 simbolo." in t2
          and impronta_config(primo.config) == impronta_config(secondo.config)
          and primo.cartella == secondo.cartella and not primo.letto and secondo.letto
          and Confini.da_config(secondo.config["confini"]).limiti()["cassaforte"][1]
          == pd.Timestamp("2026-11-05", tz="UTC"),
          f"{primo.cartella} e {secondo.cartella}" if ok else f"{primo!r} {secondo!r}"[:300])
    vf._scarica = _con_exchange(_Exchange())



def _volume_comprato(radice):
    print("\n1 · Dati e classifica: il volume comprato a mercato (05/12, docs/87 §2)")
    perp = "BINANCE_PERP_BTCUSDT"
    d = os.path.join(radice, "volume_comprato")
    # 2 decimali sui prezzi e 3 sul volume, come i CSV veri: con decimali lunghi read_csv non rilegge al bit e le barre
    # si conterebbero come «prezzi diversi sull'exchange»
    tutto = _mercato(minuti=60, extra=0).iloc[:3000].round({"Open": 2, "High": 2, "Low": 2, "Close": 2, "Volume": 3})
    p_csv = sintetici.scrivi_storico(d, perp, "H1", tutto.iloc[:-5])   # il CSV di prima: senza la colonna
    pd.read_csv(p_csv, index_col=0).drop(columns="TakerBuyVolume").to_csv(p_csv)
    vf._scarica = _con_exchange(_Exchange12(tutto))
    r1, t1 = _parlato(vf.aggiorna_dati, d, perp, "H1")
    r2, t2 = _parlato(vf.aggiorna_dati, d, perp, "H1")
    _, t3 = _parlato(vf._volume_comprato, {perp: r2})
    ok = isinstance(r1, dict) and isinstance(r2, dict)
    check("VC1. CSV di prima su Binance: la cella 1 dice, dopo «Aggiorno …», che riscarica la storia per il volume "
          "comprato, con il tempo; al lancio dopo non lo dice più; completo, nessuna riga (docs/93 voce 13)",
          ok and "riscarico la storia per il volume comprato a mercato, meno di un minuto" in t1
          and t1.index("Aggiorno") < t1.index("riscarico") and "riscarico" not in t2
          and r1["volume_comprato"]["senza_valore"] == 0 and r1["ohlcv_diversi"] == 0
          and "Volume comprato" not in t3, (t1 + t3)[-400:])
    altre = {perp: {"volume_comprato": {"senza_valore": 12, "sopra_volume": 1, "negativi": 0}, "ohlcv_diversi": 2},
             "BINANCE_PERP_ETHUSDT": {"volume_comprato": {"senza_valore": 0, "sopra_volume": 0, "negativi": 0},
                                      "ohlcv_diversi": 0}}
    _, t4 = _parlato(vf._volume_comprato, altre)
    _, t5 = _parlato(vf._volume_comprato, {SPOT: {"volume_comprato": {"senza_valore": 10}, "ohlcv_diversi": 0}})
    check("VC2. barre senza valore, comprato sopra il volume e prezzi diversi nel riscaricamento si dicono moneta per "
          "moneta; su Bybit una riga sola: non lo dà",
          "Volume comprato a mercato: BTC 12 barre senza valore; ETH completo." in t4
          and "BTC: 1 barre con il comprato sopra il volume" in t4 and "BTC: 2 barre hanno oggi sull'exchange prezzi" in t4
          and "Volume comprato a mercato: Bybit non lo dà" in t5, t4[-400:])
    vf._scarica = _con_exchange(_Exchange())


def _c2(radice, r, st):
    print("\nI testi delle celle 1 e 3; la stima del tempo; le ricerche delle versioni precedenti")
    da, a = vf.stima_minuti(370_200, 123_752, 3)
    check("32. (15/11, D6) la stima della cella 3 viene dalla velocità vera delle due ricerche della versione 3 del 15/11 "
          "(BTC perp M15: 487 prove al secondo; ETH perp H1: 1.064, con 3 processi, in proporzione alle barre): 370.200 "
          "prove su 123.752 barre fanno circa 13–23 minuti; con 1 processo di più, con meno barre di meno",
          vf.RICERCHE_VERE == ((268_322, 551.494, 123_801), (221_703, 208.287, 30_950))
          and round(da) == 13 and round(a) == 23
          and vf.stima_minuti(370_200, 123_752, 1)[0] > da and vf.stima_minuti(370_200, 123_752 // 4, 3)[1] < a / 3,
          f"{da:.1f}–{a:.1f} minuti")
    d = os.path.join(radice, "M15")
    with _cella_1():
        _, testo = _parlato(_classifica, d)
    pf = _zitto(vf.curva, st, quanti_long=2, quanti_short=0)
    _, testo_3 = _parlato(vf.ricerca, pf, orizzonte_long=16, orizzonte_short=8, data=DATA)
    sopra = int((st.classifica["posto"] > 0).sum())
    check("33. la cella 1 mostra la classifica in una riga (misurati, sopra zero per lato, prove nel conto), i filtri di "
          "flusso che non ci sono su Bybit e le prime righe; la 3 una riga con durata e stima, senza teorie e prove massime "
          "(docs/93 voce 28)",
          f"Classifica a 16 barre, pezzo di ricerca, prima dei costi: {len(st.classifica)} trigger e lati misurati "
          f"(almeno {st.config['classifica']['min_eventi']} eventi sommando i simboli; una prova ciascuno, scritta nel "
          f"conto); sopra zero {sopra} long." in testo
          and "Filtri di flusso: non ci sono (" in testo and f"I primi {min(vf.MOSTRATI, sopra)} long" in testo
          and "(riletta)" in testo and "Turno 1: " not in testo_3 and "turno 2: al massimo" not in testo_3
          and "minut" in testo_3 and "Durata 16 barre long, 8 short · " in testo_3, testo[testo.find("Classifica"):][:300])
    import dataclasses
    from engine.fabbrica.config import VERSIONE
    with open(os.path.join(r.cartella, "config.json"), encoding="utf-8") as f:
        cfg_ora = json.load(f)
    vecchie = []
    for v in range(1, VERSIONE):
        cartella_v = os.path.join(cartella_asset(d, [SPOT], "M15"), f"202611{v:02d}_versione{v}")
        os.makedirs(cartella_v)
        with open(os.path.join(cartella_v, "config.json"), "w", encoding="utf-8") as f:
            json.dump(dict(cfg_ora, versione=v), f)
        vecchie.append(dataclasses.replace(r, cartella=cartella_v, id_ricerca=f"202611{v:02d}_versione{v}"))
    ferme = [errore(lambda f=f, rr=rr: _zitto(f, rr, *a), ValueError, vf.VERSIONE_VECCHIA) for rr in vecchie
             for f, a in ((vf.strategie_rimaste, ()), (vf.cassaforte, ("1",)), (vf.mm_e_stress, (1,)), (vf.schede, ()))]
    check("34. una ricerca di una versione da 1 a 9 aperta dalle celle 5–9 si ferma con «ricerca non trovata: è una "
          "ricerca di una versione precedente della fabbrica, rilancia le celle 1–3 per una ricerca nuova» (docs/89)",
          VERSIONE == 10 and all(ferme) and len(ferme) == 4 * 9
          and vf.VERSIONE_VECCHIA == "ricerca non trovata: è una ricerca di una versione precedente della fabbrica, "
                                     "rilancia le celle 1–3 per una ricerca nuova", str(ferme))
    from engine.fabbrica.config import controlla_config
    check("35. le config dalla versione 1 alla 9 non si rilanciano: la ricerca ha una strada sola, la versione 10 "
          "(docs/89; 10 dal 10/12, decisione B)", all(errore(lambda v=v: controlla_config(dict(cfg_ora, versione=v)),
                                                             ValueError, f"versione {v}") for v in range(1, 10))
          and controlla_config(dict(cfg_ora, versione=10)) is not None)

    print("\n1 · Dati e classifica: un symbol con i dati che partono dopo il 02/01/2020 (14/11, scelta B)")
    tardi = os.path.join(radice, "H4_tardi")
    inizio = pd.Timestamp("2020-01-06 08:00", tz="UTC")
    ultima = pd.Timestamp("2026-11-05 16:00", tz="UTC")
    n = int((ultima - inizio) / pd.Timedelta(hours=4)) + 1
    sintetici.scrivi_storico(tardi, SPOT, "H4", sintetici.mercato_piantato(n, seme=13, minuti=240,
                                                                            inizio="2020-01-06 08:00", prezzo=2_000.0))
    conf_t, testo_t = _parlato(_classifica, tardi, "H4")
    ok = isinstance(conf_t, Studio)
    lim = Confini.da_config(conf_t.config["confini"]).limiti() if ok else {}
    ore = [(lim[p][1] - lim[p][0]) / pd.Timedelta(hours=1) for p in ("ricerca", "selezione", "cassaforte")] if ok else []
    check("36. dati dal 06/01/2020 08:00: la ricerca parte dalla prima mezzanotte UTC con i dati (07/01/2020), i tre "
          "pezzi nelle proporzioni della config standard (51% / 29% / 20% circa); la cella scrive l'inizio usato e il "
          "perché, e prosegue", ok and conf_t.config["confini"]["inizio"] == "2020-01-07 00:00"
          and lim["ricerca"][0] == pd.Timestamp("2020-01-07", tz="UTC")
          and abs(ore[0] / sum(ore) - 30624 / 59581.25) < 0.001 and abs(ore[2] / sum(ore) - 11779.5 / 59581.25) < 0.001
          and "I tre pezzi (UTC), le stesse date per tutti i simboli; i dati partono dal 06/01/2020 08:00 UTC: la "
              "ricerca parte dal 07/01/2020" in testo_t,
          testo_t[testo_t.find("I tre pezzi"):][:200] if ok else repr(conf_t)[:300])
    d1 = os.path.join(radice, "D1_standard")
    _, testo_d1 = _parlato(_classifica, d1, "D1")
    check("37. dati dal 02/01/2020: il titolo della tabella dei tre pezzi è «I tre pezzi (UTC), le stesse date per tutti "
          "i simboli» e nient'altro (docs/93 voce 15)", "I tre pezzi (UTC), le stesse date per tutti i simboli\n"
          in testo_d1 and "la prima mezzanotte" not in testo_d1 and "Inizio della ricerca" not in testo_d1)


def _s3(radice):
    print("\nNessun trigger sopra zero su un lato, portafoglio vuoto: la cella 2 e lancia si fermano (docs/89)")
    d = os.path.join(radice, "S3")
    sintetici.scrivi_storico(d, SPOT, "M15", _mercato())
    with _cella_1():
        st = _zitto(_classifica, d)
    prove = _prove_studio(st)
    from engine.fabbrica.generatore import scegli_portafoglio
    vuoto = scegli_portafoglio(st.classifica, {1: 0})
    cfg = dict(st.config, portafoglio={"long": [], "short": []}, durata={"long": 16, "short": 16})
    e = None
    try:
        e = lancia(cfg, d, verbose=False, data=DATA)
    except ValueError as x:
        e = x
    check("39. un portafoglio vuoto: la cella 2 si ferma («il portafoglio è vuoto»); lancia con la config senza "
          "trigger si ferma con lo stesso motivo; nessuna prova in più, quelle della classifica restano una volta sola",
          vuoto == {1: []} and errore(lambda: _zitto(vf.curva, st, 0, 0), ValueError, "il portafoglio è vuoto")
          and isinstance(e, ValueError) and "portafoglio è vuoto" in str(e) and prove == len(st.classifica) > 0
          and _prove_studio(st) == prove, repr(e)[:200])



# ------------------------------------------------------------------ docs/91 §2–§3 (F1, F2): il flusso prima e dopo
def _dati_confrontabili(x):
    """Solo i dati (tabelle, numeri, testi) di un'uscita di cella: niente figure o altri oggetti."""
    if isinstance(x, dict):
        return {k: _dati_confrontabili(v) for k, v in x.items() if _e_dato(v)}
    if isinstance(x, (list, tuple)):
        return type(x)(_dati_confrontabili(v) for v in x if _e_dato(v))
    return x


def _e_dato(v) -> bool:
    return v is None or isinstance(v, (dict, list, tuple, pd.DataFrame, pd.Series, np.ndarray, str, bool, int, float,
                                       np.integer, np.floating, np.bool_))


def _giro(radice, nome, processi):
    """Le celle 1, 2, 3, 5, 7, 8 e 9 su una cartella nuova con gli stessi dati: tabelle, trade, file della fabbrica."""
    d = os.path.join(radice, nome)
    sintetici.scrivi_storico(d, SPOT, "M15", _mercato())
    with _cella_1():
        st = _zitto(vf.classifica, d, "BYBIT_SPOT", "ETH", "M15", orizzonte=16, processi=processi)
    pf = _zitto(vf.curva, st, quanti_long=2, quanti_short=0)
    r = _zitto(vf.ricerca, pf, orizzonte_long=16, orizzonte_short=8, data=DATA)
    tab = _zitto(vf.strategie_rimaste, r)
    c = _zitto(vf.cassaforte, r, "tutte le scelte")
    numero = int(tab[tab["esito"] == "scelta"]["numero"].iloc[0])
    out = _zitto(vf.mm_e_stress, r, str(numero), simulazioni=200, simulazioni_stress=500)   # il campo del notebook
    with open(out["percorso"], "rb") as f:
        mm_json = f.read()
    fatte = _zitto(vf.schede, r)
    schede = {}
    for m, j in fatte:
        for x in (m, j):
            with open(x, "rb") as f:
                schede[os.path.basename(x)] = f.read()
    foto = {}
    for cartella, _, nomi in os.walk(os.path.join(d, "fabbrica")):
        for n in nomi:
            with open(os.path.join(cartella, n), "rb") as f:
                byte = f.read()
            if n == vf.FILE_RIEPILOGO:      # la durata della ricerca in secondi cambia a ogni lancio: fuori dal confronto
                byte = json.dumps({k: v for k, v in json.loads(byte).items() if k != "durata_s"}).encode("utf-8")
            foto[os.path.relpath(os.path.join(cartella, n), d)] = byte
    return {"tabelle": (st.classifica, pf.curva, r.passo_1, r.passo_2, r.sopravvissute, r.selezione.tabella, tab,
                        c.tabella, c.per_moneta), "trade": c.trade, "conto": r.conto, "imbuto": r.imbuto,
            "mm_json": mm_json, "mm": _dati_confrontabili({k: out[k] for k in ("mm", "stress")}), "schede": schede,
            "foto": foto, "r": r, "numero": numero, "verifica": _dati_confrontabili(out["verifica"])}


def _velocita(radice):
    print("\nIndicatori salvati e Monte Carlo con numba (docs/91 §2–§3): il flusso intero, prima e dopo")
    import engine.money_management as mm_mod
    from engine.fabbrica import dati as dati_mod
    from test_money_management import montecarlo_giorni_di_prima, uguali_profondo
    prima_env = os.environ.get(dati_mod.VARIABILE_CARTELLA)
    os.environ[dati_mod.VARIABILE_CARTELLA] = os.path.join(radice, "indicatori_velocita")   # vuota: si parte da zero
    vero_calcolo, calcoli = dati_mod.indicatori_fabbrica, []

    def contato(grezzo):
        calcoli.append(len(grezzo))
        return vero_calcolo(grezzo)

    dati_mod.indicatori_fabbrica = contato
    giri = {}
    try:
        for nome, processi in (("calcolati", 1), ("riletti", 1), ("riletti_3_processi", 3)):
            n = len(calcoli)
            giri[nome] = _giro(radice, nome, processi)
            giri[nome]["calcoli"] = len(calcoli) - n
        # la cella 8 del primo giro con il Monte Carlo di prima (numpy): stesso riassunto, stesse tabelle
        g = giri["calcolati"]
        vero_mc = mm_mod._montecarlo_giorni
        mm_mod._montecarlo_giorni = montecarlo_giorni_di_prima
        try:
            out = _zitto(vf.mm_e_stress, g["r"], g["numero"], simulazioni=200, simulazioni_stress=500)
        finally:
            mm_mod._montecarlo_giorni = vero_mc
        with open(out["percorso"], "rb") as f:
            mm_prima = f.read()
        mm_tab_prima = _dati_confrontabili({k: out[k] for k in ("mm", "stress")})
    finally:
        dati_mod.indicatori_fabbrica = vero_calcolo
        if prima_env is None:
            os.environ.pop(dati_mod.VARIABILE_CARTELLA, None)
        else:
            os.environ[dati_mod.VARIABILE_CARTELLA] = prima_env
    a, b, c3 = giri["calcolati"], giri["riletti"], giri["riletti_3_processi"]

    def uguali(x, y, foto=True):
        return (uguali_profondo(x["tabelle"], y["tabelle"]) and uguali_profondo(x["trade"], y["trade"])
                and uguali_profondo(x["conto"], y["conto"]) and x["imbuto"] == y["imbuto"]
                and x["mm_json"] == y["mm_json"] and uguali_profondo(x["mm"], y["mm"]) and x["schede"] == y["schede"]
                and (not foto or x["foto"] == y["foto"]))

    diversi_3 = sorted(k for k in set(a["foto"]) | set(c3["foto"]) if a["foto"].get(k) != c3["foto"].get(k))
    check("V1. (docs/91 §2, F1) il flusso intero, celle 1→9: la prima volta gli indicatori si calcolano e si salvano, "
          "la seconda (cartella dei dati nuova, stessi dati) si rileggono tutti: stesse tabelle, stessi trade, stesse "
          "prove nel conto, stesso riassunto della 8, stesse schede, ogni file della fabbrica identico al bit (in "
          "riepilogo.json tranne la durata in secondi)",
          a["calcoli"] > 0 and b["calcoli"] == 0 and uguali(a, b),
          f"calcoli: {a['calcoli']} la prima volta, {b['calcoli']} la seconda; {len(a['foto'])} file")
    check("V2. lo stesso con 3 processi (ogni processo legge da sé il file degli indicatori): stessi risultati; fra i "
          "file della fabbrica cambiano solo quelli che scrivono il numero dei processi",
          c3["calcoli"] == 0 and uguali(a, c3, foto=False) and all(k.endswith("config.json") for k in diversi_3),
          f"diversi: {diversi_3}")
    check("V3. (docs/91 §3, F2) la cella 8 con il Monte Carlo di prima (numpy) e con il nucleo numba: lo stesso "
          "riassunto mm/<strategia>.json byte per byte e le stesse tabelle (percentuale, calibrazione, storia vera, "
          "banda, controllo, stress test), al bit", mm_prima == a["mm_json"] and uguali_profondo(mm_tab_prima, a["mm"]),
          f"{len(a['mm_json'])} byte")

# ------------------------------------------------------------------ docs/93: la pulizia del notebook
def _spia(funzione, *a, **k):
    """(risultato, tabelle mostrate [(titolo, df)], sezioni chiuse {titolo: ((titolo, df), …)}, figure, testo stampato)
    di una cella della fabbrica: _mostra, _dettaglio e plt.show presi al volo, il resto stampato."""
    mostrate, chiuse, figure = [], {}, []
    vero_m, vero_d, vero_show = vf._mostra, vf._dettaglio, plt.show
    vf._mostra = lambda *t, **kk: mostrate.extend(t)
    vf._dettaglio = lambda titolo, *t, **kk: chiuse.update({titolo: t})
    plt.show = lambda *aa, **kk: figure.append(plt.gcf())
    try:
        out, testo = _parlato(funzione, *a, **k)
    finally:
        vf._mostra, vf._dettaglio, plt.show = vero_m, vero_d, vero_show
    return out, mostrate, chiuse, figure, testo


def _pulizia_cella_1(radice):
    """(docs/93 §2, §3, §10) I grafici della cella 1, le tabelle senza «Regola» e in %, su un perpetual (long e short)
    con la config standard intera."""
    print("\n1 e 2 · I grafici della classifica, niente colonna «Regola», % al posto dei bp (docs/93)")
    from engine.fabbrica.generatore import NOME_LATO
    from engine.fabbrica.ricerca import curve_trigger
    perp = "BINANCE_PERP_BTCUSDT"
    d = os.path.join(radice, "pulizia_1")
    df = _mercato(minuti=60)
    sintetici.scrivi_storico(d, perp, "H1", df)
    sintetici.scrivi_funding(d, perp, df)
    H = 8
    with _cella_1(blocchi=None):
        st, m1, c1, fig1, testo = _spia(vf.classifica, d, "BINANCE_PERP", "BTC", "H1", orizzonte=H, processi=1)
    if isinstance(st, Exception):
        check("PU0. la cella 1 su un perpetual sintetico gira", False, f"{st!r} {testo[-300:]}")
        return
    sopra = {lato: st.classifica[(st.classifica["lato"] == NOME_LATO[lato]) & (st.classifica["posto"] > 0)]
             for lato in (1, -1)}
    primi = {lato: list(sopra[lato].sort_values("posto")["blocco"].head(vf.NEI_GRAFICI)) for lato in (1, -1)}
    linee = []
    for f in fig1:
        ax = f.axes[0]
        curve = [l for l in ax.get_lines() if l.get_linestyle() == "-" and not l.get_label().startswith("_")]
        linee.append({"titolo": ax.get_title(), "trigger": [l.get_label() for l in curve],
                      "tratteggiate": sum(l.get_linestyle() == "--" for l in ax.get_lines()),
                      "x": [list(l.get_xdata()) for l in curve]})
    check("PU1. (docs/93 §10) la cella 1 ha due figure, long e short, ognuna con una linea per ciascuno dei primi 10 "
          "trigger della classifica (nell'ordine, con la sigla in legenda) a 1 … 2 × H barre, e la tratteggiata del "
          "costo medio", len(fig1) == 2 and [x["titolo"].split(" ·")[0] for x in linee] == ["long", "short"]
          and all(len(x["trigger"]) == 10 for x in linee) and [x["trigger"] for x in linee] == [primi[1], primi[-1]]
          and all(x["tratteggiate"] == 1 for x in linee)
          and all(list(map(int, xs)) == list(range(1, 2 * H + 1)) for x in linee for xs in x["x"]),
          f"{len(fig1)} figure, linee {[len(x['trigger']) for x in linee]}, sopra zero "
          f"{[len(sopra[l]) for l in (1, -1)]}")
    c = curve_trigger(st, primi)
    a_h = []
    for lato in (1, -1):
        for n in primi[lato]:
            riga = sopra[lato][sopra[lato]["blocco"] == n].iloc[0]
            x = c[(c["lato"] == NOME_LATO[lato]) & (c["trigger"] == n) & (c["H"] == H)].iloc[0]
            a_h.append(int(x["eventi"]) == int(riga["eventi"]) and np.isclose(x["lordo_atr"], riga["lordo_atr"],
                                                                                  rtol=1e-9, atol=1e-12))
    check("PU2. ogni linea all'H teorico vale quanto la riga della classifica (stessi eventi, stesso lordo in ATR); i "
          "grafici non sono prove: nel conto solo i trigger misurati", a_h and all(a_h)
          and _prove_studio(st) == len(st.classifica), f"{sum(a_h)}/{len(a_h)} all'H; prove {_prove_studio(st)}")
    t0 = time.perf_counter()
    with contextlib.redirect_stdout(io.StringIO()):
        vf._grafici_classifica(st, primi)
    plt.close("all")
    secondi = time.perf_counter() - t0
    intera = next((v for k, v in c1.items() if k.startswith("La classifica intera")), ())
    tabelle_1 = [t for _, t in [*m1, *intera] if "posto" in t.columns]
    regole = c1.get("Le regole dei trigger", ())
    check("PU3. (docs/93 voce 17) le tabelle della classifica non hanno la colonna «Regola»; sotto, chiusa, «Le regole "
          "dei trigger» con sigla e frase per i primi 20 di ogni lato",
          tabelle_1 and not any("regola" in col.lower() for t in tabelle_1 for col in t.columns)
          and len(intera) == 2 and len(regole) == 2
          and all(list(t.columns) == ["trigger", "regola"] and len(t) == vf.MOSTRATI
                  and all(isinstance(x, str) and len(x) > len(n) for n, x in zip(t["trigger"], t["regola"]))
                  for _, t in regole),
          f"{len(tabelle_1)} tabelle; i grafici costano {secondi:.1f} s")
    lordo = st.classifica.set_index(["lato", "blocco"])["lordo_bp"]
    pct = []
    for titolo, t in m1:
        if "lordo (%)" in t.columns:
            lato = "long" if " long" in titolo else "short"
            pct.append(np.array_equal(t["lordo (%)"].to_numpy(),
                                      np.array([lordo[lato, n] for n in t["trigger"]], dtype=float) / 100.0))
    check("PU4. (D1) nelle tabelle della cella 1 «lordo (%)» è il lordo in bp della classifica diviso 100, al bit",
          pct and all(pct), f"{len(pct)} tabelle")
    pf, m2, c2, fig2, _ = _spia(vf.curva, st, quanti_long=2, quanti_short=2)
    tabelle_2 = [t for _, t in m2 if "posto" in t.columns]
    numeri = dict(c2.get("La curva in numeri", ()))
    netto = []
    for lato in ("long", "short"):
        x, t = pf.curva[pf.curva["lato"] == lato], numeri.get(lato)
        netto.append(t is not None and list(t.columns) == ["barre", "netto (ATR)", "netto (%)"]
                     and np.array_equal(t["netto (%)"].to_numpy(),
                                        (x["lordo_bp"] - x["costo_bp"] - x["funding_bp"]).to_numpy() / 100.0)
                     and np.array_equal(t["netto (ATR)"].to_numpy(),
                                        (x["lordo_atr"] - x["costo_atr"] - x["funding_atr"]).to_numpy()))
    tutti = c[c["trigger"] == "tutti"]
    pf_2 = curve_trigger(st, {1: pf.portafoglio[1], -1: pf.portafoglio[-1]})
    pf_2 = pf_2[pf_2["trigger"] == "tutti"].drop(columns="trigger").reset_index(drop=True)
    check("PU5. (docs/93 §3) la cella 2: il portafoglio senza «Regola»; «La curva in numeri» chiusa con barre, netto "
          "(ATR) e netto (%) = (lordo − costo − funding) in bp ÷ 100, al bit; la curva della 2 è il gruppo «tutti» dei "
          "grafici della 1 con gli stessi trigger", len(tabelle_2) == 2 and len(fig2) == 1
          and not any("regola" in col.lower() for t in tabelle_2 for col in t.columns) and all(netto)
          and len(tutti) == 2 * 2 * H and pf_2.equals(pf.curva.reset_index(drop=True)),
          f"{len(tabelle_2)} tabelle, netto {netto}")
    plt.close("all")


def _pulizia_percentili():
    print("\n6 · Il ML in percentili con «da qui in su» (docs/93 D5)")
    from engine.fabbrica import ml as ml_mod
    g = np.random.default_rng(3)
    p = g.uniform(0, 100, 600)
    p[:5], p[5:9] = np.nan, [0.0, 10.0, 90.0, 100.0]
    a = g.normal(0.01, 0.2, 600)
    a[30] = np.nan
    b = a * 97.0
    t = ml_mod.tabella_percentili(p, a, b)
    a_mano, netto = [], []
    for k in range(10):
        su = [a[i] for i in range(len(p)) if p[i] == p[i] and a[i] == a[i] and p[i] >= 10 * k]
        a_mano.append(sum(su) / len(su))
    dec = ml_mod.tabella_decili(p, a, b)
    check("PU6. (D5) righe «0–10» … «90–100»; «da qui in su» = la media fatta a mano del netto in ATR dei casi con "
          "percentile ≥ il limite basso della riga; netto (%) = netto in bp ÷ 100; casi e netto come i decili",
          list(t["percentile"]) == [f"{10 * k}–{10 * k + 10}" for k in range(10)]
          and np.allclose(t["da qui in su (ATR)"].to_numpy(), a_mano, rtol=1e-12, atol=0)
          and np.array_equal(t["netto (%)"].to_numpy(), dec["netto_bp"].to_numpy() / 100.0)
          and list(t["casi"]) == list(dec["casi"]) and np.array_equal(t["netto (ATR)"], dec["netto_atr"]),
          f"da qui in su {np.round(a_mano, 4).tolist()[:3]} …")


def _pulizia_cella_8(r):
    """(docs/93 §9) Stress test in dollari e verifica in una riga, sulla ricerca del flusso principale."""
    print("\n8 · Stress test in dollari e verifica in una riga (docs/93 §9)")
    from engine import vetrina_verifica
    from engine.fabbrica import sessione as ses_mod
    numero = vf.numeri_portafoglio(r, "tutte")[0][0]
    chiuse = {}
    vero_d = vetrina._dettaglio
    vetrina._dettaglio = lambda titolo, *t, **k: chiuse.update({titolo: dict(t)})
    try:
        out, testo = _parlato(vf.mm_e_stress, r, str(numero), simulazioni=200, simulazioni_stress=500)
    finally:
        vetrina._dettaglio = vero_d
        plt.close("all")
    if isinstance(out, Exception):
        check("PU7. la cella 8 gira", False, repr(out))
        return
    cifra = ses_mod.cifra_stress(out["mm"])
    mostrata = chiuse.get("Stress test in numeri", {}).get("Tabella di controllo per il live")
    bp = pd.DataFrame(out["stress"]["controllo"])
    ok = cifra is not None and mostrata is not None
    if ok:
        for nome in ("Risultato tipico", "Drawdown tipico", "Drawdown da allarme"):
            ok = ok and np.allclose(mostrata[f"{nome} ($)"].to_numpy(), bp[f"{nome} (bp)"].to_numpy() * cifra / 10_000,
                                    rtol=1e-12, atol=0)
        ok = ok and "Esposizione" not in "".join(mostrata.columns) and "otti" not in "".join(mostrata.columns)
    check("PU7. (docs/93 voce 65) lo stress test in dollari: ogni importo della tabella di controllo = bp × la cifra a "
          "trade del conto senza MM ÷ 10.000; niente esposizione né lotti; la riga aperta dice il caso sfortunato in $",
          ok and "nel caso sfortunato, 1 su 20, il calo arriva a " in testo and "Yardstick" not in testo,
          f"cifra {cifra}, colonne {list(mostrata.columns) if mostrata is not None else None}")
    monete = len({m for m in out["verifica"]["regole"]["moneta"]})
    trade = sum(len(c["registro"]) for s in out["sessioni"].values() for c in (getattr(s, "controlli", None) or {}).values()) \
        if "sessioni" in out else None
    righe = [x for x in testo.splitlines() if x.startswith("Verifica")]
    check("PU8. (docs/93 voce 67) la verifica con tutte le regole OK è una riga sola, senza il dettaglio della moneta",
          (out["verifica"]["regole"]["Esito"] == "OK").all() and len(righe) == 1
          and righe[0].startswith(f"Verifica: tutte le regole OK, {monete} simbolo, ")
          and "controllo automatico" not in testo, f"{righe} {trade}")
    vero_lab = vetrina_verifica.verifica_trade

    def forzata(*a, **k):
        x = vero_lab(*a, **k)
        x["regole"] = x["regole"].copy()
        x["regole"].loc[x["regole"].index[0], "Esito"] = "DA GUARDARE"
        return x

    vetrina_verifica.verifica_trade = forzata
    try:
        out2, testo2 = _parlato(vf.mm_e_stress, r, str(numero), simulazioni=200, simulazioni_stress=500)
    finally:
        vetrina_verifica.verifica_trade = vero_lab
        plt.close("all")
    check("PU9. con una regola forzata a non OK la verifica mostra il dettaglio della moneta (controllo automatico) e "
          "non dice «tutte le regole OK»", not isinstance(out2, Exception) and "ETH · controllo automatico" in testo2
          and "tutte le regole OK" not in testo2, testo2[testo2.find("Verifica"):][:200])


# ------------------------------------------------------------------ docs/92 §6: la foto delle celle 5, 8 e 9
FOTO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "foto_test", "celle_5_8_9.pkl")


def _come_la_foto(foto, oggi) -> bool:
    """Ogni voce della foto c'è anche oggi, identica al bit (uguali_profondo); i dizionari possono avere voci in più."""
    from test_money_management import uguali_profondo
    if isinstance(foto, dict):
        return isinstance(oggi, dict) and all(k in oggi and _come_la_foto(v, oggi[k]) for k, v in foto.items())
    return uguali_profondo(foto, oggi)


def _senza_commit(schede: dict) -> dict:
    """I byte delle schede con il commit del software (riga «Software: commit …» e campo «software») tolto."""
    import re
    schema = rb'(Software: commit |"software": ")[0-9a-f]{40}'
    return {k: re.sub(schema, rb"\g<1><commit>", v) for k, v in schede.items()}


def _senza_nuovi(schede: dict) -> dict:
    """I byte delle schede senza le voci dei blocchi arrivati dopo la foto (docs/108: E53, E54, E55, F41_ADX_BELOW)
    nell'elenco dei blocchi tolti dalla config."""
    import re
    nomi = rb"(?:E53|E54|E55|F41_ADX_BELOW)"
    md = rb"- " + nomi + rb" \(tolto dalla config\)[^\n]*\n"
    js = rb' *\{\r?\n *"blocco": "' + nomi + rb'",\r?\n *"tipo": "tolto dalla config",[^}]*\},\r?\n'
    return {k: re.sub(js if k.endswith(".json") else md, b"", v) for k, v in schede.items()}


LAB_MM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "foto_test", "lab_mm_testo.txt")


def _testo_mm_lab(r, numero) -> str:
    """
    (docs/93 §11) Il testo del money management del Lab, vetrina.money_management_trade con i suoi valori di default
    (vista_corta=False), sulla strategia `numero` della ricerca `r`: la fabbrica passa vista_corta=True, qui si toglie;
    dal 13/12 (docs/94) anche costi_oos. La foto (foto_test/lab_mm_testo.txt) è stata scritta con il codice di main
    291d12f, prima dei due parametri.
    """
    from engine.fabbrica import sessione as ses
    vero = vetrina.money_management_trade

    def lab(*a, **k):
        k.pop("vista_corta", None)
        k.pop("costi_oos", None)
        return vero(*a, **k)

    membri = vf.numeri_portafoglio(r, str(numero))
    buf = io.StringIO()
    vetrina.money_management_trade = lab
    try:
        with ses.sessioni_portafoglio(vf.esito_cassaforte(r), [i for _, i in membri]) as gg:
            tutte = {(i, m): s for i, g in gg.items() for m, s in g.items()}
            with contextlib.redirect_stdout(buf):
                ses.money_management(tutte, capitale=10_000.0, drawdown_max_pct=20.0, anni=1.0,
                                     modello="rischio fisso", leva=0, simulazioni=200)
    finally:
        vetrina.money_management_trade = vero
        plt.close("all")
    return buf.getvalue()


def _foto_celle(radice):
    """
    (docs/92 §6) La foto delle celle 5, 8 e 9 fatta con il codice di prima del portafoglio (commit 1 della PR), sul
    flusso sintetico, con l'ora fissata: la tabella della 5, i byte di mm/<strategia>.json, le tabelle della 8 (mm,
    stress, verifica), i byte delle schede. Con un numero solo la cella 8 deve ridarla al bit. `python
    test_vetrina_fabbrica.py --scrivi-foto` la riscrive: si usa una volta sola, con il codice di prima.
    """
    import pickle
    from test_money_management import uguali_profondo
    print("\nLa foto delle celle 5, 8 e 9 (docs/92 §6): con un numero solo la cella 8 è quella di prima, al bit")
    g = _giro(radice, "foto", 1)
    oggi = {"cella_5": g["tabelle"][6], "mm_json": g["mm_json"], "mm": g["mm"], "verifica": g["verifica"],
            "schede": g["schede"]}
    if "--scrivi-foto" in sys.argv:
        os.makedirs(os.path.dirname(FOTO), exist_ok=True)
        with open(FOTO, "wb") as f:
            pickle.dump(oggi, f, protocol=4)
    with open(FOTO, "rb") as f:
        foto = pickle.load(f)
    nuove = sorted(set(oggi["mm"]["mm"]) - set(foto["mm"]["mm"]))
    check("V4. (docs/92 §6) la cella 8 con un numero solo: mm/<strategia>.json identico byte per byte alla foto di "
          "prima, e ogni tabella di prima (percentuale, calibrazione, storia vera, banda, controllo, stress test, "
          "verifica) al bit; nel risultato del MM solo due voci in più, senza_mm e strategia_oos (docs/92 §5)",
          oggi["mm_json"] == foto["mm_json"] and _come_la_foto(foto["mm"], oggi["mm"])
          and uguali_profondo(oggi["verifica"], foto["verifica"]) and nuove == ["senza_mm", "strategia_oos"],
          f"{len(oggi['mm_json'])} byte; voci nuove {nuove}")
    from engine.fabbrica.schede import _f as f_md
    md = next(v.decode("utf-8") for k, v in oggi["schede"].items() if k.endswith(".md"))
    js = json.loads(next(v for k, v in oggi["schede"].items() if k.endswith(".json")))
    celle = [[x.strip() for x in riga.strip("|").split("|")] for riga in md.splitlines() if riga.startswith("| ")]
    attese = ([[e["passo"], e["pezzo"], f_md(e["ev_bp"] / 100, 4)] for e in js["esiti"] if e.get("ev_bp") is not None]
              + [[str(x["Dopo quanti trade"]), *(f_md(x[f"{n} (bp)"] / 100) for n in
                  ("Risultato tipico", "Drawdown tipico", "Drawdown da allarme"))] for x in js["stress"]["controllo"]]
              + [[x["lato"], str(x["posto"]), x["blocco"], f_md(x["lordo_bp"] / 100, 4)] for x in js["classifica"]["righe"]])
    trovate = [any(all(a in riga for a in att) for riga in celle) for att in attese]
    check("PU13. (D1) la scheda .md: EV del cammino, stress test e lordo della classifica in % = i bp del .json ÷ 100; "
          "nessun «bp» nelle tabelle; il .json ha ancora i campi in bp", trovate and all(trovate)
          and "_bp |" not in md and "(bp)" not in md and "ev_bp" in js["esiti"][0],
          f"{sum(trovate)}/{len(trovate)} righe")
    # dal 24/12 (incarico 106) la config dice catalogo_generato 2: cambia la sua impronta, e con lei l'id della ricerca
    vecchia, nuova = (json.loads(next(v for k, v in x["schede"].items() if k.endswith(".json")))["impronta_config"].encode()
                      for x in (foto, oggi))
    foto_schede = {k: v.replace(vecchia, nuova).replace(vecchia[:12], nuova[:12]) for k, v in foto["schede"].items()}
    check("V5. la cella 9 dopo la 8 con un numero solo: le stesse schede (.md e .json) della foto, byte per byte "
          "(tranne il commit del software, che cambia a ogni commit, l'impronta della config e i blocchi nuovi di docs/108)",
          _senza_commit(_senza_nuovi(oggi["schede"])) == _senza_commit(foto_schede), f"{len(oggi['schede'])} file")
    cella_5 = oggi["cella_5"].drop(columns=["simili"], errors="ignore")
    check("V6. la tabella della cella 5: le stesse righe, gli stessi numeri e gli stessi valori della foto",
          uguali_profondo(cella_5, foto["cella_5"]), f"{len(cella_5)} righe")
    with open(LAB_MM, encoding="utf-8") as f:
        lab_foto = f.read()
    lab_oggi = _testo_mm_lab(g["r"], g["numero"])
    check("PU10. (docs/93 §11) il Lab con i valori di default (senza vista_corta) scrive il money management di prima, "
          "carattere per carattere (la foto è di main 291d12f)", lab_oggi == lab_foto,
          f"{len(lab_oggi)} caratteri contro {len(lab_foto)}")


# ------------------------------------------------------------------ docs/92 §3: il portafoglio nella cella 8
def _portafoglio(radice, r_foto):
    """
    (docs/92 §6, P1–P7) La cella 8 su più strategie, sul flusso sintetico con ogni strategia famiglia a sé (soglie delle
    famiglie oltre 1, solo qui): quattro «scelta» long sulla stessa moneta, tre in cassaforte.
    """
    import pickle
    from engine.fabbrica import selezione as sel_mod
    from engine.fabbrica import sessione as ses_mod
    from engine.money_management import RIDOTTO_LEVA, SALTATO_LEVA
    from test_money_management import uguali_profondo
    print("\nIl portafoglio nella cella 8 (docs/92): più strategie in un conto solo")
    d = os.path.join(radice, "portafoglio")
    sintetici.scrivi_storico(d, SPOT, "M15", _mercato())
    vere = sel_mod.SOGLIA_FAMIGLIA, sel_mod.QUOTA_DOPPIONE
    sel_mod.SOGLIA_FAMIGLIA = sel_mod.QUOTA_DOPPIONE = 1.01
    try:
        with _cella_1():
            st = _zitto(vf.classifica, d, "BYBIT_SPOT", "ETH", "M15", orizzonte=16, processi=1)
        pf = _zitto(vf.curva, st, quanti_long=2, quanti_short=0)
        r = _zitto(vf.ricerca, pf, orizzonte_long=16, orizzonte_short=8, data=DATA)
    finally:
        sel_mod.SOGLIA_FAMIGLIA, sel_mod.QUOTA_DOPPIONE = vere
    tab = _zitto(vf.strategie_rimaste, r)
    scelte = list(tab.loc[tab["esito"] == "scelta", "numero"])
    if len(scelte) < 3:
        check("P0. il flusso del portafoglio ha almeno tre «scelta»", False, f"scelte {scelte}")
        return
    entrate = scelte[:3]
    _zitto(vf.cassaforte, r, ", ".join(map(str, entrate)))
    ids = dict(zip(tab["numero"], tab["id_strategia"]))
    n1, n2, n3 = entrate
    fuori = scelte[3] if len(scelte) > 3 else None

    tutte = vf.numeri_portafoglio(r, "tutte")
    check("P0. «tutte» = le strategie entrate in cassaforte, ordinate per numero (D4); «3, 1» = «1, 3» = «1, 3, 3»",
          tutte == [(n, ids[n]) for n in sorted(entrate)]
          and vf.numeri_portafoglio(r, f"{n2}, {n1}") == vf.numeri_portafoglio(r, f"{n1}, {n2}, {n2}")
          == [(n1, ids[n1]), (n2, ids[n2])] and vf.nome_riassunto(tutte) == "portafoglio_" + "-".join(map(str, entrate))
          and vf.nome_riassunto(tutte[:1]) == ids[n1], str(tutte))

    # il DataFrame dell'in-sample condiviso: registrato all'uscita di indicatori_pezzo, confrontato alla fine
    letti, vero_ip = [], ses_mod.indicatori_pezzo

    def spia(pezzi, tipo, *a, **k):
        df = vero_ip(pezzi, tipo, *a, **k)
        letti.append((df, df.copy(deep=True)))
        return df

    k = dict(simulazioni=200, simulazioni_stress=500)
    singole = {n: _zitto(vf.mm_e_stress, r, n, **k) for n in (n1, n2)}
    fatte_prima = _schede_bytes(r)
    ses_mod.indicatori_pezzo = spia
    plt.close("all")
    try:
        out, visto = _parlato(vf.mm_e_stress, r, f"{n2}, {n1}", trade_da_vedere=f"{n2} ETH 1", **k)
    finally:
        ses_mod.indicatori_pezzo = vero_ip
    figure_due = [plt.figure(n) for n in plt.get_fignums()]
    if isinstance(out, Exception):
        check("P1. la cella 8 su due strategie gira", False, repr(out)[:300])
        return
    out_b = _zitto(vf.mm_e_stress, r, f"{n1}, {n2}, {n2}", **k)
    with open(out["percorso"], "rb") as f:
        byte_a = f.read()
    with open(out_b["percorso"], "rb") as f:
        byte_b = f.read()
    mm, t12, chi = out["mm"], out["mm"]["tabella_oos"], np.asarray(out["mm"]["strategia_oos"], dtype=object)
    chiave = ["entrata", "uscita", "pips_netti"]
    insieme = pd.concat([singole[n]["mm"]["tabella_oos"][chiave] for n in (n1, n2)], ignore_index=True)
    stesse_righe = (insieme.sort_values(chiave, kind="mergesort").reset_index(drop=True)
                    .equals(t12[chiave].sort_values(chiave, kind="mergesort").reset_index(drop=True)))
    salvato = json.loads(byte_a)
    check("P1. due strategie: l'elenco unico ha tutte le righe delle due, in ordine d'ingresso; i trade sono la somma "
          "(anche in selezione); ogni riga sa di quale strategia è; il riassunto è portafoglio_<numeri>.json con "
          "«membri», «contributi» e la colonna «numero» nella verifica (D2, D3)",
          stesse_righe and len(t12) == sum(len(singole[n]["mm"]["tabella_oos"]) for n in (n1, n2))
          and len(mm["tabella_is"]) == sum(len(singole[n]["mm"]["tabella_is"]) for n in (n1, n2))
          and pd.DatetimeIndex(t12["ingresso"]).is_monotonic_increasing
          and all(int((chi == ids[n]).sum()) == len(singole[n]["mm"]["tabella_oos"]) for n in (n1, n2))
          and os.path.basename(out["percorso"]) == f"portafoglio_{n1}-{n2}.json"
          and [x["numero"] for x in salvato["membri"]] == [n1, n2] and "id_strategia" not in salvato
          and len(salvato["contributi"]) == 3 and {x["numero"] for x in salvato["verifica"]["regole"]} == {n1, n2},
          f"{len(t12)} trade fuori campione, {len(mm['tabella_is'])} in selezione")
    check("P2. «%d, %d» e «%d, %d, %d»: lo stesso file, byte per byte, e la stessa percentuale" % (n2, n1, n1, n2, n2),
          out["percorso"] == out_b["percorso"] and byte_a == byte_b and out_b["mm"]["f"] == mm["f"])
    con = out["contributi"]
    p_oos = mm["percorso_oos"]
    riga_p = con.iloc[-1]
    somma_mm = float(con.iloc[:-1]["dollari con MM"].sum())
    somma_senza = float(con.iloc[:-1]["dollari senza MM"].sum())
    finale_mm = float(p_oos["capitale_dopo"].iloc[-1]) if p_oos is not None else float("nan")
    check("P3. i contributi: una riga per strategia più «portafoglio»; i dollari con MM e senza MM sommano al risultato "
          "del portafoglio, al centesimo; i trade sommano",
          p_oos is not None and list(con["numero"]) == [n1, n2, "portafoglio"]
          and abs(somma_mm - float(p_oos["guadagno"].sum())) < 0.01 and abs(somma_mm - (finale_mm - 10_000.0)) < 0.01
          and abs(somma_senza - float(np.sum(mm["senza_mm"]["guadagni"]))) < 0.01
          and abs(riga_p["dollari con MM"] - somma_mm) < 0.01 and abs(riga_p["dollari senza MM"] - somma_senza) < 0.01
          and int(riga_p["trade"]) == len(t12) == int(con.iloc[:-1]["trade"].sum()),
          f"con MM {somma_mm:.2f} $, senza {somma_senza:.2f} $")
    ingressi = pd.Series(pd.DatetimeIndex(t12["ingresso"]).asi8)
    gruppi = pd.DataFrame({"t": ingressi, "chi": chi}).groupby("t")["chi"].nunique()
    insieme_n = int((gruppi > 1).sum())
    leva_p = int(p_oos["esito"].isin([RIDOTTO_LEVA, SALTATO_LEVA]).sum()) if p_oos is not None else -1
    check("P4. (P1 = A) due strategie sulla stessa moneta nella stessa barra: tutte e due nell'elenco (aprono come due "
          "bot); il tetto della leva taglia l'eccesso e la colonna «toccati dalla leva» lo conta, strategia per strategia",
          insieme_n > 0 and leva_p > 0 and int(con.iloc[:-1]["toccati dalla leva"].sum()) == leva_p
          == int(riga_p["toccati dalla leva"]),
          f"{insieme_n} ingressi nella stessa barra, {leva_p} trade toccati dalla leva")
    ferme = ((fuori is None or errore(lambda: vf.mm_e_stress(r, f"{n1}, {fuori}"), ValueError, "non è entrata"))
             and errore(lambda: vf.mm_e_stress(r, "999"), ValueError, "la tabella della 5")
             and errore(lambda: vf.mm_e_stress(r, "uno, due"), ValueError, "«tutte»"))
    check("P6. «trade da vedere» con più strategie: «%d ETH 1» apre il primo trade di ETH della strategia %d in "
          "cassaforte; «ETH 1» senza il numero della strategia si ferma; con una strategia sola «ETH 1» resta valido"
          % (n2, n2), vf.trade_da_vedere_in(f"{n2} ETH 1", [SPOT], [n1, n2]) == (n2, SPOT, "out-of-sample", 1)
          and vf.trade_da_vedere_in(f"in-sample {n1} 4", [SPOT], [n1, n2]) == (n1, SPOT, "in-sample", 4)
          and errore(lambda: vf.trade_da_vedere_in("ETH 1", [SPOT], [n1, n2]), ValueError, "numero della strategia")
          and vf.trade_da_vedere_in("ETH 1", [SPOT], [n1]) == (n1, SPOT, "out-of-sample", 1)
          and "Trigger scattato" in visto and f"Strategia {n2} · verifica: tutte le regole OK" in visto)
    rr = [x for x in letti]
    check("P7. le sessioni di tutte le strategie usano un solo DataFrame dell'in-sample per moneta, e la cella 8 intera "
          "non lo modifica mai", len(rr) == 1 and all(uguali_profondo(df, copia) for df, copia in rr),
          f"{len(rr)} letture per {len(vf.numeri_portafoglio(r, f'{n1}, {n2}'))} strategie e 1 moneta")
    with ses_mod.sessioni_portafoglio(vf.esito_cassaforte(r), [ids[n1], ids[n2]]) as gg:
        condiviso = gg[ids[n1]][SPOT].df_is is gg[ids[n2]][SPOT].df_is
    # 11/12: grafici della cella 8 senza le regole delle strategie, drawdown da sola dal picco, linea della cassaforte
    with ses_mod.sessioni_portafoglio(vf.esito_cassaforte(r), [ids[n1], ids[n2]]) as gg2:
        regole = [s.filtro for g in gg2.values() for s in g.values()]
        inizio_cas = gg2[ids[n1]][SPOT].df_oos.index[0]
    plt.close("all")
    _zitto(vf.mm_e_stress, r, "tutte", simulazioni=100, simulazioni_stress=200)
    figure_tre = [plt.figure(n) for n in plt.get_fignums()]

    def testi(fig):
        return [x.get_text() for x in ([fig._suptitle] if fig._suptitle else []) + [a.title for a in fig.axes]]

    def pulite(figure):
        tutti = [x for f in figure for x in testi(f) if x]
        return (len(figure) > 0 and tutti and not any(rg in x for rg in regole for x in tutti)
                and all(f.get_size_inches()[0] <= 18 for f in figure))
    conto = [f for f in figure_due if any(x.startswith("Il conto sui dati mai visti") for x in testi(f))]
    check("T1. i titoli dei grafici della cella 8 (scelta della percentuale, conto, stress test): la descrizione e le "
          "monete, nessuna regola di strategia, figure della stessa larghezza (al massimo quella dello stress test, 18 pollici); con due strategie e con tre",
          pulite(figure_due) and pulite(figure_tre) and len(conto) == 1
          and [tuple(f.get_size_inches()) for f in figure_due] == [tuple(f.get_size_inches()) for f in figure_tre]
          and "ETH" in testi(conto[0])[0] and not any(x in testi(conto[0])[0] for x in ("+", "BYBIT")),
          f"{len(figure_due)} + {len(figure_tre)} figure, titolo «{testi(conto[0])[0] if conto else ''}»; "
          f"larghezze {[round(float(f.get_size_inches()[0]), 1) for f in figure_due + figure_tre]}; regole {regole}; "
          f"testi {[testi(f) for f in figure_due]}")
    senza_g = np.asarray(mm["senza_mm"]["guadagni"], dtype=float)
    con_g = p_oos["guadagno"].to_numpy(dtype=float)
    def dal_picco(g):
        c = 10_000.0 + np.cumsum(g)
        pic = np.maximum.accumulate(np.r_[10_000.0, c])[1:]
        return float(np.max((pic - c) / pic) * 100.0)
    check("T2. «drawdown da sola»: il calo massimo dal picco in % del picco, come il «Drawdown massimo» del conto "
          "(la stessa formula sulla curva con MM dà il suo numero); la riga «portafoglio» è quella della curva senza MM",
          abs(vf._drawdown_pct(con_g, 10_000.0) - float(p_oos["drawdown_pct"].max())) < 1e-9
          and abs(float(riga_p["drawdown da sola (%)"]) - dal_picco(senza_g)) < 1e-9
          and all(abs(float(con.iloc[i]["drawdown da sola (%)"]) - dal_picco(senza_g[chi == ids[n]])) < 1e-9
                  for i, n in enumerate((n1, n2))),
          f"portafoglio {float(riga_p['drawdown da sola (%)']):.2f} %, conto con MM {float(p_oos['drawdown_pct'].max()):.2f} %")
    entra = pd.DatetimeIndex(t12["entrata"]) > inizio_cas
    x_atteso = int(np.argmax(entra)) if entra.any() else None
    verticali = []
    for ax in (conto[0].axes if conto else []):
        verticali += [ln for ln in ax.lines if ln.get_linestyle() == "--" and len(set(ln.get_xdata())) == 1]
    etichette = [x.get_text() for ax in (conto[0].axes if conto else []) for x in ax.texts]
    check("T3. il grafico del conto ha una linea verticale tratteggiata «inizio cassaforte» al primo trade fuori campione "
          "che entra dopo l'inizio della cassaforte (prima ci sono i trade della selezione); senza la data niente linea",
          x_atteso is not None and 0 < x_atteso < len(t12) and len(verticali) == 1
          and float(verticali[0].get_xdata()[0]) == x_atteso and any("inizio cassaforte" in x for x in etichette)
          and bool((pd.DatetimeIndex(t12["entrata"])[:x_atteso] <= inizio_cas).all()),
          f"linea al trade {x_atteso} di {len(t12)}")
    check("P7b. sessioni_portafoglio: le Sessioni delle strategie hanno lo stesso oggetto df_is", condiviso)
    check("V5b. (docs/92 §3.7) la cella 9 dopo un portafoglio: le stesse schede di prima, byte per byte; il file "
          "portafoglio_… non diventa una scheda",
          _schede_bytes(r) == fatte_prima and all(not k.startswith("portafoglio") for k in fatte_prima),
          f"{len(fatte_prima)} file")
    # la ricerca della foto ha lo stesso id (stessa config e data, altra cartella): la cassaforte già letta in questa
    # sessione si ritrova per id, quindi si toglie prima e dopo
    vf._ESITI_CASSAFORTE.pop(r_foto.id_ricerca, None)
    try:
        famiglia = errore(lambda: vf.mm_e_stress(r_foto, "1, 2"), ValueError, "non è entrata")
    finally:
        vf._ESITI_CASSAFORTE.pop(r_foto.id_ricerca, None)
    check("P5. si ferma prima di ogni calcolo: un numero non entrato in cassaforte, una «stessa famiglia», un numero "
          "fuori tabella, lettere", ferme and famiglia)


def _schede_bytes(r) -> dict:
    """I byte delle schede che la cella 9 scrive ora."""
    out = {}
    for m, j in _zitto(vf.schede, r):
        for x in (m, j):
            with open(x, "rb") as f:
                out[os.path.basename(x)] = f.read()
    return out


# ------------------------------------------------------------------ docs/94: costo massimo, linea «senza costi», pips in %
def _vicino(a, b, tol=1e-12) -> bool:
    return bool(np.isfinite(a) and np.isfinite(b) and abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b))))


def _costo_massimo_a_mano():
    """(docs/94 §1) Il conto del costo massimo su elenchi di trade fatti a mano, anche con il funding."""
    print("\nCosto massimo, il conto a mano (docs/94 §1)")
    from engine.fabbrica.schede import riga_costo_massimo
    from engine.fabbrica.valutatore import costo_massimo, costo_massimo_trade
    from engine.metriche import bp_per_trade
    cm = costo_massimo([50.0, -20.0, 30.0], [40.0, -30.0, 25.0])     # costi 10, 10, 5 bp; netti 40, -30, 25 bp
    check("CM1. (docs/94 §1) a mano: costo pagato = media(lordo − netto) = 25/3 bp = 0,0833%; EV netto = 35/3 bp; costo "
          "massimo = EV netto + costo pagato = il lordo medio (0,20%); margine = EV netto; la riga in %",
          cm["trade"] == 3 and _vicino(cm["pagato"], 25 / 3 / 100) and _vicino(cm["margine"], 35 / 3 / 100)
          and _vicino(cm["massimo"], 60 / 3 / 100) and _vicino(cm["massimo"], cm["margine"] + cm["pagato"])
          and riga_costo_massimo(cm) == "Costo massimo 0,2000% a trade, oggi paghi 0,0833%: margine 0,1167%."
          and riga_costo_massimo(costo_massimo([], [])) == "Costo massimo: nessun trade.", f"{cm}")
    pip, comm = 0.01, 0.0005
    base = pd.DataFrame({"Size": [1.0, -1.0], "EntryPrice": [100.0, 200.0], "ExitPrice": [101.0, 198.0],
                         "CostoExtraPips": [1.0, 1.0]})

    def di(funding):
        t = base.assign(FundingPips=funding)
        lordi, netti = bp_per_trade(t, pip, comm)
        return costo_massimo_trade({"X": t.assign(BpLordi=lordi.to_numpy(), BpNetti=netti.to_numpy())})

    zero, pagato, incassato = di([0.0, 0.0]), di([5.0, 5.0]), di([-5.0, -5.0])
    # a mano, trade per trade: pips di costo = commissione (entrata + uscita) / pip + passo + funding; in % = pips × pip
    # ÷ prezzo d'ingresso × 100
    atteso = np.mean([(comm * (100 + 101) / pip + 1 - 5) * pip / 100 * 100,
                      (comm * (200 + 198) / pip + 1 - 5) * pip / 200 * 100])
    check("CM2. (docs/94 §1) il funding incassato conta in meno nel costo pagato (e quello pagato in più); il costo "
          "massimo non cambia (il lordo è lo stesso), cambia il margine",
          incassato["pagato"] < zero["pagato"] < pagato["pagato"] and _vicino(incassato["pagato"], atteso)
          and _vicino(incassato["massimo"], zero["massimo"]) and _vicino(pagato["massimo"], zero["massimo"])
          and incassato["margine"] > zero["margine"] > pagato["margine"],
          f"pagato {incassato['pagato']:.6f} / {zero['pagato']:.6f} / {pagato['pagato']:.6f}, atteso {atteso:.6f}")


def _costo_massimo(radice, r):
    """(docs/94 §2–§5) Le celle 7, 8 e 9 con il costo massimo, la linea «senza costi», i pips in %, l'avviso dell'Avvio."""
    print("\nCosto massimo, linea «senza costi», pips in % (docs/94)")
    from engine import vetrina_verifica
    from engine.fabbrica import sessione as ses_mod
    from engine.fabbrica.schede import _f as f_md
    from engine.fabbrica.schede import riga_costo_massimo
    from engine.fabbrica.valutatore import costo_massimo, costo_massimo_trade
    from engine.simboli import pip_symbol

    # cella 7: le due colonne, sui trade della cassaforte
    c, mostrate, _, _, _ = _spia(vf.cassaforte, r, "")
    vista = next((df for t, df in mostrate if "costo massimo (%)" in getattr(df, "columns", [])), None)
    ok = vista is not None and len(vista) == len(c.tabella) and not any("costo" in x for x in c.tabella.columns)
    if ok:
        num = vf.numerate(r).set_index("numero")["id_strategia"]
        for riga in vista.to_dict("records"):
            tt = pd.concat(list(c.trade[num.loc[riga["numero"]]].values()))
            pagato = float((tt["BpLordi"] - tt["BpNetti"]).mean()) / 100
            ok = ok and _vicino(riga["costo pagato (%)"], pagato) \
                and _vicino(riga["costo massimo (%)"] - riga["costo pagato (%)"], riga["EV cassaforte (%)"], 1e-9) \
                and _vicino(riga["costo massimo (%)"], float(tt["BpLordi"].mean()) / 100, 1e-9)
    check("CM3. (docs/94 voce 1) cella 7: «costo pagato (%)» = media dei costi dei trade di cassaforte, «costo massimo "
          "(%)» = il loro lordo medio, e costo massimo − costo pagato = «EV cassaforte (%)» della stessa riga; la tabella "
          "ritornata non ha colonne nuove", ok, f"{None if vista is None else vista.to_dict('records')}")

    # cella 8: la riga sotto la tabella della percentuale e la linea «senza costi»
    numero, id_s = vf.numeri_portafoglio(r, "tutte")[0]
    out, _, _, figure, testo = _spia(vf.mm_e_stress, r, str(numero), simulazioni=200, simulazioni_stress=500)
    plt.close("all")
    if isinstance(out, Exception):
        check("CM4. la cella 8 gira", False, repr(out))
        return
    with ses_mod.sessioni(c, id_s) as ss:
        fuori = {m: pd.concat([ses_mod.trade_selezione(x), x.trades_oos]) for m, x in ss.items()}
    atteso = riga_costo_massimo(costo_massimo_trade(fuori))
    righe = [x for x in testo.splitlines() if x.startswith("Costo massimo")]
    check("CM4. (docs/94 voce 2) cella 8: una riga «Costo massimo …% a trade, oggi paghi …%: margine …%» sui trade fuori "
          "campione (selezione + cassaforte), con i numeri fatti a mano dai trade",
          righe == [atteso], f"{righe} contro {atteso!r}")
    mm = out["mm"]
    tab = mm["tabella_oos"]
    fissi, senza_costi = np.asarray(mm["senza_mm"]["guadagni"]), np.asarray(mm["senza_mm"]["guadagni_senza_costi"])
    cifra = mm["senza_mm"]["cifra"]
    # spot: niente funding, quindi i costi di ogni trade sono costo_pips (commissione e passo), in frazione del
    # nozionale di un lotto con valore di 1 pip ÷ nozionale = pip ÷ prezzo
    costi = (tab["costo_pips"] * tab["valore_uscita"] / tab["nozionale_lotto"]).to_numpy(dtype=float)
    differenza = float(senza_costi.sum() - fissi.sum())
    linee = [l for f in figure for a in f.axes for l in a.get_lines()]
    punteggiata = next((l for l in linee if l.get_label() == "senza MM e senza costi"), None)
    senza_mm = next((l for l in linee if str(l.get_label()).startswith("out-of-sample senza MM")), None)
    check("CM5. (docs/94 voce 4) linea «senza MM e senza costi»: alla fine della curva, la distanza dalla curva senza MM "
          "= la somma dei costi dei trade × la cifra a trade; stesso colore della linea senza MM, punteggiata e più "
          "sottile",
          _vicino(differenza, cifra * costi.sum(), 1e-9) and differenza > 0 and punteggiata is not None
          and senza_mm is not None and punteggiata.get_color() == senza_mm.get_color()
          and punteggiata.get_linestyle() == ":" and punteggiata.get_linewidth() < senza_mm.get_linewidth()
          and _vicino(punteggiata.get_ydata()[-1] - senza_mm.get_ydata()[-1], differenza, 1e-9),
          f"differenza {differenza:.4f} $, attesa {cifra * costi.sum():.4f} $")

    # pips → %: il rischio dei trade e il trade da vedere
    tab_is = mm["tabella_is"]
    pip = pip_symbol(SPOT)
    ok_r = np.isfinite(tab_is["rischio_pips"]) & (tab_is["rischio_pips"] > 0)
    pct = (tab_is["rischio_pips"] * pip / tab_is["prezzo_segnale"] * 100)[ok_r]
    rischio = dict(zip(mm["rischio"][""], mm["rischio"][" "]))
    check("CM6. (docs/94 voce 5) «il rischio dei tuoi trade» in %: mediano e medio = pips × pip ÷ prezzo del segnale × "
          "100; nessuna riga in pips",
          rischio.get("Rischio mediano per trade (%, stop + costi)") == vetrina._fmt(float(pct.median()), 2)
          and rischio.get("Rischio medio per trade (%)") == vetrina._fmt(float(pct.mean()), 2)
          and not any("pips" in str(k) for k in rischio), f"{rischio}")
    with ses_mod.sessioni(c, id_s) as ss:
        s = next(iter(ss.values()))
        corta = _zitto(vetrina_verifica.lente, s, periodo="out-of-sample", numero=1, mostra_trigger=False,
                       in_percento=True)
        chiaro = dict(zip(s.tabelle["lente"][""], s.tabelle["lente"][" "]))
        lab = _zitto(vetrina_verifica.lente, s, periodo="out-of-sample", numero=1, mostra_trigger=False)
        lab_chiaro = dict(zip(s.tabelle["lente"][""], s.tabelle["lente"][" "]))
        t = s.trades_oos.sort_values("EntryBar", kind="mergesort").iloc[0]
    x = float(t["BpNetti"]) / 100
    atteso = f"{'+' if x >= 0 else ''}{vetrina._fmt(x, 2)}% netto"
    check("CM7. (docs/94 voce 7) il trade da vedere in %: titolo del grafico e riga «Risultato» = pips netti × pip ÷ "
          "prezzo d'ingresso × 100 (= BpNetti ÷ 100 del motore); senza in_percento il Lab resta in pips",
          corta.layout.title.text.split("<br>")[0].endswith(atteso) and chiaro["Risultato"] == atteso
          and "pips netti" in lab.layout.title.text and lab_chiaro["Risultato"].endswith("pips netti"),
          f"{corta.layout.title.text.split('<br>')[0]} / {chiaro['Risultato']} / {lab_chiaro['Risultato']}")
    plt.close("all")

    # cella 9: le righe della scheda .md, selezione e cassaforte
    fatte = _zitto(vf.schede, r)
    md = next(open(m, encoding="utf-8").read() for m, _ in fatte if os.path.basename(m) == f"{id_s}.md")
    js = json.loads(next(open(j, encoding="utf-8").read() for _, j in fatte if os.path.basename(j) == f"{id_s}.json"))
    with ses_mod.sessioni(c, id_s) as ss:
        sel = costo_massimo_trade({m: ses_mod.trade_selezione(x) for m, x in ss.items()})
    cas = costo_massimo_trade(c.trade[id_s])
    ev = {e["pezzo"]: e["ev_bp"] for e in js["esiti"] if e["pezzo"] in ("selezione", "cassaforte")}
    check("CM8. (docs/94 voce 3) la scheda .md: una riga per selezione e una per cassaforte, con i numeri fatti a mano dai "
          "trade; il margine è l'EV netto del cammino (in %); il .json non ha il costo massimo",
          f"- **Selezione.** {riga_costo_massimo(sel)}" in md and f"- **Cassaforte.** {riga_costo_massimo(cas)}" in md
          and f"margine {f_md(ev['selezione'] / 100, 4)}%" in riga_costo_massimo(sel)
          and f"margine {f_md(ev['cassaforte'] / 100, 4)}%" in riga_costo_massimo(cas)
          and "costo massimo" not in json.dumps(js, ensure_ascii=False).lower(),
          f"{riga_costo_massimo(sel)} / {riga_costo_massimo(cas)} / EV {ev}")

    # Avvio: l'avviso dei file più recenti di quelli su Drive
    progetto, drive = os.path.join(radice, "progetto_avvio"), os.path.join(radice, "drive_avvio")
    os.makedirs(os.path.join(progetto, "dati"))
    os.makedirs(drive)
    for cartella in (os.path.join(progetto, "dati"), drive):
        with open(os.path.join(cartella, f"{SPOT}_M15.csv"), "w") as f:
            f.write("Date,Open\n")
    vero = vetrina.cartella_drive_locale
    vetrina.cartella_drive_locale = lambda: drive
    try:
        os.utime(os.path.join(drive, f"{SPOT}_M15.csv"), (2_000_000_000, 2_000_000_000))       # Drive più recente
        senza, testo_senza = _parlato(vf.cartella_dati_pc, progetto)
        os.utime(os.path.join(progetto, "dati", f"{SPOT}_M15.csv"), (2_000_100_000, 2_000_100_000))   # dati/ più recente
        con, testo_con = _parlato(vf.cartella_dati_pc, progetto)
    finally:
        vetrina.cartella_drive_locale = vero
    lab = io.StringIO()
    vetrina.cartella_drive_locale = lambda: drive
    try:
        with contextlib.redirect_stdout(lab):
            vetrina.cartella_dati_avvio(progetto, False, None, False)
    finally:
        vetrina.cartella_drive_locale = vero
    check("CM9. (docs/94 voce 8, docs/95 §13) Avvio: con un file di dati/ più recente di quello su Drive compare l'avviso "
          "«In dati/ ci sono 1 file più recenti di quelli su Drive …» con la frase della fabbrica (copiarli a mano: "
          "copia_su_drive è del Lab) e basta; senza, la cella non scrive niente; la cartella è Drive; il Lab dice ancora "
          "copia_su_drive", senza == con == drive and testo_senza.strip() == ""
          and [x for x in testo_con.splitlines() if x.strip()] == [
              f"  [ATTENZIONE] In dati/ ci sono 1 file più recenti di quelli su Drive ({SPOT}_M15.csv). La fabbrica "
              "legge quelli su Drive: se ti servono i più recenti, copiali a mano da dati/ nella cartella di Drive."]
          and "Per copiarli accendi copia_su_drive e riesegui l'Avvio." in lab.getvalue(),
          f"{testo_senza!r} / {testo_con!r}")


if __name__ == "__main__":
    sys.exit(esegui())
