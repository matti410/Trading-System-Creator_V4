"""
Suite di collaudo dello script dei costi, compila_profilo.py (docs/95 §8, lavoro K2).

Si lancia da terminale, dalla cartella del progetto:

    python test_compila_profilo.py

Niente rete, niente MetaTrader 5 vero: un MT5 finto (conto, symbol_info, tick, barre M15 di un anno, deal) e file in
una cartella temporanea. Stampa una riga per collaudo e alla fine «RISULTATO: n/n test superati».

  A  il giro completo con l'MT5 finto: file scritto e controllato, valori come a mano
  B  si ferma e lascia intatto il file di prima: campo «non so», campo mancante, server o valuta diversi, fuso
     diverso, cambio mancante, riga del pip mancante, leva che non si capisce, pochi giorni di tick
  C  i modi dello swap tradotti a mano; modo o giorno triplo non previsti fermano
  D  la commissione sul deal vero: torna, non torna, la posizione con il volume più grande, nessun deal
  E  la mediana dello spread su tick finti
  F  i profili crypto identici al bit; profili_disponibili() senza i file _a_mano; il file vero PEPPERSTONE_RAZOR
"""
from __future__ import annotations

import contextlib
import copy
import datetime as dt
import io
import json
import os
import shutil
import sys
import tempfile
import types
import warnings
from types import SimpleNamespace

import numpy as np
import pandas as pd

try:                                    # scarica_dati (le pause tipiche) importa MetaTrader5: su un PC senza, uno stub
    import MetaTrader5  # noqa: F401
except ImportError:
    _stub = types.ModuleType("MetaTrader5")
    _stub.__getattr__ = lambda nome: 0
    sys.modules["MetaTrader5"] = _stub

import compila_profilo as cp
from engine import profili

warnings.simplefilter("ignore")
QUI = os.path.dirname(os.path.abspath(__file__))
OGGI = dt.date(2026, 12, 14)            # un lunedì
NY = "America/New_York"
ESITI: list[bool] = []


def check(nome: str, ok: bool, dettaglio: str = "") -> None:
    ESITI.append(bool(ok))
    print(f"[{'OK ' if ok else 'NO '}] {nome}" + (f"  ({dettaglio})" if dettaglio and not ok else ""))


# ------------------------------------------------------------------ l'MT5 finto
def _info(nome, base, profitto, cifre, contratto, swap_mode, swap_long, swap_short, triplo, calcolo=5, margine=None,
          bid=1.0):
    punto = 10.0 ** -cifre
    return {"name": nome, "path": f"Finto\\{nome}", "digits": cifre, "point": punto, "trade_contract_size": contratto,
            "trade_tick_size": punto, "trade_tick_value": 1.0, "volume_min": 0.01, "volume_step": 0.01,
            "volume_max": 100.0, "currency_base": base, "currency_profit": profitto,
            "currency_margin": margine or base, "swap_long": swap_long, "swap_short": swap_short,
            "swap_mode": swap_mode, "swap_rollover3days": triplo, "trade_calc_mode": calcolo, "margin_initial": 0.0,
            "margin_maintenance": 0.0, "margin_hedged": contratto, "visible": True, "bid": bid, "ask": bid + punto}


INFO = {
    "EURUSD": _info("EURUSD", "EUR", "USD", 5, 100_000.0, 1, -7.61, 1.99, 3, bid=1.1),
    "USDJPY": _info("USDJPY", "USD", "JPY", 3, 100_000.0, 1, 4.27, -17.41, 3, bid=150.0),
    "XAUUSD": _info("XAUUSD", "XAU", "USD", 2, 100.0, 1, -75.81, 23.29, 3, bid=3700.0),
    "US500": _info("US500", "USD", "USD", 1, 1.0, 5, -6.44, 1.44, 5, calcolo=2, bid=6000.0),
    "GER40": _info("GER40", "EUR", "EUR", 1, 1.0, 5, -4.94, -0.06, 5, calcolo=2, bid=24000.0),
}
SPREAD_TICK = {"EURUSD": [0, 0, 0, 1, 3], "USDJPY": [1, 2, 2, 3, 9], "XAUUSD": [10, 12, 12, 14, 30],
               "US500": [3, 4, 4, 5, 6], "GER40": [8, 9, 9, 9, 20]}
