"""
La config della fabbrica (docs/82 P2 e §6, lavoro L3a).

    config = leggi_config("…/config.json")       # controlla campi e intervalli, si ferma se manca qualcosa
    impronta_config(config)                       # sha256 del contenuto in forma ordinata, seme compreso, processi esclusi
    id_ricerca = salva_config(config, "dati")     # dati/fabbrica/<LISTA>_<TIMEFRAME>/<id>/config.json
    config_standard(["BINANCE_PERP_BTCUSDT", "BINANCE_PERP_ETHUSDT"], "M15")
    nome_lista(monete)                            # «BINANCE_PERP_BTCUSDT+ETHUSDT»; una moneta: «BINANCE_PERP_BTCUSDT»
    confini_standard("M15", ultima_barra, prima_barra)   # (09/11) fino all'ultima mezzanotte UTC chiusa; (14/11) inizio

- Stessa impronta = stessa ricerca, che si può riprendere: salva_config ritorna la cartella che c'è già. Impronta
  diversa = ricerca nuova. Un file già scritto non si sovrascrive mai.
- `processi` non entra nell'impronta (08/11): non cambia i risultati (collaudato: 1 processo = 3 processi), quindi la
  stessa ricerca si può riprendere con un altro numero di processi. Il config.json resta quello del primo salvataggio.
- I campi sono quelli di §6, né uno di più né uno di meno. Timeframe da M1 a D1. Sullo spot solo long.
- Il budget non si supera mai: budget_massimo è il conto dei massimi per teoria (§5), e controlla_budget si ferma se
  supera il totale prima di partire. Così non dipende dall'ordine delle teorie.
- C2 (docs/82 §11, D5 = B): solo la versione 2, una strada sola. In `budget` la chiave `teorie_turno_2` (le teorie T+F
  del turno 1 a cui il turno 2 aggiunge un secondo filtro). Il totale della config standard è il tetto (D6): il
  massimo arrotondato in su ai 10.000 (tetto_budget). La cella 1 lo calcola sui blocchi tenuti del pezzo di ricerca;
  senza dati, config_standard usa il massimo con tutti i blocchi (mai più piccolo). I blocchi standard sono tutto il
  catalogo (C1), più RSI, Donchian, ADX e ATR relativo, e le tre uscite.
- Dal 15/11 (docs/82 §12, D4 = A) solo la versione 3: RSI, Donchian, ADX e ATR relativo sul valore standard
  (blocchi.VALORI_STANDARD), in barre. budget_massimo non cambia (D3 = A): il tetto per teoria resta 40.
- Dal 20/11 (docs/82 §14) solo la versione 5: la fabbrica lavora su una LISTA di monete dello stesso exchange e
  mercato (`monete` al posto di `symbol`; una moneta sola è una lista di una). Nella fabbrica decide l'ATR: `ev_min`
  della condizione 1 è in ATR; la condizione 2 non ha più P(EV<0) (§14.3). La cartella della lista è
  dati/fabbrica/<EXCHANGE>_<MERCATO>_<COPPIA>+<COPPIA>…_<TIMEFRAME>: con una moneta è quella di prima, così le ricerche
  della versione 4 di quella moneta restano nel suo conto.
- Dal 22/11 (docs/82 §15) solo la versione 6: la rosa dei trigger è al netto del costo di andata e ritorno e decide il
  test individuale (t netto >= la soglia di `test_individuale.alfa`, 1,96), niente BH: il campo `rosa` perde `q`.
- Dal 29/11 (docs/82 §16, parte A) solo la versione 7: le uscite sul valore standard (durata = gli orizzonti della rosa
  del trigger, stop 90, target spento), lo zoom non c'è più: nel `budget` escono `giri_zoom` e `prove_per_giro`,
  `per_teoria_passo_1` vale 3 (al massimo tre orizzonti per teoria). budget_massimo = (turno 1 + turno 2 al massimo) ×
  prove per teoria + teorie all'altopiano × (prove dell'altopiano + 2).
- Dal 08/12 (docs/89, decisioni di Mattia in docs/88 §4) solo la versione 8, il flusso nuovo. Il campo `rosa` diventa
  `classifica` = {orizzonte (l'H teorico della cella 1, in barre), min_eventi, catalogo_generato}; campi nuovi
  `portafoglio` = {"long": [trigger], "short": [trigger]} (i nomi scelti alla cella 2) e `durata` = {"long": H, "short":
  H} (cella 3). Escono `orizzonti_barre`, `soglia_famiglia`, `rho_max` e, nel budget, `per_teoria_passo_1` (il
  genetico non c'è più): una teoria = un punto solo, ogni parametro ha un valore (la durata ha l'H dei due lati, la
  teoria tiene quello del suo). budget_massimo = turno 1 + turno 2 al massimo + teorie all'altopiano × (prove
  dell'altopiano + 2). I filtri di flusso entrano con i loro confini (soglie_flusso, calcolati dalla cella 1 sul pezzo
  di ricerca di tutte le monete). impronta_studio = l'impronta senza le scelte delle celle 2 e 3 (portafoglio, durata)
  e senza budget e processi: la cartella della classifica.
- Dal 10/12 (lavoro C) la versione 9: stessi campi della 8; cambia solo la chiave delle cache dei livelli
  (engine/livelli.py), così classifiche e ricerche fatte con il difetto non si rileggono.
- Dal 10/12 (lavoro D, decisione B di Mattia) la versione 10: il t non decide più, né in selezione né in cassaforte
  (decide l'EV netto in ATR sopra zero); esce il campo `test_individuale`, e la soglia da leggere del conto delle prove
  usa alfa 5% fisso. Le ricerche della 9 non si rileggono con l'esito vecchio.
- Dal 14/12 (docs/95 §3 e §6, lavoro K3) la lista e il mercato si leggono dal profilo (profili/<PROFILO>.json, non più
  dalle tabelle di engine/simboli.py): i simboli della lista stanno nel profilo del loro nome, lo spot è solo long,
  senza volume comprato a mercato i 10 filtri di flusso escono con il motivo del profilo. La giornata è del profilo:
  inizio e fine dei pezzi cadono a un inizio di giornata (crypto la mezzanotte UTC, come prima; CFD le 17:00 di New
  York), con livelli.prima_giornata e livelli.ultima_giornata. Sul crypto stessa config, stessa impronta.
- Dal 24/12 (docs/105) i posti di `teorie_turno_2` e `teorie_passo_2` sono divisi fra i due lati: metà ai migliori di
  ogni lato, i posti liberi ai migliori rimasti (ricerca.posti_per_lato). I due campi restano i posti in tutto, 150:
  versione e budget_massimo non cambiano.
- Dal 24/12 (incarico 106) `classifica.catalogo_generato` vale 2: i livelli dei trigger generati si calcolano sui valori
  che ci sono (generatore/trigger.py). Le classifiche e le ricerche con il catalogo 1 restano su disco e non si riaprono.
- Dal 24/12 («pochi ma buoni») i trade minimi sono 50 in ricerca (`qualita_1`) e 30 in selezione (`qualita_2`).
- Dal 25/12 (docs/108) i blocchi standard hanno anche i trigger E53, E54, E55 e il filtro F41_ADX_BELOW. La versione non
  cambia: ogni ricerca ha l'elenco dei suoi blocchi nella sua config.
"""
from __future__ import annotations

