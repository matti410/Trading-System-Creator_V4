# 103 · Proposta: il bot per le strategie della fabbrica (template, conto demo)

**Stato:** proposta del 18/12/2026 per l'incarico `docs/103_INCARICO_BOT.md` (§5). Solo testo, nessun codice. Dopo la
revisione e il via di Mattia: ramo `bot-demo`, codice, collaudi, PR in bozza (§6 dell'incarico).

**Regole che valgono qui:** 20/11 (tutto semplice, una strada sola), 06/12 (nessun pezzo che scarta senza motivo), % al
posto dei bp (i pips solo nel codice), 4 decimali per ATR e %.

**Indice:** §0 In breve · §1 Una voce che non si può fare come è scritta · §2 Cosa si riusa, cosa è nuovo · §3 La
cella 10 · §4 Il ciclo del bot · §5 Il registro dei trade · §6 Nessun pezzo che scarta · §7 I collaudi · §8 Il tempo
di calcolo per barra · §9 La guida per la VM · §10 La bozza del markdown della cella 10 · §11 Domande per Mattia ·
§12 Le ore di lavoro

---

## §0 · In breve

1. La **cella 10** prende i numeri delle strategie e il rischio % (di base quello della cella 8) e scrive una cartella
   `bot_<data>_<numeri>` dentro la ricerca: un file `bot.json` con tutto quello che serve al bot, più la copia del
   profilo. Mattia copia la cartella sulla VM.
2. Il **bot** è un programma solo per tutta la lista (`python -m bot <cartella>`): a ogni barra nuova di un simbolo,
   appena c'è il suo primo prezzo, fa quello che il motore fa all'Open di quella barra: prima chiude le posizioni
   arrivate a N barre, poi apre quelle dei segnali della barra appena chiusa, con lo stop di emergenza sull'ordine.
3. I segnali li calcolano **le stesse funzioni della ricerca** (`Valutatore.segnali` di `engine/fabbrica/valutatore.py`)
   su una finestra di barre scaricata da MT5; i lotti li calcola **la stessa formula del MM** (`engine/
   money_management.py`); i costi teorici **le stesse funzioni dei costi** (`engine/profili.py`, `netti_pips`).
4. Il **registro** (`registro_trade.csv`, solo in aggiunta) mette accanto, trade per trade, il trade teorico del motore
   e quello vero del broker: è la misura per cui si fa il bot.
5. Il **collaudo d'identità** rifà la cassaforte della ricerca di collaudo barra per barra con un broker finto: stessi
   trade del motore, al bit.

Misura già fatta (§8): con una finestra di 6.000 barre M15 i segnali e gli stop delle 7 strategie di collaudo sono
identici al bit a quelli calcolati sullo storico intero, in circa 0,5 secondi per simbolo.

---

## §1 · Una voce che non si può fare come è scritta

L'incarico (§4 punto 2) dice: «il riscaldamento degli indicatori si ricava dalle regole». **Non si può ricavare in modo
esatto**, per due motivi:
- molti indicatori non hanno una memoria finita: RSI, ATR e ADX di TA-Lib sono medie «alla Wilder», in cui ogni barra
  del passato pesa un po' per sempre; il valore calcolato su una finestra si avvicina a quello sullo storico intero ma
  non c'è un numero di barre scritto nelle regole oltre il quale è uguale;
- i blocchi non dichiarano quante barre guardano indietro (i trigger generati, `media(sv, 200)` più il percentile delle
  ultime 500 barre, l'ATR giornaliero a 5 giornate chiuse, il VWAP della giornata, i filtri del catalogo): bisognerebbe
  scrivere a mano il riscaldamento di ogni blocco, e sbagliarne uno cambierebbe i segnali senza che nessuno se ne
  accorga.

**Proposta al suo posto:** il riscaldamento si **misura**, non si ricava. La cella 10 prova finestre di 2.000, 4.000,
8.000, … barre e tiene la più corta con cui segnali e stop di tutte le strategie esportate (e, per una strategia ML, i
casi e le feature del modello) sono **identici al bit** a quelli sullo storico intero, su ogni barra di selezione e
cassaforte. Il numero va in `bot.json`. Una strada sola, uguale per tutte le strategie, e la prova d'identità viene
fatta a ogni esportazione. Domanda 1 in §11.

La misura di oggi lo conferma (§8): con 3.000 barre di riscaldamento le 7 strategie di collaudo sono già identiche al
bit; con meno no.

---

## §2 · Cosa si riusa, cosa è nuovo

**Si riusa, senza cambiarlo:**

| cosa | dove |
|---|---|
| segnali, stop di emergenza, quarantena, ultima barra | `engine/fabbrica/valutatore.py`: `Valutatore.segnali` |
| indicatori della fabbrica | `engine/fabbrica/dati.py`: `indicatori_fabbrica` |
| blocchi e strategie dalla config e dalla scheda | `engine/fabbrica/blocchi.py`: `blocchi_da_config`; `schede.py`: `strategia_da_scheda` |
| il trade teorico di un segnale, da solo | `Valutatore.trade_per_evento` |
| il netto teorico con i costi del profilo | `valutatore.py`: `Costi`, `netti_pips`, `in_atr`; `engine/profili.py`: `costi_profilo` |
| il motore (per il collaudo) | `Valutatore.trade`, `trade_completi` (`motore_veloce._ciclo`) |
| ATR giornaliero noto al segnale | `engine/indicatori.py`: `atr_giornaliero_chiuso` |
| giornata, rollover e quarantena del profilo | `engine/profili.py`: `imposta_mercato`, `specifiche`, `leva_scelta`, `in_dollari` |
| i lotti del MM (rischio fisso, passo, minimo, massimo, tetto della leva) | `engine/money_management.py`: `lotti_rischio_fisso` |
| il ML: casi, feature, addestramento, probabilità, percentile | `engine/fabbrica/ml.py`: `casi`, `feature`, `addestra`, `probabilita`, `percentile_rolling` |
| ora del server → UTC | `engine/broker_tz_diagnostic.py`: `to_utc_index` (come `engine/dati_mt5.py`) |
| formato delle credenziali (`login=`, `password=`, `server=`, `path=`) | `engine/dati_mt5.py`: `connetti` |

**Modifiche additive a file che esistono** (dichiarate; con i valori di prima tutto resta al bit):
- `engine/money_management.py`: `lotti_rischio_fisso(..., aperto=None)`, il nozionale delle posizioni già aperte, che
  la funzione vettoriale `_lotti` accetta già: serve al tetto della leva con più posizioni aperte, come nel MM della
  lista.
- `engine/dati_mt5.py`: `ultime_barre_mt5(nome_mt5, timeframe, da, regola_fuso) -> DataFrame` (le barre da `da` a
  adesso, barra in corso compresa, indice UTC, colonne di `scarica_mt5`), con i tentativi ripetuti del vecchio bot.
- `engine/vetrina_fabbrica.py`: la funzione della cella 10. Notebook: la cella 10 e il suo markdown.

**Nuovo:**

| file | funzioni (firma → cosa restituisce) |
|---|---|
| `engine/fabbrica/esporta.py` | `esporta(r, numeri, rischio=None) -> str` (la cartella scritta) · `finestra_minima(config, strategie, pezzi) -> int` (le barre di riscaldamento, §1) · `riaddestra(config, pezzi, modello) -> dict` (il modello ML su tutto lo storico, D3) · `magic(id_strategia) -> int` |
| `bot/esportazione.py` | `leggi(cartella) -> Esportazione` (profilo, simboli, timeframe, blocchi, strategie, rischio, leva, finestra, modelli ML) |
| `bot/segnali.py` | `inizio_finestra(adesso, finestra, minuti) -> Timestamp` · `segnali(esp, barre: dict) -> dict` ({(numero, simbolo): Segnale(barra, frazione_stop, close, atr, spread_pips)}) · `class FinestraML` (i 500 casi di riferimento per lato: `aggiungi(casi)`, `percentile(prob, barra)`) |
| `bot/decisioni.py` | `decidi(posizioni, segnali, barra_nuova, barre_dopo_ingresso) -> list[Azione]` (Chiudi / Apri), funzione pura, senza broker |
| `bot/lotti.py` | `lotti(saldo, rischio, segnale, specifiche, valore_pip, nozionale_aperto, leva) -> (lotti, esito)` |
| `bot/broker.py` | `class Broker`: il contratto che ogni broker rispetta (sotto) |
| `bot/broker_mt5.py` | `class BrokerMT5(Broker)`: l'unico file che parla con MT5 |
| `bot/broker_finto.py` | `class BrokerFinto(Broker)`: per i collaudi; riempie gli ordini come il motore |
| `bot/registro.py` | `riga_trade(...) -> dict` · `aggiungi(percorso, riga)` |
| `bot/ciclo.py`, `bot/__main__.py` | `avvia(cartella, credenziali)`: il ciclo (§4) |
| `bot/avvia_bot.bat` | il CONFIG in alto (cartella esportata, file delle credenziali, ambiente conda), poi l'avvio |
| `test_bot.py` | i collaudi di §7, nella suite |
| `docs/103_GUIDA_VM_BOT.md` | la guida per la VM (§9) |

**Il contratto del broker** (`bot/broker.py`), scelto dal profilo; adesso solo MT5, Bybit EU con l'incarico separato:
`barre(simbolo, da) -> DataFrame UTC` · `posizioni() -> list[Posizione]` (magic, simbolo, lato, lotti, prezzo, stop,
commento, ticket, ora) · `saldo() -> float` · `margine_libero() -> float` · `margine(simbolo, lato, lotti) -> float` ·
`prezzo(simbolo) -> (bid, ask)` · `apri(simbolo, lato, lotti, stop, magic, commento) -> Esito` · `chiudi(posizione) ->
Esito` · `chiusura(ticket) -> Chiusura` (prezzi, ore, commissione, swap e profitto dei deal). Il resto del bot non sa
quale broker c'è dietro.

---

## §3 · La cella 10 · Esporta per il bot (incarico §4.1)

**Campi:** `numeri` («1, 3, 5» o «tutte», come la cella 8) e `rischio_pct` (vuoto = la percentuale scelta dal Monte
Carlo della cella 8 lanciata con gli stessi numeri; se quella cella non c'è, la cella lo dice e chiede di lanciarla o
di scrivere il rischio). La leva è quella della stessa cella 8.

**Cosa fa, in ordine:**
1. Legge la ricerca aperta, le strategie dei numeri (le stesse della cella 8: entrate in cassaforte) e il riassunto
   `mm/…json` della cella 8.
2. Per ogni strategia ML (D3): riaddestra il modello del suo lato con la stessa config, gli stessi trigger, filtri e
   parametri (`ml.casi`, `ml.feature`, `ml.addestra`), sui casi di ricerca, selezione e cassaforte fino all'ultima
   barra chiusa (i casi senza trade chiuso non contano, come nella ricerca). Il modello va nel file una volta e da lì
   resta fermo.
3. Misura la finestra di riscaldamento (§1) su tutti i simboli.
4. Scrive la cartella `<ricerca>/bot_<AAAAMMGG_HHMM>_<numeri>/` con:
   - `bot.json`: versione; quando; commit del codice; id e impronta della ricerca e della config; profilo; simboli
     (nome intero e nome MT5); timeframe; rischio a trade; leva per simbolo; finestra di riscaldamento; la config dei
     blocchi; per ogni strategia: numero, id, **magic number**, lato, trigger, filtri, uscita (durata in barre, stop
     al percentile), le regole in parole della scheda; per una strategia ML anche il modello riaddestrato, la soglia,
     la finestra di 500 casi, i casi usati, e la riga «il modello riaddestrato non è quello provato in cassaforte»;
   - la copia del profilo della ricerca (`PEPPERSTONE_RAZOR.json`): costi, specifiche, giornata, rollover.
5. Stampa: la cartella scritta, una riga per strategia (numero, regola corta, magic), il rischio, la finestra in barre,
   e per le strategie ML l'avviso del modello riaddestrato.

**Il magic number** viene dall'id della strategia (un numero fisso ricavato dalle prime cifre dell'impronta): la stessa
strategia ha lo stesso magic in ogni esportazione, così una posizione aperta non resta orfana quando si riesporta. La
cella controlla che nella lista non ce ne siano due uguali.

**Come si collauda:** il `bot.json` riletto dà le stesse strategie (stessi id) della scheda; il modello riaddestrato con
i soli casi di ricerca è identico al testo di `ml.json` (prova che la cella 10 usa la stessa strada della cella 6);
il magic è lo stesso a ogni esportazione; la cella si ferma con un messaggio chiaro se un numero non è entrato in
cassaforte o se manca il rischio.

---

## §4 · Il ciclo del bot (incarico §4.2)

### All'avvio
1. Legge la cartella esportata e il file delle credenziali (fuori dal repo, D6; percorso scritto nel CONFIG del `.bat`).
2. Apre MT5 se è chiuso (D4: `mt5.initialize` con percorso, login, password e server, come il vecchio template) e
   controlla di essere sul server del profilo. Login e password non si scrivono mai nel log.
3. Imposta giornata e rollover del profilo (`imposta_mercato`): sono impostazioni globali del motore e senza di loro
   ATR, quarantena e livelli cambierebbero.
4. Scrive nel log il riepilogo: commit del bot e dell'esportazione, simboli, strategie con magic, rischio, finestra,
   e per le ML «modello riaddestrato il …, non è quello provato in cassaforte» (D3). Confronta lotti minimi e passi del
   profilo con quelli che MT5 dà oggi e scrive le differenze (non ferma niente).
5. Ricostruisce lo stato dalle posizioni aperte: il magic dice la strategia, il simbolo è quello della posizione, il
   commento (`<numero>|<AAAAMMGGhhmm>`, la barra d'ingresso in UTC) dice da quale barra contare. Se il broker avesse
   cambiato il commento, la barra si ricava dall'ora d'apertura della posizione. Le posizioni con un magic che
   l'esportazione non conosce si scrivono nel log e non si toccano.
6. Le posizioni già oltre le N barre (il bot era spento) si chiudono subito. Per la barra in corso al momento
   dell'avvio non si apre niente: il bot comincia dalla prossima barra nuova (entrare a metà barra non è il trade del
   motore).

### A ogni barra nuova di un simbolo
Il bot guarda ogni secondo l'ora dell'ultima barra di ogni simbolo. Quando per un simbolo compare una barra nuova (il suo
primo prezzo), la barra prima è chiusa; per il motore adesso è l'Open della barra nuova. Per quel simbolo:
1. **Scarica le barre** dall'inizio della finestra a adesso, barra nuova compresa (`ultime_barre_mt5`, ora del server
   convertita in UTC con la regola del profilo, come la cella 1; fino a 5 tentativi se il download fallisce). La finestra
   parte sempre **da un lunedì alle 00:00 UTC**, il più recente che lascia almeno le barre di riscaldamento misurate:
   così il calcolo del bot è esattamente quello che il collaudo prova (domanda 2).
