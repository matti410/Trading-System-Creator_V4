"""
La ricerca della fabbrica (docs/82 P4–P7, §11, §14; dal 08/12 il flusso nuovo, docs/89): la classifica dei trigger,
i due turni, l'altopiano, la selezione, la ripresa.

    studio = studia(config, pezzi, cartella_dati)   # cella 1: degeneri e classifica, salvati in studio_<impronta>/
    curva = curva_portafoglio(studio, portafoglio)  # cella 2: la curva dell'orizzonte del portafoglio
    esito = lancia(config, cartella_dati)           # cella 3: salva la config, prova, scrive; se interrotta riprende
    esito.imbuto                                    # classifica → portafoglio → turno 1 → turno 2 → altopiano → selezione
    esito.sopravvissute                             # una riga per teoria che regge l'altopiano
    esito.selezione.tabella                         # una riga per sopravvissuta sul pezzo di selezione (selezione.py)
    esito.conto                                     # le prove di questa ricerca, dell'asset e la soglia, solo da leggere

La classifica (studia, docs/89 §3 passi 3 e 4). Sul solo pezzo di ricerca di ogni moneta della lista
(dati.indicatori_pezzo, salvati su disco: docs/91 §2), una moneta alla volta: valori degeneri e «STATO» (generatore.togli_degeneri: una
combinazione degenere su una moneta esce per tutte), i segnali compressi dei trigger e il guadagno lordo di ogni barra
all'H teorico (classifica.base_moneta); poi la classifica su tutta la lista (generatore.classifica_dei_trigger). Tutto si
salva in dati/fabbrica/<LISTA>_<TF>/studio_<impronta>/ (config.impronta_studio: la config senza portafoglio, durata,
budget e processi) con le impronte dei dati, e si rilegge; lì vanno anche le prove della classifica, una per trigger e
lato misurato (fase «classifica»), che il conto legge come le altre. La cartella non ha config.json: non è una ricerca.

Il portafoglio e la durata (docs/89 §3 passi 4–7). La ricerca prova solo i trigger del portafoglio (config
«portafoglio», scelti da Mattia alla cella 2) con tutti i filtri rimasti; ogni uscita dura l'H del suo lato (config
«durata», cella 3), stop al 90° percentile delle escursioni di 500 barre, target spento. Una teoria = un punto solo.

Passo 1 (P4). Sul solo pezzo di ricerca, una teoria alla volta: la griglia completa (con la config dalla versione 8,
un punto). L'obiettivo è il t netto; la condizione di qualità 1 decide: la teoria è tenuta se la sua strategia passa
e vale il suo t. C2 (docs/82 §11.4): il passo 1 si fa in due turni. Turno 1: le teorie T+U e T+F+U (passo_1.jsonl,
fase «passo_1»). Turno 2: a `teorie_turno_2` teorie T+F tenute si aggiunge un secondo filtro, tutti quelli compatibili
(turno_2.jsonl, fase «passo_1_turno_2»). All'altopiano vanno `teorie_passo_2` teorie tenute dei due turni insieme. Nei
due punti la scelta è la stessa (posti_per_lato, docs/105): prima le migliori di ogni lato, metà dei posti per uno; i
posti rimasti liberi vanno alle migliori rimaste, di qualunque lato (migliori = t più alto, a parità l'id più piccolo).

Passo 2, l'altopiano (P5, docs/82 §16.2). Le candidate sono le strategie della teoria che passano la condizione 1, dalla
migliore, fino a `candidati_max`. Per ognuna si provano i vicini, un numero alla volta (vicini: durata ±15% alla barra
più vicina, stop 90 → 80 e 95, i quattro blocchi come §12; target e confini del flusso senza vicini) e si giudica
(giudica_altopiano): la prima che regge è la scelta; se nessuna regge, la teoria esce (passo_2.jsonl).

Le prove (P7). Ogni strategia valutata è una riga nel file delle prove. Una strategia già vista nella stessa teoria
(stessa impronta, id_strategia) non si rivaluta e non si conta. Una combinazione proposta dall'altopiano passa prima da
verifica_degenerazione: se è degenere si scarta, si annota e non conta. Né l'una né l'altra consumano una prova del
budget, che non si supera mai.

La selezione (P6, L4a). Finito l'altopiano, le sopravvissute vanno sul pezzo di selezione (selezione.seleziona) e
l'esito si scrive in selezione.json; alla ripresa si rilegge. Il conto delle prove dell'asset e la soglia del t che gli
corrisponde (alfa 5% fisso) stanno nella tabella, solo da leggere (P7).

Ripresa e processi. Ogni teoria finita si scrive su disco, nell'ordine delle teorie; alla ripresa si saltano quelle già
scritte, e il risultato è identico bit per bit, con 1 o più processi. Le teorie del turno 2 nascono solo dai risultati
del turno 1, che sono su disco: alla ripresa si ricalcolano uguali. Ogni processo imposta da sé il mercato crypto
(profili.imposta_mercato con il profilo della ricerca) e legge da sé gli indicatori dal file del pezzo di ricerca (docs/91 §2: riceve il percorso
e l'impronta, non i DataFrame). I processi sono un gruppo solo per turno 1, turno 2 e altopiano (docs/91 §5): partono
alla prima teoria da fare e si chiudono alla fine dell'altopiano, o prima se la ricerca si ferma. Nessuna lettura o
scrittura fuori da dati/fabbrica/<LISTA>_<TIMEFRAME>/, a parte i file degli indicatori (dati.cartella_indicatori).

Il profilo di mercato (docs/95 §1, K1): la classifica copia il profilo nella sua cartella studio_…, la ricerca nella
sua (profili.copia_profilo: se la copia manca si scrive, se c'è si usa, anche per una ricerca fatta prima); costi,
pip, rollover e giornata vengono dalla copia.

Più monete (docs/82 §14): ogni processo tiene le monete della lista e una cache sola per la lista (cache.MemoriaComune)
col tetto di oggi; una strategia è valutata su tutte le monete insieme (valutatore.ValutatoreLista): è una prova sola.
"""
from __future__ import annotations

import itertools
import json
import math
import multiprocessing as mp
import os
import time
from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd

from engine.giudizio import soglia_rumore
from engine.profili import (commissione_barre, copia_profilo, imposta_mercato, leggi_profilo, nome_profilo,
                            spread_barre, specifiche)

from . import registro
from . import selezione as sel_mod
from .blocchi import BARRE_MINIME, CALCOLI_NUOVI, PERCENTILI_STOP, blocchi_da_config
from .cache import Cache, MemoriaComune
from .classifica import base_moneta, curva_orizzonte
from .config import (budget_massimo, cartella_asset, controlla_budget, controlla_config, impronta_config,
                     impronta_studio, salva_config)
from .dati import (Confini, carica_pezzi, impronta_indicatori, indicatori_pezzo,
                   leggi_indicatori, percorso_indicatori)
from .generatore import (LATI, NOME_LATO, ControlloDegenerazione, ControlloLista, SpazioTeoria, Teoria,
                         classifica_dei_trigger, disponibile, filtri_rimasti, lati_config, orizzonti_portafoglio,
                         resoconto_teorie, richieste_degeneri, segnali_trigger, teorie_turno_1, teorie_turno_2,
                         togli_degeneri)
from .ottimizzatore import Categoria
from .valutatore import Costi, Strategia, ValutatoreLista, id_strategia, obiettivo, qualita_1

