# 107 · Incarico: colonne con valori continui nel ML

**Stato:** scritto dal revisore il 25/12/2026, con il via di Mattia. Lavoro piccolo ma tocca `engine/` e il bot: **si fa
direttamente il codice**, su un ramo, con PR in bozza. Prima però si risponde al §4 punto 1.

**Regole:** 06/12 nessun pezzo che scarta (qui non si scarta niente: si danno più informazioni al modello); 20/11 una
strada sola, uguale per tutti i profili, nessun campo nuovo nel notebook.

## 1 · Perché

- Le feature del ML sono i filtri sì/no, il trigger e le 16 colonne continue di flusso. **Sui CFD il flusso non c'è**: le 16
  colonne sono vuote e il modello vede solo i 30 filtri sì/no e il trigger. Sa che la volatilità è «alta», non quanto.
- Mattia aveva già scelto i valori continui per il ML (05/12/2026).
- Prova del revisore, **solo sul pezzo di ricerca** della ricerca `20261224_8fc7858e01d9` (4 valute, M15), addestrando sul
  passato e provando sul periodo dopo, con 7 tagli diversi del tempo. Vantaggio medio dei casi scelti rispetto a tutti i
  casi, in ATR:

| | Long, da 70 in su | Long, da 90 in su | Short, da 70 in su | Short, da 90 in su |
|---|---|---|---|---|
| Oggi | 0,0025 | 0,0151 | 0,0066 | 0,0113 |
| Con le 27 colonne del §2 | 0,0087 | 0,0159 | 0,0090 | 0,0193 |

  Da 70 in su è meglio di oggi in 7 tagli su 7 sul long e in 5 su 7 sullo short. Cambiare modello o fare un ensemble non
  ha dato un miglioramento stabile: **il modello resta quello di oggi**.

## 2 · Le 27 colonne

Alla barra del segnale, agganciate **per data e ora** come le altre. `l` = +1 long, −1 short. `A` = l'ATR giornaliero noto
al segnale (`vl.atr`). Finestre in barre, uguali su ogni timeframe, barra del segnale compresa. Finestra non piena o valore
non calcolabile = vuoto. Le colonne «per lato» sono girate per lo short, così lo stesso numero vuol dire la stessa cosa sui
due lati (positivo = a favore).

| Colonne | Quante | Calcolo |
|---|---|---|
| `mossa_W`, W = 1, 4, 16, 48, 96, 480 | 6 | l × (Close − Close di W barre prima) ÷ A |
| `posizione_W`, W = 96, 480 | 2 | (Close − minimo dei Low) ÷ (massimo degli High − minimo dei Low); short: 1 − quel valore |
| `ampiezza_W`, W = 16, 96 | 2 | (massimo degli High − minimo dei Low) ÷ A |
| `volatilita_rel` | 1 | `realized_vol` ÷ la sua media a 480 barre |
| `prezzo_su_atr` | 1 | Close ÷ A |
| `volume_rel` | 1 | Volume ÷ la sua media a 480 barre |
| `dist_vwap`, `dist_ema50` | 2 | l × (Close − `vwap`) ÷ A; l × (Close − `ema50`) ÷ A |
| `rsi_lato` | 1 | `rsi`; short: 100 − `rsi` |
| `macd_lato` | 1 | l × `macd_hist` ÷ A |
| `adx`, `chop`, `ker`, `hurst`, `vr`, `rvol` | 6 | la colonna degli indicatori, com'è |
| `vfi_lato`, `tsmom_lato` | 2 | l × `vfi`; l × `tsmom` |
| `ora_ny`, `giorno` | 2 | ora di New York (ore + minuti ÷ 60); giorno della settimana, 0 = lunedì |

Restano i filtri sì/no, il trigger e le 16 colonne di flusso: le nuove si aggiungono in fondo. Valgono per tutti i profili,
crypto comprese. Niente colonne fra simboli diversi (il bot calcola un simbolo alla volta).

## 3 · Il codice

1. In `engine/fabbrica/ml.py` una funzione sola che calcola le 27 colonne e una che ne dà i nomi, usate da `feature()`. La
   usano così, senza altro codice, la cella 6, la cassaforte, la cella 10 e il bot.
2. **Non cambiano:** `PARAMETRI`, `ALBERI`, seme, etichetta, peso, percentile, `FINESTRA`, config della ricerca, conto delle
   prove.
3. `VERSIONE_ML` da 1 a 2. **Un `ml.json` della versione 1 vale come se non ci fosse**, con una riga di avviso: le celle 5, 7,
   8 e 10 di una ricerca già fatta devono continuare a funzionare per le strategie non ML, e la cella 6 lo rifà.
4. `engine/fabbrica/esporta.py`: le 27 colonne entrano nel confronto fra finestra e storico intero, accanto a quelle di
   flusso.

## 4 · Il punto delicato: il bot

1. **Da verificare prima di scrivere il resto.** La cella 10 cerca la finestra di barre più corta che dà ingredienti identici
   **al bit** allo storico intero. Finora di medie mobili, RSI e MACD si confrontavano solo i sì/no; adesso si confronta il
   valore. Medie esponenziali e medie mobili calcolate a scorrimento possono differire all'ultima cifra anche con una
   finestra lunga. Prova sui dati veri di un simbolo CFD: con quale finestra tornano le 27 colonne?
2. Se non tornano al bit, la soluzione proposta è **arrotondare le 27 colonne a 6 decimali** dentro la funzione del §3, uguale
   per ricerca e bot. Se non basta, **fermati e dimmelo** con i numeri: non allentare il confronto e non allungare la
   finestra oltre 4.000 barre senza dirlo.

## 5 · Collaudi

1. Le 27 colonne uguali a un calcolo a mano, su sintetico e dati veri; finestra non piena = vuoto.
2. Nessun lookahead: cambiando le barre future i valori passati non cambiano.
3. Long e short sulla stessa barra: le colonne «per lato» sono speculari, le altre uguali.
4. Un CFD con le colonne di flusso vuote e una crypto con quelle piene; M15 e un altro timeframe.
5. Stessi dati = stesso modello, due volte. Nessun caso della ricerca esce nella selezione; la cassaforte non si legge.
6. Un `ml.json` versione 1: le celle 5, 7, 8 e 10 vanno avanti per le strategie non ML; la 6 lo rifà.
7. Bot: §4, e la probabilità calcolata dal bot sulla finestra uguale a quella sullo storico intero.
8. Tempo della cella 6 prima e dopo sulle 4 valute (solo la parte sulla ricerca). **Non calcolare i percentili in selezione
   sui dati veri**: li guarda Mattia con la cella 6.
9. Suite completa una volta. Il collaudo 35 di `test_bot` può fallire per il difetto già noto.

## 6 · Testi

- `docs/81` §2 «Modello ML» e §3 punto 13; `docs/89` riga «In tutto 57»; `docs/00` una riga; docstring di `ml.py`.
- Notebook: solo se un testo dice il contrario. Nessun risultato e nessun campo nel commit.
- `docs/00`: per l'incarico 106 e i trade minimi, «PR in bozza» diventa «in main, PR #158».

## 7 · In un commit separato: un numero sbagliato in una tabella

`engine/vetrina_verifica.py`, `controlla_periodo`: se un simbolo non ha trade nel periodo, la funzione ritorna presto con i
motivi a zero, e tutti i suoi segnali finiscono in «è diventato un trade» (visto il 24/12: 175 al posto di 14). Trade, EV e
conto sono giusti: è sbagliata solo la tabella. Va contato il motivo di ogni segnale anche senza trade, con un collaudo.