2. **Calcola i segnali** di ogni strategia con `Valutatore.segnali`, sulla barra appena chiusa: trigger, filtri, né la
   barra del segnale né quella d'ingresso in quarantena (rollover dalle 16:45 alle 18:00 di New York, prima barra dopo
   una pausa), stop noto all'ingresso. È la stessa riga di codice della ricerca: nessuna copia della logica.
3. **Chiude** le posizioni di quel simbolo arrivate a N barre: con k la barra nuova ed e la barra d'ingresso, si chiude
   quando k − e ≥ N, contando le barre come righe dei dati (un weekend non conta), come il motore.
4. **Apre**, per ogni strategia senza posizione su quel simbolo alla fine della barra chiusa e con il segnale: lotti del
   MM (sotto), ordine a mercato, stop di emergenza nell'ordine stesso, commento con strategia e barra d'ingresso.
   Una strategia che a quella barra chiude per tempo non riapre alla stessa barra (come il motore); una posizione
   chiusa dallo stop **durante** la barra chiusa sì (come il motore). Una posizione per strategia e simbolo.
5. **Registra**: per ogni posizione sparita (chiusa dal bot o dallo stop del broker) legge i deal da MT5 e scrive la
   riga del registro (§5).
6. **Log** con i prefissi del vecchio template: `[LOOP]`, `[DATI]`, `[SEGNALE]`, `[ENTRY]`, `[EXIT]`, `[SL]`, `[SKIP]`,
   `[STATO]`, `[REGISTRO]`, `[ERRORE]`. Un file al giorno in `<cartella>/log/`.

