"""
Lo script dei costi (docs/95 §8, lavoro K2): scrive il file finito di un profilo di mercato, profili/<PROFILO>.json.

    python compila_profilo.py PEPPERSTONE_RAZOR     # MT5 aperto sul conto del profilo (sola lettura)
    python compila_profilo.py BINANCE_PERP          # un profilo crypto: dalle tabelle di oggi (engine.profili)

Profilo MT5: legge tre cose e scrive il file finito.
  1. i valori a mano, profili/<PROFILO>_a_mano.json (ognuno con valore, fonte e data): broker, tipo di conto, valuta
     del conto, server, percorso del terminale, lista di base, simboli con la categoria, commissione per lotto per lato
     e leva massima retail per categoria, indici principali;
  2. MT5, SOLA LETTURA (mai un ordine): il conto (server e valuta devono essere quelli del file a mano), per simbolo
     symbol_info (contratto, cifre, passo e valore del passo, lotti, valute, swap con modo e giorno triplo, tipo di
     calcolo, margine), per lo swap in punti il prezzo di riferimento (symbol_info_tick, media di bid e ask), la mediana dello spread dei tick degli ultimi 20 giorni di mercato (copy_ticks_range), un anno
     di barre M15 (copy_rates_range) per il fuso del server (sui forex) e le pause tipiche, lo storico dei deal
     (history_deals_get) per il controllo della commissione;
  3. il pip di ogni simbolo da engine/simboli.py (unica fonte): un simbolo senza riga ferma lo script con la riga
     pronta da aggiungere.

Si ferma (FERMO: ...) se un campo manca o vale «non so», se MT5 è collegato a un altro server o a un conto in un'altra
valuta, se un modo dello swap o un giorno triplo non è previsto, se manca la riga del pip, se la categoria o la leva di
un simbolo non si capisce, se la commissione del deal non torna, se manca il simbolo del cambio in dollari, se il fuso
non è quello atteso. Quando si ferma non tocca il file finito di prima. Un costo mancante non diventa mai 0 da solo:
diventa 0 solo quello che il file a mano scrive «non previsto».

Unità nel file: prezzi nella valuta di profitto del simbolo; commissione per lotto in dollari (valuta del conto); swap
tradotto con + = pagato (in MT5 uno swap negativo si paga), quello in punti con il prezzo di riferimento (la fabbrica lo
scala con il prezzo di ogni notte, incarico 100); spread in passi di prezzo (punti MT5).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time

import numpy as np
import pandas as pd

from engine import profili as _profili

QUI = os.path.dirname(os.path.abspath(__file__))
CARTELLA_PROFILI = _profili.CARTELLA_PROFILI
NON_SO = "non so"
CAMPI_A_MANO = ("broker", "tipo_conto", "valuta_conto", "server", "terminale", "lista_base", "simboli",
                "commissione_lotto_lato", "commissione_pct_lato", "leva", "indici_principali")
GIORNI_SPREAD = 20                  # la mediana dello spread sugli ultimi 20 giorni di mercato (docs/95 §14, voce 4)
GIORNI_CERCA = 45                   # quanti giorni di calendario guardare all'indietro per trovarli
REGOLA_ATTESA = "A_US_DST (NY+7h)"  # il fuso atteso del server (docs/10)
GIORNI = ("domenica", "lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato")   # numerazione di MT5
# i modi dello swap di MT5 (ENUM_SYMBOL_SWAP_MODE) che si sanno tradurre (docs/95 §4); gli altri fermano lo script
SWAP_PUNTI, SWAP_VALUTA_BASE, SWAP_VALUTA_MARGINE, SWAP_VALUTA_CONTO, SWAP_INTERESSE = 1, 2, 3, 4, 5
CALCOLO = {0: "forex", 1: "futures", 2: "CFD", 3: "CFD su indice", 4: "CFD con leva", 5: "forex senza leva"}


class Fermo(Exception):
    """Lo script si ferma: il testo dice il campo e cosa scrivere. Il file finito di prima resta com'è."""


def _data_oggi(oggi: dt.date | None = None) -> str:
    return (oggi or dt.date.today()).strftime("%d/%m/%Y")


def _voce(valore, fonte: str, data: str, nota: str | None = None) -> dict:
    return _profili._voce(valore, fonte, data, nota)


def _pulito(x: float) -> float:
    """Il numero senza il rumore dei decimali binari (−7,61 × 0,00001 = 7,610000000000001e-05 → 7,61e-05)."""
    return float(f"{float(x):.12g}")


def _num(x: float, cifre: int = 2) -> str:
    """Un numero all'italiana: 1234.5 → «1.234,5»."""
    testo = f"{x:,.{cifre}f}"
    return testo.replace(",", "§").replace(".", ",").replace("§", ".")


# ------------------------------------------------------------------ i valori a mano
def _non_so(valore) -> bool:
    if isinstance(valore, str):
        return valore.strip().lower() == NON_SO
    if isinstance(valore, dict):
        return any(_non_so(v) for v in valore.values())
    if isinstance(valore, (list, tuple)):
        return any(_non_so(v) for v in valore)
    return False


