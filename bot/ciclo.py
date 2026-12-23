"""
Il ciclo del bot (docs/103 §4).

    bot = Bot(esp, broker, log, attivi)   # esp = bot.esportazione.leggi(cartella), broker = BrokerMT5 o BrokerFinto,
                                      # attivi = bot.attivi.Attivi (i bot sullo stesso conto)
    bot.avvio()                       # stato dalle posizioni aperte, casi ML recuperati, posizioni scadute chiuse
    bot.giro()                        # ogni secondo: per ogni simbolo con una barra nuova, barra_nuova(simbolo, t)

A ogni barra nuova k di un simbolo (appena c'è il suo primo prezzo, la barra j = k − 1 è chiusa), quello che il motore
fa all'Open di k: scarica la finestra (dal lunedì 00:00 UTC con le barre di riscaldamento misurate dalla cella 10),
calcola i segnali di j con le funzioni della ricerca (bot/segnali.py), chiude le posizioni arrivate a N barre, apre
quelle dei segnali con i lotti del MM e lo stop di emergenza sull'ordine, scrive il registro dei trade arrivati a N
barre. Una volta a ogni barra, mai a intervalli fissi.

Più bot sullo stesso conto (docs/104): a ogni ingresso i lotti e il tetto della leva si calcolano sul capitale del bot =
saldo del conto ÷ bot attivi, riletti in quel momento. Le posizioni già aperte non si ridimensionano.

Il codice (decisione 7 di Mattia, 19/12 e 23/12): il bot non parte se, rispetto al commit dell'esportazione, è cambiato
qualcosa fuori da bot/, docs/, dai file .ipynb e dai collaudi (test_*.py e suite_rapida.py); git diff, modifiche non
salvate comprese.

Un ingresso non avviene solo se il lotto è sotto il minimo, se il margine libero non basta o se il broker rifiuta
l'ordine 3 volte nella stessa barra (decisione 6): riga [SKIP] nel log e riga nel registro (§6).

Se il lavoro di una barra si ferma per un errore, la barra non si salta: si riprova al giro dopo, finché riesce o finché
arriva la barra successiva del simbolo; ogni tentativo fallito ha la sua riga [ERRORE]. Il rifacimento non apre e non
chiude due volte: quello che la barra ha già deciso e fatto (casi ML, posizioni chiuse dallo stop, ordini) resta in
`in_corso` e non si rifà.
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import time

import numpy as np
import pandas as pd

from engine.profili import imposta_mercato, specifiche

from . import lotti as lotti_mod
from . import registro
from .attivi import Attivi
from .decisioni import Apri, Chiudi, PosizioneBot, barre_da, decidi
from .segnali import Calcolo, FinestraML, inizio_finestra, pezzo_cambio, segnale, simbolo_del_cambio

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TENTATIVI_ORDINE = 3                     # decisione 6
FILE_ATTESA = "registro_in_attesa.json"
FILE_CASI = "casi_ml.csv"
COLONNE_CASI = ["data", "simbolo", "trigger", "lato", "probabilita"]
TENERE_CASI = 4 * 500                    # i casi ML tenuti in memoria (ne bastano 500 per il percentile)
# decisione 7: quello che può cambiare senza fermare il bot (percorsi di git)
ESCLUSI = (":(exclude)bot", ":(exclude)docs", ":(exclude)*.ipynb", ":(exclude,glob)test_*.py",
           ":(exclude)suite_rapida.py")


# ------------------------------------------------------------------ il log
class Log:
    """Il log con i prefissi del vecchio template; un file al giorno in <cartella>/log/AAAAMMGG.log."""

    def __init__(self, cartella: str | None, stampa: bool = True, orologio=None):
        self.cartella = None if cartella is None else os.path.join(cartella, "log")
        self.stampa = stampa
        self.orologio = orologio or (lambda: pd.Timestamp.now(tz="UTC"))
        self.righe: list[str] = []

    def __call__(self, prefisso: str, testo: str) -> None:
        ora = self.orologio()
        riga = f"{ora:%Y-%m-%d %H:%M:%S} UTC [{prefisso}] {testo}"
        self.righe.append(riga)
        if len(self.righe) > 5000:
            del self.righe[:1000]
        if self.stampa:
            print(riga, flush=True)
        if self.cartella:
            os.makedirs(self.cartella, exist_ok=True)
            with open(os.path.join(self.cartella, f"{ora:%Y%m%d}.log"), "a", encoding="utf-8") as f:
                f.write(riga + "\n")


# ------------------------------------------------------------------ il codice (decisione 7)
class CodiceDiverso(RuntimeError):
    """Il codice del repo non è quello dell'esportazione: il bot non parte."""


