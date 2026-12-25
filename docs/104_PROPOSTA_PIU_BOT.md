# 104 · Proposta: più bot sullo stesso conto (capitale = saldo ÷ bot attivi)

**Stato:** proposta del 23/12/2026 per l'incarico `docs/104_INCARICO_PIU_BOT.md` (§3). **Mattia ha deciso il 23/12: 1 A,
2 A, 3 A** (§4), più un'aggiunta alla decisione 7 di `docs/103` (§1.3). La prova di MT5 sulla VM è andata bene (§2.5):
**si usa un MT5 solo per tutti i bot**. Il codice è fatto sul ramo `piu-bot` (§6).

**Indice:** §0 In breve · §1 Tre cose da sapere prima · §2 I sei punti dell'incarico · §3 I collaudi · §4 Decisioni di
Mattia (23/12) · §5 Le ore · §6 Fatto nel codice

---

## §0 · In breve

1. Ogni bot tiene un file in una cartella comune e ogni minuto ne rinnova la data: contare i file freschi dà **n**, il
   numero di bot attivi.
2. A ogni ingresso il bot calcola i lotti su **saldo ÷ n**. Con un bot solo i lotti sono quelli di oggi, al bit.
3. Se un altro bot attivo ha una sua strategia, il bot non parte.
4. Tutto sta in un file nuovo (`bot/attivi.py`) e in poche righe di `bot/`. `engine/`, la cella 10 e il `bot.json` non
   cambiano.

Tutte le voci dell'incarico si possono fare come sono scritte. L'unica incerta, **più programmi Python sullo stesso
MT5**, è stata provata sul demo ed è andata bene (§2.5).

---

## §1 · Tre cose da sapere prima

### 1. Con un capitale più piccolo, più ingressi saltano per il lotto minimo
Il bot salta un ingresso quando i lotti sono sotto il minimo del broker (regola di oggi). Dividendo il saldo succede più
spesso. Conto fatto sui 1.316 ingressi della cassaforte di collaudo (7 strategie, M15, stop della ricerca), con saldo
10.000 $ e rischio 0,5% a trade:

| ingressi saltati | 1 bot | 2 bot | 4 bot | 8 bot |
|---|---|---|---|---|
| EURUSD | 0% | 0% | 0% | 8% |
| GBPUSD | 0% | 0% | 0% | 8% |
| NZDUSD | 0% | 0% | 0% | 0% |
| USDJPY | 0% | 0% | 0% | 1% |
| **XAUUSD** | **49%** | **96%** | **100%** | **100%** |
| tutti | 17% | 32% | 34% | 37% |

Sull'oro il lotto minimo (0,01) rischia 50 $ nel trade mediano; con 8 bot il rischio ammesso è 6,25 $. Per avere con 8
bot gli stessi ingressi di un bot solo su 10.000 $ servono 80.000 $ di saldo. Decisione 1 in §4.

Lo stesso conto con 8 bot e saldi diversi:

| ingressi saltati, 8 bot | 10.000 $ | 50.000 $ | 100.000 $ | 200.000 $ |
|---|---|---|---|---|
| le quattro valute | 0–8% | 0% | 0% | 0% |
| XAUUSD | 100% | 91% | 34% | 3% |

### 2. Quando parte un bot nuovo, il rischio totale scende poco alla volta
Le posizioni già aperte non si ridimensionano (decisione di Mattia). Finché non si chiudono, quelle dei bot vecchi sono
calcolate su una fetta più grande. Due effetti, solo in quel periodo:
- la somma delle posizioni può superare saldo × leva; il limite vero resta il margine libero del conto, che il bot
  controlla già prima di ogni ordine;
- un bot vecchio con molte posizioni può trovarsi oltre il **suo** tetto della leva, diventato più basso: riduce o salta
  gli ingressi nuovi finché qualcuna si chiude (riga `[SKIP]`).

Lo stesso vale al contrario per un bot in crash: dopo 5 minuti gli altri si dividono anche la sua fetta, ma le sue
posizioni restano aperte sul broker.