def campi_mancanti(profilo: dict, richiesti=None) -> list[str]:
    """
    I campi che mancano o valgono «non so», con cosa scrivere. `richiesti`: i campi che devono esserci al primo livello
    (per il file a mano, CAMPI_A_MANO); ogni voce deve avere valore, fonte e data. Senza `richiesti` guarda tutte le
    voci che trova (il file finito).
    """
    out = []

    def guarda(voce, dove):
        if not isinstance(voce, dict) or "valore" not in voce:
            out.append(f"«{dove}»: manca; scrivi {{\"valore\": ..., \"fonte\": ..., \"data\": \"gg/mm/aaaa\"}}")
            return
        if _non_so(voce["valore"]):
            out.append(f"«{dove}»: vale «non so»; scrivi il valore, con la fonte e la data")
        for k in ("fonte", "data"):
            if not str(voce.get(k) or "").strip() or _non_so(voce.get(k)):
                out.append(f"«{dove}.{k}»: manca; scrivi la {k} del valore")

    if richiesti is not None:
        for k in richiesti:
            guarda(profilo.get(k), k)
        return out
    for k, v in profilo.get("mercato", {}).items():
        guarda(v, f"mercato.{k}")
    for s, riga in profilo.get("simboli", {}).items():
        for k, v in riga.items():
            if k != "corto":
                guarda(v, f"simboli.{s}.{k}")
    return out


def leggi_a_mano(percorso) -> dict:
    """Il file dei valori a mano, controllato: si ferma con i campi che mancano o valgono «non so»."""
    if not os.path.exists(percorso):
        raise Fermo(f"non trovo {percorso}: è il file dei valori a mano (broker, server, simboli, commissione, leva), "
                    "scritto da revisore e Claude Code con fonte e data (docs/95 §8).")
    with open(percorso, encoding="utf-8") as f:
        a_mano = json.load(f)
    mancano = campi_mancanti(a_mano, CAMPI_A_MANO)
    if mancano:
        raise Fermo(f"nel file {os.path.basename(percorso)}:\n  " + "\n  ".join(mancano))
    v = {k: a_mano[k]["valore"] for k in CAMPI_A_MANO}
    categorie = v["commissione_lotto_lato"]
    for s, cat in v["simboli"].items():
        if cat not in categorie:
            raise Fermo(f"la categoria di {s} ({cat!r}) non si capisce: usa una di {', '.join(categorie)} "
                        "(le categorie della commissione per lotto nel file a mano).")
    fuori = [s for s in v["lista_base"] if s not in v["simboli"]]
    if fuori:
        raise Fermo(f"lista di base: {', '.join(fuori)} non sono fra i simboli da compilare; aggiungili a «simboli».")
    return a_mano


# ------------------------------------------------------------------ MT5, sola lettura
def _mt5():
    import MetaTrader5
    return MetaTrader5


def connetti(a_mano: dict, mt5) -> dict:
    """Si aggancia al terminale del file a mano e controlla server e valuta del conto. Niente login né password."""
    terminale = a_mano["terminale"]["valore"]
    if not mt5.initialize(path=terminale):
        raise Fermo(f"MT5 non raggiungibile ({terminale}): apri MetaTrader 5, accedi al conto e riprova "
                    f"(errore MT5: {mt5.last_error()}).")
    conto = mt5.account_info()
    if conto is None:
        raise Fermo(f"MT5 non dà le informazioni del conto (errore MT5: {mt5.last_error()}): accedi al conto e riprova.")
    server, valuta = a_mano["server"]["valore"], a_mano["valuta_conto"]["valore"]
    if conto.server != server or conto.currency != valuta:
        raise Fermo(f"MT5 è collegato al server {conto.server}, conto in {conto.currency}; il file a mano dice server "
                    f"{server}, conto in {valuta}. Collega MT5 al conto giusto, o correggi il file a mano.")
    return {"server": conto.server, "valuta": conto.currency, "societa": getattr(conto, "company", "")}


def _info(nome: str, mt5):
    info = mt5.symbol_info(nome)
    if info is not None and not info.visible:
        mt5.symbol_select(nome, True)          # nel Market Watch: serve a tick e barre (nessun ordine)
        info = mt5.symbol_info(nome)
    if info is None:
        simili = mt5.symbols_get(group=f"*{nome[:3]}*") or []
        raise Fermo(f"{nome}: il simbolo non c'è nel terminale (nomi simili: "
                    f"{', '.join(s.name for s in simili[:8]) or 'nessuno'}). Correggi il nome nel file a mano.")
    return info


def prezzo_riferimento(nome: str, mt5) -> float:
    """(16/12/2026, incarico 100) Il prezzo a cui vale lo swap in punti letto oggi: la media di bid e ask di
    symbol_info_tick (sola lettura), letto subito dopo lo swap. Senza un tick valido FERMO."""
    tick = mt5.symbol_info_tick(nome)
    bid, ask = (float(tick.bid), float(tick.ask)) if tick is not None else (0.0, 0.0)
    if not (bid > 0 and ask > 0):
        raise Fermo(f"{nome}: MT5 non dà il prezzo di oggi (symbol_info_tick), che serve allo swap in punti. Apri il "
                    "simbolo nel Market Watch e rilancia.")
    return _pulito((bid + ask) / 2.0)