import copy
import datetime as _dt
import hashlib
import json
import math
import os

from engine.livelli import GIORNATA_UTC, NOMI_GIORNATA, prima_giornata, ultima_giornata

from .blocchi import (FILTRI_FLUSSO, LIMITE_LOGICO, MINUTI_TIMEFRAME, MOTIVI_ESCLUSIONE,
                      ORIZZONTE_STANDARD, USCITE_CATALOGO, VALORI_STANDARD, VALORI_STANDARD_USCITA, blocchi_da_config,
                      trigger_generati)
from .dati import Confini

# 3 dal 15/11 (docs/82 §12, D4 = A): i quattro blocchi con parametri sul valore standard. 4 dal 20/11 (docs/82 §13):
# tutti i trigger, del catalogo e generati, passano dalla rosa del Lab (campo «rosa»). 5 dal 20/11 (docs/82 §14): una
# lista di monete, l'ATR che decide, la condizione 2 senza P(EV<0). 6 dal 22/11 (docs/82 §15): la rosa al netto del
# costo di andata e ritorno, decide il test individuale (niente BH, il campo «rosa» senza «q»). 7 dal 29/11 (docs/82
# §16): le uscite sul valore standard e niente zoom (il budget senza «giri_zoom» e «prove_per_giro»). 8 dal 08/12
# (docs/89): il flusso nuovo (classifica, portafoglio, durata dei lati, filtri di flusso, niente genetico). 9 dal 10/12
# (lavoro C): la chiave delle cache dei livelli (engine/livelli.py) prende anche l'impronta dei prezzi; con la 8 due
# monete con le stesse date si scambiavano OVERNIGHT_RETURN, E22 ed E23. 10 dal 10/12 (lavoro D, decisione B): il t
# non decide più (decide l'EV netto in ATR sopra zero), esce il campo «test_individuale». Una strada sola: le ricerche
# delle versioni precedenti restano su disco e nel conto, le celle 4–9 su una di esse si fermano con «ricerca non
# trovata».
VERSIONE = 10
CAMPI = ("versione", "monete", "timeframe", "confini", "lati", "blocchi", "classifica", "portafoglio", "durata",
         "modelli", "qualita_1", "qualita_2", "altopiano", "budget", "seme", "processi")
SOTTOCAMPI = {
    "qualita_1": ("trade_min", "ev_min", "peso_max", "totale_su_dd_min"),
    "qualita_2": ("trade_min", "peso_max", "totale_su_dd_min"),
    "altopiano": ("variazione_ore", "spostamento_min_barre", "mediana_min", "peggiore_min", "candidati_max",
                  "prove_max"),
    "budget": ("totale", "teorie_turno_2", "teorie_passo_2"),
    "classifica": ("orizzonte", "min_eventi", "catalogo_generato"),
    "portafoglio": ("long", "short"),
    "durata": ("long", "short"),
}
# La classifica dei trigger (docs/89 §3 passo 3): l'H teorico (in barre, su ogni timeframe), il minimo di eventi
# (sommando le monete) e la versione del catalogo generato, scritti per intero nella config.
MIN_EVENTI = 200
FILTRI_MAX = 2                         # i modelli di docs/82 P3: T+U, T+F+U, T+F+F+U
# docs/82 §14.1: la lista di base, Binance perp. «BTC» = una moneta sola.
MONETE_STANDARD = ("BTC", "ETH", "XRP", "SOL", "ADA")
# La prima finestra (docs/82 P1 e §6). Dal 09/11 dà solo l'inizio fisso e le proporzioni dei tre pezzi:
# la cella 1 calcola i confini con confini_standard, fino all'ultima mezzanotte UTC chiusa del CSV.
CONFINI_STANDARD = {"inizio": "2020-01-02 00:00", "ricerca_ore": 30624, "selezione_ore": 17177.75,
                    "cassaforte_ore": 11779.5}