LIMITE_CACHE_MB = 1500          # per processo: indicatori, maschere e soglie già calcolati
PEZZO = "ricerca"
FILE_PASSO_1, FILE_PASSO_2, FILE_STATO = "passo_1.jsonl", "passo_2.jsonl", "stato.json"
FILE_TURNO_2 = "turno_2.jsonl"                 # C2: il turno 2 del passo 1, una teoria alla volta come il turno 1
FASE_TURNO_1, FASE_TURNO_2 = "passo_1", "passo_1_turno_2"
FASE_CLASSIFICA = "classifica"                 # docs/89 §6: una prova per trigger e lato misurato
FILE_SELEZIONE = "selezione.json"
FILE_STUDIO = "studio.json"                    # docs/89 §3 passo 4: degeneri e classifica, nella cartella studio_…


def _arrotonda(x: float) -> int:
    """All'intero più vicino, a metà strada verso l'alto, come cache.barre_da_ore."""
    return math.floor(float(x) + 0.5 + 1e-9)


def _finito(x) -> bool:
    return x is not None and isinstance(x, (int, float)) and math.isfinite(x)


# ------------------------------------------------------------------ l'altopiano
def soglia_vicina(v: float, passo: float, variazione: float, verso: int):
    """
    (docs/82 §12, D2 = B, 15/11) Il vicino di una soglia di RSI_RIENTRO, ADX o ATR_RELATIVO: v × (1 ± `variazione`),
    al multiplo di `passo` più vicino; a metà, lontano da v (RSI 30 → 25 e 35, ADX 25 → 21 e 29, ATR 1,0 → 0,8 e 1,2).
    Spostamento di almeno un passo, come le barre. `verso` −1 sotto, +1 sopra.
    """
    x = float(v) * (1.0 + verso * variazione) / float(passo)
    base = math.floor(x + 1e-9)
    u = (base if verso < 0 else base + 1) if abs(x - base - 0.5) < 1e-9 else _arrotonda(x)
    centro = _arrotonda(float(v) / float(passo))
    u = min(u, centro - 1) if verso < 0 else max(u, centro + 1)
    return int(u * passo) if float(passo).is_integer() else round(u * float(passo), 10)


def vicini(strategia: Strategia, blocchi: dict, variazione_ore: float = 0.15, spostamento_min: int = 1) -> list[tuple]:
    """
    I vicini della strategia, un parametro alla volta (P5): (chiave, verso, valore, valori della strategia vicina).
    - Parametri in ore (in barre): ±`variazione_ore`, alla barra più vicina, spostamento di almeno `spostamento_min`
      barre; sotto il minimo del parametro (1 barra; 5 per periodo di RSI e ADX e ATR lungo) il vicino non c'è.
    - Soglie di RSI_RIENTRO, ADX e ATR_RELATIVO (docs/82 §12, 15/11): ±`variazione_ore` (15%) al passo della soglia,
      a metà lontano dal valore (soglia_vicina). Modifica non additiva: prima erano i valori adiacenti della griglia.
    - Percentile dello stop (docs/82 §16.2, D2 = A): il valore adiacente in blocchi.PERCENTILI_STOP (70, 80, 90, 95),
      sopra e sotto: 90 → 80 e 95; fra due valori, quei due; al bordo uno solo.
    - Il target è un interruttore: niente vicini.
    """
    out = []
    for nome in strategia.blocchi:
        b, valori = blocchi[nome], strategia.valori_di(nome)
        for p in b.parametri:
            if isinstance(p, Categoria):
                continue
            v = valori[p.nome]
            if p.nome.endswith("_barre"):
                giu = _arrotonda(v * (1.0 - variazione_ore))
                su = _arrotonda(v * (1.0 + variazione_ore))
                giu = min(giu, v - spostamento_min)
                su = max(su, v + spostamento_min)
                coppia = (giu if giu >= BARRE_MINIME.get(p.nome, 1) else None, su)
            elif nome in CALCOLI_NUOVI:
                coppia = (soglia_vicina(v, p.passo, variazione_ore, -1), soglia_vicina(v, p.passo, variazione_ore, 1))
            elif p.nome == "perc_stop":
                sotto = [g for g in PERCENTILI_STOP if g < v]
                sopra = [g for g in PERCENTILI_STOP if g > v]
                coppia = (sotto[-1] if sotto else None, sopra[0] if sopra else None)
            else:
                raise ValueError(f"{nome}.{p.nome}: l'altopiano non sa come muovere questo parametro.")
            for verso, x in zip(("giu", "su"), coppia):
                if x is None:
                    continue
                nuovi = {n: strategia.valori_di(n) for n in strategia.blocchi}
                nuovi[nome][p.nome] = x
                out.append((f"{nome}.{p.nome}", verso, x, nuovi))
    return out


def giudica_altopiano(t_centro: float, vicini_t_ev: list[tuple], soglie: dict) -> dict:
    """
    La strategia regge se (P5): la mediana del t dei vicini è almeno `mediana_min` × il suo t, il vicino peggiore
    almeno `peggiore_min` × il suo t, e tutti i vicini hanno EV netto > 0. Un t non calcolabile vale come il peggiore
    possibile. Senza vicini non si può dire che regga.
    """
    if not vicini_t_ev:
        return {"mediana": math.nan, "peggiore": math.nan, "ev_positivi": False, "regge": False,
                "motivo": "nessun vicino da provare"}
    ts = np.array([t if _finito(t) else -math.inf for t, _ in vicini_t_ev], dtype=float)
    mediana, peggiore = float(np.median(ts)), float(ts.min())
    ev_positivi = all(_finito(ev) and ev > 0 for _, ev in vicini_t_ev)
    motivo = ""
    if not mediana >= soglie["mediana_min"] * t_centro:
        motivo = f"mediana dei vicini {mediana:.2f}, sotto {soglie['mediana_min']} × {t_centro:.2f}"
    elif not peggiore >= soglie["peggiore_min"] * t_centro:
        motivo = f"vicino peggiore {peggiore:.2f}, sotto {soglie['peggiore_min']} × {t_centro:.2f}"
    elif not ev_positivi:
        motivo = "un vicino ha EV netto non positivo"
    return {"mediana": mediana, "peggiore": peggiore, "ev_positivi": ev_positivi, "regge": not motivo,
            "motivo": motivo}


# ------------------------------------------------------------------ il lavoro di un processo
def _in_ordine_di_t(righe, quante: int, solo_passano: bool = False) -> list[dict]:
    """Le righe calcolabili dal t più alto, a parità la più vecchia; con solo_passano, quelle della condizione 1."""
    scelte = [(i, r) for i, r in enumerate(righe) if _finito(r["t"]) and (r["passa"] or not solo_passano)]
    scelte.sort(key=lambda x: (-x[1]["t"], x[0]))
    return [r for _, r in scelte[:quante]]


