"""
I dati dei CFD da MetaTrader 5 (docs/95 §2, lavoro K3), in SOLA LETTURA: mai un ordine.

    simboli_broker()                                    # nome, descrizione, gruppo di ogni simbolo del broker (None senza MT5)
    nomi_vicini("EURUSDX", nomi)                        # ["EURUSD", …]: i nomi più simili (difflib)
    scarica_mt5("EURUSD", "M15", "2020-01-02", "A_US_DST (NY+7h)")   # barre con indice UTC
    aggiorna_mt5("PEPPERSTONE_RAZOR_EURUSD", "M15", "dati", "2020-01-02", profilo)   # la cella 1: scarica e sovrascrive
    leggi_spread("dati/PEPPERSTONE_RAZOR_EURUSD_M15.csv")                            # la colonna spread, in punti
    ultime_barre_mt5("EURUSD", "M15", "2026-12-14", "A_US_DST (NY+7h)")   # il bot (docs/103): con i tentativi ripetuti

- Il pacchetto MetaTrader5 esiste solo su Windows: si importa DENTRO le funzioni, così questo modulo si carica anche su
  Colab. Funzioni MT5 usate, tutte di lettura: initialize, account_info, symbols_get, symbol_info, symbol_select (mette
  il simbolo nel «Market Watch»), copy_rates_range, last_error, shutdown (chiude solo la connessione di Python, non il
  terminale). Login e password non si stampano mai.
- collega() si aggancia solo a un terminale GIÀ APERTO (initialize senza argomenti, se terminal64.exe gira): non apre
  MetaTrader 5 da sé. Se il profilo dice il server, il terminale deve essere collegato a quello.
- La cella 1 (aggiorna_mt5), per ogni simbolo: scarica da `da` a oggi (scarica), fa i controlli di docs/10 e docs/11
  (controlla: prima e ultima barra, pause regolari, buchi oltre un'ora, fuso, quarantena), converte l'ora del server in
  UTC con la regola del profilo (to_utc_index, on_dst_gap="drop": nei cambi d'ora le barre che non esistono o sono
  doppie si tolgono), tiene solo le barre chiuse, conta le barre del passato che il broker ha cambiato rispetto al CSV
  di prima e SOVRASCRIVE dati/<PROFILO>_<SIMBOLO>_<TF>.csv con Date (UTC, senza fuso scritto), Open, High, Low, Close,
  Volume (volume dei tick), spread (in punti). Il file è diverso da dati/EURUSD_M15.csv del Lab (ora del server), che
  non si tocca. Alla prima richiesta MT5 può star ancora scaricando la storia dal server: se la prima barra arriva più
  di 7 giorni dopo `da` si richiede, finché il risultato non cambia più (al massimo PROVE_STORIA volte).
- connetti, scarica, aperto_nel_weekend, pause e controlla vengono da scarica_dati.py (modifica non additiva,
  dichiarata in docs/95 §2): scarica_dati.py le importa da qui e stampa la stessa tabella di prima. Timeframe e data
  d'inizio sono parametri (scarica_dati.py passa M15 e il 01/01/2020 di sempre).
"""
from __future__ import annotations

import datetime as dt
import difflib
import os
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

from engine.broker_tz_diagnostic import diagnose_broker_offset, to_utc_index
from engine.quarantena import passo_barre, quarantena, verifica_indice_utc

PROGETTO = Path(__file__).resolve().parent.parent
FILE_CREDENZIALI = PROGETTO / "credenziali_mt5.txt"

REGOLA_FUSO = "A_US_DST (NY+7h)"          # docs/10: regola verificata del server
BUCO_MINIMO = pd.Timedelta(hours=1)       # docs/11: soglia di interruzione
WEEKEND_MINIMO = pd.Timedelta(hours=36)   # una pausa di weekend dura ~48h
MATCH_MINIMO = 0.80                       # sotto, la diagnosi del fuso non e' affidabile
RIPETIZIONI_MINIME = 20                   # una pausa che torna 20+ volte e' una chiusura regolare
NY = "America/New_York"

