# 00 · Scopo del progetto e stato attuale

**REGOLA DI MATTIA (20/11/2026), PRIMA DI TUTTE: tutto DEVE essere super semplice e intuitivo, anche per un non esperto: la pipeline, il notebook, la documentazione e la logica con cui si costruisce il codice. Una strada sola, uguale per tutti i casi; niente interruttori, gate interni, eccezioni o trattamenti diversi per cose che fanno lo stesso lavoro. Ogni passo si deve poter dire in una frase. Una complicazione si propone solo con il vantaggio concreto, e decide Mattia prima che venga scritta. Nel dubbio, la versione più semplice.**

**REGOLA DI MATTIA (06/12/2026): non aggiungere pezzi che possono compromettere inutilmente la pipeline. Ogni controllo, filtro, soglia o confronto in più scarta strategie; messi in fila rendono la ricerca tarata per non far passare niente (un "overfitting al contrario"). Un pezzo nuovo si propone con cosa può scartare e il vantaggio concreto; decide Mattia; nel dubbio non si aggiunge.**

## Scopo

Uno strumento per scovare strategie di trading: non è la ricerca di un edge su un symbol. Perimetro: crypto da exchange
(Binance e Bybit, spot e perpetual) e, nella fabbrica, CFD del broker MT5 `PEPPERSTONE_RAZOR`. Il lato broker del Lab è
sospeso dal 20/10/2026.

> **I risultati sui dati non sono il metro di giudizio del progetto.** Servono a collaudare il tool e si riportano come
> collaudo, non come verdetto. Non si commenta se un sistema «tiene», non si propone di cambiare asset o approccio. La
> decisione di ricerca è di Mattia.

## Stato al 25/12/2026

- **La fabbrica di strategie** (`81_FABBRICA_STRATEGIE.md`, notebook `Fabbrica_Strategie_Crypto.ipynb`) è il lavoro
  vivo: lavora su crypto e CFD, su una lista di simboli (di base 5: per esempio Binance perp BTC, ETH, XRP, SOL, ADA) e
  decide l'ATR.
