"""
Suite di collaudo dei dati MT5 nella cella 1 (docs/95 §2, §3, §5, lavoro K3).

Si lancia da terminale, dalla cartella del progetto:

    python test_dati_mt5.py

Niente rete e niente MetaTrader 5 vero: un MT5 finto (un modulo con le stesse funzioni di lettura e barre scritte a mano,
in ora del server = New York + 7 ore) e cartelle temporanee. Stampa una riga per collaudo e alla fine «RISULTATO: n/n
test superati».

Cosa si collauda: l'ora del server → UTC nelle settimane dei cambi d'ora (marzo e novembre); la sovrascrittura del CSV
e le barre cambiate dal broker; la storia più corta di «inizio» (e quella che MT5 sta ancora scaricando); i nomi vicini e
i nomi fuori dal profilo; senza MetaTrader5 (o con MT5 chiuso, o su un altro server) l'ultimo CSV con l'avviso; la
cella 1 dei CFD che arriva alla classifica (dal 15/12, K4: via la guardia di K3); H4 e D1 fermi sui CFD; i 10 filtri di
flusso esclusi con il motivo del profilo e le colonne di flusso vuote per il ML; giornata e ATR del profilo (la fine dei
pezzi all'ultima 17:00 di New York chiusa, anche nella settimana del cambio d'ora; l'ATR del lunedì dalle 5 giornate
prima; sul crypto confini e ATR come prima); scarica_dati.py con le funzioni spostate; solo funzioni MT5 di lettura.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import io
import os
import shutil
import sys
import tempfile
import time
import types
import warnings

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")      # (K4) la cella 1 arriva ai grafici della classifica: niente finestre

# l'MT5 finto, prima di ogni modulo che importa MetaTrader5 (engine/mt5_interaction.py lo lega quando si carica)
_MODULO = types.ModuleType("MetaTrader5")
sys.modules["MetaTrader5"] = _MODULO

from engine import dati_mt5, profili  # noqa: E402
from engine import vetrina_fabbrica as vf  # noqa: E402
from engine.fabbrica import blocchi as blocchi_mod  # noqa: E402
from engine.fabbrica import config as cfg_mod  # noqa: E402
from engine.fabbrica.dati import imposta_mercato_crypto, indicatori_fabbrica  # noqa: E402

warnings.simplefilter("ignore")
NY = "America/New_York"
PROFILO = "PEPPERSTONE_RAZOR"
ESITI: list[bool] = []
# le funzioni MT5 ammesse (docs/95 §2): tutte di lettura. Il finto registra ogni chiamata.
LETTURA = {"initialize", "account_info", "symbols_get", "symbol_info", "symbol_select", "copy_rates_range",
           "last_error", "shutdown"}
TIMEFRAME = {"M1": 1, "M5": 5, "M15": 15, "M30": 30, "H1": 16385, "H4": 16388, "D1": 16408}


def check(nome: str, ok: bool, dettaglio: str = "") -> None:
    ESITI.append(bool(ok))
    print(f"[{'OK ' if ok else 'NO '}] {nome}" + (f"  ({dettaglio})" if dettaglio and not ok else ""))


def errore(funzione, tipo=Exception, testo: str | None = None) -> bool:
    try:
        funzione()
    except tipo as e:
        return testo is None or testo in str(e)
    return False


def _zitto(funzione, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()):
        return funzione(*a, **k)


def _uscita(funzione, *a, **k) -> tuple:
    """(risultato o eccezione, testo stampato)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            r = funzione(*a, **k)
        except Exception as e:                       # noqa: BLE001
            r = e
    return r, buf.getvalue()


# ------------------------------------------------------------------ le barre scritte a mano
def barre_forex(da: str, a: str, seme: int = 1, prezzo: float = 1.10) -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    """
    Barre M15 di un forex finto, aperto da domenica 17:00 a venerdì 17:00 di New York, con l'ora del server = New York
    + 7 ore (indice naive, come MT5). Ritorna (barre in ora del server, gli stessi istanti in UTC: la risposta giusta).
    """
    utc = pd.date_range(pd.Timestamp(da, tz="UTC"), pd.Timestamp(a, tz="UTC"), freq="15min", inclusive="left")
    ny = utc.tz_convert(NY)
    ora, giorno = ny.hour + ny.minute / 60.0, ny.dayofweek
    aperto = ((giorno == 6) & (ora >= 17)) | (giorno <= 3) | ((giorno == 4) & (ora < 17))
    ny = ny[aperto]
    rng = np.random.default_rng(seme)
    chiusura = prezzo + np.cumsum(rng.normal(0.0, 0.0004, len(ny)))
    apertura = np.r_[prezzo, chiusura[:-1]]
    alto = np.maximum(apertura, chiusura) + rng.uniform(0, 0.0003, len(ny))
    basso = np.minimum(apertura, chiusura) - rng.uniform(0, 0.0003, len(ny))
    server = pd.DatetimeIndex(ny.tz_localize(None) + pd.Timedelta(hours=7), name="Date")
    df = pd.DataFrame({"open": np.round(apertura, 5), "high": np.round(alto, 5), "low": np.round(basso, 5),
                       "close": np.round(chiusura, 5), "tick_volume": rng.integers(50, 500, len(ny)),
                       "spread": rng.integers(0, 12, len(ny)), "real_volume": np.zeros(len(ny), dtype=int)},
                      index=server)
    return df, pd.DatetimeIndex(ny.tz_convert("UTC"))


