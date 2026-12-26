"""
Suite di collaudo della ricerca della fabbrica (docs/82 P4, P5, P7, lavoro L3b; C2, docs/82 §11.7; §16.4; dal 08/12 il
flusso nuovo, docs/89 §3 passi 3–10): classifica salvata nello studio, portafoglio e durata per lato, passo 1 in due turni
(una teoria = un punto), altopiano, ripresa. F4 (docs/91 §5): con 3 processi un gruppo solo per turno 1, turno 2 e
altopiano, la ripresa a metà di ogni turno uguale alla corsa unica con 1 processo, nessun processo aperto dopo lancia
(anche dopo un'interruzione), nessun processo avviato per una ricerca già finita.

Si lancia da terminale, dalla cartella del progetto:

    python test_fabbrica_ricerca.py

Solo dati sintetici (engine/fabbrica/sintetici.py), scritti in cartelle temporanee: non servono i file in dati/,
MetaTrader 5 o internet. Usa 3 processi per alcuni collaudi. Stampa una riga per collaudo e alla fine
«RISULTATO: n/n test superati». Dura qualche minuto.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import multiprocessing as mp
import os
import sys
import tempfile
import time
import warnings

import numpy as np
import pandas as pd

from engine.fabbrica import registro, sintetici
from engine.fabbrica import ricerca as ric
from engine.fabbrica.blocchi import blocchi_da_config, trigger_generati
from engine.fabbrica.config import budget_massimo, cartella_asset, config_standard, impronta_config, tetto_budget
from engine.fabbrica.dati import Confini, carica_pezzi
from engine.fabbrica.generatore import Teoria, scegli_portafoglio, stato_registro
from engine.fabbrica.ricerca import (FILE_STUDIO, _ProveTeoria, cartella_studio, conti_ricerca, curva_portafoglio,
                                     giudica_altopiano, lancia, prepara, studia, vicini)
from engine.fabbrica.valutatore import Strategia, qualita_1

warnings.simplefilter("ignore")

PERP, SPOT = "BINANCE_PERP_BTCUSDT", "BYBIT_SPOT_ETHUSDT"
CONFINI = {"inizio": "2024-01-01 00:00", "ricerca_ore": 4000, "selezione_ore": 1000, "cassaforte_ore": 500}
BARRE = 22_100
DATA = "20260101"
BLOCCHI_PICCOLI = ("E47", "DONCHIAN", "RSI_RIENTRO", "F3_VOLUME_ABOVE_AVG", "ADX", "ATR_RELATIVO", "X0")
SOGLIE_ALT = {"mediana_min": 0.7, "peggiore_min": 0.4}


def _dati(cartella, seme=3):
    df = sintetici.mercato(BARRE, seme=seme, minuti=15, inizio="2024-01-01", prezzo=30_000.0)
    sintetici.scrivi_storico(cartella, PERP, "M15", df)
    sintetici.scrivi_funding(cartella, PERP, df, seme=seme)


PORTAFOGLIO = ["E47", "DONCHIAN", "RSI_RIENTRO"]      # i tre trigger della ricerca piccola, sui due lati


def _config(processi=1, seme=0, durata=(16, 16)):
    """La config standard con i blocchi piccoli, il portafoglio (i tre trigger sui due lati) e la durata per lato."""
    cfg = config_standard([PERP], "M15", seme=seme, processi=processi)
    cfg["confini"] = dict(CONFINI)
    cfg["blocchi"] = {k: v for k, v in cfg["blocchi"].items() if k in BLOCCHI_PICCOLI}
    cfg["qualita_1"]["trade_min"] = 30
    cfg["portafoglio"] = {"long": list(PORTAFOGLIO), "short": list(PORTAFOGLIO)}
    cfg["durata"] = {"long": int(durata[0]), "short": int(durata[1])}
    cfg["budget"].update({"teorie_turno_2": 3, "teorie_passo_2": 4, "totale": 100_000})
    return cfg


def _con_portafoglio(cfg, cartella, quanti=3, durata=16):
    """Come le celle 1–3: lo studio, i primi `quanti` sopra zero per lato, la durata e il tetto del budget."""
    pezzi = carica_pezzi(cfg["monete"], cfg["timeframe"], Confini.da_config(cfg["confini"]), cartella)
    st = studia(cfg, pezzi, cartella)
    port = scegli_portafoglio(st.classifica, {lato: quanti for lato in ((1, -1) if "short" in cfg["lati"] else (1,))})
    cfg = json.loads(json.dumps(cfg))
    cfg["portafoglio"] = {"long": port.get(1, []), "short": port.get(-1, [])}
    cfg["durata"] = {"long": durata, "short": durata}
    cfg["budget"]["totale"] = tetto_budget(conti_ricerca(cfg, st.blocchi, st.rimaste)["massimo"])
    return cfg, st


def _prove_studio(cfg, cartella) -> pd.DataFrame:
    return pd.read_csv(registro.FileProve(cartella_studio(cfg, cartella)).percorso, dtype=str, keep_default_na=False)


def _leggi(percorso):
    with open(percorso, "rb") as f:
        return f.read()


def _jsonl(percorso):
    with open(percorso, encoding="utf-8") as f:
        return [json.loads(r) for r in f.read().splitlines()]


def _file(esito):
    return {n: _leggi(os.path.join(esito.cartella, n)) for n in ("passo_1.jsonl", "turno_2.jsonl", "passo_2.jsonl")} | {
        "prove": _leggi(registro.FileProve(esito.cartella).percorso)}


def _fotografia(cartella, salta="fabbrica"):
    """{percorso: sha256} di tutti i file sotto `cartella`, tranne quelli sotto `salta`."""
    out = {}
    for radice, _, nomi in os.walk(cartella):
        if os.path.relpath(radice, cartella).split(os.sep)[0] == salta:
            continue
        for n in nomi:
            p = os.path.join(radice, n)
            out[os.path.relpath(p, cartella)] = hashlib.sha256(_leggi(p)).hexdigest()
    return out


def _in_ordine(righe, quante, solo_passano=False):
    scelte = [(i, r) for i, r in enumerate(righe) if r["t"] == r["t"] and r["t"] is not None
              and (r["passa"] or not solo_passano)]
    scelte.sort(key=lambda x: (-x[1]["t"], x[0]))
    return [r for _, r in scelte[:quante]]


def _posti_a_mano(righe, posti):
    """(docs/105) La regola dei posti rifatta a mano: metà a ogni lato, i posti liberi ai migliori rimasti."""
    ordine = sorted(righe, key=lambda r: (-r["t"], r["teoria"]))
    scelte = [r for lato in "LS" for r in [x for x in ordine if x["teoria"][0] == lato][: posti // 2]]
    for r in ordine:
        if len(scelte) < posti and r not in scelte:
            scelte.append(r)
    return sorted(scelte, key=lambda r: (-r["t"], r["teoria"]))


def esegui() -> int:
    ESITI = []
    t0 = time.perf_counter()

    def check(nome, condizione, dettaglio=""):
        ESITI.append(bool(condizione))
        print(f"[{'OK ' if condizione else 'KO '}] {nome}" + (f"  ({dettaglio})" if dettaglio else ""), flush=True)

    # ------------------------------------------------------------------ l'altopiano
    print("\nL'altopiano: i vicini e il giudizio")

    def vicini_di(tf, blocco, valori, chiave):
        b = {x.nome: x for x in blocchi_da_config({"timeframe": tf, "blocchi": {blocco: {}, "X0": {}}})}
        teoria = Teoria(1, blocco, (), "X0") if b[blocco].tipo == "trigger" else Teoria(1, "DONCHIAN", (blocco,), "X0")
        if teoria.trigger == "DONCHIAN":
            b.update({x.nome: x for x in blocchi_da_config({"timeframe": tf, "blocchi": {"DONCHIAN": {}}})})
        v = {"X0": {"durata_barre": 4, "perc_stop": 90, "target": 90}, blocco: valori}
        if teoria.trigger == "DONCHIAN":
            v["DONCHIAN"] = {"canale_barre": 16}
        s = Strategia.da_teoria(teoria, {k: dict(x) for k, x in v.items()})
        return sorted(x[2] for x in vicini(s, b) if x[0] == chiave)

    def durata(tf, barre):
        b = {x.nome: x for x in blocchi_da_config({"timeframe": tf, "blocchi": {"E5": {}, "X0": {}}})}
        s = Strategia.da_teoria(Teoria(1, "E5", (), "X0"), {"X0": {"durata_barre": barre, "perc_stop": 90, "target": None}})
        return sorted(x[2] for x in vicini(s, b) if x[0] == "X0.durata_barre")

    tabella = {("M15", 4): [3, 5], ("M15", 8): [7, 9], ("M15", 16): [14, 18], ("M15", 32): [27, 37],
               ("H1", 1): [2], ("H1", 2): [1, 3], ("H1", 4): [3, 5], ("H1", 8): [7, 9],
               ("H4", 1): [2], ("H4", 2): [1, 3], ("D1", 1): [2]}
    sbagliati = {k: durata(*k) for k, atteso in tabella.items() if durata(*k) != atteso}
    check("1. la tabella dei vicini della durata (P5) rifatta: M15, H1, H4, D1, spostamento minimo di 1 barra", not sbagliati,
          str(sbagliati))
    check("2. i vicini della durata standard (docs/82 §16.2): 4 → 3 e 5, 16 → 14 e 18, 32 → 27 e 37, uguali su ogni "
          "timeframe (sono barre)", all(durata(tf, 4) == [3, 5] and durata(tf, 16) == [14, 18] and durata(tf, 32) == [27, 37]
                                       for tf in ("M1", "M15", "H1", "H4", "D1")))
    b_std = {x.nome: x for x in blocchi_da_config({**config_standard([PERP], "H4"), "durata": {"long": 16, "short": 16}})}
    s_std = Strategia.da_teoria(Teoria(1, "E5", (), "X0"), {"X0": {"durata_barre": 16, "perc_stop": 90, "target": None}})
    v_std = [(x[0], x[2]) for x in vicini(s_std, b_std)]
    check("3. l'uscita standard nell'altopiano (D2 = A): durata 16 → 14 e 18, stop 90 → 80 e 95, nessun vicino del target: "
          "4 vicini", v_std == [("X0.durata_barre", 14), ("X0.durata_barre", 18), ("X0.perc_stop", 80), ("X0.perc_stop", 95)],
          str(v_std))
    check("4. periodo di RSI al minimo di 5 barre: resta solo il vicino sopra (H4 5 → 6; H1 6 → 5 e 7)",
          vicini_di("H4", "RSI_RIENTRO", {"periodo_barre": 5, "soglia": 25}, "RSI_RIENTRO.periodo_barre") == [6]
          and vicini_di("H1", "RSI_RIENTRO", {"periodo_barre": 6, "soglia": 25}, "RSI_RIENTRO.periodo_barre") == [5, 7])
    # docs/82 §12, D2 = B (15/11): le soglie dei quattro blocchi a ±15% al passo della soglia, a metà lontano dal
    # valore, spostamento di almeno un passo; il percentile dello stop resta al valore adiacente della griglia
    check("5. soglie dei quattro blocchi a ±15% (D2 = B: RSI 30 → 25 e 35, ADX 25 → 21 e 29, ATR 1,0 → 0,8 e 1,2; "
          "anche fuori dal valore standard); percentile dello stop: il valore adiacente di 70, 80, 90, 95",
          vicini_di("M15", "RSI_RIENTRO", {"periodo_barre": 24, "soglia": 30}, "RSI_RIENTRO.soglia") == [25, 35]
          and vicini_di("M15", "RSI_RIENTRO", {"periodo_barre": 24, "soglia": 25}, "RSI_RIENTRO.soglia") == [21, 29]
          and vicini_di("M15", "RSI_RIENTRO", {"periodo_barre": 24, "soglia": 3}, "RSI_RIENTRO.soglia") == [2, 4]
          and vicini_di("M15", "ADX", {"periodo_barre": 14, "soglia": 25}, "ADX.soglia") == [21, 29]
          and vicini_di("M15", "ATR_RELATIVO", {"breve_barre": 14, "lungo_barre": 100, "soglia": 1.0},
                        "ATR_RELATIVO.soglia") == [0.8, 1.2]
          and vicini_di("M15", "ATR_RELATIVO", {"breve_barre": 8, "lungo_barre": 192, "soglia": 1.5},
                        "ATR_RELATIVO.soglia") == [1.3, 1.7]
          and vicini_di("M15", "ADX", {"periodo_barre": 24, "soglia": 30}, "X0.perc_stop") == [80, 95]
          and all(isinstance(x, int) for x in vicini_di("M15", "ADX", {"periodo_barre": 14, "soglia": 25}, "ADX.soglia")))
    b_x0 = {x.nome: x for x in blocchi_da_config({"timeframe": "M15", "blocchi": {"E5": {}, "X0": {}}})}
    s_x0 = Strategia.da_teoria(Teoria(1, "E5", (), "X0"), {"X0": {"durata_barre": 16, "perc_stop": 85, "target": 90}})
    chiavi = [x[0] for x in vicini(s_x0, b_x0)]
    check("6. il target non ha vicini; durata 16 e percentile 85 ne hanno due ciascuno (85 → 80 e 90)",
          chiavi == ["X0.durata_barre"] * 2 + ["X0.perc_stop"] * 2
          and [x[2] for x in vicini(s_x0, b_x0) if x[0] == "X0.perc_stop"] == [80, 90], str(chiavi))

    def picco(larghezza):
        b = {x.nome: x for x in blocchi_da_config({"timeframe": "M15", "blocchi": {"DONCHIAN": {}, "X0": {}}})}
        s = Strategia.da_teoria(Teoria(1, "DONCHIAN", (), "X0"), {"DONCHIAN": {"canale_barre": 40},
                                                                   "X0": {"durata_barre": 16, "perc_stop": 90, "target": None}})

        def t(st):
            c, d = st.valori_di("DONCHIAN")["canale_barre"], st.valori_di("X0")["durata_barre"]
            return 10.0 * math.exp(-((c - 40) / larghezza) ** 2 - ((d - 16) / larghezza) ** 2)

        vic = [(t(Strategia.da_teoria(Teoria(1, "DONCHIAN", (), "X0"), v)), 5.0) for *_, v in vicini(s, b)]
        return giudica_altopiano(t(s), vic, SOGLIE_ALT)

    stretto, largo = picco(3.0), picco(60.0)
    check("7. picco stretto: il t crolla a ±15% sulle ore, non regge", not stretto["regge"], stretto["motivo"])
    check("8. picco largo: il t a ±15% resta alto, regge", largo["regge"] and largo["mediana"] > 9)
    check("9. un vicino con EV non positivo, un vicino non calcolabile, nessun vicino: non regge",
          not giudica_altopiano(10, [(9, 5), (9, -1)], SOGLIE_ALT)["regge"]
          and not giudica_altopiano(10, [(9, 5), (math.nan, 5)], SOGLIE_ALT)["regge"]
          and not giudica_altopiano(10, [], SOGLIE_ALT)["regge"]
          and giudica_altopiano(10, [(7, 1), (4, 1), (8, 1)], SOGLIE_ALT)["regge"]
          and not giudica_altopiano(10, [(9, 1), (3.9, 1), (9, 1)], SOGLIE_ALT)["regge"])

    with tempfile.TemporaryDirectory() as radice:
        F, R, P, S, Q, I = (os.path.join(radice, x) for x in ("F", "R", "P", "S", "Q", "I"))
        for c in (F, R, P, S, Q, I):
            _dati(c)
        os.makedirs(os.path.join(F, "studio"))
        with open(os.path.join(F, "studio", "diario_pc.jsonl"), "w", encoding="utf-8") as f:
            f.write('{"prova": 1}\n')
        prima = _fotografia(F)

        # ------------------------------------------------------------------ una ricerca piccola
        print("\nUna ricerca piccola in due turni: lo studio, il portafoglio (3 trigger per lato), turno 1, turno 2 dalle 3 "
              "T+F migliori, 4 all'altopiano")
        cfg = _config()
        e = lancia(cfg, F, verbose=False, data=DATA)
        n1 = e.imbuto["turno_1"]                    # 3 trigger × (1 + 3 filtri) × 1 uscita, per lato
        r1, r2 = _jsonl(os.path.join(e.cartella, "passo_1.jsonl")), _jsonl(os.path.join(e.cartella, "passo_2.jsonl"))
        rt2 = _jsonl(os.path.join(e.cartella, "turno_2.jsonl"))
        csv_f = pd.read_csv(registro.FileProve(e.cartella).percorso, dtype=str, keep_default_na=False)
        csv_s = _prove_studio(cfg, F)
        check("10. finita: config, turno 1, turno 2, passo 2, prove e stato su disco; la classifica nella cartella dello "
              "studio, accanto", e.finita and all(os.path.exists(os.path.join(e.cartella, n)) for n in
                                                  ("config.json", "passo_1.jsonl", "turno_2.jsonl", "passo_2.jsonl",
                                                   "stato.json"))
              and not os.path.exists(os.path.join(e.cartella, "rosa.json"))
              and os.path.exists(os.path.join(cartella_studio(cfg, F), FILE_STUDIO))
              and json.load(open(os.path.join(e.cartella, "stato.json"), encoding="utf-8"))["fase"] == "finita",
              f"imbuto {e.imbuto}, {e.prove} prove, {e.durata_s:.0f} s")
        somma = sum(len(r["prove"]) for r in r1 + rt2 + r2) + len(e.selezione.tabella)
        check("11. conteggio esatto: righe del file = prove dei due turni, del passo 2 e della selezione; il conto "
              "dell'asset = queste + una per trigger e lato della classifica (nel file dello studio)",
              len(csv_f) == somma == e.prove and len(csv_s) == len(e.classifica) > 0
              and registro.conto_prove(F, [PERP], "M15") == e.prove + len(e.classifica),
              f"{len(csv_f)}, {somma}, {e.prove}, classifica {len(e.classifica)}")
        fasi = csv_f["fase"].value_counts().to_dict()
        check("12. ogni prova del turno 2 nel conto con la fase «passo_1_turno_2», quelle del turno 1 con «passo_1», quelle "
              "della classifica con «classifica»; ogni strategia una riga sola per pezzo",
              fasi.get("passo_1_turno_2") == sum(len(r["prove"]) for r in rt2) > 0
              and fasi.get("passo_1") == sum(len(r["prove"]) for r in r1) and "rosa" not in fasi
              and set(csv_s["fase"]) == {"classifica"}
              and all(p["fase"] == "passo_1_turno_2" for r in rt2 for p in r["prove"])
              and csv_f["id_strategia"][csv_f["pezzo"] == "ricerca"].is_unique
              and sorted(csv_f.loc[csv_f["pezzo"] == "selezione", "id_strategia"]) == sorted(e.sopravvissute["id_strategia"]),
              str(fasi))
        check("13. passo 1, nei due turni: una teoria = un punto, una prova (docs/89 §3 passo 6); niente genetico",
              all(len(r["prove"]) == r["punti_ammessi"] == 1 and "modo" not in r for r in r1 + rt2))
        check("14. budget mai superato: altopiano ≤ 60, totale ≤ budget massimo meno selezione e cassaforte; il budget "
              "massimo = turno 1 + turno 2 al massimo + teorie × 60 + 2 × teorie",
              all(r["prove_altopiano"] <= 60 for r in r2) and e.prove <= e.budget_massimo - 2 * 4
              and e.budget_massimo == budget_massimo(n1, cfg, n1 * 3 // 4, 3) == n1 + 3 * 2 + 4 * 60 + 2 * 4,
              f"{e.prove} ≤ {e.budget_massimo - 8}")
        check("15. lo zoom non c'è più: nessuna prova con fase «zoom» (file della ricerca e conto), il passo 2 ha solo "
              "l'altopiano; le prove dell'altopiano sono quelle contate",
              not any(p["fase"].startswith("zoom") for r in r1 + rt2 + r2 for p in r["prove"])
              and not any(str(f).startswith("zoom") for f in csv_f["fase"]) and not any("giri" in r for r in r2)
              and all(sum(1 for p in r["prove"] if p["fase"] == "altopiano") == r["prove_altopiano"] for r in r2))
        tf = sorted((r for r in r1 if r["migliore"] and r["teoria"].split("|")[2] not in ("-",)),
                    key=lambda r: (-r["t"], r["teoria"]))
        attese_t2 = []
        for r in _posti_a_mano(tf, 3):
            lato, trig, f1, u = r["teoria"].split("|")
            for f2 in ("F3_VOLUME_ABOVE_AVG", "ADX", "ATR_RELATIVO"):
                if f2 != f1 and {f1, f2} != {"ADX", "ATR_RELATIVO"}:
                    filtri = [x for x in ("F3_VOLUME_ABOVE_AVG", "ADX", "ATR_RELATIVO") if x in (f1, f2)]
                    attese_t2.append(f"{lato}|{trig}|{'+'.join(filtri)}|{u}")
        attese_t2 = list(dict.fromkeys(attese_t2))
        check("16. turno 2: 3 teorie T+F tenute (la migliore di ogni lato, poi la migliore rimasta), ognuna con tutti i secondi "
              "filtri compatibili, mai ADX con ATR relativo, i doppi tolti", [r["teoria"] for r in rt2] == attese_t2
              and len(tf) > 3, f"{[r['teoria'] for r in rt2]}")
        tenute = sorted((r for r in r1 + rt2 if r["migliore"]), key=lambda r: (-r["t"], r["teoria"]))
        check("17. all'altopiano 4 teorie tenute dei due turni: le 2 migliori long e le 2 migliori short (docs/105)",
              [r["teoria"] for r in r2] == [r["teoria"] for r in _posti_a_mano(tenute, 4)]
              and [r["teoria"][0] for r in r2].count("L") == 2
              and [r["teoria"] for r in r2] != [r["teoria"] for r in tenute[:4]]
              and all(next(p for p in r["prove"] if p["id"] == r["migliore"])["passa"] for r in tenute),
              f"{[r['teoria'] for r in r2]}")
        bene = True
        for r in r2:
            storia = next(x for x in r1 + rt2 if x["teoria"] == r["teoria"])["prove"]
            bene &= [g["candidata"] for g in r["altopiano"]] == [x["id"] for x in _in_ordine(storia, 3, True)][: len(r["altopiano"])]
        check("18. altopiano: la candidata è la strategia del passo 1 che passa la condizione 1 (una teoria è un punto: una "
              "candidata al più)", bene and all(len(r["altopiano"]) <= 1 for r in r2))
        bene = all(r["scelta"] is None or (r["scelta"]["passa"] and qualita_1_passa(r["scelta"], cfg)) for r in r2)
        prima_cand = all(not r["altopiano"] or r["altopiano"][0]["candidata"] == _in_ordine(
            next(x for x in r1 + rt2 if x["teoria"] == r["teoria"])["prove"], 1, True)[0]["id"] for r in r2)
        check("19. altopiano: la candidata è la migliore del passo 1 che passa la condizione 1; la scelta passa la "
              "condizione 1", bene and prima_cand)
        t_sel = e.selezione.tabella
        check("20. imbuto e tabelle coerenti, con la classifica, il portafoglio e i due turni",
              e.imbuto == {"classifica": len(e.classifica), "portafoglio": 6, "turno_1": 4 * 6,
                           "turno_1_tenute": sum(1 for r in r1 if r["migliore"]), "turno_2": len(rt2),
                           "turno_2_tenute": sum(1 for r in rt2 if r["migliore"]), "passo_2": 4,
                           "altopiano": int((e.passo_2["esito"] == "regge").sum()),
                           "selezione": int((t_sel["esito"] != "scartata").sum()),
                           "scelte": int((t_sel["esito"] == "scelta").sum())}
              and len(e.sopravvissute) == e.imbuto["altopiano"]
              and list(e.passo_1["turno"]) == [1] * n1 + [2] * len(rt2), str(e.imbuto))
        durate = {(p["valori"]["X0"]["durata_barre"], r["teoria"][0]) for r in r1 + rt2 + r2 for p in r["prove"]
                  if p["fase"] != "altopiano"}
        check("21. ogni teoria esce alla durata del suo lato (16 barre, stop 90, target spento)",
              durate == {(16, "L"), (16, "S")}
              and all(p["valori"]["X0"]["perc_stop"] == 90 and p["valori"]["X0"]["target"] is None
                      for r in r1 + rt2 for p in r["prove"]), str(durate))
        eventi = registro.leggi_registro(cartella_asset(F, [PERP], "M15"))
        avvio = [x for x in eventi if x["tipo"] == "avvio_ricerca"]
        fine = [x for x in eventi if x["tipo"] == "fine_ricerca"]
        check("22. registro: avvio con impronta della config, teorie e perché, la classifica, il portafoglio e la durata, "
              "i blocchi della ricerca, degeneri all'avvio, budget", len(avvio) == 1
              and avvio[0]["impronta_config"] == impronta_config(cfg)
              and avvio[0]["teorie"]["teorie"] == n1 and avvio[0]["classifica_misurati"] == len(e.classifica)
              and avvio[0]["portafoglio"] == cfg["portafoglio"] and avvio[0]["durata"] == cfg["durata"]
              and set(avvio[0]["tenuti"]) == {"long", "short"}
              and avvio[0]["degeneri_avvio"] == e.degeneri_avvio and avvio[0]["budget_massimo"] == e.budget_massimo)
        check("23. registro: fine con imbuto, degeneri dell'altopiano, prove contate (con la classifica) e soglia da leggere",
              len(fine) == 1 and fine[0]["imbuto"] == e.imbuto and fine[0]["prove"]["questa_ricerca"] == e.prove
              and fine[0]["prove"]["asset"] == e.prove + len(e.classifica) and fine[0]["prove"]["soglia_da_leggere"] > 1.96
              and fine[0]["degeneri_altopiano"] == e.degeneri_altopiano)

        # ------------------------------------------------------------------ ripresa
        print("\nFermata a metà e ripresa: nel turno 1, nel turno 2, nell'altopiano")
        a = lancia(cfg, R, ferma_dopo=n1 - 3, verbose=False, data=DATA)
        p1 = os.path.join(a.cartella, "passo_1.jsonl")
        with open(p1, "a", encoding="utf-8") as f:
            f.write('{"teoria": "L|DONCHIAN|-')                        # il PC si spegne a metà riga
        with open(registro.FileProve(a.cartella).percorso, "a", encoding="utf-8") as f:
            f.write(f"{a.id_ricerca},ricerca,passo_1,L|E47")
        b = lancia(cfg, R, ferma_dopo=4, verbose=False, data=DATA)     # il resto del turno 1 e la prima del turno 2
        with open(os.path.join(b.cartella, "turno_2.jsonl"), "a", encoding="utf-8") as f:
            f.write('{"teoria": "S|DONCHIAN|F3')                        # anche nel turno 2
        b2 = lancia(cfg, R, ferma_dopo=len(rt2) + 1, verbose=False, data=DATA)   # il resto del turno 2, 2 dell'altopiano
        c = lancia(cfg, R, verbose=False, data=DATA)
        check("24. fermata nel turno 1, poi dentro il turno 2, poi dentro l'altopiano, poi fino in fondo",
              not a.finita and len(a.passo_1) == n1 - 3 and not b.finita and len(b.passo_1) == n1 + 1
              and not b2.finita and len(b2.passo_2) == 2 and c.finita,
              f"{len(a.passo_1)}, {len(b.passo_1)}, {len(b2.passo_1)} e {len(b2.passo_2)}")
        check("25. ripresa = corsa unica, bit per bit: turno 1, turno 2, passo 2 e file delle prove (righe a metà comprese)",
              _file(c) == _file(e))
        check("26. stesse tabelle e stesso conto delle prove (le prove della classifica una volta sola, con quattro lanci)",
              c.passo_1.equals(e.passo_1) and c.passo_2.equals(e.passo_2) and c.prove == e.prove
              and registro.conto_prove(R, [PERP], "M15") == e.prove + len(e.classifica) and c.imbuto == e.imbuto
              and _prove_studio(cfg, R).equals(csv_s))
        ev_r = registro.leggi_registro(cartella_asset(R, [PERP], "M15"))
        check("27. la ripresa non scrive un secondo avvio né una seconda fine",
              [x["tipo"] for x in ev_r] == ["avvio_ricerca", "fine_ricerca"])
        d = lancia(cfg, R, verbose=False, data=DATA)
        check("28. rilanciare una ricerca finita non aggiunge niente", _file(d) == _file(e)
              and len(registro.leggi_registro(cartella_asset(R, [PERP], "M15"))) == 2)

        # ------------------------------------------------------------------ processi
        print("\n1 processo o 3")
        falsa = os.path.join(cartella_asset(P, [PERP], "M15"), "20250101_falsa")
        registro.aggiungi_prove(falsa, [{"id_ricerca": "falsa", "pezzo": "ricerca", "fase": "passo_1", "teoria": "x",
                                         "id_strategia": f"s{i}", "trade": 1, "ev_atr": 1.0, "t": 1.0} for i in range(5)])
        cfg3 = _config(processi=3)
        gruppi, imap_vero = [], ric._Gruppo.imap

        def imap_contato(self, funzione, compiti):          # ogni volta che un turno usa i processi: quale gruppo
            risultati = imap_vero(self, funzione, compiti)
            gruppi.append(self.pool)
            return risultati

        ric._Gruppo.imap = imap_contato
        try:
            tre = lancia(cfg3, P, verbose=False, data=DATA)
            usi_tre = list(gruppi)
            gruppi.clear()
            di_nuovo = lancia(cfg3, P, verbose=False, data=DATA)
            usi_di_nuovo = list(gruppi)
        finally:
            ric._Gruppo.imap = imap_vero
        f3, f1 = _file(tre), _file(e)
        stesse = all(f3[n] == f1[n] for n in ("passo_1.jsonl", "turno_2.jsonl", "passo_2.jsonl"))
        check("29. 3 processi = 1 processo: turno 1, turno 2, passo 2 e prove identici, stesso id (i processi non stanno "
              "nell'impronta)", stesse and tre.id_ricerca == e.id_ricerca and f3["prove"] == f1["prove"]
              and tre.passo_2.equals(e.passo_2))
        check("30. con il conto alterato (5 prove di un'altra ricerca) gli esiti non cambiano: cambia solo il numero",
              stesse and registro.conto_prove(P, [PERP], "M15") == tre.prove + len(tre.classifica) + 5)
        check("30b. F4: con 3 processi un gruppo solo per turno 1, turno 2 e altopiano; finita la ricerca nessun processo "
              "resta aperto; rilanciarla non avvia processi e non cambia i file",
              len(usi_tre) == 3 and len({id(g) for g in usi_tre}) == 1 and not mp.active_children()
              and not usi_di_nuovo and _file(di_nuovo) == f3,
              f"{len(usi_tre)} turni con i processi, {len({id(g) for g in usi_tre})} gruppi")
        a3 = lancia(cfg3, Q, ferma_dopo=n1 - 3, verbose=False, data=DATA)            # a metà del turno 1
        vivi = [len(mp.active_children())]
        b3 = lancia(cfg3, Q, ferma_dopo=4, verbose=False, data=DATA)                 # il resto, e una del turno 2
        vivi.append(len(mp.active_children()))
        b3b = lancia(cfg3, Q, ferma_dopo=len(rt2) + 1, verbose=False, data=DATA)     # il resto del turno 2, 2 dell'altopiano
        vivi.append(len(mp.active_children()))
        c3 = lancia(cfg3, Q, verbose=False, data=DATA)
        sel = lambda x: _leggi(os.path.join(x.cartella, "selezione.json"))           # noqa: E731
        check("30c. F4: 3 processi fermati a metà del turno 1, del turno 2 e dell'altopiano, poi fino in fondo = 1 "
              "processo in una corsa sola: turno 1, turno 2, passo 2, selezione e prove identici; dopo ogni fermata "
              "nessun processo aperto",
              not a3.finita and len(a3.passo_1) == n1 - 3 and not b3.finita and len(b3.passo_1) == n1 + 1
              and not b3b.finita and len(b3b.passo_2) == 2 and c3.finita and _file(c3) == _file(e)
              and sel(c3) == sel(e) and vivi == [0, 0, 0] and not mp.active_children(), f"processi aperti {vivi}")

        def interrompi(info):                                    # il ■ del notebook a metà del turno 1
            if info["numero"] >= 2:
                raise KeyboardInterrupt

        try:
            lancia(cfg3, I, verbose=False, data=DATA, avanzamento=interrompi)
            interrotta = False
        except KeyboardInterrupt:
            interrotta = True
        vivi_dopo = len(mp.active_children())
        d3 = lancia(cfg3, I, verbose=False, data=DATA)
        check("30d. F4: un'interruzione (■) a metà del turno 1 con 3 processi chiude tutti i processi; la ripresa finisce "
              "la ricerca uguale alla corsa unica", interrotta and vivi_dopo == 0 and d3.finita
              and _file(d3) == _file(e) and sel(d3) == sel(e), f"processi aperti dopo l'interruzione: {vivi_dopo}")

        # ------------------------------------------------------------------ seme e due ricerche
        print("\nIl seme e due ricerche sullo stesso asset")
        istantanea = stato_registro()
        cfg1 = _config(seme=1)
        e1 = lancia(cfg1, F, verbose=False, data=DATA)
        q1 = {r["teoria"]: [p["id"] for p in r["prove"]] for r in r1}
        q2 = {r["teoria"]: [p["id"] for p in r["prove"]] for r in _jsonl(os.path.join(e1.cartella, "passo_1.jsonl"))}
        check("31. seme diverso: una ricerca nuova, con le stesse prove al passo 1 (non c'è più il genetico) e la stessa "
              "classifica, riletta dallo stesso studio", e1.id_ricerca != e.id_ricerca and q1 == q2
              and cartella_studio(cfg1, F) == cartella_studio(cfg, F) and e1.classifica.equals(e.classifica))
        check("32. due ricerche sullo stesso asset si sommano; la classifica comune una volta sola",
              registro.conto_prove(F, [PERP], "M15") == e.prove + e1.prove + len(e.classifica),
              f"{e.prove} + {e1.prove} + {len(e.classifica)}")
        check("33. registro delle condizioni identico prima e dopo una ricerca", stato_registro() == istantanea)
        dopo = _fotografia(F)
        nuovi = {tuple(os.path.relpath(os.path.join(r, n), F).split(os.sep)[:2]) for r, _, ns in os.walk(F) for n in ns}
        check("34. separazione: la cartella «studio» di Mattia e i dati restano identici al bit; si scrive solo in "
              "fabbrica/<SYMBOL>_<TIMEFRAME>/", dopo == prima and all(x[0] != "fabbrica" or x[1] == f"{PERP}_M15"
                                                                       for x in nuovi), str(sorted(set(dopo) ^ set(prima))))

        # ------------------------------------------------------------------ le combinazioni degeneri
        print("\nLe combinazioni degeneri")
        pezzi = carica_pezzi([PERP], "M15", Confini.da_config(CONFINI), S)
        prep = prepara(cfg, pezzi, S)
        lav = prep.lavoro
        rsi = lav.per_nome["RSI_RIENTRO"]
        trovata = None
        for periodo, soglia in itertools.product(range(47, 37, -1), (4, 5, 6)):
            if periodo not in rsi.griglia["periodo_barre"] and lav.controllo.degenere(rsi, 1, {"periodo_barre": periodo,
                                                                                               "soglia": soglia}):
                trovata = {"periodo_barre": periodo, "soglia": soglia}
                break
        teoria_rsi = Teoria(1, "RSI_RIENTRO", (), "X0")
        pt = _ProveTeoria(lav, teoria_rsi)
        uscita = {"durata_barre": 16, "perc_stop": 90, "target": None}
        t_deg, contata = pt.valuta({"RSI_RIENTRO": dict(trovata or {}), "X0": dict(uscita)}, "altopiano") if trovata else (0, True)
        check("35. una combinazione nuova (fuori dalla griglia) degenere: si scarta, si annota, non conta",
              trovata is not None and math.isnan(t_deg) and not contata and not pt.nuove and len(pt.degeneri) == 1
              and next(iter(pt.degeneri.values()))["esito"] in ("RARA", "SEMPRE_FALSA"), str(trovata))
        t_ok, contata_ok = pt.valuta({"RSI_RIENTRO": {"periodo_barre": 25, "soglia": 26}, "X0": dict(uscita)}, "altopiano")
        check("36. una combinazione nuova buona passa da verifica_degenerazione e conta una prova",
              contata_ok and len(pt.nuove) == 1 and (rsi.nome, 1, (("periodo_barre", 25), ("soglia", 26)))
              in lav.controllo.controlli[PERP]._esiti)
        check("37. la preparazione rilegge lo studio solo se è suo: nella cartella S lo rifà, ed è uguale a quello di F",
              not prep.studio_letto and prep.classifica.equals(e.classifica) and prep.rimaste == prepara(cfg, pezzi, F).rimaste)

        # ------------------------------------------------------------------ C2: la config standard, tutto il catalogo
        print("\nC2 e §13: la config standard, tutto il catalogo e i trigger generati, con budget ridotti")
        S2 = os.path.join(radice, "S2")
        df_s = sintetici.mercato(BARRE, seme=3, minuti=15, inizio="2024-01-01", prezzo=30_000.0)
        sintetici.scrivi_storico(S2, PERP, "M15", df_s)
        sintetici.scrivi_funding(S2, PERP, df_s, seme=3)
        cfg_s = config_standard([PERP], "M15", seme=0, processi=1)
        cfg_s["confini"] = dict(CONFINI)
        cfg_s["qualita_1"]["trade_min"] = 30
        cfg_s["budget"].update({"teorie_turno_2": 3, "teorie_passo_2": 2})
        cfg_s["altopiano"]["prove_max"] = 4
        cfg_s, st_s = _con_portafoglio(cfg_s, S2)
        es = lancia(cfg_s, S2, verbose=False, data=DATA)
        res = es.resoconto["blocchi"]
        filtri_max = max(res[x]["filtro"]["tenuti"] for x in res)
        tf_s = sum(1 for t in es.passo_1.itertuples() if t.turno == 1 and "|-|" not in t.teoria)
        n_gen = len(trigger_generati())
        check("38. config standard con tutto il catalogo e i generati (48 + generati trigger e 31 filtri sul long, 47 + "
              "generati e 31 sullo short): la classifica li misura tutti, nella ricerca i 3 primi per lato; turno 1 = "
              "trigger del portafoglio × (1 + filtri) per lato; budget massimo con la formula nuova, tetto rispettato",
              es.finita and res["long"]["trigger"]["blocchi"] == 48 + n_gen and res["short"]["trigger"]["blocchi"] == 47 + n_gen
              and all(res[x]["trigger"]["tenuti"] == len(cfg_s["portafoglio"][x]) <= 3 for x in res)
              and len(es.classifica) > 48 + n_gen and es.classifica.equals(st_s.classifica)
              and es.imbuto["turno_1"] == sum(res[x]["trigger"]["tenuti"] * (1 + res[x]["filtro"]["tenuti"]) for x in res)
              and es.budget_massimo == budget_massimo(es.imbuto["turno_1"], cfg_s, tf_s, filtri_max)
              and es.budget_massimo <= cfg_s["budget"]["totale"] and es.prove <= es.budget_massimo
              and 0 < es.imbuto["turno_2"] <= 3 * (filtri_max - 1),
              f"imbuto {es.imbuto}, prove {es.prove} di {es.budget_massimo}, tetto {cfg_s['budget']['totale']}")

        n = _classifica_nella_ricerca(check, radice, 39)

        # ------------------------------------------------------------------ C2 su più timeframe (docs/82 §11.7)
        for symbol, tf, minuti, confini in CASI_TF:
            n = _caso_timeframe(check, radice, symbol, tf, minuti, confini, n)

        # ------------------------------------------------------------------ §12 e §16: i valori standard
        n = _valori_standard(check, radice, n)

        # ------------------------------------------------------------------ docs/105: i posti divisi fra i due lati
        n = _posti_divisi(check, radice, n)

    print("\n" + "=" * 70)
    print(f"Durata: {time.perf_counter() - t0:.0f} s")
    ok, tot = sum(ESITI), len(ESITI)
    print(f"RISULTATO: {ok}/{tot} test superati  (pandas {pd.__version__})")
    return 0 if ok == tot else 1


def qualita_1_passa(riga, cfg) -> bool:
    """La condizione 1 rifatta dalle misure scritte nella riga."""
    from engine.fabbrica.valutatore import Misure
    m = Misure(*(riga[k] for k in ("trade", "totale_atr", "ev_atr", "t", "dd_atr", "peso_max", "totale_su_dd", "ev_bp")))
    return qualita_1(m, cfg["qualita_1"])[0]


# ------------------------------------------------------------------ C2 su più timeframe (docs/82 §11.7)
# Barre sintetiche su M15, M5 e H1 (perpetual) e uno spot (solo long), con la config standard intera (tutto il catalogo
# ammesso sul timeframe), il portafoglio dei 3 primi per lato e budget ridotti. Su ogni caso: esclusioni per timeframe con
# il motivo, classifica e tenuti, turno 1 e turno 2, conto delle prove, ripresa dopo una fermata = corsa unica,
# 1 processo = 3, cassaforte sigillata.
CASI_TF = (
    (PERP, "M15", 15, {"inizio": "2024-01-01 00:00", "ricerca_ore": 3000, "selezione_ore": 1200, "cassaforte_ore": 600}),
    (PERP, "M5", 5, {"inizio": "2024-01-01 00:00", "ricerca_ore": 1500, "selezione_ore": 700, "cassaforte_ore": 300}),
    (PERP, "H1", 60, {"inizio": "2024-01-01 00:00", "ricerca_ore": 9000, "selezione_ore": 4000, "cassaforte_ore": 2000}),
    (SPOT, "M15", 15, {"inizio": "2024-01-01 00:00", "ricerca_ore": 3000, "selezione_ore": 1200, "cassaforte_ore": 600}),
)


def _cfg_tf(symbol, tf, confini, processi=1):
    """La config standard senza i trigger generati (la classifica con i generati ha i suoi collaudi: 38 e la sezione
    «la classifica nella ricerca»)."""
    cfg = config_standard([symbol], tf, seme=0, processi=processi)
    cfg["blocchi"] = {k: v for k, v in cfg["blocchi"].items() if k not in trigger_generati()}
    cfg["confini"] = dict(confini)
    cfg["qualita_1"]["trade_min"] = 30
    cfg["budget"].update({"teorie_turno_2": 3, "teorie_passo_2": 2})
    cfg["altopiano"]["prove_max"] = 4
    return cfg


def _scrivi_tf(cartella, symbol, tf, minuti, confini, veleno=False):
    n = int(sum(confini[k] for k in ("ricerca_ore", "selezione_ore", "cassaforte_ore")) * 60 / minuti) + 100
    df = sintetici.mercato_piantato(n, seme=5, minuti=minuti, inizio="2024-01-01", prezzo=30_000.0)
    if veleno:                       # la cassaforte avvelenata: prezzi × 3, volume 1
        dentro = df.index >= Confini.da_config(confini).tratto_cassaforte[0]
        df.loc[dentro, ["Open", "High", "Low", "Close"]] *= 3.0
        df.loc[dentro, "Volume"] = 1.0
    sintetici.scrivi_storico(cartella, symbol, tf, df)
    if "_PERP_" in symbol:
        sintetici.scrivi_funding(cartella, symbol, df, seme=5)


def _file_ricerca(esito) -> dict:
    """{nome: sha256} di ogni file nella cartella della ricerca (config, turni, passo 2, prove, selezione, stato)."""
    return {n: hashlib.sha256(_leggi(os.path.join(esito.cartella, n))).hexdigest() for n in sorted(os.listdir(esito.cartella))}


def _caso_timeframe(check, radice, symbol, tf, minuti, confini, n) -> int:
    from engine.fabbrica.blocchi import FILTRI_FLUSSO, MOTIVI_ESCLUSIONE
    from engine.fabbrica.config import BLOCCHI_STANDARD, blocchi_esclusi
    from engine.fabbrica.schede import TOLTO_DALLA_CONFIG
    from engine.fabbrica.generatore import teorie_turno_2
    from engine.fabbrica.schede import esclusi_dalla_config
    nome = f"{symbol} {tf}"
    print(f"\nC2 su {nome}: config standard intera, budget ridotti")
    cartelle = {k: os.path.join(radice, f"tf_{symbol}_{tf}_{k}") for k in ("A", "R", "P", "W")}
    for k, c in cartelle.items():
        _scrivi_tf(c, symbol, tf, minuti, confini, veleno=(k == "W"))
    cfg, _ = _con_portafoglio(_cfg_tf(symbol, tf, confini), cartelle["A"])
    e = lancia(cfg, cartelle["A"], verbose=False, data=DATA)

    esclusi = blocchi_esclusi(tf, [symbol])
    fuori = {x["blocco"] for x in esclusi}
    righe = e.classifica
    check(f"{n}. {nome}: i blocchi esclusi sul timeframe ({len(esclusi)}) stanno fuori dalla config, ognuno con il suo "
          "motivo; la scheda li elenca uguali; nessuno di loro nella classifica",
          set(cfg["blocchi"]) == set(BLOCCHI_STANDARD) - fuori
          and all(((x["blocco"], tf) in MOTIVI_ESCLUSIONE or x["blocco"] in FILTRI_FLUSSO) and x["motivo"] for x in esclusi)
          and [x for x in esclusi_dalla_config(cfg) if x["tipo"] != TOLTO_DALLA_CONFIG] == esclusi
          and not (set(righe["blocco"]) & fuori),
          ", ".join(sorted(fuori)) or "nessuno")
    res = e.resoconto["blocchi"]
    lati = ["long"] if symbol == SPOT else ["long", "short"]
    check(f"{n + 1}. {nome}: la classifica sui lati {lati} (E19 solo long); nella ricerca i trigger del portafoglio (i "
          "primi 3 sopra zero per lato) e tutti i filtri rimasti",
          sorted(set(righe["lato"])) == sorted(lati) and list(res) == lati
          and not len(righe[(righe["blocco"] == "E19") & (righe["lato"] == "short")])
          and all(res[x]["trigger"]["tenuti"] == len(cfg["portafoglio"][x]) == min(3, int((righe[righe["lato"] == x]["posto"] > 0).sum()))
                  for x in lati)
          and all(res[x]["filtro"]["tenuti"] == res[x]["filtro"]["blocchi"] - sum(
              1 for u in e.resoconto["blocchi_usciti"] if u["lato"] == x and u["blocco"] in
              {b.nome for b in blocchi_da_config(cfg) if b.tipo == "filtro"}) for x in lati),
          "; ".join(f"{x}: {res[x]['trigger']['blocchi']} trigger → {res[x]['trigger']['tenuti']}, "
                    f"{res[x]['filtro']['blocchi']} filtri → {res[x]['filtro']['tenuti']}" for x in lati))
    p1 = e.passo_1
    t1 = p1[p1["turno"] == 1]
    tf_tenute = t1[t1["tenuta"] & ~t1["teoria"].str.contains(r"\|-\|") & ~t1["teoria"].str.contains(r"\+")]
    scelte = [Teoria(1 if t.startswith("L") else -1, t.split("|")[1], (t.split("|")[2],), t.split("|")[3])
              for t in (r["teoria"] for r in _posti_a_mano(tf_tenute[["teoria", "t"]].to_dict("records"), 3))]
    attese = [t.id for t in teorie_turno_2(scelte, cfg, blocchi_da_config(cfg), _tenuti_da_registro(e))]
    t2 = list(p1[p1["turno"] == 2]["teoria"])
    check(f"{n + 2}. {nome}: turno 1 = trigger del portafoglio × (1 + filtri) × 1 uscita; turno 2 = 3 T+F (la migliore "
          "di ogni lato, poi la migliore rimasta) con tutti i secondi filtri compatibili, mai ADX con ATR relativo; tutte dei lati della ricerca",
          e.imbuto["turno_1"] == len(t1) == sum(res[x]["trigger"]["tenuti"] * (1 + res[x]["filtro"]["tenuti"])
                                                for x in lati)
          and t2 == attese and len(t2) > 0 and not any("ADX" in t and "ATR_RELATIVO" in t for t in t2)
          and all(t[0] in "".join(x[0].upper() for x in lati) for t in p1["teoria"]),
          f"turno 1 {len(t1)} teorie, turno 2 {len(t2)}")
    csv_f = pd.read_csv(registro.FileProve(e.cartella).percorso, dtype=str, keep_default_na=False)
    fasi = csv_f["fase"].value_counts().to_dict()
    check(f"{n + 3}. {nome}: conto delle prove esatto (turno 1, turno 2 con la sua fase, altopiano, selezione; più la "
          "classifica) = conto dell'asset; sotto il budget massimo, che sta sotto il tetto",
          e.finita and len(csv_f) == e.prove and registro.conto_prove(cartelle["A"], [symbol], tf) == e.prove + len(righe)
          and fasi.get("passo_1") == int(t1["prove"].sum()) and "rosa" not in fasi
          and fasi.get("passo_1_turno_2", 0) == int(p1[p1["turno"] == 2]["prove"].sum())
          and e.prove <= e.budget_massimo <= cfg["budget"]["totale"], f"{e.prove} prove, {fasi}")
    a = lancia(cfg, cartelle["R"], ferma_dopo=e.imbuto["turno_1"] + max(1, e.imbuto["turno_2"] // 2), verbose=False,
               data=DATA)
    b = lancia(cfg, cartelle["R"], verbose=False, data=DATA)
    tre = lancia({**cfg, "processi": 3}, cartelle["P"], verbose=False, data=DATA)
    check(f"{n + 4}. {nome}: fermata a metà del turno 2 e ripresa = corsa unica, bit per bit; 3 processi = 1 processo "
          "(turni, altopiano, prove, selezione, stato)",
          not a.finita and len(a.passo_1) < e.imbuto["turno_1"] + e.imbuto["turno_2"] and b.finita
          and _file_ricerca(b) == _file_ricerca(e) and tre.id_ricerca == e.id_ricerca
          and {k: v for k, v in _file_ricerca(tre).items() if k != "config.json"}
          == {k: v for k, v in _file_ricerca(e).items() if k != "config.json"},
          f"fermata dopo {len(a.passo_1)} teorie; con 3 processi diverso solo config.json, che scrive «processi»")
    w = lancia(cfg, cartelle["W"], verbose=False, data=DATA)
    check(f"{n + 5}. {nome}: cassaforte avvelenata (prezzi × 3, volume 1): ogni file della ricerca identico al bit, "
          "turni compresi: la cassaforte resta sigillata", w.id_ricerca == e.id_ricerca
          and _file_ricerca(w) == _file_ricerca(e) and w.classifica.equals(e.classifica))
    return n + 6

def _tenuti_da_registro(e) -> dict:
    """I blocchi della ricerca, per lato, dall'avvio scritto nel registro."""
    for x in registro.leggi_registro(os.path.dirname(e.cartella)):
        if x.get("tipo") == "avvio_ricerca" and x["id_ricerca"] == e.id_ricerca:
            return {(1 if lato == "long" else -1): nomi for lato, nomi in x["tenuti"].items()}
    raise AssertionError("avvio non trovato")


