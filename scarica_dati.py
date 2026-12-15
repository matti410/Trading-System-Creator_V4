"""
Scarica da MT5 le barre M15 di piu' symbol e controlla la qualita' dei dati.

    python scarica_dati.py

Cosa fa, per ogni symbol:
  1. scarica le barre M15 dal 2020-01-01 a oggi con le sole funzioni di
     LETTURA di engine/mt5_interaction.py (nessun ordine inviato, modificato
     o chiuso);
  2. salva dati/<SYMBOL>_M15.csv nello stesso formato di EURUSD_M15.csv:
         Date,Open,High,Low,Close,Volume,spread
     con Date in ORA SERVER del broker, senza fuso (come arriva da MT5).
     La conversione in UTC si fa al caricamento, come nel notebook:
         df = pd.read_csv("dati/EURUSD_M15.csv", index_col="Date")
         df = to_utc_index(df, "A_US_DST (NY+7h)", on_dst_gap="drop")
  3. controlla, secondo docs/10 e docs/11:
       - fuso del broker: diagnose_broker_offset, solo sui symbol chiusi nel
         weekend. Chi tratta il sabato nell'ultimo anno (cripto) e' "aperto
         nel weekend" e la diagnosi non si fa (docs/10): i weekend chiusi di
         un passato lontano (BTCUSD nel 2020) non bastano. La regola e' una
         proprieta' del SERVER, quindi fa fede il consenso dei symbol forex;
       - conversione in UTC con la regola "A_US_DST (NY+7h)": barre scartate
         nei cambi d'ora;
       - pause oltre 1 ora che non sono il weekend, divise in due:
           pause ricorrenti  = la stessa pausa (stessa ora di New York di
                               chiusura e di riapertura) che si ripete in
                               almeno 20 volte: chiusura regolare del
                               mercato (ogni giorno per indici e oro, ogni
                               venerdi' per BTCUSD);
           buchi             = tutte le altre (festivi, manutenzioni, dati
                               mancanti);
       - quarantena: barre di rollover e dopo un'interruzione.
A fine corsa stampa una tabella riassuntiva.

Connessione: se esiste credenziali_mt5.txt usa start_mt5; altrimenti si
aggancia al terminale MT5 gia' aperto e collegato (MetaTrader5.initialize()
senza argomenti). Le credenziali non vengono mai stampate.

Formato di credenziali_mt5.txt (nel .gitignore, facoltativo), una voce per riga:
    login=12345678
    password=...
    server=ICMarketsSC-Demo
    path=C:\\Program Files\\MetaTrader 5\\terminal64.exe
"""
import datetime as dt
import sys
from pathlib import Path

import pandas as pd

# 14/12/2026 (docs/95 §2, lavoro K3): connetti, scarica, pause e controlla stanno in engine/dati_mt5.py, che la cella 1
# della fabbrica usa per i dati dei CFD (modifica non additiva, dichiarata); qui si importano e la tabella e' la stessa.
from engine.dati_mt5 import (BUCO_MINIMO, MATCH_MINIMO, NY, REGOLA_FUSO, RIPETIZIONI_MINIME,  # noqa: F401
                             WEEKEND_MINIMO, aperto_nel_weekend, connetti, pause)
from engine.dati_mt5 import controlla as _controlla
from engine.dati_mt5 import scarica as _scarica

# USDCAD tolto il 10/10/2026: IC Markets lo fornisce in M15 solo da gennaio 2025.
SYMBOLS = ["EURUSD", "BTCUSD", "GBPUSD", "USDJPY", "US500",
           "XAUUSD", "USTEC", "DE40", "NZDUSD"]
TIMEFRAME = "M15"
INIZIO = dt.datetime(2020, 1, 1)
CARTELLA = Path(__file__).resolve().parent / "dati"


def scarica(symbol: str) -> pd.DataFrame:
    """Barre M15 dal 2020-01-01 a oggi, indice naive in ora server (engine/dati_mt5.scarica)."""
    return _scarica(symbol, TIMEFRAME, INIZIO)


def controlla(df: pd.DataFrame) -> dict:
    """Controlli di docs/10 e docs/11 su un df in ora server (engine/dati_mt5.controlla), dal 2020-01-01."""
    return _controlla(df, INIZIO)


