"""
La prova di MT5 (docs/104_PROPOSTA_PIU_BOT.md §2.5): più programmi Python possono lavorare sullo stesso MetaTrader 5?

    python -m bot.prova_mt5 <file delle credenziali>        # sulla VM, conto DEMO, mercato aperto, circa 3 minuti

- Quattro programmi si collegano allo stesso MT5 e, tutti nello stesso istante ogni 15 secondi, aprono il lotto minimo di
  EURUSD e lo chiudono 7 secondi dopo: 10 volte ciascuno, 40 ordini aperti e 40 chiusi. Fra un ordine e l'altro
  leggono barre, saldo e posizioni due volte al secondo.
- A metà se ne collega un quinto, che legge per un po' e si scollega: così si vede se disturba gli altri.
- Collegamento e ordini sono quelli del bot (BrokerMT5: stop sull'ordine, fino a 3 tentativi).
- I magic della prova sono più alti di quelli possibili per una strategia (28 bit): nessuna posizione dei bot si tocca.
- Parte solo se MT5 dice che il conto è demo. Alla fine chiude le posizioni della prova rimaste aperte, se ce ne sono.
- L'esito va a schermo e nel file prova_mt5_<data>.txt, accanto al file delle credenziali. Login e password non si
  scrivono mai.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import queue
import statistics
import sys
import time
from types import SimpleNamespace

from .broker_mt5 import BrokerMT5, leggi_credenziali

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILO = os.path.join(RADICE, "profili", "PEPPERSTONE_RAZOR.json")
SIMBOLO, NOME = "PEPPERSTONE_RAZOR_EURUSD", "EURUSD"
MAGIC = 900_000_000                      # + il numero del programma; i magic delle strategie stanno sotto 2^28
PROGRAMMI = 4
CICLI = 10
PASSO = 15.0                             # secondi fra un ordine e il successivo
TENTATIVI = 3                            # come il bot (decisione 6)
FRAZIONE_STOP = 0.01                     # lo stop di emergenza della prova: 1%, lontano
BARRE = 2000                             # quante barre legge ogni volta (la finestra del bot)


# ------------------------------------------------------------------ il collegamento
def collega(credenziali: dict, avvisa) -> BrokerMT5:
    """Il broker del bot su EURUSD; `avvisa(testo)` riceve i suoi errori. Si ferma se il conto non è pronto."""
    with open(PROFILO, encoding="utf-8") as f:
        esp = SimpleNamespace(profilo=json.load(f), timeframe="M15", mt5={SIMBOLO: NOME})
    b = BrokerMT5(credenziali, esp, lambda etichetta, testo: avvisa(testo) if etichetta == "ERRORE" else None)
    mt5, conto, terminale = b.mt5, b.mt5.account_info(), b.mt5.terminal_info()
    if conto.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
        raise RuntimeError("il conto non è DEMO: la prova non parte.")
    if conto.margin_mode != mt5.ACCOUNT_MARGIN_MODE_RETAIL_HEDGING:
        raise RuntimeError("il conto non è di tipo «hedging»: le posizioni di più bot sullo stesso simbolo si "
                           "sommerebbero.")
    if not terminale.trade_allowed:
        raise RuntimeError("il pulsante «Algo Trading» di MT5 è spento: accendilo (deve essere verde) e riprova.")
    return b


# ------------------------------------------------------------------ un programma
class Letture:
    """Legge barre, saldo e posizioni due volte al secondo e segna risposte mancate e tempi."""

    def __init__(self, broker, avvisa):
        self.b, self.avvisa = broker, avvisa
        self.fatte = self.mancate = self.sparite = 0
        self.tempi: list[float] = []

    def fino_a(self, quando: float, magic: int | None = None) -> None:
        """Legge fino all'ora `quando`; con `magic`, a ogni lettura la posizione con quel magic deve esserci."""
        mt5 = self.b.mt5
        while time.monotonic() < quando:
            t = time.perf_counter()
            posizioni = mt5.positions_get()
            risposte = {"barre": mt5.copy_rates_from_pos(NOME, self.b.tf, 0, BARRE), "saldo": mt5.account_info(),
                        "posizioni": posizioni}
            self.tempi.append(time.perf_counter() - t)
            self.fatte += 1
            for nome, r in risposte.items():
                if r is None:
                    self.mancate += 1
                    self.avvisa(f"MT5 non ha risposto alla richiesta: {nome} ({mt5.last_error()})")
            if magic is not None and posizioni is not None and not any(p.magic == magic for p in posizioni):
                self.sparite += 1
                self.avvisa("la posizione aperta non è nell'elenco di MT5")
            time.sleep(max(0.0, min(0.5, quando - time.monotonic())))

    def esito(self) -> dict:
        return {"letture": self.fatte, "mancate": self.mancate, "sparite": self.sparite, "tempi": self.tempi}