COLONNE = ("Open", "High", "Low", "Close", "Volume", "spread")
STORIA_TOLLERANZA = pd.Timedelta(days=7)  # prima barra entro 7 giorni da `da`: la storia c'è tutta
PROVE_STORIA = 5                          # quante volte richiedere la storia mentre MT5 la scarica dal server
ATTESA_STORIA = 3.0                       # secondi fra una richiesta e l'altra
AIUTO_STORIA = "in MT5 alza Strumenti > Opzioni > Grafici > Barre max nel grafico"


class MT5NonRaggiungibile(Exception):
    """MetaTrader 5 non risponde (Colab, terminale chiuso, collegato a un altro server): la cella usa l'ultimo CSV."""


def _mt5():
    import MetaTrader5
    return MetaTrader5


# ------------------------------------------------------------ connessione (da scarica_dati.py) --
def connetti() -> None:
    """Apre la connessione a MT5 senza mai stampare le credenziali (scarica_dati.py)."""
    MetaTrader5 = _mt5()
    if FILE_CREDENZIALI.exists():
        from engine.mt5_interaction import start_mt5
        voci = {}
        for riga in FILE_CREDENZIALI.read_text(encoding="utf-8").splitlines():
            if "=" in riga:
                chiave, valore = riga.split("=", 1)
                voci[chiave.strip().lower()] = valore.strip()
        mancano = [k for k in ("login", "password", "server", "path") if not voci.get(k)]
        if mancano:
            sys.exit(f"credenziali_mt5.txt: mancano le voci {mancano}.")
        try:
            ok = start_mt5(voci["login"], voci["password"], voci["server"], voci["path"])
        except Exception:
            ok = False
        if not ok:
            sys.exit(f"Accesso a MT5 non riuscito (errore MT5: {MetaTrader5.last_error()}).")
        print("Collegato a MT5 con credenziali_mt5.txt.")
    else:
        if not MetaTrader5.initialize():
            sys.exit("MT5 non raggiungibile: apri MetaTrader 5, accedi al conto e "
                     f"riprova (errore MT5: {MetaTrader5.last_error()}).")
        print("Collegato al terminale MT5 gia' aperto.")
    info = MetaTrader5.account_info()
    if info is not None:
        print(f"Server: {info.server}")


# --------------------------------------------------------------- download (da scarica_dati.py) --
def scarica(symbol: str, timeframe: str = "M15", inizio: dt.datetime = dt.datetime(2020, 1, 1)) -> pd.DataFrame:
    """Barre `timeframe` da `inizio` a oggi, indice naive in ora server."""
    MetaTrader5 = _mt5()
    from engine.mt5_interaction import initialize_symbols, retrieve_candlestick_data_range
    try:
        initialize_symbols([symbol])
    except Exception:
        simili = MetaTrader5.symbols_get(group=f"*{symbol}*") or []
        nomi = ", ".join(s.name for s in simili[:8]) or "nessuno"
        raise RuntimeError(f"symbol non trovato nel terminale (nomi simili: {nomi})")
    fine = dt.datetime.now() + dt.timedelta(days=1)   # margine: arriva fino all'ultima barra
    try:
        df = retrieve_candlestick_data_range(inizio, fine, symbol, timeframe, dataframe=True)
    except Exception:
        raise RuntimeError(f"nessuna barra ricevuta (errore MT5: {MetaTrader5.last_error()})")
    if df is None or df.empty:
        raise RuntimeError(f"nessuna barra ricevuta (errore MT5: {MetaTrader5.last_error()})")
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df[["Open", "High", "Low", "Close", "Volume", "spread"]]


# --------------------------------------------------------------- controlli (da scarica_dati.py) --
def aperto_nel_weekend(df: pd.DataFrame) -> bool:
    """Vero se il symbol ha barre di sabato (ora server) nell'ultimo anno."""
    recenti = df.index[df.index >= df.index[-1] - pd.Timedelta(days=365)]
    return bool((recenti.dayofweek == 5).any())