Si lavora **una volta a ogni barra**, mai a intervalli fissi: niente ricalcolo ogni 90 secondi con orari mescolati (uno
degli errori del vecchio template).

### Lo stop di emergenza
- Frazione: quella del motore alla barra d'ingresso (`segnali()["sl"]`, il 90° percentile delle escursioni delle
  ultime 500 barre, nota all'Open perché calcolata con un ritardo di una barra).
- Livello: prezzo eseguito × (1 − frazione) per il long, × (1 + frazione) per lo short (domanda 4), arrotondato alle
  **cifre del simbolo** (`cifre` del profilo, uguali a `symbol_info.digits`), mai a 2 decimali fissi.
- Il broker lo tiene sul server: se il bot o la VM si fermano, lo stop resta.

### I lotti (il MM della V4)
- lotti = saldo × rischio ÷ (rischio del trade in pips × valore di un pip per un lotto), arrotondati **per difetto** al
  passo del broker; sotto il lotto minimo il trade salta; sopra il massimo si taglia al massimo; il tetto della leva
  (nozionale di tutte le posizioni aperte ≤ saldo × leva) li abbassa se serve. È `lotti_rischio_fisso` del MM.
- Rischio del trade = distanza dallo stop (frazione × Close della barra del segnale) + i costi noti prima
  dell'ingresso: commissione per lotto dei due lati e spread della barra del segnale (il più alto fra la colonna dei
  dati e lo spread tipico del profilo, `spread_barre`). Nel MM della cella 8 lo spread è quello del trade, che per lo
  short si conosce solo all'uscita: qui si usa quello noto al segnale. Lo swap non entra nel rischio, come nel MM.