class _ProveTeoria:
    """Le prove di una teoria: memoria per impronta, righe contate, combinazioni degeneri annotate."""

    def __init__(self, lavoro: "_Lavoro", teoria: Teoria, righe_prima=()):
        self.l, self.teoria = lavoro, teoria
        self.viste = {r["id"]: r for r in righe_prima}
        self.ordine = list(righe_prima)      # tutte le righe della teoria, nell'ordine in cui sono state valutate
        self.nuove: list[dict] = []          # le righe contate in questo passo
        self.degeneri: dict = {}
        self.gia_viste = 0
        self.scartate_degeneri = 0

    def degenere(self, valori: dict, fase: str) -> bool:
        """verifica_degenerazione sulle combinazioni dei trigger e filtri con parametri; annota le degeneri."""
        l, t = self.l, self.teoria
        richieste = [(l.per_nome[n], t.lato, valori[n]) for n in (t.trigger, *t.filtri) if l.per_nome[n].parametri]
        if not richieste:
            return False
        brutta = False
        for (b, lato, v), (esito, quota, moneta) in zip(richieste, l.controllo.esiti(richieste)):
            if esito == "OK":
                continue
            brutta = True
            k = (b.nome, 0 if b.neutro else lato, tuple(sorted(v.items())))
            if k not in self.degeneri:
                self.degeneri[k] = {"fase": fase, "blocco": b.nome,
                                    "lato": "entrambi" if b.neutro and l.due_lati else NOME_LATO[lato],
                                    "valori": dict(v), "esito": esito, "quota_vere": quota, "moneta": moneta,
                                    "volte": 0}
            self.degeneri[k]["volte"] += 1
        self.scartate_degeneri += brutta
        return brutta

    def strategia(self, valori: dict) -> tuple[Strategia, str]:
        s = Strategia.da_teoria(self.teoria, valori)
        return s, id_strategia(s, self.l.monete, self.l.timeframe)

    def valuta(self, valori: dict, fase: str, controlla: bool = True) -> tuple[float, bool]:
        """(t, contata). Degenere: NaN, non contata. Già vista: il suo t, non contata."""
        if controlla and self.degenere(valori, fase):
            return math.nan, False
        s, i = self.strategia(valori)
        r = self.viste.get(i)
        if r is not None:
            self.gia_viste += 1
            return (r["t"] if _finito(r["t"]) else math.nan), False
        m = self.l.valutatore.valuta(s)
        passa, motivo = qualita_1(m, self.l.config["qualita_1"])
        r = {"fase": fase, "id": i, "valori": s.come_dict()["valori"], **m.come_dict(), "passa": passa,
             "motivo": motivo}
        self.viste[i] = r
        self.ordine.append(r)
        self.nuove.append(r)
        return obiettivo(m), True


class _Lavoro:
    """
    Quello che serve a un processo per lavorare sulle teorie (docs/82 §14): le monete della lista con una cache sola
    (MemoriaComune, col tetto di oggi), il controllo dei valori degeneri sulla lista, il valutatore della lista.
    `dfs` e `costi` = {symbol: …}, nell'ordine della lista. `orizzonti` (docs/89) = generatore.orizzonti_portafoglio:
    la durata delle uscite di ogni trigger.
    """

    def __init__(self, config: dict, dfs: dict, costi: dict, rimaste: dict, esiti: dict | None = None,
                 caches: dict | None = None, controllo: ControlloLista | None = None, orizzonti: dict | None = None):
        self.config = config
        self.monete, self.timeframe = list(config["monete"]), config["timeframe"]
        self.due_lati = len(lati_config(config)) > 1
        self.blocchi = blocchi_da_config(config)
        self.per_nome = {b.nome: b for b in self.blocchi}
        if caches is None:
            comune = MemoriaComune(LIMITE_CACHE_MB)
            caches = {m: Cache(dfs[m], LIMITE_CACHE_MB, comune) for m in self.monete}
        self.caches = caches
        self.controllo = (controllo if controllo is not None
                          else ControlloLista({m: ControlloDegenerazione(caches[m]) for m in self.monete}))
        if esiti:
            self.controllo.aggiorna(esiti)
        self.valutatore = ValutatoreLista(self.blocchi, caches, {m: Costi(caches[m].df, costi[m]) for m in self.monete})
        self.rimaste = rimaste
        self.orizzonti = orizzonti

    # -------------------------------------------------------------- passo 1
    def passo_1(self, teoria: Teoria, fase: str = FASE_TURNO_1) -> dict:
        """Il passo 1 di una teoria, la griglia completa (dalla versione 8 un punto); `fase` è quella scritta su ogni
        prova (C2: «passo_1» o «passo_1_turno_2»)."""
        st = SpazioTeoria(teoria, self.blocchi, self.rimaste, self.orizzonti)
        pt = _ProveTeoria(self, teoria)
        punti = st.punti_ammessi()
        for punto in punti:
            pt.valuta(st.valori(punto), fase, controlla=False)
        migliore = _in_ordine_di_t(pt.nuove, 1, solo_passano=True)
        return {"teoria": teoria.id, "punti_ammessi": len(punti), "prove": pt.nuove,
                "migliore": migliore[0]["id"] if migliore else None, "t": migliore[0]["t"] if migliore else None}

    # -------------------------------------------------------------- passo 2: l'altopiano (docs/82 §16, senza zoom)
    def passo_2(self, compito: tuple) -> dict:
        teoria, righe_1 = compito
        alt = self.config["altopiano"]
        pt = _ProveTeoria(self, teoria, righe_1)
        prove_alt, giudizi, scelta, motivo = 0, [], None, ""
        for c in _in_ordine_di_t(pt.ordine, alt["candidati_max"], solo_passano=True):
            s = Strategia.da_teoria(teoria, c["valori"])
            righe, finito = [], False
            for chiave, verso, valore, valori in vicini(s, self.per_nome, alt["variazione_ore"],
                                                         alt["spostamento_min_barre"]):
                riga = {"parametro": chiave, "verso": verso, "valore": valore}
                if pt.degenere(valori, "altopiano"):
                    righe.append({**riga, "degenere": True})
                    continue
                _, i = pt.strategia(valori)
                if i not in pt.viste and prove_alt >= alt["prove_max"]:
                    finito = True
                    break
                _, contata = pt.valuta(valori, "altopiano", controlla=False)
                prove_alt += contata
                r = pt.viste[i]
                righe.append({**riga, "id": i, "t": r["t"], "ev_atr": r["ev_atr"], "contata": contata})
            if finito:
                motivo = f"budget dell'altopiano finito ({alt['prove_max']} prove)"
                giudizi.append({"candidata": c["id"], "t": c["t"], "vicini": righe, "regge": False, "motivo": motivo})
                break
            g = giudica_altopiano(c["t"], [(r["t"], r["ev_atr"]) for r in righe if not r.get("degenere")], alt)
            giudizi.append({"candidata": c["id"], "t": c["t"], "vicini": righe, **g})
            if g["regge"]:
                scelta = c
                break
        if scelta is None and not motivo:
            motivo = (f"nessuna delle {len(giudizi)} candidate regge l'altopiano" if giudizi
                      else "nessuna strategia passa la condizione 1")
        return {"teoria": teoria.id, "altopiano": giudizi, "prove_altopiano": prove_alt,
                "esito": "regge" if scelta is not None else "esce", "motivo": "" if scelta is not None else motivo,
                "scelta": scelta, "prove": pt.nuove, "degeneri": list(pt.degeneri.values())}


# ------------------------------------------------------------------ i processi
_LAVORO: _Lavoro | None = None


def _inizia(config, file_indicatori, costi, rimaste, esiti, orizzonti, profilo) -> None:
    """Ogni processo imposta il mercato del profilo e legge da sé gli indicatori di ogni moneta dal file che il processo
    principale ha appena scritto o riletto (docs/91 §2), controllando l'impronta: stesso DataFrame, al bit."""
    global _LAVORO
    imposta_mercato(profilo)
    dfs = {}
    for m in config["monete"]:
        percorso, impronta = file_indicatori[m]
        dfs[m] = leggi_indicatori(percorso, impronta)
        if dfs[m] is None:
            raise ValueError(f"{percorso}: il file degli indicatori manca o è cambiato mentre la ricerca partiva: "
                             "la ricerca si ferma (rilancia la cella).")
    _LAVORO = _Lavoro(config, dfs, costi, rimaste, esiti, orizzonti=orizzonti)


def _fai_passo_1(teoria):
    return _LAVORO.passo_1(teoria)


def _fai_turno_2(teoria):
    return _LAVORO.passo_1(teoria, FASE_TURNO_2)


def _fai_passo_2(compito):
    return _LAVORO.passo_2(compito)