### 3. Bot esportati con codice diverso vogliono copie diverse del repo
Un bot non parte se il codice non è quello della sua esportazione (`docs/103`, decisione 7). Con 8 bot avviati in mesi
diversi, una sola cartella del repo non può essere al commit giusto per tutti. **Regola per la guida:** una copia del
repo per ogni commit (per esempio `C:\repo_74026ca`), usata da tutti i bot esportati con quel commit. Nessun codice.

**Le esportazioni già fatte restano buone** (aggiunta di Mattia alla decisione 7, 23/12): il controllo del codice non
guarda più nemmeno `test_*.py` e `suite_rapida.py`, e questo lavoro cambia solo `bot/`, `docs/` e i collaudi. Vale per le
esportazioni fatte con il codice di main dopo la PR #154, finché `engine/` e gli altri file non cambiano. Se una
cartella ha già un registro dei trade cominciato dal bot vecchio, quel file continua con le sue colonne, senza quella
nuova del capitale (§2.4): così le righe non si sfasano.

---

## §2 · I sei punti dell'incarico

### 2.1 Bot attivi
**Come si fa.** Nel CONFIG del `.bat` c'è un campo in più, già compilato: `set ATTIVI=C:\bot\attivi`. Il bot scrive
`<ATTIVI>\<nome della cartella esportata>.json` con ora di avvio, magic, simboli e timeframe; lo scrive appena parte e
poi ogni minuto ne rinnova solo la data. n = i file con la data degli ultimi 5 minuti, il suo sempre compreso.

- **Scrittura atomica, solo all'avvio:** prima `nome.tmp`, poi si rinomina, come già fa `registro_in_attesa.json`.
- **Corretto il 25/12:** prima il file si riscriveva ogni minuto. Su Windows, mentre si rinomina, per un istante gli
  altri bot non lo vedevano: contavano un bot in meno e aprivano con lotti più grandi. Ora ogni minuto cambia solo la
  data; se il file manca, il bot lo riscrive intero.
- **Per contare si guarda solo la data del file, senza aprirlo.** Prova con 8 programmi che scrivono e contano insieme
  senza pause: 98.072 letture della data e 12.259 scritture, nessun errore. Aprendo i file, invece, Windows rifiuta il
  7% delle letture e il 9% delle scritture. I file si aprono solo all'avvio, per i magic, riprovando se serve. Un
  rinnovo rifiutato si riprova subito per mezzo secondo, poi dopo un minuto (riga `[ERRORE]`).
- **Chiusura regolare.** La guida dice di fermare il bot con la X della finestra, ma in quel caso Windows chiude Python
  senza fargli eseguire altro: provato, il file resta. Serve una piccola funzione che Windows chiama alla chiusura
  (`SetConsoleCtrlHandler`): provata, il file viene tolto. Con Ctrl+C o se il bot non parte, lo toglie il programma.
- **Crash:** il file resta e dopo 5 minuti non conta più.
- **Bot bloccato:** la data la rinnova il ciclo stesso del bot, prima di ogni simbolo. Se il bot resta fermo più di 5
  minuti (MT5 che non risponde), gli altri non lo contano finché non riprende.
- **Una cartella comune per conto:** due conti sulla stessa VM vogliono due cartelle. Se due bot dello stesso conto
  scrivono cartelle diverse, ognuno si crede solo: per questo il log elenca i bot attivi per nome.

**Nuovo, `bot/attivi.py`:**

| firma | cosa restituisce |
|---|---|
| `Attivi(cartella, esp, orologio=None)` | l'oggetto del bot; `orologio` serve ai collaudi |
| `.entra()` | niente; scrive il file e controlla i magic; si ferma con `BotDoppio` (§2.3) |
| `.aggiorna()` | niente; rinnova la data del file se è passato un minuto (se il file manca, lo riscrive) |
| `.nomi() -> list[str]` | i nomi dei bot attivi, il suo compreso; n è la lunghezza |
| `.esci()` | niente; toglie il file |