MEDIANE = {"EURUSD": 0.0, "USDJPY": 2.0, "XAUUSD": 12.0, "US500": 4.0, "GER40": 9.0}


class _Info(SimpleNamespace):
    def _asdict(self):
        return dict(vars(self))


def _deal(posizione, simbolo, entrata, volume, commissione, tempo=1797256234):
    return SimpleNamespace(position_id=posizione, symbol=simbolo, entry=entrata, volume=volume,
                           commission=commissione, time=tempo)


DEAL_EURUSD = [_deal(1, "EURUSD", 0, 1.0, -3.5), _deal(1, "EURUSD", 1, 1.0, -3.5)]


class MT5Finto:
    COPY_TICKS_INFO = 2
    TIMEFRAME_M15 = 15

    def __init__(self, server="PepperstoneUK-Demo", valuta="USD", info=None, deals=None, fuso="NY+7",
                 giorni_tick=None):
        self.server, self.valuta, self.fuso = server, valuta, fuso
        self.info = copy.deepcopy(INFO if info is None else info)
        self.deals = list(DEAL_EURUSD if deals is None else deals)
        self.giorni_tick = giorni_tick          # None = tutti i giorni feriali; un numero = solo gli ultimi n feriali
        self.chiamate = []

    def initialize(self, path=None):
        self.chiamate.append("initialize")
        return True

    def shutdown(self):
        self.chiamate.append("shutdown")

    def last_error(self):
        return (1, "Success")

    def account_info(self):
        return SimpleNamespace(server=self.server, currency=self.valuta, company="Finta")

    def symbol_info(self, nome):
        return _Info(**self.info[nome]) if nome in self.info else None

    def symbol_select(self, nome, attivo):
        return nome in self.info

    def symbol_info_tick(self, nome):           # (incarico 100) il prezzo di riferimento dello swap in punti
        self.chiamate.append("symbol_info_tick")
        i = self.info.get(nome)
        return None if i is None else SimpleNamespace(bid=i["bid"], ask=i["ask"], time=1797256234)

    def symbols_get(self, group=None):
        return []

    def copy_ticks_range(self, nome, da, a, flags):
        feriali = [OGGI - dt.timedelta(days=k) for k in range(1, 60) if (OGGI - dt.timedelta(days=k)).weekday() < 5]
        ammessi = feriali if self.giorni_tick is None else feriali[:self.giorni_tick]
        if da.date() not in ammessi:
            return np.zeros(0, dtype=[("bid", "f8"), ("ask", "f8")])
        punto = self.info[nome]["point"]
        spread = np.array(SPREAD_TICK[nome], dtype=float)
        t = np.zeros(len(spread), dtype=[("bid", "f8"), ("ask", "f8")])
        t["bid"] = self.info[nome]["bid"]
        t["ask"] = t["bid"] + spread * punto
        return t

    def copy_rates_range(self, nome, tf, da, a):
        utc = pd.date_range(pd.Timestamp(da, tz="UTC"), pd.Timestamp(a, tz="UTC"), freq="15min", inclusive="left")
        ny = utc.tz_convert(NY)
        ora = ny.hour + ny.minute / 60.0
        giorno = ny.dayofweek                                      # lunedì 0 … domenica 6
        aperto = ((giorno == 6) & (ora >= 17)) | (giorno <= 3) | ((giorno == 4) & (ora < 17))
        if self.info[nome]["trade_calc_mode"] == 2:                # gli indici finti chiudono ogni giorno 17–18 NY
            aperto &= ~(ny.hour == 17)
        ny = ny[aperto]
        if self.fuso == "NY+7":
            server = ny.tz_localize(None) + pd.Timedelta(hours=7)
        else:                                                      # fisso GMT+2
            server = ny.tz_convert("UTC").tz_localize(None) + pd.Timedelta(hours=2)
        r = np.zeros(len(server), dtype=[("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"),
                                         ("close", "f8"), ("tick_volume", "i8"), ("spread", "i4"),
                                         ("real_volume", "i8")])
        r["time"] = (server - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)
        r["open"] = r["high"] = r["low"] = r["close"] = self.info[nome]["bid"]
        return r

    def history_deals_get(self, da, a):
        return tuple(self.deals)


