# 103 · Proposta: il bot per le strategie della fabbrica (template, conto demo)

**Stato:** proposta del 18/12/2026 per l'incarico `docs/103_INCARICO_BOT.md` (§5). Solo testo, nessun codice. Dopo la
revisione e il via di Mattia: ramo `bot-demo`, codice, collaudi, PR in bozza (§6 dell'incarico). Aggiornata il
19/12/2026 con le decisioni di Mattia (§11): campo `id_ricerca` nella cella 10, ML riaddestrato tenendo fuori gli ultimi
500 casi del lato, storico intero se nessuna finestra è identica, controllo del commit solo su `engine/`, un bot per
conto demo. Aggiornata ancora il 19/12/2026 con il via al codice: decisione 7 nuova (il bot non parte se è cambiato
qualcosa fuori da `bot/`, `docs/` e dai `.ipynb`) e il campo «tipo» dell'uscita nel `bot.json` (§3, §4). Il codice è
fatto sul ramo `bot-demo` (§13).

**Regole che valgono qui:** 20/11 (tutto semplice, una strada sola), 06/12 (nessun pezzo che scarta senza motivo), % al
posto dei bp (i pips solo nel codice), 4 decimali per ATR e %.

**Indice:** §0 In breve · §1 Una voce che non si può fare come è scritta · §2 Cosa si riusa, cosa è nuovo · §3 La
cella 10 · §4 Il ciclo del bot · §5 Il registro dei trade · §6 Nessun pezzo che scarta · §7 I collaudi · §8 Il tempo
di calcolo per barra · §9 La guida per la VM · §10 La bozza del markdown della cella 10 · §11 Decisioni di Mattia (19/12) ·
§12 Le ore di lavoro · §13 Fatto nel codice

---

## §0 · In breve

1. La **cella 10** prende l'id della ricerca (vuoto = quella aperta), i numeri delle strategie e il rischio % (di base
   quello della cella 8) e scrive una cartella `bot_<data>_<numeri>` dentro la ricerca: un file `bot.json` con tutto
   quello che serve al bot, più la copia del profilo. Mattia copia la cartella sulla VM.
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
fatta a ogni esportazione. Decisione 1 in §11.

**Se nessuna finestra è identica** (decisione di Mattia del 19/12): la cella lo scrive, con il blocco che non torna, e
nel `bot.json` la finestra è «storico intero»: il bot calcola allora gli indicatori dall'inizio dei dati della ricerca
(il campo `inizio` della config) fino a adesso. Le finestre provate si fermano quando arrivano alla lunghezza dello
storico. Lo storico intero è lento (§8): su M15 circa 16 secondi per simbolo a barra su questo PC, su M1 non sta nella
barra; la cella scrive accanto il tempo per barra che ha misurato, solo da leggere.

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
| `engine/fabbrica/esporta.py` | `esporta(cartella_dati, id_ricerca, numeri, rischio=None) -> str` (la cartella scritta) · `finestra_minima(config, strategie, pezzi) -> int \| None` (le barre di riscaldamento, §1; None = storico intero) · `riaddestra(config, pezzi, modello) -> dict` (il modello ML riaddestrato tenendo fuori gli ultimi 500 casi del lato, con le loro date e probabilità, §3) · `magic(id_strategia) -> int` |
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

**Campi:** `id_ricerca` (vuoto = la ricerca aperta nelle celle sopra; scritto = una ricerca già fatta, anche in un'altra
sessione), `numeri` («1, 3, 5» o «tutte», come la cella 8) e `rischio_pct` (vuoto = la percentuale scelta dal Monte
Carlo della cella 8 lanciata con gli stessi numeri; se quel riassunto non c'è, la cella lo dice e chiede di lanciare la
cella 8 o di scrivere il rischio). La leva è quella dello stesso riassunto della cella 8.

**Cosa fa, in ordine:**
1. Legge **dal disco, per id**: la ricerca (config, profilo copiato, esito della cassaforte, `cassaforte.
   esito_cassaforte`), le schede delle strategie e il riassunto della cella 8 (`mm/<id_strategia>.json` per un numero,
   `mm/portafoglio_<numeri>.json` per più numeri). Così la cella non chiede di rilanciare le celle 1–9. I numeri sono
   quelli della cella 5 e della cella 8 (le strategie entrate in cassaforte).
