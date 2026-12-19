"""
Suite di collaudo del bot per le strategie della fabbrica (docs/103 §7, collaudi 1–7) e della cella 10 (engine/
fabbrica/esporta.py), su dati SINTETICI: tre simboli inventati del profilo PEPPERSTONE_RAZOR (EURUSD, USDJPY e GER40,
che prende il cambio in dollari da EURUSD), tre strategie con l'uscita a N barre e lo stop di emergenza e una
strategia ML. Non servono MetaTrader 5, i file in dati/ o internet; nessun ordine.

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
from bot.broker import Posizione  # noqa: E402
from bot.broker_finto import BrokerFinto  # noqa: E402
from bot.collaudo import CalcoloSettimanale, rigioca, trade_bot, trade_motore, uguali_trade  # noqa: E402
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
        _finestra(mondo)
        _lookahead(radice, mondo)
        _trade(radice, mondo)
        _lotti(radice, mondo)
        _riavvio(radice, mondo)
        _registro(radice, mondo)
        _rifacimento(radice, mondo)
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
    print("\nIl codice (decisione 7): il bot non parte se è cambiato qualcosa fuori da bot/, docs/ e dai notebook",
          flush=True)
    repo = os.path.join(radice, "repo")
    os.makedirs(os.path.join(repo, "engine"))
    os.makedirs(os.path.join(repo, "bot"))
    os.makedirs(os.path.join(repo, "docs"))

    def git(*a):
        return subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True)

    for f, testo in (("engine/x.py", "a = 1\n"), ("bot/y.py", "b = 1\n"), ("docs/z.md", "z\n"),
                     ("Notebook.ipynb", "{}\n"), ("entry_long.py", "c = 1\n")):
        with open(os.path.join(repo, f), "w", encoding="utf-8") as h:
            h.write(testo)
    git("init", "-q")
    git("-c", "user.email=collaudo@example.com", "-c", "user.name=collaudo", "add", ".")
    git("-c", "user.email=collaudo@example.com", "-c", "user.name=collaudo", "commit", "-q", "-m", "primo")
    commit = git("rev-parse", "HEAD").stdout.strip()
    for f in ("bot/y.py", "docs/z.md", "Notebook.ipynb"):
        with open(os.path.join(repo, f), "a", encoding="utf-8") as h:
            h.write("# cambiato\n")
    with open(os.path.join(repo, "bot", "nuovo.py"), "w", encoding="utf-8") as h:
        h.write("x = 2\n")
    ammessi = ciclo.file_cambiati(commit, repo)
    avviso_prima = ciclo.avviso_non_salvati(repo)
    with open(os.path.join(repo, "entry_long.py"), "a", encoding="utf-8") as h:
        h.write("c = 2\n")
    with open(os.path.join(repo, "engine", "x.py"), "a", encoding="utf-8") as h:
        h.write("a = 2\n")
    vietati = ciclo.file_cambiati(commit, repo)
    check("6. modifiche non salvate in bot/, docs/ e nei notebook ammesse; un file in engine/ o nella radice cambiato "
          "(anche senza commit) ferma il bot con l'elenco dei file e il commit; commit sconosciuto o mancante: si ferma",
          ammessi == [] and sorted(vietati) == ["engine/x.py", "entry_long.py"]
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
def _finestra(mondo) -> None:
    print("\nCollaudo 1 · la finestra è lo storico intero", flush=True)
    check("12. la finestra misurata è identica allo storico intero su ogni barra dalla selezione alla fine (segnali, "
          "stop, ATR, trigger, filtri e colonne di flusso del modello ML) e una finestra più corta no",
          mondo.prove[-1]["identica"] and all(not p["identica"] for p in mondo.prove[:-1])
          and mondo.prove[-1]["finestra (barre)"] == (mondo.w if mondo.w is not None else "storico intero"),
          f"finestra {mondo.w}, prove {[(p['finestra (barre)'], p['identica'], p['cosa non torna']) for p in mondo.prove]}")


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
    bot = ciclo.Bot(esp, broker, ciclo.Log(None, stampa=False, orologio=lambda: broker.adesso), calcolo,
                    controlla=False)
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
    di_nuovo = ciclo.Bot(esp, broker, ciclo.Log(None, stampa=False, orologio=lambda: broker.adesso), calcolo,
                         controlla=False)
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
    bot2 = ciclo.Bot(esp2, b2, ciclo.Log(None, stampa=False, orologio=lambda: b2.adesso), None, controlla=False)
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
    bot = ciclo.Bot(esp, b, ciclo.Log(None, stampa=False, orologio=lambda: b.adesso),
                    CalcoloSettimanale(esp, mondo.barre, os.path.join(radice, "settimane_piccolo")), controlla=False)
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
    bot = ciclo.Bot(esp, b, ciclo.Log(None, stampa=False, orologio=lambda: b.adesso),
                    CalcoloSettimanale(esp, mondo.barre, os.path.join(radice, "settimane_riavvio")), controlla=False)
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
    bot = ciclo.Bot(esp, b, ciclo.Log(None, stampa=False, orologio=lambda: b.adesso),
                    CalcoloSettimanale(esp, mondo.barre, os.path.join(radice, "settimane_rifacimento")),
                    controlla=False)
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
    bot = ciclo.Bot(esp, b, ciclo.Log(None, stampa=False, orologio=lambda: b.adesso),
                    CalcoloSettimanale(esp, mondo.barre, os.path.join(radice, "settimane_rifacimento")),
                    controlla=False)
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


if __name__ == "__main__":
    sys.exit(esegui())