def da_mt5(nomi, mt5) -> dict:
    """symbol_info di ogni simbolo (sola lettura), come dizionario."""
    return {n: _info(n, mt5)._asdict() for n in nomi}


def riga_pip(nome: str, categoria: str, info: dict) -> str:
    """La riga pronta per SIMBOLI di engine/simboli.py (classe, pip, contratto, valuta, cifre); il pip per convenzione
    (forex 0,0001, 0,01 se quotato in yen; oro 0,10; indici 1 punto) va riletto prima di aggiungerla."""
    pip = {"forex": 0.01 if info["currency_profit"] == "JPY" else 0.0001, "metalli": 0.10, "indici": 1.0}.get(categoria)
    return (f'    "{nome}": ("{categoria}", {pip if pip is not None else "<pip>"}, {float(info["trade_contract_size"])!r}, '
            f'"{info["currency_profit"]}", {info["digits"]}),')


def controlla_pip(simboli: dict, mt5_info: dict) -> None:
    """Ogni simbolo ha la riga del pip in engine/simboli.py (unica fonte); se no, FERMO con le righe pronte."""
    from engine.simboli import in_tabella
    manca = [s for s in simboli if not in_tabella(s)]
    if manca:
        righe = "\n".join(riga_pip(s, simboli[s], mt5_info[s]) for s in manca)
        raise Fermo(f"{', '.join(manca)}: manca la riga del pip in engine/simboli.py. Righe pronte per SIMBOLI "
                    f"(classe, pip, contratto, valuta, cifre; dati da MT5, rileggi il pip):\n{righe}\n"
                    "e una riga anche in LOTTI e in LEVA.")


def traduci_swap(info: dict) -> dict:
    """
    Lo swap di MT5 tradotto (docs/95 §4), con + = pagato (in MT5 uno swap negativo si paga):
      punti                → prezzo per unità di contratto (swap × punto);
      valuta, per lotto    → importo nella valuta indicata per unità di contratto (swap ÷ contratto);
      interesse annuo      → frazione del prezzo all'anno (swap ÷ 100), a notte ÷ 360.
    Giorno triplo dal lunedì al venerdì. Un modo o un giorno triplo non previsto → FERMO.
    """
    modo, lungo, corto = int(info["swap_mode"]), float(info["swap_long"]), float(info["swap_short"])
    triplo = int(info["swap_rollover3days"])
    nome = info.get("name", "?")
    if not 1 <= triplo <= 5:
        raise Fermo(f"{nome}: giorno triplo dello swap {triplo} ({GIORNI[triplo] if 0 <= triplo < 7 else '?'}) non "
                    "previsto: la regola delle notti va dal lunedì al venerdì (docs/95 §4).")
    mt5_grezzo = {"swap_mode": modo, "swap_long": lungo, "swap_short": corto, "swap_rollover3days": triplo}
    if modo == SWAP_PUNTI:
        punto = float(info["point"])
        out = {"modo": "punti", "long": _pulito(-lungo * punto), "short": _pulito(-corto * punto),
               "unita": "prezzo per unità di contratto, a notte, al prezzo di riferimento (swap × punto)"}
    elif modo in (SWAP_VALUTA_BASE, SWAP_VALUTA_MARGINE, SWAP_VALUTA_CONTO):
        valuta = {SWAP_VALUTA_BASE: info["currency_base"], SWAP_VALUTA_MARGINE: info["currency_margin"],
                  SWAP_VALUTA_CONTO: None}[modo]
        contratto = float(info["trade_contract_size"])
        out = {"modo": "valuta", "valuta": valuta or "conto", "long": _pulito(-lungo / contratto),
               "short": _pulito(-corto / contratto),
               "unita": "importo nella valuta indicata per unità di contratto, a notte (swap ÷ contratto)"}
    elif modo == SWAP_INTERESSE:
        out = {"modo": "interesse", "long": _pulito(-lungo / 100.0), "short": _pulito(-corto / 100.0),
               "unita": "frazione del prezzo all'anno; a notte: prezzo × valore ÷ 360"}
    else:
        raise Fermo(f"{nome}: modo dello swap {modo} non previsto (si sanno tradurre: punti, valuta base, margine o "
                    "del conto per lotto, interesse annuo sul prezzo attuale; docs/95 §4).")
    out["triplo"] = GIORNI[triplo]
    out["mt5"] = mt5_grezzo
    return out