class _Gruppo:
    """
    Il gruppo di processi della ricerca (docs/91 §5, F4): uno solo per turno 1, turno 2 e altopiano. Si usa con un
    blocco `with` in lancia: i processi partono alla prima teoria da fare (una ricerca già finita non ne avvia) e
    all'uscita dal blocco si chiudono tutti, anche dopo un errore o un'interruzione. Con 1 processo non ne parte nessuno.
    """

    def __init__(self, prep: "Preparazione", processi: int):
        self.prep, self.processi, self.pool = prep, int(processi), None

    def imap(self, funzione, compiti: list):
        if self.pool is None:
            ctx = mp.get_context("spawn")
            self.pool = ctx.Pool(self.processi, initializer=_inizia, initargs=self.prep.per_processi())
        return self.pool.imap(funzione, compiti, chunksize=1)

    def __enter__(self) -> "_Gruppo":
        return self

    def __exit__(self, *errore) -> None:
        if self.pool is not None:
            self.pool.terminate()
            self.pool.join()
            self.pool = None


def _in_ordine(funzione, compiti: list, gruppo: _Gruppo):
    """I risultati nell'ordine dei compiti, con 1 processo (qui) o con i processi del gruppo della ricerca."""
    global _LAVORO
    if gruppo.processi <= 1 or len(compiti) <= 1:
        _LAVORO = gruppo.prep.lavoro
        for c in compiti:
            yield funzione(c)
        return
    yield from gruppo.imap(funzione, compiti)


# ------------------------------------------------------------------ la classifica (docs/89 §3 passi 3–5)
@dataclass
class Studio:
    """
    La cella 1 (docs/89): la config (portafoglio ancora vuoto), la cartella studio_<impronta>, i pezzi, il pezzo di
    ricerca di ogni moneta con gli indicatori (`dfs`) e i suoi costi, i blocchi, i valori degeneri (`rimaste`,
    `tolte`) e la classifica (generatore.COLONNE_CLASSIFICA). `letto` = True se riletto dal disco.
    """
    config: dict
    cartella: str
    pezzi: object
    dfs: dict
    costi: dict
    blocchi: list
    rimaste: dict
    tolte: list
    classifica: pd.DataFrame
    letto: bool
    durata_s: float
    profilo: dict = field(default_factory=dict)        # docs/95: la copia del profilo nella cartella studio_…


def cartella_studio(config: dict, cartella_dati) -> str:
    """dati/fabbrica/<LISTA>_<TF>/studio_<impronta_studio[:12]>."""
    return os.path.join(cartella_asset(cartella_dati, config["monete"], config["timeframe"]),
                        "studio_" + impronta_studio(config)[:12])


def _impronte_studio(config: dict, pezzi) -> dict:
    """Quello da cui dipendono classifica e valori degeneri: la config (senza le scelte) e i pezzi di ricerca."""
    return {"impronta_studio": impronta_studio(config),
            "impronte_ricerca": {m: pezzi[m].impronte["ricerca"] for m in config["monete"]}}


def righe_prove_classifica(id_studio: str, classifica: pd.DataFrame) -> list[dict]:
    """Le prove della classifica (docs/89 §6): una per trigger e lato misurato, «CLASSIFICA_H21_E36_short»; trade =
    eventi, ev_atr = il guadagno medio lordo, t = NaN (la classifica non ha un t)."""
    H = classifica.attrs["orizzonte"]
    return [{"id_ricerca": id_studio, "pezzo": PEZZO, "fase": FASE_CLASSIFICA, "teoria": FASE_CLASSIFICA,
             "id_strategia": f"CLASSIFICA_H{H}_{r['blocco']}_{r['lato']}", "trade": int(r["eventi"]),
             "ev_atr": float(r["lordo_atr"]), "t": math.nan} for r in classifica.to_dict("records")]


def _leggi_studio(cartella: str, config: dict, pezzi):
    """(rimaste, tolte, classifica) dal file della cella 1, se c'è e se le impronte sono quelle; altrimenti None."""
    percorso = os.path.join(cartella, FILE_STUDIO)
    if not os.path.exists(percorso):
        return None
    with open(percorso, encoding="utf-8") as f:
        dati = json.loads(f.read())
    if {k: dati.get(k) for k in ("impronta_studio", "impronte_ricerca")} != _impronte_studio(config, pezzi):
        return None
    from .generatore import COLONNE_CLASSIFICA
    rimaste = {(n, int(lato)): tuple(comb) for n, lato, comb in dati["rimaste"]}
    classifica = pd.DataFrame(dati["classifica"], columns=COLONNE_CLASSIFICA)
    # «simile» resta com'è stata scritta: il nome del trigger o None (pandas legge null come NaN)
    classifica["simile"] = pd.Series([x["simile"] for x in dati["classifica"]], dtype=object)
    classifica.attrs["orizzonte"] = int(config["classifica"]["orizzonte"])
    return rimaste, list(dati["tolte"]), classifica


def _scrivi_studio(cartella: str, config: dict, pezzi, rimaste: dict, tolte: list, classifica: pd.DataFrame) -> None:
    os.makedirs(cartella, exist_ok=True)
    percorso = os.path.join(cartella, FILE_STUDIO)
    contenuto = {**_impronte_studio(config, pezzi),
                 "rimaste": [[n, lato, [dict(c) for c in comb]] for (n, lato), comb in rimaste.items()],
                 "tolte": tolte, "classifica": classifica.to_dict("records")}
    with open(percorso + ".tmp", "w", encoding="utf-8") as f:
        f.write(registro.json_riga(contenuto) + "\n")
    os.replace(percorso + ".tmp", percorso)


def studia(config: dict, pezzi, cartella_dati, dfs: dict | None = None, caches: dict | None = None,
           controllo: ControlloLista | None = None) -> Studio:
    """
    La cella 1 (docs/89 §3 passi 3 e 4; vedi la testa del file): valori degeneri e classifica sul pezzo di ricerca,
    o riletti da studio.json se le impronte sono quelle. Le prove della classifica si scrivono nel conto ogni volta
    (quelle già scritte si saltano: mai due volte). `dfs`, `caches`, `controllo`: quelli della ricerca, se ci sono già
    (prepara); altrimenti si fanno qui.
    """
    t0 = time.perf_counter()
    controlla_config(config)
    cartella = cartella_studio(config, cartella_dati)
    pezzi.usa_profilo(copia_profilo(cartella, pezzi.profilo))       # docs/95: se la copia c'è, vale la copia
    imposta_mercato(pezzi.profilo)
    monete = list(config["monete"])
    if dfs is None:
        dfs = {m: indicatori_pezzo(pezzi[m], PEZZO) for m in monete}
    costi = {m: pezzi[m].costi(PEZZO) for m in monete}
    blocchi = blocchi_da_config(config)
    letto = _leggi_studio(cartella, config, pezzi)
    if letto is not None:
        rimaste, tolte, classifica = letto
    else:
        if caches is None:
            comune = MemoriaComune(LIMITE_CACHE_MB)
            caches = {m: Cache(dfs[m], LIMITE_CACHE_MB, comune) for m in monete}
        controllo = controllo or ControlloLista({m: ControlloDegenerazione(caches[m]) for m in monete})
        lati = lati_config(config)
        H = int(config["classifica"]["orizzonte"])
        richieste = richieste_degeneri(blocchi, lati)
        basi, segnali = {}, {}
        for m in monete:                       # una moneta alla volta (docs/82 §14.7)
            controllo.controlli[m].esiti(richieste)
            segnali[m] = segnali_trigger(blocchi, caches[m], lati)
            basi[m] = base_moneta(dfs[m], specifiche(m, pezzi.profilo)["pip"], [H], costi[m]["commission"],
                                  spread_barre(dfs[m], costi[m]), commissione_barre(dfs[m], costi[m]))
        rimaste, tolte = togli_degeneri(blocchi, caches, lati, controllo)
        classifica = classifica_dei_trigger(blocchi, lati, rimaste, basi, segnali, config["classifica"])
        classifica.attrs["orizzonte"] = H
        del basi, segnali
        _scrivi_studio(cartella, config, pezzi, rimaste, tolte, classifica)
    registro.FileProve(cartella).aggiungi(righe_prove_classifica(os.path.basename(cartella), classifica))
    return Studio(config, cartella, pezzi, dfs, costi, blocchi, rimaste, tolte, classifica, letto is not None,
                  time.perf_counter() - t0, pezzi.profilo)


