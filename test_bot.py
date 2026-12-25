"""
Suite di collaudo del bot per le strategie della fabbrica (docs/103 §7, collaudi 1–7) e della cella 10 (engine/
fabbrica/esporta.py), su dati SINTETICI: tre simboli inventati del profilo PEPPERSTONE_RAZOR (EURUSD, USDJPY e GER40,
che prende il cambio in dollari da EURUSD), tre strategie con l'uscita a N barre e lo stop di emergenza e una
strategia ML. In fondo i collaudi di più bot sullo stesso conto (docs/104 §3). Non servono MetaTrader 5, i file in dati/ o internet; nessun ordine.

Si lancia da terminale, dalla cartella del progetto:

    python test_bot.py

Stampa una riga per collaudo e alla fine «RISULTATO: n/n test superati». Il collaudo sulla ricerca vera
(20261218_2d0fe59ea1c9, CFD M15) gira con lo script fuori dal repo (la PR dice dove e cosa ha dato).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import warnings
from types import SimpleNamespace

warnings.simplefilter("ignore")
os.environ.setdefault("TSC_INDICATORI", tempfile.mkdtemp(prefix="indicatori_test_bot_"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from bot import ciclo, decisioni  # noqa: E402
from bot import esportazione as esm  # noqa: E402
from bot import lotti as lt_mod  # noqa: E402
from bot import registro as reg  # noqa: E402
from bot import broker_mt5  # noqa: E402
from bot.attivi import Attivi, BotDoppio  # noqa: E402
from bot.broker import Posizione  # noqa: E402
from bot.broker_finto import BrokerFinto  # noqa: E402
from bot.collaudo import CalcoloSettimanale, bot_finto, rigioca, trade_bot, trade_motore, uguali_trade  # noqa: E402
from bot.segnali import Calcolo, FinestraML, inizio_finestra, lunedi, pezzo_cambio  # noqa: E402
from engine.fabbrica import esporta as ex  # noqa: E402
from engine.fabbrica import ml as ml_mod  # noqa: E402
from engine.fabbrica import sintetici  # noqa: E402
from engine.fabbrica.blocchi import blocchi_da_config  # noqa: E402
from engine.fabbrica.config import config_standard  # noqa: E402
from engine.fabbrica.generatore import Teoria  # noqa: E402
from engine.fabbrica.valutatore import Strategia, Valutatore, ValutatoreLista, id_strategia  # noqa: E402
from engine.money_management import lotti_rischio_fisso  # noqa: E402
from engine.profili import imposta_mercato, leggi_profilo, percorso_profilo, specifiche  # noqa: E402

PROFILO = leggi_profilo("PEPPERSTONE_RAZOR")
EUR, JPY, GER = "PEPPERSTONE_RAZOR_EURUSD", "PEPPERSTONE_RAZOR_USDJPY", "PEPPERSTONE_RAZOR_GER40"
SIMBOLI = [EUR, JPY, GER]
PREZZI = {EUR: 1.1, JPY: 150.0, GER: 18000.0}
N = 7000                                    # barre M15 per simbolo (circa 73 giorni, dal 01/01/2024)
CONFINI = {"inizio": "2024-01-01 00:00", "ricerca_ore": 800, "selezione_ore": 400, "cassaforte_ore": 225}
FINE_EXPORT = N - 1300                      # la cella 10 vede le barre prima di questa (la «fine della cassaforte»)
AVVIO = FINE_EXPORT + 192                   # il bot parte due giorni dopo: i casi ML di mezzo si recuperano
BLOCCHI = ("DONCHIAN", "RSI_RIENTRO", "E5", "F3_VOLUME_ABOVE_AVG", "ADX", "TREND_CONTEXT", "X0")
SOGLIA = 60.0
SALDO = 100_000.0                           # il broker finto: profitti a contratto 1, il saldo resta quasi fermo
ESITI: list[bool] = []


def check(nome: str, ok: bool, dettaglio: str = "") -> None:
    ESITI.append(bool(ok))
    print(f"[{'OK ' if ok else 'KO '}] {nome}" + (f"  ({dettaglio})" if dettaglio else ""), flush=True)


def errore(funzione, tipo=Exception, testi=()) -> bool:
    try:
        funzione()
    except tipo as e:
        return all(t in str(e) for t in testi)
    return False


# ------------------------------------------------------------------ i dati e le strategie
def _barre() -> dict:
    out = {}
    for i, m in enumerate(SIMBOLI):
        df = sintetici.mercato_piantato(N, seme=11 + i, minuti=15, inizio="2024-01-01", prezzo=PREZZI[m])
        df.index = pd.DatetimeIndex(df.index).as_unit("ns")
        df[["Open", "High", "Low", "Close"]] = df[["Open", "High", "Low", "Close"]].round(specifiche(m, PROFILO)["cifre"])
        df["spread"] = np.random.default_rng(i).integers(1, 20, len(df)).astype(float)
        out[m] = df[["Open", "High", "Low", "Close", "Volume", "spread"]]
    return out


def _config() -> dict:
    cfg = config_standard(SIMBOLI, "M15", confini=CONFINI, portafoglio={"long": ["DONCHIAN", "E5"],
                                                                         "short": ["RSI_RIENTRO", "DONCHIAN"]},
                          durata={"long": 16, "short": 8})
    return dict(cfg, blocchi={k: cfg["blocchi"].get(k, {}) for k in BLOCCHI})


def _strategia(blocchi: dict, lato: int, trigger: str, filtri=(), durata: int = 16, **uscita) -> Strategia:
    valori = {n: (blocchi[n].centrali() if blocchi[n].parametri else {}) for n in (trigger, *filtri)}
    valori["X0"] = {**blocchi["X0"].centrali(), "durata_barre": int(durata), **uscita}
    return Strategia.da_teoria(Teoria(int(lato), trigger, tuple(filtri), "X0"), valori)


def _riga(numero: int, s: Strategia) -> dict:
    return {"numero": numero, "id_strategia": id_strategia(s, SIMBOLI, "M15"), "teoria": s.teoria_id,
            "valori": s.come_dict()["valori"], "regole": f"regola {numero}"}


def _vl(calc: dict, blocchi) -> ValutatoreLista:
    return ValutatoreLista(blocchi, {m: calc[m].cache for m in SIMBOLI}, {m: calc[m].costi for m in SIMBOLI})


def _calcoli(esp, barre: dict, cartella: str) -> dict:
    return {m: Calcolo(esp, m, barre[m], cartella, pezzo_cambio(barre[EUR], barre[m]) if m == GER else None)
            for m in SIMBOLI}


# ------------------------------------------------------------------ esegui
def esegui() -> int:
    t0 = time.perf_counter()
    imposta_mercato(PROFILO)
    with tempfile.TemporaryDirectory() as radice:
        mondo = _prepara(radice)
        _unita(radice)
        _codice(radice)
        _esportazione(radice, mondo)
        _finestra(radice, mondo)
        _lookahead(radice, mondo)
        _trade(radice, mondo)
        _lotti(radice, mondo)
        _riavvio(radice, mondo)
        _registro(radice, mondo)
        _rifacimento(radice, mondo)
        _piu_bot(radice, mondo)
        _attivi(radice)
        _otto_programmi(radice)
        _chiusura(radice, mondo)
        _non_lette(radice, mondo)
    print("\n" + "=" * 70)
    print(f"Durata: {time.perf_counter() - t0:.0f} s")
    ok, tot = sum(ESITI), len(ESITI)
    print(f"RISULTATO: {ok}/{tot} test superati  (pandas {pd.__version__})")
    return 0 if ok == tot else 1


def _prepara(radice: str) -> SimpleNamespace:
    """Dati, config, strategie, modello ML «provato» (sui casi fino a metà) e la cartella esportata, come la cella 10."""
    print("Preparazione: dati sintetici, strategie, modello ML, esportazione", flush=True)
    barre = _barre()
    config = _config()
    blocchi_base = {b.nome: b for b in blocchi_da_config(config)}
    fine = barre[EUR].index[FINE_EXPORT]
    export = {m: df[df.index < fine] for m, df in barre.items()}
    esp0 = SimpleNamespace(timeframe="M15", profilo=PROFILO, blocchi=list(blocchi_base.values()))
    calc_e = _calcoli(esp0, export, os.path.join(radice, "lavoro_export"))
    vl_e = _vl(calc_e, list(blocchi_base.values()))
    base = {"lato": 1, "trigger": ["DONCHIAN", "E5"], "filtri": ml_mod.filtri_ml(blocchi_base.values()), "durata": 16}
    provato = ex.addestra_prima_di(vl_e, base, barre[EUR].index[3000])
    s_ml = ml_mod.strategia({"modelli": {"long": provato}}, config, 1, SOGLIA)
    strategie = [_strategia(blocchi_base, 1, "DONCHIAN", ("ADX",), 16),
                 _strategia(blocchi_base, -1, "RSI_RIENTRO", (), 8),
                 _strategia(blocchi_base, 1, "E5", ("F3_VOLUME_ABOVE_AVG",), 16), s_ml]
    righe = [_riga(i + 1, s) for i, s in enumerate(strategie)]
    cfg_ml = ml_mod.config_con_ml(config, {"modelli": {"long": provato}}, [SOGLIA])
    esp = SimpleNamespace(timeframe="M15", profilo=PROFILO, blocchi=blocchi_da_config(cfg_ml))
    ml_bot = {"long": ex.riaddestra(vl_e, provato)}
    numerate = [SimpleNamespace(numero=r["numero"], strategia=s) for r, s in zip(righe, strategie)]
    da = barre[EUR].index[4000]
    w, prove, secondi = ex.finestra_minima({m: export[m] for m in SIMBOLI}, esp, numerate, [provato], da,
                                           os.path.join(radice, "lavoro_finestra"))
    ricerca = os.path.join(radice, "ricerca")
    os.makedirs(ricerca)
    quando = pd.Timestamp("2024-03-01 12:00", tz="UTC")
    dati = ex.componi(config, PROFILO, righe, {"barre": w, "prove": prove, "secondi_per_simbolo": secondi}, 0.005,
                      "rischio fisso", 0.0, ml_bot, "collaudo", quando)
    cartella = ex.scrivi(ricerca, dati, percorso_profilo(PROFILO["profilo"]), quando)
    return SimpleNamespace(barre=barre, config=config, blocchi=blocchi_base, strategie=strategie, righe=righe,
                           provato=provato, ml_bot=ml_bot, esp0=esp, w=w, prove=prove, cartella=cartella, dati=dati,
                           export=export, calc_e=calc_e, numerate=numerate, da=da)


# ------------------------------------------------------------------ decisioni, commento, FinestraML
def _unita(radice: str) -> None:
    print("\nLe parti piccole: decisioni, commento dell'ordine, percentile ML, magic e tipo dell'uscita", flush=True)
    idx = pd.date_range("2024-01-01", periods=40, freq="15min", tz="UTC")
    p = decisioni.PosizioneBot(1, EUR, 1, 7, idx[10], 0.1, 1.1)
    seg = SimpleNamespace(x=1)
    a = decisioni.decidi([p], set(), {1: seg, 2: seg}, {1: 16, 2: 8}, idx, 26)
    b = decisioni.decidi([p], set(), {1: seg}, {1: 16}, idx, 25)
    c = decisioni.decidi([], {2}, {1: seg, 2: seg}, {1: 16, 2: 8}, idx, 20)
    check("1. decidi: chiude quando k − e ≥ N (non prima); la strategia che chiude alla barra non riapre; una "
          "posizione chiusa dopo l'inizio di k conta come aperta alla fine di j",
          [type(x).__name__ for x in a] == ["Chiudi", "Apri"] and a[0].barre == 16 and a[1].numero == 2
          and b == [] and [x.numero for x in c] == [1])
    t = pd.Timestamp("2024-03-05 13:45", tz="UTC")
    check("2. commento «numero|AAAAMMGGhhmm» e ritorno; un commento cambiato dal broker dà None",
          ciclo.commento(3, t) == "3|202403051345" and ciclo.leggi_commento("3|202403051345") == (3, t)
          and ciclo.leggi_commento("cambiato") is None)
    rng = np.random.default_rng(0)
    tutti = rng.choice(400 * 3 * 2, 1500, replace=False)          # 1.500 casi diversi (barra, simbolo, trigger)
    tutti.sort()
    pos, sim, tri = tutti // 6, (tutti % 6) // 2, tutti % 2
    pr = rng.random(1500)
    attesi = ml_mod.percentile_rolling(pr, pos)
    f = FinestraML(SIMBOLI, ["DONCHIAN", "E5"])
    date = pd.Timestamp("2024-01-01", tz="UTC") + pd.to_timedelta(pos * 15, unit="min")
    trovati = []
    for b in np.unique(pos):
        q = np.flatnonzero(pos == b)
        trovati += [f.percentile(pr[i], date[i]) for i in q]
        f.aggiungi([{"data": date[i], "simbolo": SIMBOLI[sim[i]], "trigger": ["DONCHIAN", "E5"][tri[i]],
                     "probabilita": pr[i]} for i in q[::-1]])
    check("3. FinestraML: barra per barra, il percentile è quello di ml.percentile_rolling al bit (ordine per barra, "
          "simbolo e trigger, anche aggiungendo i casi in un altro ordine)",
          np.array_equal(np.asarray(trovati), attesi, equal_nan=True))
    s = Strategia.da_teoria(Teoria(1, "DONCHIAN", (), "X0"), {"DONCHIAN": {}, "X0": {"durata_barre": 16,
                                                                                    "perc_stop": 90, "target": None}})
    s_t = Strategia.da_teoria(Teoria(1, "DONCHIAN", (), "X0"), {"DONCHIAN": {}, "X0": {"durata_barre": 16,
                                                                                      "perc_stop": 90, "target": 50}})
    s_3 = Strategia.da_teoria(Teoria(1, "DONCHIAN", (), "X3"), {"DONCHIAN": {}, "X3": {"durata_barre": 16,
                                                                                      "perc_stop": 90, "target": None}})
    check("4. magic dalle prime 7 cifre dell'id (stesso id, stesso magic, intero positivo sotto 2^28); tipo "
          "dell'uscita «tempo_e_stop» per X0 con lo stop e senza target, il nome del blocco altrimenti",
          ex.magic("4d59d73f883c63cf6ca6") == int("4d59d73", 16) == ex.magic("4d59d73f883c63cf6ca6")
          and 0 < ex.magic("ffffffffffffffffffff") < 2 ** 28 and ex.tipo_uscita(s) == "tempo_e_stop"
          and ex.tipo_uscita(s_t) == "X0" and ex.tipo_uscita(s_3) == "X3")
    t = pd.Timestamp("2024-01-10 05:00", tz="UTC")             # un mercoledì
    idx = pd.date_range("2024-01-01", periods=2000, freq="15min", tz="UTC")
    k = int(idx.searchsorted(pd.Timestamp("2024-01-20 10:00", tz="UTC")))
    check("5. la finestra parte dal lunedì 00:00 UTC più recente con almeno W barre prima della barra nuova",
          lunedi(t) == pd.Timestamp("2024-01-08", tz="UTC") and inizio_finestra(idx, k, 300) == lunedi(idx[k - 300])
          and (k - idx.searchsorted(inizio_finestra(idx, k, 300))) >= 300
          and errore(lambda: inizio_finestra(idx, 10, 300), ValueError))


# ------------------------------------------------------------------ decisione 7
def _codice(radice: str) -> None:
    print("\nIl codice (decisione 7): il bot non parte se è cambiato qualcosa fuori da bot/, docs/, notebook e collaudi",
          flush=True)
    repo = os.path.join(radice, "repo")
    os.makedirs(os.path.join(repo, "engine"))
    os.makedirs(os.path.join(repo, "bot"))
    os.makedirs(os.path.join(repo, "docs"))

    def git(*a):
        return subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True)

    for f, testo in (("engine/x.py", "a = 1\n"), ("bot/y.py", "b = 1\n"), ("docs/z.md", "z\n"),
                     ("Notebook.ipynb", "{}\n"), ("entry_long.py", "c = 1\n"), ("test_a.py", "t = 1\n"),
                     ("suite_rapida.py", "s = 1\n"), ("engine/test_b.py", "e = 1\n")):
        with open(os.path.join(repo, f), "w", encoding="utf-8") as h:
            h.write(testo)
    git("init", "-q")
    git("-c", "user.email=collaudo@example.com", "-c", "user.name=collaudo", "add", ".")
    git("-c", "user.email=collaudo@example.com", "-c", "user.name=collaudo", "commit", "-q", "-m", "primo")
    commit = git("rev-parse", "HEAD").stdout.strip()
    for f in ("bot/y.py", "docs/z.md", "Notebook.ipynb", "test_a.py", "suite_rapida.py"):
        with open(os.path.join(repo, f), "a", encoding="utf-8") as h:
            h.write("# cambiato\n")
    with open(os.path.join(repo, "bot", "nuovo.py"), "w", encoding="utf-8") as h:
        h.write("x = 2\n")
    ammessi = ciclo.file_cambiati(commit, repo)
    avviso_prima = ciclo.avviso_non_salvati(repo)
    with open(os.path.join(repo, "entry_long.py"), "a", encoding="utf-8") as h:
        h.write("c = 2\n")
    for f in ("x.py", "test_b.py"):
        with open(os.path.join(repo, "engine", f), "a", encoding="utf-8") as h:
            h.write("a = 2\n")
    vietati = ciclo.file_cambiati(commit, repo)
    check("6. modifiche non salvate in bot/, docs/, nei notebook e nei collaudi ammesse; un file in engine/ o nella radice cambiato "
          "(anche senza commit) ferma il bot con l'elenco dei file e il commit; commit sconosciuto o mancante: si ferma",
          ammessi == [] and sorted(vietati) == ["engine/test_b.py", "engine/x.py", "entry_long.py"]
          and errore(lambda: ciclo.controlla_codice(commit, repo), ciclo.CodiceDiverso,
                     ("engine/x.py", "entry_long.py", commit, "non parte"))
          and errore(lambda: ciclo.controlla_codice("0" * 40, repo), ciclo.CodiceDiverso, ("git",))
          and errore(lambda: ciclo.controlla_codice("sconosciuto", repo), ciclo.CodiceDiverso),
          f"ammessi {ammessi}, vietati {vietati}")
    avviso = ciclo.avviso_non_salvati(repo)
    check("6b. la cella 10 avvisa delle modifiche non salvate fuori da bot/, docs/ e dai notebook (stessa regola), "
          "con l'elenco dei file; nessun avviso per quelle in bot/, docs/ e nei notebook",
          avviso_prima is None and avviso is not None and "engine/x.py" in avviso and "entry_long.py" in avviso
          and "bot/y.py" not in avviso, f"{avviso}")


# ------------------------------------------------------------------ l'esportazione
def _esportazione(radice: str, mondo) -> None:
    print("\nLa cartella esportata (cella 10) riletta dal bot", flush=True)
    esp = esm.leggi(mondo.cartella)
    d = mondo.dati
    check("7. bot.json riletto: stesse strategie (id, magic, lato, durata), rischio, leva massima di ogni simbolo, "
          "profilo copiato, tipo dell'uscita in ogni strategia",
          [s.id_strategia for s in esp.strategie] == [r["id_strategia"] for r in mondo.righe]
          and [s.magic for s in esp.strategie] == [ex.magic(r["id_strategia"]) for r in mondo.righe]
          and [s.durata for s in esp.strategie] == [16, 8, 16, 16] and esp.rischio == 0.005
          and esp.leva == {EUR: 30.0, JPY: 30.0, GER: 20.0} and esp.simboli_cambio == []
          and all(s["uscita"]["tipo"] == "tempo_e_stop" for s in d["strategie"])
          and os.path.exists(os.path.join(mondo.cartella, "PEPPERSTONE_RAZOR.json"))
          and os.path.basename(mondo.cartella) == "bot_20240301_1200_1-2-3-4")
    info = d["ml"]["long"]
    vl_e = _vl(mondo.calc_e, list(mondo.blocchi.values()))
    c = ml_mod.casi(vl_e, info["modello"]["trigger"], 1, 16)
    fuori = c.iloc[-500:]
    primo = fuori["data"].iloc[0]
    chiusi = ex._chiusi_prima(c.iloc[:-500], primo)
    check("8. ML (decisione 3): fuori gli ultimi 500 casi del lato, nessuno fra quelli di addestramento; ogni caso di "
          "addestramento ha l'uscita prima del primo dei 500; il modello riaddestrato è nel file con l'avviso",
          len(info["tenuti_fuori"]) == 500 and info["addestramento"]["casi"] == len(chiusi)
          and pd.DatetimeIndex(chiusi["data_uscita"]).max() < primo
          and pd.Timestamp(info["tenuti_fuori"][0]["data"]) == primo
          and info["avviso"] == "modello riaddestrato, non è quello provato in cassaforte"
          and info["impronta_provato"] == mondo.provato["impronta"]
          and info["modello"]["impronta"] != mondo.provato["impronta"])
    rifatto = ex.addestra_prima_di(vl_e, mondo.provato, mondo.barre[EUR].index[3000])
    check("9. lo stesso modello addestrato due volte sugli stessi casi è identico al testo (la strada della cella 6)",
          rifatto["testo"] == mondo.provato["testo"])
    rotto = os.path.join(radice, "rotto")
    shutil.copytree(mondo.cartella, rotto)
    with open(os.path.join(rotto, ex.FILE_BOT), encoding="utf-8") as f:
        dd = json.load(f)
    dd["strategie"][2]["uscita"]["tipo"] = "X3"
    with open(os.path.join(rotto, ex.FILE_BOT), "w", encoding="utf-8") as f:
        json.dump(dd, f)
    check("10. un tipo d'uscita che il bot non conosce: il bot non parte e dice quale, e di quale strategia",
          errore(lambda: esm.leggi(rotto), esm.EsportazioneNonValida, ("strategia 3", "«X3»", "non parte")))
    check("11. una cartella senza bot.json si ferma con un messaggio chiaro",
          errore(lambda: esm.leggi(os.path.join(radice, "non_c_e")), esm.EsportazioneNonValida, ("bot.json",)))


# ------------------------------------------------------------------ collaudo 1
def _finestra(radice: str, mondo) -> None:
    print("\nCollaudo 1 · la finestra è lo storico intero", flush=True)
    check("12. la finestra misurata è identica allo storico intero su ogni barra dalla selezione alla fine (segnali, "
          "stop, ATR, trigger, filtri, colonne di flusso e le 27 colonne continue del modello ML) e una finestra più corta "
          "no",
          mondo.prove[-1]["identica"] and all(not p["identica"] for p in mondo.prove[:-1])
          and mondo.prove[-1]["finestra (barre)"] == (mondo.w if mondo.w is not None else "storico intero"),
          f"finestra {mondo.w}, prove {[(p['finestra (barre)'], p['identica'], p['cosa non torna']) for p in mondo.prove]}")
    # docs/107 §5 punto 7: la probabilità, con il modello esportato
    esp = esm.leggi(mondo.cartella)
    info = esp.ml["long"]
    uguali, casi, uno = True, 0, 0
    for m in SIMBOLI:
        raw = mondo.export[m]
        tutti = mondo.calc_e[m].casi_ml(info, mondo.da).set_index(["data", "trigger"])["probabilita"]
        for k in (4300, 4700, 5100, len(raw) - 1):
            inizio = inizio_finestra(raw.index, k, mondo.w, raw.index[0])
            pezzo = raw.loc[inizio: raw.index[k]]
            calc = Calcolo(esp, m, pezzo, os.path.join(radice, "prob"),
                           pezzo_cambio(mondo.barre[EUR], pezzo) if m == GER else None)
            uno += int(len(pezzo) < k + 1)
            c = calc.casi_ml(info, raw.index[k - 200], raw.index[k - 1]).set_index(["data", "trigger"])["probabilita"]
            casi += len(c)
            uguali &= len(c) > 0 and np.array_equal(c.to_numpy(), tutti.reindex(c.index).to_numpy())
    check("12b. (docs/107) la probabilità del modello calcolata sulla finestra del bot è quella dello storico intero, al bit",
          uguali and "mossa_480" in info["modello"]["testo"] and (uno > 0 or mondo.w is None),
          f"{casi} casi, {uno} finestre più corte dello storico")


# ------------------------------------------------------------------ collaudo 2
def _lookahead(radice: str, mondo) -> None:
    print("\nCollaudo 2 · lookahead", flush=True)
    rng = np.random.default_rng(3)
    ok, quante = True, 0
    for m in SIMBOLI:
        raw = mondo.barre[m]
        for t in (4300, 5100, 6800):
            fino = t + 40
            vero = raw.iloc[t - 3000: fino]
            finto = vero.copy()
            dopo = finto.index > raw.index[t]
            fattore = np.exp(np.cumsum(rng.normal(0, 0.01, int(dopo.sum()))))
            for c in ("Open", "High", "Low", "Close"):
                finto.loc[dopo, c] = (finto.loc[dopo, c] * fattore).round(specifiche(m, PROFILO)["cifre"])
            finto.loc[dopo, "Volume"] = rng.uniform(1, 9000, int(dopo.sum()))
            k = raw.index[t + 1]                       # la barra in corso: solo l'Open, poi a caso
            finto.loc[k, ["High", "Low", "Close"]] = finto.loc[k, "Open"]
            cambio = pezzo_cambio(mondo.barre[EUR], vero) if m == GER else None
            a = Calcolo(mondo.esp0, m, vero, os.path.join(radice, "look_a"), cambio)
            b = Calcolo(mondo.esp0, m, finto, os.path.join(radice, "look_b"), cambio)
            ia = ex.ingredienti(a, mondo.numerate, [mondo.provato])
            ib = ex.ingredienti(b, mondo.numerate, [mondo.provato])
            j = a.posizione(raw.index[t])
            for nome, (x, scarto) in ia.items():
                y = ib[nome][0]
                if ex.diverse(np.asarray(x)[: j + 1 + scarto], np.asarray(y)[: j + 1 + scarto]).any():
                    ok = False
            quante += 1
    check("13. cambiando a caso le barre dopo t (anche la barra in corso), segnali, stop, ATR e ingredienti ML fino a t "
          "(lo stop fino alla barra d'ingresso) non cambiano", ok, f"{quante} prove su 3 simboli")


# ------------------------------------------------------------------ collaudo 3 e 4
def _riferimento(mondo, esp) -> dict:
    """I trade del motore sullo storico intero dall'avvio del bot: Valutatore.trade, con i sì/no ML fatti con
    ml.casi sullo storico intero, il modello riaddestrato e ml.percentile_rolling dai 500 casi tenuti fuori."""
    calc = _calcoli(mondo.esp0, mondo.barre, os.path.join(mondo.radice, "riferimento"))
    vl = _vl(calc, esp.blocchi)
    info = mondo.dati["ml"]["long"]
    c = ml_mod.casi(vl, info["modello"]["trigger"], 1, 16)
    X, _ = ml_mod.feature(vl, c, info["modello"]["filtri"], info["modello"]["trigger"])
    c["probabilita"] = ml_mod.probabilita(info["modello"]["testo"], X)
    primo = pd.Timestamp(info["tenuti_fuori"][0]["data"])
    da = int(np.flatnonzero(pd.DatetimeIndex(c["data"]) >= primo)[0])
    c = c.iloc[da:].reset_index(drop=True)
    c["percentile"] = ml_mod.percentile_rolling(c["probabilita"].to_numpy(), c["pos"].to_numpy())
    sb_ml = next(s for s in esp.strategie if s.ml)
    t_avvio = mondo.barre[EUR].index[AVVIO]
    out = []
    for m in SIMBOLI:
        maschera = np.zeros(len(calc[m].df), dtype=bool)
        x = c[(c["moneta"] == m) & (c["percentile"] >= SOGLIA)]
        maschera[x["barra"].to_numpy(dtype=int)] = True
        maschera.flags.writeable = False
        calc[m].cache.segnali_ml[ml_mod.chiave(sb_ml.strategia)] = maschera
        v = Valutatore(esp.blocchi, calc[m].cache, calc[m].costi, inizio=int(calc[m].indice.searchsorted(t_avvio)))
        out += [trade_motore(v, sb, m) for sb in esp.strategie]
    return {"trade": pd.concat(out, ignore_index=True), "casi": c, "calc": calc}


def _trade(radice: str, mondo) -> None:
    print("\nCollaudi 3 e 4 · trade identici al motore, con il broker finto; il ML barra per barra", flush=True)
    mondo.radice = radice
    esp = esm.leggi(mondo.cartella)
    esp.finestra = mondo.w
    t_avvio = mondo.barre[EUR].index[AVVIO]
    broker = BrokerFinto(mondo.barre, {}, SALDO)
    broker.vai(t_avvio)
    calcolo = CalcoloSettimanale(esp, mondo.barre, os.path.join(radice, "settimane"))
    bot = bot_finto(esp, broker, calcolo)
    bot.avvio()
    rif = _riferimento(mondo, esp)
    f = bot.ml["long"]
    ultimo = pd.Timestamp(mondo.dati["ml"]["long"]["tenuti_fuori"][-1]["data"])
    recuperati = pd.read_csv(os.path.join(mondo.cartella, ciclo.FILE_CASI), float_precision="round_trip")
    attesi = rif["casi"][(pd.DatetimeIndex(rif["casi"]["data"]) > ultimo)
                         & (pd.DatetimeIndex(rif["casi"]["data"]) < t_avvio)]
    check("14. (collaudo 4) all'avvio la finestra del percentile ha i 500 casi tenuti fuori; i casi fra la fine dei dati "
          "esportati e l'avvio, rifatti dal bot, sono quelli di ml.casi sulle stesse barre (data, simbolo, trigger, "
          "probabilità al bit); il primo trigger dopo ha già il percentile",
          len(recuperati) == len(attesi) > 0
          and list(pd.DatetimeIndex(pd.to_datetime(recuperati["data"], utc=True))) == list(pd.DatetimeIndex(attesi["data"]))
          and list(recuperati["simbolo"]) == list(attesi["moneta"]) and list(recuperati["trigger"]) == list(attesi["trigger"])
          and np.array_equal(recuperati["probabilita"].to_numpy(dtype=float), attesi["probabilita"].to_numpy(dtype=float))
          and np.isfinite(f.percentile(0.5, t_avvio)),
          f"{len(recuperati)} casi recuperati, {len(attesi)} attesi")
    di_nuovo = bot_finto(esp, broker, calcolo)
    di_nuovo._recupera_ml()
    g = di_nuovo.ml["long"]
    check("14b. (collaudo 4) un bot riavviato rilegge i casi salvati in casi_ml.csv: la finestra del percentile è "
          "identica al bit (stessi casi, stesse probabilità)",
          g.chiavi == f.chiavi and np.array_equal(np.asarray(g.prob).view(np.int64), np.asarray(f.prob).view(np.int64)),
          f"{len(g)} casi")
    t1 = time.perf_counter()
    rigioca(esp, mondo.barre, t_avvio, mondo.cartella, calcolo, broker=broker, bot=bot)
    secondi = time.perf_counter() - t1
    tb = trade_bot(broker, esp)
    ok, testo = uguali_trade(tb[["numero", "simbolo", "lato", "ingresso", "uscita", "prezzo_in", "prezzo_out"]],
                             rif["trade"])
    per = tb.groupby("numero").size().to_dict()
    check("15. (collaudo 3) il bot barra per barra con il broker finto: ingressi, uscite, lati e prezzi identici a "
          "Valutatore.trade per le 4 strategie (ML compresa) e i 3 simboli; netto identico (stessi trade, stessi costi)",
          ok and set(per) == {1, 2, 3, 4}, f"{testo}; per strategia {per}; {secondi:.0f} s, {calcolo.calcoli} calcoli")
    errori = [r for r in bot.log.righe if "[ERRORE]" in r]
    check("16. nessun [ERRORE] nel log; ogni ingresso ha la sua riga [ENTRY] e ogni chiusura a N barre la sua [EXIT]",
          not errori and sum("[ENTRY]" in r for r in bot.log.righe) == len(broker.storia)
          and sum("[EXIT]" in r for r in bot.log.righe) == int((tb["motivo"] == "tempo").sum()),
          f"{errori[:2]}")
    mondo.bot, mondo.broker, mondo.tb, mondo.rif, mondo.esp = bot, broker, tb, rif, esp
    # un tratto breve con il calcolo vero del bot: la finestra scaricata a ogni barra, con la barra in corso a metà
    fine_tratto = mondo.barre[EUR].index[AVVIO + 30]
    esp2 = esm.leggi(mondo.cartella)
    esp2.finestra = mondo.w
    cartella2 = os.path.join(radice, "vero")
    shutil.copytree(mondo.cartella, cartella2, ignore=shutil.ignore_patterns("casi_ml.csv", "registro_*", "log"))
    esp2.cartella = cartella2
    b2 = BrokerFinto(mondo.barre, {}, SALDO)
    b2.vai(t_avvio)
    bot2 = bot_finto(esp2, b2, None)
    bot2.avvio()
    rigioca(esp2, mondo.barre, t_avvio, cartella2, None, broker=b2, bot=bot2, a=fine_tratto)
    attesi_ordini = [o for o in broker.ordini if o[-1] <= fine_tratto]
    segnali_veri = [r.split(" UTC [")[1] for r in bot2.log.righe if "[SEGNALE]" in r]
    segnali_sett = [r.split(" UTC [")[1] for r in bot.log.righe if "[SEGNALE]" in r
                    and pd.Timestamp(r[:19], tz="UTC") <= fine_tratto]
    check("17. su 30 barre il calcolo vero del bot (finestra scaricata a ogni barra, barra in corso a metà) dà gli "
          "stessi segnali e gli stessi ordini del calcolo per settimana",
          b2.ordini == attesi_ordini and segnali_veri == segnali_sett and len(segnali_veri) > 0,
          f"{len(b2.ordini)} ordini, {len(segnali_veri)} segnali")


# ------------------------------------------------------------------ collaudo 5
def _lotti(radice: str, mondo) -> None:
    print("\nCollaudo 5 · i lotti del MM", flush=True)
    rng = np.random.default_rng(5)
    ok = True
    for _ in range(300):
        m = SIMBOLI[int(rng.integers(0, 3))]
        spec = specifiche(m, PROFILO)
        close = PREZZI[m] * rng.uniform(0.9, 1.1)
        s = SimpleNamespace(frazione_stop=rng.uniform(0.001, 0.02), close=close, atr=close * rng.uniform(0.002, 0.02),
                            spread_pips=rng.uniform(0, 3), commissione_pips=rng.uniform(0, 0.5),
                            commissione_pct=rng.uniform(0, 0.0005), dollari=(1 / close if m == JPY else (1.09 if m == GER else 1.0)))
        saldo, f, leva, aperto = rng.uniform(50, 1e6), rng.choice([0.0025, 0.005, 0.01]), rng.choice([2.0, 20.0, 30.0]), \
            rng.uniform(0, 5e5)
        for modello in ("rischio fisso", "volatilità"):
            lt, esito, d = lt_mod.lotti(saldo, f, s, spec, modello, leva, aperto)
            pip = spec["pip"]
            r = (s.atr / pip if modello == "volatilità" else
                 s.frazione_stop * close / pip + 2 * s.commissione_pct * close / pip + 2 * s.commissione_pips
                 + s.spread_pips)
            atteso = lotti_rischio_fisso(saldo, f, r, spec["contratto"] * pip * s.dollari,
                                         {**spec["lotti"], "leva": leva}, spec["contratto"] * close * s.dollari, aperto)
            ok &= (lt, esito) == atteso and abs(d["rischio_pips"] - r) <= 1e-9 * max(1.0, r)
    check("18. i lotti del bot sono quelli di money_management.lotti_rischio_fisso (passo, minimo, massimo, tetto della "
          "leva con le posizioni aperte), con il rischio del MM (stop + costi, o l'ATR con «volatilità»)", bool(ok),
          "600 casi")
    # un conto piccolo: ogni ingresso è sotto il lotto minimo
    esp = esm.leggi(mondo.cartella)
    esp.finestra = mondo.w
    cartella = os.path.join(radice, "piccolo")
    shutil.copytree(mondo.cartella, cartella, ignore=shutil.ignore_patterns("casi_ml.csv", "registro_*", "log"))
    esp.cartella = cartella
    b = BrokerFinto(mondo.barre, {}, 1.0)
    t_avvio = mondo.barre[EUR].index[AVVIO]
    b.vai(t_avvio)
    bot = bot_finto(esp, b, CalcoloSettimanale(esp, mondo.barre, os.path.join(radice, "settimane_piccolo")))
    bot.avvio()
    rigioca(esp, mondo.barre, t_avvio, cartella, bot.calcolo, broker=b, bot=bot, a=mondo.barre[EUR].index[AVVIO + 200])
    skip = [r for r in bot.log.righe if "[SKIP]" in r]
    righe = reg.leggi(os.path.join(cartella, reg.FILE))
    check("19. con un saldo di 1 $ ogni ingresso salta (sotto il lotto minimo): nessun ordine, una riga [SKIP] per "
          "segnale e la riga nel registro con l'esito e le colonne del broker vuote",
          not b.ordini and len(skip) > 0 and all("sotto il lotto minimo" in r for r in skip)
          and len(righe) > 0 and set(righe["esito"]) == {"saltato: sotto il lotto minimo"}
          and (righe["prezzo_ingresso"] == "").all() and (righe["prezzo_ingresso_teorico"] != "").all(),
          f"{len(skip)} skip, {len(righe)} righe")


# ------------------------------------------------------------------ collaudo 6
def _riavvio(radice: str, mondo) -> None:
    print("\nCollaudo 6 · riavvio con posizioni aperte", flush=True)
    esp = esm.leggi(mondo.cartella)
    esp.finestra = mondo.w
    cartella = os.path.join(radice, "riavvio")
    shutil.copytree(mondo.cartella, cartella, ignore=shutil.ignore_patterns("casi_ml.csv", "registro_*", "log"))
    esp.cartella = cartella
    idx = mondo.barre[EUR].index
    b = BrokerFinto(mondo.barre, {}, SALDO)
    t = idx[AVVIO + 100]
    b.vai(t)
    s1, s2 = esp.per_numero()[1], esp.per_numero()[2]
    e1, e2 = idx[AVVIO + 100 - 5], idx[AVVIO + 100 - 10]
    b.aperte = {101: Posizione(101, EUR, 1, 0.1, 1.1, 0.0, s1.magic, ciclo.commento(1, e1), e1),
                102: Posizione(102, JPY, -1, 0.1, 150.0, 1e9, s2.magic, "commento cambiato",
                               e2 + pd.Timedelta(minutes=3)),
                103: Posizione(103, EUR, 1, 0.1, 1.1, 0.0, 999, "a mano", e1),
                104: Posizione(104, JPY, 1, 0.2, 150.0, 0.0, esp.per_numero()[4].magic,
                               ciclo.commento(4, idx[AVVIO + 97]), idx[AVVIO + 97])}
    b.storia = dict(b.aperte)
    b.prossimo = 200
    bot = bot_finto(esp, b, CalcoloSettimanale(esp, mondo.barre, os.path.join(radice, "settimane_riavvio")))
    bot.avvio()
    dopo_avvio = set(b.aperte)
    nozionale = dict(bot.nozionale)
    righe = bot.log.righe[:]
    rigioca(esp, mondo.barre, t, cartella, bot.calcolo, broker=b, bot=bot, a=idx[AVVIO + 140])
    c1 = b.chiuse.get(101)
    check("20. al riavvio il bot ritrova le sue posizioni (magic, barra dal commento; dall'ora d'apertura se il commento "
          "è cambiato), chiude subito quella già oltre le N barre, non tocca quella con un magic che non conosce, "
          "chiude l'altra esattamente all'N-esima barra (k − e = N); il nozionale per la leva in dollari (USDJPY: "
          "÷ il cambio)",
          102 not in dopo_avvio and b.chiuse[102].motivo == "tempo" and 101 in dopo_avvio and 103 in b.aperte
          and c1 is not None and c1.ora_uscita == idx[AVVIO + 100 - 5 + 16] and c1.motivo == "tempo"
          and any("commento cambiato" in r and "dall'ora d'apertura" in r for r in righe)
          and any("magic 999" in r and "non si tocca" in r for r in righe)
          and nozionale == {101: 0.1 * 100000.0 * 1.1 * 1.0,
                            104: 0.2 * 100000.0 * 150.0 * (1.0 / float(mondo.barre[JPY]["Close"].iloc[AVVIO + 99]))},
          f"chiusura di 101: {c1.ora_uscita if c1 else None}; nozionale {nozionale}")


# ------------------------------------------------------------------ collaudo 7
def _registro(radice: str, mondo) -> None:
    print("\nCollaudo 7 · il registro dei trade", flush=True)
    percorso = os.path.join(mondo.cartella, reg.FILE)
    righe = reg.leggi(percorso)
    broker = mondo.broker
    fine = mondo.barre[EUR].index[-1]
    idx = {m: mondo.barre[m].index for m in SIMBOLI}
    durate = {s.numero: s.durata for s in mondo.esp.strategie}
    attese = 0
    for ticket, p in broker.storia.items():
        n = mondo.esp.per_magic()[p.magic].numero
        e = int(idx[p.simbolo].searchsorted(p.ora))
        if e + durate[n] <= len(idx[p.simbolo]) - 1 and ticket in broker.chiuse:
            attese += 1
    con_ticket = righe[righe["ticket"] != ""]
    uguali = ((con_ticket["prezzo_ingresso_teorico"].astype(float) == con_ticket["prezzo_ingresso"].astype(float))
              & (con_ticket["prezzo_uscita_teorico"].astype(float) == con_ticket["prezzo_uscita"].astype(float))
              & (con_ticket["barra_uscita_teorica"] == con_ticket["ora_uscita"]))
    check("21. una riga per trade arrivato a N barre, con le colonne del registro; il teorico (il trade del motore per "
          "quel segnale, da solo) è il trade del broker finto: stessi prezzi e stessa barra d'uscita",
          list(righe.columns) == reg.COLONNE and len(righe) == attese == len(con_ticket) and bool(uguali.all())
          and set(con_ticket["motivo"]) <= {"tempo", "stop"}
          and (con_ticket["motivo"] == con_ticket["motivo_teorico"]).all(),
          f"{len(righe)} righe, {attese} attese, fine {fine:%d/%m}")
    with open(percorso, "rb") as f:
        prima = f.read()
    reg.aggiungi(percorso, {**righe.iloc[0].to_dict(), "esito": "riga in più"})
    with open(percorso, "rb") as f:
        dopo = f.read()
    check("22. il registro si scrive solo in aggiunta: una riga nuova va in fondo e il resto resta identico al byte",
          dopo.startswith(prima) and dopo.count(b"\n") == prima.count(b"\n") + 1)
    attesa = os.path.join(mondo.cartella, ciclo.FILE_ATTESA)
    with open(attesa, encoding="utf-8") as f:
        aperte = json.load(f)
    check("23. i trade non ancora a N barre (o aperti alla fine dei dati) restano in attesa nel file, per un riavvio",
          len(aperte) == len(broker.storia) - attese, f"{len(aperte)} in attesa")



# ------------------------------------------------------------------ la barra rifatta dopo un errore
def _rifacimento(radice: str, mondo) -> None:
    print("\nLa barra rifatta dopo un errore: un solo ordine", flush=True)
    esp = esm.leggi(mondo.cartella)
    esp.finestra = mondo.w
    cartella = os.path.join(radice, "rifacimento")
    shutil.copytree(mondo.cartella, cartella, ignore=shutil.ignore_patterns("casi_ml.csv", "registro_*", "log"))
    esp.cartella = cartella
    idx = mondo.barre[EUR].index
    t_avvio, fine = idx[AVVIO], idx[AVVIO + 200]
    b = BrokerFinto(mondo.barre, {}, SALDO)
    b.vai(t_avvio)
    bot = bot_finto(esp, b, CalcoloSettimanale(esp, mondo.barre, os.path.join(radice, "settimane_rifacimento")))
    bot.avvio()
    # il primo tentativo di ogni barra si ferma alla fine, dopo i casi ML, le chiusure e gli ingressi già fatti
    vero, fallite = bot._registra, []

    def registra_che_sbaglia(calc, simbolo, k):
        chiave = (simbolo, calc.indice[k])
        if chiave not in fallite:
            fallite.append(chiave)
            raise RuntimeError("errore finto dopo gli ordini")
        return vero(calc, simbolo, k)

    bot._registra = registra_che_sbaglia
    tempi = sorted(set().union(*[pd.DatetimeIndex(mondo.barre[m].index) for m in SIMBOLI]))
    tempi = [t for t in tempi if t_avvio < t <= fine]
    for t in tempi:
        b.vai(t)
        bot.giro()                     # il primo tentativo: errore dopo gli ordini
        bot.giro()                     # il giro dopo: la stessa barra rifatta
        b.gioca(t)
    attesi = [o for o in mondo.broker.ordini if t_avvio < o[-1] <= fine]
    ingressi = [o for o in b.ordini if o[0] == "apri"]
    errori = [r for r in bot.log.righe if "[ERRORE]" in r]
    casi = pd.read_csv(os.path.join(cartella, ciclo.FILE_CASI), float_precision="round_trip")
    casi_rif = pd.read_csv(os.path.join(mondo.cartella, ciclo.FILE_CASI), float_precision="round_trip")
    casi_rif = casi_rif[pd.DatetimeIndex(pd.to_datetime(casi_rif["data"], utc=True)) < fine].reset_index(drop=True)
    check("24. un errore dopo gli ordini della barra: la barra non si salta, il giro dopo la rifà e non apre né chiude "
          "due volte (un solo ordine per ingresso): ordini identici al bot senza errori; i casi ML non si doppiano; "
          "una riga [ERRORE] per tentativo fallito, con il numero del tentativo",
          b.ordini == attesi and len(ingressi) > 0
          and len({(o[4], o[5]) for o in ingressi}) == len(ingressi)
          and len(errori) == len(fallite) and all("tentativo 1" in r and "si riprova" in r for r in errori)
          and sum("[LOOP]" in r for r in bot.log.righe) == len(fallite)
          and casi.equals(casi_rif) and all(v is None for v in bot.in_corso.values()),
          f"{len(fallite)} barre fallite una volta, {len(ingressi)} ingressi, {len(b.ordini)} ordini, "
          f"{len(attesi)} attesi, {len(casi)} casi ML")
    # una barra che non riesce mai: arriva la barra dopo, la barra si lascia e si lavora la nuova
    t1, t2 = idx[AVVIO + 201], idx[AVVIO + 202]
    bot._registra = lambda calc, simbolo, k: (_ for _ in ()).throw(RuntimeError("errore finto")) \
        if (simbolo == EUR and calc.indice[k] == t1) else vero(calc, simbolo, k)
    prima = len(bot.log.righe)
    b.vai(t1)
    bot.giro()
    bot.giro()
    b.gioca(t1)
    b.vai(t2)
    bot.giro()
    nuove = bot.log.righe[prima:]
    lasciata = [r for r in nuove if "lasciata" in r]
    check("24b. una barra che non riesce: [ERRORE] a ogni tentativo; quando arriva la barra dopo, la barra si lascia "
          "(riga [ERRORE]) e si lavora la nuova",
          sum("[ERRORE]" in r and f"{t1:%d/%m/%Y %H:%M}" in r and "tentativo" in r for r in nuove) == 2
          and len(lasciata) == 1 and "2 tentativi" in lasciata[0]
          and any("[LOOP]" in r and "EURUSD" in r and f"{t2:%d/%m/%Y %H:%M}" in r for r in nuove)
          and bot.in_corso[EUR] is None, f"{lasciata}")
    # il collegamento cade dopo che l'ordine è passato: il tentativo dopo trova la posizione e non riapre
    cartella = os.path.join(radice, "rifacimento_ordine")
    shutil.copytree(mondo.cartella, cartella, ignore=shutil.ignore_patterns("casi_ml.csv", "registro_*", "log"))
    esp.cartella = cartella
    b = BrokerCheCade(mondo.barre, {}, SALDO)
    b.vai(t_avvio)
    bot = bot_finto(esp, b, CalcoloSettimanale(esp, mondo.barre, os.path.join(radice, "settimane_rifacimento")))
    bot.avvio()
    for t in tempi:
        b.vai(t)
        b.cade = True                  # il primo ordine di ogni barra: passa, poi il collegamento cade
        bot.giro()
        bot.giro()
        b.gioca(t)
    ritrovati = [r for r in bot.log.righe if "non si rifà" in r]
    attesa = {(a["numero"], a["simbolo"], pd.Timestamp(a["barra_ingresso"])) for a in bot.attesa}
    check("24c. il collegamento cade subito dopo un ordine passato: il tentativo dopo trova la posizione (magic e "
          "commento della barra), la tiene e non manda un secondo ordine; ordini identici al bot senza errori",
          b.ordini == attesi and len(ritrovati) == b.cadute > 0 and len(attesa) == len(bot.attesa),
          f"{b.cadute} cadute, {len(ritrovati)} posizioni ritrovate, {len(b.ordini)} ordini, {len(attesi)} attesi")


class BrokerCheCade(BrokerFinto):
    """Il broker finto che, con `cade`, riempie l'ordine e poi alza un errore (il collegamento caduto)."""
    cade, cadute = False, 0

    def apri(self, *a, **k):
        e = super().apri(*a, **k)
        if self.cade and e.ok:
            self.cade = False
            self.cadute += 1
            raise ConnectionError("collegamento caduto dopo l'ordine (collaudo)")
        return e


