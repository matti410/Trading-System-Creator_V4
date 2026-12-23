"""
I bot attivi sullo stesso conto (docs/104_PROPOSTA_PIU_BOT.md §2.1, §2.3): ogni bot tiene un file in una cartella comune.

    attivi = Attivi(r"C:\\bot\\attivi", esp)     # una cartella comune per conto, scritta nel CONFIG del .bat
    attivi.entra()                              # all'avvio: scrive il file; si ferma se il bot o una sua strategia c'è già
    attivi.aggiorna()                           # a ogni giro: riscrive il file se è passato un minuto
    n = len(attivi.nomi())                      # quanti bot attivi, il suo compreso: capitale del bot = saldo ÷ n
    attivi.esci()                               # alla chiusura: toglie il file

- Il file è <cartella>/<nome della cartella esportata>.json (ora, magic, simboli, timeframe), scritto in modo atomico
  (prima .tmp, poi rinominato). Un bot è attivo se il suo file ha la data degli ultimi 5 minuti: dopo un crash scade da
  solo. Per contare si guarda solo la data, senza aprire i file (aprendoli, Windows a volte rifiuta la scrittura).
- Il lucchetto <nome>.lock (decisione 2 del 23/12): Windows lo tiene chiuso finché il programma vive e lo apre da solo
  se va in crash. La stessa cartella esportata avviata due volte: il secondo bot non parte.
- Stesso magic in due bot: il secondo non parte (due bot gestirebbero le stesse posizioni).
"""
from __future__ import annotations

import json
import os
import time

import pandas as pd

OGNI = 60                                # secondi fra una scrittura e l'altra
SCADENZA = 300                           # un file più vecchio di così non conta


class BotDoppio(RuntimeError):
    """Questo bot, o una sua strategia, è già in un altro bot attivo: il bot non parte."""


def _insisti(azione):
    """Un file occupato per un attimo da un altro bot: si riprova per circa mezzo secondo."""
    for _ in range(50):
        try:
            return azione()
        except PermissionError:
            time.sleep(0.01)
    return azione()


class Attivi:
    """Vedi la testa del file. `orologio` = la funzione che dà l'ora UTC (i collaudi usano la loro)."""

    def __init__(self, cartella: str, esp, orologio=None):
        self.cartella = str(cartella)
        self.nome = os.path.basename(os.path.normpath(esp.cartella))
        self.dati = {"magic": [s.magic for s in esp.strategie], "simboli": list(esp.simboli),
                     "timeframe": esp.timeframe}
        self.orologio = orologio or (lambda: pd.Timestamp.now(tz="UTC"))
        self.scritto = None                  # l'ora dell'ultima scrittura
        self.lucchetto = None
        self.uscito = False

    def _f(self, nome: str, fine: str = ".json") -> str:
        return os.path.join(self.cartella, nome + fine)

    # ------------------------------------------------------------ il file
    def _scrivi(self) -> None:
        ora = self.orologio()
        self.scritto = ora
        os.makedirs(self.cartella, exist_ok=True)
        tmp = self._f(self.nome, ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"ora": ora.isoformat(), **self.dati}, f, ensure_ascii=False, indent=1)
        os.utime(tmp, ns=(ora.value, ora.value))        # la data del file è l'ora scritta dentro
        _insisti(lambda: os.replace(tmp, self._f(self.nome)))

    def aggiorna(self) -> None:
        """Riscrive il file se è passato un minuto. Se non riesce alza l'errore; ci riprova dopo un altro minuto."""
        if not self.uscito and (self.scritto is None or (self.orologio() - self.scritto).total_seconds() >= OGNI):
            self._scrivi()

    def _eta(self) -> dict[str, float]:
        """{nome: secondi dall'ultima scrittura} degli altri bot attivi."""
        adesso, out = self.orologio().value, {}
        for f in os.listdir(self.cartella):
            nome, fine = os.path.splitext(f)
            if fine != ".json" or nome == self.nome:
                continue
            try:
                eta = (adesso - os.stat(self._f(nome)).st_mtime_ns) / 1e9
            except FileNotFoundError:                    # quel bot si è chiuso proprio adesso
                continue
            if eta <= SCADENZA:
                out[nome] = eta
        return out

    def nomi(self) -> list[str]:
        """I bot attivi, questo compreso (sempre). Alza un errore se la cartella comune non si legge."""
        return sorted([self.nome, *self._eta()])

    # ------------------------------------------------------------ l'avvio e la chiusura
    def _chiudi_lucchetto(self) -> None:
        import msvcrt
        os.makedirs(self.cartella, exist_ok=True)
        f = open(self._f(self.nome, ".lock"), "a+")
        try:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            f.close()
            raise BotDoppio(f"«{self.nome}» è già avviato in un'altra finestra: chiudi questa.") from None
        self.lucchetto = f

    def entra(self) -> None:
        """All'avvio. Prima scrive il file e poi guarda gli altri: due bot avviati insieme si vedono."""
        self._chiudi_lucchetto()
        self._scrivi()
        for nome, eta in self._eta().items():
            try:
                with _insisti(lambda: open(self._f(nome), encoding="utf-8")) as f:
                    altri = json.load(f)["magic"]
            except FileNotFoundError:
                continue
            comuni = [m for m in self.dati["magic"] if m in altri]
            if comuni:
                self.esci()
                raise BotDoppio(f"la strategia con magic {', '.join(map(str, comuni))} è già nel bot «{nome}», attivo "
                                f"{max(eta, 0):.0f} secondi fa. Se quel bot è fermo, riprova fra 5 minuti.")

    def esci(self) -> None:
        """Toglie il file e apre il lucchetto. Non fa niente se il bot non era entrato (il file è di un altro)."""
        self.uscito = True
        if self.lucchetto is None:
            return
        lucchetto, self.lucchetto = self.lucchetto, None
        for azione in (lambda: os.remove(self._f(self.nome)), lucchetto.close,
                       lambda: os.remove(self._f(self.nome, ".lock"))):
            try:
                _insisti(azione)
            except OSError:                              # se resta, il file scade da solo dopo 5 minuti
                pass
