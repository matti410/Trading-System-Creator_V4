"""
Suite di collaudo della ricerca della fabbrica (docs/82 P4, P5, P7, lavoro L3b; C2, docs/82 §11.7; §16.4): passo 1 in
due turni, altopiano, ripresa. Dal 29/11 (docs/82 §16) le uscite stanno sul valore standard e lo zoom non c'è più.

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
import os
import sys
import tempfile
import time
import warnings

import numpy as np
import pandas as pd

from engine.fabbrica import registro, sintetici
from engine.fabbrica.blocchi import blocchi_da_config, trigger_generati
from engine.fabbrica.config import budget_massimo, cartella_asset, config_standard, impronta_config
from engine.fabbrica.dati import Confini, carica_pezzi
from engine.fabbrica.generatore import Teoria, stato_registro
from engine.fabbrica.ottimizzatore import Intero, Spazio
from engine.fabbrica.ricerca import NESSUN_TRIGGER, _Lavoro, _ProveTeoria, cerca, giudica_altopiano, lancia, prepara, vicini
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


# docs/82 §12 (15/11): nella config standard i quattro blocchi con parametri stanno sul valore standard. I collaudi di L3b
# (genetico del passo 1 sui parametri) restano su una config scritta a mano con le griglie in ore di P-L2, che il codice
# accetta ancora; i collaudi della config standard sono nella sezione «§12 e §16».
GRIGLIE_ORE = {
    "RSI_RIENTRO": {"periodo_ore": [2, 4, 6, 9, 12], "soglia": [15, 20, 25, 30, 35]},
    "DONCHIAN": {"canale_ore": [4, 8, 12, 24, 48, 96]},
    "ADX": {"periodo_ore": [4, 6, 9], "soglia": [15, 20, 25, 30]},
    "ATR_RELATIVO": {"breve_ore": [2, 4], "lungo_ore": [24, 48, 96], "soglia": [0.8, 1.0, 1.2, 1.5]},
}


def _a_mano(cfg):
    """I quattro blocchi con le griglie in ore di P-L2, come una config scritta a mano."""
    cfg["blocchi"] = {k: (json.loads(json.dumps(GRIGLIE_ORE[k])) if k in GRIGLIE_ORE else v)
                      for k, v in cfg["blocchi"].items()}
    return cfg


def _config(processi=1, seme=0, standard=False):
    cfg = config_standard([PERP], "M15", seme=seme, processi=processi)
    cfg["confini"] = dict(CONFINI)
    cfg["blocchi"] = {k: v for k, v in cfg["blocchi"].items() if k in BLOCCHI_PICCOLI}
    cfg["qualita_1"]["trade_min"] = 30
    cfg["budget"].update({"teorie_turno_2": 3, "teorie_passo_2": 4})
    return cfg if standard else _a_mano(cfg)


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


def esegui() -> int:
    ESITI = []
    t0 = time.perf_counter()

    def check(nome, condizione, dettaglio=""):
        ESITI.append(bool(condizione))
        print(f"[{'OK ' if condizione else 'KO '}] {nome}" + (f"  ({dettaglio})" if dettaglio else ""), flush=True)

    # ------------------------------------------------------------------ il genetico con le prove contate
    print("Il genetico con le prove contate (resta per le config scritte a mano)")
    contate, chiamate = [0], [0]

    def f_meta(punto):
        chiamate[0] += 1
        if punto["a"] % 2:                       # metà dei punti è «degenere»: non consuma il budget
            return math.nan, False
        contate[0] += 1
        return -abs(punto["a"] - 20) - abs(punto["b"] - 3), True

    spazio_ab = Spazio([Intero("a", 0, 40), Intero("b", 0, 9)])
    cerca(f_meta, spazio_ab, 30, 7, None)
    primi = (contate[0], chiamate[0])
    contate[0] = chiamate[0] = 0
    cerca(f_meta, spazio_ab, 30, 7, None)
    check("1. cerca: 30 prove contate esatte, i punti scartati non consumano il budget; stesso seme, stesse chiamate",
          primi[0] == 30 and primi[1] > 30 and (contate[0], chiamate[0]) == primi, f"contate {primi[0]}, chiamate {primi[1]}")
    contate[0] = chiamate[0] = 0
    cerca(f_meta, Spazio([Intero("a", 0, 5), Intero("b", 0, 2)]), 30, 7, None)
    check("2. cerca: se lo spazio finisce prima, si ferma (9 punti buoni su 18)", contate[0] == 9 and chiamate[0] == 18)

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
    check("3. la tabella dei vicini della durata (P5) rifatta: M15, H1, H4, D1, spostamento minimo di 1 barra", not sbagliati,
          str(sbagliati))
    check("4. i vicini della durata standard (docs/82 §16.2): 4 → 3 e 5, 16 → 14 e 18, 32 → 27 e 37, uguali su ogni "
          "timeframe (sono barre)", all(durata(tf, 4) == [3, 5] and durata(tf, 16) == [14, 18] and durata(tf, 32) == [27, 37]
                                       for tf in ("M1", "M15", "H1", "H4", "D1")))
    b_std = {x.nome: x for x in blocchi_da_config(config_standard([PERP], "H4"))}
    s_std = Strategia.da_teoria(Teoria(1, "E5", (), "X3"), {"X3": {"durata_barre": 16, "perc_stop": 90, "target": None}})
    v_std = [(x[0], x[2]) for x in vicini(s_std, b_std)]
    check("5. l'uscita standard nell'altopiano (D2 = A): durata 16 → 14 e 18, stop 90 → 80 e 95, nessun vicino del target: "
          "4 vicini", v_std == [("X3.durata_barre", 14), ("X3.durata_barre", 18), ("X3.perc_stop", 80), ("X3.perc_stop", 95)],
          str(v_std))
    check("6. periodo di RSI al minimo di 5 barre: resta solo il vicino sopra (H4 5 → 6; H1 6 → 5 e 7)",
          vicini_di("H4", "RSI_RIENTRO", {"periodo_barre": 5, "soglia": 25}, "RSI_RIENTRO.periodo_barre") == [6]
          and vicini_di("H1", "RSI_RIENTRO", {"periodo_barre": 6, "soglia": 25}, "RSI_RIENTRO.periodo_barre") == [5, 7])
    # docs/82 §12, D2 = B (15/11): le soglie dei quattro blocchi a ±15% al passo della soglia, a metà lontano dal
    # valore, spostamento di almeno un passo; il percentile dello stop resta al valore adiacente della griglia
    check("7. soglie dei quattro blocchi a ±15% (D2 = B: RSI 30 → 25 e 35, ADX 25 → 21 e 29, ATR 1,0 → 0,8 e 1,2; "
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
    check("8. il target non ha vicini; durata 16 e percentile 85 ne hanno due ciascuno (85 → 80 e 90)",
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
    check("9. picco stretto: il t crolla a ±15% sulle ore, non regge", not stretto["regge"], stretto["motivo"])
    check("10. picco largo: il t a ±15% resta alto, regge", largo["regge"] and largo["mediana"] > 9)
    check("11. un vicino con EV non positivo, un vicino non calcolabile, nessun vicino: non regge",
          not giudica_altopiano(10, [(9, 5), (9, -1)], SOGLIE_ALT)["regge"]
          and not giudica_altopiano(10, [(9, 5), (math.nan, 5)], SOGLIE_ALT)["regge"]
          and not giudica_altopiano(10, [], SOGLIE_ALT)["regge"]
          and giudica_altopiano(10, [(7, 1), (4, 1), (8, 1)], SOGLIE_ALT)["regge"]
          and not giudica_altopiano(10, [(9, 1), (3.9, 1), (9, 1)], SOGLIE_ALT)["regge"])

    with tempfile.TemporaryDirectory() as radice:
        F, R, P, S = (os.path.join(radice, x) for x in ("F", "R", "P", "S"))
        for c in (F, R, P, S):
            _dati(c)
        os.makedirs(os.path.join(F, "studio"))
        with open(os.path.join(F, "studio", "diario_pc.jsonl"), "w", encoding="utf-8") as f:
            f.write('{"prova": 1}\n')
        prima = _fotografia(F)

        # ------------------------------------------------------------------ una ricerca piccola
        print("\nUna ricerca piccola in due turni: la rosa dei trigger, turno 1, turno 2 dalle 3 T+F migliori, 4 all'altopiano")
        cfg = _config()
        e = lancia(cfg, F, verbose=False, data=DATA)
        n1 = e.imbuto["turno_1"]                    # i trigger nella rosa × (1 + 3 filtri) × 1 uscita, per lato
        entrati = {(r["lato"], r["blocco"]) for r in e.rosa if r["nella_rosa"]}
        r1, r2 = _jsonl(os.path.join(e.cartella, "passo_1.jsonl")), _jsonl(os.path.join(e.cartella, "passo_2.jsonl"))
        rt2 = _jsonl(os.path.join(e.cartella, "turno_2.jsonl"))
        csv_f = pd.read_csv(registro.FileProve(e.cartella).percorso, dtype=str, keep_default_na=False)
        check("14. finita: config, turno 1, turno 2, passo 2, prove e stato su disco",
              e.finita and all(os.path.exists(os.path.join(e.cartella, n)) for n in
                               ("config.json", "rosa.json", "passo_1.jsonl", "turno_2.jsonl", "passo_2.jsonl",
                                "stato.json"))
              and json.load(open(os.path.join(e.cartella, "stato.json"), encoding="utf-8"))["fase"] == "finita",
              f"imbuto {e.imbuto}, {e.prove} prove, {e.durata_s:.0f} s")
        somma = sum(len(r["prove"]) for r in r1 + rt2 + r2) + len(e.selezione.tabella) + len(e.rosa)
        check("15. conteggio esatto: righe del file = prove della rosa, dei due turni, del passo 2 e della selezione = "
              "conto dell'asset",
              len(csv_f) == somma == e.prove == registro.conto_prove(F, [PERP], "M15"), f"{len(csv_f)}, {somma}, {e.prove}")
        fasi = csv_f["fase"].value_counts().to_dict()
        check("16. ogni prova del turno 2 nel conto con la fase «passo_1_turno_2», quelle del turno 1 con «passo_1»; ogni "
              "strategia una riga sola per pezzo", fasi.get("passo_1_turno_2") == sum(len(r["prove"]) for r in rt2) > 0
              and fasi.get("passo_1") == sum(len(r["prove"]) for r in r1) and fasi.get("rosa") == len(e.rosa) > 0
              and all(p["fase"] == "passo_1_turno_2" for r in rt2 for p in r["prove"])
              and csv_f["id_strategia"][csv_f["pezzo"] == "ricerca"].is_unique
              and sorted(csv_f.loc[csv_f["pezzo"] == "selezione", "id_strategia"]) == sorted(e.sopravvissute["id_strategia"]),
              str(fasi))
        check("17. passo 1, nei due turni: al massimo 3 prove per teoria, esattamente min(3, punti ammessi)",
              all(len(r["prove"]) == min(3, r["punti_ammessi"]) for r in r1 + rt2))
        check("18. budget mai superato: altopiano ≤ 60, totale ≤ budget massimo meno selezione e cassaforte; il budget "
              "massimo con la formula senza zoom: (turno 1 + turno 2 al massimo) × 3 + teorie × 60 + 2 × teorie",
              all(r["prove_altopiano"] <= 60 for r in r2) and e.prove - len(e.rosa) <= e.budget_massimo - 2 * 4
              and e.budget_massimo == budget_massimo(n1, cfg, n1 * 3 // 4, 3) == (n1 + 3 * 2) * 3 + 4 * 60 + 2 * 4,
              f"{e.prove - len(e.rosa)} ≤ {e.budget_massimo - 8}")
        check("19. lo zoom non c'è più: nessuna prova con fase «zoom» (file della ricerca e conto), il passo 2 ha solo "
              "l'altopiano; le prove dell'altopiano sono quelle contate",
              not any(p["fase"].startswith("zoom") for r in r1 + rt2 + r2 for p in r["prove"])
              and not any(str(f).startswith("zoom") for f in csv_f["fase"]) and not any("giri" in r for r in r2)
              and all(sum(1 for p in r["prove"] if p["fase"] == "altopiano") == r["prove_altopiano"] for r in r2))
        tf = sorted((r for r in r1 if r["migliore"] and r["teoria"].split("|")[2] not in ("-",)),
                    key=lambda r: (-r["t"], r["teoria"]))
        attese_t2 = []
        for r in tf[:3]:
            lato, trig, f1, u = r["teoria"].split("|")
            for f2 in ("F3_VOLUME_ABOVE_AVG", "ADX", "ATR_RELATIVO"):
                if f2 != f1 and {f1, f2} != {"ADX", "ATR_RELATIVO"}:
                    filtri = [x for x in ("F3_VOLUME_ABOVE_AVG", "ADX", "ATR_RELATIVO") if x in (f1, f2)]
                    attese_t2.append(f"{lato}|{trig}|{'+'.join(filtri)}|{u}")
        attese_t2 = list(dict.fromkeys(attese_t2))
        check("20. turno 2: le 3 teorie T+F tenute con il t più alto (i due lati insieme), ognuna con tutti i secondi filtri "
              "compatibili, mai ADX con ATR relativo, i doppi tolti", [r["teoria"] for r in rt2] == attese_t2
              and len(tf) > 3, f"{[r['teoria'] for r in rt2]}")
        tenute = sorted((r for r in r1 + rt2 if r["migliore"]), key=lambda r: (-r["t"], r["teoria"]))
        check("21. all'altopiano le 4 teorie tenute dei due turni con il t più alto della migliore che passa la condizione 1",
              [r["teoria"] for r in r2] == [r["teoria"] for r in tenute[:4]]
              and all(next(p for p in r["prove"] if p["id"] == r["migliore"])["passa"] for r in tenute),
              f"{[r['teoria'] for r in r2]}")
        bene = True
        for r in r2:
            storia = next(x for x in r1 + rt2 if x["teoria"] == r["teoria"])["prove"]
            bene &= [g["candidata"] for g in r["altopiano"]] == [x["id"] for x in _in_ordine(storia, 3, True)][: len(r["altopiano"])]
        check("22. altopiano: le candidate sono le strategie del passo 1 che passano la condizione 1, dalla migliore, fino a "
              "3 (senza zoom, docs/82 §16)", bene)
        bene = all(r["scelta"] is None or (r["scelta"]["passa"] and qualita_1_passa(r["scelta"], cfg)) for r in r2)
        prima_cand = all(not r["altopiano"] or r["altopiano"][0]["candidata"] == _in_ordine(
            next(x for x in r1 + rt2 if x["teoria"] == r["teoria"])["prove"], 1, True)[0]["id"] for r in r2)
        check("23. altopiano: la prima candidata è la migliore del passo 1 che passa la condizione 1; la scelta passa "
              "la condizione 1", bene and prima_cand)
        t_sel = e.selezione.tabella
        check("24. imbuto e tabelle coerenti, con i due turni",
              e.imbuto == {"rosa_misurati": len({(r["lato"], r["blocco"]) for r in e.rosa}),
                           "rosa_entrano": len(entrati), "turno_1": 4 * len(entrati), "turno_1_tenute": sum(1 for r in r1 if r["migliore"]), "turno_2": len(rt2),
                           "turno_2_tenute": sum(1 for r in rt2 if r["migliore"]), "passo_2": 4,
                           "altopiano": int((e.passo_2["esito"] == "regge").sum()),
                           "selezione": int((t_sel["esito"] != "scartata").sum()),
                           "scelte": int((t_sel["esito"] == "scelta").sum())}
              and len(e.sopravvissute) == e.imbuto["altopiano"]
              and list(e.passo_1["turno"]) == [1] * n1 + [2] * len(rt2) and n1 >= 8, str(e.imbuto))
        eventi = registro.leggi_registro(cartella_asset(F, [PERP], "M15"))
        avvio = [x for x in eventi if x["tipo"] == "avvio_ricerca"]
        fine = [x for x in eventi if x["tipo"] == "fine_ricerca"]
        check("25. registro: avvio con impronta della config, teorie e perché, i trigger della rosa e i blocchi della "
              "ricerca, degeneri all'avvio, budget", len(avvio) == 1 and avvio[0]["impronta_config"] == impronta_config(cfg)
              and avvio[0]["teorie"]["teorie"] == n1 and avvio[0]["rosa_misurati"] == len(e.rosa)
              and {(r["lato"], r["blocco"]) for r in avvio[0]["rosa_entrano"]} == entrati
              and set(avvio[0]["tenuti"]) == {"long", "short"}
              and avvio[0]["degeneri_avvio"] == e.degeneri_avvio and avvio[0]["budget_massimo"] == e.budget_massimo,
              str(sorted(entrati)))
        check("26. registro: fine con imbuto, degeneri dell'altopiano, prove contate e soglia da leggere",
              len(fine) == 1 and fine[0]["imbuto"] == e.imbuto and fine[0]["prove"]["questa_ricerca"] == e.prove
              and fine[0]["prove"]["asset"] == e.prove and fine[0]["prove"]["soglia_da_leggere"] > 1.96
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
        check("27. fermata nel turno 1, poi dentro il turno 2, poi dentro l'altopiano, poi fino in fondo",
              not a.finita and len(a.passo_1) == n1 - 3 and not b.finita and len(b.passo_1) == n1 + 1
              and not b2.finita and len(b2.passo_2) == 2 and c.finita,
              f"{len(a.passo_1)}, {len(b.passo_1)}, {len(b2.passo_1)} e {len(b2.passo_2)}")
        check("28. ripresa = corsa unica, bit per bit: turno 1, turno 2, passo 2 e file delle prove (righe a metà comprese; "
              "le prove della rosa una volta sola)",
              _file(c) == _file(e))
        check("29. stesse tabelle e stesso conto delle prove", c.passo_1.equals(e.passo_1) and c.passo_2.equals(e.passo_2)
              and c.prove == e.prove and registro.conto_prove(R, [PERP], "M15") == e.prove and c.imbuto == e.imbuto)
        ev_r = registro.leggi_registro(cartella_asset(R, [PERP], "M15"))
        check("30. la ripresa non scrive un secondo avvio né una seconda fine",
              [x["tipo"] for x in ev_r] == ["avvio_ricerca", "fine_ricerca"])
        d = lancia(cfg, R, verbose=False, data=DATA)
        check("31. rilanciare una ricerca finita non aggiunge niente", _file(d) == _file(e)
              and len(registro.leggi_registro(cartella_asset(R, [PERP], "M15"))) == 2)

        # ------------------------------------------------------------------ processi
        print("\n1 processo o 3")
        falsa = os.path.join(cartella_asset(P, [PERP], "M15"), "20250101_falsa")
        registro.aggiungi_prove(falsa, [{"id_ricerca": "falsa", "pezzo": "ricerca", "fase": "passo_1", "teoria": "x",
                                         "id_strategia": f"s{i}", "trade": 1, "ev_atr": 1.0, "t": 1.0} for i in range(5)])
        cfg3 = _config(processi=3)
        tre = lancia(cfg3, P, verbose=False, data=DATA)
        f3, f1 = _file(tre), _file(e)
        stesse = all(f3[n] == f1[n] for n in ("passo_1.jsonl", "turno_2.jsonl", "passo_2.jsonl"))
        check("32. 3 processi = 1 processo: turno 1, turno 2, passo 2 e prove identici, stesso id (i processi non stanno "
              "nell'impronta)", stesse and tre.id_ricerca == e.id_ricerca and f3["prove"] == f1["prove"]
              and tre.passo_2.equals(e.passo_2))
        check("33. con il conto alterato (5 prove di un'altra ricerca) gli esiti non cambiano: cambia solo il numero",
              stesse and registro.conto_prove(P, [PERP], "M15") == tre.prove + 5)

        # ------------------------------------------------------------------ seme e due ricerche
        print("\nIl seme e due ricerche sullo stesso asset")
        istantanea = stato_registro()
        cfg1 = _config(seme=1)
        e1 = lancia(cfg1, F, verbose=False, data=DATA)
        q1 = {r["teoria"]: [p["id"] for p in r["prove"]] for r in r1}
        q2 = {r["teoria"]: [p["id"] for p in r["prove"]] for r in _jsonl(os.path.join(e1.cartella, "passo_1.jsonl"))}
        genetiche = [r["teoria"] for r in r1 if r["modo"] == "genetico"]
        check("34. seme diverso: il genetico prova altri punti; la griglia completa resta uguale",
              any(q1[t] != q2[t] for t in genetiche) and all(q1[r["teoria"]] == q2[r["teoria"]] for r in r1
                                                           if r["modo"] == "griglia completa"))
        check("35. due ricerche sullo stesso asset si sommano", registro.conto_prove(F, [PERP], "M15") == e.prove + e1.prove,
              f"{e.prove} + {e1.prove}")
        check("36. registro delle condizioni identico prima e dopo una ricerca", stato_registro() == istantanea)
        dopo = _fotografia(F)
        nuovi = {tuple(os.path.relpath(os.path.join(r, n), F).split(os.sep)[:2]) for r, _, ns in os.walk(F) for n in ns}
        check("37. separazione: la cartella dello studio e i dati restano identici al bit; si scrive solo in "
              "fabbrica/<SYMBOL>_<TIMEFRAME>/", dopo == prima and all(x[0] != "fabbrica" or x[1] == f"{PERP}_M15"
                                                                       for x in nuovi), str(sorted(set(dopo) ^ set(prima))))

        # ------------------------------------------------------------------ le combinazioni degeneri
        print("\nLe combinazioni degeneri")
        pezzi = carica_pezzi([PERP], "M15", Confini.da_config(CONFINI), S)
        prep = prepara(cfg, pezzi)
        # una griglia di RSI che arriva alla soglia 3: le soglie basse su un RSI lungo non scattano quasi mai
        cfg_deg = _config()
        cfg_deg["blocchi"]["RSI_RIENTRO"] = {"periodo_ore": [2, 12], "soglia": [3, 35]}
        lav = prepara(cfg_deg, pezzi).lavoro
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
        check("38. una combinazione nuova (fuori dalla griglia) degenere: si scarta, si annota, non conta",
              trovata is not None and math.isnan(t_deg) and not contata and not pt.nuove and len(pt.degeneri) == 1
              and next(iter(pt.degeneri.values()))["esito"] in ("RARA", "SEMPRE_FALSA"), str(trovata))
        t_ok, contata_ok = pt.valuta({"RSI_RIENTRO": {"periodo_barre": 25, "soglia": 26}, "X0": dict(uscita)}, "altopiano")
        check("39. una combinazione nuova buona passa da verifica_degenerazione e conta una prova",
              contata_ok and len(pt.nuove) == 1 and (rsi.nome, 1, (("periodo_barre", 25), ("soglia", 26)))
              in lav.controllo.controlli[PERP]._esiti)
        tolte = {(n, l): (c[1:] if n == "RSI_RIENTRO" and l == 1 else c) for (n, l), c in prep.rimaste.items()}
        cfg_40 = json.loads(json.dumps(cfg))
        cfg_40["budget"]["per_teoria_passo_1"] = 40          # una config scritta a mano con 40 prove per teoria
        lav_t = _Lavoro(cfg_40, prep.dfs, prep.costi, tolte, caches=prep.lavoro.caches, controllo=prep.lavoro.controllo)
        ris = lav_t.passo_1(teoria_rsi)
        via = prep.rimaste[("RSI_RIENTRO", 1)][0]
        check("40. passo 1 (genetico, config a mano con 40 prove per teoria): un punto tolto all'avvio come degenere non "
              "consuma una delle 40 prove", len(ris["prove"]) == 40 and ris["modo"] == "genetico" and ris["degeneri_proposti"] > 0
              and all(p["valori"]["RSI_RIENTRO"] != via for p in ris["prove"]), f"{ris['degeneri_proposti']} proposti")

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
        es = lancia(cfg_s, S2, verbose=False, data=DATA)
        res = es.resoconto["blocchi"]
        filtri_max = max(res[x]["filtro"]["tenuti"] for x in res)
        tf_s = sum(1 for t in es.passo_1.itertuples() if t.turno == 1 and "|-|" not in t.teoria)
        n_gen = len(trigger_generati())
        check("41. config standard con tutto il catalogo e i generati (45 + generati trigger e 30 filtri sul long, 44 + "
              "generati e 30 sullo short): la rosa, turno 1 = trigger nella rosa × (1 + filtri) × 3 per lato, budget "
              "massimo con la formula nuova, tetto rispettato, prove sotto il massimo", es.finita
              and res["long"]["trigger"]["blocchi"] == 45 + n_gen and res["short"]["trigger"]["blocchi"] == 44 + n_gen
              and es.imbuto["turno_1"] == sum(res[x]["trigger"]["tenuti"] * (1 + res[x]["filtro"]["tenuti"]) * 3
                                              for x in res)
              and es.budget_massimo == budget_massimo(es.imbuto["turno_1"], cfg_s, tf_s, filtri_max)
              and es.budget_massimo <= cfg_s["budget"]["totale"] and es.prove - len(es.rosa) <= es.budget_massimo
              and 0 < es.imbuto["turno_2"] <= 3 * (filtri_max - 1),
              f"imbuto {es.imbuto}, prove {es.prove} di {es.budget_massimo}, tetto {cfg_s['budget']['totale']}")

        n = _rosa_nella_ricerca(check, radice, 42)

        # ------------------------------------------------------------------ C2 su più timeframe (docs/82 §11.7)
        for symbol, tf, minuti, confini in CASI_TF:
            n = _caso_timeframe(check, radice, symbol, tf, minuti, confini, n)

        # ------------------------------------------------------------------ §12 e §16: i valori standard
        n = _valori_standard(check, radice, n)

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
# ammesso sul timeframe) e budget ridotti. Su ogni caso: esclusioni per timeframe con il motivo, famiglie e tenuti,
# turno 1 e turno 2, conto delle prove, ripresa dopo una fermata = corsa unica, 1 processo = 3, cassaforte sigillata.
CASI_TF = (
    (PERP, "M15", 15, {"inizio": "2024-01-01 00:00", "ricerca_ore": 3000, "selezione_ore": 1200, "cassaforte_ore": 600}),
    (PERP, "M5", 5, {"inizio": "2024-01-01 00:00", "ricerca_ore": 1500, "selezione_ore": 700, "cassaforte_ore": 300}),
    (PERP, "H1", 60, {"inizio": "2024-01-01 00:00", "ricerca_ore": 9000, "selezione_ore": 4000, "cassaforte_ore": 2000}),
    (SPOT, "M15", 15, {"inizio": "2024-01-01 00:00", "ricerca_ore": 3000, "selezione_ore": 1200, "cassaforte_ore": 600}),
)


def _cfg_tf(symbol, tf, confini, processi=1):
    """La config standard senza i trigger generati (la rosa con i generati ha i suoi collaudi: 42 e §13)."""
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
    from engine.fabbrica.blocchi import MOTIVI_ESCLUSIONE
    from engine.fabbrica.config import BLOCCHI_STANDARD, blocchi_esclusi
    from engine.fabbrica.generatore import teorie_turno_2
    from engine.fabbrica.schede import esclusi_dalla_config
    nome = f"{symbol} {tf}"
    print(f"\nC2 su {nome}: config standard intera, budget ridotti")
    cartelle = {k: os.path.join(radice, f"tf_{symbol}_{tf}_{k}") for k in ("A", "R", "P", "W")}
    for k, c in cartelle.items():
        _scrivi_tf(c, symbol, tf, minuti, confini, veleno=(k == "W"))
    cfg = _cfg_tf(symbol, tf, confini)
    e = lancia(cfg, cartelle["A"], verbose=False, data=DATA)

    esclusi = blocchi_esclusi(tf)
    fuori = {x["blocco"] for x in esclusi}
    righe = pd.DataFrame(e.rosa)
    check(f"{n}. {nome}: i blocchi esclusi sul timeframe ({len(esclusi)}) stanno fuori dalla config, ognuno con il suo "
          "motivo; la scheda li elenca uguali; nessuno di loro nella rosa",
          set(cfg["blocchi"]) == set(BLOCCHI_STANDARD) - fuori
          and all((x["blocco"], tf) in MOTIVI_ESCLUSIONE and x["motivo"] for x in esclusi)
          and esclusi_dalla_config(cfg) == esclusi and not (set(righe["blocco"]) & fuori),
          ", ".join(sorted(fuori)) or "nessuno")
    res = e.resoconto["blocchi"]
    lati = ["long"] if symbol == SPOT else ["long", "short"]
    dentro = righe[righe["nella_rosa"]]
    check(f"{n + 1}. {nome}: la rosa: i trigger nella ricerca sono quelli nella rosa ad almeno un orizzonte, i filtri "
          f"tutti quelli rimasti; lati {lati}; E19 solo long",
          sorted(set(righe["lato"])) == sorted(lati) and list(res) == lati
          and not len(righe[(righe["blocco"] == "E19") & (righe["lato"] == "short")])
          and all(res[x]["trigger"]["tenuti"] == dentro[dentro["lato"] == x]["blocco"].nunique() for x in lati)
          and all(res[x]["filtro"]["tenuti"] == res[x]["filtro"]["blocchi"] - sum(
              1 for u in e.resoconto["blocchi_usciti"] if u["lato"] == x and u["blocco"] in
              {b.nome for b in blocchi_da_config(cfg) if b.tipo == "filtro"}) for x in lati),
          "; ".join(f"{x}: {res[x]['trigger']['blocchi']} trigger → {res[x]['trigger']['tenuti']}, "
                    f"{res[x]['filtro']['blocchi']} filtri → {res[x]['filtro']['tenuti']}" for x in lati))
    p1 = e.passo_1
    t1 = p1[p1["turno"] == 1]
    tf_tenute = t1[t1["tenuta"] & ~t1["teoria"].str.contains(r"\|-\|") & ~t1["teoria"].str.contains(r"\+")]
    scelte = [Teoria(1 if t.startswith("L") else -1, t.split("|")[1], (t.split("|")[2],), t.split("|")[3])
              for t in tf_tenute.sort_values(["t", "teoria"], ascending=[False, True])["teoria"][:3]]
    attese = [t.id for t in teorie_turno_2(scelte, cfg, blocchi_da_config(cfg), _tenuti_da_registro(e))]
    t2 = list(p1[p1["turno"] == 2]["teoria"])
    check(f"{n + 2}. {nome}: turno 1 = trigger nella rosa × (1 + filtri) × 3 uscite; turno 2 = le 3 T+F migliori con "
          "tutti i secondi filtri compatibili, mai ADX con ATR relativo; tutte dei lati della ricerca",
          e.imbuto["turno_1"] == len(t1) == sum(res[x]["trigger"]["tenuti"] * (1 + res[x]["filtro"]["tenuti"]) * 3
                                                for x in lati)
          and t2 == attese and len(t2) > 0 and not any("ADX" in t and "ATR_RELATIVO" in t for t in t2)
          and all(t[0] in "".join(x[0].upper() for x in lati) for t in p1["teoria"]),
          f"turno 1 {len(t1)} teorie, turno 2 {len(t2)}")
    csv_f = pd.read_csv(registro.FileProve(e.cartella).percorso, dtype=str, keep_default_na=False)
    fasi = csv_f["fase"].value_counts().to_dict()
    check(f"{n + 3}. {nome}: conto delle prove esatto (turno 1, turno 2 con la sua fase, altopiano, selezione) = "
          "conto dell'asset; sotto il budget massimo, che sta sotto il tetto",
          e.finita and len(csv_f) == e.prove == registro.conto_prove(cartelle["A"], [symbol], tf)
          and fasi.get("passo_1") == int(t1["prove"].sum()) and fasi.get("rosa") == len(e.rosa)
          and fasi.get("passo_1_turno_2", 0) == int(p1[p1["turno"] == 2]["prove"].sum())
          and e.prove - len(e.rosa) <= e.budget_massimo <= cfg["budget"]["totale"], f"{e.prove} prove, {fasi}")
    a = lancia(cfg, cartelle["R"], ferma_dopo=e.imbuto["turno_1"] + max(1, e.imbuto["turno_2"] // 2), verbose=False,
               data=DATA)
    b = lancia(cfg, cartelle["R"], verbose=False, data=DATA)
    tre = lancia(_cfg_tf(symbol, tf, confini, processi=3), cartelle["P"], verbose=False, data=DATA)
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
          and _file_ricerca(w) == _file_ricerca(e) and w.rosa == e.rosa)
    return n + 6

def _tenuti_da_registro(e) -> dict:
    """I blocchi della ricerca, per lato, dall'avvio scritto nel registro."""
    for x in registro.leggi_registro(os.path.dirname(e.cartella)):
        if x.get("tipo") == "avvio_ricerca" and x["id_ricerca"] == e.id_ricerca:
            return {(1 if lato == "long" else -1): nomi for lato, nomi in x["tenuti"].items()}
    raise AssertionError("avvio non trovato")