A_MANO = {
    "profilo": "PROVA_RAZOR",
    "broker": {"valore": "Pepperstone", "fonte": "prova", "data": "14/12/2026"},
    "tipo_conto": {"valore": "Razor", "fonte": "prova", "data": "14/12/2026"},
    "valuta_conto": {"valore": "USD", "fonte": "prova", "data": "14/12/2026"},
    "server": {"valore": "PepperstoneUK-Demo", "fonte": "prova", "data": "14/12/2026"},
    "terminale": {"valore": "C:\\finto\\terminal64.exe", "fonte": "prova", "data": "14/12/2026"},
    "lista_base": {"valore": ["EURUSD", "USDJPY"], "fonte": "prova", "data": "14/12/2026"},
    "simboli": {"valore": {"EURUSD": "forex", "USDJPY": "forex", "XAUUSD": "metalli", "US500": "indici",
                           "GER40": "indici"}, "fonte": "prova", "data": "14/12/2026"},
    "commissione_lotto_lato": {"valore": {"forex": 3.5, "metalli": 3.5, "indici": 0.0}, "fonte": "prova",
                               "data": "14/12/2026", "nota": "indici: non previsto (0)"},
    "commissione_pct_lato": {"valore": 0.0, "fonte": "prova", "data": "14/12/2026", "nota": "non previsto"},
    "leva": {"valore": {"valute_principali": ["USD", "EUR", "JPY", "GBP", "CAD", "CHF"], "coppie_principali": 30,
                        "altre_coppie": 20, "oro": 20, "indici_principali": 20}, "fonte": "prova",
             "data": "14/12/2026"},
    "indici_principali": {"valore": ["US500", "GER40"], "fonte": "prova", "data": "14/12/2026"},
}


def _giro(cartella, a_mano=None, mt5=None, nome="PROVA_RAZOR"):
    """Scrive il file a mano in `cartella` e lancia main; ritorna (codice d'uscita, testo stampato, mt5)."""
    if a_mano is not False:
        with open(os.path.join(cartella, f"{nome}_a_mano.json"), "w", encoding="utf-8") as f:
            json.dump(A_MANO if a_mano is None else a_mano, f, ensure_ascii=False)
    mt5 = mt5 or MT5Finto()
    righe = []
    with contextlib.redirect_stdout(io.StringIO()):
        codice = cp.main([nome], cartella=cartella, mt5=mt5, oggi=OGGI, stampa=righe.append)
    return codice, "\n".join(righe), mt5


def _con(**modifiche):
    a = copy.deepcopy(A_MANO)
    for k, v in modifiche.items():
        if v is None:
            a.pop(k)
        else:
            a[k] = v
    return a