# La lista di P-L2 (docs/82 §8), la config standard fino a C1: i 14 trigger e filtri più le tre uscite (storia).
BLOCCHI_P_L2 = ("E5", "E36", "E47", "E49", "E51", "RSI_RIENTRO", "DONCHIAN", "F2_MID_VOLATILITY", "F3_VOLUME_ABOVE_AVG",
                "TREND_CONTEXT", "F25_CHOP_TREND", "F20_SESSION_OVERLAP", "ADX", "ATR_RELATIVO", "X0", "X3", "X1")
# I blocchi della config standard (C2, docs/82 §11.2), scritti per intero: tutti i trigger del catalogo in ordine di
# numero, RSI e Donchian; i filtri del catalogo (F36 escluso; le coppie con un verso nel posto del loro primo numero, i
# due VWAP in fondo), ADX e ATR relativo; l'uscita X0 (docs/89 §3 passo 7: X1 e X3 restano nel catalogo). I filtri di
# flusso (FILTRI_FLUSSO) entrano dopo ATR_RELATIVO quando la cella 1 dà i confini. L'ordine è quello delle teorie e
# dei filtri nell'id della teoria.
BLOCCHI_STANDARD = (
    "E1", "E2", "E3", "E4", "E5", "E6", "E7", "E8", "E9", "E10", "E11", "E12", "E13", "E16", "E19", "E21", "E22", "E23",
    "E24", "E25", "E26", "E27", "E28", "E29", "E30", "E31", "E32", "E33", "E34", "E35", "E36", "E37", "E38", "E39", "E40",
    "E41", "E45", "E46", "E47", "E48", "E49", "E51", "E52", "E53", "E54", "E55",
    "RSI_RIENTRO", "DONCHIAN",
    "F1_ADX_ABOVE", "F2_MID_VOLATILITY", "F2_HIGH_VOLATILITY", "F3_VOLUME_ABOVE_AVG", "MACD_SIGNAL", "TREND_CONTEXT",
    "TREND_CONVICTION", "F14_LOW_DRIFT_REGIME", "F15_SHORT_TERM_CONSISTENCY", "F20_SESSION_ASIA", "F20_SESSION_EUROPE",
    "F20_SESSION_US", "F20_SESSION_OVERLAP", "OVERNIGHT_RETURN", "F22_FAR_FROM_ROLLOVER", "F23_CYCLE_STRENGTH", "TWO_BARS",
    "F25_CHOP_TREND", "F25_CHOP_RANGE", "F26_VARIANCE_RATIO_TREND", "VFI_SIGN", "F29_RVOL_LOW", "F32_KER_RANGE",
    "F35_JDH_REGIME_TREND", "F39_INSIDE_DAY", "ALGOX_STATE", "F41_ADX_BELOW", "VWAP_GAP_WIDENING",
    "VWAP_SESSION_CLOSE", "ADX", "ATR_RELATIVO",
    "X0")
TETTO_ARROTONDA = 10_000               # D6: il tetto è il massimo arrotondato in su ai 10.000


def _errore(testo: str):
    raise ValueError(f"config: {testo}")


def _intero(valore, nome: str, minimo: int = 0) -> int:
    if isinstance(valore, bool) or not isinstance(valore, int) or valore < minimo:
        _errore(f"{nome} deve essere un intero >= {minimo}, non {valore!r}")
    return valore


def _numero(valore, nome: str, minimo=-math.inf, massimo=math.inf, aperto_sotto=False) -> float:
    if isinstance(valore, bool) or not isinstance(valore, (int, float)) or not math.isfinite(valore):
        _errore(f"{nome} deve essere un numero, non {valore!r}")
    if valore < minimo or valore > massimo or (aperto_sotto and valore == minimo):
        _errore(f"{nome} = {valore} fuori dall'intervallo ({minimo}, {massimo})")
    return float(valore)


def _campi(d, attesi, nome: str) -> None:
    if not isinstance(d, dict):
        _errore(f"{nome} deve essere un dizionario")
    mancanti, estranei = set(attesi) - set(d), set(d) - set(attesi)
    if mancanti:
        _errore(f"in {nome} mancano {sorted(mancanti)}")
    if estranei:
        _errore(f"in {nome} ci sono campi sconosciuti {sorted(estranei)}")


def _mercato(symbol: str) -> str:
    """«BINANCE_PERP_BTCUSDT» → «BINANCE_PERP»."""
    return symbol.rsplit("_", 1)[0]


_PROFILI_LETTI: dict = {}           # nome -> (data di modifica del file, profilo): il file si rilegge solo se cambia


def profilo_lista(monete) -> dict | None:
    """
    (14/12, K3) Il profilo della lista, dal nome della prima moneta (profili/<PROFILO>.json, letto una volta e riletto
    solo se il file cambia); None se il file non c'è.
    """
    from engine.profili import leggi_profilo, percorso_profilo
    nome = _mercato(list(monete)[0]) if not isinstance(monete, str) else _mercato(monete)
    percorso = percorso_profilo(nome)
    if not os.path.exists(percorso):
        return None
    quando = os.path.getmtime(percorso)
    if _PROFILI_LETTI.get(nome, (None,))[0] != quando:
        _PROFILI_LETTI[nome] = (quando, leggi_profilo(nome))
    return _PROFILI_LETTI[nome][1]