def pause(df: pd.DataFrame) -> dict:
    """
    Pause oltre BUCO_MINIMO fra due barre, weekend esclusi, divise in
    ricorrenti (ripetute) e buchi (il resto).

    Una pausa e' identificata dall'ora di New York in cui il mercato smette
    di quotare (fine dell'ultima barra) e da quella in cui riprende. L'ora di
    New York, e non quella server, perche' gli orari di borsa sono in ora
    locale (docs/10). Se la stessa coppia si ripete almeno
    RIPETIZIONI_MINIME volte e' una chiusura regolare del mercato:
    quotidiana (indici, oro) o settimanale (la pausa del venerdi' di
    BTCUSD, docs/11).
    Le pause sfasate di un'ora nelle settimane in cui i DST americano ed
    europeo non coincidono (DE40) tornano ogni anno, quindi superano anch'esse
    la soglia nell'arco di qualche anno.
    """
    idx = df.index
    salti = pd.Series(idx).diff().to_numpy()
    passo = passo_barre(idx) if len(idx) > 1 else pd.Timedelta(minutes=15)   # K3: il passo dei dati (M15: 15 minuti)
    weekend = salti >= WEEKEND_MINIMO
    lunghe = (salti > BUCO_MINIMO) & ~weekend
    pos = lunghe.nonzero()[0]

    ny = pd.DatetimeIndex((idx - pd.Timedelta(hours=7))
                          .tz_localize(NY, ambiguous="NaT", nonexistent="NaT"))
    chiude = ny[pos - 1] + passo                        # fine dell'ultima barra
    riapre = ny[pos]
    chiavi = pd.Series([f"{c:%H:%M}-{a:%H:%M}" if pd.notna(c) and pd.notna(a) else "?"
                        for c, a in zip(chiude, riapre)], dtype=object)
    conteggi = chiavi.map(chiavi.value_counts())
    ricorrente = ((conteggi >= RIPETIZIONI_MINIME) & (chiavi != "?")).to_numpy()

    durate = pd.Series(salti[pos])
    buchi = durate[~ricorrente]
    tipica = chiavi[ricorrente].value_counts()
    return {
        "weekend": int(weekend.sum()),
        "pause_ricorrenti": int(ricorrente.sum()),
        "pausa_tipica": f"{tipica.index[0]} NY" if len(tipica) else "-",
        "buchi": len(buchi),
        "buco_max": buchi.max() if len(buchi) else pd.Timedelta(0),
    }


def controlla(df: pd.DataFrame, inizio: dt.datetime = dt.datetime(2020, 1, 1), regola: str = REGOLA_FUSO) -> dict:
    """Controlli di docs/10 e docs/11 su un df in ora server (indice naive); `inizio` = la data chiesta."""
    r = {"prima": df.index[0], "ultima": df.index[-1], "barre": len(df)}

    r.update(pause(df))
    r["primo_avviso"] = None
    if r["prima"] > inizio + dt.timedelta(days=10):
        r["primo_avviso"] = ("storico piu' corto del richiesto: in MT5 alza "
                             "Strumenti > Opzioni > Grafici > Barre max nel grafico")

    # Fuso del broker: serve la pausa del weekend (non sui 24/7, docs/10).
    r["aperto_weekend"] = aperto_nel_weekend(df)
    r["fuso"], r["match"] = "n.d. (aperto nel weekend)", None
    if not r["aperto_weekend"] and r["weekend"] >= 10:
        try:
            sintesi, _ = diagnose_broker_offset(df, verbose=False)
            r["fuso"], r["match"] = sintesi.iloc[0]["ipotesi"], float(sintesi.iloc[0]["match"])
        except Exception as e:
            r["fuso"] = f"errore: {e}"

    # Conversione in UTC con la regola verificata e quarantena.
    utc = to_utc_index(df, regola, on_dst_gap="drop", verbose=False)
    r["scartate_dst"] = len(df) - len(utc)
    try:
        verifica_indice_utc(utc, verbose=False)
        r["utc_ok"] = "n.d." if r["aperto_weekend"] or r["weekend"] < 10 else "OK"
    except ValueError:
        r["utc_ok"] = "n.d." if r["aperto_weekend"] else "NO"
    q = quarantena(utc, verbose=False)
    r["quarantena_pct"] = 100.0 * q["totale"].mean()
    return r