# ------------------------------------------------------------------ A · il giro completo
def _giro_completo(base) -> None:
    print("\nA · Il giro completo con l'MT5 finto")
    codice, testo, mt5 = _giro(base)
    percorso = os.path.join(base, "PROVA_RAZOR.json")
    check("A1. esce con 0, stampa «PROFILO SCRITTO» e scrive il file; MT5 si chiude (solo la connessione)",
          codice == 0 and "PROFILO SCRITTO:" in testo and os.path.exists(percorso) and mt5.chiamate[-1] == "shutdown",
          testo[-300:])
    p = profili.leggi_profilo("PROVA_RAZOR", base)
    check("A2. il file passa il controllo di engine/profili (leggi_profilo) e non ha campi «non so» o senza fonte",
          not cp.campi_mancanti(p) and p["data"] == "14/12/2026")
    m = {k: v["valore"] for k, v in p["mercato"].items()}
    check("A3. mercato: ora NY+7 dalla diagnosi, giornata 17:00 NY, rollover 16:45–18:00, swap, long e short, "
          "niente volume comprato, commissione per categoria del file a mano",
          m["ora_barre"] == "A_US_DST (NY+7h)" and m["giornata"] == "fx" and m["rollover"] == ["16:45", "18:00"]
          and m["tenuta"] == "swap" and m["solo_long"] is False and m["volume_comprato"] is False
          and m["commissione_lotto_lato"] == {"forex": 3.5, "metalli": 3.5, "indici": 0.0}
          and m["lista_base"] == ["EURUSD", "USDJPY"], f"{m}")
    s = {r["corto"]: {k: (v["valore"] if isinstance(v, dict) else v) for k, v in r.items()}
         for r in p["simboli"].values()}
    check("A4. i nomi interi sono PROFILO_NOME, nell'ordine del file a mano",
          list(p["simboli"]) == [f"PROVA_RAZOR_{n}" for n in A_MANO["simboli"]["valore"]])
    check("A5. contratto, cifre, passo, lotti, valute da symbol_info; commissione % «non previsto» = 0",
          s["EURUSD"]["contratto"] == 100_000.0 and s["EURUSD"]["cifre"] == 5 and s["EURUSD"]["passo"] == 1e-05
          and s["US500"]["contratto"] == 1.0 and s["US500"]["cifre"] == 1
          and s["XAUUSD"]["lotti"] == {"minimo": 0.01, "passo": 0.01, "massimo": 100.0}
          and s["GER40"]["valute"] == {"base": "EUR", "profitto": "EUR", "margine": "EUR"}
          and all(r["commissione_pct_lato"] == 0.0 for r in s.values())
          and all(r["commissione_pct_lato"]["nota"] == profili.NON_PREVISTO for r in p["simboli"].values()))
    check("A6. leva dallo schema: EURUSD e USDJPY 30 (coppie principali), oro 20, indici principali 20",
          {n: r["leva"] for n, r in s.items()} == {"EURUSD": 30, "USDJPY": 30, "XAUUSD": 20, "US500": 20, "GER40": 20})
    check("A7. cambio in dollari: EURUSD e US500 nessuno, USDJPY → USDJPY al contrario, GER40 → EURUSD",
          s["EURUSD"]["cambio_dollari"] is None and s["US500"]["cambio_dollari"] is None
          and s["USDJPY"]["cambio_dollari"] == {"simbolo": "USDJPY", "inverso": True}
          and s["GER40"]["cambio_dollari"] == {"simbolo": "EURUSD", "inverso": False})
    check("A8. spread: la mediana dei tick in passi, scritta con le date (20 giorni di mercato)",
          {n: r["spread_passi"] for n, r in s.items()} == MEDIANE
          and "20 giorni di mercato dal 16/11/2026 al 11/12/2026" in p["simboli"]["PROVA_RAZOR_EURUSD"]["spread_passi"]["fonte"],
          p["simboli"]["PROVA_RAZOR_EURUSD"]["spread_passi"]["fonte"])
    check("A9. swap tradotto: EURUSD in punti (long 7,61e-05 pagato, short −1,99e-05 incassato, triplo mercoledì); "
          "US500 interesse annuo 0,0644 / −0,0144, triplo venerdì",
          s["EURUSD"]["swap"]["modo"] == "punti" and s["EURUSD"]["swap"]["long"] == 7.61e-05
          and s["EURUSD"]["swap"]["short"] == -1.99e-05 and s["EURUSD"]["swap"]["triplo"] == "mercoledì"
          and s["US500"]["swap"]["modo"] == "interesse" and s["US500"]["swap"]["long"] == 0.0644
          and s["US500"]["swap"]["short"] == -0.0144 and s["US500"]["swap"]["triplo"] == "venerdì")
    check("A10. pause tipiche da un anno di barre: forex nessuna, indici 17:00-18:00 NY",
          s["EURUSD"]["pausa_tipica"] == "nessuna" and s["US500"]["pausa_tipica"] == "17:00-18:00 NY",
          f"{s['EURUSD']['pausa_tipica']} · {s['US500']['pausa_tipica']}")
    check("A11. a schermo: una riga per simbolo, il fuso, il controllo della commissione, i costi tipici in %",
          all(f"{n}: letto da MT5" in testo for n in s) and "Fuso del server: A_US_DST (NY+7h)" in testo
          and "Commissione forex: deal EURUSD" in testo and "torna" in testo
          and "Commissione metalli: nessun deal da controllare" in testo and "Costi tipici" in testo)
    check("A12. l'MT5 finto è stato solo letto: nessuna funzione di ordine esiste né viene chiamata",
          not any(c.startswith("order") for c in mt5.chiamate) and not hasattr(mt5, "order_send"))
    sw = {n: r["swap"] for n, r in s.items()}
    check("A13. (incarico 100) swap in punti con il prezzo di riferimento = media di bid e ask di symbol_info_tick e "
          "la data (EURUSD (1,1 + 1,10001) ÷ 2 = 1,100005; oro 3.700,005); gli indici («interesse») senza",
          np.isclose(sw["EURUSD"]["prezzo_riferimento"], 1.100005) and sw["EURUSD"]["prezzo_riferimento_data"] == "14/12/2026"
          and np.isclose(sw["XAUUSD"]["prezzo_riferimento"], 3700.005) and "symbol_info_tick" in mt5.chiamate
          and "prezzo_riferimento" not in sw["US500"] and "prezzo_riferimento" not in sw["GER40"]
          and "symbol_info_tick" in p["simboli"]["PROVA_RAZOR_EURUSD"]["swap"]["fonte"],
          f"{ {n: v.get('prezzo_riferimento') for n, v in sw.items()} } {sw['EURUSD'].get('prezzo_riferimento_data')}")