def _durata(t: pd.Timedelta) -> str:
    if t == pd.Timedelta(0):
        return "-"
    ore, resto = divmod(int(t.total_seconds()) // 60, 60)
    return f"{ore}h{resto:02d}m"


def stampa_tabella(risultati: dict) -> None:
    righe = []
    for sym, r in risultati.items():
        if "errore" in r:
            righe.append({"symbol": sym, "prima barra": "ERRORE (vedi avvisi)"})
            continue
        righe.append({
            "symbol": sym,
            "prima barra": f"{r['prima']:%Y-%m-%d %H:%M}",
            "ultima barra": f"{r['ultima']:%Y-%m-%d %H:%M}",
            "barre": f"{r['barre']:,}",
            "pause ricorr.": str(r["pause_ricorrenti"]),
            "pausa tipica": r["pausa_tipica"],
            "buchi>1h": str(r["buchi"]),
            "buco max": _durata(r["buco_max"]),
            "fuso (diagnosi)": r["fuso"],
            "match": "-" if r["match"] is None else f"{r['match']:.1%}",
            "UTC": r["utc_ok"],
            "scartate DST": str(r["scartate_dst"]),
            "quarantena": f"{r['quarantena_pct']:.2f}%",
        })
    tab = pd.DataFrame(righe).fillna("")
    print("\n" + "=" * 100)
    print("RIEPILOGO  (orari delle barre in ORA SERVER del broker, come nei file)")
    print("=" * 100)
    print(tab.to_string(index=False))

    print("\nAvvisi:")
    avvisi = 0
    for sym, r in risultati.items():
        if "errore" in r:
            print(f"  {sym}: {r['errore']}"); avvisi += 1
            continue
        if r["primo_avviso"]:
            print(f"  {sym}: {r['primo_avviso']}"); avvisi += 1
        if r["match"] is not None and (r["fuso"] != REGOLA_FUSO or r["match"] < MATCH_MINIMO):
            print(f"  {sym}: la riapertura del weekend non cade domenica 17:00 New York "
                  f"(diagnosi {r['fuso']}, match {r['match']:.1%}"
                  + (", verifica_indice_utc non superata" if r["utc_ok"] == "NO" else "")
                  + "). Atteso per indici e metalli, che riaprono a orari loro: "
                  "fa fede il fuso dei symbol forex."); avvisi += 1
    if not avvisi:
        print("  nessuno")

    # Consenso sul fuso: la regola e' del server, si legge sui symbol forex.
    forex = [r for r in risultati.values()
             if "errore" not in r and r["match"] is not None and r["match"] >= MATCH_MINIMO]
    regole = sorted({r["fuso"] for r in forex})
    print("\nFuso del broker (symbol con match >= 80%): "
          + (", ".join(regole) if regole else "nessuna diagnosi affidabile"))
    if regole == [REGOLA_FUSO]:
        print(f"  Confermato {REGOLA_FUSO} come in docs/10: i file si caricano con "
              f"to_utc_index(df, \"{REGOLA_FUSO}\", on_dst_gap=\"drop\").")
    else:
        print("  ATTENZIONE: diverso da docs/10. Non usare i file prima di aver capito perche'.")


# -------------------------------------------------------------------- main --
def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")   # la console di Windows non stampa tutti i caratteri
    except Exception:
        pass
    CARTELLA.mkdir(exist_ok=True)
    connetti()
    risultati = {}
    try:
        for sym in SYMBOLS:
            print(f"\n{sym}: scarico...", flush=True)
            try:
                df = scarica(sym)
            except RuntimeError as e:
                print(f"  ERRORE: {e}")
                risultati[sym] = {"errore": str(e)}
                continue
            percorso = CARTELLA / f"{sym}_{TIMEFRAME}.csv"
            df.to_csv(percorso)
            print(f"  {len(df):,} barre salvate in {percorso.relative_to(CARTELLA.parent)}")
            risultati[sym] = controlla(df)
    finally:
        import MetaTrader5
        MetaTrader5.shutdown()                   # chiude solo la connessione di Python, non il terminale
    stampa_tabella(risultati)


if __name__ == "__main__":
    main()