def _riprova(azione, avvisa, cosa: str) -> bool:
    for prova in range(TENTATIVI):
        try:
            e = azione()
            if e is not None and e.ok:
                return True
            perche = "posizione non trovata" if e is None else e.messaggio
        except RuntimeError as errore:                   # MT5 non ha risposto
            perche = str(errore)
        avvisa(f"{cosa}, tentativo {prova + 1} di {TENTATIVI}: {perche}")
    return False


def _chiudi(b, magic: int):
    p = next((p for p in b.posizioni() if p.magic == magic), None)
    return None if p is None else b.chiudi(p)


def programma(n: int, credenziali: dict, coda, via, cicli: int, passo: float) -> None:
    """Uno dei quattro programmi: apre e chiude `cicli` volte, sempre negli stessi istanti degli altri."""
    inizio = [None]

    def avvisa(testo):
        coda.put(("problema", n, 0.0 if inizio[0] is None else time.monotonic() - inizio[0], testo))

    magic, aperti, chiusi, ordini = MAGIC + n, 0, 0, []
    b = lettura = None
    try:
        b = collega(credenziali, avvisa)
        lettura = Letture(b, avvisa)
        lotto = float(b.mt5.symbol_info(NOME).volume_min)
        coda.put(("pronto", n))
        via.wait()
        inizio[0] = t0 = time.monotonic()
        for i in range(cicli):
            lettura.fino_a(t0 + i * passo)
            t = time.perf_counter()
            if not _riprova(lambda: b.apri(SIMBOLO, 1 if n % 2 else -1, lotto, FRAZIONE_STOP, magic, "prova"), avvisa,
                            "ordine d'apertura non riuscito"):
                continue
            aperti += 1
            ordini.append(time.perf_counter() - t)
            lettura.fino_a(t0 + i * passo + passo / 2, magic)
            chiusi += _riprova(lambda: _chiudi(b, magic), avvisa, "chiusura non riuscita")
    except Exception as e:
        avvisa(f"il programma si è fermato: {type(e).__name__}: {e}")
    finally:
        coda.put(("fine", n, {"aperti": aperti, "chiusi": chiusi, "ordini": ordini,
                              **(lettura.esito() if lettura else {})}))
        if b is not None:
            b.mt5.shutdown()


def quinto(n: int, credenziali: dict, coda, via, dopo: float, durata: float) -> None:
    """Il quinto programma: `dopo` secondi dal via si collega, legge per `durata` secondi e si scollega."""
    def avvisa(testo):
        coda.put(("problema", n, time.monotonic() - t0, testo))

    via.wait()
    t0, lettura = time.monotonic(), None
    try:
        time.sleep(dopo)
        b = collega(credenziali, avvisa)
        coda.put(("collegato", n, time.monotonic() - t0))
        lettura = Letture(b, avvisa)
        lettura.fino_a(time.monotonic() + durata)
        b.mt5.shutdown()
    except Exception as e:
        avvisa(f"il programma si è fermato: {type(e).__name__}: {e}")
    finally:
        coda.put(("fine", n, lettura.esito() if lettura else {}))