def file_cambiati(commit: str, radice: str = RADICE) -> list[str]:
    """I file del repo cambiati rispetto a `commit` fuori da bot/, docs/, dai .ipynb e dai collaudi (ESCLUSI), modifiche
    non salvate comprese (git diff <commit>). Si ferma se git non c'è o non conosce il commit."""
    if not commit or commit == "sconosciuto":
        raise CodiceDiverso("l'esportazione non dice il commit del codice (la cella 10 girava senza git): "
                            "rifai l'esportazione da una copia del repo con git.")
    comando = ["git", "diff", "--name-only", commit, "--", ".", *ESCLUSI]
    try:
        r = subprocess.run(comando, cwd=radice, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        raise CodiceDiverso(f"git non risponde ({e}): il bot non può controllare il codice.") from e
    if r.returncode != 0:
        raise CodiceDiverso(f"git non conosce il commit {commit} ({r.stderr.strip()}): fai «git fetch» e "
                            f"«git checkout {commit}».")
    return [x.strip() for x in r.stdout.splitlines() if x.strip()]


def controlla_codice(commit: str, radice: str = RADICE) -> None:
    cambiati = file_cambiati(commit, radice)
    if cambiati:
        elenco = ", ".join(cambiati[:20]) + (f" e altri {len(cambiati) - 20}" if len(cambiati) > 20 else "")
        raise CodiceDiverso(f"rispetto al commit {commit} dell'esportazione sono cambiati {len(cambiati)} file fuori da "
                            f"bot/, docs/, dai notebook e dai collaudi: {elenco}. Il bot non parte: porta il repo a quel "
                            f"commit "
                            f"(«git checkout {commit}», guida docs/103_GUIDA_VM_BOT.md) o rifai l'esportazione.")


def avviso_non_salvati(radice: str = RADICE) -> str | None:
    """La cella 10: l'avviso se sul PC ci sono modifiche non salvate (non in un commit) fuori da bot/, docs/, dai
    notebook e dai collaudi, con la regola della decisione 7; None se non ce ne sono (o se git non risponde)."""
    try:
        cambiati = file_cambiati("HEAD", radice)
    except CodiceDiverso:
        return None
    if not cambiati:
        return None
    elenco = ", ".join(cambiati[:20]) + (f" e altri {len(cambiati) - 20}" if len(cambiati) > 20 else "")
    return (f"Sul PC ci sono modifiche non salvate in un commit fuori da bot/, docs/, dai notebook e dai collaudi: "
            f"{elenco}. "
            "L'esportazione porta il commit di adesso, ma è stata calcolata con il codice modificato: sulla VM, al "
            "commit, il bot può dare segnali diversi. Salva le modifiche in un commit (o annullale) e rifai "
            "l'esportazione.")


def commit_qui(radice: str = RADICE) -> str:
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=radice, capture_output=True, text=True, timeout=10)
        return r.stdout.strip() or "sconosciuto"
    except (OSError, subprocess.SubprocessError):
        return "sconosciuto"


# ------------------------------------------------------------------ il commento dell'ordine
def commento(numero: int, barra_ingresso) -> str:
    """«<numero>|<AAAAMMGGhhmm>»: la strategia e la barra d'ingresso in UTC (per ricostruire lo stato al riavvio)."""
    return f"{int(numero)}|{pd.Timestamp(barra_ingresso):%Y%m%d%H%M}"


def leggi_commento(testo: str):
    """(numero, barra d'ingresso) dal commento; None se il broker l'ha cambiato."""
    try:
        n, t = str(testo).split("|")
        return int(n), pd.Timestamp(pd.to_datetime(t, format="%Y%m%d%H%M"), tz="UTC")
    except (ValueError, TypeError):
        return None


def _p(x: float) -> str:
    return f"{100.0 * float(x):.4f}%"


