"""
Suite di validazione della VETRINA (engine/vetrina.py, 6/10/2026).

Cosa verifica
-------------
La vetrina e' solo una facciata: non deve cambiare nessun numero. Qui si
esegue il percorso delle sette schermate su EURUSD e si confronta ogni
risultato con quello che danno le funzioni dell'engine chiamate
direttamente, come nel notebook di lavoro, con le stesse scelte.
Poi i casi particolari: un lato solo, schermate saltate, nomi sbagliati,
costi senza MetaTrader, lettura delle condizioni dal registro.

Come si lancia (da terminale, dalla cartella del progetto):

    python test_vetrina.py

Su Colab, in una cella:   !python test_vetrina.py

Serve il file dati/EURUSD_M15.csv (non e' su GitHub: si scarica con scarica_dati.py).
Dura uno-due minuti. Alla fine stampa «RISULTATO: N/N test superati».
"""
from __future__ import annotations

import contextlib
import io
import os
import sys
import warnings

import matplotlib
matplotlib.use("Agg")
import numpy as np
import pandas as pd

warnings.simplefilter("ignore")

import engine.registry as reg
import engine.vetrina as v
from engine.due_meta import due_meta
from engine.exit_search_bt import run_exit_search_bt
from engine.filter_search_bt import BASELINE, run_filter_search_bt
from engine.event_study import run_event_study
from engine.montecarlo import montecarlo_completo, pips_per_dataset

LONG = ["E11_INVERTED_HAMMER", "E1_RSI_CROSS_OVERSOLD"]
SHORT = ["E9_SHORT_CLOSING_PATTERN_ONLY_II", "E4_SHORT_EMA_CROSS_DOWN"]
H, BL, BS, SL, TP = 25, 10, 18, 90.0, 0.0


def muto(f, *a, **k):
    """Esegue una schermata senza stamparne l'output."""
    with contextlib.redirect_stdout(io.StringIO()):
        return f(*a, **k)


def uguali(a: pd.DataFrame, b: pd.DataFrame, chiave: str) -> bool:
    a = a.sort_values(chiave).reset_index(drop=True)
    b = b.sort_values(chiave).reset_index(drop=True)
    return a.equals(b)