# ------------------------------------------------------------------ B · si ferma e lascia il file di prima
def _fermi(base) -> None:
    print("\nB · Si ferma con il campo e cosa scrivere; il file finito di prima resta intatto")
    percorso = os.path.join(base, "PROVA_RAZOR.json")
    _giro(base)
    with open(percorso, "rb") as f:
        prima = f.read()
    tempo = os.path.getmtime(percorso)

    def fermo(nome, a_mano=None, mt5=None, attesi=()):
        codice, testo, _ = _giro(base, a_mano, mt5)
        with open(percorso, "rb") as f:
            intatto = f.read() == prima and os.path.getmtime(percorso) == tempo
        check(nome, codice == 1 and "FERMO:" in testo and "non è stato toccato" in testo and intatto
              and all(a in testo for a in attesi), testo[-400:])

    non_so = _con(server={"valore": "non so", "fonte": "prova", "data": "14/12/2026"})
    fermo("B1. il server vale «non so»: FERMO con il campo", non_so, attesi=("«server»", "non so"))
    comm = _con(commissione_lotto_lato={"valore": {"forex": "non so", "metalli": 3.5, "indici": 0.0},
                                        "fonte": "prova", "data": "14/12/2026"})
    fermo("B2. una commissione «non so» dentro la voce: FERMO (un costo mancante non diventa 0)", comm,
          attesi=("«commissione_lotto_lato»",))
    fermo("B3. manca la voce «leva»: FERMO con cosa scrivere", _con(leva=None), attesi=("«leva»", "manca"))
    senza_fonte = _con(broker={"valore": "Pepperstone", "fonte": "", "data": "14/12/2026"})
    fermo("B4. una voce senza fonte: FERMO", senza_fonte, attesi=("«broker.fonte»",))
    fermo("B5. MT5 collegato a un altro server: FERMO con quello che vede",
          mt5=MT5Finto(server="ICMarketsEU-Demo"), attesi=("ICMarketsEU-Demo", "PepperstoneUK-Demo"))
    fermo("B6. conto in un'altra valuta: FERMO", mt5=MT5Finto(valuta="EUR"), attesi=("conto in EUR",))
    fermo("B7. il fuso dice fisso GMT+2: FERMO", mt5=MT5Finto(fuso="GMT+2"), attesi=("fuso del server",
                                                                                     "atteso A_US_DST (NY+7h)"))
    senza_eur = _con(simboli={"valore": {"USDJPY": "forex", "GER40": "indici"}, "fonte": "prova",
                              "data": "14/12/2026"}, lista_base={"valore": ["USDJPY"], "fonte": "prova",
                                                                 "data": "14/12/2026"})
    fermo("B8. GER40 senza EURUSD nella lista: FERMO, serve il simbolo del cambio", senza_eur,
          attesi=("GER40 è quotato in EUR", "EURUSD"))
    info = copy.deepcopy(INFO)
    info["FOO40"] = _info("FOO40", "USD", "USD", 1, 1.0, 5, -1.0, -1.0, 5, calcolo=2)
    SPREAD_TICK["FOO40"] = [1, 1, 1]
    foo = _con(simboli={"valore": {**A_MANO["simboli"]["valore"], "FOO40": "indici"}, "fonte": "prova",
                        "data": "14/12/2026"})
    fermo("B9. un simbolo senza la riga del pip in engine/simboli.py: FERMO con la riga pronta",
          foo, MT5Finto(info=info), attesi=("manca la riga del pip", '"FOO40": ("indici", 1.0, 1.0, "USD", 1),'))
    from engine import simboli
    simboli.SIMBOLI["FOO40"] = ("indici", 1.0, 1.0, "USD", 1)          # solo per la prova, tolta subito dopo
    try:
        fermo("B10. un indice fuori dagli indici principali: la leva non si capisce, FERMO", foo, MT5Finto(info=info),
              attesi=("FOO40", "la leva massima non si capisce"))
    finally:
        simboli.SIMBOLI.pop("FOO40")
        SPREAD_TICK.pop("FOO40")
    fermo("B11. solo 12 giorni di tick: FERMO, la mediana vuole 20 giorni di mercato", mt5=MT5Finto(giorni_tick=12),
          attesi=("12 giorni di mercato", "ne servono 20"))
    senza_prezzo = MT5Finto()
    senza_prezzo.symbol_info_tick = lambda nome: None
    fermo("B11b. (incarico 100) MT5 non dà il prezzo di oggi (symbol_info_tick vuoto): FERMO, lo swap in punti non ha "
          "il prezzo di riferimento", mt5=senza_prezzo, attesi=("symbol_info_tick", "swap in punti"))
    categoria = _con(simboli={"valore": {**A_MANO["simboli"]["valore"], "US500": "azioni"}, "fonte": "prova",
                              "data": "14/12/2026"})
    fermo("B12. una categoria che non si capisce: FERMO", categoria, attesi=("categoria di US500",))
    os.remove(os.path.join(base, "PROVA_RAZOR_a_mano.json"))
    fermo("B13. manca il file a mano: FERMO", a_mano=False, attesi=("non trovo",))