# ------------------------------------------------------------------ il bot
class Bot:
    """Vedi la testa del file. `attivi` = i bot attivi sullo stesso conto (bot/attivi.py). `calcolo` = la funzione (simbolo, t_k) -> Calcolo; None = la finestra scaricata dal
    broker a ogni barra (il bot vero). I collaudi la cambiano (bot/collaudo.py)."""

    def __init__(self, esp, broker, log: Log, attivi: Attivi, calcolo=None, controlla=True):
        self.esp, self.broker, self.log, self.attivi = esp, broker, log, attivi
        self.cartella = esp.cartella
        self.calcolo = calcolo or self._calcolo_finestra
        self.controlla = controlla
        self.ultima: dict = {m: None for m in esp.simboli}
        self.in_corso: dict = {m: None for m in esp.simboli}    # la barra in lavoro di ogni simbolo (se si riprova)
        self.note: dict[int, PosizioneBot] = {}         # ticket -> posizione aperta del bot
        self.nozionale: dict[int, float] = {}            # ticket -> nozionale in dollari all'ingresso
        self.attesa: list[dict] = []                     # i trade che aspettano la riga del registro
        self.ml: dict = {}                               # "long"/"short" -> FinestraML
        self.spec = {m: specifiche(m, esp.profilo) for m in esp.simboli}
        self.per_magic = esp.per_magic()
        self.per_numero = esp.per_numero()

    # ------------------------------------------------------------ percorsi
    def _f(self, nome: str) -> str:
        return os.path.join(self.cartella, nome)

    def _salva_attesa(self) -> None:
        dati = [{**a, **{k: (None if a[k] is None else pd.Timestamp(a[k]).isoformat())
                         for k in ("barra_ingresso",)}} for a in self.attesa]
        with open(self._f(FILE_ATTESA) + ".tmp", "w", encoding="utf-8") as f:
            json.dump(dati, f, ensure_ascii=False, indent=1)
        os.replace(self._f(FILE_ATTESA) + ".tmp", self._f(FILE_ATTESA))

    def _leggi_attesa(self) -> list[dict]:
        if not os.path.exists(self._f(FILE_ATTESA)):
            return []
        with open(self._f(FILE_ATTESA), encoding="utf-8") as f:
            dati = json.load(f)
        return [{**a, "barra_ingresso": pd.Timestamp(a["barra_ingresso"])} for a in dati]

    # ------------------------------------------------------------ il capitale del bot
    def _capitale(self) -> tuple[float, str]:
        """(capitale del bot, il testo per il log): saldo del conto ÷ bot attivi, letti adesso (docs/104 §2.2)."""
        saldo, nomi = self.broker.saldo(), self.attivi.nomi()
        capitale = saldo / len(nomi)
        return capitale, (f"saldo {saldo:.2f} $, {len(nomi)} bot {'attivo' if len(nomi) == 1 else 'attivi'}, capitale "
                          f"del bot {capitale:.2f} $")

    # ------------------------------------------------------------ la finestra
    def _barre_fino_a(self, simbolo: str, t_k, barre_prima: int | None) -> pd.DataFrame:
        """Le barre del simbolo fino alla barra t_k compresa, con almeno `barre_prima` barre prima di t_k (None = dall'
        inizio dei dati della ricerca): la finestra parte dal lunedì di inizio_finestra."""
        t_k = pd.Timestamp(t_k)
        if barre_prima is None:
            raw = self.broker.barre(simbolo, self.esp.inizio_dati)
            raw = raw[raw.index <= t_k]
        else:
            passo = pd.Timedelta(minutes=self.esp.minuti)
            indietro = passo * int(barre_prima) * 1.6 + pd.Timedelta(days=10)
            for _ in range(4):
                raw = self.broker.barre(simbolo, t_k - indietro)
                raw = raw[raw.index <= t_k]
                if len(raw) and raw.index[-1] == t_k and len(raw) - 1 - int(barre_prima) >= 0:
                    break
                indietro = indietro * 2
            if not len(raw) or raw.index[-1] != t_k:
                raise RuntimeError(f"{simbolo}: il broker non dà la barra {t_k:%d/%m/%Y %H:%M} UTC.")
            da = inizio_finestra(raw.index, len(raw) - 1, int(barre_prima))
            raw = raw[raw.index >= da]
        if not len(raw) or raw.index[-1] != t_k:
            raise RuntimeError(f"{simbolo}: il broker non dà la barra {t_k:%d/%m/%Y %H:%M} UTC.")
        return raw

    def _calcolo_su(self, simbolo: str, raw: pd.DataFrame) -> Calcolo:
        altro = simbolo_del_cambio(self.esp.profilo, simbolo)
        cambio = None
        if altro is not None:
            cambio = pezzo_cambio(self.broker.barre(altro, raw.index[0] - pd.Timedelta(days=7)), raw)
        return Calcolo(self.esp, simbolo, raw, self._f("dati"), cambio)

    def _calcolo_finestra(self, simbolo: str, t_k) -> Calcolo:
        """Il bot vero: la finestra della barra k scaricata dal broker (barra in corso compresa)."""
        return self._calcolo_su(simbolo, self._barre_fino_a(simbolo, t_k, self.esp.finestra))

    # ------------------------------------------------------------ le posizioni
    def _mie(self, simbolo: str | None = None) -> list:
        return [p for p in self.broker.posizioni() if p.magic in self.per_magic
                and (simbolo is None or p.simbolo == simbolo)]

    def _da_posizione(self, p) -> PosizioneBot:
        sb = self.per_magic[p.magic]
        c = leggi_commento(p.commento)
        if c is not None and c[0] == sb.numero:
            barra = c[1]
        else:                       # commento cambiato dal broker: la barra dall'ora d'apertura
            barra = pd.Timestamp(p.ora).floor(f"{self.esp.minuti}min")
            self.log("STATO", f"ticket {p.ticket}: commento «{p.commento}» non leggibile, barra d'ingresso dall'ora "
                              f"d'apertura: {barra:%d/%m/%Y %H:%M} UTC")
        return PosizioneBot(sb.numero, p.simbolo, int(p.lato), int(p.ticket), barra, float(p.lotti), float(p.prezzo))

    # ------------------------------------------------------------ l'avvio
    def avvio(self) -> None:
        esp, log = self.esp, self.log
        if self.controlla:
            controlla_codice(esp.commit)
        imposta_mercato(esp.profilo)
        self.attivi.aggiorna()
        log("STATO", f"bot al commit {commit_qui()}, esportazione {os.path.basename(esp.cartella)} (ricerca "
                     f"{esp.dati['id_ricerca']}, commit {esp.commit})")
        log("STATO", f"simboli: {', '.join(esp.mt5[m] for m in esp.simboli)} · timeframe {esp.timeframe} · rischio "
                     f"{_p(esp.rischio)} del capitale del bot a trade ({esp.modello_mm}) · finestra "
                     f"{'storico intero' if esp.finestra is None else f'{esp.finestra} barre'}")
        log("STATO", f"{self._capitale()[1]} (attivi: {', '.join(self.attivi.nomi())})")
        for sb in esp.strategie:
            log("STATO", f"strategia {sb.numero} · magic {sb.magic} · {'long' if sb.lato == 1 else 'short'} · "
                         f"{sb.durata} barre · {sb.regole}")
        for nome, info in esp.ml.items():
            fuori = info["tenuti_fuori"]
            log("STATO", f"ML {nome}: {info['avviso']}; {info['addestramento']['casi']} casi di addestramento; "
                         f"{len(fuori)} casi tenuti fuori dal {fuori[0]['data']} al {fuori[-1]['data']}")
        for m in esp.simboli:
            oggi = self.broker.specifiche(m)
            if oggi:
                s = self.spec[m]
                diversi = [f"{k} {s['lotti'][k]} nel profilo, {oggi[k]} oggi" for k in ("minimo", "passo", "massimo")
                           if k in oggi and float(oggi[k]) != float(s["lotti"][k])]
                if "cifre" in oggi and int(oggi["cifre"]) != int(s["cifre"]):
                    diversi.append(f"cifre {s['cifre']} nel profilo, {oggi['cifre']} oggi")
                if diversi:
                    log("STATO", f"{esp.mt5[m]}: {'; '.join(diversi)} (solo da leggere)")
        # lo stato dalle posizioni aperte
        self.attesa = self._leggi_attesa()
        in_attesa = {a.get("ticket") for a in self.attesa}
        for p in self.broker.posizioni():
            if p.magic not in self.per_magic:
                if p.simbolo in esp.simboli:
                    log("STATO", f"ticket {p.ticket} con magic {p.magic}: non è di questa esportazione, non si tocca")
                continue
            pb = self._da_posizione(p)
            self.note[pb.ticket] = pb
            if pb.ticket not in in_attesa:
                self.attesa.append({"numero": pb.numero, "simbolo": pb.simbolo, "barra_ingresso": pb.barra_ingresso,
                                    "ticket": pb.ticket, "esito": "aperto", "spread_ordine_pct": None,
                                    "lotti": pb.lotti})
            log("STATO", f"ritrovata: strategia {pb.numero} su {esp.mt5[pb.simbolo]}, ticket {pb.ticket}, ingresso "
                         f"{pb.barra_ingresso:%d/%m/%Y %H:%M} UTC")
        self._salva_attesa()
        self._recupera_ml()
        # la barra in corso all'avvio: niente ingressi; le posizioni già oltre le N barre si chiudono subito
        for m in esp.simboli:
            t = self.broker.ora_ultima_barra(m)
            self.ultima[m] = t
            mie = [pb for pb in self.note.values() if pb.simbolo == m]
            if not mie or t is None:
                continue
            # il nozionale in dollari delle posizioni ritrovate (il tetto della leva): prezzo d'ingresso × i dollari
            # dell'ultima barra chiusa
            calc = self.calcolo(m, t)
            dollari = float(calc.dollari[max(calc.posizione(t) - 1, 0)])
            for pb in mie:
                self.nozionale[pb.ticket] = pb.lotti * float(self.spec[m]["contratto"]) * pb.prezzo * dollari
            prima = min(pb.barra_ingresso for pb in mie)
            idx = pd.DatetimeIndex(self.broker.barre(m, prima - pd.Timedelta(days=1)).index)
            k = int(idx.searchsorted(t))
            for pb in mie:
                n = barre_da(idx, pb.barra_ingresso, k)
                if n >= self.per_numero[pb.numero].durata:
                    self._chiudi(Chiudi(pb, n), "già oltre le N barre all'avvio")
        log("STATO", f"pronto: {len(self.note)} posizioni aperte del bot; si comincia dalla prossima barra nuova")

    # ------------------------------------------------------------ il ML
    def _recupera_ml(self) -> None:
        """Le finestre dei percentili: i 500 casi tenuti fuori, i casi salvati, poi i casi fino a adesso rifatti."""
        if not self.esp.ml:
            return
        # round_trip: le probabilità rilette al bit (il lettore di base di pandas sbaglia l'ultima cifra)
        salvati = pd.read_csv(self._f(FILE_CASI), dtype={"simbolo": str, "trigger": str, "lato": str},
                              float_precision="round_trip") \
            if os.path.exists(self._f(FILE_CASI)) else pd.DataFrame(columns=COLONNE_CASI)
        for nome, info in self.esp.ml.items():
            f = FinestraML(self.esp.simboli, info["modello"]["trigger"])
            f.aggiungi(info["tenuti_fuori"])
            f.aggiungi(salvati[salvati["lato"] == nome].to_dict("records"))
            self.ml[nome] = f
            da = f.ultima_data()
            nuovi = []
            for m in self.esp.simboli:
                t_now = self.broker.ora_ultima_barra(m)
                if t_now is None or t_now <= da:
                    continue
                calc = self._calcolo_dal(m, da, t_now)
                c = calc.casi_ml(info, da + pd.Timedelta(nanoseconds=1))
                c = c[pd.DatetimeIndex(c["data"]) < t_now]
                nuovi += [{"data": d, "simbolo": m, "trigger": t, "lato": nome, "probabilita": p}
                          for d, t, p in zip(c["data"], c["trigger"], c["probabilita"])]
            ordine = {s: i for i, s in enumerate(self.esp.simboli)}
            ordine_t = {t: i for i, t in enumerate(info["modello"]["trigger"])}
            nuovi.sort(key=lambda r: (pd.Timestamp(r["data"]), ordine[r["simbolo"]], ordine_t[r["trigger"]]))
            f.aggiungi(nuovi)
            self._salva_casi(nuovi)
            f.taglia(TENERE_CASI)
            self.log("STATO", f"ML {nome}: {len(nuovi)} casi recuperati dal {da:%d/%m/%Y %H:%M} UTC a adesso")

    def _calcolo_dal(self, simbolo: str, da, t_now) -> Calcolo:
        """La finestra che copre i casi dalla barra dopo `da` alla barra t_now (il recupero all'avvio)."""
        if self.esp.finestra is None:
            return self._calcolo_su(simbolo, self._barre_fino_a(simbolo, t_now, None))
        passo = pd.Timedelta(minutes=self.esp.minuti)
        raw = self.broker.barre(simbolo, pd.Timestamp(da) - passo * int(self.esp.finestra) * 1.6 - pd.Timedelta(days=10))
        raw = raw[raw.index <= pd.Timestamp(t_now)]
        k0 = int(pd.DatetimeIndex(raw.index).searchsorted(pd.Timestamp(da), side="right")) + 1
        k0 = min(k0, len(raw) - 1)
        return self._calcolo_su(simbolo, raw[raw.index >= inizio_finestra(raw.index, k0, int(self.esp.finestra))])

    def _salva_casi(self, righe: list[dict]) -> None:
        if not righe:
            return
        nuovo = not os.path.exists(self._f(FILE_CASI))
        with open(self._f(FILE_CASI), "a", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=COLONNE_CASI)
            if nuovo:
                w.writeheader()
            for r in righe:
                w.writerow({**r, "data": pd.Timestamp(r["data"]).isoformat(), "probabilita": repr(float(r["probabilita"]))})

    def _ml_alla_barra(self, calc: Calcolo, t_j) -> tuple[dict, list]:
        """({lato: casi del simbolo alla barra j con il percentile}, le righe da salvare in casi_ml.csv): prima si
        calcola tutto, poi i casi entrano nelle finestre dei lati (un errore a metà non lascia casi a metà)."""
        out, nuove = {}, {}
        for nome, info in self.esp.ml.items():
            c = calc.casi_ml(info, t_j, t_j)
            f = self.ml[nome]
            c["percentile"] = [f.percentile(p, d) for p, d in zip(c["probabilita"], c["data"])]
            out[nome] = c
            nuove[nome] = [{"data": d, "simbolo": calc.simbolo, "trigger": t, "lato": nome, "probabilita": p}
                           for d, t, p in zip(c["data"], c["trigger"], c["probabilita"])]
        for nome, righe in nuove.items():
            self.ml[nome].aggiungi(righe)
            self.ml[nome].taglia(TENERE_CASI)
        return out, [r for righe in nuove.values() for r in righe]

    # ------------------------------------------------------------ il giro
    def giro(self) -> int:
        """Una passata su tutti i simboli: lavora quelli con una barra nuova, e rifà quelli con la barra rimasta a metà
        per un errore (finché riesce o finché arriva la barra dopo). Ritorna quante barre ha finito."""
        fatte = 0
        for m in self.esp.simboli:
            nome = self.esp.mt5[m]
            try:
                self.attivi.aggiorna()
            except OSError as e:
                self.log("ERRORE", f"file dei bot attivi non scritto ({e}); si riprova fra un minuto")
            try:
                t = self.broker.ora_ultima_barra(m)
            except Exception as e:                     # il broker non risponde: si riprova al giro dopo
                self.log("ERRORE", f"{nome}: ora dell'ultima barra non letta ({e})")
                continue
            lavoro = self.in_corso[m]
            if lavoro is not None and t is not None and t > lavoro["t"]:
                self.log("ERRORE", f"{nome}, barra {lavoro['t']:%d/%m/%Y %H:%M} UTC: lasciata dopo "
                                   f"{lavoro['tentativi']} tentativi, è arrivata la barra dopo")
                self.in_corso[m] = lavoro = None
            if lavoro is None and (t is None or (self.ultima[m] is not None and t <= self.ultima[m])):
                continue
            if lavoro is not None and (t is None or t < lavoro["t"]):
                continue
            self.ultima[m] = t
            try:
                self.barra_nuova(m, t)
                fatte += 1
            except Exception as e:
                lavoro = self.in_corso[m]
                lavoro["tentativi"] += 1
                self.log("ERRORE", f"{nome}, barra {t:%d/%m/%Y %H:%M} UTC, tentativo {lavoro['tentativi']}: "
                                   f"{type(e).__name__}: {e}; si riprova al giro dopo")
        return fatte

    def _chiudi(self, azione: Chiudi, perche: str = "") -> None:
        pb = azione.posizione
        vera = next((p for p in self.broker.posizioni() if p.ticket == pb.ticket), None)
        if vera is None:
            self.note.pop(pb.ticket, None)
            return
        e = self.broker.chiudi(vera)
        nome = self.esp.mt5[pb.simbolo]
        if e.ok:
            self.log("EXIT", f"strategia {pb.numero} · {nome} · ticket {pb.ticket} chiuso a {e.prezzo} dopo "
                             f"{azione.barre} barre{(' (' + perche + ')') if perche else ''}")
            self.note.pop(pb.ticket, None)
            self.nozionale.pop(pb.ticket, None)
        else:
            self.log("ERRORE", f"strategia {pb.numero} · {nome} · ticket {pb.ticket}: chiusura non riuscita "
                               f"({e.messaggio}); si riprova alla prossima barra")

    def barra_nuova(self, simbolo: str, t_k) -> None:
        """Il lavoro della barra k del simbolo (testa del file). Quello che è già deciso e fatto sta in
        self.in_corso[simbolo] finché la barra non è finita: un nuovo tentativo sulla stessa barra non lo rifà."""
        t0 = time.perf_counter()
        esp, nome = self.esp, self.esp.mt5[simbolo]
        t_k = pd.Timestamp(t_k)
        lavoro = self.in_corso[simbolo]
        if lavoro is None or lavoro["t"] != t_k:
            lavoro = self.in_corso[simbolo] = {"t": t_k, "tentativi": 0, "a_fine_j": set(), "ml": None,
                                               "casi_da_salvare": [], "azioni": None, "fatte": set()}
        calc = self.calcolo(simbolo, t_k)
        k = calc.posizione(t_k)
        if k < 1:
            raise RuntimeError(f"la barra {t_k:%d/%m/%Y %H:%M} UTC non è nella finestra")
        t_j = calc.indice[k - 1]
        # le posizioni del simbolo: quelle sparite sono state chiuse dal broker (lo stop)
        vere = {p.ticket: p for p in self._mie(simbolo)}
        a_fine_j = lavoro["a_fine_j"]
        for ticket, pb in list(self.note.items()):
            if pb.simbolo != simbolo or ticket in vere:
                continue
            ch = self.broker.chiusura(ticket)
            if ch is not None and pd.Timestamp(ch.ora_uscita) >= t_k:
                a_fine_j.add(pb.numero)               # chiusa dopo l'inizio di k: alla fine di j c'era
            self.log("SL", f"strategia {pb.numero} · {nome} · ticket {ticket} chiuso dal broker"
                           + (f" a {ch.prezzo_uscita} ({ch.ora_uscita:%d/%m/%Y %H:%M:%S} UTC)" if ch else ""))
            self.note.pop(ticket, None)
            self.nozionale.pop(ticket, None)
        for ticket, p in vere.items():
            if ticket not in self.note:                # aperta da un'altra sessione del bot (riavvio): si tiene
                self.note[ticket] = self._da_posizione(p)
        aperte = [pb for pb in self.note.values() if pb.simbolo == simbolo]
        # i casi ML della barra j: una volta sola per barra
        if esp.ml and lavoro["ml"] is None:
            lavoro["ml"], lavoro["casi_da_salvare"] = self._ml_alla_barra(calc, t_j)
        if lavoro["casi_da_salvare"]:
            self._salva_casi(lavoro["casi_da_salvare"])
            lavoro["casi_da_salvare"] = []
        # i segnali della barra j e le decisioni: una volta sola per barra
        if lavoro["azioni"] is None:
            ml = lavoro["ml"] or {}
            segnali = {}
            for sb in esp.strategie:
                ml_si = None
                if sb.ml:
                    c = ml["long" if sb.lato == 1 else "short"]
                    ml_si = bool((np.asarray(c["percentile"], dtype=float) >= sb.soglia_ml).any()) if len(c) else False
                s = segnale(calc, sb, t_k, ml_si)
                segnali[sb.numero] = s
                if s is not None:
                    self.log("SEGNALE", f"strategia {sb.numero} · {nome} · barra {t_j:%d/%m/%Y %H:%M} UTC · stop "
                                        f"{_p(s.frazione_stop)} · Close {s.close}")
            lavoro["azioni"] = decidi(aperte, a_fine_j, segnali, {sb.numero: sb.durata for sb in esp.strategie},
                                      calc.indice, k)
        # le chiusure, poi gli ingressi: ognuno una volta sola
        azioni, fatte = lavoro["azioni"], lavoro["fatte"]
        for i in [i for i, a in enumerate(azioni) if isinstance(a, Chiudi)] + \
                 [i for i, a in enumerate(azioni) if isinstance(a, Apri)]:
            if i in fatte:
                continue
            if isinstance(azioni[i], Chiudi):
                self._chiudi(azioni[i])
            else:
                self._apri(azioni[i], simbolo, t_k)
            fatte.add(i)
        self._registra(calc, simbolo, k)
        self.in_corso[simbolo] = None
        self.log("LOOP", f"{nome} barra {t_k:%d/%m/%Y %H:%M} UTC · calcolo {time.perf_counter() - t0:.1f} s · "
                         f"{len([p for p in self.note.values() if p.simbolo == simbolo])} posizioni aperte")

    def _apri(self, a: Apri, simbolo: str, t_k) -> None:
        sb, s = self.per_numero[a.numero], a.segnale
        nome = self.esp.mt5[simbolo]
        t_k = pd.Timestamp(t_k)
        # un tentativo di prima si è fermato dopo l'ordine: l'ingresso di questa barra c'è già, non si rifà
        if any(int(x["numero"]) == sb.numero and x["simbolo"] == simbolo and pd.Timestamp(x["barra_ingresso"]) == t_k
               for x in self.attesa):
            return
        gia = next((p for p in self._mie(simbolo) if p.magic == sb.magic
                    and leggi_commento(p.commento) == (sb.numero, t_k)), None)
        capitale, conto = self._capitale()
        aperto = float(sum(self.nozionale.values()))
        lt, esito, d = lotti_mod.lotti(capitale, self.esp.rischio, s, self.spec[simbolo], self.esp.modello_mm,
                                       self.esp.leva[simbolo], aperto)
        bid, ask = self.broker.prezzo(simbolo)
        spread = (ask - bid) / ((ask + bid) / 2.0) if ask and bid else None
        att = {"numero": sb.numero, "simbolo": simbolo, "barra_ingresso": pd.Timestamp(t_k), "ticket": None,
               "esito": esito, "spread_ordine_pct": None if spread is None else spread * 100.0, "lotti": lt,
               "capitale": capitale}
        if gia is not None:
            pb = self._da_posizione(gia)
            self.note[pb.ticket] = pb
            self.nozionale[pb.ticket] = pb.lotti * d["nozionale_lotto"]
            self.attesa.append({**att, "ticket": pb.ticket, "lotti": pb.lotti, "spread_ordine_pct": None,
                                "capitale": None})
            self._salva_attesa()
            self.log("STATO", f"strategia {sb.numero} · {nome}: l'ingresso di questa barra c'è già (ticket "
                              f"{pb.ticket}), non si rifà")
            return
        if lotti_mod.saltato(esito):
            self.log("SKIP", f"strategia {sb.numero} · {nome}: {esito} ({conto}, rischio "
                             f"{d['rischio_pips']:.1f} pips, lotti {lt})")
            self.attesa.append(att)
            self._salva_attesa()
            return
        serve, libero = self.broker.margine(simbolo, sb.lato, lt), self.broker.margine_libero()
        if serve > libero:
            att["esito"] = "saltato: margine libero insufficiente"
            self.log("SKIP", f"strategia {sb.numero} · {nome}: margine {serve:.2f} oltre il libero {libero:.2f} "
                             f"({conto})")
            self.attesa.append(att)
            self._salva_attesa()
            return
        e = None
        for prova in range(TENTATIVI_ORDINE):
            e = self.broker.apri(simbolo, sb.lato, lt, s.frazione_stop, sb.magic, commento(sb.numero, t_k))
            if e.ok:
                break
            self.log("ERRORE", f"strategia {sb.numero} · {nome}: ordine rifiutato, tentativo {prova + 1} di "
                               f"{TENTATIVI_ORDINE} ({e.messaggio})")
        if not e.ok:
            att["esito"] = "saltato: ordine rifiutato dal broker"
            self.log("SKIP", f"strategia {sb.numero} · {nome}: ordine rifiutato {TENTATIVI_ORDINE} volte "
                             f"({conto})")
            self.attesa.append(att)
            self._salva_attesa()
            return
        att["ticket"] = int(e.ticket)
        self.note[int(e.ticket)] = PosizioneBot(sb.numero, simbolo, sb.lato, int(e.ticket), pd.Timestamp(t_k), lt,
                                                float(e.prezzo))
        self.nozionale[int(e.ticket)] = lt * d["nozionale_lotto"]
        self.attesa.append(att)
        self._salva_attesa()
        self.log("ENTRY", f"strategia {sb.numero} · {nome} · {'long' if sb.lato == 1 else 'short'} {lt} lotti a "
                          f"{e.prezzo} · stop {e.stop} ({_p(s.frazione_stop)}) · ticket {e.ticket} · {esito} · "
                          f"{conto}")

    def _registra(self, calc: Calcolo, simbolo: str, k: int) -> None:
        """Le righe del registro dei trade del simbolo arrivati a N barre (k − e ≥ N) e già chiusi. Un trade esce
        dall'attesa appena la sua riga è scritta: un errore a metà non fa scrivere due volte la stessa riga."""
        scritte = 0
        aperti = {p.ticket for p in self._mie(simbolo)}
        try:
            for a in list(self.attesa):
                if a["simbolo"] != simbolo:
                    continue
                sb = self.per_numero[int(a["numero"])]
                e = calc.posizione(a["barra_ingresso"])
                if e < 1 or k - e < sb.durata or (a["ticket"] is not None and int(a["ticket"]) in aperti):
                    if e < 1:
                        self.log("ERRORE", f"registro: la barra d'ingresso {a['barra_ingresso']} di {simbolo} non è "
                                           "nella finestra")
                    continue
                teo = registro.teorico(calc, sb, calc.indice[e - 1])
                ch = self.broker.chiusura(int(a["ticket"])) if a["ticket"] is not None else None
                if a["ticket"] is not None and ch is None:
                    continue                              # il broker non ha ancora i deal: alla prossima barra
                riga = registro.riga_trade(sb, simbolo, teo, ch, float(self.spec[simbolo]["contratto"]), a["esito"],
                                           a["spread_ordine_pct"], a["lotti"], a["ticket"], a.get("capitale"))
                registro.aggiungi(self._f(registro.FILE), riga)
                self.attesa.remove(a)
                scritte += 1
                self.log("REGISTRO", f"strategia {sb.numero} · {self.esp.mt5[simbolo]} · netto teorico "
                                     f"{riga['netto_teorico_pct']}% · vero {riga['netto_pct'] or '—'}%")
        finally:
            if scritte:
                self._salva_attesa()