- **Flusso nuovo, lavoro A** (`88_INCARICO_FLUSSO_NUOVO.md`, `89_PROPOSTA_FLUSSO_NUOVO.md`; in main, PR #133): classifica dei trigger a H teorico (cella 1), portafoglio e curva dell'orizzonte (cella 2),
  ricerca sul portafoglio con la durata scritta per lato (cella 3), filtri di flusso sul volume comprato a mercato, MM
  con f scelto sulla selezione e curva fuori campione selezione + cassaforte (D17, D18). Tolti rosa, genetico, gemello e
  i processi in parallelo della classifica. Config versione 8: le ricerche vecchie restano su disco, le celle dicono
  «ricerca non trovata». `81_FABBRICA` §2–§5 descrivono il flusso nuovo.
- **Lavoro B, il ML** (cella 6, `89` §3 passi 12–16; in main, PR #134): un LightGBM per lato
  addestrato una volta sulla ricerca (`<ricerca>/ml.json`), percentile sugli ultimi 500 casi del lato, tabella dei
  decili da leggere, soglia scritta da Mattia; le strategie ML vanno in cassaforte, MM e scheda come le altre, con il
  buy & hold accanto.
- **Lavoro C, la chiave dei livelli** (10/12, in main, PR #135): le cache di `engine/livelli.py`
  riconoscono i dati anche dai prezzi (impronta di High, Low, Close); prima, con più monete con le stesse date, la
  seconda moneta riceveva OVERNIGHT_RETURN, E22 ed E23 della prima. Config versione 9: classifiche e ricerche si rifanno.
- **Lavoro D, senza test t** (10/12, decisione B di Mattia; in main, PR #136): il t non decide più.
  In selezione passa chi supera la condizione di qualità 2 con EV netto in ATR sopra zero, in cassaforte chi ha EV
  netto sopra zero (anche le ML); il t resta accanto, solo da leggere. Esce il campo `test_individuale` (la soglia da
  leggere del conto usa alfa 5% fisso): config versione 10, scheda versione 4. Nel grafico del conto della cella 8 la
  linea «buy & hold, parti uguali», solo da leggere.
- **Velocità** (`91_PROPOSTA_VELOCITA.md`): quattro lavori, risultati identici al bit; Mattia ha risposto alle domande
  l'11/12 (tutte come i consigli). **PR 1** (#138, in main): F1 indicatori salvati su disco in `dati_indicatori/`
  (impronta di barre, codice, versioni, giornata e rollover attivi), F2 Monte Carlo della cella 8 con numba, D5 un tetto
  solo di 800 MB per le cache della cella 8. **PR 2** (#139, in main): F3, i cinque percentili dei trigger generati in un
  passaggio (`trigger.percentili_mobili`, numba) e `in_comune` con numba; F4, un solo gruppo di processi per turno 1,
  turno 2 e altopiano. Misure prima/dopo in `91` §4–§5.
- **Portafoglio nella cella 8** (`92_PROPOSTA_CELLA5_PORTAFOGLIO.md`; in main, PR #140): cella 5 con le sole
  scelte e la colonna «simili»; cella 8 con il campo `numeri` («1», «1, 3, 5», «tutte»): con più numeri i trade delle
  strategie in un conto solo, una percentuale sola, la tabella dei contributi, il riassunto in
  `mm/portafoglio_<numeri>.json`. Con un numero solo tutto come prima, al bit (foto in `foto_test/`). D1–D5 come i
  consigli (11/12).
- **Pulizia del notebook, lavoro I** (`93_PULIZIA_NOTEBOOK.md`, decisioni di Mattia del 12/12; in main, PR #142): si
  cambia solo cosa si mostra, i numeri restano identici al bit (foto in `foto_test/`, con il testo del MM del Lab di
  prima). % al posto dei bp nel notebook e nelle schede `.md` (i `.json` restano in bp); cella 1 con due grafici dei
  primi 10 trigger per lato e le regole in una sezione chiusa; imbuto a trapezi; ML in percentili con «da qui in su»;
  stress test in dollari; verifica in una riga quando tutto è OK; testi e glossario più corti. Il Lab cambia solo con
  parametri facoltativi (`vista_corta`, `testo`).
- **Costo massimo, lavoro J** (`94_COSTO_MASSIMO.md`, decisioni di Mattia del 12–13/12; in main, PR #143): solo da
  leggere, i numeri restano identici al bit. Costo pagato e costo massimo (il costo per trade a cui la strategia va in
  pareggio) nella cella 7, la riga del costo massimo nella cella 8 e nella scheda `.md`; nel grafico del conto la linea
  «senza MM e senza costi»; il rischio dei trade e il trade da vedere in %; nell'Avvio di nuovo l'avviso dei file di
  `dati/` più recenti di quelli su Drive, quando è vero.
- **Profilo di mercato, lavoro K** (`95_PROPOSTA_PROFILO_MERCATO.md`, 13/12; in main, PR #144 e #145): proposta decisa il 13/12 (§14), per usare la fabbrica anche sui CFD di un broker MetaTrader 5 con un profilo scelto nella cella 1; con il profilo crypto i numeri restano identici al bit. Broker deciso il 14/12: **Pepperstone Razor, conto in USD** (`docs/95` §14, voce 1). **K1, il profilo per le crypto** (in main, PR #146): i quattro file `profili/BINANCE_PERP.json`, `BINANCE_SPOT`, `BYBIT_PERP`, `BYBIT_SPOT` scritti dalle tabelle di oggi, `engine/profili.py`; la fabbrica legge costi e specifiche solo dal profilo, la ricerca si porta dietro la sua copia; nella cella 1 il menu `profilo`, il campo `simboli` (era `monete`) e il campo `inizio`. **K2, lo script dei costi** (in main, PR #147): `python compila_profilo.py PEPPERSTONE_RAZOR` legge i valori a mano (`profili/PEPPERSTONE_RAZOR_a_mano.json`, con fonte e data) e MT5 in sola lettura (specifiche, swap, mediana dello spread dei tick, fuso, commissione sul deal vero) e scrive `profili/PEPPERSTONE_RAZOR.json`; NAS100 e GER40 in `engine/simboli.py`. **K3, i dati MT5** (in main, PR #148): nel menu della cella 1 c'è `PEPPERSTONE_RAZOR`; la cella scarica da MT5 aperto sul PC (sola lettura, `engine/dati_mt5.py`) e sovrascrive `dati/PEPPERSTONE_RAZOR_<SIMBOLO>_<TF>.csv` in UTC, con i controlli dei dati in una sezione chiusa (con MT5 chiuso o su Colab usa l'ultimo CSV); pezzi e ATR finiscono alla giornata del profilo (17:00 di New York sui CFD); sui CFD solo da M1 a H1; fuori i 10 filtri di flusso; nell'Avvio i simboli del broker. **K4, i costi dei CFD** (in main, PR #149, `docs/95` §4 e §7, «Fatto in K4»): ogni trade paga la commissione per lotto (in dollari, con il cambio del profilo), lo spread della barra (il più alto fra la colonna dei dati e lo spread tipico del file: il long alla barra d'ingresso, lo short a quella d'uscita) e lo swap nella colonna del funding (ogni 17:00 di New York, il giorno triplo vale 3); sul profilo MT5 la cella 1 va fino alla classifica; nella cella 8 valore del pip, lotti e leva della categoria dal profilo; sul crypto i numeri restano identici al bit. **Lo swap in punti in % del prezzo** (incarico 100, in main, PR #150, `docs/95` §4): lo swap di forex e oro letto oggi vale come frazione del prezzo del giorno della lettura (`prezzo_riferimento` nel profilo) e si applica al prezzo di ogni notte; indici e crypto non cambiano. **K5, testi e documenti** (incarico 101; in main, PR #151): notebook, `81` e `CLAUDE.md` dicono crypto e CFD; nella cella 1 la riga «Dati aggiornati» esce una volta sola, il costo tipico ha 3 decimali, il campo `inizio` vuoto dice come scriverlo. **Quattro decimali e «simboli»** (incarico 102, 18/12; in main, PR #152): i numeri in ATR e in % del prezzo si leggono a 4 decimali in tutte le uscite della fabbrica, costo tipico compreso, per tutti i profili; «simbolo/simboli» al posto di «moneta/monete» nei testi; la tabella per simbolo della cella 5 ha solo le scelte. Nessun numero calcolato cambia; il Lab non cambia.
- **Il bot per le strategie della fabbrica** (incarico 103, `docs/103_PROPOSTA_BOT.md` con le decisioni di Mattia del
  19/12; in main, PR #154): la cella 10 «Esporta per il bot» scrive la cartella `bot_<data>_<numeri>` nella ricerca;
  il bot (`bot/`, un programma per tutta la lista, `bot/avvia_bot.bat`) gira sulla VM con MT5 su un conto demo
  Pepperstone: a ogni barra nuova calcola i segnali con le funzioni della ricerca su una finestra misurata dalla cella
  10, i lotti con la formula del MM, lo stop di emergenza sull'ordine, e scrive il registro dei trade (teorico del
  motore accanto al vero). Non parte se il codice è cambiato fuori da `bot/`, `docs/`, dai notebook e dai collaudi (decisione 7) o
  se un'uscita è di un tipo che non conosce. Guida: `docs/103_GUIDA_VM_BOT.md`; collaudi in `test_bot.py`.
- **Più bot sullo stesso conto** (incarico 104, `docs/104_PROPOSTA_PIU_BOT.md`, decisioni di Mattia del 20 e 23/12; in
  main, PR #155 e #156): ogni bot tiene un file in una cartella comune (`bot/attivi.py`) e calcola i lotti su saldo ÷ bot attivi, riletto
  a ogni ingresso; non parte se una sua strategia è già in un altro bot attivo o se è già avviato. Un MT5 solo per tutti
  (provato sul demo con `bot/prova_mt5.py`). Con un bot solo tutto come prima, al bit.
- **Posti divisi per lato** (incarico 105, 24/12; in main, PR #157): i 150 posti del turno 2 e dell'altopiano vanno prima ai 75
  migliori di ogni lato, poi quelli liberi ai migliori rimasti; la config resta alla versione 10.
- **Trigger generati con barre senza valore** (incarico 106, 24/12; in main, PR #158): una barra ferma non spegne più il trigger
  per 500 barre; il catalogo generato passa alla versione 2, le classifiche e le ricerche di prima non si riaprono.
- **Trade minimi** (decisione di Mattia del 24/12, «pochi ma buoni»; in main, PR #158): 50 in ricerca (erano 100) e 30 in
  selezione (erano 50).
- **Valori continui nel ML** (incarico 107, 25/12; in main, PR #159): 27 colonne in più per il modello, uguali per tutti i
  profili; `ml.json` versione 2, il ML delle ricerche di prima si rifà con la cella 6.
- **Conteggio dei bot attivi, correzione** (25/12, in main, PR #160): ogni minuto il bot rinnova solo la data del suo file
  (`bot/attivi.py`) invece di riscriverlo, così gli altri non contano più, per un istante, un bot in meno.
- **Trigger di ritracciamento** (incarico 108, 25/12; PR in bozza): tre trigger nuovi che entrano quando il prezzo è andato
  troppo lontano (`E53` dalla media nel trend, `E54` dalla retta a favore, `E55` dalla retta piatta) e il filtro
  `F41_ADX_BELOW` (ADX sotto 20), da M1 a D1; passano dalla classifica come gli altri. La config resta alla versione 10.
- **Notebook sospesi**, in `archivio/`: Lab Crypto, Grid Search, Mappa delle anomalie, Collaudo del catalogo, Lab
  broker. Non si mantengono e non si fanno prove di identità. I moduli di `engine/` restano tutti.
- Versioni bloccate: `TA-Lib==0.8.1`, `backtesting==0.6.6`, `numba==0.68.0`, `lightgbm==4.7.0` (la cella Avvio li installa se mancano).

## Dove stanno i documenti

- `docs/`: `00` (questo) e `00_ARCHIVIO` (riferimenti e storia), `02` criteri di giudizio, `10` e `11` dati, `20`
  condizioni di tempo, `21` collaudo del catalogo, `50` e `GUIDA_ANALISI_FONTI` fonti, `51` indicatori TradingView, `60`
  money management, `74` registro delle ipotesi, `81` la fabbrica, `86` flusso intraday, `88` e `89` flusso nuovo,
  `91` velocità, `92` portafoglio nella cella 8, `93` quarantena e costi e, con lo stesso numero, `93` pulizia del
  notebook, `94` costo massimo, `95` profilo di mercato, `103` il bot (proposta e guida per la VM), `104` più bot sullo
  stesso conto.
- `docs/archivio/`: le proposte e gli incarichi delle fasi chiuse (`61`–`73`, `75`–`80`, `81` confidenza, `82`, `83`,
  `87`). Ogni rimando a quei numeri, anche nel codice, vale per quella cartella.

## Prossimo passo

La prima ricerca vera di Mattia sui 5 simboli della lista di base.