# ------------------------------------------------------------------ più bot sullo stesso conto (docs/104 §3)
def _esporta_con(radice: str, mondo, nome: str, numeri: tuple) -> str:
    """Una cartella esportata con solo le strategie `numeri` (senza ML)."""
    cartella = os.path.join(radice, nome)
    shutil.copytree(mondo.cartella, cartella, ignore=shutil.ignore_patterns("casi_ml.csv", "registro_*", "log", "dati"))
    percorso = os.path.join(cartella, "bot.json")
    with open(percorso, encoding="utf-8") as f:
        d = json.load(f)
    d["strategie"], d["ml"] = [s for s in d["strategie"] if s["numero"] in numeri], {}
    with open(percorso, "w", encoding="utf-8") as f:
        json.dump(d, f)
    return cartella


def _piu_bot(radice: str, mondo) -> None:
    print("\nPiù bot, collaudo 1 · tre bot sullo stesso conto, che partono e si fermano in momenti diversi", flush=True)
    comune, idx = os.path.join(radice, "attivi"), mondo.barre[EUR].index
    b = BrokerFinto(mondo.barre, {EUR: 100_000.0, JPY: 700.0, GER: 1.0}, 1_000_000.0)
    # nome: (strategia, barra d'avvio, barra di fine, come si ferma)
    piano = {"bot_A": (1, 0, 900, "resta"), "bot_B": (2, 200, 600, "chiuso"), "bot_C": (3, 400, 750, "crash")}
    vivi, calcolo, chi, conti, chiusure = {}, None, [None], [], []
    vera_lotti, vera_chiudi = lt_mod.lotti, b.chiudi

    def lotti_spia(capitale, rischio, segnale, spec, modello, leva, aperto):
        esito = vera_lotti(capitale, rischio, segnale, spec, modello, leva, aperto)
        magic = vivi[chi[0]].esp.strategie[0].magic
        mio = sum(p.lotti for p in b.aperte.values() if p.magic == magic)
        d = esito[2]
        rifatto = lotti_rischio_fisso(b.saldo() / len(vivi), rischio, d["rischio_pips"], d["valore_pip_lotto"],
                                      d["limiti"], d["nozionale_lotto"], aperto)
        conti.append((chi[0], len(vivi), capitale == b.saldo() / len(vivi), esito[:2] == rifatto, (aperto > 0) == (mio > 0)))
        return esito

    def chiudi_spia(p):
        chiusure.append((vivi[chi[0]].esp.strategie[0].magic, p.magic))
        return vera_chiudi(p)

    lt_mod.lotti, b.chiudi, log, bot_fermi = lotti_spia, chiudi_spia, {}, {}
    try:
        for i in range(0, 901):
            t = idx[AVVIO + i]
            b.vai(t)
            for x in vivi.values():                      # nella realtà ogni minuto; qui una barra è un passo solo
                x.attivi.aggiorna()
            for nome, (numero, da, a, fine) in piano.items():
                if i == da:
                    esp = esm.leggi(_esporta_con(radice, mondo, nome, (numero,)))
                    esp.finestra = mondo.w
                    calcolo = calcolo or CalcoloSettimanale(esp, mondo.barre, os.path.join(radice, "settimane_tre"))
                    vivi[nome] = bot_finto(esp, b, calcolo, comune)
                    vivi[nome].attivi.entra()
                    chi[0] = nome
                    vivi[nome].avvio()
                    log[nome] = vivi[nome].log
                elif i == a and fine != "resta":
                    bot_fermi[nome] = vivi.pop(nome)
                    if fine == "chiuso":
                        bot_fermi[nome].attivi.esci()
                    else:                                # il crash: Windows apre il lucchetto, il file resta
                        bot_fermi[nome].attivi.lucchetto.close()
            for nome, x in vivi.items():
                chi[0] = nome
                x.giro()
            b.gioca(t)
    finally:
        lt_mod.lotti = vera_lotti
        for x in vivi.values():
            x.attivi.esci()
    per_n = {n: sum(c[1] == n for c in conti) for n in (1, 2, 3)}
    errori = [r for x in log.values() for r in x.righe if "[ERRORE]" in r]
    check("25. a ogni ingresso n è il numero dei bot attivi in quel momento, il capitale è saldo ÷ n e i lotti sono "
          "lotti_rischio_fisso su quel capitale, con il nozionale delle sole posizioni del bot",
          all(per_n.values()) and {c[0] for c in conti} == set(piano) and all(all(c[2:]) for c in conti) and not errori,
          f"ingressi per n: {per_n}; {errori[:1]}")
    check("26. nessun bot chiude le posizioni di un altro",
          len(chiusure) > 0 and all(x == y for x, y in chiusure) and len({x for x, _ in chiusure}) == 3,
          f"{len(chiusure)} chiusure di {len({x for x, _ in chiusure})} bot")
    avvio_c = [r for r in log["bot_C"].righe if "bot attivi" in r][0]
    entrate = [r for x in log.values() for r in x.righe if "[ENTRY]" in r]
    righe = reg.leggi(os.path.join(radice, "bot_A", reg.FILE))
    check("27. log: all'avvio saldo, n, capitale e nomi dei bot attivi, a ogni ingresso saldo, n e capitale; registro: "
          "la colonna capitale_bot_usd è piena",
          "3 bot attivi" in avvio_c and "bot_A, bot_B, bot_C" in avvio_c and len(entrate) > 0
          and all("capitale del bot" in r and "saldo" in r for r in entrate)
          and len(righe) > 0 and (righe["capitale_bot_usd"].astype(float) > 0).all()
          and righe["capitale_bot_usd"].astype(float).max() > 2.5 * righe["capitale_bot_usd"].astype(float).min(),
          avvio_c)
    piccolo = reg.leggi(os.path.join(radice, "piccolo", reg.FILE))
    check("28. la colonna del capitale c'è anche per gli ingressi saltati",
          len(piccolo) > 0 and set(piccolo["capitale_bot_usd"].astype(float)) == {1.0})
    vecchio = os.path.join(radice, "vecchio.csv")
    prime = [x for x in reg.COLONNE if x != "capitale_bot_usd"]
    with open(vecchio, "w", encoding="utf-8", newline="") as f:
        f.write(",".join(prime) + "\r\n")
    reg.aggiungi(vecchio, righe.iloc[0].to_dict())
    v = reg.leggi(vecchio)
    check("29. un registro cominciato dal bot vecchio continua con le sue colonne, senza righe sfasate",
          list(v.columns) == prime and v.iloc[0].to_dict() == righe.iloc[0][prime].to_dict())