# ------------------------------------------------------------ la fabbrica (docs/95 §2, K3) --
def mt5_aperto() -> bool:
    """True se sul PC gira un terminale MetaTrader 5 (terminal64.exe): solo Windows; su Colab sempre False."""
    if os.name != "nt":
        return False
    try:
        uscita = subprocess.run(["tasklist", "/FI", "IMAGENAME eq terminal64.exe", "/NH"], capture_output=True,
                                text=True, timeout=20).stdout
    except Exception:
        return False
    return "terminal64.exe" in (uscita or "").lower()


def collega(server: str | None = None) -> str | None:
    """
    Si aggancia al terminale MT5 già aperto (niente login né password, non lo apre da sé). Ritorna None se è
    collegato (e, con `server`, al server giusto); se no il motivo, in una frase.
    """
    try:
        mt5 = _mt5()
    except ImportError:
        return "il pacchetto MetaTrader5 non c'è (Colab, o un PC senza MetaTrader 5)"
    if not mt5_aperto():
        return "MetaTrader 5 non è aperto sul PC"
    if not mt5.initialize():
        return f"MetaTrader 5 non risponde (errore MT5: {mt5.last_error()})"
    conto = mt5.account_info()
    if conto is None:
        return f"MetaTrader 5 non è collegato a un conto (errore MT5: {mt5.last_error()})"
    if server and conto.server != server:
        return f"MetaTrader 5 è collegato al server {conto.server}, il profilo vuole {server}"
    return None


def scollega() -> None:
    """Chiude la connessione di Python a MT5 (il terminale resta aperto). Senza il pacchetto non fa niente."""
    try:
        _mt5().shutdown()
    except ImportError:
        pass


def simboli_broker() -> pd.DataFrame | None:
    """
    I simboli del terminale MT5 aperto: nome, descrizione, gruppo (symbols_get), con il server in .attrs["server"];
    None se MT5 non risponde. La connessione resta aperta (scollega la chiude).
    """
    if collega() is not None:
        return None
    mt5 = _mt5()
    simboli = mt5.symbols_get() or []
    conto = mt5.account_info()
    tab = pd.DataFrame([{"nome": s.name, "descrizione": s.description, "gruppo": s.path} for s in simboli],
                       columns=["nome", "descrizione", "gruppo"])
    tab.attrs["server"] = conto.server if conto is not None else "?"
    return tab


def nomi_vicini(nome: str, nomi, quanti: int = 3) -> list[str]:
    """I `quanti` nomi di `nomi` più simili a `nome` (difflib), dal più simile; vuoto se nessuno somiglia."""
    nomi = list(nomi)
    maiuscoli = {str(n).upper(): n for n in nomi}
    vicini = difflib.get_close_matches(str(nome).strip().upper(), list(maiuscoli), n=int(quanti), cutoff=0.5)
    return [maiuscoli[v] for v in vicini]


def _data(da) -> dt.datetime:
    """«2020-01-02» (o un Timestamp) → datetime naive, come lo vuole copy_rates_range."""
    t = pd.Timestamp(str(da).strip()) if not isinstance(da, (pd.Timestamp, dt.datetime)) else pd.Timestamp(da)
    return (t.tz_convert("UTC").tz_localize(None) if t.tzinfo else t).to_pydatetime()


def _con_la_storia(nome: str, timeframe: str, inizio: dt.datetime) -> pd.DataFrame:
    """scarica, richiesta di nuovo mentre MT5 scarica la storia dal server: finché la prima barra non arriva entro 7
    giorni da `inizio` e il risultato cambia ancora, al massimo PROVE_STORIA volte."""
    df = scarica(nome, timeframe, inizio)
    for _ in range(PROVE_STORIA):
        if df.index[0] <= pd.Timestamp(inizio) + STORIA_TOLLERANZA:
            break
        time.sleep(ATTESA_STORIA)
        nuovo = scarica(nome, timeframe, inizio)
        if len(nuovo) == len(df) and nuovo.index[0] == df.index[0]:
            break                                   # la storia non cresce più: il broker ha questa
        df = nuovo
    return df


