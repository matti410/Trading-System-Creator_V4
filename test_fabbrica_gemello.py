"""
Suite di collaudo del gemello a ingresso casuale della fabbrica (docs/82 §16, parte B; i collaudi di §16.7).

Si lancia da terminale, dalla cartella del progetto:

    python test_fabbrica_gemello.py

Solo dati sintetici (engine/fabbrica/sintetici.py), scritti in cartelle temporanee: non servono i file in dati/,
MetaTrader 5 o internet. Usa 3 processi per un collaudo. Stampa una riga per collaudo e alla fine
«RISULTATO: n/n test superati». Dura qualche minuto.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import tempfile
import time
import warnings

import numpy as np
import pandas as pd

from engine.fabbrica import registro, sintetici
from engine.fabbrica import selezione as sel_mod
from engine.fabbrica.blocchi import Blocco, blocchi_da_config
from engine.fabbrica.cassaforte import entra, esito_cassaforte
from engine.fabbrica.config import cartella_asset, config_standard
from engine.fabbrica.dati import Confini, carica_pezzi
from engine.fabbrica.gemello import ESTRAZIONI, basi, gemello, in_parole, pesca, seme_gemello
from engine.fabbrica.generatore import SpazioTeoria, Teoria
from engine.fabbrica.ricerca import FILE_GEMELLO, lancia, prepara
from engine.fabbrica.selezione import strategia_da_riga
from engine.fabbrica.valutatore import Costi, Strategia, ValutatoreLista

warnings.simplefilter("ignore")

BTC, ETH, SPOT = "BINANCE_PERP_BTCUSDT", "BINANCE_PERP_ETHUSDT", "BYBIT_SPOT_ETHUSDT"
CONFINI = {"inizio": "2024-01-01 00:00", "ricerca_ore": 4000, "selezione_ore": 1000, "cassaforte_ore": 500}
BARRE = 22_100
DATA = "20260101"
BLOCCHI = ("E47", "DONCHIAN", "RSI_RIENTRO", "F3_VOLUME_ABOVE_AVG", "ADX", "X0")


def _leggi(p):
    with open(p, "rb") as f:
        return f.read()


def _file_ricerca(e) -> dict:
    return {n: hashlib.sha256(_leggi(os.path.join(e.cartella, n))).hexdigest() for n in sorted(os.listdir(e.cartella))}


def _due_monete(cartella):
    for m, seme, prezzo in ((BTC, 3, 30_000.0), (ETH, 4, 2_000.0)):
        df = sintetici.mercato(BARRE, seme=seme, minuti=15, inizio="2024-01-01", prezzo=prezzo)
        sintetici.scrivi_storico(cartella, m, "M15", df)
        sintetici.scrivi_funding(cartella, m, df, seme=seme)


def _piantato(cartella, veleno=False):
    df = sintetici.mercato_piantato(BARRE, seme=5, minuti=15, inizio="2024-01-01", prezzo=2_000.0, canale_barre=20,
                                    durata_barre=16)
    if veleno:                       # la cassaforte avvelenata: prezzi × 3, volume 1
        dentro = df.index >= Confini.da_config(CONFINI).tratto_cassaforte[0]
        df.loc[dentro, ["Open", "High", "Low", "Close"]] *= 3.0
        df.loc[dentro, "Volume"] = 1.0
    sintetici.scrivi_storico(cartella, SPOT, "M15", df)


def _cfg(monete, processi=1):
    cfg = config_standard(list(monete), "M15", seme=0, processi=processi)
    cfg["confini"] = dict(CONFINI)
    cfg["blocchi"] = {k: v for k, v in cfg["blocchi"].items() if k in BLOCCHI}
    cfg["qualita_1"]["trade_min"] = 30
    cfg["qualita_2"]["trade_min"] = 10
    cfg["budget"].update({"teorie_turno_2": 2, "teorie_passo_2": 3})
    return cfg


def _strategie(prep, quante=12):
    """Le prime strategie del passo 1 (le teorie del turno 1 con le loro durate), per i collaudi del gemello da solo."""
    out = []
    for t in prep.teorie:
        st = SpazioTeoria(t, prep.blocchi, prep.rimaste, prep.orizzonti)
        for p in st.punti_ammessi():
            out.append(Strategia.da_teoria(t, st.valori(p)))
    passo = max(1, len(out) // quante)
    return out[::passo][:quante]


def esegui() -> int:
    ESITI = []
    t0 = time.perf_counter()

    def check(nome, condizione, dettaglio=""):
        ESITI.append(bool(condizione))
        print(f"[{'OK ' if condizione else 'KO '}] {nome}" + (f"  ({dettaglio})" if dettaglio else ""), flush=True)

    with tempfile.TemporaryDirectory() as radice:
        # ------------------------------------------------------------------ il gemello da solo
        print("Il gemello da solo: due monete sintetiche (BTC ed ETH perp), pezzo di ricerca e pezzo di selezione")
        D = os.path.join(radice, "D")
        _due_monete(D)
        cfg = _cfg([BTC, ETH])
        pezzi = carica_pezzi([BTC, ETH], "M15", Confini.da_config(CONFINI), D)
        prep = prepara(cfg, pezzi)
        v_ric = prep.lavoro.valutatore
        v_sel = sel_mod.valutatore_lista(cfg, {m: sel_mod.pezzo_selezione(pezzi[m]) for m in (BTC, ETH)})
        strategie = _strategie(prep)
        uguali, con_trade = True, 0
        for v in (v_ric, v_sel):
            for s in strategie:
                propri = {m: v.per_moneta[m].segnali(s)["segnale"] for m in v.monete}
                a, b = v.valuta(s), v.valuta(s, propri)
                uguali &= a.come_dict() == b.come_dict() or json.dumps(a.come_dict()) == json.dumps(b.come_dict())
                con_trade += a.trade > 0
        check("1. con i segnali della strategia stessa il «gemello» ridà i suoi numeri al bit (trade, EV, t, drawdown, "
              "bp), sul pezzo di ricerca e su quello di selezione, con due monete", uguali and con_trade > 10,
              f"{len(strategie)} strategie × 2 pezzi, {con_trade} con trade")

        rng = np.random.default_rng(1)
        bene, viste = True, 0
        for s in strategie:
            b = basi(v_ric, s)
            for _ in range(5):
                for m, seg in pesca(b, rng).items():
                    n, cand, barre = b[m]
                    g = v_ric.per_moneta[m].segnali(s)
                    ammesse = g["candidate"] & (v_ric.atr[m] > 0)
                    bene &= (len(seg) == barre and int(seg.sum()) == min(n, len(cand)) and bool(ammesse[seg].all())
                             and set(np.flatnonzero(seg)) <= set(cand.tolist()))
                    viste += int(seg.sum())
        filtri_veri = True
        for s in strategie:
            if not s.filtri:
                continue
            for m in v_ric.monete:
                pv = v_ric.per_moneta[m]
                f = np.ones(len(pv.cache.df), dtype=bool)
                for nome in s.filtri:
                    f &= pv.blocchi[nome].maschera(pv.cache, s.lato, s.valori_di(nome) or None)
                filtri_veri &= bool(f[basi(v_ric, s)[m][1]].all())
        check("2. ogni estrazione: per ogni moneta tanti segnali quanti quelli della strategia, senza ripetere una barra, "
              "solo su barre candidate (filtri della strategia veri, fuori dalla quarantena, stop noto alla barra "
              "d'ingresso, ATR giornaliero noto al segnale)", bene and filtri_veri and viste > 0, f"{viste} segnali pescati")

        s0 = next(s for s in strategie if v_ric.valuta(s).trade > 30)
        g1 = gemello(v_ric, s0, ESTRAZIONI, 123)
        g2 = gemello(v_ric, s0, ESTRAZIONI, 123)
        g3 = gemello(v_ric, s0, ESTRAZIONI, 124)
        semi = {seme_gemello(0, "a", "ricerca"), seme_gemello(0, "a", "selezione"), seme_gemello(1, "a", "ricerca"),
                seme_gemello(0, "b", "ricerca")}
        check("3. stesso seme = stessi gemelli, al bit; seme diverso = gemelli diversi; il seme nasce dal seme della "
              "ricerca, dall'id della strategia e dal pezzo", json.dumps(g1) == json.dumps(g2) and g1 != g3
              and len(semi) == 4 and seme_gemello(0, "a", "ricerca") == seme_gemello(0, "a", "ricerca")
              and g1["estrazioni"] == ESTRAZIONI == 50
              and g1["ev_strategia"] == v_ric.valuta(s0).ev_atr and g1["trade_strategia"] == v_ric.valuta(s0).trade,
              f"EV {g1['ev_strategia']:.4f}, gemelli {g1['ev_mediana']:.4f} ({g1['ev_p10']:.4f} … {g1['ev_p90']:.4f}), "
              f"meglio {g1['meglio']} su 50, trade mediani {g1['trade_mediana']}")

        # un trigger casuale costruito: in media la metà dei gemelli fa meglio
        bl = blocchi_da_config(cfg)
        x0 = next(b for b in bl if b.nome == "X0")
        caches = prep.lavoro.caches
        meglio_caso, rng_t = [], np.random.default_rng(7)
        for k in range(16):
            maschere = {id(caches[m]): rng_t.random(len(caches[m].df)) < 0.012 for m in (BTC, ETH)}
            caso = Blocco(f"CASO{k}", "trigger", "caso", 15, _calcola=lambda c, l, v, _m=maschere: _m[id(c)])
            vl = ValutatoreLista([caso, x0], caches, {m: Costi(caches[m].df, prep.costi[m]) for m in (BTC, ETH)})
            sc = Strategia(1, f"CASO{k}", (), "X0", ((f"CASO{k}", ()), ("X0", (("durata_barre", 16), ("perc_stop", 90),
                                                                             ("target", None)))))
            meglio_caso.append(gemello(vl, sc, ESTRAZIONI, k)["meglio"])
        media = float(np.mean(meglio_caso))
        check("4. un trigger a caso costruito (16 trigger casuali, uno su 80 barre): in media circa la metà dei gemelli fa "
              "meglio (fra 15 e 35 su 50)", 15 <= media <= 35, f"media {media:.1f}; {meglio_caso}")

        # un vantaggio piantato: quasi nessun gemello fa meglio
        V = os.path.join(radice, "V")
        _piantato(V)
        cfg_v = _cfg([SPOT])
        pezzi_v = carica_pezzi([SPOT], "M15", Confini.da_config(CONFINI), V)
        prep_v = prepara(cfg_v, pezzi_v)
        sv = Strategia.da_teoria(Teoria(1, "DONCHIAN", (), "X0"), {"DONCHIAN": {"canale_barre": 20},
                                                                    "X0": {"durata_barre": 16, "perc_stop": 90, "target": None}})
        t_g = time.perf_counter()
        gv = gemello(prep_v.lavoro.valutatore, sv, ESTRAZIONI, 5)
        ms = (time.perf_counter() - t_g) / ESTRAZIONI * 1000
        check("5. un vantaggio piantato (Donchian 20 long, 16 barre): nessun gemello fa meglio (al massimo 1 su 50); l'EV "
              "della strategia sta sopra il 90° percentile dei gemelli", gv["meglio"] is not None and gv["meglio"] <= 1
              and gv["ev_strategia"] > gv["ev_p90"],
              f"EV {gv['ev_strategia']:.3f} contro {gv['ev_mediana']:.3f} ({gv['ev_p10']:.3f} … {gv['ev_p90']:.3f}), "
              f"meglio {gv['meglio']}; {ms:.1f} ms per estrazione su {len(pezzi_v[SPOT].ricerca)} barre")
        riga = in_parole(gv, "ricerca")
        check("6. la riga in parole della scheda: EV della strategia, mediana e percentili dei gemelli, quanti fanno meglio",
              riga.startswith("Ricerca: EV ") and "dei gemelli (10°–90° percentile" in riga
              and (f"{gv['meglio']} gemelli su 50 fanno meglio" in riga) and in_parole(None, "cassaforte")
              == "Cassaforte: non calcolato.", riga)

        # ------------------------------------------------------------------ nella ricerca
        print("\nNella ricerca: gemello.json dopo la selezione, nessuna prova, ripresa, processi, cassaforte sigillata")
        A, R, P, W = (os.path.join(radice, k) for k in ("A", "R", "P", "W"))
        for c in (A, R, P):
            _piantato(c)
        _piantato(W, veleno=True)
        e = lancia(cfg_v, A, verbose=False, data=DATA)
        percorso = os.path.join(e.cartella, FILE_GEMELLO)
        with open(percorso, encoding="utf-8") as f:
            dati = json.loads(f.read())
        tab = e.selezione.tabella
        p2 = e.passo_2.set_index("id_strategia")
        ids = [x["id_strategia"] for x in dati["strategie"]]
        coerenti = all(x["ricerca"]["ev_strategia"] == float(p2.loc[x["id_strategia"], "ev_atr"])
                       and x["selezione"]["ev_strategia"] == float(tab.set_index("id_strategia").loc[x["id_strategia"],
                                                                                                    "ev_atr"])
                       and x["ricerca"]["estrazioni"] == x["selezione"]["estrazioni"] == 50 for x in dati["strategie"])
        check("7. gemello.json: una riga per ogni strategia della cella 4 (le scartate comprese), con il gemello su ricerca e "
              "su selezione; l'EV della strategia è quello dell'altopiano e quello della selezione",
              e.finita and ids == list(tab["id_strategia"]) and len(ids) > 0 and coerenti
              and set(e.gemello) == set(ids) and e.gemello[ids[0]]["ricerca"] == dati["strategie"][0]["ricerca"],
              f"{len(ids)} strategie; {[(x['ricerca']['meglio'], x['selezione']['meglio']) for x in dati['strategie']]}")
        prove_prima = _leggi(registro.FileProve(e.cartella).percorso)
        conto_prima = registro.conto_prove(A, [SPOT], "M15")
        gem_prima = _leggi(percorso)
        os.remove(percorso)
        e2 = lancia(cfg_v, A, verbose=False, data=DATA)
        csv = pd.read_csv(registro.FileProve(e.cartella).percorso, dtype=str, keep_default_na=False)
        somma = (len(e.rosa) + sum(int(x) for x in e.passo_1["prove"]) + sum(int(x) for x in e.passo_2["prove_altopiano"])
                 + len(tab))
        check("8. nessuna prova dal gemello: rifatto da capo (gemello.json tolto), gemello.json identico e file delle prove "
              "identico al bit; righe = rosa + turni + altopiano + selezione, nessuna fase «gemello»",
              _leggi(percorso) == gem_prima and _leggi(registro.FileProve(e.cartella).percorso) == prove_prima
              and registro.conto_prove(A, [SPOT], "M15") == conto_prima == len(csv) == somma
              and not any("gemello" in str(x) for x in csv["fase"]) and e2.gemello == e.gemello,
              f"{len(csv)} prove")
        a = lancia(cfg_v, R, ferma_dopo=3, verbose=False, data=DATA)
        b = lancia(cfg_v, R, verbose=False, data=DATA)
        tre = lancia(_cfg([SPOT], processi=3), P, verbose=False, data=DATA)
        w = lancia(cfg_v, W, verbose=False, data=DATA)
        check("9. fermata e ripresa = corsa unica (gemello compreso); 3 processi = 1 processo, stessi gemelli",
              not a.finita and b.finita and _file_ricerca(b) == _file_ricerca(e)
              and {k: v for k, v in _file_ricerca(tre).items() if k != "config.json"}
              == {k: v for k, v in _file_ricerca(e).items() if k != "config.json"} and tre.gemello == e.gemello)
        check("10. cassaforte avvelenata (prezzi × 3, volume 1): ricerca identica al bit, gemello compreso: il gemello di "
              "ricerca e selezione non legge la cassaforte", w.id_ricerca == e.id_ricerca and _file_ricerca(w) == _file_ricerca(e)
              and w.gemello == e.gemello)

        # ------------------------------------------------------------------ in cassaforte
        print("\nIn cassaforte: il gemello delle strategie entrate, dopo il sigillo, scritto con l'esito")
        scelte = list(e.selezione.scelte["id_strategia"])
        righe_prima = len(pd.read_csv(registro.FileProve(e.cartella).percorso, dtype=str, keep_default_na=False))
        c = entra(A, e.id_ricerca, scelte[:1]) if scelte else None
        ok, dettaglio = False, "nessuna strategia scelta"
        if c is not None:
            i = scelte[0]
            riga_c = c.tabella.set_index("id_strategia").loc[i]
            g = c.gemello[i]
            eventi = registro.leggi_registro(cartella_asset(A, [SPOT], "M15"))
            tipi = [x["tipo"] for x in eventi]
            esito_ev = [x for x in eventi if x["tipo"] == "esito_cassaforte"][-1]
            ris = next(x for x in esito_ev["risultati"] if x["id_strategia"] == i)
            righe_dopo = len(pd.read_csv(registro.FileProve(e.cartella).percorso, dtype=str, keep_default_na=False))
            rifatto = esito_cassaforte(A, e.id_ricerca)
            ok = (math.isclose(g["ev_strategia"], float(riga_c["ev_atr"]), rel_tol=0, abs_tol=1e-12)
                  and g["trade_strategia"] == int(riga_c["trade"]) and riga_c["gemelli_meglio"] == g["meglio"]
                  and riga_c["ev_gemello"] == g["ev_mediana"] and g["estrazioni"] == 50
                  and tipi.index("ingresso_cassaforte") < tipi.index("esito_cassaforte")
                  and ris["gemelli_meglio"] == g["meglio"] and ris["ev_gemello"] == g["ev_mediana"]
                  and righe_dopo == righe_prima + 1 and rifatto.gemello[i] == g)
            dettaglio = (f"{riga_c['teoria']}: EV in cassaforte {riga_c['ev_atr']:.3f}, gemelli {g['ev_mediana']:.3f}, "
                         f"meglio {g['meglio']} su 50")
        check("11. cassaforte: il gemello delle strategie entrate, calcolato dopo il sigillo (l'ingresso è nel registro prima "
              "dell'esito), con l'EV della strategia del motore completo; scritto con l'esito nel registro; una sola prova "
              "in più (la strategia), nessuna dal gemello; rifatto, gli stessi gemelli", ok, dettaglio)

    print("\n" + "=" * 70)
    print(f"Durata: {time.perf_counter() - t0:.0f} s")
    ok, tot = sum(ESITI), len(ESITI)
    print(f"RISULTATO: {ok}/{tot} test superati  (pandas {pd.__version__})")
    return 0 if ok == tot else 1


if __name__ == "__main__":
    sys.exit(esegui())