# ------------------------------------------------------------------ C · lo swap
def _swap() -> None:
    print("\nC · I modi dello swap tradotti a mano (+ = pagato)")
    i = dict(INFO["EURUSD"])
    punti = cp.traduci_swap({**i, "swap_mode": 1, "swap_long": -9.5, "swap_short": 1.2})
    check("C1. in punti: −9,5 punti su EURUSD = 0,000095 pagati per unità; +1,2 = 0,000012 incassati",
          punti["modo"] == "punti" and punti["long"] == 9.5e-05 and punti["short"] == -1.2e-05)
    base = cp.traduci_swap({**i, "swap_mode": 2, "swap_long": -10.0, "swap_short": 5.0})
    check("C2. in valuta base, per lotto: −10 EUR per lotto = 0,0001 EUR pagati per unità di contratto",
          base["modo"] == "valuta" and base["valuta"] == "EUR" and base["long"] == 0.0001 and base["short"] == -5e-05)
    margine = cp.traduci_swap({**i, "swap_mode": 3, "currency_margin": "GBP", "swap_long": -2.0, "swap_short": -1.0})
    check("C3. in valuta del margine: la valuta è quella del margine",
          margine["valuta"] == "GBP" and margine["long"] == 2e-05 and margine["short"] == 1e-05)
    conto = cp.traduci_swap({**i, "swap_mode": 4, "swap_long": -7.0, "swap_short": 3.0})
    check("C4. in valuta del conto: «conto», −7 $ per lotto = 0,00007 $ per unità",
          conto["valuta"] == "conto" and conto["long"] == 7e-05 and conto["short"] == -3e-05)
    interesse = cp.traduci_swap({**INFO["US500"], "swap_long": -6.44, "swap_short": 1.44})
    lungo, corto = cp.swap_pct_notte(interesse, 6000.0)
    check("C5. interesse annuo: −6,44% = 0,0644 all'anno pagati; a notte 0,0644 ÷ 360 = 0,0179% del prezzo",
          interesse["modo"] == "interesse" and interesse["long"] == 0.0644
          and np.isclose(lungo, 6.44 / 360) and np.isclose(corto, -1.44 / 360))
    lungo, _ = cp.swap_pct_notte(punti, 1.1)
    check("C6. in punti, in % a notte: 0,000095 ÷ 1,10 = 0,0086%", np.isclose(lungo, 9.5e-05 / 1.1 * 100))

    def ferma(**k):
        try:
            cp.traduci_swap({**i, **k})
            return False
        except cp.Fermo:
            return True
    check("C7. modi non previsti (0 senza swap, 6 interesse sul prezzo d'apertura, 7 e 8 riapertura): FERMO",
          all(ferma(swap_mode=m) for m in (0, 6, 7, 8)))
    check("C8. giorno triplo domenica o sabato: FERMO; lunedì–venerdì passano",
          ferma(swap_rollover3days=0) and ferma(swap_rollover3days=6)
          and all(not ferma(swap_rollover3days=g) for g in range(1, 6)))
    check("C9. il valore grezzo di MT5 resta accanto (modo, long, short, triplo)",
          punti["mt5"] == {"swap_mode": 1, "swap_long": -9.5, "swap_short": 1.2, "swap_rollover3days": 3})