def swap_pct_notte(swap: dict, prezzo: float, dollari: float = 1.0, base: str | None = None) -> tuple[float, float]:
    """Lo swap di una notte in % del prezzo, long e short (+ = pagato), solo da leggere. `dollari`: dollari per 1 unità
    della valuta di profitto; `base`: la valuta base (per lo swap in valuta base). In un'altra valuta: non calcolato."""
    if swap["modo"] == "punti":
        return swap["long"] / prezzo * 100.0, swap["short"] / prezzo * 100.0
    if swap["modo"] == "interesse":
        return swap["long"] / 360.0 * 100.0, swap["short"] / 360.0 * 100.0
    if swap["valuta"] == base:                       # importo in valuta base per unità: × prezzo = in valuta di profitto
        return swap["long"] * 100.0, swap["short"] * 100.0
    if swap["valuta"] == "conto":                    # in dollari per unità
        return (swap["long"] / (prezzo * dollari) * 100.0, swap["short"] / (prezzo * dollari) * 100.0)
    return float("nan"), float("nan")


def _ticks(nome: str, da: dt.datetime, a: dt.datetime, mt5):
    t = mt5.copy_ticks_range(nome, da, a, mt5.COPY_TICKS_INFO)
    return t if t is not None and len(t) else None


def spread_mediano(nome: str, punto: float, mt5, oggi: dt.date, giorni: int = GIORNI_SPREAD) -> dict:
    """
    La mediana dello spread dei tick (ask − bid, in passi di prezzo) degli ultimi `giorni` giorni di mercato prima di
    oggi (un giorno di mercato = un giorno con tick), un giorno alla volta all'indietro. Meno giorni → FERMO.
    """
    spread, usati = [], []
    giorno = oggi - dt.timedelta(days=1)
    while len(usati) < giorni and (oggi - giorno).days <= GIORNI_CERCA:
        inizio = dt.datetime(giorno.year, giorno.month, giorno.day)
        t = _ticks(nome, inizio, inizio + dt.timedelta(days=1), mt5)
        if t is not None:
            spread.append(np.rint((t["ask"] - t["bid"]) / punto))
            usati.append(giorno)
        giorno -= dt.timedelta(days=1)
    if len(usati) < giorni:
        raise Fermo(f"{nome}: MT5 dà i tick di {len(usati)} giorni di mercato negli ultimi {GIORNI_CERCA} giorni, ne "
                    f"servono {giorni} per la mediana dello spread. Apri il grafico di {nome} in MT5 e riprova.")
    tutti = np.concatenate(spread)
    return {"passi": float(np.median(tutti)), "dal": min(usati).strftime("%d/%m/%Y"),
            "al": max(usati).strftime("%d/%m/%Y"), "giorni": len(usati), "tick": int(len(tutti))}


def barre_anno(nome: str, mt5, oggi: dt.date, prove: int = 10, attesa: float = 3.0) -> pd.DataFrame:
    """
    Un anno di barre M15 (copy_rates_range), indice naive in ora del server, come scarica_dati.scarica. Alla prima
    richiesta MT5 può star ancora scaricando lo storico: se la prima barra arriva più di 7 giorni dopo l'inizio
    chiesto riprova (`prove` volte, `attesa` secondi), poi FERMO.
    """
    fine = dt.datetime(oggi.year, oggi.month, oggi.day) + dt.timedelta(days=1)
    da = fine - dt.timedelta(days=366)
    for prova in range(prove):
        r = mt5.copy_rates_range(nome, mt5.TIMEFRAME_M15, da, fine)
        prima = None if r is None or not len(r) else pd.Timestamp(int(r["time"].min()), unit="s")
        if prima is not None and prima <= pd.Timestamp(da) + pd.Timedelta(days=7):
            break
        if prova < prove - 1:
            time.sleep(attesa)
    else:
        raise Fermo(f"{nome}: MT5 dà le barre M15 " + ("da nessun giorno" if prima is None else
                    f"solo dal {prima:%d/%m/%Y}") + f" (errore MT5: {mt5.last_error()}); ne serve un anno, dal "
                    f"{da:%d/%m/%Y}. Riprova fra un minuto (MT5 scarica lo storico); se resta così, in MT5 alza "
                    "Strumenti → Opzioni → Grafici → «Barre max nel grafico».")
    df = pd.DataFrame(r)
    df.index = pd.DatetimeIndex(pd.to_datetime(df["time"], unit="s"), name="Date")
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df.rename(columns={"open": "Open", "high": "High", "low": "Low", "close": "Close"})


def diagnosi_fuso(barre_forex: dict) -> dict:
    """Il fuso del server con broker_tz_diagnostic.diagnose_broker_offset su ogni forex; deve venire REGOLA_ATTESA su
    tutti, senza pari merito, se no FERMO."""
    from engine.broker_tz_diagnostic import diagnose_broker_offset
    if not barre_forex:
        raise Fermo("nessun simbolo forex fra i simboli da compilare: il fuso si diagnostica sui forex.")
    match = {}
    for nome, df in barre_forex.items():
        try:
            sintesi, _ = diagnose_broker_offset(df[["Open", "High", "Low", "Close"]], verbose=False)
        except ValueError as e:
            raise Fermo(f"fuso del server su {nome}: la diagnosi non si fa ({e}).")
        primo = sintesi.iloc[0]
        pari = len(sintesi) > 1 and sintesi.iloc[1]["match"] == primo["match"]
        if primo["ipotesi"] != REGOLA_ATTESA or pari:
            raise Fermo(f"fuso del server su {nome}: la diagnosi dice {primo['ipotesi']} (match {primo['match']:.1%}"
                        + (", a pari merito con un'altra regola" if pari else "")
                        + f"), atteso {REGOLA_ATTESA}. Non scrivo il profilo: il fuso va capito prima (docs/10).")
        match[nome] = float(primo["match"])
    return {"regola": REGOLA_ATTESA, "match": match}