def _finto(cartella: str, magici: list) -> SimpleNamespace:
    return SimpleNamespace(cartella=cartella, strategie=[SimpleNamespace(magic=m) for m in magici], simboli=[EUR],
                           timeframe="M15")


def _attivi(radice: str) -> None:
    print("\nPiù bot, collaudi 2 e 3 · crash, stesso magic, doppio avvio", flush=True)
    comune, ora = os.path.join(radice, "attivi_2"), [pd.Timestamp("2026-12-23 10:00:00", tz="UTC")]

    def bot(nome, *magici):
        return Attivi(comune, _finto(os.path.join(radice, nome), list(magici)), lambda: ora[0])

    def dopo(secondi):
        ora[0] = ora[0] + pd.Timedelta(seconds=secondi)

    a, b = bot("uno", 11, 12), bot("due", 21)
    a.entra()
    b.entra()
    insieme = a.nomi()
    b.lucchetto.close()                                  # il crash di «due»
    dopo(300)
    a.aggiorna()
    a_300 = a.nomi()
    dopo(1)
    check("30. crash: il file fermo da 5 minuti esatti conta ancora, un secondo dopo no; il bot conta sempre sé stesso",
          insieme == ["due", "uno"] and a_300 == ["due", "uno"] and a.nomi() == ["uno"]
          and (dopo(3600) or a.nomi() == ["uno"]))
    a.aggiorna()
    dopo(20)
    c = bot("tre", 31, 12)
    check("31. stesso magic: il secondo bot non parte, dice quale magic, quale bot e da quanto; il suo file non resta",
          errore(c.entra, BotDoppio, ("12", "«uno»", "20 secondi")) and a.nomi() == ["uno"]
          and not os.path.exists(os.path.join(comune, "tre.json")))
    check("32. la stessa cartella avviata due volte: il secondo non parte (lucchetto) e non toglie il file del primo",
          errore(bot("uno", 11, 12).entra, BotDoppio, ("«uno»", "già avviato")) and os.path.exists(os.path.join(comune, "uno.json")))
    a.lucchetto.close()                                  # il crash di «uno»
    di_nuovo = bot("uno", 11, 12)
    di_nuovo.entra()                                     # riparte subito, con il suo file ancora fresco
    di_nuovo.lucchetto.close()
    dopo(301)
    d = bot("quattro", 12)
    d.entra()
    check("33. dopo un crash lo stesso bot riparte subito; un altro bot con lo stesso magic parte quando il file è scaduto",
          d.nomi() == ["quattro"])
    d.esci()
    d.aggiorna()
    d.esci()
    check("34. alla chiusura il file e il lucchetto spariscono e non tornano",
          not any(f.startswith("quattro") for f in os.listdir(comune)))
    e = bot("cinque", 51)
    e.entra()
    file, partito = os.path.join(comune, "cinque.json"), ora[0]

    def leggi():
        with open(file, encoding="utf-8") as f:
            return f.read()

    prima = leggi()
    dopo(60)
    e.aggiorna()
    check("39. aggiorna() rinnova la data del file e non ne cambia il contenuto, con l'ora di avvio",
          os.stat(file).st_mtime_ns == ora[0].value and leggi() == prima
          and json.loads(prima)["avvio"] == partito.isoformat() and "ora" not in json.loads(prima))
    os.remove(file)
    dopo(60)
    e.aggiorna()
    check("40. se il file è stato cancellato, aggiorna() lo riscrive intero, con la data nuova e lo stesso avvio",
          os.path.exists(file) and leggi() == prima and os.stat(file).st_mtime_ns == ora[0].value)
    e.esci()