def controlla_monete(monete) -> list[str]:
    """La lista di monete (docs/82 §14.1): non vuota, senza doppioni, ognuna nel profilo del suo nome (14/12, K3: prima
    SIMBOLI_EXCHANGE), tutte dello stesso profilo (exchange e mercato, o broker)."""
    if isinstance(monete, str) or not isinstance(monete, (list, tuple)) or not monete:
        _errore(f"monete deve essere una lista non vuota di symbol, non {monete!r}")
    monete = list(monete)
    if len(set(monete)) != len(monete):
        _errore(f"un simbolo compare due volte in {monete}")
    fuori = [m for m in monete if m not in ((profilo_lista([m]) or {}).get("simboli") or {})]
    if fuori:
        _errore(f"{fuori} fuori dal profilo (profili/<PROFILO>.json)")
    if len({_mercato(m) for m in monete}) != 1:
        _errore(f"i simboli di una lista stanno sullo stesso exchange e mercato: {monete}")
    return monete


def nome_lista(monete) -> str:
    """Il nome della lista: «BINANCE_PERP_BTCUSDT+ETHUSDT+…»; una moneta sola, il suo symbol (come prima)."""
    monete = controlla_monete(monete)
    return _mercato(monete[0]) + "_" + "+".join(m.rsplit("_", 1)[1] for m in monete)


def solo_long_lista(monete) -> bool:
    """Spot: solo long (lo stesso mercato per tutta la lista); dal profilo (14/12, K3)."""
    from engine.profili import solo_long
    return solo_long(profilo_lista(controlla_monete(monete)))


def controlla_config(config: dict) -> dict:
    """Controlla campi e intervalli; si ferma con un errore che dice cosa manca o cosa è fuori posto."""
    if isinstance(config, dict) and "versione" in config and config["versione"] != VERSIONE:
        _errore(f"versione {config['versione']!r}: questa fabbrica legge solo la versione {VERSIONE} (docs/89): "
                "una ricerca di una versione precedente resta su disco e nel conto, rilancia le celle 1–3 per una "
                "ricerca nuova")
    _campi(config, CAMPI, "la config")
    controlla_monete(config["monete"])
    if config["timeframe"] not in MINUTI_TIMEFRAME:
        _errore(f"timeframe {config['timeframe']!r} non previsto: {list(MINUTI_TIMEFRAME)}")
    Confini.da_config(config["confini"])
    lati = config["lati"]
    if not isinstance(lati, list) or not lati or len(set(lati)) != len(lati) or not set(lati) <= {"long", "short"}:
        _errore(f"lati deve essere una lista con long e/o short, non {lati!r}")
    if "short" in lati and solo_long_lista(config["monete"]):
        _errore(f"{nome_lista(config['monete'])} è uno spot: solo long (togli \"short\" dai lati)")
    if not isinstance(config["blocchi"], dict) or not config["blocchi"]:
        _errore("blocchi deve essere un dizionario non vuoto {nome: griglie}")
    blocchi = blocchi_da_config(config)                         # blocchi, parametri e timeframe
    tipi = {b.tipo for b in blocchi}
    if not {"trigger", "uscita"} <= tipi:
        _errore("servono almeno un trigger e un'uscita fra i blocchi")
    if not isinstance(config["modelli"], list) or not config["modelli"]:
        _errore("modelli deve essere una lista non vuota")
    for m in config["modelli"]:
        _campi(m, ("trigger", "filtri", "uscite"), "un modello")
        if m["trigger"] != 1 or m["uscite"] != 1:
            _errore(f"un modello ha un trigger e un'uscita: {m}")
        f = m["filtri"]
        if (not isinstance(f, list) or len(f) != 2 or not all(isinstance(x, int) and not isinstance(x, bool) for x in f)
                or not 0 <= f[0] <= f[1] <= FILTRI_MAX):
            _errore(f"filtri di un modello = [minimo, massimo], da 0 a {FILTRI_MAX}: {f!r}")
    for nome, sotto in SOTTOCAMPI.items():
        _campi(config[nome], sotto, nome)
    _controlla_classifica(config["classifica"])
    _controlla_scelte(config, blocchi)
    q1, q2, alt, bud = config["qualita_1"], config["qualita_2"], config["altopiano"], config["budget"]
    for q, nome in ((q1, "qualita_1"), (q2, "qualita_2")):
        _intero(q["trade_min"], f"{nome}.trade_min", 2)
        _numero(q["peso_max"], f"{nome}.peso_max", 0.0, 1.0, aperto_sotto=True)
        _numero(q["totale_su_dd_min"], f"{nome}.totale_su_dd_min", 0.0)
    _numero(q1["ev_min"], "qualita_1.ev_min")
    _numero(alt["variazione_ore"], "altopiano.variazione_ore", 0.0, 1.0, aperto_sotto=True)
    _intero(alt["spostamento_min_barre"], "altopiano.spostamento_min_barre", 1)
    _numero(alt["mediana_min"], "altopiano.mediana_min", 0.0, 1.0)
    _numero(alt["peggiore_min"], "altopiano.peggiore_min", 0.0, 1.0)
    _intero(alt["candidati_max"], "altopiano.candidati_max", 1)
    _intero(alt["prove_max"], "altopiano.prove_max", 0)
    _intero(bud["totale"], "budget.totale", 0)
    for k in ("teorie_turno_2", "teorie_passo_2"):
        _intero(bud[k], f"budget.{k}", 1)
    _intero(config["seme"], "seme", 0)
    _intero(config["processi"], "processi", 1)
    if config["processi"] > (os.cpu_count() or 1):
        _errore(f"processi = {config['processi']}, più dei core del PC ({os.cpu_count()})")
    return config


def _controlla_classifica(classifica: dict) -> None:
    from engine.generatore.catalogo import VERSIONE as VERSIONE_CATALOGO
    _intero(classifica["orizzonte"], "classifica.orizzonte (l'H teorico, in barre)", 1)
    _intero(classifica["min_eventi"], "classifica.min_eventi", 1)
    if classifica["catalogo_generato"] != VERSIONE_CATALOGO:
        _errore(f"classifica.catalogo_generato = {classifica['catalogo_generato']!r}: questa fabbrica legge il catalogo "
                f"generato versione {VERSIONE_CATALOGO}")