def pausa_tipica(df: pd.DataFrame) -> str:
    """La pausa che torna più spesso (chiusura regolare, ora di New York), dati_mt5.pause; «nessuna» se non c'è."""
    from engine.dati_mt5 import pause            # 14/12, K3: da scarica_dati.py a engine/dati_mt5.py
    p = pause(df)["pausa_tipica"]
    return "nessuna" if p == "-" else p


# ------------------------------------------------------------------ commissione, cambio, leva
def controlla_commissione(simboli: dict, a_mano: dict, mt5) -> dict:
    """
    Per ogni categoria, la posizione chiusa con il volume più grande nello storico del conto (history_deals_get):
    somma delle commissioni dei suoi deal ÷ volume ÷ 2 = per lotto per lato. Deve tornare al centesimo con il file a
    mano, se no FERMO. Una categoria senza deal: «nessun deal da controllare».
    """
    attese = a_mano["commissione_lotto_lato"]["valore"]
    deals = mt5.history_deals_get(dt.datetime(2000, 1, 1), dt.datetime.now() + dt.timedelta(days=2)) or ()
    posizioni: dict = {}
    for d in deals:
        if d.symbol not in simboli or not d.position_id:
            continue
        p = posizioni.setdefault(d.position_id, {"simbolo": d.symbol, "dentro": 0.0, "fuori": 0.0,
                                                 "commissione": 0.0, "tempo": 0})
        p["commissione"] += float(d.commission)
        p["tempo"] = max(p["tempo"], int(d.time))
        if d.entry == 0:
            p["dentro"] += float(d.volume)
        else:
            p["fuori"] += float(d.volume)
    out = {}
    for categoria, attesa in attese.items():
        chiuse = [p for p in posizioni.values() if simboli[p["simbolo"]] == categoria and p["dentro"] > 0
                  and np.isclose(p["dentro"], p["fuori"])]
        if not chiuse:
            out[categoria] = {"esito": "nessun deal da controllare"}
            continue
        p = max(chiuse, key=lambda x: (x["dentro"], x["tempo"]))
        per_lato = -p["commissione"] / p["dentro"] / 2.0
        quando = dt.datetime.fromtimestamp(p["tempo"], dt.timezone.utc).strftime("%d/%m/%Y")
        riga = {"simbolo": p["simbolo"], "volume": p["dentro"], "data": quando, "per_lotto_lato": round(per_lato, 4)}
        if round(per_lato, 2) != round(float(attesa), 2):
            raise Fermo(f"commissione {categoria}: il deal {p['simbolo']} del {quando} ({_num(p['dentro'])} lotti) dà "
                        f"{_num(per_lato)} $ per lotto per lato, il file a mano dice {_num(float(attesa))} $. "
                        "Ricontrolla la commissione sul sito del broker e correggi il file a mano.")
        out[categoria] = {"esito": "torna", **riga}
    return out


def cambio_dollari(nome: str, info: dict, nomi, valuta_conto: str) -> dict | None:
    """Il simbolo per passare dalla valuta di profitto ai dollari: None se è già la valuta del conto; VVVUSD diretto,
    USDVVV al contrario; deve stare fra i simboli da compilare, se no FERMO."""
    v = info["currency_profit"]
    if v == valuta_conto:
        return None
    diretto, inverso = f"{v}{valuta_conto}", f"{valuta_conto}{v}"
    if diretto in nomi:
        return {"simbolo": diretto, "inverso": False}
    if inverso in nomi:
        return {"simbolo": inverso, "inverso": True}
    raise Fermo(f"{nome} è quotato in {v}: per passare ai dollari serve {diretto} (o {inverso}) fra i simboli da "
                "compilare. Aggiungilo a «simboli» nel file a mano.")


def leva_simbolo(nome: str, categoria: str, info: dict, a_mano: dict) -> int:
    """La leva massima retail dallo schema del file a mano (coppie principali, altre coppie, oro, indici principali)."""
    schema = a_mano["leva"]["valore"]
    if categoria == "forex":
        principali = set(schema["valute_principali"])
        coppia = {info["currency_base"], info["currency_profit"]}
        return int(schema["coppie_principali"] if coppia <= principali else schema["altre_coppie"])
    if categoria == "metalli" and info["currency_base"] == "XAU":
        return int(schema["oro"])
    if categoria == "indici" and nome in a_mano["indici_principali"]["valore"]:
        return int(schema["indici_principali"])
    raise Fermo(f"{nome}: la leva massima non si capisce dallo schema del file a mano ({categoria}, non è "
                "una coppia forex, l'oro o un indice principale). Aggiungi la regola con la fonte nel file a mano.")