# ------------------------------------------------------------------ D · la commissione sul deal
def _commissione() -> None:
    print("\nD · La commissione sul deal vero (somma dei deal ÷ volume ÷ 2)")
    simboli = A_MANO["simboli"]["valore"]
    r = cp.controlla_commissione(simboli, A_MANO, MT5Finto())
    check("D1. EURUSD 1 lotto, −3,50 + −3,50: 3,50 $ per lotto per lato, torna; metalli e indici senza deal",
          r["forex"]["esito"] == "torna" and r["forex"]["per_lotto_lato"] == 3.5
          and r["metalli"] == {"esito": "nessun deal da controllare"}
          and r["indici"] == {"esito": "nessun deal da controllare"}, f"{r}")
    mezzo = [_deal(2, "XAUUSD", 0, 0.5, -1.75), _deal(2, "XAUUSD", 1, 0.5, -1.75)]
    r = cp.controlla_commissione(simboli, A_MANO, MT5Finto(deals=DEAL_EURUSD + mezzo))
    check("D2. XAUUSD 0,5 lotti, −1,75 per lato: in proporzione, 3,50 per lotto, torna",
          r["metalli"]["esito"] == "torna" and r["metalli"]["per_lotto_lato"] == 3.5)
    piccola = [_deal(3, "EURUSD", 0, 0.1, -0.4), _deal(3, "EURUSD", 1, 0.1, -0.4)]
    r = cp.controlla_commissione(simboli, A_MANO, MT5Finto(deals=piccola + DEAL_EURUSD))
    check("D3. si usa la posizione chiusa con il volume più grande (1 lotto, non quella da 0,1 che non tornerebbe)",
          r["forex"]["volume"] == 1.0 and r["forex"]["esito"] == "torna")
    sbagliata = [_deal(4, "EURUSD", 0, 2.0, -8.0), _deal(4, "EURUSD", 1, 2.0, -8.0)]
    try:
        cp.controlla_commissione(simboli, A_MANO, MT5Finto(deals=DEAL_EURUSD + sbagliata))
        msg = ""
    except cp.Fermo as e:
        msg = str(e)
    check("D4. 2 lotti con −8 per lato = 4,00 $ invece di 3,50: non torna, FERMO con i due numeri",
          "4,00 $" in msg and "3,50 $" in msg, msg)
    aperta = [_deal(5, "EURUSD", 0, 5.0, -100.0)]
    r = cp.controlla_commissione(simboli, A_MANO, MT5Finto(deals=DEAL_EURUSD + aperta))
    check("D5. una posizione ancora aperta non conta (si guarda solo chi è chiuso)",
          r["forex"]["volume"] == 1.0 and r["forex"]["esito"] == "torna")
    altro = [_deal(6, "BTCUSD", 0, 9.0, -50.0), _deal(6, "BTCUSD", 1, 9.0, -50.0)]
    r = cp.controlla_commissione(simboli, A_MANO, MT5Finto(deals=altro))
    check("D6. i deal su simboli fuori dal file a mano non contano: nessun deal da controllare",
          all(v == {"esito": "nessun deal da controllare"} for v in r.values()))


# ------------------------------------------------------------------ E · la mediana dello spread
def _spread() -> None:
    print("\nE · La mediana dello spread dei tick")
    r = cp.spread_mediano("USDJPY", 0.001, MT5Finto(), OGGI)
    check("E1. tick con spread 1, 2, 2, 3, 9 punti ogni giorno: mediana 2 (la media sarebbe 3,4)",
          r["passi"] == 2.0 and r["giorni"] == 20 and r["tick"] == 100, f"{r}")
    check("E2. i 20 giorni di mercato sono i feriali prima di oggi: dal 16/11 all'11/12 (oggi, lunedì 14/12, escluso)",
          r["dal"] == "16/11/2026" and r["al"] == "11/12/2026", f"{r}")
    r = cp.spread_mediano("EURUSD", 1e-05, MT5Finto(), OGGI)
    check("E3. EURUSD con spread quasi sempre 0: mediana 0 (è il valore misurato, non un costo mancante)",
          r["passi"] == 0.0)