### 2.2 Capitale del bot
**Come si fa.** In `Bot._apri`, a ogni ingresso: `capitale = saldo ÷ n`, con saldo e n letti in quel momento. I lotti e
il tetto della leva si calcolano su quel capitale.

**Si riusa tutto:** `bot/lotti.py` e `lotti_rischio_fisso` non cambiano, ricevono il capitale al posto del saldo. Il
nozionale aperto è già quello delle sole posizioni del bot. Con n = 1 la divisione non cambia nemmeno l'ultima cifra.

Se la cartella comune non si legge, n non si conosce: l'ingresso si riprova ogni secondo fino alla barra dopo, come ogni
altro errore di oggi (`docs/103` §13, punto 8).

### 2.3 Stessa strategia in due bot
**Come si fa.** All'avvio, prima di aprire MT5, il bot scrive il suo file e poi legge quelli degli altri bot attivi. Se
un magic è in comune toglie il suo file, non parte e scrive, per esempio:

> il bot non parte: la strategia con magic 81108339 è già nel bot «bot_20261219_0926_1-2-3», attivo 20 secondi fa. Se
> quel bot è fermo, riprova fra 5 minuti.

- Prima scrive e poi controlla: così due bot avviati nello stesso istante si vedono. Nel caso raro in cui si vedano a
  vicenda, si fermano entrambi e basta riavviarne uno.
- **La stessa cartella avviata due volte** (due doppi clic sul `.bat`): il file ha lo stesso nome e il controllo sui
  magic non basta. Lo ferma un lucchetto di Windows sul nome del bot (decisione 2 in §4).
- Il magic viene dall'id della strategia, che comprende simboli e timeframe. La stessa regola esportata con un'altra
  lista di simboli ha un altro magic: i due bot partono e ognuno gestisce le sue posizioni.

### 2.4 Log e registro
- All'avvio: `[STATO] saldo 10000.00 $ · 3 bot attivi (bot_A, bot_B, bot_C) · capitale del bot 3333.33 $`.
- A ogni ingresso la stessa informazione, nelle righe `[ENTRY]` e `[SKIP]`.
- `registro_trade.csv`: colonna nuova `capitale_bot_usd`, accanto a `lotti`, a 2 decimali. È scritta anche per gli
  ingressi saltati. Resta vuota solo se il bot ritrova una posizione di cui non sa più il capitale (dopo un riavvio o
  un collegamento caduto).