def scarica_mt5(nome_mt5: str, timeframe: str, da, regola_fuso: str = REGOLA_FUSO) -> pd.DataFrame:
    """Le barre di `nome_mt5` da `da` a oggi con indice UTC (to_utc_index, on_dst_gap="drop"): Open, High, Low, Close,
    Volume (tick), spread (punti). La barra in corso compresa."""
    grezzo = _con_la_storia(nome_mt5, timeframe, _data(da))
    return to_utc_index(grezzo, regola_fuso, on_dst_gap="drop", verbose=False)


TENTATIVI_BARRE = 5                       # (19/12, docs/103) il bot: quante volte riprovare il download, come il vecchio bot
ATTESA_BARRE = 2.0                        # secondi fra un tentativo e l'altro


def ultime_barre_mt5(nome_mt5: str, timeframe: str, da, regola_fuso: str = REGOLA_FUSO) -> pd.DataFrame:
    """
    (19/12, docs/103 §4, il bot) Le barre di `nome_mt5` da `da` a adesso, barra in corso compresa, con indice UTC e le
    colonne di scarica_mt5: scarica_mt5 con i tentativi ripetuti del vecchio bot (TENTATIVI_BARRE, ATTESA_BARRE fra
    l'uno e l'altro). Dopo l'ultimo tentativo fallito si ferma con l'errore di MT5. Il terminale deve essere già
    collegato (il bot lo collega all'avvio). Sola lettura.
    """
    ultimo = None
    for prova in range(TENTATIVI_BARRE):
        try:
            return scarica_mt5(nome_mt5, timeframe, da, regola_fuso)
        except Exception as e:                       # rete, terminale occupato: si riprova
            ultimo = e
            if prova < TENTATIVI_BARRE - 1:
                time.sleep(ATTESA_BARRE)
    raise RuntimeError(f"{nome_mt5}: barre {timeframe} non scaricate dopo {TENTATIVI_BARRE} tentativi ({ultimo}).")