2. Per ogni lato con una strategia ML (decisione 3 di Mattia, 19/12; sostituisce la D3 dell'incarico per i dati usati):
   - i casi del lato (`ml.casi`) su tutti i pezzi della ricerca, dall'inizio alla **fine della cassaforte**: nessun
     download nuovo;
   - si tengono fuori **gli ultimi 500 casi del lato** (tutti i simboli insieme, in ordine di barra);
   - il modello si riaddestra (`ml.feature`, `ml.addestra`, stessa config, stessi trigger, filtri e parametri) sugli
     altri casi, ma un caso entra solo se il suo trade è **chiuso prima della barra del primo dei 500 tenuti fuori**;
     un trade che non si chiude nei dati non entra, come nella ricerca;
   - le probabilità del modello nuovo sui 500 casi tenuti fuori, che il modello non ha visto, sono la **finestra di
     partenza del percentile**: il bot può entrare dal primo trigger;
   - il modello va nel file una volta e da lì resta fermo.
3. Misura la finestra di riscaldamento (§1) su tutti i simboli; se nessuna è identica, «storico intero».
4. Scrive la cartella `<ricerca>/bot_<AAAAMMGG_HHMM>_<numeri>/` con:
   - `bot.json`: versione; quando; commit del codice; id e impronta della ricerca e della config; profilo; simboli
     (nome intero e nome MT5); timeframe; rischio a trade; leva per simbolo; finestra di riscaldamento; la config dei
     blocchi; per ogni strategia: numero, id, **magic number**, lato, trigger, filtri, uscita (con il campo **«tipo»**,
     durata in barre, stop al percentile), le regole in parole della scheda; per una strategia ML anche il modello riaddestrato, la soglia,
     i casi di addestramento (quanti, primo e ultimo), **i 500 casi tenuti fuori con le loro date** (simbolo, barra,
     trigger, probabilità), e la riga «modello riaddestrato, non è quello provato in cassaforte»;
   - la copia del profilo della ricerca (`PEPPERSTONE_RAZOR.json`): costi, specifiche, giornata, rollover.
5. Stampa: la cartella scritta, una riga per strategia (numero, regola corta, magic), il rischio, la finestra in barre,
   e per le strategie ML l'avviso del modello riaddestrato.

**Il tipo dell'uscita** (richiesta di Mattia del 19/12): nel `bot.json` l'uscita di ogni strategia ha un campo «tipo».
Oggi ce n'è uno solo, `tempo_e_stop`: l'uscita a N barre con lo stop di emergenza (il blocco X0 con il target spento,
l'unica uscita della config standard). Un'uscita diversa (un'altra regola d'uscita, il target acceso, lo stop spento)
la cella la scrive con il suo nome come tipo, per esempio `X3`, e il bot non parte (§4, All'avvio).

**Il magic number** viene dall'id della strategia (un numero fisso ricavato dalle prime cifre dell'impronta): la stessa
strategia ha lo stesso magic in ogni esportazione, così una posizione aperta non resta orfana quando si riesporta. La
cella controlla che nella lista non ce ne siano due uguali.

**Come si collauda:** il `bot.json` riletto dà le stesse strategie (stessi id) della scheda; con `id_ricerca` scritto o
vuoto (sulla ricerca aperta) il `bot.json` è lo stesso; il modello addestrato con la stessa funzione sui soli casi di
ricerca è identico al testo di `ml.json` (prova che la cella 10 usa la stessa strada della cella 6); nessuno dei 500
casi tenuti fuori è fra quelli di addestramento, e ogni caso di addestramento ha l'uscita prima del primo dei 500; il
magic è lo stesso a ogni esportazione; la cella si ferma con un messaggio chiaro se l'id non esiste, se un numero non è
entrato in cassaforte o se manca il rischio.

---

## §4 · Il ciclo del bot (incarico §4.2)

### All'avvio
1. Legge la cartella esportata e il file delle credenziali (fuori dal repo, D6; percorso scritto nel CONFIG del `.bat`).
2. Apre MT5 se è chiuso (D4: `mt5.initialize` con percorso, login, password e server, come il vecchio template) e
   controlla di essere sul server del profilo. Login e password non si scrivono mai nel log.
3. Imposta giornata e rollover del profilo (`imposta_mercato`): sono impostazioni globali del motore e senza di loro
   ATR, quarantena e livelli cambierebbero.
4. Controlla il codice (decisione 7, 19/12): se, rispetto al commit dell'esportazione, è cambiato qualcosa fuori da
   `bot/`, `docs/` e dai file `.ipynb` (`git diff <commit>` su tutto il resto, modifiche non salvate comprese), il bot
   non parte, elenca i file cambiati e dice quale commit serve. Le modifiche in `bot/`, `docs/` e nei notebook sono
   ammesse. Controlla anche il tipo dell'uscita di ogni strategia: se ne trova uno che non conosce (oggi conosce solo
   `tempo_e_stop`) non parte e dice quale, e di quale strategia.
5. Scrive nel log il riepilogo: commit del bot e dell'esportazione, simboli, strategie con magic, rischio, finestra,
   e per le ML «modello riaddestrato, non è quello provato in cassaforte», con le date dei 500 casi tenuti fuori. Confronta lotti minimi e passi del
   profilo con quelli che MT5 dà oggi e scrive le differenze (non ferma niente).
6. Ricostruisce lo stato dalle posizioni aperte: il magic dice la strategia, il simbolo è quello della posizione, il
   commento (`<numero>|<AAAAMMGGhhmm>`, la barra d'ingresso in UTC) dice da quale barra contare. Se il broker avesse
   cambiato il commento, la barra si ricava dall'ora d'apertura della posizione. Le posizioni con un magic che
   l'esportazione non conosce si scrivono nel log e non si toccano.
7. Le posizioni già oltre le N barre (il bot era spento) si chiudono subito. Per la barra in corso al momento
   dell'avvio non si apre niente: il bot comincia dalla prossima barra nuova (entrare a metà barra non è il trade del
   motore).

### A ogni barra nuova di un simbolo
Il bot guarda ogni secondo l'ora dell'ultima barra di ogni simbolo. Quando per un simbolo compare una barra nuova (il suo
primo prezzo), la barra prima è chiusa; per il motore adesso è l'Open della barra nuova. Per quel simbolo:
1. **Scarica le barre** dall'inizio della finestra a adesso, barra nuova compresa (`ultime_barre_mt5`, ora del server
   convertita in UTC con la regola del profilo, come la cella 1; fino a 5 tentativi se il download fallisce). La finestra
   parte sempre **da un lunedì alle 00:00 UTC**, il più recente che lascia almeno le barre di riscaldamento misurate:
   così il calcolo del bot è esattamente quello che il collaudo prova (decisione 2). Con «storico intero» (§1) la
   finestra parte dall'`inizio` della ricerca: il bot scarica lo storico una volta all'avvio e poi aggiunge le barre
   nuove.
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
- Livello: prezzo eseguito × (1 − frazione) per il long, × (1 + frazione) per lo short (decisione 4), arrotondato alle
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
  (decisione 5).