### 2.5 Più bot sullo stesso MT5
**Cosa si sa.** La documentazione ufficiale non dice se più programmi Python possono usare lo stesso terminale. Sul
[forum di MQL5](https://www.mql5.com/en/forum/351590) un utente riporta rallentamenti e programmi che escono con errori.
Quindi si prova, prima del resto.

**Come si prova.** `python -m bot.prova_mt5 <credenziali>`, lanciato da Mattia sulla VM, circa 3 minuti:
- 4 programmi insieme aprono e chiudono 10 volte ciascuno il lotto minimo di EURUSD, ognuno con un suo magic di prova, e
  intanto leggono barre, saldo e posizioni;
- a metà se ne collega un quinto, per vedere se il suo accesso disturba gli altri;
- alla fine: ordini riusciti, risposte mancate, tempi, posizioni lasciate aperte. Deve dire 40 ordini aperti e 40
  chiusi, nessuna posizione rimasta.
- Parte solo se MT5 dice che il conto è demo.
- Collegamento e ordini sono quelli del bot (`BrokerMT5`). Collaudo senza MT5: `test_prova_mt5.py`, con un MT5 finto e
  programmi veri separati.

**L'esito (VM di Mattia, conto demo): VA BENE.** 40 ordini aperti e 40 chiusi, nessuna posizione rimasta, nessuna
risposta mancata su 3.600, quinto programma collegato; un ordine dura 0,13 secondi di solito e 0,23 al massimo. **Si usa
un MT5 solo per tutti i bot**; l'alternativa qui sotto non serve.

**Se non fosse andata, l'alternativa:** un'installazione di MT5 per bot, in cartelle diverse, tutte sullo stesso conto; ogni bot
ha il suo file delle credenziali con il suo `path=`. Nessun codice in più, ma più memoria e più passi sulla VM. Si prova
con lo stesso script e decide Mattia.

**Una correzione necessaria.** Se MT5 non rispondeva alla richiesta delle posizioni, il bot leggeva «nessuna posizione»
(`bot/broker_mt5.py`, `posizioni()`): poteva crederle chiuse e aprirne una seconda. Adesso è un errore, e la barra si
rifà al giro dopo.

**Il carico sulla VM.** Su questo PC un bot occupa almeno 150 MB di memoria e calcola in circa 0,4 secondi per simbolo a
barra. Con 8 bot da 5 simboli sullo stesso timeframe sono circa 14 secondi di calcolo in tutto alla stessa barra: con 4
processori circa 4 secondi, con 2 circa 7. Gli ultimi ordini partono con quel ritardo; il log lo mostra già (`[LOOP]
calcolo`).

### 2.6 La guida per la VM
In `docs/103_GUIDA_VM_BOT.md`:
- §0 diventa «Più bot per conto», con la cartella comune e la tabella del lotto minimo (§1.1). I trade a mano sullo
  stesso conto restano sconsigliati: cambiano saldo e margine di tutti.
- §3: una copia del repo per ogni commit (§1.3).
- §5: un `.bat` per bot. Si **copia** `avvia_bot.bat` nella stessa cartella `bot\` con un altro nome (per esempio
  `avvia_bot_2.bat`) e si cambia solo `CARTELLA`.
- §6: cosa si legge quando parte un bot nuovo. Nel suo log «3 bot attivi»; nel log degli altri il numero nuovo compare
  al primo ingresso.
- §7: con l'avvio automatico parte prima MT5, poi i bot a un minuto l'uno dall'altro («Ritarda attività»).
- §9: dopo un crash gli altri bot se ne accorgono in 5 minuti.

Cambiano anche la decisione 5 e il §9 di `docs/103_PROPOSTA_BOT.md`, `docs/81_FABBRICA_STRATEGIE.md` e `docs/00`.

---

## §3 · I collaudi

In `test_bot.py`, con dati sintetici e senza MT5:

1. **Tre bot finti** con strategie diverse sullo stesso conto finto, che partono e si fermano in momenti diversi: a ogni
   ingresso n, capitale e lotti sono quelli giusti (`lotti_rischio_fisso` su saldo ÷ n) e nessun bot tocca le posizioni
   degli altri.
2. **Crash:** un bot smette di scrivere senza togliere il file; a 5 minuti esatti conta ancora, un secondo dopo no.
3. **Stesso magic:** il secondo bot non parte, il messaggio dice magic e nome del bot, il suo file non resta. Se il
   primo è fermo da più di 5 minuti, il secondo parte.
4. **Chiusura:** con Ctrl+C, con la X della finestra e con un avvio fallito il file viene tolto.
5. **Otto programmi veri** che scrivono e contano insieme per qualche secondo: nessun errore, sempre n = 8.
6. **Registro e log:** la colonna nuova ha il capitale usato per i lotti, anche per gli ingressi saltati.
7. **Posizioni non lette:** se il broker non risponde, la barra si rifà e non parte un secondo ordine.

**Identità con un bot solo** (n = 1): prima di toccare il codice si salvano i riferimenti; dopo, ordini, lotti e registro
sono identici al bit (senza la colonna nuova), sui dati sintetici e sui 1.316 trade della cassaforte di collaudo. La
fabbrica non cambia, perché `engine/` non si tocca.

**Sul demo, lanciati da Mattia:** la prova di §2.5, poi tre bot veri su M1 per qualche ora, avviati uno alla volta e
fermati uno alla volta, leggendo n e capitale nei log.

---

## §4 · Decisioni di Mattia (23/12)

**1 A, 2 A, 3 A.** Sotto, le domande con le opzioni com'erano.

**1. Gli ingressi che saltano per il lotto minimo (§1.1)**
- **A) Nessun pezzo in più nel bot (consiglio).** Prima di esportare lanci la cella 8 con capitale = saldo ÷ numero di
  bot previsti: usa gli stessi lotti minimi, e vedi l'effetto prima. Il saldo del demo lo scegli di conseguenza.
- B) Il bot scrive all'avvio un avviso per i simboli in cui il lotto minimo rischia più del previsto. Utile da leggere,
  ma un pezzo in più.

**2. La stessa cartella avviata due volte (§2.3)**
- **A) Un lucchetto di Windows sul nome del bot (consiglio).** Il secondo avvio si ferma subito con un messaggio. Se il
  bot va in crash Windows apre il lucchetto da solo (provato: 0,01 secondi), quindi il riavvio è immediato. Poche righe.
- B) Vale la regola dei 5 minuti anche per il proprio file: nessun codice in più, ma dopo un crash il bot non riparte
  per 5 minuti e le sue posizioni restano senza gestione.
- C) Niente: due doppi clic e due bot gestiscono le stesse posizioni.

**3. Quando si fa la prova di MT5 (§2.5)**
- **A) Per prima (consiglio).** Scrivo solo lo script di prova, lo lanci sulla VM e mi dici l'esito; poi scrivo il
  resto.
- B) Alla fine, con tutto il codice pronto. Un passaggio in meno per te, ma se la prova non va la guida si riscrive.

---

## §5 · Le ore

Tempo di Claude, quasi tutto per far girare i collaudi:

| lavoro | tempo |
|---|---|
| script di prova di MT5 | pochi minuti |
| riferimenti d'identità e rigioco della cassaforte, prima e dopo | circa 15 minuti |
| codice, collaudi nuovi, guida e documenti, con le correzioni | circa 20 minuti |
| suite completa, obbligatoria prima della PR | circa 30 minuti |
| **totale** | **poco più di un'ora** |

Tempo di Mattia: circa un quarto d'ora per la prova di MT5 sulla VM, più i tre bot su M1 lasciati girare qualche ora.

---

## §6 · Fatto nel codice (23/12, ramo `piu-bot`)

Fatto come §2 e le decisioni del §4. `engine/`, la cella 10 e il `bot.json` non cambiano.

- **Nuovo `bot/attivi.py`**: il file del bot, il conto dei bot attivi, il controllo dei magic e il lucchetto.
- **`bot/ciclo.py`**: capitale = saldo ÷ n a ogni ingresso (`Bot._capitale`); il file si aggiorna nel giro; tolto con
  Ctrl+C, con la X della finestra e se il bot non parte; decisione 7 con i collaudi esclusi (solo quelli nella cartella
  principale del repo: un `test_*.py` dentro `engine/` conta ancora).
- **`bot/registro.py`**: colonna `capitale_bot_usd`; un registro già cominciato tiene le sue colonne.
- **`bot/broker_mt5.py`**: posizioni non lette = errore. **`bot/avvia_bot.bat`**: il campo `ATTIVI`.

**Un dettaglio:** se la data di un file non si riesce a rinnovare per 5 minuti di fila, gli altri bot smettono di
contarlo. Il log lo dice con una riga `[ERRORE]` al minuto.

**Identità con un bot solo:** rispetto al codice di prima, ordini, lotti, trade, saldo e registro (senza la colonna nuova)
identici al bit: 1.316 trade della cassaforte di collaudo (2.465 ordini) e 178 trade sintetici, ML compreso.

**I collaudi del §3** sono i numeri 25–40 di `test_bot.py`: tre bot con avvii e fermate diverse, crash a 5 minuti, stesso
magic, doppio avvio, chiusure, otto programmi veri insieme, log e registro, posizioni non lette.
**Resta da fare sul demo, da Mattia:** due o tre bot veri per qualche ora (§3).