# ------------------------------------------------------------------ §13: la rosa dei trigger nella ricerca
def _rosa_nella_ricerca(check, radice, n) -> int:
    """docs/82 §13.6: un vantaggio piantato in un generato; un lato senza trigger; nessun trigger; processi; ripresa."""
    print("\n§13 · La rosa dei trigger nella ricerca: un vantaggio piantato in un trigger generato")
    G = "G0045_P50_SU"
    cartelle = {k: os.path.join(radice, f"rosa_{k}") for k in ("A", "R", "P", "U", "N")}
    df = sintetici.mercato_con_generato(G, n=BARRE, seme=1)
    for c in cartelle.values():
        sintetici.scrivi_storico(c, PERP, "M15", df)
        sintetici.scrivi_funding(c, PERP, df, seme=1)

    def cfg_g(blocchi, processi=1):
        cfg = config_standard([PERP], "M15", seme=0, processi=processi)
        cfg["confini"] = dict(CONFINI)
        cfg["blocchi"] = {k: {} for k in blocchi}
        cfg["qualita_1"]["trade_min"] = 30
        cfg["budget"].update({"teorie_turno_2": 2, "teorie_passo_2": 2})
        cfg["altopiano"]["prove_max"] = 4
        return cfg

    cfg = cfg_g(("E47", "RSI_RIENTRO", G, "F3_VOLUME_ABOVE_AVG", "X0"))
    e = lancia(cfg, cartelle["A"], verbose=False, data=DATA)
    csv_f = pd.read_csv(registro.FileProve(e.cartella).percorso, dtype=str, keep_default_na=False)
    rosa_csv = csv_f[csv_f["fase"] == "rosa"]
    check(f"{n}. il vantaggio piantato nel generato arriva nella rosa (long) e nelle teorie del turno 1",
          e.finita and any(r["blocco"] == G and r["lato"] == "long" and r["nella_rosa"] for r in e.rosa)
          and any(t.startswith(f"L|{G}|") for t in e.passo_1["teoria"]), str(e.imbuto))
    check(f"{n + 1}. conto: una riga per trigger misurato e orizzonte (fase «rosa», «ROSA_H16_<blocco>_<lato>»), "
          "nel conto dell'asset; il budget della ricerca non le comprende e non si supera",
          len(rosa_csv) == len(e.rosa) > 0 and set(rosa_csv["teoria"]) == {"rosa"}
          and f"ROSA_H16_{G}_long" in set(rosa_csv["id_strategia"])
          and set(rosa_csv["trade"]) == {str(r["eventi"]) for r in e.rosa}
          and len(csv_f) == e.prove == registro.conto_prove(cartelle["A"], [PERP], "M15")
          and e.prove - len(e.rosa) <= e.budget_massimo, f"{len(rosa_csv)} righe della rosa")
    a = lancia(cfg, cartelle["R"], ferma_dopo=2, verbose=False, data=DATA)
    b = lancia(cfg, cartelle["R"], verbose=False, data=DATA)
    tre = lancia(cfg_g(("E47", "RSI_RIENTRO", G, "F3_VOLUME_ABOVE_AVG", "X0"), processi=3), cartelle["P"],
                 verbose=False, data=DATA)
    check(f"{n + 2}. fermata e ripresa = corsa unica, bit per bit (le prove della rosa una volta sola); 3 processi = 1",
          not a.finita and b.finita and _file_ricerca(b) == _file_ricerca(e) and tre.rosa == e.rosa
          and {k: v for k, v in _file_ricerca(tre).items() if k != "config.json"}
          == {k: v for k, v in _file_ricerca(e).items() if k != "config.json"})
    u = lancia(cfg_g((G, "F3_VOLUME_ABOVE_AVG", "X0")), cartelle["U"], verbose=False, data=DATA)
    check(f"{n + 3}. un lato senza trigger nella rosa esce (lo short del generato è il suo opposto): la ricerca prosegue "
          "con l'altro, solo teorie long", u.finita and not any(r["lato"] == "short" and r["nella_rosa"] for r in u.rosa)
          and len(u.passo_1) and all(t.startswith("L|") for t in u.passo_1["teoria"]), str(u.imbuto))
    nessuno = cfg_g(("E47", G, "X0"))
    nessuno["rosa"]["min_eventi"] = 10 ** 6       # nessun trigger arriva a un milione di eventi: la rosa resta vuota
    try:
        lancia(nessuno, cartelle["N"], verbose=False, data=DATA)
        fermata = ""
    except ValueError as err:
        fermata = str(err)
    check(f"{n + 4}. nessun trigger nella rosa, né long né short: la ricerca si ferma con il messaggio",
          fermata == NESSUN_TRIGGER, fermata)
    return n + 5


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

    # passo 1: punti per teoria su ogni timeframe, senza dati: tanti quanti gli orizzonti della rosa del trigger
    teorie = (Teoria(1, "RSI_RIENTRO", ("ADX",), "X0"), Teoria(-1, "DONCHIAN", ("ATR_RELATIVO", "F3_VOLUME_ABOVE_AVG"), "X3"),
              Teoria(1, "E5", (), "X1"))
    casi = ({(t.trigger, t.lato): o for t in teorie} for o in ((16,), (4, 32), (4, 16, 32)))
    sbagliati = {}
    for orizzonti in casi:
        for tf in ("M1", "M5", "M15", "M30", "H1", "H4", "D1"):
            bl = blocchi_da_config(config_standard([PERP], tf))
            for t in teorie:
                o = orizzonti[(t.trigger, t.lato)]
                st = spazio_teoria(t, bl, {}, orizzonti)
                ammessi = st.punti_ammessi()
                if (st.spazio.totale != len(o) or len(ammessi) != len(o) or st.quanti_ammessi() != len(o)
                        or not all(fermi(st.valori(p)) and uscita_std(st.valori(p), o) for p in ammessi)
                        or sorted(st.valori(p)[t.uscita]["durata_barre"] for p in ammessi) != list(o)):
                    sbagliati[(tf, t.id, o)] = st.spazio.totale
    try:
        spazio_teoria(teorie[2], blocchi_da_config(config_standard([PERP], "M15")), {}, {("E5", -1): (16,)})
        senza = False
    except ValueError:
        senza = True
    check(f"{n}. passo 1 con la config standard, da M1 a D1: ogni teoria ha da 1 a 3 punti, uno per orizzonte a cui il "
          "suo trigger è nella rosa (durata = quell'orizzonte, stop 90, target spento); i quattro blocchi sempre sul "
          "valore standard; un trigger senza orizzonte si ferma", not sbagliati and senza, str(sbagliati))

    # una ricerca piccola con la config standard
    Z, Z1 = os.path.join(radice, "Z"), os.path.join(radice, "Z1")
    for c in (Z, Z1):
        _dati(c)
    cfg = _config(standard=True)
    e = lancia(cfg, Z, verbose=False, data=DATA)
    r1, rt2 = _jsonl(os.path.join(e.cartella, "passo_1.jsonl")), _jsonl(os.path.join(e.cartella, "turno_2.jsonl"))
    r2 = _jsonl(os.path.join(e.cartella, "passo_2.jsonl"))
    e1 = lancia(_config(seme=1, standard=True), Z1, verbose=False, data=DATA)
    q = {r["teoria"]: [(p["id"], p["t"]) for p in r["prove"]] for r in r1 + rt2}
    q1 = {r["teoria"]: [(p["id"], p["t"]) for p in r["prove"]]
          for r in _jsonl(os.path.join(e1.cartella, "passo_1.jsonl")) + _jsonl(os.path.join(e1.cartella, "turno_2.jsonl"))}
    oriz = {}
    for x in e.rosa:
        if x["nella_rosa"]:
            oriz.setdefault((x["blocco"], x["lato"]), set()).add(x["orizzonte"])
    bene = True
    for r in r1 + rt2:
        lato, trig = ("long" if r["teoria"][0] == "L" else "short"), r["teoria"].split("|")[1]
        o = oriz[(trig, lato)]
        bene &= (r["modo"] == "griglia completa" and r["punti_ammessi"] == len(o) == len(r["prove"])
                 and {p["valori"]["X0"]["durata_barre"] for p in r["prove"]} == o
                 and all(uscita_std(p["valori"], o) and fermi(p["valori"]) for p in r["prove"]))
    check(f"{n + 1}. passo 1, nei due turni: mai il genetico; prove per teoria = punti = gli orizzonti della rosa del "
          "trigger (1–3), ognuno una durata, stop 90 e target spento; il seme non cambia il passo 1",
          e.finita and r1 and rt2 and bene and q == q1, f"{len(r1)} teorie al turno 1, {len(rt2)} al turno 2, orizzonti {oriz}")
    fasi = {p["fase"] for r in r1 + rt2 + r2 for p in r["prove"]}
    check(f"{n + 2}. nessuna prova con fase «zoom»: solo turno 1, turno 2 e altopiano; l'imbuto senza la riga dello zoom",
          fasi <= {"passo_1", "passo_1_turno_2", "altopiano"} and "zoom" not in json.dumps(e.imbuto)
          and list(e.imbuto) == ["rosa_misurati", "rosa_entrano", "turno_1", "turno_1_tenute", "turno_2", "turno_2_tenute",
                                 "passo_2", "altopiano", "selezione", "scelte"], str(sorted(fasi)))
    attesi_v = {"RSI_RIENTRO.periodo_barre": {12, 16}, "RSI_RIENTRO.soglia": {25, 35}, "DONCHIAN.canale_barre": {17, 23},
                "ADX.periodo_barre": {12, 16}, "ADX.soglia": {21, 29}, "ATR_RELATIVO.breve_barre": {12, 16},
                "ATR_RELATIVO.lungo_barre": {85, 115}, "ATR_RELATIVO.soglia": {0.8, 1.2}}
    durate_v = {4: {3, 5}, 16: {14, 18}, 32: {27, 37}}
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
    bl_m15 = {b.nome: b for b in blocchi_da_config(config_standard([PERP], "M15"))}
    uscita = {"durata_barre": 16, "perc_stop": 90, "target": None}
    diretti = {}
    for t in (Teoria(1, "RSI_RIENTRO", ("ATR_RELATIVO",), "X0"), Teoria(1, "DONCHIAN", ("ADX",), "X0")):
        s = Strategia.da_teoria(t, {**{b: dict(std[b]) for b in (t.trigger, *t.filtri)}, "X0": dict(uscita)})
        for chiave, _, valore, _ in vicini(s, bl_m15, 0.15, 1):
            diretti.setdefault(chiave, set()).add(valore)
    check(f"{n + 3}. altopiano: i vicini fatti a mano (RSI 14 → 12 e 16, soglia 30 → 25 e 35; Donchian 20 → 17 e 23; ADX "
          "14 → 12 e 16, 25 → 21 e 29; ATR 14 → 12 e 16, 100 → 85 e 115, 1,0 → 0,8 e 1,2; uscite: 4 → 3 e 5, 16 → 14 e "
          "18, 32 → 27 e 37, stop 90 → 80 e 95), uno alla volta, nessun vicino del target; nella ricerca al massimo 14 "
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
    check(f"{n + 4}. budget_massimo = (turno 1 + turno 2 al massimo) × 3 + teorie × 60 + 2 × teorie; il budget non si "
          "supera; una riga per prova", len(csv_z) == e.prove == registro.conto_prove(Z, [PERP], "M15")
          and e.prove - len(e.rosa) <= e.budget_massimo
          and e.budget_massimo == budget_massimo(e.imbuto["turno_1"], cfg, tf_z, f_max)
          == (e.imbuto["turno_1"] + t2_max) * 3 + al_2 * 60 + 2 * al_2
          and cfg["budget"]["per_teoria_passo_1"] == 3 and set(cfg["budget"]) == {"totale", "per_teoria_passo_1",
                                                                                  "teorie_turno_2", "teorie_passo_2"},
          f"{e.prove} prove, massimo {e.budget_massimo}")
    # una config della versione 6 si ferma con il messaggio
    v6 = json.loads(json.dumps(cfg))
    v6["versione"] = 6
    v6["budget"].update({"giri_zoom": 3, "prove_per_giro": 90})
    try:
        controlla_config(v6)
        msg = ""
    except ValueError as err:
        msg = str(err)
    check(f"{n + 5}. una config della versione 6 (con lo zoom) si ferma con il messaggio: questa fabbrica legge solo la "
          f"versione {VERSIONE}, rilancia la cella 2", VERSIONE == 7 and "versione 6" in msg and "solo la versione 7" in msg
          and "rilancia la cella 2" in msg, msg)

    # il vantaggio piantato a 40 barre: con la config standard il canale resta 20
    Q = os.path.join(radice, "Q")
    sintetici.scrivi_storico(Q, SPOT, "M15", sintetici.mercato_piantato(BARRE, seme=5, minuti=15, inizio="2024-01-01",
                                                                       prezzo=2_000.0, canale_barre=40))
    cfg_q = config_standard([SPOT], "M15", seme=0, processi=1)
    cfg_q["confini"] = dict(CONFINI)
    cfg_q["blocchi"] = {k: v for k, v in cfg_q["blocchi"].items() if k in ("E47", "DONCHIAN", "RSI_RIENTRO",
                                                                            "F3_VOLUME_ABOVE_AVG", "X0")}
    cfg_q["qualita_1"]["trade_min"] = 30
    cfg_q["budget"].update({"teorie_turno_2": 2, "teorie_passo_2": 2})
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
    except ValueError as err:          # nessun trigger nella rosa: nessun canale diverso da 20, per forza
        canali, vicini_c, scelte, fermata = {20}, set(), set(), str(err)
    check(f"{n + 6}. vantaggio piantato a 40 barre: nessuna strategia del passo 1 o sopravvissuta ha un canale diverso da "
          "20; nell'altopiano solo i vicini 17 e 23", canali == {20} and vicini_c <= {17, 20, 23}
          and scelte <= {20, None}, f"canali {sorted(canali)}, vicini {sorted(vicini_c)}, scelte {scelte} {fermata}")

    # il vantaggio piantato a 16 barre (docs/82 §16.4): la strategia del trigger piantato arriva oltre la selezione, durata 16
    W = os.path.join(radice, "W16")
    sintetici.scrivi_storico(W, SPOT, "M15", sintetici.mercato_piantato(BARRE, seme=5, minuti=15, inizio="2024-01-01",
                                                                       prezzo=2_000.0, canale_barre=20,
                                                                       durata_barre=16))
    cfg_w = config_standard([SPOT], "M15", seme=0, processi=1)
    cfg_w["confini"] = dict(CONFINI)
    cfg_w["blocchi"] = {k: v for k, v in cfg_w["blocchi"].items() if k in ("E47", "DONCHIAN", "RSI_RIENTRO",
                                                                            "F3_VOLUME_ABOVE_AVG", "X0")}
    cfg_w["qualita_1"]["trade_min"] = 30
    cfg_w["qualita_2"]["trade_min"] = 10
    cfg_w["budget"].update({"teorie_turno_2": 2, "teorie_passo_2": 3})
    ew = lancia(cfg_w, W, verbose=False, data=DATA)
    passano = ew.selezione.tabella[ew.selezione.tabella["esito"] != "scartata"]
    donchian = [json.loads(v) for t, v in zip(passano["teoria"], passano["valori"]) if t.startswith("L|DONCHIAN|")]
    check(f"{n + 7}. vantaggio piantato a 16 barre: DONCHIAN long entra nella rosa a 16 barre e la sua strategia arriva "
          "oltre la selezione con la durata 16, stop 90 e target spento",
          any(r["blocco"] == "DONCHIAN" and r["lato"] == "long" and r["orizzonte"] == 16 and r["nella_rosa"] for r in ew.rosa)
          and any(d["X0"] == {"durata_barre": 16, "perc_stop": 90, "target": None} and d["DONCHIAN"] == {"canale_barre": 20}
                  for d in donchian),
          f"rosa {[(r['orizzonte'], r['lato'], r['blocco']) for r in ew.rosa if r['nella_rosa']]}; oltre la selezione "
          f"{list(passano['teoria'])} {[d['X0'] for d in donchian]}")
    return n + 8


if __name__ == "__main__":
    sys.exit(esegui())