### Le strategie ML
- Il modello è quello riaddestrato dalla cella 10, fermo. Un caso = un evento di un trigger del portafoglio, come nella
  ricerca (`ml.casi`); feature con `ml.feature`; probabilità con `ml.probabilita`.
- Il percentile si calcola fra gli ultimi 500 casi del lato, tutti i simboli insieme, solo di barre precedenti
  (`FinestraML`, con la regola di `percentile_rolling`). La finestra di partenza sono i 500 casi tenuti fuori
  dall'addestramento, con le probabilità scritte nel `bot.json` (decisione 3): il bot può entrare dal primo trigger.
- I casi fra la fine della cassaforte e l'avvio del bot (i giorni fra l'esportazione e la partenza) non si saltano:
  all'avvio il bot scarica le barre da quella data, con il riscaldamento davanti, ne ricava i casi con le stesse
  funzioni e li mette in fila dopo i 500, in ordine di barra. Così la finestra è sempre «gli ultimi 500 casi», come nella
  ricerca.
- I casi si salvano in `<cartella>/casi_ml.csv` (solo in aggiunta), così un riavvio riparte dall'ultimo caso salvato.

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
   nella stessa barra, poi rinuncia (decisione 6).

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
   memoria, senza scrivere nulla nella ricerca. Poi con il modello riaddestrato della cella 10: la finestra di partenza
   sono le probabilità dei 500 casi tenuti fuori, e il primo trigger dopo di loro ha già il suo percentile; i casi fra la
   fine dei dati e l'avvio, rifatti dal bot, sono gli stessi che `ml.casi` dà sulle stesse barre.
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
**Superato dal 23/12: più bot per conto** (`docs/104_PROPOSTA_PIU_BOT.md`). Prima: **un bot per conto demo** (decisione di
Mattia, 19/12): il bot prende i lotti dal saldo del conto e conta come sue
tutte le posizioni con i suoi magic; un secondo bot, o trade a mano, sullo stesso conto cambierebbe saldo, margine e
tetto della leva. Per far girare due esportazioni insieme servono due conti demo, ognuno con il suo file delle
credenziali e il suo `.bat`. La guida lo dice in testa.