def leggi_csv_mt5(percorso) -> pd.DataFrame:
    """Il CSV della cella 1 con le sei colonne (indice UTC, ordinato, senza barre doppie)."""
    df = pd.read_csv(percorso, index_col="Date")
    idx = pd.DatetimeIndex(pd.to_datetime(df.index))
    df.index = (idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")).as_unit("ns")
    df.index.name = "Date"
    df = df[~df.index.duplicated(keep="first")].sort_index()
    return df[[c for c in COLONNE if c in df.columns]]


def leggi_spread(percorso) -> pd.Series:
    """La colonna spread del CSV (in punti, cioè passi di prezzo MT5), con lo stesso indice di exchange.leggi_csv."""
    return leggi_csv_mt5(percorso)["spread"].astype(float)


def barre_cambiate(prima: pd.DataFrame | None, dopo: pd.DataFrame) -> int:
    """
    Quante barre del passato il broker ha cambiato: dentro il tratto comune ai due file (dalla prima barra del nuovo
    all'ultima del vecchio), le barre con un valore diverso, sparite o comparse. 0 se il file di prima non c'è.
    """
    if prima is None or not len(prima) or not len(dopo):
        return 0
    da, a = max(prima.index[0], dopo.index[0]), min(prima.index[-1], dopo.index[-1])
    p = prima[(prima.index >= da) & (prima.index <= a)]
    d = dopo[(dopo.index >= da) & (dopo.index <= a)]
    colonne = [c for c in COLONNE if c in p.columns and c in d.columns]
    insieme = p[colonne].astype(float).join(d[colonne].astype(float), how="outer", lsuffix="_p", rsuffix="_d")
    diverse = pd.Series(False, index=insieme.index)
    for c in colonne:
        a_, b_ = insieme[f"{c}_p"], insieme[f"{c}_d"]
        diverse |= ~((a_ == b_) | (a_.isna() & b_.isna()))
    return int(diverse.sum())


def scrivi_csv(percorso, df: pd.DataFrame) -> None:
    """Date (UTC, senza fuso scritto), Open, High, Low, Close, Volume, spread: prima nome.tmp, poi lo rinomina."""
    out = df[list(COLONNE)].copy()
    out.index = pd.DatetimeIndex(out.index).tz_convert("UTC").tz_localize(None)
    out.index.name = "Date"
    os.makedirs(os.path.dirname(os.path.abspath(str(percorso))), exist_ok=True)
    out.to_csv(str(percorso) + ".tmp")
    os.replace(str(percorso) + ".tmp", str(percorso))


def aggiorna_mt5(symbol: str, timeframe: str, cartella, da, profilo: dict) -> dict:
    """
    La cella 1 su un profilo MT5, per un simbolo (nome intero, es. PEPPERSTONE_RAZOR_EURUSD): scarica da `da` a oggi,
    controlla, converte in UTC con la regola del profilo, tiene le barre chiuse, conta le barre cambiate e sovrascrive
    dati/<symbol>_<timeframe>.csv. Ritorna {"aggiornati": True, "prima_barra", "ultima_barra" (inizi, UTC), "fine" (la
    chiusura dell'ultima barra), "barre", "barre_cambiate" (None se il file di prima non c'era), "controlli" (quelli
    di controlla, in ora del server), "storia_corta" (True se la prima barra arriva più di 7 giorni dopo `da`)}.
    Si ferma con MT5NonRaggiungibile se MT5 non risponde, con ValueError (e i nomi vicini) se il simbolo non c'è.
    """
    from engine.fabbrica.blocchi import MINUTI_TIMEFRAME
    from engine.profili import simbolo_mt5
    server = (profilo["mercato"].get("server") or {}).get("valore")
    motivo = collega(server)
    if motivo is not None:
        raise MT5NonRaggiungibile(motivo)
    mt5 = _mt5()
    nome = simbolo_mt5(profilo, symbol)
    info = mt5.symbol_info(nome)
    if info is None:
        vicini = nomi_vicini(nome, [s.name for s in (mt5.symbols_get() or [])])
        raise ValueError(f"{nome} non c'è nel terminale MT5 (server {server}): forse "
                         f"{', '.join(vicini) or 'nessun nome simile'}.")
    if not info.visible:
        mt5.symbol_select(nome, True)              # nel Market Watch: serve alle barre (nessun ordine)
    inizio = _data(da)
    grezzo = _con_la_storia(nome, timeframe, inizio)
    regola = profilo["mercato"]["ora_barre"]["valore"]
    controlli = controlla(grezzo, inizio, regola)
    utc = to_utc_index(grezzo, regola, on_dst_gap="drop", verbose=False)
    passo = pd.Timedelta(minutes=MINUTI_TIMEFRAME[timeframe])
    utc = utc[utc.index + passo <= pd.Timestamp.now(tz="UTC")].copy()   # solo le barre chiuse
    # i prezzi di MT5 stanno sul passo del simbolo, ma arrivano con il rumore dei numeri binari (1,1221700000000001):
    # arrotondati alle cifre del profilo sono gli stessi prezzi, e il CSV li riscrive e rilegge identici
    cifre = int(profilo["simboli"][symbol]["cifre"]["valore"])
    prezzi = ["Open", "High", "Low", "Close"]
    utc[prezzi] = utc[prezzi].astype(float).round(cifre)
    if not len(utc):
        raise ValueError(f"{nome}: MT5 non dà nessuna barra {timeframe} chiusa dal {inizio:%d/%m/%Y}.")
    percorso = os.path.join(str(cartella), f"{symbol}_{timeframe}.csv")
    prima = leggi_csv_mt5(percorso) if os.path.exists(percorso) else None
    if prima is not None:
        prima[prezzi] = prima[prezzi].astype(float).round(cifre)
    cambiate = None if prima is None else barre_cambiate(prima, utc)
    scrivi_csv(percorso, utc)
    return {"aggiornati": True, "prima_barra": utc.index[0], "ultima_barra": utc.index[-1],
            "fine": utc.index[-1] + passo, "barre": len(utc), "barre_cambiate": cambiate, "controlli": controlli,
            "storia_corta": bool(utc.index[0] > pd.Timestamp(inizio, tz="UTC") + STORIA_TOLLERANZA)}