# ------------------------------------------------------------------ la prova
def prova(percorso_credenziali: str, cicli: int = CICLI, passo: float = PASSO) -> bool:
    """La prova intera; True se è andato tutto bene."""
    credenziali = leggi_credenziali(percorso_credenziali)
    file_esito = os.path.join(os.path.dirname(os.path.abspath(percorso_credenziali)),
                              f"prova_mt5_{time.strftime('%Y%m%d_%H%M%S')}.txt")

    def scrivi(testo=""):
        print(testo, flush=True)
        with open(file_esito, "a", encoding="utf-8") as f:
            f.write(testo + "\n")

    def problema(testo):
        problemi.append(testo)
        scrivi(f"  [PROBLEMA] {testo}")

    def nostre():
        for _ in range(10):                              # una risposta mancata non deve fermare il riepilogo
            r = b.mt5.positions_get()
            if r is not None:
                return [p for p in r if MAGIC < p.magic <= MAGIC + PROGRAMMI]
            time.sleep(0.5)
        raise RuntimeError(f"MT5 non risponde alla richiesta delle posizioni ({b.mt5.last_error()}).")

    problemi: list[str] = []
    scrivi(f"Prova di MT5: {PROGRAMMI} programmi sullo stesso terminale, {cicli} ordini ciascuno, "
           f"circa {cicli * passo / 60 + 0.5:.0f} minuti")
    b = collega(credenziali, problema)
    saldo = b.saldo()
    scrivi(f"Conto DEMO collegato, «Algo Trading» acceso, saldo {saldo:.2f}")
    if nostre():
        raise RuntimeError("ci sono già posizioni di una prova precedente: chiudile a mano in MT5 e riprova.")
    b.mt5.shutdown()

    ctx = mp.get_context("spawn")                        # ognuno un programma Python a sé, come i bot
    coda, via = ctx.Queue(), ctx.Event()
    processi = [ctx.Process(target=programma, args=(n, credenziali, coda, via, cicli, passo), daemon=True)
                for n in range(1, PROGRAMMI + 1)]
    n5 = PROGRAMMI + 1
    processi.append(ctx.Process(target=quinto, args=(n5, credenziali, coda, via, cicli * passo / 2, 2 * passo),
                                daemon=True))
    esiti, collegati, quinto_ok = {}, 0, False
    try:
        for p in processi:
            p.start()
        scadenza = time.monotonic() + 120                # il tempo per collegarsi
        while len(esiti) < len(processi) and time.monotonic() < scadenza:
            if not via.is_set() and collegati + len(esiti) == PROGRAMMI:
                scrivi(f"{collegati} programmi collegati insieme: si comincia")
                via.set()
                scadenza = time.monotonic() + cicli * passo + 120
            try:
                tipo, n, *resto = coda.get(timeout=0.5)
            except queue.Empty:
                continue
            if tipo == "pronto":
                collegati += 1
            elif tipo == "collegato":
                quinto_ok = True
                scrivi(f"  secondo {resto[0]:.0f}: il quinto programma si è collegato")
            elif tipo == "problema":
                problema(f"programma {n}, secondo {resto[0]:.0f}: {resto[1]}")
            else:
                esiti[n] = resto[0]
                if n <= PROGRAMMI:
                    scrivi(f"  programma {n}: {esiti[n]['aperti']} ordini aperti, {esiti[n]['chiusi']} chiusi")
        for n in range(1, len(processi) + 1):
            if n not in esiti:
                problema(f"programma {n}: non ha finito in tempo")
    finally:
        for p in processi:
            if p.pid is not None:
                p.join(5)
                if p.is_alive():
                    p.terminate()
                    p.join(5)
        b = collega(credenziali, problema)               # le posizioni della prova rimaste aperte si chiudono
        rimaste = nostre()
        for p in rimaste:
            _riprova(lambda: _chiudi(b, p.magic), problema, f"posizione {p.ticket} da chiudere a mano in MT5")
        ancora, saldo_dopo = len(nostre()), b.saldo()
        b.mt5.shutdown()

    def somma(voce):
        return sum(e.get(voce, 0) for e in esiti.values())

    tempi = [t for e in esiti.values() for t in e.get("tempi", [])]
    ordini = [t for e in esiti.values() for t in e.get("ordini", [])]
    attesi = PROGRAMMI * cicli
    scrivi()
    scrivi(f"Ordini aperti:            {somma('aperti')} su {attesi}")
    scrivi(f"Ordini chiusi:            {somma('chiusi')} su {attesi}")
    scrivi(f"Posizioni rimaste aperte: {len(rimaste)}" + (f" (ora {ancora})" if rimaste else ""))
    scrivi(f"Risposte mancate di MT5:  {somma('mancate')} su {3 * somma('letture')}")
    scrivi(f"Posizioni non viste:      {somma('sparite')}")
    scrivi(f"Quinto programma:         {'collegato' if quinto_ok else 'NON collegato'}")
    if ordini:
        scrivi(f"Tempo per un ordine:      {statistics.median(ordini):.2f} s di solito, {max(ordini):.2f} s al massimo")
    if tempi:
        scrivi(f"Tempo per una lettura:    {statistics.median(tempi):.2f} s di solito, {max(tempi):.2f} s al massimo")
    scrivi(f"Costo della prova:        {saldo - saldo_dopo:.2f} sul conto demo")
    bene = (somma("aperti") == somma("chiusi") == attesi and not rimaste and quinto_ok and not problemi)
    scrivi()
    scrivi("ESITO: VA BENE" if bene else f"ESITO: DA GUARDARE INSIEME ({len(problemi)} problemi)")
    scrivi(f"Mandami questo file: {file_esito}")
    return bene


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Uso: python -m bot.prova_mt5 <file delle credenziali>")
        return 2
    try:
        return 0 if prova(argv[0]) else 1
    except (RuntimeError, OSError, ValueError) as e:
        print(f"LA PROVA NON È PARTITA O SI È FERMATA: {e}")
        print("Se era già cominciata, controlla in MT5 che non siano rimaste posizioni con il commento «prova».")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