# ------------------------------------------------------------------ il profilo MT5
def profilo_mt5(nome: str, a_mano: dict, mt5, oggi: dt.date | None = None, stampa=print) -> dict:
    """Il profilo finito di un broker MT5: valori a mano, MT5 (sola lettura), pip da engine/simboli.py."""
    from engine.livelli import GIORNATA_FX
    from engine.quarantena import ROLLOVER_DEFAULT
    oggi = oggi or dt.date.today()
    data = _data_oggi(oggi)
    v = {k: a_mano[k]["valore"] for k in CAMPI_A_MANO}
    simboli = dict(v["simboli"])
    tempi = {}

    t0 = time.perf_counter()
    conto = connetti(a_mano, mt5)
    server = conto["server"]
    stampa(f"Collegato a MT5 (sola lettura): server {server}, conto in {conto['valuta']}.")
    info = da_mt5(list(simboli), mt5)
    controlla_pip(simboli, info)
    swap = {s: traduci_swap({**info[s], "name": s}) for s in simboli}       # i controlli veloci prima dei tick
    for s, sw in swap.items():                 # (incarico 100) lo swap in punti vale al prezzo di oggi
        if sw["modo"] == "punti":
            sw["prezzo_riferimento"] = prezzo_riferimento(s, mt5)
            sw["prezzo_riferimento_data"] = data
    cambi = {s: cambio_dollari(s, info[s], simboli, v["valuta_conto"]) for s in simboli}
    leve = {s: leva_simbolo(s, simboli[s], info[s], a_mano) for s in simboli}
    fonte_mt5 = f"MT5 symbol_info, server {server} (sola lettura)"
    tempi["simboli"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    spread = {}
    for s in simboli:
        spread[s] = spread_mediano(s, float(info[s]["point"]), mt5, oggi)
        stampa(f"  {s}: spread dei tick, {spread[s]['giorni']} giorni di mercato ({spread[s]['dal']}–{spread[s]['al']},"
               f" {_num(spread[s]['tick'], 0)} tick): mediana {_num(spread[s]['passi'], 1)} punti")
    tempi["spread"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    barre = {s: barre_anno(s, mt5, oggi) for s in simboli}
    fuso = diagnosi_fuso({s: barre[s] for s in simboli if simboli[s] == "forex"})
    pause_ = {s: pausa_tipica(barre[s]) for s in simboli}
    tempi["barre"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    commissione = controlla_commissione(simboli, a_mano, mt5)
    tempi["deal"] = time.perf_counter() - t0

    righe = {}
    for s, categoria in simboli.items():
        i = info[s]
        mediano = spread[s]
        righe[f"{nome}_{s}"] = {
            "corto": s,
            "categoria": _voce(categoria, "file a mano, «simboli»", a_mano["simboli"]["data"]),
            "valuta": _voce(i["currency_profit"], f"{fonte_mt5}: currency_profit", data, "valuta di profitto"),
            "valute": _voce({"base": i["currency_base"], "profitto": i["currency_profit"],
                             "margine": i["currency_margin"]}, f"{fonte_mt5}: currency_base, _profit, _margin", data),
            "contratto": _voce(float(i["trade_contract_size"]), f"{fonte_mt5}: trade_contract_size", data,
                               "unità di contratto per 1 lotto"),
            "cifre": _voce(int(i["digits"]), f"{fonte_mt5}: digits", data),
            "passo": _voce(float(i["point"]), f"{fonte_mt5}: point", data,
                           "il passo di prezzo: un punto MT5, 10^-cifre (lo spread è in punti)"),
            "valore_passo": _voce(_pulito(i["trade_tick_value"]), f"{fonte_mt5}: trade_tick_value", data,
                                  f"in {v['valuta_conto']} per 1 lotto, al cambio del giorno"),
            "lotti": _voce({"minimo": float(i["volume_min"]), "passo": float(i["volume_step"]),
                            "massimo": float(i["volume_max"])}, f"{fonte_mt5}: volume_min, _step, _max", data),
            "leva": _voce(leve[s], a_mano["leva"]["fonte"], a_mano["leva"]["data"],
                          "leva massima retail della categoria"),
            "commissione_pct_lato": _voce(float(v["commissione_pct_lato"]), a_mano["commissione_pct_lato"]["fonte"],
                                          a_mano["commissione_pct_lato"]["data"], _profili.NON_PREVISTO),
            "spread_passi": _voce(mediano["passi"], f"MT5 copy_ticks_range, server {server}: mediana di ask − bid su "
                                  f"{_num(mediano['tick'], 0)} tick, {mediano['giorni']} giorni di mercato dal {mediano['dal']} "
                                  f"al {mediano['al']}", data,
                                  "il pavimento dello spread: per ogni barra vale il più alto fra la colonna spread dei "
                                  "dati e questo valore (docs/95 §4, decisione 4)"),
            "swap": _voce(swap[s], f"{fonte_mt5}: swap_long, swap_short, swap_mode, swap_rollover3days"
                          + ("; prezzo_riferimento: symbol_info_tick, media di bid e ask" if swap[s]["modo"] == "punti"
                             else ""), data,
                          "+ = pagato; lo swap di oggi, usato su tutta la storia (docs/95 §4, decisione 5)"
                          + ("; scala con il prezzo: prezzo della notte × valore ÷ prezzo_riferimento (incarico 100)"
                             if swap[s]["modo"] == "punti" else "")),
            "calcolo": _voce(CALCOLO.get(int(i["trade_calc_mode"]), f"codice {int(i['trade_calc_mode'])}"),
                             f"{fonte_mt5}: trade_calc_mode", data),
            "margine": _voce({"iniziale": float(i["margin_initial"]), "mantenimento": float(i["margin_maintenance"]),
                              "coperto": float(i["margin_hedged"])}, f"{fonte_mt5}: margin_initial, "
                             "_maintenance, _hedged", data, "0 = MT5 lo calcola dal tipo di calcolo e dalla leva"),
            "cambio_dollari": _voce(cambi[s], "la valuta di profitto e i simboli da compilare (docs/95 §4)", data,
                                    "null: già in dollari; inverso: si usa 1 ÷ prezzo"),
            "pausa_tipica": _voce(pause_[s], f"MT5 copy_rates_range, un anno di barre M15 (scarica_dati.pause)", data,
                                  "la chiusura regolare più frequente, in ora di New York"),
        }

    controllo = "; ".join(f"{c}: {r['esito']}" + (f" (deal {r['simbolo']} del {r['data']}, {_num(r['volume'])} lotti, "
                                                   f"{_num(r['per_lotto_lato'])} $)" if r["esito"] == "torna" else "")
                          for c, r in commissione.items())
    cm = a_mano["commissione_lotto_lato"]
    mercato = {
        "dati": _voce(f"MT5, server {server}", "MT5 account_info (sola lettura)", data),
        "ora_barre": _voce(fuso["regola"], "broker_tz_diagnostic.diagnose_broker_offset su un anno di barre M15 dei "
                           "forex, match " + ", ".join(f"{s} {_num(m * 100, 1)}%" for s, m in fuso["match"].items()), data),
        "giornata": _voce(GIORNATA_FX, "engine/livelli.py, GIORNATA_FX: la giornata finisce alle 17:00 di New York "
                          "(docs/95 §1)", data),
        "rollover": _voce(list(ROLLOVER_DEFAULT), "engine/quarantena.py, ROLLOVER_DEFAULT (docs/11): 16:45–18:00 New "
                          "York", data),
        "volume_comprato": _voce(False, "MT5 non dà il volume comprato a mercato (docs/95 §5)", data),
        "tenuta": _voce("swap", "MT5: lo swap di ogni simbolo (docs/95 §4)", data),
        "solo_long": _voce(False, "CFD: long e short", data),
        "lista_base": _voce(list(v["lista_base"]), a_mano["lista_base"]["fonte"], a_mano["lista_base"]["data"]),
        "commissione_lotto_lato": _voce(dict(cm["valore"]), cm["fonte"], cm["data"],
                                        f"{cm.get('nota', '')}; controllo sui deal del conto: {controllo}".lstrip("; ")),
        "broker": _voce(v["broker"], a_mano["broker"]["fonte"], a_mano["broker"]["data"]),
        "tipo_conto": _voce(v["tipo_conto"], a_mano["tipo_conto"]["fonte"], a_mano["tipo_conto"]["data"]),
        "valuta_conto": _voce(v["valuta_conto"], "file a mano e MT5 account_info", data),
        "server": _voce(server, "file a mano e MT5 account_info", data),
    }
    profilo = {"profilo": nome, "data": "", "mercato": mercato, "simboli": righe}
    profilo["data"] = _profili.data_profilo(profilo)

    # le righe a schermo: una per simbolo, il fuso, il controllo della commissione
    stampa("")
    for s in simboli:
        r = righe[f"{nome}_{s}"]
        sw = r["swap"]["valore"]
        unita = {"punti": "punti", "interesse": "% annuo", "valuta": "per lotto"}[sw["modo"]]
        stampa(f"{s}: letto da MT5, contratto {_num(r['contratto']['valore'], 0)}, {r['cifre']['valore']} cifre, lotti "
               f"{_num(r['lotti']['valore']['minimo'])}–{_num(r['lotti']['valore']['massimo'], 0)}, swap "
               f"{_num(sw['mt5']['swap_long'])} / {_num(sw['mt5']['swap_short'])} {unita}, triplo {sw['triplo']}, "
               f"spread mediano {_num(r['spread_passi']['valore'], 1)} punti, leva {r['leva']['valore']}, "
               f"pausa tipica {r['pausa_tipica']['valore']}")
    stampa(f"Fuso del server: {fuso['regola']}, match " + ", ".join(f"{s} {_num(m * 100, 1)}%" for s, m in fuso["match"].items()))
    for c, r in commissione.items():
        if r["esito"] == "torna":
            stampa(f"Commissione {c}: deal {r['simbolo']} del {r['data']}, {_num(r['volume'])} lotti, "
                   f"{_num(r['per_lotto_lato'])} $ per lotto per lato: torna")
        else:
            stampa(f"Commissione {c}: {r['esito']}")
    stampa(f"Tempi: simboli {_num(tempi['simboli'], 1)} s, spread dei tick {_num(tempi['spread'], 1)} s, barre e fuso "
           f"{_num(tempi['barre'], 1)} s, deal {_num(tempi['deal'], 1)} s")
    profilo["_costi_tipici"] = costi_tipici(profilo, info, a_mano)      # solo per la stampa, tolto prima di scrivere
    return profilo


def costi_tipici(profilo: dict, info: dict, a_mano: dict) -> list[dict]:
    """Per simbolo, al prezzo di oggi: spread mediano in pips e in %, swap per notte long e short in %, commissione di
    andata e ritorno in % (solo da leggere)."""
    from engine.simboli import pip_symbol
    commissioni = a_mano["commissione_lotto_lato"]["valore"]
    prezzi = {s: (float(i["bid"]) + float(i["ask"])) / 2.0 for s, i in info.items()}
    out = []
    for r in profilo["simboli"].values():
        s = r["corto"]
        prezzo = prezzi[s]
        spread_prezzo = r["spread_passi"]["valore"] * r["passo"]["valore"]
        cambio = r["cambio_dollari"]["valore"]
        dollari = 1.0 if cambio is None else (1.0 / prezzi[cambio["simbolo"]] if cambio["inverso"]
                                              else prezzi[cambio["simbolo"]])
        controvalore = r["contratto"]["valore"] * prezzo * dollari
        lungo, corto = swap_pct_notte(r["swap"]["valore"], prezzo, dollari, r["valute"]["valore"]["base"])
        out.append({"simbolo": s, "prezzo": prezzo, "spread_pips": spread_prezzo / pip_symbol(s),
                    "spread_pct": spread_prezzo / prezzo * 100.0, "swap_long_pct": lungo, "swap_short_pct": corto,
                    "commissione_ar_pct": 2.0 * commissioni[r["categoria"]["valore"]] / controvalore * 100.0})
    return out


def stampa_costi(costi: list[dict], stampa=print) -> None:
    stampa("\nCosti tipici al prezzo di oggi (+ = pagato):")
    stampa(f"  {'simbolo':<8}{'spread pips':>12}{'spread %':>11}{'swap long %':>13}{'swap short %':>14}"
           f"{'comm. A/R %':>13}")
    for c in costi:
        stampa(f"  {c['simbolo']:<8}{_num(c['spread_pips']):>12}{_num(c['spread_pct'], 4):>11}"
               f"{_num(c['swap_long_pct'], 4):>13}{_num(c['swap_short_pct'], 4):>14}{_num(c['commissione_ar_pct'], 4):>13}")


def scrivi_profilo(profilo: dict, percorso) -> None:
    """Il file finito, solo se nessun campo manca o vale «non so» (engine.profili.scrivi_profilo: controllato e
    scritto in un colpo, prima .tmp e poi rinominato)."""
    mancano = campi_mancanti(profilo)
    if mancano:
        raise Fermo("nel profilo finito:\n  " + "\n  ".join(mancano))
    _profili.scrivi_profilo(profilo, percorso)


# ------------------------------------------------------------------ main
def main(argv=None, cartella=None, mt5=None, oggi: dt.date | None = None, stampa=print) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    cartella = str(cartella or CARTELLA_PROFILI)
    if len(argv) != 1:
        stampa("Uso: python compila_profilo.py <PROFILO>   (es. PEPPERSTONE_RAZOR, BINANCE_PERP)")
        return 2
    nome = argv[0].strip().upper()
    percorso = os.path.join(cartella, f"{nome}.json")
    inizio = time.perf_counter()
    try:
        if nome in _profili.nomi_crypto():
            profilo = _profili.profilo_crypto(nome)          # la funzione di K1: le tabelle di oggi
            scrivi_profilo(profilo, percorso)
        else:
            a_mano = leggi_a_mano(os.path.join(cartella, f"{nome}_a_mano.json"))
            mt5 = mt5 or _mt5()
            try:
                profilo = profilo_mt5(nome, a_mano, mt5, oggi, stampa)
            finally:
                mt5.shutdown()                               # chiude la connessione di Python, non il terminale
            costi = profilo.pop("_costi_tipici")
            scrivi_profilo(profilo, percorso)
            stampa_costi(costi, stampa)
    except Fermo as e:
        stampa(f"\nFERMO: {e}\nIl file {os.path.relpath(percorso, QUI)} non è stato toccato.")
        return 1
    stampa(f"\nPROFILO SCRITTO: {os.path.relpath(percorso, QUI).replace(os.sep, '/')}, {len(profilo['simboli'])} "
           f"simboli, valori del {profilo['data']} ({time.perf_counter() - inizio:.0f} s)")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")     # la console di Windows non stampa tutti i caratteri
    except Exception:
        pass
    sys.exit(main())