# ------------------------------------------------------------------ F · crypto e profili_disponibili
def _crypto_e_file(base) -> None:
    print("\nF · I profili crypto identici al bit, profili_disponibili, il file vero")
    uguali = []
    for nome in profili.nomi_crypto():
        with contextlib.redirect_stdout(io.StringIO()):
            codice = cp.main([nome], cartella=base, stampa=lambda *_: None)
        with open(os.path.join(base, f"{nome}.json"), "rb") as a, \
                open(os.path.join(profili.CARTELLA_PROFILI, f"{nome}.json"), "rb") as b:
            # in git i file hanno fine riga LF; la copia di lavoro su Windows può averli CRLF (core.autocrlf)
            uguali.append(codice == 0 and a.read() == b.read().replace(b"\r\n", b"\n"))
    check("F1. «python compila_profilo.py BINANCE_PERP» (e gli altri tre) scrive il file identico al bit a quello "
          "in profili/ (la funzione di K1; fine riga come in git)", len(uguali) == 4 and all(uguali))
    _giro(base)                                    # PROVA_RAZOR_a_mano.json e PROVA_RAZOR.json nella cartella
    check("F2. profili_disponibili() non elenca mai i file *_a_mano.json: c'è PROVA_RAZOR, non PROVA_RAZOR_a_mano",
          "PROVA_RAZOR" in profili.profili_disponibili(base)
          and not any(n.upper().endswith("_A_MANO") for n in profili.profili_disponibili(base)),
          f"{profili.profili_disponibili(base)}")
    vuota = tempfile.mkdtemp(prefix="tsc_k2_")
    try:
        for n in ("X_a_mano.json", "X.json"):
            with open(os.path.join(vuota, n), "w") as f:
                f.write("{}")
        check("F3. in una cartella con X.json e X_a_mano.json: solo X",
              profili.profili_disponibili(vuota) == ["X"])
    finally:
        shutil.rmtree(vuota, ignore_errors=True)
    check("F4. in profili/ del repo: i quattro crypto e PEPPERSTONE_RAZOR, non PEPPERSTONE_RAZOR_a_mano",
          profili.profili_disponibili() == ["BINANCE_PERP", "BINANCE_SPOT", "BYBIT_PERP", "BYBIT_SPOT",
                                            "PEPPERSTONE_RAZOR"]
          and os.path.exists(os.path.join(profili.CARTELLA_PROFILI, "PEPPERSTONE_RAZOR_a_mano.json")))
    p = profili.leggi_profilo("PEPPERSTONE_RAZOR")
    corti = [r["corto"] for r in p["simboli"].values()]
    check("F5. il file vero PEPPERSTONE_RAZOR.json: controllato, 8 simboli, tenuta swap, nessun campo «non so»",
          corti == ["EURUSD", "GBPUSD", "USDJPY", "NZDUSD", "XAUUSD", "US500", "NAS100", "GER40"]
          and p["mercato"]["tenuta"]["valore"] == "swap" and not cp.campi_mancanti(p), f"{corti}")
    with open(os.path.join(profili.CARTELLA_PROFILI, "PEPPERSTONE_RAZOR_a_mano.json"), encoding="utf-8") as f:
        testo = f.read().lower()
    check("F6. il file a mano vero passa il controllo e non contiene login, password o numero di conto",
          not cp.campi_mancanti(json.loads(testo), cp.CAMPI_A_MANO)
          and not any(p in testo for p in ("login", "password", "\"conto\":")))


def main() -> int:
    base = tempfile.mkdtemp(prefix="tsc_k2_")
    try:
        _giro_completo(base)
        _fermi(base)
        _swap()
        _commissione()
        _spread()
        _crypto_e_file(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print("\n" + "=" * 70)
    ok, tot = sum(ESITI), len(ESITI)
    print(f"RISULTATO: {ok}/{tot} test superati")
    print("=" * 70)
    return 0 if ok == tot else 1


if __name__ == "__main__":
    sys.exit(main())