def _controlla_scelte(config: dict, blocchi) -> None:
    """Portafoglio e durata (docs/89 §4): per lato trigger della config, senza doppioni; H interi; una teoria = un
    punto solo (ogni parametro ha un valore; la durata dell'uscita ha l'H dei due lati)."""
    per_nome = {b.nome: b for b in blocchi}
    for lato, verso in (("long", 1), ("short", -1)):
        _intero(config["durata"][lato], f"durata.{lato} (in barre)", 1)
        nomi = config["portafoglio"][lato]
        if not isinstance(nomi, list) or not all(isinstance(n, str) for n in nomi) or len(set(nomi)) != len(nomi):
            _errore(f"portafoglio.{lato} deve essere una lista di nomi di trigger, senza doppioni, non {nomi!r}")
        for n in nomi:
            if n not in per_nome or per_nome[n].tipo != "trigger":
                _errore(f"portafoglio.{lato}: {n!r} non è un trigger dei blocchi della config")
            if verso not in per_nome[n].lati or lato not in config["lati"]:
                _errore(f"portafoglio.{lato}: {n} non esiste sul lato {lato}")
    for b in blocchi:
        for p, valori in b.griglia.items():
            if len(valori) != 1 and not (b.tipo == "uscita" and p == "durata_barre"):
                _errore(f"{b.nome}.{p} ha {len(valori)} valori: una teoria è un punto solo, un valore per parametro "
                        "(docs/89 §3 passo 6)")


def budget_massimo(n_teorie: int, config: dict, teorie_tf: int = 0, filtri_lato_max: int = 0) -> int:
    """
    Il conto dei massimi (docs/82 §5 e §11.5, docs/89 §3 passo 6): una prova per teoria (un punto solo), turno 1
    (`n_teorie`) e turno 2 (min(`teorie_turno_2`, `teorie_tf`) × (`filtri_lato_max` − 1), se i modelli ammettono due
    filtri), poi altopiano, selezione e cassaforte sulle `teorie_passo_2` (non più delle teorie dei due turni).
    `teorie_tf` = le teorie T+F del turno 1; `filtri_lato_max` = i filtri tenuti del lato che ne ha di più.
    """
    b, alt = config["budget"], config["altopiano"]
    due = any(m["filtri"][1] >= 2 for m in config["modelli"])
    turno_2 = min(b["teorie_turno_2"], teorie_tf) * max(filtri_lato_max - 1, 0) if due else 0
    t2 = min(b["teorie_passo_2"], n_teorie + turno_2)
    return n_teorie + turno_2 + t2 * alt["prove_max"] + 2 * t2


def tetto_budget(massimo: int) -> int:
    """D6: il massimo arrotondato in su ai 10.000 (370.200 → 380.000)."""
    return int(math.ceil(int(massimo) / TETTO_ARROTONDA) * TETTO_ARROTONDA)


def controlla_budget(n_teorie: int, config: dict, teorie_tf: int = 0, filtri_lato_max: int = 0) -> int:
    """Si ferma prima di partire se i massimi superano il totale: così il budget non si supera mai."""
    massimo = budget_massimo(n_teorie, config, teorie_tf, filtri_lato_max)
    if massimo > config["budget"]["totale"]:
        _errore(f"con {n_teorie} teorie al turno 1 i massimi fanno {massimo} prove, oltre il totale di "
                f"{config['budget']['totale']}: riduci i trigger del portafoglio o i filtri")
    return massimo


def massimo_senza_dati(config: dict) -> int:
    """
    Il massimo con i trigger del portafoglio e tutti i filtri della config, come se nessuno uscisse per i valori
    degeneri: non è mai più piccolo di quello della ricerca vera. Serve a config_standard quando non ha i dati.
    """
    from .generatore import _filtri_modelli, lati_config
    blocchi = blocchi_da_config(config)
    k = _filtri_modelli(config) & {0, 1}
    uscite = sum(1 for b in blocchi if b.tipo == "uscita")
    n1 = tf = f_max = 0
    for lato in lati_config(config):
        t = len(config["portafoglio"]["long" if lato == 1 else "short"])
        f = sum(1 for b in blocchi if b.tipo == "filtro")
        n1 += t * ((0 in k) + (f if 1 in k else 0)) * uscite
        tf += t * (f if 1 in k else 0) * uscite
        f_max = max(f_max, f)
    return budget_massimo(n1, config, tf, f_max)


def leggi_config(percorso) -> dict:
    with open(percorso, encoding="utf-8") as f:
        config = json.load(f)
    return controlla_config(config)