- Valore del pip e cambio in dollari dalle specifiche del profilo e dalle barre del simbolo del cambio (`in_dollari`):
  il bot scrive le sue finestre di barre come CSV in `<cartella>/dati/`, con il formato della cella 1, così le funzioni
  dei costi le leggono senza cambiare. Se il cambio di una valuta viene da un simbolo fuori dalla lista (per esempio
  EURUSD per GER40), il bot scarica anche quello.
- Capitale = **saldo** del conto (i trade chiusi), come il MM, che prende i lotti dal capitale dei trade già chiusi
  (domanda 5).

### Le strategie ML
- Il modello è quello riaddestrato dalla cella 10, fermo. Un caso = un evento di un trigger del portafoglio, come nella
  ricerca (`ml.casi`); feature con `ml.feature`; probabilità con `ml.probabilita`.
- Il percentile si calcola fra gli ultimi 500 casi del lato, tutti i simboli insieme, solo di barre precedenti
  (`FinestraML`, con la regola di `percentile_rolling`). I casi si salvano in `<cartella>/casi_ml.csv` (solo in
  aggiunta), così un riavvio non perde la finestra.
- Da quali casi parte la finestra dei 500 è la domanda 3: il modello riaddestrato ha visto tutti i casi fino
  all'esportazione, quindi le sue probabilità su quei casi sono «in-sample».