def esegui() -> int:
    ESITI = []

    def check(nome, condizione, dettaglio=""):
        ESITI.append(bool(condizione))
        stato = "OK     " if condizione else "FALLITO"
        print(f"  [{stato}] {nome}" + (f"  — {dettaglio}" if dettaglio else ""))

    def errore(f, tipo=Exception):
        try:
            muto(f)
        except tipo:
            return True
        return False

    print("\nA · I costi senza MetaTrader")
    check("1. punto dedotto dai prezzi: 5 decimali -> 0.00001",
          v._punto_da_prezzi(pd.Series([1.10123, 1.10456, 1.09871])) == 1e-5)
    check("2. punto dedotto dai prezzi: 2 decimali -> 0.01",
          v._punto_da_prezzi(pd.Series([51670.18, 60210.5, 43000.07])) == 0.01)
    idx = pd.date_range("2024-01-01", periods=3000, freq="15min", tz="UTC")
    finto = pd.DataFrame({"Open": 50000.0, "High": 50010.0, "Low": 49990.0,
                          "Close": np.round(50000 + np.arange(3000) * 0.37, 2),
                          "spread": 800.0}, index=idx)
    sp = v.spread_in_pips("XXXUSD", finto)
    check("3. strumento fuori tabella: spread letto dai dati (800 punti x 0.01 = 8 pips)",
          abs(sp["normale"] - 8.0) < 1e-9 and "dati" in sp["fonte"], f"{sp['normale']:.2f} pips")
    check("4. strumento fuori tabella con colonna spread a zero -> errore chiaro",
          errore(lambda: v.spread_in_pips("XXXUSD", finto.assign(spread=0.0)), ValueError))
    sp = v.spread_in_pips("EURUSD", finto)
    check("5. EURUSD: valori di listino del conto Standard (0.8 e 1.5 pips)",
          (sp["normale"], sp["rollover"]) == (0.8, 1.5))

    tab = v._tabella_html(pd.DataFrame({"decile": [3, 4], "media": [1.5, 2.25]}))
    check("5b. tabella: colonna intera mostra «3», non «3,00»; la decimale resta «1,50»",
          "<td>3</td>" in tab and "<td>3,00</td>" not in tab and "<td>1,50</td>" in tab)

    print("\nB · Le sette schermate su EURUSD, contro l'engine chiamato direttamente")
    s = muto(v.prepara, "EURUSD", H)
    check("6. prepara: dati divisi 80/20, indice UTC, costi pronti",
          len(s.df_is) + len(s.df_oos) == len(s.df) and str(s.df.index.tz) == "UTC"
          and abs(len(s.df_is) / len(s.df) - 0.8) < 0.001
          and s.costi["commission"] == 0.0 and s.costi["spread_rollover_pips"] == 1.5,
          f"{len(s.df_is):,} + {len(s.df_oos):,} barre")
    # il prezzo di riferimento e' la mediana dello storico completo, prima che
    # gli indicatori tolgano le barre di avvio: come nel notebook di lavoro
    grezzo = pd.read_csv(os.path.join("dati", "EURUSD_M15.csv"), index_col="Date")
    with contextlib.redirect_stdout(io.StringIO()):
        from engine.broker_tz_diagnostic import to_utc_index
        grezzo = to_utc_index(grezzo, v.REGOLA_FUSO, on_dst_gap="drop")
    check("7. prepara: lo spread passato al backtest vale 0.8 pips",
          abs(s.costi["spread"] * float(grezzo["Close"].median()) / s.pip - 0.8) < 1e-9)

    ev = muto(v.esplora, s)
    with contextlib.redirect_stdout(io.StringIO()):
        ev_rif = run_event_study(s.df_is, entry_names=v._trigger_candidati(), horizon=H,
                                 min_trades=200, verbose=False)
    check("8. esplora: sintesi identica a run_event_study", ev.sintesi.equals(ev_rif.sintesi),
          f"{len(ev.sintesi)} trigger")
    cl = muto(v.classifiche, s)
    sint = ev.sintesi
    ok = True
    for nome, d in (("long", 1), ("short", -1)):
        t = cl[nome]
        rif = sint.set_index("candidato").loc[t["Trigger"]]
        ok &= bool((rif["direction"] == d).all())
        # nessun ribaltamento: la sintesi e' gia' «a favore del trade» per i due lati
        ok &= np.allclose(t["Movimento a favore (pips)"].to_numpy(), rif["picco_pips"].to_numpy())
        ok &= np.allclose(t["Solidità del segnale"].to_numpy(), rif["volte_incertezza"].to_numpy())
        ok &= t["Solidità del segnale"].is_monotonic_decreasing
    check("9. classifiche: ogni lato ha solo i suoi trigger, numeri della sintesi senza ribaltamenti, "
          "ordine per solidita'", ok)

    muto(v.scegli_trigger, s, long=", ".join(LONG), short=SHORT)
    from entry_composita import risolvi_scelta
    with contextlib.redirect_stdout(io.StringIO()):
        L, S = risolvi_scelta(LONG, lato="long"), risolvi_scelta(SHORT, lato="short")
    check("10. scegli_trigger: stringa con virgole o lista, stesso nome di risolvi_scelta",
          (s.entry_long, s.entry_short) == (L, S), f"{s.entry_long}")

    muto(v.imposta_uscite, s, BL, BS, SL, TP)
    comuni = dict(n_barre=BL, n_barre_long=BL, n_barre_short=BS, perc_sl=SL, perc_tp=TP,
                  inverti_su_opposto=True, verbose=False, **s.costi)
    with contextlib.redirect_stdout(io.StringIO()):
        es = run_exit_search_bt(s.df_is, entry_cols_long=[L, None], entry_cols_short=[S, None], **comuni)
    check("11. imposta_uscite: tabella identica a run_exit_search_bt (3 sistemi)",
          uguali(s.es.risultati, es.risultati, "combinazione") and len(es.risultati) == 3)
    t = s.tabelle["uscite"]
    check("12. imposta_uscite: le tre righe sono Long + Short, Solo long, Solo short",
          list(t["Sistema"]) == ["Long + Short", "Solo long", "Solo short"])
    riga = es.risultati[es.risultati["entry_long"].notna() & es.risultati["entry_short"].notna()].iloc[0]
    check("13. imposta_uscite: trade e guadagno netto della riga mostrata = quelli del motore",
          int(t.iloc[0]["Trade"]) == int(riga["trades"])
          and abs(t.iloc[0]["Guadagno medio netto per trade (pips)"] - riga["avg_trade_netto"]) < 1e-12)

    filtri = reg.list_filters(0) + reg.list_filters(1) + reg.list_filters(-1)
    muto(v.trova_strategia, s)
    with contextlib.redirect_stdout(io.StringIO()):
        fs = run_filter_search_bt(s.df_is, entry_long=L, entry_short=S, exit_rule_pair=None,
                                  filtri=filtri, min_trades_giudizio=100, p_max=5.0, alpha=0.05,
                                  **comuni)
    check("14. trova_strategia: tabella identica a run_filter_search_bt su tutti i filtri del registro",
          uguali(s.fs.risultati, fs.risultati, "filtro"), f"{len(filtri)} filtri, {len(fs.risultati)} righe")
    promossi = fs.risultati.loc[fs.risultati["esito"].isin(["DA VALUTARE", "CAMPIONE CORTO"]), "filtro"].to_list()
    if promossi:
        with contextlib.redirect_stdout(io.StringIO()):
            dm = due_meta(s.df_is, fs, [None, *promossi], perc_sl=SL, perc_tp=TP, verbose=False, **s.costi)
        attesi = dm.tabella.loc[dm.tabella["verdetto"] == "regge", "filtro"].to_list()
        check("15. trova_strategia: sopravvissuti = verdetto «regge» di due_meta",
              sorted(s.sopravvissuti) == sorted(attesi) and s.dm.tabella.equals(dm.tabella))
    else:
        check("15. trova_strategia: nessun promosso -> nessun sopravvissuto, due_meta non eseguita",
              s.sopravvissuti == [] and s.dm is None)

    # la scheda si prova su una riga filtrata (una coppia) e sul sistema base
    etichetta = next(f for f in fs.risultati["filtro"] if f != BASELINE
                     and fs.risultati.set_index("filtro").loc[f, "filtro_long"] != "—"
                     and fs.risultati.set_index("filtro").loc[f, "filtro_short"] != "—")
    for n, filtro in ((16, etichetta), (17, None)):
        tab = muto(v.scheda, s, filtro)
        membri = v._membri_filtro(s, filtro) if filtro else []
        with contextlib.redirect_stdout(io.StringIO()):
            oos = run_filter_search_bt(s.df_oos, entry_long=L, entry_short=S, exit_rule_pair=None,
                                       filtri=membri, finestra=500, lag=1, margin=1.0,
                                       min_trades=fs.min_trades, **comuni)
        check(f"{n}. scheda ({filtro or 'sistema base'}): out-of-sample identico a run_filter_search_bt",
              uguali(s.oos.risultati, oos.risultati, "filtro")
              and s.oos.trades(filtro).equals(oos.trades(filtro))
              and tab.iloc[0]["Out-of-sample"] == v._fmt(len(oos.trades(filtro))),
              f"{len(oos.trades(filtro))} trade")

    r = muto(v.stress_test, s, 10_000)
    pips = pips_per_dataset(fs.trades(None), oos.trades(None), fs.pip_size, fs.commission or 0.0, "FULL")
    mc = montecarlo_completo(pips, n_sim=20_000)
    check("18. stress_test: Monte Carlo identico a montecarlo_completo sui trade IS + OOS",
          all(r["montecarlo"][k] == mc[k] for k in mc if not k.startswith("_")),
          f"{mc['n_trade']} trade")
    check("19. stress_test: lotti = drawdown accettato / (drawdown al 95° x valore del pip)",
          abs(r["sizing"]["lotti_drawdown"] - 10_000 / (mc["dd_p95"] * 10.0)) < 1e-9)

    # 16/10/2026: schermata 7, money management (docs/61)
    tr_is_prima, tr_oos_prima = s.trades_is.copy(), s.trades_oos.copy()
    m = muto(v.money_management, s, 10_000, 20, 1)
    check("19b. money_management: pips della tabella identici a pips_per_dataset (IS e OOS)",
          np.array_equal(m["tabella_is"]["pips_netti"].to_numpy(),
                         pips_per_dataset(s.trades_is, None, fs.pip_size, fs.commission or 0.0, "IS"))
          and np.array_equal(m["tabella_oos"]["pips_netti"].to_numpy(),
                             pips_per_dataset(None, s.trades_oos, fs.pip_size, fs.commission or 0.0, "OOS")),
          f"{len(m['tabella_is'])} + {len(m['tabella_oos'])} trade")
    cal = m["calibrazione"]
    regola = (m["f"] is None and cal["drawdown_p95"].iloc[0] > 20) or (
        m["f"] is not None and (cal.loc[cal["f"] <= m["f"], "drawdown_p95"] <= 20).all())
    check("19c. money_management: la percentuale scelta rispetta il drawdown accettato (95° percentile)",
          regola, f"scelta {m['f']}")
    check("19d. money_management non cambia i trade della scheda e salva il risultato in s.mm",
          s.trades_is.equals(tr_is_prima) and s.trades_oos.equals(tr_oos_prima) and s.mm is m)
    if m["f"] is not None:
        c = m["controllo"]
        check("19f. fase 2: tabella di controllo a 3, 6, 12 mesi, z-score e percentile dell'out-of-sample",
              list(c["periodo"]) == ["3 mesi", "6 mesi", "12 mesi"]
              and np.isfinite(m["zscore"]["z"]) and 0 <= m["percentile_oos"] <= 100,
              f"z {m['zscore']['z']:.2f} · out-of-sample al {m['percentile_oos']:.1f}°")
    conf = m["confronto"]
    mr = muto(v.money_management, s, 10_000, 20, 1, "rischio fisso")
    check("19i. fase 3: confronto dei due modelli, volatilita' in uso di default; con «rischio fisso» la "
          "percentuale e' quella del rischio fisso nel confronto e i trade sono gli stessi",
          m["modello"] == "volatilità" and len(conf) == 2 and conf["Modello"].iloc[0].endswith("in uso")
          and mr["modello"] == "rischio fisso"
          and (mr["f"] is None or abs(mr["f"] * 100 - conf["Percentuale scelta (%)"].iloc[1]) < 1e-9)
          and np.array_equal(mr["tabella_is"]["pips_netti"].to_numpy(), m["tabella_is"]["pips_netti"].to_numpy()))
    m = muto(v.money_management, s, 10_000, 20, 1)        # torna al modello predefinito per lo stress test
    r2 = muto(v.stress_test, s, 10_000)
    # fase 2, C1 (docs/61 §13.3): dopo la schermata 7 il drawdown viene da li'
    check("19e. stress_test dopo il money management: stesso Monte Carlo, drawdown = 10.000 $ x 20 % = 2.000 $ "
          "(il campo 10.000 non si usa), lotti di conseguenza",
          all(r2["montecarlo"][k] == r["montecarlo"][k] for k in mc if not k.startswith("_"))
          and r2["drawdown_max_usd"] == 2_000.0
          and abs(r2["sizing"]["lotti_drawdown"] - 2_000 / (mc["dd_p95"] * 10.0)) < 1e-9)
    check("19g. stress_test senza la schermata 7: usa il suo campo, numeri identici a prima",
          r["drawdown_max_usd"] == 10_000.0 and r["sizing"]["lotti_drawdown"] == r["sizing"]["lotti_drawdown"]
          and abs(r["sizing"]["lotti_drawdown"] - 10_000 / (mc["dd_p95"] * 10.0)) < 1e-9)
    muto(v.scheda, s, None)
    r3 = muto(v.stress_test, s, 10_000)
    check("19h. rifare la scheda azzera la schermata 7: lo stress test torna al suo campo",
          s.mm is None and r3["drawdown_max_usd"] == 10_000.0 and r3["sizing"] == r["sizing"])

    print("\nC · Casi particolari")
    muto(v.scegli_trigger, s, long=None, short=SHORT[0])
    check("20. scegliere di nuovo i trigger azzera le schermate successive",
          s.uscite is None and s.fs is None and s.oos is None)
    check("21. schermata saltata -> messaggio che dice quale eseguire",
          errore(lambda: v.trova_strategia(s), RuntimeError)
          and errore(lambda: v.scheda(s), RuntimeError)
          and errore(lambda: v.money_management(s), RuntimeError)
          and errore(lambda: v.stress_test(s), RuntimeError))
    t = muto(v.imposta_uscite, s, None, 12, 80, 70)
    check("22. un lato solo: una riga «Solo short», barre non indicate = H",
          list(t["Sistema"]) == ["Solo short"] and s.uscite["n_barre_long"] == H
          and s.uscite["n_barre_short"] == 12)
    check("23. nessun trigger / nome inesistente / lato sbagliato -> errore",
          errore(lambda: v.scegli_trigger(s, long="", short=None), ValueError)
          and errore(lambda: v.scegli_trigger(s, long="E99_NON_ESISTE"), ValueError)
          and errore(lambda: v.scegli_trigger(s, long=SHORT[0]), ValueError))
    check("24. percentile fuori scala / barre a zero -> errore",
          errore(lambda: v.imposta_uscite(s, 10, 10, 120, 0), ValueError)
          and errore(lambda: v.imposta_uscite(s, 0, 10, 90, 0), ValueError))
    muto(v.imposta_uscite, s, None, 12, 80, 70)
    muto(v.trova_strategia, s)
    check("25. filtro inesistente nella scheda -> errore",
          errore(lambda: v.scheda(s, "F99_NON_ESISTE"), ValueError))
    prima = len(s.fs.risultati)
    reg.register_filter("T_FILTRO_NUOVO", 0)(
        lambda d: pd.Series(np.arange(len(d)) % 2 == 0, index=d.index))
    muto(v.trova_strategia, s)
    check("26. un filtro aggiunto al registro viene provato senza toccare la vetrina",
          len(s.fs.risultati) == prima + 1 and "T_FILTRO_NUOVO" in set(s.fs.risultati["filtro"]))
    check("27. le composite in OR non rientrano fra i trigger da esplorare",
          not any(n.startswith("OR(") for n in v._trigger_candidati()))

    print("\nD · Il segno, verificato in modo indipendente (7/10/2026)")
    # Trigger finti costruiti GUARDANDO IL FUTURO (solo qui, per il test): si sa
    # in partenza quale guadagna. Uno short «buono» scatta dove il prezzo poi
    # SCENDE, uno «cattivo» dove poi SALE; lo stesso, a specchio, per i long.
    def finto(verso_prezzo):
        def f(d):
            dopo = d["Close"].shift(-10) / d["Open"].shift(-1) - 1.0
            soglia = dopo.abs().quantile(0.80)
            scelti = (dopo * verso_prezzo > soglia) & (np.arange(len(d)) % 7 == 0)
            return scelti.fillna(False)
        return f
    reg.register_entry("T_SHORT_BUONO", -1)(finto(-1))
    reg.register_entry("T_SHORT_CATTIVO", -1)(finto(+1))
    reg.register_entry("T_LONG_BUONO", 1)(finto(+1))
    reg.register_entry("T_LONG_CATTIVO", 1)(finto(-1))
    # 25/10/2026 (docs/68 §9.1): il conto delle prove vive nel registro del dataset e sopravvive a
    # prepara sullo stesso dataset; i test 60-65 misurano il conto da zero, come dopo un riavvio del kernel
    from engine import registro_dataset as _rd
    _rd.azzera()
    s2 = muto(v.prepara, "EURUSD", 12)
    muto(v.esplora, s2)
    cl = muto(v.classifiche, s2, 1000)
    for n, lato in ((28, "short"), (29, "long")):
        t = cl[lato].set_index("Trigger")
        buono, cattivo = f"T_{lato.upper()}_BUONO", f"T_{lato.upper()}_CATTIVO"
        check(f"{n}. {lato}: il trigger che guadagna e' positivo e primo in classifica, quello che perde "
              f"negativo e ultimo",
              t.loc[buono, "Movimento a favore (pips)"] > 0 and t.loc[cattivo, "Movimento a favore (pips)"] < 0
              and t.index[0] == buono and t.index[-1] == cattivo,
              f"{t.loc[buono, 'Movimento a favore (pips)']:+.1f} / {t.loc[cattivo, 'Movimento a favore (pips)']:+.1f} pips")
    check("30. «supera il rumore» distingue a favore da contro",
          cl["short"].set_index("Trigger").loc["T_SHORT_BUONO", "Supera il rumore"] == "sì"
          and cl["short"].set_index("Trigger").loc["T_SHORT_CATTIVO", "Supera il rumore"] == "sì, ma contro")
    # stessa lettura nel backtest: il segno della classifica e quello della
    # schermata 4 devono dire la stessa cosa
    esiti = {}
    for nome in ("T_SHORT_BUONO", "T_SHORT_CATTIVO"):
        muto(v.scegli_trigger, s2, long=None, short=nome)
        t = muto(v.imposta_uscite, s2, None, 10, 0, 0)
        esiti[nome] = float(t.iloc[0]["Guadagno medio netto per trade (pips)"])
    check("31. backtest solo short: lo short «buono» guadagna, il «cattivo» perde (stesso segno della classifica)",
          esiti["T_SHORT_BUONO"] > 0 > esiti["T_SHORT_CATTIVO"],
          f"{esiti['T_SHORT_BUONO']:+.1f} / {esiti['T_SHORT_CATTIVO']:+.1f} pips netti per trade")

    print("\nS · La soglia cumulata sotto la scheda (22/10/2026, docs/63 §10.3)")
    import math
    from types import SimpleNamespace
    from engine.filter_search_bt import BASELINE as _BASE
    from engine.giudizio import soglia_rumore as _sr
    a_mano = v._soglia_da_conti(4, [3], [10], [], np.nan, schermate=True)
    finto_ev = SimpleNamespace(sintesi=pd.DataFrame({"x": range(20)}))
    finto_es = SimpleNamespace(risultati=pd.DataFrame({"combinazione": ["a", "b", "c"]}))
    finto_fs = SimpleNamespace(risultati=pd.DataFrame({"filtro": [_BASE] + [f"F{i}" for i in range(19)]}))
    nb = v.soglia_cumulata(ev=finto_ev, es=[finto_es, finto_es], fs=finto_fs, t=1.5)
    check("59. Sidak a mano: 4 + 3 + 10 = 17 prove -> 2,97; 20 + 3 + 19 = 42 -> 3,23 "
          "(la stessa ricerca passata due volte conta una volta)",
          a_mano["k"] == 17 and round(a_mano["soglia"], 2) == 2.97
          and nb["k"] == 42 and round(nb["soglia"], 2) == 3.23 and nb["ricerche_uscite"] == 1
          and "solidità in-sample di questa strategia è 1,50" in nb["frase"] and "schermata" not in nb["frase"],
          f"{a_mano['soglia']:.3f} · {nb['soglia']:.3f}")

    n_trig = len(s2.ev.sintesi)
    check("60. schermate 2 e 4: trigger dell'event study; un lato solo = 1 sistema per impostazione",
          s2.prove["trigger"] == n_trig and sorted(s2.prove["uscite"].values()) == [1, 1],
          f"{n_trig} trigger, uscite {list(s2.prove['uscite'].values())}")
    muto(v.imposta_uscite, s2, None, 10, 0, 0)           # stesse impostazioni: non conta due volte
    stesse = len(s2.prove["uscite"]) == 2
    muto(v.imposta_uscite, s2, None, 10, 80, 0)          # un altro stop: una prova in piu'
    check("61. schermata 4 rifatta uguale: +0; con un altro stop: +1 sistema",
          stesse and sorted(s2.prove["uscite"].values()) == [1, 1, 1])
    muto(v.trova_strategia, s2)
    n_f = int((s2.fs.risultati["filtro"] != _BASE).sum())
    muto(v.trova_strategia, s2)
    check("62. schermata 5: + i filtri provati, rifatta uguale non conta due volte",
          list(s2.prove["filtri"].values()) == [n_f], f"{n_f} filtri")
    due = [f for f in s2.fs.risultati["filtro"] if f != _BASE][:2]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        tab_scheda = v.scheda(s2, ", ".join(due))
    conti = s2.tabelle["soglia_cumulata"]
    k_atteso = n_trig + 3 + n_f + math.comb(n_f, 2)
    check("63. scheda con 2 filtri: + C(n, 2); totale e soglia = soglia_rumore(k)",
          conti["combinazioni"] == math.comb(n_f, 2) and conti["k"] == k_atteso
          and np.isclose(conti["soglia"], _sr(k_atteso, 0.05)),
          f"k = {conti['k']}, soglia {conti['soglia']:.2f}")
    from engine.giudizio import scheda_strategia as _ss
    t_is = _ss(s2.trades_is, s2.fs.pip_size, s2.fs.commission or 0.0, montecarlo=False,
               verbose=False, atr=s2.atr, unita=s2.unita)["t_stat"]
    testo = out.getvalue()
    check("64. la riga sotto la scheda: soglia cumulata al posto del mercato nullo, solidita' della scheda",
          conti["frase"] in testo and "Soglia cumulata (solo informativa)" in testo
          and "nullo" not in testo.lower() and np.isclose(conti["t"], t_is)
          and f"(schermata 6)" in conti["frase"] and isinstance(tab_scheda, pd.DataFrame))
    with contextlib.redirect_stdout(io.StringIO()):
        tab_ancora = v.scheda(s2, ", ".join(due))
    check("65. solo informativa: rifare la scheda non cambia la tabella ne' il conto",
          tab_ancora.equals(tab_scheda) and s2.tabelle["soglia_cumulata"]["k"] == k_atteso)
    # 25/10/2026 (docs/68 §9.1, correzione A di Mattia): prepara sullo stesso dataset (symbol, timeframe,
    # confine dell'in-sample) riprende il conto; riparte da zero solo con un dataset diverso
    s4 = muto(v.prepara, "EURUSD", 12)
    s5 = muto(v.prepara, "EURUSD", 12, quota_in_sample=0.7)            # confine spostato: dataset diverso
    check("66. prepara sullo stesso dataset riprende il conto; con un dataset diverso riparte da zero",
          s4.prove is s2.prove and v._soglia_cumulata_lab(s4, np.nan)["k"] == k_atteso
          and s5.prove == {"trigger": 0, "uscite": {}, "filtri": {}, "combinazioni": {}}
          and v._soglia_cumulata_lab(s5, np.nan)["k"] == 0)

    print("\nE · Piu' filtri insieme e l'asticella della prima prova (7/10/2026)")
    from engine.giudizio import soglia_rumore
    muto(v.scegli_trigger, s, long=LONG, short=SHORT)
    muto(v.imposta_uscite, s, BL, BS, SL, TP)
    muto(v.trova_strategia, s)
    n_prove = int((s.fs.risultati["filtro"] != BASELINE).sum())
    check("32. l'asticella mostrata e' la soglia di rumore per il numero di filtri provati",
          abs(s.tabelle["asticella"] - soglia_rumore(n_prove, 0.05)) < 1e-12 and s.tabelle["asticella"] > 1.96,
          f"{n_prove} filtri -> {s.tabelle['asticella']:.2f}")
    tf = s.tabelle["filtri"]
    check("33. chi non passa la prima prova ha scritto il perche'",
          all(x == "—" or x.startswith("promosso") or x.startswith("non passa: ") for x in tf["Prima prova"]),
          str(sorted(set(tf["Prima prova"]))[:3]))

    # due filtri neutri e una coppia long/short, presi dal registro
    ris = s.fs.risultati.set_index("filtro")
    neutri = [f for f in ris.index if f != BASELINE and ris.loc[f, "filtro_long"] == ris.loc[f, "filtro_short"]]
    coppie = [f for f in ris.index if f != BASELINE and ris.loc[f, "filtro_long"] != ris.loc[f, "filtro_short"]
              and "—" not in (ris.loc[f, "filtro_long"], ris.loc[f, "filtro_short"])]
    A, B, C = neutri[0], neutri[1], coppie[0]

    # riferimento INDIPENDENTE: un filtro unico «A e B» registrato a mano e
    # passato al motore come un filtro qualsiasi
    fa, fb = reg.get_filter(A), reg.get_filter(B)
    reg.register_filter("T_A_E_B", 0)(lambda d: fa(d).astype(bool) & fb(d).astype(bool))
    comuni = dict(n_barre=BL, n_barre_long=BL, n_barre_short=BS, perc_sl=SL, perc_tp=TP,
                  inverti_su_opposto=True, verbose=False, **s.costi)
    with contextlib.redirect_stdout(io.StringIO()):
        rif_is = run_filter_search_bt(s.df_is, entry_long=s.entry_long, entry_short=s.entry_short,
                                      filtri=["T_A_E_B"], **comuni).trades("T_A_E_B")
        rif_oos = run_filter_search_bt(s.df_oos, entry_long=s.entry_long, entry_short=s.entry_short,
                                       filtri=["T_A_E_B"], margin=1.0, **comuni).trades("T_A_E_B")
    colonne = ["Size", "EntryBar", "ExitBar", "EntryPrice", "ExitPrice", "PnL"]
    muto(v.scheda, s, f"{A}, {B}")
    ab_is, ab_oos = s.trades_is.copy(), s.trades_oos.copy()
    check("34. due filtri: i trade sono quelli del filtro unico «A e B» (in-sample e out-of-sample)",
          ab_is[colonne].reset_index(drop=True).equals(rif_is[colonne].reset_index(drop=True))
          and ab_oos[colonne].reset_index(drop=True).equals(rif_oos[colonne].reset_index(drop=True)),
          f"{A} + {B}: {len(ab_is)} trade IS, {len(ab_oos)} OOS")
    tp = s.tabelle["passi"]
    check("35. tabella dei passi: base, + A, + B; il primo passo ha i numeri della classifica",
          list(tp["Passo"]) == ["Sistema base", f"+ {A}", f"+ {B}"]
          and int(tp.iloc[1]["Trade"]) == int(ris.loc[A, "trades"])
          and abs(tp.iloc[1]["Solidità del miglioramento"] - ris.loc[A, "t_guadagno"]) < 1e-12
          and int(tp.iloc[2]["Trade"]) == len(ab_is) <= int(tp.iloc[1]["Trade"]),
          f"trade {list(tp['Trade'])}")
    muto(v.scheda, s, [B, A])
    check("36. l'ordine in cui scrivi i filtri non cambia i trade finali",
          s.trades_is[colonne].reset_index(drop=True).equals(ab_is[colonne].reset_index(drop=True))
          and s.trades_oos[colonne].reset_index(drop=True).equals(ab_oos[colonne].reset_index(drop=True)))
    muto(v.scheda, s, f"{A}, {C}, {B}")
    abc_is = s.trades_is.copy()
    muto(v.scheda, s, f"{C}, {B}, {A}, {B}")
    check("37. tre filtri con una coppia long/short, in un altro ordine e con un doppione: stessi trade",
          s.trades_is[colonne].reset_index(drop=True).equals(abc_is[colonne].reset_index(drop=True))
          and len(abc_is) <= len(ab_is) and s.filtri_scelti == [C, B, A] and len(s.tabelle["passi"]) == 4,
          f"{len(abc_is)} trade")
    r = muto(v.stress_test, s, 10_000)
    check("38. lo stress test usa i trade della combinazione",
          r["montecarlo"]["n_trade"] == len(s.trades_is) + len(s.trades_oos))
    muto(v.scheda, s, A)
    check("39. un filtro solo: stessi trade della riga della classifica, nessuna tabella dei passi",
          s.trades_is.equals(s.fs.trades(A)) and "passi" not in s.tabelle and s.filtro == A)
    check("40. un nome sbagliato in mezzo agli altri -> errore che lo nomina",
          errore(lambda: v.scheda(s, f"{A}, F99_NON_ESISTE"), ValueError))
    check("41. le entry con un filtro congelato non rientrano fra i trigger da esplorare",
          any("+" in n for n in reg.list_entries()) and not any("+" in n for n in v._trigger_candidati()))

    print("\nF · La verifica dei trade e la lente (7/10/2026)")
    import engine.vetrina_verifica as vv
    muto(v.scheda, s, f"{A}, {C}")
    r = muto(v.verifica_trade, s)
    n_is, n_oos = len(s.trades_is), len(s.trades_oos)
    check("42. strategia vera (due filtri, una coppia long/short): tutte le regole OK su tutti i trade",
          bool((r["regole"]["Esito"] == "OK").all()) and r["da_guardare"] == {"in-sample": [], "out-of-sample": []}
          and r["regole"]["Rispettata in"].iloc[0] == f"{v._fmt(n_is + n_oos)} trade su {v._fmt(n_is + n_oos)}",
          f"{n_is} + {n_oos} trade")
    sg = r["segnali"].set_index("Che fine ha fatto il segnale")
    check("43. i segnali «diventati un trade» sono tanti quanti i trade, nessuno senza spiegazione",
          int(sg.loc["è diventato un trade", "In-sample"]) == n_is
          and int(sg.loc["è diventato un trade", "Out-of-sample"]) == n_oos
          and "senza spiegazione" not in sg.index and "filtro falso" in sg.index)
    muto(v.scheda, s, None)
    r = muto(v.verifica_trade, s)
    check("44. sistema base (nessun filtro): tutte le regole OK",
          bool((r["regole"]["Esito"] == "OK").all()), f"{len(s.trades_is) + len(s.trades_oos)} trade")

    reg_oos = v.registro_trade(s, "out-of-sample")
    k = 3
    riga = reg_oos.iloc[k]
    ora_it = s.df_oos.index.tz_convert("Europe/Rome")
    check("45. registro: ora italiana, ingresso una barra dopo il segnale, numerazione da 1",
          riga["Segnale"] == ora_it[int(riga["barra_segnale"])].strftime("%d/%m/%Y %H:%M")
          and riga["Ingresso"] == ora_it[int(riga["barra_segnale"]) + 1].strftime("%d/%m/%Y %H:%M")
          and list(reg_oos["N."]) == list(range(1, len(reg_oos) + 1))
          and bool((reg_oos["barra_ingresso"] == reg_oos["barra_segnale"] + 1).all()),
          f"n. {k + 1}: segnale {riga['Segnale']}, ingresso {riga['Ingresso']}")
    durata = reg_oos["barra_uscita"] - reg_oos["barra_ingresso"]
    limite = np.where(reg_oos["Lato"] == "LONG", BL, BS)
    tempo, stop = reg_oos["Uscita per"] == "a tempo", reg_oos["Uscita per"] == "stop"
    # uno stop si esegue al suo prezzo, o peggio se la barra apre gia' oltre (gap)
    verso = np.where(reg_oos["Lato"] == "LONG", 1.0, -1.0)
    oltre = (reg_oos["stop"] - reg_oos["Prezzo uscita"]) * verso
    check("46. motivo di uscita: «a tempo» = durata piena, «stop» = uscita al prezzo dello stop o oltre",
          tempo.any() and stop.any() and bool((durata[tempo] == limite[tempo]).all())
          and bool((durata[stop] <= limite[stop]).all()) and bool((oltre[stop] >= -1e-9).all())
          and bool((oltre[tempo] < 0).all()),
          str(reg_oos["Uscita per"].value_counts().to_dict()))

    # ERRORI MESSI APPOSTA: la verifica li deve trovare
    buoni = s.trades_oos.copy()
    ordine = buoni.sort_values("EntryBar", kind="mergesort").index
    guasto = buoni.copy()
    guasto.loc[ordine[k], "EntryBar"] += 1               # trade spostato di una barra
    s.trades_oos = guasto
    r = muto(v.verifica_trade, s)
    s.trades_oos = buoni
    rg = r["regole"].set_index("Regola")
    check("47. un trade spostato di una barra viene segnalato, con il suo numero",
          rg.loc["L'ingresso è all'apertura della barra dopo il segnale", "Esito"] == "DA GUARDARE"
          and (k + 1) in r["da_guardare"]["out-of-sample"] and r["da_guardare"]["in-sample"] == [],
          f"da guardare: {r['da_guardare']['out-of-sample']}")
    guasto = buoni.copy()
    guasto.loc[ordine[k], "ExitBar"] = guasto.loc[ordine[k + 1], "EntryBar"] + BL + BS   # dura troppo e si accavalla
    s.trades_oos = guasto
    r = muto(v.verifica_trade, s)
    s.trades_oos = buoni
    rg = r["regole"].set_index("Regola")
    check("48. un trade troppo lungo e accavallato al successivo viene segnalato",
          rg.loc["Il trade non dura più delle barre del suo lato", "Esito"] == "DA GUARDARE"
          and rg.loc["Una posizione alla volta", "Esito"] == "DA GUARDARE")
    # trade del sistema base spacciati per trade filtrati: il filtro risulta falso
    muto(v.scheda, s, A)
    filtrati = s.trades_is
    s.trades_is = s.fs.trades(None)
    r = muto(v.verifica_trade, s)
    s.trades_is = filtrati
    rg = r["regole"].set_index("Regola")
    check("49. trade entrati con il filtro falso vengono segnalati",
          rg.loc["Tutti i filtri scelti erano veri su quella barra", "Esito"] == "DA GUARDARE"
          and len(r["da_guardare"]["in-sample"]) > 0, f"{len(r['da_guardare']['in-sample'])} trade")
    r = muto(v.verifica_trade, s)
    check("50. rimessi i trade veri, torna tutto OK", bool((r["regole"]["Esito"] == "OK").all()))
    # docs/107 §7: un periodo senza trade. Prima ogni segnale finiva in «è diventato un trade»
    s.trades_oos = buoni.iloc[:0]
    senza = muto(v.verifica_trade, s)
    vero_ricalcola = vv._ricalcola

    def filtro_sempre_falso(*a, **k):
        cond = vero_ricalcola(*a, **k)
        for lato_ in ("long", "short"):
            if lato_ in cond:
                spento = np.zeros(cond["n"], dtype=bool)
                cond[lato_] = {**cond[lato_], "filtro_ok": spento, "finale": spento}
        return cond

    vv._ricalcola = filtro_sempre_falso
    try:
        c0 = vv.controlla_periodo(s, "out-of-sample")
    finally:
        vv._ricalcola = vero_ricalcola
        s.trades_oos = buoni
    sg = senza["segnali"].set_index("Che fine ha fatto il segnale")["Out-of-sample"]
    rg = senza["regole"].set_index("Regola")
    check("50b. (docs/107 §7) un periodo senza trade: ogni segnale ha il suo motivo e nessuno è «diventato un trade»; con "
          "il filtro sempre falso sono tutti «filtro falso» (tranne l'ultima barra); se i trade mancano per errore i "
          "segnali buoni restano «senza spiegazione» e la regola è da guardare",
          sg["è diventato un trade"] == 0 and sg["senza spiegazione"] > 0
          and rg.loc["Ogni segnale non tradato ha un motivo", "Esito"] == "DA GUARDARE"
          and c0["segnali"] > 0 and sum(c0["non_tradati"].values()) == c0["segnali"]
          and c0["non_tradati"]["filtro falso"] + c0["non_tradati"]["ultima barra dello storico"] == c0["segnali"],
          f"{c0['segnali']} segnali, {dict(sg)}")

    reg_oos = v.registro_trade(s, "out-of-sample")
    fig = muto(v.lente, s, "out-of-sample", 2, None, "ema20, rsi", 30, 10)
    tracce = {t.name: t for t in fig.data}
    riga = reg_oos.iloc[1]
    inizio = max(0, int(riga["barra_segnale"]) - 30)
    check("51. lente: segnale e ingresso sulle candele giuste, a una barra di distanza",
          tracce["segnale"].x[0] == int(riga["barra_segnale"]) - inizio
          and tracce["ingresso"].x[0] == tracce["segnale"].x[0] + 1
          and abs(tracce["ingresso"].y[0] - riga["Prezzo ingresso"]) < 1e-12
          and any(str(n).startswith("uscita (") for n in tracce))
    check("52. lente: la media sta sulle candele, l'RSI in un pannello sotto",
          tracce["ema20"].yaxis in (None, "y") and tracce["rsi"].yaxis == "y2")
    giorno = reg_oos["Segnale"].iloc[4][:10]
    muto(v.lente, s, "out-of-sample", None, giorno)
    primo = int(np.flatnonzero(pd.to_datetime(reg_oos["Segnale"], format="%d/%m/%Y %H:%M")
                               >= pd.to_datetime(giorno, dayfirst=True))[0]) + 1
    check("53. lente per data: apre il primo trade da quel giorno",
          s.tabelle["lente"].iloc[0, 1].startswith(f"n. {primo} di"), s.tabelle["lente"].iloc[0, 1])
    check("54. lente: numero inesistente, indicatore sconosciuto, periodo sbagliato -> errore",
          errore(lambda: v.lente(s, "out-of-sample", 10**6), ValueError)
          and errore(lambda: v.lente(s, "out-of-sample", 1, None, "ema999"), ValueError)
          and errore(lambda: v.lente(s, "domani", 1), ValueError))
    check("55. gli indicatori disponibili sono le colonne calcolate, senza i prezzi",
          {"ema20", "ema50", "rsi", "vwap"} <= set(v.indicatori_disponibili(s))
          and not {"Open", "Close", "Volume", "spread"} & set(v.indicatori_disponibili(s)))

    # 16/10/2026: con lo stop a 0 la scheda si fermava (colonna SL con None,
    # TypeError in giudizio.scheda_strategia). Il percorso deve arrivare in fondo.
    print("\nG · Stop spento (stop = 0): il percorso arriva in fondo")
    from engine.giudizio import scheda_strategia
    muto(v.imposta_uscite, s, BL, BS, 0.0, 0.0)
    try:
        muto(v.trova_strategia, s)
        muto(v.scheda, s, None)
        muto(v.verifica_trade, s)
        muto(v.stress_test, s, 10_000)
        arriva, motivo = True, ""
    except Exception as e:                                  # noqa: BLE001
        arriva, motivo = False, f"{type(e).__name__}: {e}"
    check("56. stop = 0: trova_strategia, scheda, verifica_trade e stress_test senza errori", arriva, motivo)
    if arriva:
        sl_vuoto = s.trades_is["SL"].map(lambda x: x is None or (isinstance(x, float) and np.isnan(x)))
        k0 = scheda_strategia(s.trades_is, s.fs.pip_size, 0.0, montecarlo=False, verbose=False)
        check("57. stop = 0: colonna SL vuota e EV in R multipli non disponibile (NaN)",
              bool(sl_vuoto.all()) and np.isnan(k0["ev_R"]), f"{len(s.trades_is)} trade")
    finti = pd.DataFrame({"Size": [1, -1, 1], "EntryPrice": [1.1000, 1.2000, 1.3000],
                          "ExitPrice": [1.1010, 1.1990, 1.2990], "SL": [1.0990, 1.2020, 1.2950],
                          "EntryBar": [0, 5, 9], "ExitBar": [3, 8, 12]})
    k1 = scheda_strategia(finti, 0.0001, 0.0, montecarlo=False, verbose=False)
    atteso = np.mean([10 / 10, 10 / 20, -10 / 50])
    check("58. stop acceso: EV in R multipli invariato (pips / distanza dallo stop)",
          abs(k1["ev_R"] - atteso) < 1e-9, f"{k1['ev_R']:.4f}")

    print("\n" + "=" * 70)
    ok, tot = sum(ESITI), len(ESITI)
    print(f"RISULTATO: {ok}/{tot} test superati  (pandas {pd.__version__})")
    print("=" * 70)
    return 0 if ok == tot else 1


if __name__ == "__main__":
    sys.exit(esegui())