_GESTORI = []                                          # i gestori di Windows restano vivi quanto il programma


def alla_chiusura(azione) -> None:
    """`azione()` quando si chiude la finestra con la X: Windows chiude Python senza fargli eseguire altro, tranne
    questa funzione. Ctrl+C (evento 0) non passa di qui: lo gestisce `avvia`."""
    import ctypes

    @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
    def gestore(evento):
        if evento != 0:
            azione()
        return 0

    _GESTORI.append(gestore)
    ctypes.windll.kernel32.SetConsoleCtrlHandler(gestore, 1)


def avvia(cartella: str, credenziali: str, cartella_attivi: str) -> None:
    """Il bot vero: legge l'esportazione e le credenziali, entra fra i bot attivi, apre MT5, poi un giro al secondo."""
    from .broker_mt5 import BrokerMT5, leggi_credenziali
    from .esportazione import leggi
    esp = leggi(cartella)
    log = Log(cartella)
    attivi = Attivi(cartella_attivi, esp)
    try:
        try:
            if esp.profilo["mercato"]["dati"]["valore"][:3].upper() != "MT5":
                raise RuntimeError(f"il profilo {esp.profilo['profilo']} non è di MetaTrader 5: il broker per questo "
                                   "profilo non c'è ancora.")
            alla_chiusura(attivi.esci)
            attivi.entra()
            bot = Bot(esp, BrokerMT5(leggi_credenziali(credenziali), esp, log), log, attivi)
            bot.avvio()
        except Exception as e:
            log("ERRORE", f"il bot non parte: {e}")
            sys.exit(1)
        log("LOOP", "giro ogni secondo: si lavora a ogni barra nuova di un simbolo")
        while True:
            try:
                bot.giro()
            except Exception as e:                     # mai fermarsi per un errore di una barra
                log("ERRORE", f"{type(e).__name__}: {e}")
            time.sleep(1.0)
    except KeyboardInterrupt:
        log("STATO", "bot fermato con Ctrl+C: le posizioni aperte e i loro stop restano sul broker")
    finally:
        attivi.esci()