# ------------------------------------------------------------------ la classifica nella ricerca (docs/89 §3 passi 3–6)
def _classifica_nella_ricerca(check, radice, n) -> int:
    """Un vantaggio piantato in un generato: in cima alla classifica, nel portafoglio e nelle teorie; il conto della
    classifica; ripresa e processi; un lato vuoto; il portafoglio vuoto; la curva dell'orizzonte."""
    print("\nLa classifica nella ricerca: un vantaggio piantato in un trigger generato (8 barre)")
    G = "G0045_P50_SU"
    cartelle = {k: os.path.join(radice, f"classifica_{k}") for k in ("A", "R", "P", "U", "N")}
    df = sintetici.mercato_con_generato(G, n=BARRE, seme=1)
    for c in cartelle.values():
        sintetici.scrivi_storico(c, PERP, "M15", df)
        sintetici.scrivi_funding(c, PERP, df, seme=1)

    def cfg_g(blocchi, processi=1, port=None):
        cfg = config_standard([PERP], "M15", seme=0, processi=processi, orizzonte=8)
        cfg["confini"] = dict(CONFINI)
        cfg["blocchi"] = {k: {} for k in blocchi}
        cfg["qualita_1"]["trade_min"] = 30
        cfg["budget"].update({"teorie_turno_2": 2, "teorie_passo_2": 2, "totale": 100_000})
        cfg["altopiano"]["prove_max"] = 4
        port = port or {}
        cfg["portafoglio"] = {"long": list(port.get(1, [])), "short": list(port.get(-1, []))}
        return cfg

    blocchi = ("E47", "RSI_RIENTRO", G, "F3_VOLUME_ABOVE_AVG", "X0")
    pezzi = carica_pezzi([PERP], "M15", Confini.da_config(CONFINI), cartelle["A"])
    st = studia(cfg_g(blocchi), pezzi, cartelle["A"])
    port = scegli_portafoglio(st.classifica, {1: 2, -1: 2})
    cfg = cfg_g(blocchi, port=port)
    e = lancia(cfg, cartelle["A"], verbose=False, data=DATA)
    cl = e.classifica
    check(f"{n}. il vantaggio piantato nel generato è primo nella classifica long, entra nel portafoglio e nelle teorie "
          "del turno 1; la ricerca rilegge lo studio della cella 1", e.finita
          and cl[cl["lato"] == "long"].iloc[0]["blocco"] == G and port[1][0] == G and e.tempi.get("studio_letto")
          and any(t.startswith(f"L|{G}|") for t in e.passo_1["teoria"]), f"{port} {e.imbuto}")
    csv_s = _prove_studio(cfg, cartelle["A"])
    csv_f = pd.read_csv(registro.FileProve(e.cartella).percorso, dtype=str, keep_default_na=False)
    check(f"{n + 1}. conto: una riga per trigger e lato misurato (fase «classifica», «CLASSIFICA_H8_<blocco>_<lato>», "
          "trade = eventi, ev = guadagno lordo) nel file dello studio e nel conto dell'asset; il budget della ricerca non "
          "le comprende e non si supera",
          len(csv_s) == len(cl) > 0 and set(csv_s["fase"]) == {"classifica"} and set(csv_s["teoria"]) == {"classifica"}
          and f"CLASSIFICA_H8_{G}_long" in set(csv_s["id_strategia"])
          and list(csv_s["trade"]) == [str(x) for x in cl["eventi"]]
          and len(csv_f) == e.prove and registro.conto_prove(cartelle["A"], [PERP], "M15") == e.prove + len(cl)
          and e.prove <= e.budget_massimo, f"{len(csv_s)} righe della classifica")
    a = lancia(cfg, cartelle["R"], ferma_dopo=2, verbose=False, data=DATA)
    b = lancia(cfg, cartelle["R"], verbose=False, data=DATA)
    tre = lancia({**cfg, "processi": 3}, cartelle["P"], verbose=False, data=DATA)
    check(f"{n + 2}. fermata e ripresa = corsa unica, bit per bit (le prove della classifica una volta sola); 3 processi "
          "= 1", not a.finita and b.finita and _file_ricerca(b) == _file_ricerca(e) and tre.classifica.equals(cl)
          and registro.conto_prove(cartelle["R"], [PERP], "M15") == e.prove + len(cl)
          and {k: v for k, v in _file_ricerca(tre).items() if k != "config.json"}
          == {k: v for k, v in _file_ricerca(e).items() if k != "config.json"})
    u = lancia(cfg_g(blocchi, port={1: port[1]}), cartelle["U"], verbose=False, data=DATA)
    check(f"{n + 3}. un lato senza trigger nel portafoglio: la ricerca prosegue con l'altro, solo teorie long",
          u.finita and len(u.passo_1) and all(t.startswith("L|") for t in u.passo_1["teoria"]), str(u.imbuto))
    try:
        lancia(cfg_g(blocchi), cartelle["N"], verbose=False, data=DATA)
        fermata = ""
    except ValueError as err:
        fermata = str(err)
    check(f"{n + 4}. il portafoglio vuoto sui due lati: la ricerca si ferma con il messaggio", "portafoglio è vuoto" in fermata,
          fermata)
    c = curva_portafoglio(st, port)
    giusti = []
    for lato, nome in ((1, "long"), (-1, "short")):
        righe = cl[(cl["lato"] == nome) & cl["blocco"].isin(port[lato])]
        x = c[(c["lato"] == nome) & (c["H"] == 8)].iloc[0]
        giusti.append(int(x["eventi"]) == int(righe["eventi"].sum())
                      and abs(x["lordo_atr"] - (righe["lordo_atr"] * righe["eventi"]).sum() / righe["eventi"].sum()) < 1e-12
                      and abs(x["costo_atr"] - (righe["costo_atr"] * righe["eventi"]).sum() / righe["eventi"].sum()) < 1e-12)
    check(f"{n + 5}. la curva dell'orizzonte: da 1 a 2 × H teorico (16) per lato; il punto a H teorico è la media, pesata "
          "sugli eventi, delle righe del portafoglio nella classifica; il funding medio accanto",
          all(giusti) and sorted(set(c["H"])) == list(range(1, 17)) and c["funding_atr"].notna().all(), str(giusti))
    return n + 6