def curva_portafoglio(studio: Studio, portafoglio: dict) -> pd.DataFrame:
    """
    (docs/89 §3 passo 5) La curva dell'orizzonte dei trigger del `portafoglio` ({1: [...], -1: [...]}), da 1 a 2 × H
    teorico (classifica.curva_orizzonte), sul pezzo di ricerca dello studio. Le maschere sono quelle della classifica
    (valori centrali), rifatte qui per i soli trigger del portafoglio.
    """
    import numpy as np
    monete = list(studio.config["monete"])
    barre = _barre_trigger(studio, portafoglio)
    eventi = {lato: {m: (np.concatenate([barre[lato, n][m] for n in nomi]) if nomi else np.zeros(0, dtype=np.int64))
                     for m in monete} for lato, nomi in portafoglio.items()}
    costi = {m: Costi(studio.dfs[m], studio.costi[m]) for m in monete}
    return curva_orizzonte(studio.dfs, {m: specifiche(m, studio.profilo)["pip"] for m in monete}, eventi,
                           2 * int(studio.config["classifica"]["orizzonte"]), costi)


def _barre_trigger(studio: Studio, portafoglio: dict) -> dict:
    """{(lato, trigger): {symbol: barre dei segnali}} sul pezzo di ricerca, con le maschere della classifica (valori
    centrali), per i trigger di `portafoglio` ({1: [...], -1: [...]})."""
    import numpy as np
    per_nome = {b.nome: b for b in studio.blocchi}
    comune = MemoriaComune(LIMITE_CACHE_MB)
    out = {}
    for lato, nomi in portafoglio.items():
        for m in studio.config["monete"]:
            cache = Cache(studio.dfs[m], LIMITE_CACHE_MB, comune)
            for n in nomi:
                b = per_nome[n]
                out.setdefault((lato, n), {})[m] = np.flatnonzero(b.maschera(cache, lato, b.centrali() if b.parametri
                                                                              else None))
    return out


def curve_trigger(studio: Studio, trigger: dict) -> pd.DataFrame:
    """
    (12/12, docs/93 §10) Le curve dei grafici della cella 1: per ogni trigger di `trigger` ({1: [...], -1: [...]}) il
    guadagno medio lordo da 1 a 2 × H teorico barre, sul pezzo di ricerca, come curva_portafoglio ma trigger per
    trigger; in più, per lato, il gruppo «tutti» (i trigger del lato insieme: il costo medio, come la cella 2).
    Colonne: lato, trigger («tutti» per il gruppo), e quelle di classifica.curve_gruppi. Non è una prova.
    """
    import numpy as np
    from .classifica import curve_gruppi
    monete = list(studio.config["monete"])
    barre = _barre_trigger(studio, trigger)
    gruppi = {}
    for lato, nomi in trigger.items():
        for n in nomi:
            gruppi[lato, n] = (lato, barre[lato, n])
        if nomi:
            gruppi[lato, "tutti"] = (lato, {m: np.concatenate([barre[lato, n][m] for n in nomi]) for m in monete})
    costi = {m: Costi(studio.dfs[m], studio.costi[m]) for m in monete}
    t = curve_gruppi(studio.dfs, {m: specifiche(m, studio.profilo)["pip"] for m in monete}, gruppi,
                     2 * int(studio.config["classifica"]["orizzonte"]), costi)
    t.insert(0, "trigger", [g[1] for g in t["gruppo"]])
    t.insert(0, "lato", ["long" if g[0] == 1 else "short" for g in t["gruppo"]])
    return t.drop(columns="gruppo")


# ------------------------------------------------------------------ la preparazione
def conti_ricerca(config: dict, blocchi, rimaste: dict) -> dict:
    """
    Senza dati, dai valori degeneri dello studio: i blocchi tenuti ({lato: trigger del portafoglio + filtri rimasti}),
    le teorie del turno 1, le T+F, i filtri del lato che ne ha di più, il turno 2 al massimo e il massimo del budget
    (config.budget_massimo). La cella 3 ne fa il tetto; prepara lo controlla.
    """
    lati = lati_config(config)
    filtri = filtri_rimasti(blocchi, lati, rimaste)
    for lato in lati:
        for n in config["portafoglio"][NOME_LATO[lato]]:
            if not disponibile(n, lato, rimaste):
                raise ValueError(f"portafoglio: {n} {NOME_LATO[lato]} è uscito con i valori degeneri: toglilo "
                                 "(rilancia la cella 2).")
    tenuti = {lato: list(config["portafoglio"][NOME_LATO[lato]]) + filtri[lato] for lato in lati}
    teorie = teorie_turno_1(config, blocchi, tenuti)
    per_nome = {b.nome: b for b in blocchi}
    teorie_tf = sum(1 for t in teorie if len(t.filtri) == 1)
    filtri_max = max(sum(1 for n in tenuti[lato] if per_nome[n].tipo == "filtro") for lato in lati)
    return {"tenuti": tenuti, "teorie": teorie, "teorie_tf": teorie_tf, "filtri_max": filtri_max,
            "turno_2_massimo": massimo_turno_2(config, teorie_tf, filtri_max),
            "massimo": budget_massimo(len(teorie), config, teorie_tf, filtri_max)}


@dataclass
class Preparazione:
    """
    Indicatori, valori degeneri e classifica (dallo studio), teorie del turno 1 e budget: tutto quello che si fa prima
    della prima prova. `dfs` e `costi` = {symbol: …} (il pezzo di ricerca di ogni moneta, con gli indicatori).
    `tenuti` = {lato: i trigger del portafoglio e i filtri rimasti}; `classifica` = la tabella dello studio; `teorie` =
    quelle del turno 1; `turno_2_massimo` = le teorie del turno 2 al massimo; `studio_letto` = True se la classifica
    viene dal file della cella 1. `orizzonti` = {(trigger, lato): (H del lato,)}: le durate delle uscite.
    """
    config: dict
    dfs: dict
    costi: dict
    blocchi: list
    lati: list
    rimaste: dict
    tolte: list
    teorie: list
    resoconto: dict
    budget_massimo: int
    lavoro: _Lavoro
    durata_s: float
    tenuti: dict = field(default_factory=dict)
    classifica: pd.DataFrame = field(default_factory=pd.DataFrame)
    turno_2_massimo: int = 0
    studio_letto: bool = False
    orizzonti: dict = field(default_factory=dict)
    file_indicatori: dict = field(default_factory=dict)   # docs/91 §2: {symbol: (percorso, impronta)} per i processi
    profilo: dict = field(default_factory=dict)           # docs/95: il profilo della ricerca, per i processi

    def per_processi(self) -> tuple:
        return (self.config, self.file_indicatori, self.costi, self.rimaste, self.lavoro.controllo.stato(),
                self.orizzonti, self.profilo)


def massimo_turno_2(config: dict, teorie_tf: int, filtri_lato_max: int) -> int:
    """Le teorie del turno 2 al massimo (docs/82 §11.5): min(teorie_turno_2, T+F del turno 1) × (filtri − 1)."""
    if not any(m["filtri"][1] >= 2 for m in config["modelli"]):
        return 0
    return min(config["budget"]["teorie_turno_2"], teorie_tf) * max(filtri_lato_max - 1, 0)