### Cosa resta diverso dal motore (dichiarato, è quello che il registro misura)
- Prezzi: il motore entra ed esce all'Open della barra (prezzo Bid, spread nei costi); il bot al prezzo vero, 1–3
  secondi dopo l'Open, al Ask per comprare e al Bid per vendere.
- Stop: il motore lo controlla sulle barre Bid; sul broker lo stop di uno short scatta quando l'Ask lo tocca, cioè
  prima di uno spread. Dopo uno stop vero che il motore non avrebbe preso, il bot segue la posizione vera.
- Lotti: il saldo vero al posto di quello simulato; lo spread noto al segnale (sopra).
- ML (caso raro): se un simbolo resta senza prezzi per una o due barre mentre gli altri vanno avanti, un suo caso può
  arrivare dopo i casi di una barra più recente; quei casi non lo vedono nella finestra dei 500. Con pause più lunghe di
  due barre il caso non esiste (la barra d'ingresso è in quarantena). Il collaudo non lo vede, perché rigioca le barre
  in ordine.

---

## §5 · Il registro dei trade (incarico §4.3)

`<cartella>/registro_trade.csv`, solo in aggiunta, una riga per trade chiuso. Colonne:

| gruppo | colonne |
|---|---|
| chi | numero, id_strategia, magic, simbolo, lato, ticket |
| motore (teorico) | barra del segnale, barra e prezzo d'ingresso, barra e prezzo d'uscita, motivo (tempo / stop), netto in % e in ATR con i costi del profilo |
| broker (vero) | ora e prezzo eseguiti d'ingresso e d'uscita, spread all'ordine (Ask − Bid, in %), lotti, commissione, swap e profitto in dollari, netto in % e in ATR |
| confronto | differenza di prezzo all'ingresso e all'uscita (in %), differenza del netto (vero − teorico, in % e in ATR) |

- Il trade teorico è `Valutatore.trade_per_evento` sulla barra del segnale (il trade del motore per quel segnale, da
  solo) e il suo netto `netti_pips` con i costi del profilo (`costi_profilo`: commissione, spread della barra, swap).
- Il netto vero in % = (profitto + commissione + swap) ÷ (lotti × contratto × prezzo d'ingresso × cambio) × 100; in
  ATR = lo stesso in prezzo ÷ l'ATR giornaliero noto al segnale.
- % e ATR a 4 decimali; dollari a 2.
- Un ingresso che non avviene ha la sua riga (motivo: lotto sotto il minimo, margine, ordine rifiutato), con le colonne
  del broker vuote: anche quello è un confronto con il motore.

---

## §6 · Nessun pezzo che scarta (incarico §4.4)

Niente filtri, finestre orarie, blocchi news, controlli di volatilità o altro. Un ingresso non avviene solo se:
1. il lotto del MM è sotto il minimo del broker (anche dopo il tetto della leva);
2. il margine libero non basta (`order_calc_margin` di MT5);
3. il broker rifiuta l'ordine (prezzo cambiato, mercato chiuso, stop troppo vicino): il bot riprova fino a 3 volte
   nella stessa barra, poi rinuncia (domanda 6).

Ogni caso ha la sua riga `[SKIP]` nel log e la sua riga nel registro. La quarantena della barra d'ingresso non è un
pezzo nuovo: è la regola del motore (`barre_utili`) e il bot la applica perché la applica la ricerca.

---

## §7 · I collaudi (incarico §4.5)

Prima di toccare il codice, i riferimenti d'identità fuori dal repo: la fabbrica e il ML restano identici al bit (il bot
e la cella 10 sono solo in aggiunta).

1. **La finestra è lo storico intero.** Su ogni barra di selezione e cassaforte dei 5 simboli della ricerca di collaudo
   (`20261218_2d0fe59ea1c9`, CFD M15), segnali e stop calcolati con la finestra del bot (dal lunedì, §4) identici al bit
   a quelli sullo storico intero. Con la finestra che parte da un lunedì basta un calcolo per settimana, non uno per
   barra: pochi minuti invece di decine di ore.
2. **Lookahead.** Cambiando a caso le barre dopo t (anche la barra in corso, a metà), i segnali e gli stop fino a t
   non cambiano.
3. **Trade identici.** La logica del bot (`segnali`, `decidi`, `lotti`) gira barra per barra sulla cassaforte con il
   `BrokerFinto`, che riempie gli ordini all'Open, chiude allo stop con le regole del motore e non manda nulla a MT5:
   per le 7 strategie e i 5 simboli, ingressi, uscite, lati, prezzi e netto identici a `Valutatore.trade` e
   `trade_completi`.
4. **ML.** Con il modello di `ml.json` (non riaddestrato) e una soglia di prova, i sì/no del bot barra per barra
   identici a `ml.segnali_ml` sulla cassaforte. La ricerca di collaudo non ha strategie ML: il collaudo lavora in
   memoria, senza scrivere nulla nella ricerca.
5. **Lotti.** Per gli stessi ingressi, i lotti del bot sono quelli di `money_management` (passo, minimo, massimo, leva);
   sotto il minimo il trade salta e il log lo dice.
6. **Riavvio.** Con posizioni finte aperte (magic e commento), il bot ricostruisce lo stato, conta le barre giuste e
   chiude all'N-esima.
7. **Registro.** Una riga per trade, solo in aggiunta, con le colonne di §5; il teorico del registro è il trade del
   motore.
8. **Prova breve sul demo**, lanciata da Mattia: qualche ora su M1 con rischio basso, poi si leggono log e registro
   (ingressi all'Open, stop sull'ordine, chiusura all'N-esima barra, righe del registro piene).

Poi la suite completa (`PYTHONIOENCODING=utf-8 python suite_rapida.py --tutte`), perché si toccano due file di
`engine/` (solo in aggiunta).

---

## §8 · Il tempo di calcolo per barra

Misura del 18/12 su questo PC, ricerca di collaudo, EURUSD M15 (173.422 barre dal 2020), 7 strategie, script fuori dal
repo:

| barre usate | indicatori | segnali delle 7 strategie | identici allo storico intero (ultime 3.000 barre) |
|---|---|---|---|
| storico intero | 12,0 s | 4,0 s | — |
| 3.000 (nessun riscaldamento) | 0,28 s | 0,05 s | no: 7 segnali e quasi tutti gli stop diversi |
| 6.000 (3.000 di riscaldamento) | 0,45 s | 0,08 s | sì, al bit |
| 12.000 | 0,80 s | 0,15 s | sì, al bit |
| 25.000 | 1,68 s | 0,29 s | sì, al bit |

- Il tempo dipende dal numero di barre, non dal timeframe. Con 5 simboli e una finestra di 6.000–12.000 barre: circa
  3–5 secondi a barra su questo PC, più il download da MT5 (sotto il secondo).
- **M1 è il caso peggiore**: i blocchi in ore (l'ATR giornaliero a 5 giornate, le medie di 25 ore) chiedono più barre
  di riscaldamento, verso le 25.000 barre: circa 2 secondi per simbolo, 10 secondi per 5 simboli, su una barra da 60
  secondi. Su una VM lenta (il doppio) circa 20 secondi: ancora sotto la barra, ma è il limite da tenere d'occhio. Su
  M15–H1 il margine è largo.
- Lo storico intero a ogni barra non si può usare: 16 secondi per simbolo su M15 diventano minuti su M1.
- Un simbolo si lavora appena arriva la sua barra, senza aspettare gli altri: l'ordine parte 1–3 secondi dopo l'Open.
- Lo scrivo nel log a ogni barra (`[LOOP] calcolo 2,3 s`), così si vede sulla VM vera.

---

## §9 · La guida per la VM (incarico §4.6)

`docs/103_GUIDA_VM_BOT.md`, per un non informatico, un passo per paragrafo, con cosa si deve vedere:
1. Installare Miniconda e creare l'ambiente con le versioni bloccate (TA-Lib 0.8.1, numba 0.68.0, lightgbm 4.7.0, …) e il
   pacchetto MetaTrader5.
2. Installare MT5 di Pepperstone, accedere al conto demo, aggiungere i simboli al «Market Watch», alzare «Barre max nel
   grafico».
3. Clonare il repo e portarlo al commit scritto nel `bot.json` (`git checkout <commit>`).
4. Scrivere il file delle credenziali fuori dal repo (per esempio `C:\bot\credenziali_mt5.txt`), con le quattro righe
   `login=`, `password=`, `server=`, `path=`.
5. Copiare la cartella esportata dalla cella 10 (per esempio in `C:\bot\`) e scrivere i tre percorsi nel CONFIG di
   `bot\avvia_bot.bat`.
6. Avviare con doppio clic sul `.bat`: cosa si legge nel log nei primi minuti.
7. Facoltativo: avvio automatico all'accensione con l'Utilità di pianificazione di Windows.
8. Aggiornare: strategie nuove = nuova cartella dalla cella 10 e nuovo percorso nel `.bat`; codice nuovo = `git pull`
   al commit dell'esportazione. Cosa fare con le posizioni aperte quando si cambia esportazione.
9. Fermare il bot (chiudere la finestra): gli stop restano sul broker.

---

## §10 · La bozza del markdown della cella 10

> ## 10 · Esporta per il bot
>
> **Cosa fa:** prepara una cartella con tutto quello che serve al bot per far girare sul conto demo le strategie che
> scegli, con le stesse regole e lo stesso money management della ricerca.
>
> **Come leggere:** una riga per strategia con il suo magic number (il numero con cui il bot riconosce le sue posizioni
> in MT5), il rischio a trade (per esempio 0,50% del conto) e la cartella scritta. Le strategie ML hanno un modello
> riaddestrato su tutti i dati fino a oggi: non è quello provato in cassaforte.
>
> **Poi:** copia la cartella sulla VM e scrivi il suo percorso nel file `avvia_bot.bat` (guida in
> `docs/103_GUIDA_VM_BOT.md`).

---

## §11 · Domande per Mattia

Ogni domanda con le opzioni e il consiglio (in grassetto).

1. **Il riscaldamento degli indicatori** (§1). A) **misurato dalla cella 10: la finestra più corta che dà segnali e
   stop identici al bit allo storico intero, su selezione e cassaforte**; B) ricavato dalle regole, blocco per blocco:
   non esatto per RSI, ATR e ADX, da scrivere a mano per ogni blocco; C) lo storico intero a ogni barra: esatto ma
   troppo lento su M1 (§8). Consiglio **A**.
2. **Da dove parte la finestra.** A) **dal lunedì 00:00 UTC più recente che lascia il riscaldamento misurato**: il
   collaudo prova esattamente il calcolo del bot, su ogni barra, in pochi minuti; B) le ultime W barre, che scorrono a
   ogni barra: una riga più semplice, ma il collaudo esatto chiederebbe un calcolo per barra (decine di ore) e si
   farebbe a campione. Consiglio **A**.
3. **La finestra dei 500 casi del ML dopo il riaddestramento.** A) **parte dall'esportazione: il bot entra con il ML
   dopo 500 casi nuovi del lato** (come nella ricerca, dove la finestra parte dalla selezione e le probabilità sui casi
   di addestramento non si usano; sulla ricerca di collaudo sono circa 28 giorni per lo short e 50 per il long); B)
   parte dalle probabilità del modello nuovo sugli ultimi 500 casi prima dell'esportazione: entra subito, ma quelle
   probabilità sono su casi che il modello ha già visto e il percentile parte storto. Consiglio **A**.
4. **Lo stop.** A) **alla stessa distanza in % del motore dal prezzo eseguito**: il rischio è quello su cui sono
   calcolati i lotti; B) alla distanza del motore dall'Open teorico della barra. Consiglio **A**.
5. **Il capitale per i lotti.** A) **il saldo (i trade chiusi)**, come il MM; B) l'equity (con le posizioni aperte),
   come il vecchio template. Consiglio **A**. Il conto demo deve servire solo al bot: altri trade cambierebbero il saldo.
6. **Un ordine rifiutato dal broker.** A) **fino a 3 tentativi nella stessa barra, poi rinuncia e lo scrive**; B)
   rinuncia al primo rifiuto. Consiglio **A**: un rifiuto per prezzo cambiato è frequente e non è una scelta di
   strategia.
7. **Commit diverso fra esportazione e bot.** A) **il bot non parte e dice quale commit serve**: con codice diverso i
   segnali potrebbero cambiare senza che si veda; B) parte con un avviso nel log. Consiglio **A**. Non scarta strategie:
   impedisce solo di far girare regole diverse da quelle esportate.
8. **Quando si cambia esportazione con posizioni aperte.** A) **il bot nuovo porta a fine le posizioni con un magic
   che conosce e lascia (e scrive nel log) quelle con un magic che non conosce**; B) le chiude tutte all'avvio.
   Consiglio **A**: con il magic dall'id della strategia, una strategia che resta nella lista non perde la posizione.

---

## §12 · Le ore di lavoro

| lavoro | ore |
|---|---|
| riferimenti d'identità fuori dal repo | 1 |
| cella 10: esportazione, magic, riaddestramento ML, misura della finestra | 7 |
| bot: segnali, finestra, ML in diretta, decisioni, lotti | 9 |
| broker MT5 e broker finto | 6 |
| registro dei trade | 3 |
| collaudi di §7 (1–7) e suite completa | 9 |
| `.bat`, guida per la VM, notebook, `docs/81` e `docs/00` | 4 |
| **totale** | **39** (circa 5 giornate) |

Più la prova breve sul demo, lanciata da Mattia.
