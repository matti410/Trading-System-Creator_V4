"""
Collaudo della prova di MT5 (bot/prova_mt5.py, docs/104 §2.5) SENZA MetaTrader 5: un finto pacchetto MetaTrader5, scritto
in una cartella temporanea, fa da terminale. Il conto finto sta in una cartella (una posizione = un file), così i
programmi della prova sono programmi Python veri e separati che condividono lo stesso conto, come sulla VM. Ogni guasto
(variabile GUASTO) deve farsi vedere nell'esito.

Dice che lo script funziona e che si accorge dei guasti; se MT5 regge più programmi lo dice solo la prova sulla VM.

    python test_prova_mt5.py
"""
from __future__ import annotations

import glob
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

QUI = os.path.dirname(os.path.abspath(__file__))
ESITI: list[bool] = []

FINTO = '''
import json, os, time
from types import SimpleNamespace as S
CONTO, GUASTO = os.environ["CONTO_FINTO"], os.environ.get("GUASTO", "")
ACCOUNT_TRADE_MODE_DEMO, ACCOUNT_TRADE_MODE_REAL, ACCOUNT_MARGIN_MODE_RETAIL_HEDGING = 0, 2, 2
TIMEFRAME_M15, POSITION_TYPE_BUY, ORDER_TYPE_BUY, ORDER_TYPE_SELL = 15, 0, 0, 1
TRADE_ACTION_DEAL, TRADE_ACTION_SLTP, TRADE_RETCODE_DONE, ORDER_TIME_GTC = 1, 6, 10009, 0
ORDER_FILLING_FOK, ORDER_FILLING_IOC, ORDER_FILLING_RETURN = 0, 1, 2
letture = 0
def insisti(azione):                                    # un file occupato da un altro programma: si riprova
    for _ in range(500):
        try: return azione()
        except PermissionError: time.sleep(0.002)
    return azione()
def leggi(f):
    with open(f) as h: return json.load(h)
def initialize(path, login, password, server):
    n = len(os.listdir(os.path.join(CONTO, "accessi")))
    open(os.path.join(CONTO, "accessi", f"{os.getpid()}_{time.time_ns()}"), "w").close()
    return not (GUASTO == "quinto" and n == 5)          # il sesto accesso: prima il controllo, poi i quattro programmi
def shutdown(): pass
def last_error(): return (-10005, "IPC timeout")
def account_info():
    return S(trade_mode=2 if GUASTO == "reale" else 0, margin_mode=2, server="PepperstoneUK-Demo", currency="USD",
             balance=100000.0, margin_free=100000.0)
def terminal_info(): return S(trade_allowed=GUASTO != "algo")
def symbol_info(nome): return S(visible=True, volume_min=0.01, digits=5, filling_mode=2)
def symbol_info_tick(nome): return S(bid=1.1, ask=1.1001)
def copy_rates_from_pos(nome, tf, da, n): return [0] * n
def positions_get(ticket=None):
    global letture
    letture += ticket is None
    if GUASTO == "muto" and ticket is None and letture % 7 == 3: return None
    out = []
    for f in os.listdir(os.path.join(CONTO, "posizioni")):
        try: d = insisti(lambda: leggi(os.path.join(CONTO, "posizioni", f)))
        except FileNotFoundError: continue
        if ticket is None or d["ticket"] == ticket: out.append(S(**d))
    return tuple(out)
def order_send(r):
    with open(os.path.join(CONTO, "ordini", f"{os.getpid()}_{time.time_ns()}"), "w") as h: json.dump(r, h)
    ok = S(retcode=10009, comment="", order=0, price=r.get("price", 0.0))
    if r["action"] == TRADE_ACTION_SLTP: return ok
    if "position" in r:
        if GUASTO != "aperte": insisti(lambda: os.remove(os.path.join(CONTO, "posizioni", str(r["position"]))))
        return ok if GUASTO != "aperte" else S(retcode=10018, comment="Market closed", order=0, price=0.0)
    if GUASTO == "rifiuta": return S(retcode=10027, comment="AutoTrading disabled by client", order=0, price=0.0)
    ok.order = time.time_ns() * 1000000 + os.getpid()
    d = dict(ticket=ok.order, symbol=r["symbol"], type=r["type"], volume=r["volume"], price_open=r["price"], sl=r["sl"],
             magic=r["magic"], comment=r["comment"], time=1790000000)
    f = os.path.join(CONTO, "posizioni", str(ok.order))
    with open(os.path.join(CONTO, str(ok.order)), "w") as h: json.dump(d, h)
    os.replace(os.path.join(CONTO, str(ok.order)), f)
    return ok
'''


def check(nome: str, ok: bool, dettaglio: str = "") -> None:
    ESITI.append(bool(ok))
    print(f"[{'OK ' if ok else 'KO '}] {nome}" + (f"  ({dettaglio})" if dettaglio else ""), flush=True)