def posti_per_lato(righe: list[dict], posti: int) -> list[dict]:
    """
    Le teorie che prendono i `posti` del turno 2 e dell'altopiano (docs/105): prima le migliori `posti` // 2 di ogni
    lato; i posti rimasti liberi vanno alle migliori rimaste, di qualunque lato. `righe` = le teorie tenute, già
    ordinate dalla migliore (t decrescente, poi id); le scelte escono nello stesso ordine.
    """
    lati = [r["teoria"].split("|")[0] for r in righe]          # «L» o «S», l'inizio dell'id della teoria
    prime = [i for lato in ("L", "S") for i in [k for k, x in enumerate(lati) if x == lato][: posti // 2]]
    gia = set(prime)
    altre = [i for i in range(len(righe)) if i not in gia]
    return [righe[i] for i in sorted(prime + altre[: posti - len(prime)])]


def prepara(config: dict, pezzi, cartella_dati) -> Preparazione:
    """
    Sul solo pezzo di ricerca di ogni moneta: lo studio (valori degeneri e classifica, riletti dalla cartella della
    cella 1 se le impronte sono quelle, altrimenti rifatti), poi le teorie del turno 1 dei trigger del portafoglio e il
    budget massimo, che non deve superare il totale della config (controlla_budget).
    """
    t0 = time.perf_counter()
    imposta_mercato(pezzi.profilo)
    monete = list(config["monete"])
    dfs = {m: indicatori_pezzo(pezzi[m], PEZZO) for m in monete}
    comune = MemoriaComune(LIMITE_CACHE_MB)
    caches = {m: Cache(dfs[m], LIMITE_CACHE_MB, comune) for m in monete}
    controllo = ControlloLista({m: ControlloDegenerazione(caches[m]) for m in monete})
    studio = studia(config, pezzi, cartella_dati, dfs, caches, controllo)
    blocchi, lati, rimaste = studio.blocchi, lati_config(config), studio.rimaste
    conti = conti_ricerca(config, blocchi, rimaste)
    if not conti["teorie"]:
        raise ValueError("nessuna teoria: il portafoglio è vuoto (alla cella 2 scegli almeno un trigger) o tutti i "
                         "blocchi sono usciti.")
    tenuti, teorie = conti["tenuti"], conti["teorie"]
    resoconto = resoconto_teorie(config, blocchi, tenuti, rimaste, teorie)
    massimo = controlla_budget(len(teorie), config, conti["teorie_tf"], conti["filtri_max"])
    orizzonti = orizzonti_portafoglio(config)
    lavoro = _Lavoro(config, dfs, studio.costi, rimaste, caches=caches, controllo=controllo, orizzonti=orizzonti)
    file_indicatori = {m: (percorso_indicatori(m, config["timeframe"], PEZZO), impronta_indicatori(pezzi[m], PEZZO))
                       for m in monete}
    return Preparazione(config, dfs, studio.costi, blocchi, lati, rimaste, studio.tolte, teorie, resoconto, massimo,
                        lavoro, time.perf_counter() - t0, tenuti, studio.classifica, conti["turno_2_massimo"],
                        studio.letto, orizzonti, file_indicatori, pezzi.profilo)


# ------------------------------------------------------------------ i file della ricerca
def _leggi_jsonl(percorso: str) -> list[dict]:
    registro.togli_riga_rotta(percorso)
    if not os.path.exists(percorso):
        return []
    with open(percorso, encoding="utf-8") as f:
        return [json.loads(r) for r in f.read().splitlines() if r]


def _aggiungi_jsonl(percorso: str, oggetto: dict) -> None:
    with open(percorso, "a", encoding="utf-8") as f:
        f.write(registro.json_riga(oggetto) + "\n")


def _scrivi_stato(cartella: str, stato: dict) -> None:
    percorso = os.path.join(cartella, FILE_STATO)
    with open(percorso + ".tmp", "w", encoding="utf-8") as f:
        json.dump(stato, f, ensure_ascii=False, indent=2)
    os.replace(percorso + ".tmp", percorso)


def _righe_prove(id_ricerca: str, teoria: str, righe) -> list[dict]:
    return [{"id_ricerca": id_ricerca, "pezzo": PEZZO, "fase": r["fase"], "teoria": teoria, "id_strategia": r["id"],
             "trade": r["trade"], "ev_atr": r["ev_atr"], "t": r["t"]} for r in righe]


def _controlla_gia_fatte(fatte: list[dict], attese: list[str], nome: str) -> None:
    ids = [r["teoria"] for r in fatte]
    if ids != attese[: len(ids)]:
        raise ValueError(f"{nome}: le teorie già scritte non sono quelle di questa ricerca, nello stesso ordine: "
                         "la ripresa si ferma (la cartella è stata toccata o i dati sono cambiati).")


# ------------------------------------------------------------------ il registro della ricerca
def _evento_avvio(id_ricerca, config, pezzi, prep: Preparazione) -> dict:
    return {"tipo": "avvio_ricerca", "id_ricerca": id_ricerca, "impronta_config": impronta_config(config),
            "monete": list(config["monete"]), "timeframe": config["timeframe"], "impronte_dati": pezzi.impronte,
            "barre": {"ricerca": pezzi.barre("ricerca"), "selezione": pezzi.barre("selezione")},
            "teorie": prep.resoconto, "classifica_misurati": len(prep.classifica),
            "portafoglio": config["portafoglio"], "durata": config["durata"], "degeneri_avvio": prep.tolte,
            "tenuti": {NOME_LATO[lato]: n for lato, n in prep.tenuti.items()}, "turno_2_massimo": prep.turno_2_massimo,
            "budget_massimo": prep.budget_massimo}


def _registra_avvio(base: str, evento: dict) -> None:
    """Scrive l'avvio una volta sola; a una ripresa controlla che dati e teorie siano gli stessi."""
    for e in registro.leggi_registro(base):
        if e.get("tipo") == "avvio_ricerca" and e.get("id_ricerca") == evento["id_ricerca"]:
            for k in ("impronta_config", "impronte_dati", "teorie", "degeneri_avvio", "tenuti"):
                if (json.dumps(e.get(k), sort_keys=True, default=registro.nativo)
                        != json.dumps(json.loads(registro.json_riga(evento[k])), sort_keys=True)):
                    raise ValueError(f"ripresa di {evento['id_ricerca']}: «{k}» è cambiato dall'avvio "
                                     "(i dati o il codice sono diversi): la ricerca si ferma.")
            if e.get("macchina") == registro.macchina():
                return
    registro.scrivi_evento(base, evento)


# ------------------------------------------------------------------ l'esito
@dataclass
class EsitoRicerca:
    id_ricerca: str
    cartella: str
    finita: bool
    imbuto: dict
    passo_1: pd.DataFrame
    passo_2: pd.DataFrame
    sopravvissute: pd.DataFrame
    prove: int                       # le righe di questa ricerca nel file delle prove di questa macchina
    budget_massimo: int
    degeneri_avvio: list
    degeneri_altopiano: list
    resoconto: dict
    durata_s: float
    tempi: dict = field(default_factory=dict)
    selezione: "sel_mod.Selezione | None" = None
    conto: dict = field(default_factory=dict)
    classifica: pd.DataFrame = field(default_factory=pd.DataFrame)    # docs/89: la classifica dello studio


def _tabelle(ris_1: list[dict], ris_2: list[dict], al_passo_2: list[str], ris_t2: list[dict] = ()):
    """passo_1: una riga per teoria dei due turni (colonna «turno»: 1 o 2); passo_2; le sopravvissute."""
    entrano = set(al_passo_2)
    p1 = pd.DataFrame([{"teoria": r["teoria"], "turno": turno, "punti_ammessi": r["punti_ammessi"],
                        "prove": len(r["prove"]), "tenuta": r["migliore"] is not None,
                        "t": r["t"] if r["t"] is not None else math.nan, "id_strategia": r["migliore"],
                        "al_passo_2": r["teoria"] in entrano}
                       for turno, ris in ((1, ris_1), (2, ris_t2)) for r in ris],
                      columns=["teoria", "turno", "punti_ammessi", "prove", "tenuta", "t", "id_strategia",
                               "al_passo_2"])
    righe = []
    for r in ris_2:
        s = r["scelta"] or {}
        righe.append({"teoria": r["teoria"], "prove_altopiano": r["prove_altopiano"],
                      "esito": r["esito"], "motivo": r["motivo"], "id_strategia": s.get("id"),
                      "t": s.get("t", math.nan), "ev_atr": s.get("ev_atr", math.nan),
                      "ev_bp": s.get("ev_bp", math.nan), "trade": s.get("trade", 0),
                      "valori": json.dumps(s.get("valori"), ensure_ascii=False, sort_keys=True) if s else None})
    p2 = pd.DataFrame(righe, columns=["teoria", "prove_altopiano", "esito", "motivo", "id_strategia", "t", "ev_atr",
                                      "ev_bp", "trade", "valori"])
    vive = p2[p2["esito"] == "regge"].sort_values(["t", "teoria"], ascending=[False, True]).reset_index(drop=True)
    return p1, p2, vive


def _degeneri_altopiano(ris_2: list[dict], tolte: list[dict]) -> list[dict]:
    """Le combinazioni nuove trovate degeneri durante l'altopiano, una volta ciascuna, con quante teorie."""
    gia = {(t["blocco"], t["lato"], json.dumps(t["valori"], sort_keys=True)) for t in tolte}
    out: dict = {}
    for r in ris_2:
        for d in r["degeneri"]:
            k = (d["blocco"], d["lato"], json.dumps(d["valori"], sort_keys=True))
            if k in gia:
                continue
            if k not in out:
                out[k] = {**{c: d[c] for c in ("blocco", "lato", "valori", "esito", "quota_vere")}, "teorie": 0,
                          "volte": 0}
            out[k]["teorie"] += 1
            out[k]["volte"] += d["volte"]
    return [out[k] for k in sorted(out)]


# ------------------------------------------------------------------ il lancio
def lancia(config: dict, cartella_dati, *, ferma_dopo: int | None = None, verbose: bool = True,
           data: str | None = None, avanzamento: Callable[[dict], None] | None = None,
           profilo: dict | None = None) -> EsitoRicerca:
    """
    La ricerca: studio (riletto), turno 1, turno 2, altopiano, selezione (vedi la testa del file). Se la stessa config è già stata
    lanciata, riprende da dove era. `ferma_dopo` = fermati dopo tante teorie, contate su turni e passo 2 (per i
    collaudi della ripresa). `avanzamento` (L5a, 08/11): chiamata dopo ogni teoria scritta con {fase («turno 1»,
    «turno 2», «altopiano»), numero, totale, prove, prove_ora, secondi, budget_massimo}; prove_ora = le prove di questa
    chiamata, secondi = da quando è partita. Non cambia nulla della ricerca. `profilo` (docs/95, K1): il profilo da
    copiare nella cartella della ricerca se la copia manca (la cella 3 passa quello della classifica); senza, quello di
    oggi in profili/. Se la copia c'è, vale la copia.
    """
    t_inizio = time.perf_counter()
    controlla_config(config)
    monete, timeframe, processi = config["monete"], config["timeframe"], config["processi"]
    id_ricerca = salva_config(config, cartella_dati, data)
    base = cartella_asset(cartella_dati, monete, timeframe)
    cartella = os.path.join(base, id_ricerca)
    profilo = copia_profilo(cartella, profilo if profilo is not None else leggi_profilo(nome_profilo(monete)))
    pezzi = carica_pezzi(monete, timeframe, Confini.da_config(config["confini"]), cartella_dati, profilo)
    prep = prepara(config, pezzi, cartella_dati)
    _registra_avvio(base, _evento_avvio(id_ricerca, config, pezzi, prep))
    prove = registro.FileProve(cartella)
    per_id = {t.id: t for t in prep.teorie}
    tempi = {"preparazione_s": prep.durata_s, "studio_letto": prep.studio_letto}
    fatte_ora = [0]                  # teorie finite in questa chiamata, turni e passo 2
    prove_prima = len(prove)

    def scrivi(percorso, ris, nome_fase, numero, totale):
        prove.aggiungi(_righe_prove(id_ricerca, ris["teoria"], ris["prove"]))
        _aggiungi_jsonl(percorso, ris)
        fatte_ora[0] += 1
        if avanzamento is not None:
            avanzamento({"fase": nome_fase, "numero": numero, "totale": totale, "prove": len(prove),
                         "prove_ora": len(prove) - prove_prima, "secondi": time.perf_counter() - t_inizio,
                         "budget_massimo": prep.budget_massimo})
        if verbose and (numero % 50 == 0 or numero == totale):
            print(f"  {nome_fase}: teoria {numero} di {totale}, {len(prove)} prove, "
                  f"{time.perf_counter() - t_inizio:.0f} s", flush=True)

    def basta() -> bool:
        return ferma_dopo is not None and fatte_ora[0] >= ferma_dopo

    def stato(fase, **altro):
        _scrivi_stato(cartella, {"id_ricerca": id_ricerca, "fase": fase, "teorie": len(prep.teorie), **altro})

    def turno(gruppo, percorso, teorie, funzione, nome_fase, nome_file):
        """Le teorie di un turno non ancora scritte (con i processi del gruppo), poi tutte quelle su disco."""
        gia = _leggi_jsonl(percorso)
        _controlla_gia_fatte(gia, [t if isinstance(t, str) else t.id for t in teorie], nome_file)
        da_fare = teorie[len(gia):]
        if da_fare and not basta():
            for numero, ris in enumerate(_in_ordine(funzione, da_fare, gruppo), start=len(gia) + 1):
                scrivi(percorso, ris, nome_fase, numero, len(teorie))
                if basta():
                    break
        return _leggi_jsonl(percorso)

    if verbose:
        print(f"Ricerca {id_ricerca}: turno 1 {len(prep.teorie)} teorie, turno 2 al massimo {prep.turno_2_massimo}, "
              f"budget massimo {prep.budget_massimo} prove, {processi} processi", flush=True)

    # un solo gruppo di processi per turno 1, turno 2 e altopiano (docs/91 §5): chiuso all'uscita dal blocco
    with _Gruppo(prep, processi) as gruppo:
        # ---------------------------------------------------------- passo 1, turno 1
        t0 = time.perf_counter()
        ris_1 = turno(gruppo, os.path.join(cartella, FILE_PASSO_1), prep.teorie, _fai_passo_1, "turno 1", "turno 1")
        tempi["turno_1_s"] = time.perf_counter() - t0
        if len(ris_1) < len(prep.teorie):
            stato("turno_1", fatte_turno_1=len(ris_1))
            return _esito(id_ricerca, cartella, False, prep, ris_1, [], [], prove, t_inizio, tempi)

        # ---------------------------------------------------------- passo 1, turno 2 (docs/82 §11.4)
        t0 = time.perf_counter()
        tf = sorted((r for r in ris_1 if r["migliore"] is not None and len(per_id[r["teoria"]].filtri) == 1),
                    key=lambda r: (-r["t"], r["teoria"]))
        scelte = [per_id[r["teoria"]] for r in posti_per_lato(tf, config["budget"]["teorie_turno_2"])]
        teorie_2 = teorie_turno_2(scelte, config, prep.blocchi, prep.tenuti)
        per_id.update({t.id: t for t in teorie_2})
        stato("turno_2", fatte_turno_1=len(ris_1), teorie_turno_2=len(teorie_2))
        ris_t2 = turno(gruppo, os.path.join(cartella, FILE_TURNO_2), teorie_2, _fai_turno_2, "turno 2", "turno 2")
        tempi["turno_2_s"] = time.perf_counter() - t0
        if len(ris_t2) < len(teorie_2):
            stato("turno_2", fatte_turno_1=len(ris_1), teorie_turno_2=len(teorie_2), fatte_turno_2=len(ris_t2))
            return _esito(id_ricerca, cartella, False, prep, ris_1, [], [], prove, t_inizio, tempi, ris_t2=ris_t2,
                          n_turno_2=len(teorie_2))

        # ---------------------------------------------------------- passo 2: l'altopiano, dalle teorie dei due turni
        tenute = sorted((r for r in ris_1 + ris_t2 if r["migliore"] is not None), key=lambda r: (-r["t"], r["teoria"]))
        al_passo_2 = [r["teoria"] for r in posti_per_lato(tenute, config["budget"]["teorie_passo_2"])]
        stato("passo_2", fatte_turno_1=len(ris_1), fatte_turno_2=len(ris_t2), al_passo_2=len(al_passo_2))
        t0 = time.perf_counter()
        righe_1 = {r["teoria"]: r["prove"] for r in ris_1 + ris_t2}
        compiti = [(per_id[t], righe_1[t]) for t in al_passo_2]
        gia = _leggi_jsonl(os.path.join(cartella, FILE_PASSO_2))
        _controlla_gia_fatte(gia, al_passo_2, "passo 2")
        p2 = os.path.join(cartella, FILE_PASSO_2)
        if compiti[len(gia):] and not basta():
            for numero, ris in enumerate(_in_ordine(_fai_passo_2, compiti[len(gia):], gruppo), start=len(gia) + 1):
                scrivi(p2, ris, "altopiano", numero, len(al_passo_2))
                if basta():
                    break
        tempi["passo_2_s"] = time.perf_counter() - t0
        ris_2 = _leggi_jsonl(p2)
        if len(ris_2) < len(al_passo_2):
            stato("passo_2", fatte_turno_1=len(ris_1), fatte_turno_2=len(ris_t2), al_passo_2=len(al_passo_2),
                  fatte_passo_2=len(ris_2))
            return _esito(id_ricerca, cartella, False, prep, ris_1, ris_2, al_passo_2, prove, t_inizio, tempi,
                          ris_t2=ris_t2, n_turno_2=len(teorie_2))

    pezzi.verifica_impronte()
    # ---------------------------------------------------------- selezione (P6)
    t0 = time.perf_counter()
    _, _, vive = _tabelle(ris_1, ris_2, al_passo_2, ris_t2)
    selezione = _selezione(cartella, vive, pezzi, config, id_ricerca, prove)
    pezzi.verifica_impronte()
    tempi["selezione_s"] = time.perf_counter() - t0
    k = registro.conto_prove(cartella_dati, monete, timeframe)
    conto = {"questa_ricerca": sum(1 for c in prove.chiavi if c[0] == id_ricerca), "asset": k,
             "soglia_da_leggere": soglia_rumore(k) if k else None}
    selezione = sel_mod.con_conto(selezione, conto)
    esito = _esito(id_ricerca, cartella, True, prep, ris_1, ris_2, al_passo_2, prove, t_inizio, tempi, selezione,
                   conto, ris_t2=ris_t2, n_turno_2=len(teorie_2))
    if not any(e.get("tipo") == "fine_ricerca" and e.get("id_ricerca") == id_ricerca
               and e.get("macchina") == registro.macchina() for e in registro.leggi_registro(base)):
        registro.scrivi_evento(base, {
            "tipo": "fine_ricerca", "id_ricerca": id_ricerca, "impronta_config": impronta_config(config),
            "imbuto": esito.imbuto, "degeneri_altopiano": esito.degeneri_altopiano, "prove": conto,
            "sopravvissute": esito.sopravvissute[["teoria", "id_strategia", "t"]].to_dict("records"),
            "selezione": selezione.tabella[["teoria", "id_strategia", "t", "esito", "motivo"]].to_dict("records")})
    stato("finita", fatte_turno_1=len(ris_1), fatte_turno_2=len(ris_t2), al_passo_2=len(al_passo_2),
          fatte_passo_2=len(ris_2), prove=esito.prove)
    return esito


def _selezione(cartella, vive, pezzi, config, id_ricerca, prove) -> "sel_mod.Selezione":
    """La selezione delle sopravvissute; scritta una volta in selezione.json e da lì riletta (ripresa)."""
    percorso = os.path.join(cartella, FILE_SELEZIONE)
    if not os.path.exists(percorso):
        s = sel_mod.seleziona(vive, pezzi, config, id_ricerca, prove)
        testo = registro.json_riga({k: getattr(s, k).to_dict("records") for k in ("tabella", "famiglie",
                                                                                  "sovrapposizioni", "per_moneta")})
        with open(percorso + ".tmp", "w", encoding="utf-8") as f:
            f.write(testo + "\n")
        os.replace(percorso + ".tmp", percorso)
    with open(percorso, encoding="utf-8") as f:
        dati = json.loads(f.read())
    tabella = pd.DataFrame(dati["tabella"], columns=sel_mod.COLONNE)
    if list(tabella["id_strategia"]) != list(dict.fromkeys(vive["id_strategia"])):
        raise ValueError(f"{percorso}: le strategie non sono le sopravvissute di questa ricerca: la ripresa si ferma.")
    return sel_mod.Selezione(tabella, pd.DataFrame(dati["famiglie"]), pd.DataFrame(dati["sovrapposizioni"]),
                             per_moneta=pd.DataFrame(dati["per_moneta"], columns=sel_mod.COLONNE_MONETA))


def _esito(id_ricerca, cartella, finita, prep, ris_1, ris_2, al_passo_2, prove, t_inizio, tempi, selezione=None,
           conto=None, ris_t2=(), n_turno_2: int | None = None) -> EsitoRicerca:
    """L'esito, anche a metà. imbuto (docs/89): classifica (trigger e lati misurati), portafoglio (trigger), turno_1 (teorie),
    turno_1_tenute, turno_2 (teorie; 0 finché il turno 1 non è finito), turno_2_tenute, passo_2 (teorie fatte
    all'altopiano, docs/82 §16), altopiano (quelle che reggono), e a ricerca finita selezione e scelte."""
    p1, p2, vive = _tabelle(ris_1, ris_2, al_passo_2, ris_t2)
    tenute = p1.groupby("turno")["tenuta"].sum() if len(p1) else {}
    imbuto = {"classifica": len(prep.classifica),
              "portafoglio": sum(len(v) for v in prep.config["portafoglio"].values()),
              "turno_1": len(prep.teorie), "turno_1_tenute": int(tenute.get(1, 0)) if len(p1) else 0,
              "turno_2": int(n_turno_2 or 0), "turno_2_tenute": int(tenute.get(2, 0)) if len(p1) else 0,
              "passo_2": len(ris_2), "altopiano": len(vive)}
    if selezione is not None:
        t = selezione.tabella
        imbuto["selezione"] = int((t["esito"] != "scartata").sum())
        imbuto["scelte"] = int((t["esito"] == "scelta").sum())
    return EsitoRicerca(id_ricerca, cartella, finita, imbuto, p1, p2, vive,
                        sum(1 for k in prove.chiavi if k[0] == id_ricerca), prep.budget_massimo, prep.tolte,
                        _degeneri_altopiano(ris_2, prep.tolte), prep.resoconto, time.perf_counter() - t_inizio, tempi,
                        selezione, dict(conto or {}), prep.classifica)