class _Info:
    def __init__(self, nome, visibile=True):
        self.name, self.description, self.path, self.visible = nome, f"{nome} finto", f"Forex\\{nome}", visibile


class MT5Finto:
    """Le funzioni di lettura di MetaTrader5 con barre scritte a mano; `barre` = {nome: DataFrame in ora del server}."""

    def __init__(self, barre: dict, server: str = "PepperstoneUK-Demo", altri=("EURGBP", "AUDUSD"),
                 crescente: dict | None = None):
        self.barre, self.server, self.altri = barre, server, list(altri)
        self.crescente = dict(crescente or {})       # nome -> quante richieste prima di dare tutta la storia
        self.chiamate: list[str] = []
        self.richieste: dict = {}

    def _log(self, nome):
        self.chiamate.append(nome)

    def initialize(self, *a, **k):
        self._log("initialize")
        return True

    def shutdown(self):
        self._log("shutdown")

    def last_error(self):
        self._log("last_error")
        return (1, "Success")

    def account_info(self):
        self._log("account_info")
        return types.SimpleNamespace(server=self.server, currency="USD", company="Finta")

    def symbols_get(self, group=None):
        self._log("symbols_get")
        return [_Info(n) for n in [*self.barre, *self.altri]]

    def symbol_info(self, nome):
        self._log("symbol_info")
        return _Info(nome, visibile=False) if nome in self.barre or nome in self.altri else None

    def symbol_select(self, nome, attivo=True):
        self._log("symbol_select")
        return nome in self.barre or nome in self.altri

    def copy_rates_range(self, nome, tf, da, a):
        self._log("copy_rates_range")
        df = self.barre.get(nome)
        if df is None:
            return None
        df = df[(df.index >= pd.Timestamp(da)) & (df.index < pd.Timestamp(a))]
        self.richieste[nome] = self.richieste.get(nome, 0) + 1
        if self.richieste[nome] <= self.crescente.get(nome, 0):       # MT5 sta ancora scaricando la storia
            df = df.iloc[len(df) // 2:]
        r = np.zeros(len(df), dtype=[("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"), ("close", "f8"),
                                     ("tick_volume", "i8"), ("spread", "i4"), ("real_volume", "i8")])
        r["time"] = pd.DatetimeIndex(df.index).as_unit("s").asi8
        for c in ("open", "high", "low", "close", "tick_volume", "spread", "real_volume"):
            r[c] = df[c].to_numpy()
        return r


def usa(finto: MT5Finto | None, aperto: bool = True) -> None:
    """Mette il finto al posto di MetaTrader5 (None = il pacchetto non c'è, come su Colab)."""
    if finto is None:
        sys.modules["MetaTrader5"] = None             # import MetaTrader5 → ImportError
    else:
        sys.modules["MetaTrader5"] = _MODULO
        for nome in LETTURA:
            setattr(_MODULO, nome, getattr(finto, nome))
        for tf, v in TIMEFRAME.items():
            setattr(_MODULO, f"TIMEFRAME_{tf}", v)
    dati_mt5.mt5_aperto = lambda: aperto


def leggi(percorso) -> pd.DataFrame:
    return dati_mt5.leggi_csv_mt5(percorso)


# ------------------------------------------------------------------ i collaudi
def _utc_cambi_ora(radice: str) -> None:
    print("\nOra del server → UTC nelle settimane dei cambi d'ora; il CSV")
    profilo = profili.leggi_profilo(PROFILO)
    marzo, utc_m = barre_forex("2024-03-01", "2024-03-20")
    novembre, utc_n = barre_forex("2024-10-25", "2024-11-12", seme=2)
    usa(MT5Finto({"EURUSD": pd.concat([marzo, novembre])}))
    d = os.path.join(radice, "cambi")
    esito = dati_mt5.aggiorna_mt5(f"{PROFILO}_EURUSD", "M15", d, "2024-03-01", profilo)
    df = leggi(os.path.join(d, f"{PROFILO}_EURUSD_M15.csv"))
    attesi = utc_m.append(utc_n)
    check("U1. ogni barra del CSV è l'istante giusto in UTC (server − 7 ore, ora di New York), anche nelle settimane "
          "del cambio d'ora di marzo e di novembre", df.index.equals(attesi), f"{len(df)} contro {len(attesi)}")
    t = lambda x: pd.Timestamp(x, tz="UTC")       # noqa: E731
    check("U2. marzo 2024: l'ultima barra di venerdì 8 è le 21:45 UTC (16:45 New York, ora solare), la prima di domenica"
          " 10 le 21:00 UTC (17:00 New York, ora legale)",
          t("2024-03-08 21:45") in df.index and t("2024-03-08 22:00") not in df.index
          and t("2024-03-10 21:00") in df.index and t("2024-03-10 20:45") not in df.index)
    check("U3. novembre 2024: l'ultima barra di venerdì 1 è le 20:45 UTC (ora legale), la prima di domenica 3 le 22:00 "
          "UTC (ora solare)", t("2024-11-01 20:45") in df.index and t("2024-11-01 21:00") not in df.index
          and t("2024-11-03 22:00") in df.index and t("2024-11-03 21:45") not in df.index)
    grezzo = pd.read_csv(os.path.join(d, f"{PROFILO}_EURUSD_M15.csv"), nrows=2)
    check("U4. il CSV ha Date (UTC, senza fuso scritto), Open, High, Low, Close, Volume, spread; prezzi, volume dei tick "
          "e spread quelli di MT5", list(grezzo.columns) == ["Date", "Open", "High", "Low", "Close", "Volume", "spread"]
          and grezzo["Date"].iloc[0] == "2024-03-01 00:00:00"
          and np.allclose(df["Close"].to_numpy(), pd.concat([marzo, novembre])["close"].to_numpy())
          and (df["spread"].to_numpy() == pd.concat([marzo, novembre])["spread"].to_numpy()).all())
    check("U5. il ritorno di aggiorna_mt5: prima e ultima barra in UTC, la fine = chiusura dell'ultima barra, le barre, "
          "nessun file di prima (barre cambiate None)", esito["prima_barra"] == attesi[0]
          and esito["ultima_barra"] == attesi[-1] and esito["fine"] == attesi[-1] + pd.Timedelta(minutes=15)
          and esito["barre"] == len(attesi) and esito["barre_cambiate"] is None and esito["aggiornati"])
    from engine.exchange import leggi_csv
    cinque = leggi_csv(os.path.join(d, f"{PROFILO}_EURUSD_M15.csv"))
    spread = dati_mt5.leggi_spread(os.path.join(d, f"{PROFILO}_EURUSD_M15.csv"))
    check("U6. exchange.leggi_csv resta com'è (le cinque colonne di sempre); leggi_spread dà la colonna spread in punti, "
          "con lo stesso indice", list(cinque.columns) == ["Open", "High", "Low", "Close", "Volume"]
          and spread.index.equals(cinque.index) and spread.name == "spread"
          and (spread.to_numpy() == df["spread"].to_numpy()).all())


def _sovrascrittura(radice: str) -> None:
    print("\nSovrascrittura e barre cambiate dal broker")
    profilo = profili.leggi_profilo(PROFILO)
    barre, _ = barre_forex("2024-05-01", "2024-05-20", seme=3)
    d = os.path.join(radice, "sovrascrivi")
    usa(MT5Finto({"EURUSD": barre}))
    primo = dati_mt5.aggiorna_mt5(f"{PROFILO}_EURUSD", "M15", d, "2024-05-01", profilo)
    seconda = barre.copy()
    seconda.iloc[10, seconda.columns.get_loc("close")] += 0.001          # tre barre del passato corrette dal broker
    seconda.iloc[20, seconda.columns.get_loc("high")] += 0.002
    seconda.iloc[30, seconda.columns.get_loc("spread")] += 5
    seconda = seconda.drop(seconda.index[40])                            # una barra sparita
    nuove, _ = barre_forex("2024-05-20", "2024-05-22", seme=4, prezzo=float(seconda["close"].iloc[-1]))
    usa(MT5Finto({"EURUSD": pd.concat([seconda, nuove])}))
    secondo = dati_mt5.aggiorna_mt5(f"{PROFILO}_EURUSD", "M15", d, "2024-05-01", profilo)
    df = leggi(os.path.join(d, f"{PROFILO}_EURUSD_M15.csv"))
    check("S1. al primo download nessun confronto; al secondo 4 barre del passato cambiate (3 valori diversi, una "
          "sparita); le barre nuove non contano", primo["barre_cambiate"] is None and secondo["barre_cambiate"] == 4,
          f"{secondo['barre_cambiate']}")
    check("S2. il file è sovrascritto con i valori di oggi del broker (anche quelli cambiati) e arriva più avanti",
          len(df) == len(seconda) + len(nuove) and float(df["Close"].iloc[10]) == round(float(seconda["close"].iloc[10]), 5)
          and df.index[-1] > primo["ultima_barra"])
    check("S3. nessun file .tmp lasciato nella cartella", not [n for n in os.listdir(d) if n.endswith(".tmp")])
    rumore = pd.concat([seconda, nuove]).copy()
    for c in ("open", "high", "low", "close"):                        # come MT5: 1,1221700000000001 invece di 1,12217
        rumore[c] = rumore[c].to_numpy() * (1.0 + 2.0 ** -52)
    usa(MT5Finto({"EURUSD": rumore}))
    terzo = dati_mt5.aggiorna_mt5(f"{PROFILO}_EURUSD", "M15", d, "2024-05-01", profilo)
    check("S5. i prezzi di MT5 con il rumore dei numeri binari non contano come barre cambiate (arrotondati alle cifre "
          "del simbolo, 5 su EURUSD)", terzo["barre_cambiate"] == 0, f"{terzo['barre_cambiate']}")
    adesso = pd.Timestamp.now(tz="UTC").floor("15min")
    # barre fino a 2 ore nel futuro: quella in corso (e le «future») non devono entrare
    vive, _ = barre_forex(str((adesso - pd.Timedelta(days=4)).date()), str(adesso + pd.Timedelta(hours=2)), seme=5)
    usa(MT5Finto({"EURUSD": vive}))
    d2 = os.path.join(radice, "in_corso")
    da = str((adesso - pd.Timedelta(days=4)).date())
    esito = _zitto(dati_mt5.aggiorna_mt5, f"{PROFILO}_EURUSD", "M15", d2, da, profilo)
    check("S4. la barra in corso non entra: l'ultima barra del CSV è chiusa", esito["fine"] <= pd.Timestamp.now(tz="UTC"))


def _storia(radice: str) -> None:
    print("\nLa storia che il broker ha")
    profilo = profili.leggi_profilo(PROFILO)
    attesa, dati_mt5.ATTESA_STORIA = dati_mt5.ATTESA_STORIA, 0.0
    try:
        barre, utc = barre_forex("2024-06-03", "2024-06-20", seme=6)
        usa(MT5Finto({"EURUSD": barre}))
        d = os.path.join(radice, "corta")
        esito = dati_mt5.aggiorna_mt5(f"{PROFILO}_EURUSD", "M15", d, "2020-01-02", profilo)
        check("T1. il broker ha meno storia di «inizio»: storia_corta, la prima barra è quella del broker, avviso nei "
              "controlli", esito["storia_corta"] and esito["prima_barra"] == utc[0]
              and "Barre max nel grafico" in (esito["controlli"]["primo_avviso"] or ""))
        finto = MT5Finto({"EURUSD": barre}, crescente={"EURUSD": 1})
        usa(finto)
        esito = dati_mt5.aggiorna_mt5(f"{PROFILO}_EURUSD", "M15", os.path.join(radice, "cresce"), "2024-06-03", profilo)
        check("T2. MT5 sta ancora scaricando la storia (la prima richiesta dà metà barre): si richiede finché la prima "
              "barra arriva, poi la storia intera", esito["prima_barra"] == utc[0] and not esito["storia_corta"]
              and finto.richieste["EURUSD"] >= 2, f"{finto.richieste}")
        usa(MT5Finto({"EURUSD": barre, "GBPUSD": barre_forex("2024-01-02", "2024-06-20", seme=7)[0]}))
        dati, testo = _uscita(vf._dati_mt5, os.path.join(radice, "cella"), [f"{PROFILO}_EURUSD", f"{PROFILO}_GBPUSD"],
                              "M15", "2024-01-02", profilo, vf._RigaCheCambia())
        check("T3. la cella lo dice per il simbolo che parte dopo: «EURUSD: il broker ha le barre M15 dal 03/06/2024 …» "
              "con il suggerimento di MT5; GBPUSD no",
              "EURUSD: il broker ha le barre M15 dal 03/06/2024 00:00 UTC" in testo and "GBPUSD: il broker" not in testo
              and "Barre max nel grafico" in testo and isinstance(dati, dict), testo[:400])
        check("T4. nella cella i controlli dei dati in una sezione chiusa, una riga per simbolo; la riga «Dati aggiornati "
              "al … UTC, 2 simboli.»", "Controlli dei dati (M15, 2 simboli" in testo
              and "Dati aggiornati al " in testo and "UTC, 2 simboli." in testo, testo[-600:])
    finally:
        dati_mt5.ATTESA_STORIA = attesa


def _nomi(radice: str) -> None:
    print("\nI nomi dei simboli")
    nomi = ["EURUSD", "EURGBP", "GBPUSD", "USDJPY", "XAUUSD", "US500"]
    check("N1. nomi_vicini: «EURUSDX» → EURUSD per primo; «XAUSD» → XAUUSD; un nome che non somiglia a niente → nessuno",
          dati_mt5.nomi_vicini("EURUSDX", nomi)[0] == "EURUSD" and dati_mt5.nomi_vicini("xausd", nomi)[0] == "XAUUSD"
          and dati_mt5.nomi_vicini("QQQQQQQQ", nomi) == [])
    barre, _ = barre_forex("2024-01-02", "2024-01-10")
    usa(MT5Finto({"EURUSD": barre}, altri=("EURGBP", "AUDUSD", "EURUSD.a")))
    d = os.path.join(radice, "nomi")
    check("N2. con MT5 aperto, un nome che il broker non ha: la cella si ferma con i nomi vicini del broker",
          errore(lambda: _zitto(vf.classifica, d, PROFILO, "EURUSDX", "M15"), ValueError,
                 "EURUSDX non c'è nel broker: forse EURUSD"))
    check("N3. un nome che il broker ha ma non è nel profilo: il comando dello script dei costi",
          errore(lambda: _zitto(vf.classifica, d, PROFILO, "EURUSD, EURGBP", "M15"), ValueError,
                 "EURGBP non è nel profilo PEPPERSTONE_RAZOR: va aggiunto con lo script dei costi")
          and errore(lambda: _zitto(vf.classifica, d, PROFILO, "EURGBP", "M15"), ValueError,
                     "python compila_profilo.py PEPPERSTONE_RAZOR"))
    usa(None)
    check("N4. senza MT5: i nomi vicini del profilo", errore(lambda: _zitto(vf.classifica, d, PROFILO, "EURUSDX", "M15"),
                                                       ValueError, "non c'è nel profilo PEPPERSTONE_RAZOR: forse EURUSD"))
    check("N5. il campo simboli vuoto = la lista di base del profilo (EURUSD, GBPUSD, USDJPY, NZDUSD, XAUUSD)",
          vf._simboli_mt5(profili.leggi_profilo(PROFILO), "") == [f"{PROFILO}_{s}" for s in
                                                                  ("EURUSD", "GBPUSD", "USDJPY", "NZDUSD", "XAUUSD")])


def _senza_mt5(radice: str) -> None:
    print("\nMT5 chiuso, Colab, un altro server: l'ultimo CSV")
    profilo = profili.leggi_profilo(PROFILO)
    barre, utc = barre_forex("2024-01-02", "2024-01-20", seme=8)
    d = os.path.join(radice, "senza")
    usa(MT5Finto({"EURUSD": barre}))
    _zitto(dati_mt5.aggiorna_mt5, f"{PROFILO}_EURUSD", "M15", d, "2024-01-02", profilo)
    for caso, finto, aperto in (("senza il pacchetto MetaTrader5 (Colab)", None, True),
                                ("MT5 chiuso sul PC", MT5Finto({"EURUSD": barre}), False),
                                ("MT5 collegato a un altro server", MT5Finto({"EURUSD": barre}, server="Altro-Demo"), True)):
        usa(finto, aperto)
        dati, testo = _uscita(vf._dati_mt5, d, [f"{PROFILO}_EURUSD"], "M15", "2024-01-02", profilo,
                              vf._RigaCheCambia())
        fine = utc[-1] + pd.Timedelta(minutes=15)
        check(f"C. {caso}: si usa l'ultimo CSV, con la riga «MT5 non raggiungibile: uso i dati fino al …» e il motivo",
              isinstance(dati, dict) and not dati[f"{PROFILO}_EURUSD"]["aggiornati"]
              and f"MT5 non raggiungibile: uso i dati fino al {fine:%d/%m/%Y %H:%M} UTC." in testo and "Motivo:" in testo
              and "MT5 non ha risposto" in testo, testo[:300])
    usa(None)
    r, _ = _uscita(vf._dati_mt5, os.path.join(radice, "vuota"), [f"{PROFILO}_EURUSD"], "M15", "2024-01-02", profilo,
                   vf._RigaCheCambia())
    check("C4. senza MT5 e senza il CSV: la cella si ferma e dice perché",
          isinstance(r, ValueError) and "La cella si ferma" in str(r) and "MT5 non raggiungibile" in str(r), repr(r))
    finto = MT5Finto({"EURUSD": barre}, server="Altro-Demo")
    usa(finto)
    _uscita(vf._dati_mt5, d, [f"{PROFILO}_EURUSD"], "M15", "2024-01-02", profilo, vf._RigaCheCambia())
    check("C5. con un altro server non si scarica niente (nessuna copy_rates_range): i dati di un altro broker non "
          "entrano nel file del profilo", "copy_rates_range" not in finto.chiamate)


def _cambio(radice: str) -> None:
    print("\nI simboli per il cambio in dollari")
    profilo = profili.leggi_profilo(PROFILO)
    ger, _ = barre_forex("2024-01-02", "2024-01-12", seme=9, prezzo=17000.0)
    eur, _ = barre_forex("2024-01-02", "2024-01-12", seme=10)
    usa(MT5Finto({"GER40": ger, "EURUSD": eur}))
    d = os.path.join(radice, "cambio")
    dati, _ = _uscita(vf._dati_mt5, d, [f"{PROFILO}_GER40"], "M15", "2024-01-02", profilo, vf._RigaCheCambia())
    check("X1. con GER40 (prezzo in euro) la cella scarica anche EURUSD per il cambio, che non entra nella lista",
          isinstance(dati, dict) and list(dati) == [f"{PROFILO}_GER40"]
          and os.path.exists(os.path.join(d, f"{PROFILO}_EURUSD_M15.csv")), repr(dati)[:200])
    check("X2. profili.simboli_cambio: GER40 → EURUSD; USDJPY è il cambio di sé stesso; la lista di base non ne vuole",
          profili.simboli_cambio(profilo, [f"{PROFILO}_GER40"]) == [f"{PROFILO}_EURUSD"]
          and profili.simboli_cambio(profilo, [f"{PROFILO}_GER40", f"{PROFILO}_EURUSD"]) == []
          and profili.simboli_cambio(profilo, vf._simboli_mt5(profilo, "")) == [])


def _guardia_e_cella(radice: str) -> None:
    print("\nLa cella 1 sul profilo MT5: dati, controlli, tabella dei pezzi e (15/12, K4) la classifica come le crypto")
    barre, _ = barre_forex("2024-01-01", "2024-03-01", seme=11)
    gbp, _ = barre_forex("2024-01-15", "2024-03-01", seme=12, prezzo=1.27)
    usa(MT5Finto({"EURUSD": barre, "GBPUSD": gbp}))
    d = os.path.join(radice, "cella1")
    r, testo = _uscita(vf.classifica, d, PROFILO, "EURUSD, GBPUSD", "M15", orizzonte=16, processi=1,
                       inizio="2024-01-02")
    # (15/12, K4) via la guardia di K3 (FERMO_K4) e i suoi collaudi G1–G5: la cella va avanti fino alla classifica
    check("G1. (K4) la cella va fino alla classifica, come le crypto: lo Studio, la tabella dei pezzi in UTC (ricerca "
          "dal 02/01/2024 22:00, le 17:00 di New York) e la classifica",
          not isinstance(r, Exception) and "I tre pezzi (UTC)" in testo and "02/01/2024 22:00" in testo
          and "Classifica a 16 barre" in testo and len(r.classifica) > 0, repr(r)[:300])
    check("G2. i blocchi tolti, con i 10 filtri di flusso e il motivo «il broker MT5 non dà il volume comprato a "
          "mercato»", "il broker MT5 non dà il volume comprato a mercato" in testo and "FLUSSO_SBIL_BASSO" in testo)
    check("G3. nessuna guardia di K3 rimasta nel codice", not hasattr(vf, "FERMO_K4"))
    check("G4. (K5) «Dati aggiornati al …» una volta sola, con «simboli»",
          testo.count("Dati aggiornati al ") == 1 and "UTC, 2 simboli." in testo and "monete." not in testo,
          f"{testo.count('Dati aggiornati al ')}")
    check("G5. (K5) campo «inizio» vuoto o non data: la cella si ferma subito e dice come scriverlo",
          all(errore(lambda: _zitto(vf.classifica, d, PROFILO, "EURUSD", "M15", inizio=x), ValueError,
                     "scrivi una data anno-mese-giorno, per esempio 2020-01-02") for x in ("", "  ", "domani")))
    for tf in ("H4", "D1"):
        check(f"G6. {tf} sui CFD: la cella si ferma subito con il motivo (barre dalle 17:00 di New York)",
              errore(lambda: _zitto(vf.classifica, d, PROFILO, "EURUSD", tf), ValueError, "da M1 a H1"))
    finto = MT5Finto({"EURUSD": barre, "GBPUSD": gbp})
    usa(finto)
    _uscita(vf.classifica, d, PROFILO, "EURUSD, GBPUSD", "M15", orizzonte=16, processi=1, inizio="2024-01-02")
    check("G7. solo funzioni MT5 di lettura: nessun ordine", set(finto.chiamate) <= LETTURA
          and "copy_rates_range" in finto.chiamate, f"{set(finto.chiamate) - LETTURA}")
    imposta_mercato_crypto()


def _avvio(radice: str) -> None:
    print("\nL'Avvio: i simboli del broker")
    barre, _ = barre_forex("2024-01-02", "2024-01-10")
    usa(MT5Finto({"EURUSD": barre}))
    d = os.path.join(radice, "avvio")
    os.makedirs(d)
    from engine.fabbrica import registro
    _, testo = _uscita(vf.avvio, d, "collaudo")
    con = "Simboli del broker (server PepperstoneUK-Demo, 3)" in testo
    usa(MT5Finto({"EURUSD": barre}), aperto=False)
    _, senza = _uscita(vf.avvio, d, "collaudo")
    usa(None)
    _, colab = _uscita(vf.avvio, d, "collaudo")
    registro.imposta_macchina(None)
    check("A1. con MT5 aperto la sezione chiusa «Simboli del broker (server …, n)»; con MT5 chiuso o su Colab niente",
          con and "Simboli del broker" not in senza and "Simboli del broker" not in colab, testo[:300])
    usa(MT5Finto({"EURUSD": barre}))
    _zitto(dati_mt5.aggiorna_mt5, f"{PROFILO}_EURUSD", "M15", d, "2024-01-02", profili.leggi_profilo(PROFILO))
    usa(None)
    a = _zitto(vf.avvio, d, "collaudo")
    registro.imposta_macchina(None)
    check("A2. i dati trovati comprendono i CSV dei CFD", f"{PROFILO}_EURUSD" in set(a["dati"]["symbol"]))


def _volume() -> None:
    print("\nIl volume (docs/95 §5)")
    esclusi = cfg_mod.blocchi_esclusi("M15", [f"{PROFILO}_EURUSD"])
    flusso = {e["blocco"]: e["motivo"] for e in esclusi if e["blocco"] in blocchi_mod.FILTRI_FLUSSO}
    check("V1. sul profilo MT5 escono i 10 filtri di flusso, con il motivo «il broker MT5 non dà il volume comprato a "
          "mercato»", len(flusso) == 10 and set(flusso.values()) == {"il broker MT5 non dà il volume comprato a mercato"})
    bybit = {e["motivo"] for e in cfg_mod.blocchi_esclusi("M15", ["BYBIT_PERP_BTCUSDT"])
             if e["blocco"] in blocchi_mod.FILTRI_FLUSSO}
    binance = [e for e in cfg_mod.blocchi_esclusi("M15", ["BINANCE_PERP_BTCUSDT"])
               if e["blocco"] in blocchi_mod.FILTRI_FLUSSO]
    check("V2. su Bybit il motivo di prima (blocchi.MOTIVO_SENZA_FLUSSO), su Binance nessun filtro di flusso tolto",
          bybit == {blocchi_mod.MOTIVO_SENZA_FLUSSO} and binance == [])
    barre, _ = barre_forex("2024-01-02", "2024-02-20", seme=13)
    df = barre.rename(columns={"open": "Open", "high": "High", "low": "Low", "close": "Close", "tick_volume": "Volume"})
    df.index = pd.DatetimeIndex(df.index - pd.Timedelta(hours=7)).tz_localize(NY).tz_convert("UTC")
    df = df[["Open", "High", "Low", "Close", "Volume"]].astype(float)
    profili.imposta_mercato(profili.leggi_profilo(PROFILO))
    ind = indicatori_fabbrica(df)
    imposta_mercato_crypto()
    from engine.indicatori import FINESTRE_ML
    flussi = [f"{c}_{w}" for w in FINESTRE_ML for c in ("sbil", "accordo", "assorb", "pct")]
    check("V3. il ML: le 16 colonne di flusso ci sono e sono vuote (NaN), come su Bybit",
          len(flussi) == 16 and all(c in ind.columns for c in flussi) and ind[flussi].isna().all().all())


def _giornata_e_atr() -> None:
    print("\nLa giornata del profilo: fine dei pezzi e ATR (docs/95 §3)")
    from engine.livelli import GIORNATA_FX, GIORNATA_UTC, imposta_giornata
    cs = cfg_mod.confini_standard
    fine = lambda c: pd.Timestamp(c["inizio"], tz="UTC") + pd.Timedelta(hours=c["ricerca_ore"] + c["selezione_ore"]  # noqa: E731
                                                                         + c["cassaforte_ore"])
    casi = (("2024-03-08 21:45", "2024-03-08 22:00", "venerdì prima del cambio d'ora: le 17:00 di New York = 22:00 UTC"),
            ("2024-03-11 14:00", "2024-03-10 21:00", "lunedì dopo il cambio d'ora di marzo: domenica 17:00 = 21:00 UTC"),
            ("2024-03-12 20:45", "2024-03-12 21:00", "martedì della settimana del cambio d'ora, ultima barra 16:45 NY"),
            ("2024-11-04 15:00", "2024-11-03 22:00", "lunedì dopo il cambio d'ora di novembre: domenica 17:00 = 22:00"),
            ("2024-07-10 20:30", "2024-07-09 21:00", "un mercoledì d'estate alle 16:30 NY: la giornata è ancora aperta"))
    giusti = []
    for ultima, attesa, _ in casi:
        c = cs("M15", ultima, "2020-01-01 22:00", "2020-01-02", GIORNATA_FX)
        giusti.append(fine(c) == pd.Timestamp(attesa, tz="UTC") and c["inizio"] == "2020-01-02 22:00")
    check("D1. forex: la fine dei pezzi è l'ultima 17:00 di New York chiusa, anche nelle settimane dei cambi d'ora; la "
          "ricerca parte il 02/01/2020 alle 22:00 UTC", all(giusti), str(giusti))
    vecchi = []
    for tf, ultima in (("M15", "2026-12-13 21:45"), ("H1", "2026-12-13 21:00"), ("D1", "2026-12-12 00:00"),
                       ("M15", "2026-12-14 00:00"), ("H4", "2026-12-13 20:00")):
        c = cs(tf, ultima, "2020-01-06 08:15", "2020-01-02")
        passo = pd.Timedelta(minutes=blocchi_mod.MINUTI_TIMEFRAME[tf])
        vecchi.append(fine(c) == (pd.Timestamp(ultima, tz="UTC") + passo).floor("D")
                      and c["inizio"] == "2020-01-07 00:00"
                      and cs(tf, ultima, "2020-01-06 08:15", "2020-01-02", GIORNATA_UTC) == c)
    check("D2. crypto: la fine è l'ultima mezzanotte UTC chiusa e l'inizio la prima mezzanotte con i dati, come prima "
          "(senza giornata = giornata UTC)", all(vecchi), str(vecchi))
    check("D3. inizio_dati sul forex: «2020-01-02» → 2020-01-02 22:00; d'estate «2021-06-01» → 2021-06-01 21:00; i dati "
          "dopo vincono (la prima 17:00 di New York con i dati)",
          cfg_mod.inizio_dati(None, "2020-01-02", GIORNATA_FX) == "2020-01-02 22:00"
          and cfg_mod.inizio_dati(None, "2021-06-01", GIORNATA_FX) == "2021-06-01 21:00"
          and cfg_mod.inizio_dati(pd.Timestamp("2021-06-03 23:15", tz="UTC"), "2021-06-01", GIORNATA_FX)
          == "2021-06-04 21:00")

    # l'ATR del lunedì: la media delle ultime 5 giornate FX chiuse, cioè da lunedì a venerdì della settimana prima
    from engine.indicatori import atr_giornaliero_chiuso
    from engine.livelli import quarantena_cached
    barre, _ = barre_forex("2024-02-26", "2024-03-16", seme=14)        # tre settimane, con il cambio d'ora del 10/03
    df = barre.rename(columns={"open": "Open", "high": "High", "low": "Low", "close": "Close", "tick_volume": "Volume"})
    df.index = pd.DatetimeIndex(df.index - pd.Timedelta(hours=7)).tz_localize(NY).tz_convert("UTC")
    df = df[["Open", "High", "Low", "Close", "Volume"]].astype(float)
    profili.imposta_mercato(profili.leggi_profilo(PROFILO))
    atr = atr_giornaliero_chiuso(df)
    q = quarantena_cached(df)["totale"].reindex(df.index).fillna(False).to_numpy(dtype=bool)
    utili = df[~q]
    data_fx = (pd.DatetimeIndex(utili.index).tz_convert(NY).tz_localize(None) + pd.Timedelta(hours=7)).date
    g = utili.groupby(data_fx).agg(High=("High", "max"), Low=("Low", "min"), Close=("Close", "last"))
    prima = g["Close"].shift(1)
    tr = (np.maximum(g["High"], prima) - np.minimum(g["Low"], prima)).where(prima.notna(), g["High"] - g["Low"])
    lunedi = [pd.Timestamp("2024-03-10 21:00", tz="UTC"), pd.Timestamp("2024-03-04 00:30", tz="UTC")]
    giusti = []
    for t in lunedi:
        giorno = (t.tz_convert(NY).tz_localize(None) + pd.Timedelta(hours=7)).date()
        precedenti = [d for d in tr.index if d < giorno][-5:]
        giusti.append(len(precedenti) == 5 and abs(float(atr.loc[t]) - float(tr.loc[precedenti].mean())) < 1e-12
                      and [pd.Timestamp(d).dayofweek for d in precedenti] == [0, 1, 2, 3, 4])
    check("D4. forex: l'ATR del lunedì (anche il lunedì del cambio d'ora, dalla domenica alle 17:00 di New York) è la "
          "media del true range delle 5 giornate da lunedì a venerdì prima", all(giusti), str(giusti))
    imposta_mercato_crypto()
    imposta_giornata(GIORNATA_UTC)


def _scarica_dati() -> None:
    print("\nscarica_dati.py con le funzioni spostate in engine/dati_mt5.py")
    import compila_profilo
    import scarica_dati
    barre, _ = barre_forex("2023-01-02", "2023-05-01", seme=15)
    usa(MT5Finto({"EURUSD": barre}))
    df = _zitto(scarica_dati.scarica, "EURUSD")
    uguale = df.equals(dati_mt5.scarica("EURUSD", "M15", dt.datetime(2020, 1, 1)))
    r_lab = scarica_dati.controlla(df)
    r_nuovo = dati_mt5.controlla(df, dt.datetime(2020, 1, 1))
    check("L1. scarica_dati.scarica e controlla sono quelle di engine/dati_mt5.py con M15 e il 01/01/2020 di sempre",
          uguale and list(df.columns) == ["Open", "High", "Low", "Close", "Volume", "spread"]
          and r_lab.keys() == r_nuovo.keys()
          and all(str(r_lab[k]) == str(r_nuovo[k]) for k in r_lab) and r_lab["fuso"] == "A_US_DST (NY+7h)")
    _, testo = _uscita(scarica_dati.stampa_tabella, {"EURUSD": r_lab})
    check("L2. la tabella di scarica_dati.py è la stessa (riepilogo, avvisi, fuso confermato)",
          "RIEPILOGO  (orari delle barre in ORA SERVER del broker, come nei file)" in testo
          and "Confermato A_US_DST (NY+7h) come in docs/10" in testo and "EURUSD" in testo)
    check("L3. le altre cose di scarica_dati.py ci sono ancora (connetti, pause, le soglie) e compila_profilo legge la "
          "pausa tipica da engine/dati_mt5.py", all(hasattr(scarica_dati, n) for n in
                                                     ("connetti", "pause", "REGOLA_FUSO", "SYMBOLS", "main"))
          and compila_profilo.pausa_tipica(df) == "nessuna")


def _config_dal_profilo() -> None:
    print("\nLa lista si controlla sul profilo (config.py)")
    p = [f"{PROFILO}_EURUSD", f"{PROFILO}_GBPUSD"]
    check("P1. una lista MT5: nome della lista e cartella con il nome del profilo, long e short",
          cfg_mod.nome_lista(p) == f"{PROFILO}_EURUSD+GBPUSD" and not cfg_mod.solo_long_lista(p)
          and cfg_mod.solo_long_lista(["BINANCE_SPOT_BTCUSDT"]))
    check("P2. un simbolo fuori dal profilo, o simboli di due profili: errore",
          errore(lambda: cfg_mod.controlla_monete([f"{PROFILO}_EURGBP"]), ValueError, "fuori dal profilo")
          and errore(lambda: cfg_mod.controlla_monete([f"{PROFILO}_EURUSD", "BINANCE_PERP_BTCUSDT"]), ValueError,
                     "stesso exchange e mercato"))
    s = profili.specifiche(f"{PROFILO}_USDJPY", profili.leggi_profilo(PROFILO))
    check("P3. il pip dei CFD da engine/simboli.py con il nome corto (USDJPY 0,01; EURUSD 0,0001)",
          s["pip"] == 0.01 and profili.specifiche(f"{PROFILO}_EURUSD", profili.leggi_profilo(PROFILO))["pip"] == 0.0001)


def esegui() -> int:
    t0 = time.perf_counter()
    radice = tempfile.mkdtemp(prefix="test_dati_mt5_")
    try:
        _utc_cambi_ora(radice)
        _sovrascrittura(radice)
        _storia(radice)
        _nomi(radice)
        _senza_mt5(radice)
        _cambio(radice)
        _guardia_e_cella(radice)
        _avvio(radice)
        _volume()
        _giornata_e_atr()
        _scarica_dati()
        _config_dal_profilo()
    finally:
        imposta_mercato_crypto()
        shutil.rmtree(radice, ignore_errors=True)
    print("\n" + "=" * 70)
    print(f"Durata: {time.perf_counter() - t0:.0f} s")
    ok, tot = sum(ESITI), len(ESITI)
    print(f"RISULTATO: {ok}/{tot} test superati  (pandas {pd.__version__})")
    return 0 if ok == tot else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(esegui())