# ------------------------------------------------------------------ §12 e §16: i valori standard (docs/82 §12.8, §16.4)
def _valori_standard(check, radice, n) -> int:
    from engine.fabbrica.blocchi import VALORI_STANDARD
    from engine.fabbrica.config import VERSIONE, controlla_config
    from engine.fabbrica.generatore import spazio_teoria
    print("\n§12 e §16 · I blocchi con parametri e le uscite sul valore standard (decisioni del 15/11 e del 29/11)")
    std = {b: {k: v[0] for k, v in g.items()} for b, g in VALORI_STANDARD.items()}

    def fermi(valori: dict) -> bool:
        return all(valori[b] == std[b] for b in valori if b in std)

    def uscita_std(valori: dict, orizzonti) -> bool:
        u = valori.get("X0") or valori.get("X3") or valori.get("X1")
        return u["perc_stop"] == 90 and u["target"] is None and u["durata_barre"] in orizzonti

    # passo 1: un punto per teoria su ogni timeframe, senza dati; la durata è l'H del lato (X3 e X1 scritti a mano)
    teorie = (Teoria(1, "RSI_RIENTRO", ("ADX",), "X0"), Teoria(-1, "DONCHIAN", ("ATR_RELATIVO", "F3_VOLUME_ABOVE_AVG"), "X3"),
              Teoria(1, "E5", (), "X1"))
    sbagliati = {}
    for H in (4, 16, 32):
        for tf in ("M1", "M5", "M15", "M30", "H1", "H4", "D1"):
            cfg_h = {**config_standard([PERP], tf), "durata": {"long": H, "short": H}}
            cfg_h["blocchi"] = {**cfg_h["blocchi"], "X3": {}, "X1": {}}
            bl = blocchi_da_config(cfg_h)
            orizzonti = {(t.trigger, t.lato): (H,) for t in teorie}
            for t in teorie:
                st = spazio_teoria(t, bl, {}, orizzonti)
                ammessi = st.punti_ammessi()
                if (st.spazio.totale != 1 or len(ammessi) != 1 or st.quanti_ammessi() != 1
                        or not all(fermi(st.valori(p)) and uscita_std(st.valori(p), (H,)) for p in ammessi)):
                    sbagliati[(tf, t.id, H)] = st.spazio.totale
    try:
        spazio_teoria(teorie[2], blocchi_da_config({**config_standard([PERP], "M15"), "blocchi": {
            **config_standard([PERP], "M15")["blocchi"], "X1": {}}}), {}, {("E5", -1): (21,)})
        senza = False
    except ValueError:
        senza = True
    check(f"{n}. passo 1 con la config standard, da M1 a D1: ogni teoria è un punto solo (durata = l'H del suo lato, "
          "stop 90, target spento; anche con X3 e X1 scritti a mano); i quattro blocchi sempre sul valore standard; un "
          "trigger fuori dal portafoglio si ferma", not sbagliati and senza, str(sbagliati))

    # una ricerca piccola con la config standard
    Z, Z1 = os.path.join(radice, "Z"), os.path.join(radice, "Z1")
    for c in (Z, Z1):
        _dati(c)
    cfg = _config(durata=(16, 8))
    e = lancia(cfg, Z, verbose=False, data=DATA)
    r1, rt2 = _jsonl(os.path.join(e.cartella, "passo_1.jsonl")), _jsonl(os.path.join(e.cartella, "turno_2.jsonl"))
    r2 = _jsonl(os.path.join(e.cartella, "passo_2.jsonl"))
    e1 = lancia(_config(seme=1, durata=(16, 8)), Z1, verbose=False, data=DATA)
    q = {r["teoria"]: [(p["id"], p["t"]) for p in r["prove"]] for r in r1 + rt2}
    q1 = {r["teoria"]: [(p["id"], p["t"]) for p in r["prove"]]
          for r in _jsonl(os.path.join(e1.cartella, "passo_1.jsonl")) + _jsonl(os.path.join(e1.cartella, "turno_2.jsonl"))}
    oriz = {"L": 16, "S": 8}
    bene = True
    for r in r1 + rt2:
        o = (oriz[r["teoria"][0]],)
        bene &= (r["punti_ammessi"] == 1 == len(r["prove"])
                 and {p["valori"]["X0"]["durata_barre"] for p in r["prove"]} == set(o)
                 and all(uscita_std(p["valori"], o) and fermi(p["valori"]) for p in r["prove"]))
    check(f"{n + 1}. passo 1, nei due turni, con durata 16 long e 8 short: una prova per teoria, l'uscita alla durata del "
          "suo lato, stop 90 e target spento; il seme non cambia il passo 1",
          e.finita and r1 and rt2 and bene and q == q1, f"{len(r1)} teorie al turno 1, {len(rt2)} al turno 2")
    fasi = {p["fase"] for r in r1 + rt2 + r2 for p in r["prove"]}
    check(f"{n + 2}. nessuna prova con fase «zoom»: solo turno 1, turno 2 e altopiano; l'imbuto senza la riga dello zoom",
          fasi <= {"passo_1", "passo_1_turno_2", "altopiano"} and "zoom" not in json.dumps(e.imbuto)
          and list(e.imbuto) == ["classifica", "portafoglio", "turno_1", "turno_1_tenute", "turno_2", "turno_2_tenute",
                                 "passo_2", "altopiano", "selezione", "scelte"], str(sorted(fasi)))
    attesi_v = {"RSI_RIENTRO.periodo_barre": {12, 16}, "RSI_RIENTRO.soglia": {25, 35}, "DONCHIAN.canale_barre": {17, 23},
                "ADX.periodo_barre": {12, 16}, "ADX.soglia": {21, 29}, "ATR_RELATIVO.breve_barre": {12, 16},
                "ATR_RELATIVO.lungo_barre": {85, 115}, "ATR_RELATIVO.soglia": {0.8, 1.2}}
    durate_v = {8: {7, 9}, 16: {14, 18}}
    visti, fuori, troppi = {}, [], []
    for r in r2:
        for g in r["altopiano"]:
            if len(g["vicini"]) > 14:
                troppi.append(r["teoria"])
            centro = next(p for p in next(x for x in r1 + rt2 if x["teoria"] == r["teoria"])["prove"]
                          if p["id"] == g["candidata"])["valori"]["X0"]["durata_barre"]
            for v in g["vicini"]:
                visti.setdefault(v["parametro"], set()).add(v["valore"])
                if v["parametro"] in attesi_v and v["valore"] not in attesi_v[v["parametro"]]:
                    fuori.append((v["parametro"], v["valore"]))
                if v["parametro"] == "X0.durata_barre" and v["valore"] not in durate_v[centro]:
                    fuori.append((v["parametro"], centro, v["valore"]))
                if v["parametro"] == "X0.perc_stop" and v["valore"] not in (80, 95):
                    fuori.append((v["parametro"], v["valore"]))
    # e i vicini calcolati direttamente, su ogni blocco (nella ricerca piccola non tutti sono candidati)
    bl_m15 = {b.nome: b for b in blocchi_da_config({**config_standard([PERP], "M15"), "durata": {"long": 16, "short": 16}})}
    uscita = {"durata_barre": 16, "perc_stop": 90, "target": None}
    diretti = {}
    for t in (Teoria(1, "RSI_RIENTRO", ("ATR_RELATIVO",), "X0"), Teoria(1, "DONCHIAN", ("ADX",), "X0")):
        s = Strategia.da_teoria(t, {**{b: dict(std[b]) for b in (t.trigger, *t.filtri)}, "X0": dict(uscita)})
        for chiave, _, valore, _ in vicini(s, bl_m15, 0.15, 1):
            diretti.setdefault(chiave, set()).add(valore)
    check(f"{n + 3}. altopiano: i vicini fatti a mano (RSI 14 → 12 e 16, soglia 30 → 25 e 35; Donchian 20 → 17 e 23; ADX "
          "14 → 12 e 16, 25 → 21 e 29; ATR 14 → 12 e 16, 100 → 85 e 115, 1,0 → 0,8 e 1,2; uscite: 8 → 7 e 9, 16 → 14 e "
          "18, stop 90 → 80 e 95), uno alla volta, nessun vicino del target; nella ricerca al massimo 14 "
          "vicini per candidata e 60 prove per teoria",
          {k: v for k, v in diretti.items() if k in attesi_v} == attesi_v
          and diretti["X0.durata_barre"] == {14, 18} and diretti["X0.perc_stop"] == {80, 95}
          and "X0.target" not in diretti and "X0.target" not in visti and "X0.perc_stop" in visti and not fuori
          and not troppi and all(r["prove_altopiano"] <= 60 for r in r2), f"{ {k: sorted(v) for k, v in visti.items()} } {fuori}")
    csv_z = pd.read_csv(registro.FileProve(e.cartella).percorso, dtype=str, keep_default_na=False)
    tf_z = sum(1 for r in r1 if "|-|" not in r["teoria"])
    f_max = max(e.resoconto["blocchi"][x]["filtro"]["tenuti"] for x in e.resoconto["blocchi"])
    t2_max = min(cfg["budget"]["teorie_turno_2"], tf_z) * (f_max - 1)
    al_2 = min(cfg["budget"]["teorie_passo_2"], e.imbuto["turno_1"] + t2_max)
    check(f"{n + 4}. budget_massimo = turno 1 + turno 2 al massimo + teorie × 60 + 2 × teorie; il budget non si "
          "supera; una riga per prova", len(csv_z) == e.prove
          and registro.conto_prove(Z, [PERP], "M15") == e.prove + len(e.classifica)
          and e.prove <= e.budget_massimo
          and e.budget_massimo == budget_massimo(e.imbuto["turno_1"], cfg, tf_z, f_max)
          == e.imbuto["turno_1"] + t2_max + al_2 * 60 + 2 * al_2
          and set(cfg["budget"]) == {"totale", "teorie_turno_2", "teorie_passo_2"},
          f"{e.prove} prove, massimo {e.budget_massimo}")
    # una config della versione 7 (con la rosa) si ferma con il messaggio
    v7 = {k: v for k, v in json.loads(json.dumps(cfg)).items() if k not in ("classifica", "portafoglio", "durata")}
    v7.update({"versione": 7, "rosa": {"orizzonti_barre": [4, 16, 32], "soglia_famiglia": 0.6, "rho_max": 0.3,
                                       "min_eventi": 200, "catalogo_generato": 1}})
    try:
        controlla_config(v7)
        msg = ""
    except ValueError as err:
        msg = str(err)
    check(f"{n + 5}. una config della versione 7 (con la rosa) si ferma con il messaggio: questa fabbrica legge solo la "
          f"versione {VERSIONE}, rilancia le celle 1–3", VERSIONE == 10 and "versione 7" in msg and "solo la versione 10" in msg
          and "rilancia le celle 1–3" in msg, msg)

    # il vantaggio piantato a 40 barre: con la config standard il canale resta 20
    Q = os.path.join(radice, "Q")
    sintetici.scrivi_storico(Q, SPOT, "M15", sintetici.mercato_piantato(BARRE, seme=5, minuti=15, inizio="2024-01-01",
                                                                       prezzo=2_000.0, canale_barre=40))
    cfg_q = config_standard([SPOT], "M15", seme=0, processi=1)
    cfg_q["confini"] = dict(CONFINI)
    cfg_q["blocchi"] = {k: v for k, v in cfg_q["blocchi"].items() if k in ("E47", "DONCHIAN", "RSI_RIENTRO",
                                                                            "F3_VOLUME_ABOVE_AVG", "X0")}
    cfg_q["qualita_1"]["trade_min"] = 30
    cfg_q["budget"].update({"teorie_turno_2": 2, "teorie_passo_2": 2, "totale": 100_000})
    cfg_q["portafoglio"] = {"long": ["E47", "DONCHIAN", "RSI_RIENTRO"], "short": []}
    try:
        eq = lancia(cfg_q, Q, verbose=False, data=DATA)
        tutte = [p for nome in ("passo_1.jsonl", "turno_2.jsonl", "passo_2.jsonl")
                 if os.path.exists(os.path.join(eq.cartella, nome))          # senza teorie al turno 2 il file non c'è
                 for r in _jsonl(os.path.join(eq.cartella, nome)) for p in r["prove"]]
        canali = {p["valori"]["DONCHIAN"]["canale_barre"] for p in tutte if "DONCHIAN" in p["valori"]
                  and p["fase"] != "altopiano"}
        vicini_c = {p["valori"]["DONCHIAN"]["canale_barre"] for p in tutte if "DONCHIAN" in p["valori"]
                    and p["fase"] == "altopiano"}
        scelte = {json.loads(v).get("DONCHIAN", {}).get("canale_barre") for v in eq.sopravvissute["valori"]}
        fermata = ""
    except ValueError as err:          # nessuna teoria: nessun canale diverso da 20, per forza
        canali, vicini_c, scelte, fermata = {20}, set(), set(), str(err)
    check(f"{n + 6}. vantaggio piantato a 40 barre: nessuna strategia del passo 1 o sopravvissuta ha un canale diverso da "
          "20; nell'altopiano solo i vicini 17 e 23", canali == {20} and vicini_c <= {17, 20, 23}
          and scelte <= {20, None}, f"canali {sorted(canali)}, vicini {sorted(vicini_c)}, scelte {scelte} {fermata}")

    # il vantaggio piantato a 16 barre (docs/82 §16.4): la strategia del trigger piantato arriva oltre la selezione, durata 16
    W = os.path.join(radice, "W16")
    sintetici.scrivi_storico(W, SPOT, "M15", sintetici.mercato_piantato(BARRE, seme=5, minuti=15, inizio="2024-01-01",
                                                                       prezzo=2_000.0, canale_barre=20,
                                                                       durata_barre=16))
    cfg_w = config_standard([SPOT], "M15", seme=0, processi=1, orizzonte=16)
    cfg_w["confini"] = dict(CONFINI)
    cfg_w["blocchi"] = {k: v for k, v in cfg_w["blocchi"].items() if k in ("E47", "DONCHIAN", "RSI_RIENTRO",
                                                                            "F3_VOLUME_ABOVE_AVG", "X0")}
    cfg_w["qualita_1"]["trade_min"] = 30
    cfg_w["qualita_2"]["trade_min"] = 10
    cfg_w["budget"].update({"teorie_turno_2": 2, "teorie_passo_2": 3, "totale": 100_000})
    cfg_w["portafoglio"] = {"long": ["E47", "DONCHIAN", "RSI_RIENTRO"], "short": []}
    ew = lancia(cfg_w, W, verbose=False, data=DATA)
    passano = ew.selezione.tabella[ew.selezione.tabella["esito"] != "scartata"]
    donchian = [json.loads(v) for t, v in zip(passano["teoria"], passano["valori"]) if t.startswith("L|DONCHIAN|")]
    cl_w = ew.classifica
    check(f"{n + 7}. vantaggio piantato a 16 barre: DONCHIAN long sopra zero nella classifica a 16 barre e la sua "
          "strategia arriva oltre la selezione con la durata 16, stop 90 e target spento",
          int(cl_w[(cl_w["lato"] == "long") & (cl_w["blocco"] == "DONCHIAN")]["posto"].iloc[0]) > 0
          and any(d["X0"] == {"durata_barre": 16, "perc_stop": 90, "target": None} and d["DONCHIAN"] == {"canale_barre": 20}
                  for d in donchian),
          f"classifica {cl_w[cl_w['posto'] > 0][['lato', 'blocco', 'posto']].values.tolist()}; oltre la selezione "
          f"{list(passano['teoria'])} {[d['X0'] for d in donchian]}")
    return n + 8