1. Installare Miniconda e creare l'ambiente con le versioni bloccate (TA-Lib 0.8.1, numba 0.68.0, lightgbm 4.7.0, …) e il
   pacchetto MetaTrader5.
2. Installare MT5 di Pepperstone, accedere al conto demo, aggiungere i simboli al «Market Watch», alzare «Barre max nel
   grafico».
3. Clonare il repo e portarlo al commit scritto nel `bot.json` (`git checkout <commit>`): se è cambiato qualcosa fuori
   da `bot/`, `docs/` e dai notebook il bot non parte (decisione 7).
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
> riaddestrato su tutti i dati tranne gli ultimi 500 casi del lato: non è quello provato in cassaforte. Lascia vuoto
> `id_ricerca` per la ricerca aperta qui sopra.
>
> **Poi:** copia la cartella sulla VM e scrivi il suo percorso nel file `avvia_bot.bat` (guida in
> `docs/103_GUIDA_VM_BOT.md`).

---

## §11 · Decisioni di Mattia (19/12)

1. **A.** Il riscaldamento degli indicatori lo misura la cella 10: la finestra più corta che dà segnali e stop identici
   al bit allo storico intero, su selezione e cassaforte. Se nessuna finestra è identica, la cella lo scrive e il bot
   usa lo storico intero (§1).
2. **A.** La finestra del bot parte dal lunedì 00:00 UTC più recente che lascia il riscaldamento misurato (§4).
3. **Idea di Mattia.** Per ogni lato il modello si riaddestra su tutti i casi fino alla fine della cassaforte della
   ricerca tranne gli ultimi 500 del lato, senza download nuovi; un caso di addestramento entra solo se il suo trade è
   chiuso prima del primo dei 500 tenuti fuori. Le probabilità del modello su quei 500 casi sono la finestra di partenza
   del percentile: il bot può entrare dal primo trigger. Nel `bot.json` le date dei 500 casi e la riga «modello
   riaddestrato, non è quello provato in cassaforte» (§3, §4).
4. **A.** Lo stop sta alla stessa distanza in % del motore dal prezzo eseguito.
5. **A.** Il capitale per i lotti è il saldo (i trade chiusi), come il MM. **Dal 23/12** (decisione di Mattia del 20/12,
   `docs/104_PROPOSTA_PIU_BOT.md`): con più bot sullo stesso conto il capitale di ogni bot è saldo ÷ bot attivi. Sostituisce
   «un bot per conto demo».
6. **A.** Un ordine rifiutato dal broker si riprova fino a 3 volte nella stessa barra, poi il bot rinuncia e lo scrive.
7. **Tutto tranne `bot/`, `docs/` e i notebook** (decisione di Mattia del 19/12, sostituisce «solo su `engine/`»). Il
   bot non parte se, rispetto al commit dell'esportazione, è cambiato qualcosa fuori da `bot/`, `docs/` e dai file
   `.ipynb`, modifiche non salvate comprese.
   **Aggiunta di Mattia (23/12):** il controllo esclude anche `test_*.py` e `suite_rapida.py`: i collaudi non cambiano i
   segnali, e un collaudo nuovo non deve fermare i bot già esportati (nel codice dal lavoro «più bot»,
   `docs/104_PROPOSTA_PIU_BOT.md`).
   **Nota di Claude (chiusa):** prima si controllava solo `engine/`, ma i segnali dipendono anche dai file nella radice
   del repo (`entry_long.py`, `entry_short.py`, `exit_long.py`, `exit_short.py`, `filter_conditions.py`,
   `vwap_regime_filter_conditions.py`, `helpers.py`) e da `dati_catalogo/generati_v<versione>.json`. Con la decisione
   nuova sono tutti controllati. Il controllo guarda i file che il repo conosce (`git diff <commit>`): un file nuovo mai
   aggiunto a git non ferma il bot, ma può cambiare i segnali solo se un file del repo lo richiama, e quella modifica
   si vede.