def lancia(radice: str, guasto: str) -> dict:
    """La prova intera in un programma a parte, con 3 ordini a testa ogni 2 secondi: testo, codice, ordini, posizioni."""
    c = os.path.join(radice, guasto or "bene")
    for d in ("posizioni", "ordini", "accessi", "pacchetto"):
        os.makedirs(os.path.join(c, d))
    with open(os.path.join(c, "pacchetto", "MetaTrader5.py"), "w", encoding="utf-8") as f:
        f.write(FINTO)
    cred = os.path.join(c, "credenziali.txt")
    with open(cred, "w", encoding="utf-8") as f:
        f.write("login=12345678\npassword=segretissima\nserver=PepperstoneUK-Demo\npath=C:\\finto\\terminal64.exe\n")
    # una posizione di un bot vero, che la prova non deve toccare
    with open(os.path.join(c, "posizioni", "7"), "w", encoding="utf-8") as f:
        f.write('{"ticket": 7, "symbol": "EURUSD", "type": 0, "volume": 1.0, "price_open": 1.1, "sl": 1.0, '
                '"magic": 81108339, "comment": "1|202612230900", "time": 1790000000}')
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([os.path.join(c, "pacchetto"), QUI]), "CONTO_FINTO": c,
           "GUASTO": guasto, "PYTHONIOENCODING": "utf-8"}
    codice = ("import sys, bot.prova_mt5 as p\np.CICLI, p.PASSO = 3, 2.0\n"
              "p.prova.__defaults__ = (3, 2.0)\nsys.exit(p.main([sys.argv[1]]))")
    r = subprocess.run([sys.executable, "-c", codice, cred], cwd=QUI, env=env, capture_output=True, text=True,
                       encoding="utf-8", timeout=200)
    file_esito = glob.glob(os.path.join(c, "prova_mt5_*.txt"))
    testo = open(file_esito[0], encoding="utf-8").read() if file_esito else ""
    return {"testo": r.stdout + r.stderr, "file": testo, "codice": r.returncode,
            "ordini": len(os.listdir(os.path.join(c, "ordini"))), "posizioni": os.listdir(os.path.join(c, "posizioni"))}


def esegui() -> int:
    t0 = time.perf_counter()
    guasti = ["", "reale", "algo", "muto", "rifiuta", "quinto", "aperte"]
    with tempfile.TemporaryDirectory() as radice, ThreadPoolExecutor(2) as ex:
        r = dict(zip(guasti, ex.map(lambda g: lancia(radice, g), guasti)))
    b = r[""]
    check("1. quattro programmi veri e il quinto, tutto bene: 12 ordini aperti e 12 chiusi, nessuna posizione della prova "
          "rimasta, quella di un bot vero non toccata, ESITO: VA BENE",
          b["codice"] == 0 and "ESITO: VA BENE" in b["testo"] and "aperti:            12 su 12" in b["testo"]
          and "chiusi:            12 su 12" in b["testo"] and "programma:         collegato" in b["testo"]
          and b["posizioni"] == ["7"], b["testo"][-900:] if b["codice"] else "")
    check("2. l'esito è anche nel file accanto alle credenziali, senza login né password",
          "ESITO: VA BENE" in b["file"]
          and all(s not in x["testo"] + x["file"] for x in r.values() for s in ("12345678", "segretissima")))
    check("3. conto non demo, o «Algo Trading» spento: la prova non parte e non manda nessun ordine",
          all(r[g]["codice"] == 1 and r[g]["ordini"] == 0 and t in r[g]["testo"]
              for g, t in (("reale", "non è DEMO"), ("algo", "Algo Trading"))))
    check("4. MT5 che a volte non risponde: le risposte mancate si contano e l'esito non è «va bene»",
          r["muto"]["codice"] == 1 and "non ha risposto alla richiesta: posizioni" in r["muto"]["testo"]
          and "DA GUARDARE INSIEME" in r["muto"]["testo"], "" if r["muto"]["codice"] == 1 else r["muto"]["testo"][-600:])
    check("5. ordini rifiutati: 0 aperti, il motivo di MT5 si legge",
          r["rifiuta"]["codice"] == 1 and "aperti:            0 su 12" in r["rifiuta"]["testo"]
          and "AutoTrading disabled" in r["rifiuta"]["testo"])
    check("6. il quinto programma che non si collega si vede; gli altri quattro finiscono i loro ordini",
          r["quinto"]["codice"] == 1 and "NON collegato" in r["quinto"]["testo"]
          and "chiusi:            12 su 12" in r["quinto"]["testo"], r["quinto"]["testo"][-700:]
          if "chiusi:            12 su 12" not in r["quinto"]["testo"] else "")
    check("7. posizioni che non si chiudono: l'esito dice quante sono rimaste e quali chiudere a mano",
          r["aperte"]["codice"] == 1 and "da chiudere a mano" in r["aperte"]["testo"]
          and "rimaste aperte: 0" not in r["aperte"]["testo"])
    print(f"\nDurata: {time.perf_counter() - t0:.0f} s")
    print(f"RISULTATO: {sum(ESITI)}/{len(ESITI)} test superati")
    return 0 if all(ESITI) else 1


if __name__ == "__main__":
    sys.exit(esegui())