# ------------------------------------------------------------------ docs/105: i posti divisi fra long e short
def _posti_divisi(check, radice, n) -> int:
    """La funzione da sola, poi una ricerca con un lato solo identica al bit alla regola di prima."""
    print("\nI posti del turno 2 e dell'altopiano divisi fra long e short (docs/105)")

    def righe(long, short, t_long=1.0, t_short=2.0):
        out = [{"teoria": f"L|T{k:03d}|-|X0", "t": t_long + k / 1000} for k in range(long)]
        out += [{"teoria": f"S|T{k:03d}|-|X0", "t": t_short + k / 1000} for k in range(short)]
        return sorted(out, key=lambda r: (-r["t"], r["teoria"]))

    def lati(scelte):
        return tuple(sum(1 for r in scelte if r["teoria"][0] == x) for x in "LS")

    casi = {(200, 200, 150): (75, 75), (25, 300, 150): (25, 125), (300, 25, 150): (125, 25), (40, 60, 150): (40, 60),
            (200, 200, 151): (75, 76), (0, 0, 150): (0, 0), (5, 5, 1): (0, 1)}
    visti = {k: ric.posti_per_lato(righe(k[0], k[1]), k[2]) for k in casi}
    check(f"{n}. posti_per_lato: 200 e 200 → 75 e 75; 25 e 300 → 25 e 125; meno di 150 in tutto → tutte; con posti "
          "dispari quello in più va alla migliore rimasta; le scelte sono le migliori, nello stesso ordine",
          all(lati(v) == casi[k] and v == _posti_a_mano(righe(k[0], k[1]), k[2]) for k, v in visti.items()),
          str({k: lati(v) for k, v in visti.items()}))
    check(f"{n + 1}. un lato solo: i primi 150, come prima",
          all(ric.posti_per_lato(r, 150) == r[:150] and len(r[:150]) == 150 for r in (righe(300, 0), righe(0, 300))))
    pari = sorted(({"teoria": f"{x}|T{k}|-|X0", "t": 1.0} for x in "LS" for k in range(5)),
                  key=lambda r: (-r["t"], r["teoria"]))
    check(f"{n + 2}. a parità di t vince l'id più piccolo, nei posti del lato e in quelli liberi",
          [r["teoria"][:4] for r in ric.posti_per_lato(pari, 5)] == ["L|T0", "L|T1", "L|T2", "S|T0", "S|T1"])

    nuova, giusti, imbuti = ric.posti_per_lato, [], []
    for lato, altro in (("long", "short"), ("short", "long")):
        esiti = []
        for regola, nome in ((nuova, "oggi"), (lambda r, posti: r[:posti], "prima")):
            c = os.path.join(radice, f"posti_{lato}_{nome}")
            _dati(c)
            cfg = _config()
            cfg["portafoglio"][altro] = []
            ric.posti_per_lato = regola
            try:
                esiti.append(lancia(cfg, c, verbose=False, data=DATA))
            finally:
                ric.posti_per_lato = nuova
        giusti.append(_file_ricerca(esiti[0]) == _file_ricerca(esiti[1]) and esiti[0].finita
                      and esiti[0].imbuto["passo_2"] == 4)
        imbuti.append(esiti[0].imbuto["passo_2"])
    check(f"{n + 3}. una ricerca con un lato solo (long, poi short): ogni file identico al bit alla regola di prima "
          "(i primi, senza divisione)", all(giusti), f"all'altopiano {imbuti}")
    return n + 4


if __name__ == "__main__":
    sys.exit(esegui())