OTTO = '''
import sys, time, os
from types import SimpleNamespace as S
import bot.attivi as at
at.OGNI = 0                                            # rinnova la data di continuo: molto peggio che una volta al minuto
i, comune, via = sys.argv[1], sys.argv[2], sys.argv[3]
a = at.Attivi(comune, S(cartella="bot_" + i, strategie=[S(magic=int(i))], simboli=["X"], timeframe="M15"))
a.entra()
fine = time.time() + 40
while not os.path.exists(via) and time.time() < fine: time.sleep(0.01)
visti, errori, t = {}, [], time.time() + 3
while time.time() < t:
    try:
        a.aggiorna()
        n = len(a.nomi()); visti[n] = visti.get(n, 0) + 1
    except Exception as e: errori.append(repr(e))
print(sorted(visti), sum(visti.values()), len(errori), errori[:1])
'''


def _otto_programmi(radice: str) -> None:
    print("\nPiù bot, collaudo 5 · otto programmi veri che rinnovano la data e contano insieme", flush=True)
    comune, via = os.path.join(radice, "attivi_8"), os.path.join(radice, "via")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    p = [subprocess.Popen([sys.executable, "-c", OTTO, str(i), comune, via], cwd=os.path.dirname(os.path.abspath(__file__)),
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
         for i in range(8)]
    fine = time.time() + 40
    while time.time() < fine and not (os.path.isdir(comune)
                                      and sum(f.endswith(".json") for f in os.listdir(comune)) == 8):
        time.sleep(0.05)
    open(via, "w").close()
    esiti = [x.communicate(timeout=60)[0].strip() for x in p]
    male = [f"programma {i}, codice d'uscita {x.returncode}: {e or 'non ha scritto niente'}"
            for i, (x, e) in enumerate(zip(p, esiti)) if not (e.startswith("[8] ") and e.endswith(" 0 []"))]
    check("35. otto programmi insieme per 3 secondi, rinnovando la data di continuo: ognuno conta sempre 8 bot, nessun "
          "errore", not male, "; ".join(male) or f"{esiti[:2]}")


FINESTRA = '''
import ctypes, os, sys, time
from types import SimpleNamespace as S
from bot.attivi import Attivi
from bot.ciclo import alla_chiusura
a = Attivi(sys.argv[1], S(cartella="bot_x", strategie=[S(magic=1)], simboli=["X"], timeframe="M15"))
alla_chiusura(a.esci)
a.entra()
ctypes.windll.kernel32.GetConsoleWindow.restype = ctypes.c_void_p
with open(sys.argv[2] + ".tmp", "w") as f: f.write(str(ctypes.windll.kernel32.GetConsoleWindow()))
os.replace(sys.argv[2] + ".tmp", sys.argv[2])
time.sleep(60)
'''


def _chiusura(radice: str, mondo) -> None:
    print("\nPiù bot, collaudo 4 · il file si toglie con Ctrl+C, con la X della finestra e se il bot non parte", flush=True)
    comune, visti = os.path.join(radice, "attivi_4"), []
    file = os.path.join(comune, "bot_avvio.json")
    cartella = _esporta_con(radice, mondo, "bot_avvio", (1,))
    veri = (broker_mt5.BrokerMT5, broker_mt5.leggi_credenziali, ciclo.controlla_codice, ciclo.Bot.giro)

    def giro(self):
        visti.append(os.path.exists(file))
        raise KeyboardInterrupt

    def broker(*a):
        b = BrokerFinto(mondo.barre, {}, SALDO)
        b.vai(mondo.barre[EUR].index[AVVIO])
        return b

    def non_va(*a):
        visti.append(os.path.exists(file))
        raise RuntimeError("MT5 non si apre (collaudo)")

    def stampa_zitta(*a, **k):
        return None

    ciclo.print = stampa_zitta                           # il log del bot non si mescola con quello dei collaudi
    try:
        broker_mt5.leggi_credenziali, ciclo.controlla_codice, ciclo.Bot.giro = (lambda x: {}), (lambda c: None), giro
        broker_mt5.BrokerMT5 = broker
        ciclo.avvia(cartella, "credenziali", comune)
        dopo_ctrl_c = os.listdir(comune)
        broker_mt5.BrokerMT5 = non_va
        fermo = errore(lambda: ciclo.avvia(cartella, "credenziali", comune), SystemExit)
        dopo_errore = os.listdir(comune)
    finally:
        broker_mt5.BrokerMT5, broker_mt5.leggi_credenziali, ciclo.controlla_codice, ciclo.Bot.giro = veri
        del ciclo.print
    check("36. con Ctrl+C e con un avvio fallito il file, che c'era, viene tolto",
          visti == [True, True] and dopo_ctrl_c == [] and fermo and dopo_errore == [], f"{visti} {dopo_ctrl_c}")
    import ctypes
    si = subprocess.STARTUPINFO()
    si.dwFlags, si.wShowWindow = subprocess.STARTF_USESHOWWINDOW, 7          # ridotta a icona
    comune, pronta = os.path.join(radice, "attivi_x"), os.path.join(radice, "finestra")
    script = os.path.join(radice, "finestra.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(FINESTRA)
    env = {**os.environ, "PYTHONPATH": os.path.dirname(os.path.abspath(__file__))}
    p = subprocess.Popen(["conhost.exe", "cmd.exe", "/c", sys.executable, script, comune, pronta], startupinfo=si, env=env)
    fine = time.time() + 40
    while not os.path.exists(pronta) and time.time() < fine:
        time.sleep(0.1)
    c_era = os.path.exists(os.path.join(comune, "bot_x.json"))
    with open(pronta) as f:
        finestra = int(f.read())
    ctypes.windll.user32.PostMessageW(ctypes.c_void_p(finestra), 0x0010, 0, 0)          # WM_CLOSE = la X
    try:
        p.wait(20)
    except subprocess.TimeoutExpired:
        p.kill()
    check("37. chiudendo la finestra con la X il file, che c'era, viene tolto", c_era and os.listdir(comune) == [],
          f"{os.listdir(comune)}")


class BrokerMuto(BrokerFinto):
    """Il broker finto che, con `muto`, una volta non risponde alla richiesta delle posizioni."""
    muto, volte = False, 0

    def posizioni(self):
        if self.muto:
            self.muto = False
            self.volte += 1
            raise RuntimeError("MT5 non ha risposto alla richiesta delle posizioni (collaudo)")
        return super().posizioni()


def _non_lette(radice: str, mondo) -> None:
    print("\nPiù bot, collaudo 7 · posizioni non lette: un errore, non «nessuna posizione»", flush=True)
    b5 = broker_mt5.BrokerMT5.__new__(broker_mt5.BrokerMT5)
    b5.interi = {}
    b5.mt5 = SimpleNamespace(positions_get=lambda: None, last_error=lambda: (-10005, "IPC timeout"))
    muto = errore(b5.posizioni, RuntimeError, ("non ha risposto", "IPC timeout"))
    b5.mt5.positions_get = lambda: ()
    esp = esm.leggi(mondo.cartella)
    esp.finestra = mondo.w
    cartella = os.path.join(radice, "muto")
    shutil.copytree(mondo.cartella, cartella, ignore=shutil.ignore_patterns("casi_ml.csv", "registro_*", "log"))
    esp.cartella = cartella
    idx = mondo.barre[EUR].index
    b = BrokerMuto(mondo.barre, {}, SALDO)
    b.vai(idx[AVVIO])
    bot = bot_finto(esp, b, CalcoloSettimanale(esp, mondo.barre, os.path.join(radice, "settimane_muto")))
    bot.avvio()
    tempi = sorted(set().union(*[pd.DatetimeIndex(mondo.barre[m].index) for m in SIMBOLI]))
    tempi = [t for t in tempi if idx[AVVIO] < t <= idx[AVVIO + 200]]
    for t in tempi:
        b.vai(t)
        b.muto = True
        bot.giro()
        bot.giro()
        b.gioca(t)
    attesi = [o for o in mondo.broker.ordini if o[-1] <= idx[AVVIO + 200]]

    def senza_sequenza(ordini):         # il simbolo senza risposta si rifà dopo gli altri: nella barra cambia la sequenza
        return sorted((str(o[-1]), o[1], o[0], o[2:6] if o[0] == "apri" else ()) for o in ordini)

    check("38. MT5 che non risponde sulle posizioni è un errore; la barra si rifà e gli ordini sono quelli del bot senza "
          "errori (stessi lotti), nessuno doppio", muto and b5.posizioni() == [] and b.volte == len(tempi)
          and senza_sequenza(b.ordini) == senza_sequenza(attesi) and len(attesi) > 0, f"{b.volte} risposte mancate, {len(b.ordini)} ordini, {len(attesi)} attesi")


if __name__ == "__main__":
    sys.exit(esegui())