8. **A.** Quando si cambia esportazione, il bot nuovo porta a fine le posizioni con un magic che conosce e lascia (e
   scrive nel log) quelle con un magic che non conosce.

---

## §12 · Le ore di lavoro

| lavoro | ore |
|---|---|
| riferimenti d'identità fuori dal repo | 1 |
| cella 10: esportazione, magic, riaddestramento ML, misura della finestra | 7 |
| bot: segnali, finestra (anche lo storico intero), ML in diretta con i casi fra esportazione e avvio, decisioni, lotti | 10 |
| broker MT5 e broker finto | 6 |
| registro dei trade | 3 |
| collaudi di §7 (1–7) e suite completa | 9 |
| `.bat`, guida per la VM, notebook, `docs/81` e `docs/00` | 4 |
| **totale** | **40** (circa 5 giornate) |

Più la prova breve sul demo, lanciata da Mattia.

---

## §13 · Fatto nel codice (19/12, ramo `bot-demo`)

Fatto come §2–§9 e le decisioni del §11. Le scelte di dettaglio prese scrivendo il codice, tutte senza pezzi che
scartano:

1. **Il contratto del broker** ha due voci in più di §2: `ora_ultima_barra(simbolo)` (l'inizio dell'ultima barra, per
   sapere quando ne comincia una nuova) e `specifiche(simbolo)` (lotti e cifre di oggi, solo per la riga `[STATO]`
   dell'avvio che li confronta con il profilo, decisione del 18/12: solo da leggere).
2. **Il calcolo su una finestra** (`bot/segnali.py`, classe `Calcolo`) è lo stesso per il bot e per la misura della
   cella 10: le barre si scrivono come la cella 1 e si rileggono con il lettore della ricerca, poi indicatori, cache,
   costi del profilo e `Valutatore.segnali`. Per GER40 (e ogni simbolo con il cambio in dollari da un altro simbolo)
   il calcolo riceve anche le barre del simbolo del cambio.
3. **Il MM «volatilità»**: se il riassunto della cella 8 ha il modello «volatilità», il rischio del trade è l'ATR
   giornaliero noto al segnale, come `mm_adattatore.tabella_trade`; con «rischio fisso» lo stop più i costi noti.
4. **Il tetto della leva** conta il nozionale in dollari delle posizioni aperte del bot (`money_management.
   lotti_rischio_fisso` ha un argomento in più, `aperto`, facoltativo: senza, tutto come prima). Dopo un riavvio il
   nozionale delle posizioni ritrovate è prezzo d'ingresso × i dollari dell'ultima barra chiusa.
5. **Due file in più nella cartella esportata**, scritti dal bot: `registro_in_attesa.json` (i trade che aspettano le N
   barre per la riga del registro, per un riavvio) e, solo con il ML, `casi_ml.csv` (i casi visti dal bot, per il
   percentile dopo un riavvio; si rileggono al bit).
6. **Solo MT5:** un profilo che non è di MetaTrader 5 (le crypto) si esporta, ma il bot si ferma all'avvio e lo dice:
   il broker delle crypto arriva con l'incarico separato.
7. **Le barre da MT5**: `engine/dati_mt5.ultime_barre_mt5`, la funzione della cella 1 con 5 tentativi (in aggiunta).
8. **Una barra che si ferma per un errore non si salta** (Mattia, 19/12): si riprova al giro dopo (un giro al
   secondo), finché riesce o finché arriva la barra successiva del simbolo. Ogni tentativo fallito ha la sua riga
   `[ERRORE]` con il numero del tentativo; quando arriva la barra dopo, una riga `[ERRORE]` dice che la barra è stata
   lasciata e dopo quanti tentativi. Il rifacimento non apre e non chiude due volte: quello che la barra ha già fatto
   (i casi ML, le posizioni chiuse dallo stop, le decisioni, ogni chiusura e ogni ingresso già mandati, le righe del
   registro già scritte) resta in memoria e non si rifà. Se il collegamento cade subito dopo un ordine passato, il
   tentativo dopo trova la posizione dal magic e dal commento della barra, la tiene (riga `[STATO]`) e non manda un
   secondo ordine.
9. **L'avviso nella cella 10** (Mattia, 19/12): se sul PC ci sono modifiche non salvate in un commit fuori da `bot/`,
   `docs/` e dai `.ipynb` (la regola della decisione 7), l'uscita della cella lo dice, con l'elenco dei file. È solo un
   avviso, non ferma niente: l'esportazione porta il commit, ma è stata calcolata con il codice modificato. La regola
   sta in un posto solo (`bot/ciclo.py`); la cella la chiama da `engine/vetrina_fabbrica.py` (4 righe in aggiunta).

**I collaudi** (dati sintetici in `test_bot.py`, ricerca vera con lo script fuori dal repo
`Analisi_fabbrica_fuori_repo/20261219_bot/collaudo_vero.py`):
- **1.** Sulla ricerca di collaudo la cella 10 ha misurato la finestra di **2.000 barre**: identica allo storico intero
  su 416.465 barre di selezione e cassaforte dei 5 simboli (circa 0,4 secondi per simbolo a barra; la cella ha
  lavorato 8 minuti).
- **2.** Lookahead: 15 prove sui dati veri (segnali, stop, ATR e ingredienti dei due modelli di `ml.json`) e 9 sui
  sintetici, anche con la barra in corso cambiata: nulla cambia fino alla barra del segnale.
- **3.** La cassaforte (02/08/2025–17/12/2026) rigiocata barra per barra con il broker finto e la finestra di 2.000
  barre: **1.316 trade identici** a `Valutatore.trade` e a `trade_completi` (ingressi, uscite, lati, prezzi al bit),
  nessun `[ERRORE]` né `[SKIP]`. Sui sintetici 178 trade identici, con una strategia ML; su 30 barre il calcolo vero
  del bot (finestra scaricata a ogni barra, barra in corso a metà) dà gli stessi ordini.
- **4.** Con i due modelli di `ml.json` la finestra misurata è di **4.000 barre**: con 2.000 il filtro
  F23_CYCLE_STRENGTH, una feature dei modelli che nessuna delle 7 strategie usa, non è ancora identico. Per questo la
  cella 10 misura la finestra anche sugli ingredienti dei modelli delle strategie ML esportate. Con 4.000 barre i casi
  della cassaforte (5.045 long, 11.915 short) sono quelli di `ml.casi` al bit, e i sì/no a soglia 70 sono identici a
  `ml.segnali_ml` barra per barra. Il modello rifatto sui casi chiusi prima della selezione è quello di `ml.json`.
  Sui sintetici: i casi fra esportazione e avvio rifatti dal bot sono quelli di `ml.casi`. Dopo un riavvio la finestra
  del percentile riletta da `casi_ml.csv` è identica al bit: il lettore di base di pandas cambiava l'ultima cifra di un
  terzo delle probabilità, e il bot le rilegge esatte.
- **5–7.** Lotti = `lotti_rischio_fisso` su 600 casi; con un saldo di 1 $ ogni ingresso salta (`[SKIP]` e riga nel
  registro). Riavvio: posizioni ritrovate, commento cambiato, magic sconosciuto non toccato, chiusura alla N-esima
  barra. Registro: 1.316 righe sulla ricerca vera, il teorico è il trade del broker finto, solo in aggiunta.
- **La barra rifatta** (sintetici, 200 barre): con un errore alla fine del primo tentativo di ogni barra, dopo ordini e
  casi ML, il giro dopo rifà la barra e gli ordini sono identici a quelli del bot senza errori, un solo ordine per
  ingresso, nessun caso ML doppio; con il collegamento che cade dopo 22 ordini passati, nessun secondo ordine. Una
  barra che non riesce mai si lascia quando arriva la barra dopo. Le due prove sono state fatte anche al contrario: con
  il bot rotto apposta (la barra rifatta da capo, o senza il controllo della posizione già aperta) i collaudi cadono,
  con 105 ordini invece di 63.

**Identità:** i riferimenti salvati su main (74026ca) prima di toccare il codice (valutatore su BTC H1 vero,
selezione, cassaforte, sessione, ML, ricerca di collaudo, lotti) sono identici al bit sul ramo.