def _testo(config: dict) -> str:
    return json.dumps(config, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


FUORI_IMPRONTA = ("processi",)       # campi che non cambiano i risultati (docs/82 §6, 08/11)
# (docs/89) La classifica non dipende dalle scelte delle celle 2 e 3, dal budget né dal seme: stessa classifica, stessa
# cartella, e le sue prove si contano una volta.
FUORI_STUDIO = ("processi", "seme", "portafoglio", "durata", "budget")


def impronta_config(config: dict) -> str:
    """sha256 del contenuto in forma ordinata (chiavi in ordine), seme compreso, senza i campi di FUORI_IMPRONTA."""
    contenuto = {k: v for k, v in config.items() if k not in FUORI_IMPRONTA}
    return hashlib.sha256(_testo(contenuto).encode("utf-8")).hexdigest()


def impronta_studio(config: dict) -> str:
    """(docs/89 §3 passo 4) L'impronta della classifica: la config senza i campi di FUORI_STUDIO."""
    contenuto = {k: v for k, v in config.items() if k not in FUORI_STUDIO}
    return hashlib.sha256(_testo(contenuto).encode("utf-8")).hexdigest()


def cartella_asset(cartella_dati, monete, timeframe: str) -> str:
    """dati/fabbrica/<LISTA>_<TIMEFRAME> (nome_lista): l'unico posto dove la fabbrica scrive (docs/82 §6 e §14)."""
    return os.path.join(str(cartella_dati), "fabbrica", f"{nome_lista(monete)}_{timeframe}")


def salva_config(config: dict, cartella_dati, data: str | None = None) -> str:
    """
    Scrive config.json in una cartella nuova e ritorna l'id della ricerca (data + inizio dell'impronta). Se una
    ricerca con la stessa impronta c'è già, ritorna il suo id senza scrivere: è una ripresa. Non sovrascrive mai.
    """
    controlla_config(config)
    impronta = impronta_config(config)
    base = cartella_asset(cartella_dati, config["monete"], config["timeframe"])
    os.makedirs(base, exist_ok=True)
    for nome in sorted(os.listdir(base)):
        if nome.endswith("_" + impronta[:12]) and os.path.isdir(os.path.join(base, nome)):
            percorso = os.path.join(base, nome, "config.json")
            if os.path.exists(percorso):
                with open(percorso, encoding="utf-8") as f:
                    if impronta_config(json.load(f)) != impronta:
                        raise ValueError(f"config: {percorso} ha un'altra impronta: non si sovrascrive.")
                return nome
    data = data or _dt.date.today().strftime("%Y%m%d")
    id_ricerca = f"{data}_{impronta[:12]}"
    cartella = os.path.join(base, id_ricerca)
    os.makedirs(cartella, exist_ok=False)
    with open(os.path.join(cartella, "config.json"), "x", encoding="utf-8") as f:
        f.write(json.dumps(config, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False))
    return id_ricerca


def inizio_dati(prima_barra=None, inizio=None, giornata: str = GIORNATA_UTC) -> str:
    """
    (14/11, Mattia, scelta B) L'inizio della ricerca: il 02/01/2020 00:00 UTC (CONFINI_STANDARD), oppure la prima
    mezzanotte UTC che ha già i dati, se viene dopo (un symbol nato dopo, per esempio XRP perp: dati dal 06/01/2020
    08:15, la ricerca parte dal 07/01/2020). `prima_barra` = l'inizio della prima barra del CSV (UTC).
    (13/12, docs/95 §1, K1) `inizio` = il campo «inizio» della cella 1 (anno-mese-giorno; None o «2020-01-02» = il
    02/01/2020, lo stesso testo di prima): la prima mezzanotte UTC da lì, o la prima con i dati se viene dopo.
    (14/12, docs/95 §3, K3) `giornata` = la giornata del profilo (livelli.GIORNATA_UTC o GIORNATA_FX): la regola è la
    stessa con «inizio di giornata» al posto di «mezzanotte UTC»; sul forex il 02/01/2020 diventa le 17:00 di New York
    di quel giorno, le 22:00 UTC. Con la giornata UTC tutto come prima.
    """
    import pandas as pd
    testo = _testo_inizio(CONFINI_STANDARD["inizio"] if inizio is None else inizio, giornata)
    if prima_barra is None:
        return testo
    fisso = pd.Timestamp(testo, tz="UTC")
    primo = prima_giornata(prima_barra, giornata)
    return testo if primo <= fisso else primo.strftime("%Y-%m-%d %H:%M")


def _testo_inizio(inizio, giornata: str = GIORNATA_UTC) -> str:
    """Il campo «inizio» come la config lo scrive: il primo inizio di giornata da quel momento (crypto la mezzanotte
    UTC, «AAAA-MM-GG 00:00»; CFD le 17:00 di New York, in UTC)."""
    import pandas as pd
    try:
        t = pd.Timestamp(str(inizio).strip())
    except (ValueError, TypeError):
        t = pd.NaT
    if pd.isna(t):                          # campo vuoto o non è una data
        raise ValueError(f"inizio {inizio!r}: scrivi una data anno-mese-giorno, per esempio 2020-01-02.")
    return prima_giornata(t, giornata).strftime("%Y-%m-%d %H:%M")


def testo_giornata(giornata: str = GIORNATA_UTC) -> str:
    """Dove comincia la giornata, in parole: «mezzanotte UTC», «17:00 di New York» (le righe della cella 1)."""
    return NOMI_GIORNATA[giornata]


def confini_standard(timeframe: str, ultima_barra, prima_barra=None, inizio=None, giornata: str = GIORNATA_UTC) -> dict:
    """
    (09/11, decisioni di Mattia) I confini standard sui dati di oggi: inizio fisso (CONFINI_STANDARD), fine = l'ultima
    mezzanotte UTC chiusa, cioè la mezzanotte alla chiusura dell'ultima barra chiusa del CSV o quella prima
    (`ultima_barra` = il suo inizio, UTC; su D1 è la chiusura stessa; con più monete la più vecchia fra le ultime barre,
    docs/82 §14). Così nella stessa giornata UTC la cella 1 dà la
    stessa ricerca anche con barre nuove. I tre pezzi stanno nelle proporzioni di CONFINI_STANDARD (30624 : 17177,75 :
    11779,5 ore); ogni confine cade all'inizio di una barra del timeframe, la più vicina (a metà strada verso l'alto).
    Ritorna il dizionario «confini» della config, con le ore risultanti.
    (14/11, scelta B) Con `prima_barra` (la prima barra del CSV) l'inizio è inizio_dati(prima_barra): il 02/01/2020, o la
    prima mezzanotte UTC con i dati se viene dopo; le proporzioni dei tre pezzi si calcolano da lì. Senza, o con dati dal
    02/01/2020 o prima, tutto come prima: stessi confini, stessa impronta. Con più monete `prima_barra` è la prima barra
    della moneta più vecchia (docs/82 §14.1: stesse date per tutte, una moneta più giovane ha solo meno barre).
    (13/12, K1) `inizio` = il campo della cella 1 (inizio_dati); None o «2020-01-02» = come prima.
    (14/12, docs/95 §3, K3) `giornata` = la giornata del profilo: i pezzi finiscono alla fine dell'ultima giornata
    chiusa del profilo (crypto la mezzanotte UTC, come prima; CFD le 17:00 di New York, anche nella settimana del cambio
    d'ora) e partono dal primo inizio di giornata (inizio_dati). La cella 1 la chiede a livelli.giornata_attiva(), dopo
    profili.imposta_mercato.
    """
    import pandas as pd
    if timeframe not in MINUTI_TIMEFRAME:
        raise ValueError(f"timeframe {timeframe!r} non previsto: {list(MINUTI_TIMEFRAME)}")
    passo = pd.Timedelta(minutes=MINUTI_TIMEFRAME[timeframe])
    testo_inizio = inizio_dati(prima_barra, inizio, giornata)
    inizio = pd.Timestamp(testo_inizio, tz="UTC")
    t = pd.Timestamp(ultima_barra)
    chiusura = (t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")) + passo
    if (chiusura - inizio) % passo != pd.Timedelta(0):
        raise ValueError(f"l'ultima barra ({t}) non cade all'inizio di una barra {timeframe} contata dal "
                         f"{testo_inizio} UTC.")
    fine = ultima_giornata(chiusura, giornata)   # la fine dell'ultima giornata chiusa (09/11; 14/12 del profilo)
    barre = (fine - inizio) // passo
    ore = [float(CONFINI_STANDARD[k]) for k in ("ricerca_ore", "selezione_ore", "cassaforte_ore")]
    totale = sum(ore)
    b1 = math.floor(barre * ore[0] / totale + 0.5)
    b2 = math.floor(barre * (ore[0] + ore[1]) / totale + 0.5)
    if not 0 < b1 < b2 < barre:
        raise ValueError(f"dal {testo_inizio} UTC all'ultima barra ci sono {barre} barre {timeframe}: "
                         "troppo poche per tre pezzi.")
    def in_ore(n):        # intere come intero (30624, non 30624.0): stessa config, stessa impronta di CONFINI_STANDARD
        v = round(n * MINUTI_TIMEFRAME[timeframe] / 60.0, 6)
        return int(v) if v == int(v) else v

    return {"inizio": testo_inizio, "ricerca_ore": in_ore(b1), "selezione_ore": in_ore(b2 - b1),
            "cassaforte_ore": in_ore(barre - b2)}


def soglie_flusso(dfs) -> dict:
    """
    (docs/89 §3 passo 8) I confini dei filtri di flusso, una volta, sul pezzo di ricerca di tutte le monete insieme
    (`dfs` = i df con le colonne di dati.indicatori_fabbrica): i due terzili di sbil_14 e di pct_14, la mediana di
    assorb_14; i NaN non contano. {"sbil": [t1, t2], "pct": [t1, t2], "assorb": mediana}. Si scrivono nella config:
    selezione e cassaforte li leggono, non li ricalcolano mai.
    """
    import numpy as np
    from .blocchi import FINESTRA_FLUSSO
    dfs = list(dfs.values()) if isinstance(dfs, dict) else list(dfs)

    def tutte(c):
        return np.concatenate([d[f"{c}_{FINESTRA_FLUSSO}"].to_numpy(dtype=float) for d in dfs])
    out = {c: [float(x) for x in np.nanquantile(tutte(c), [1 / 3, 2 / 3])] for c in ("sbil", "pct")}
    out["assorb"] = float(np.nanmedian(tutte("assorb")))
    if not all(math.isfinite(x) for x in (*out["sbil"], *out["pct"], out["assorb"])):
        _errore("confini del flusso non calcolabili: il pezzo di ricerca non ha il volume comprato a mercato")
    return out


def blocchi_flusso(soglie: dict) -> dict:
    """I 10 filtri di flusso con i confini di soglie_flusso, scritti per intero (blocchi.FILTRI_FLUSSO)."""
    out = {}
    for nome, (colonna, _, regola) in FILTRI_FLUSSO.items():
        s = soglie.get(colonna)
        basso, alto = (s[0], s[1]) if isinstance(s, (list, tuple)) else (s, s)
        out[nome] = {"sotto": {"sotto": [basso]}, "fascia": {"da": [basso], "a": [alto]}, "da": {"da": [alto]},
                     "si": {}, "no": {}}[regola]
    return out


def config_standard(monete, timeframe: str = "M15", seme: int = 0, processi: int = 3,
                    confini: dict | None = None, totale: int | None = None, orizzonte: int = ORIZZONTE_STANDARD,
                    flusso: dict | None = None, portafoglio: dict | None = None, durata: dict | None = None) -> dict:
    """
    La config della versione 10 (docs/89) sulla lista `monete` (symbol interi, stesso exchange e mercato), con tutti i
    blocchi di BLOCCHI_STANDARD ammessi sul timeframe e i loro valori standard (RSI_RIENTRO, DONCHIAN, ADX e
    ATR_RELATIVO un valore solo per parametro, in barre; l'uscita X0 stop 90 e target spento), più tutti i trigger
    generati dopo DONCHIAN e, con `flusso` (i confini di soglie_flusso), i 10 filtri di flusso dopo ATR_RELATIVO. I
    blocchi del catalogo che su quel timeframe non scattano restano fuori (blocchi.py li fermerebbe). `confini`: quelli
    calcolati da confini_standard sui dati; senza, la prima finestra (CONFINI_STANDARD). `orizzonte` = l'H teorico
    della cella 1; `portafoglio` = {"long": [...], "short": [...]} (cella 2; vuoto senza); `durata` = {"long": H,
    "short": H} (cella 3; senza, l'H teorico). `totale`: il tetto del budget calcolato dalla cella 3 (D6); senza, il
    tetto del massimo senza dati.
    """
    blocchi = {}
    for nome in BLOCCHI_STANDARD:
        try:
            blocchi_da_config({"timeframe": timeframe, "blocchi": {nome: {}}})
        except ValueError:
            continue
        # valori scritti per intero: se un giorno cambia un valore nel codice, cambia anche l'impronta. I quattro blocchi
        # con parametri hanno il loro valore standard, in barre (docs/82 §12); l'uscita stop e target standard, la
        # durata dal campo «durata» (docs/89)
        griglie = VALORI_STANDARD.get(nome, VALORI_STANDARD_USCITA if nome in USCITE_CATALOGO else {})
        blocchi[nome] = copy.deepcopy({k: list(v) for k, v in griglie.items()})
        if nome == "DONCHIAN":                   # docs/82 §13: i trigger generati, dopo quelli del catalogo
            blocchi.update({g: {} for g in trigger_generati()})
        if nome == "ATR_RELATIVO" and flusso is not None:      # docs/89 §3 passo 8: i filtri di flusso
            blocchi.update(blocchi_flusso(flusso))
    monete = controlla_monete(monete)
    lati = ["long"] if solo_long_lista(monete) else ["long", "short"]
    config = {
        "versione": VERSIONE, "monete": monete, "timeframe": timeframe,
        "confini": dict(CONFINI_STANDARD if confini is None else confini),
        "lati": lati,
        "blocchi": blocchi,
        "classifica": {"orizzonte": int(orizzonte), "min_eventi": MIN_EVENTI, "catalogo_generato": 2},
        "portafoglio": {"long": list((portafoglio or {}).get("long", [])),
                        "short": list((portafoglio or {}).get("short", []))},
        "durata": {"long": int((durata or {}).get("long", orizzonte)), "short": int((durata or {}).get("short", orizzonte))},
        "modelli": [{"trigger": 1, "filtri": [0, 2], "uscite": 1}],
        "qualita_1": {"trade_min": 50, "ev_min": 0, "peso_max": 0.10, "totale_su_dd_min": 1.0},
        "qualita_2": {"trade_min": 30, "peso_max": 0.15, "totale_su_dd_min": 0.5},
        "altopiano": {"variazione_ore": 0.15, "spostamento_min_barre": 1, "mediana_min": 0.7, "peggiore_min": 0.4,
                      "candidati_max": 3, "prove_max": 60},
        "budget": {"totale": 0, "teorie_turno_2": 150, "teorie_passo_2": 150},
        "seme": seme, "processi": processi,
    }
    config["budget"]["totale"] = int(totale) if totale is not None else tetto_budget(massimo_senza_dati(config))
    return config


def blocchi_esclusi(timeframe: str, monete=None) -> list[dict]:
    """
    I blocchi standard che config_standard lascia fuori su `timeframe`, con il motivo (L5a, 08/11): blocco, tipo del
    motivo (limite logico, approssimazione esclusa per scelta, escluso solo dall'elenco) e spiegazione. Si ferma se un
    blocco tolto non ha il suo motivo in blocchi.MOTIVI_ESCLUSIONE: nessun blocco esce in silenzio. Con `monete` su
    Bybit (docs/89 §3 passo 8) anche i 10 filtri di flusso, con il motivo: Bybit non dà il volume comprato a mercato.
    (14/12, K3) Se il volume comprato c'è o no, e il motivo, li dice il profilo della lista (profili.motivo_senza_flusso):
    su Bybit «Bybit non dà…», sui CFD «il broker MT5 non dà…».
    """
    if timeframe not in MINUTI_TIMEFRAME:
        raise ValueError(f"timeframe {timeframe!r} non previsto: {sorted(MINUTI_TIMEFRAME)}")
    dentro = config_standard(["BINANCE_PERP_BTCUSDT"], timeframe)["blocchi"]
    out = []
    for nome in BLOCCHI_STANDARD:
        if nome in dentro:
            continue
        if (nome, timeframe) not in MOTIVI_ESCLUSIONE:
            raise ValueError(f"{nome} esce dalla config su {timeframe} senza un motivo in MOTIVI_ESCLUSIONE.")
        tipo, motivo = MOTIVI_ESCLUSIONE[(nome, timeframe)]
        out.append({"blocco": nome, "tipo": tipo, "motivo": motivo})
    if monete is not None:
        from engine.profili import motivo_senza_flusso
        motivo = motivo_senza_flusso(profilo_lista(controlla_monete(monete)))
        if motivo is not None:
            out += [{"blocco": nome, "tipo": LIMITE_LOGICO, "motivo": motivo} for nome in FILTRI_FLUSSO]
    return out


def controlla_tipi_rimasti(config: dict) -> None:
    """Si ferma se nella config non resta almeno un trigger e almeno un'uscita (L5a, cella 1 del notebook)."""
    tipi = {b.tipo for b in blocchi_da_config(config)}
    for tipo, nome in (("trigger", "un trigger"), ("uscita", "un'uscita")):
        if tipo not in tipi:
            raise ValueError(f"su {config['timeframe']} non resta {nome} dopo le esclusioni: la ricerca non può partire.")
