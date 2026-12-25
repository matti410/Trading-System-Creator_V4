# 108 · Incarico: tre trigger di ritracciamento e il filtro «ADX basso»

Repo Trading-System-Creator_V4. Via di Mattia: 25/12/2026. Codice diretto su un ramo, PR in bozza.

## 1 · Perché

Quasi tutte le strategie scelte finora entrano a favore del movimento. Questi trigger entrano quando il prezzo è andato
«troppo lontano». Misure del revisore, solo sul pezzo di ricerca: `claude/MAPPA_COSE_DA_FARE.md` §2 (nel Project).

- L'uscita resta X0 (a tempo, con lo stop di emergenza). L'uscita «al ritorno sulla media» è stata provata e non batte quella
  a tempo: **non si scrive**.
- Il motore, il bot, la cella 10 e le celle del notebook non cambiano.
- I trigger nuovi non hanno un trattamento speciale: passano dalla classifica come gli altri.

## 2 · Cosa aggiungere

Finestre in **barre**, uguali su ogni timeframe da M1 a D1. Ogni valore usa solo barre chiuse, fino alla barra del segnale.
Un trigger è un **evento**: la prima barra in cui la condizione è vera (`_evento`). Long e short sono speculari.

| blocco | long | short |
|---|---|---|
| `E53` ritracciamento nel trend | Close sotto la media a 20 barre di oltre 3 deviazioni standard, **e** Close sopra la media a 1.920 barre | Close sopra di oltre 3 deviazioni, **e** Close sotto la media a 1.920 barre |
| `E54` canale di regressione a favore | Close sotto la retta a 48 barre di oltre 2,5 deviazioni, **e** retta che sale | sopra di oltre 2,5 deviazioni, **e** retta che scende |
| `E55` canale di regressione piatto | Close sotto la retta a 480 barre di oltre 2 deviazioni, **e** R² sotto 0,3 | sopra di oltre 2 deviazioni, **e** R² sotto 0,3 |

- **Media e deviazione di `E53`:** semplici, sui Close; deviazione campionaria (`ddof=1`); la barra del segnale è compresa.
- **Retta di `E54` ed `E55`:** minimi quadrati sulle ultime n chiusure (la barra del segnale è l'ultima). Il valore della
  retta è quello sull'ultima barra; la deviazione è quella dei residui, `sqrt(somma dei quadrati / (n − 2))`; R² è quello della
  retta; «sale» e «scende» sono il segno della pendenza.
- **Finestra non piena o deviazione zero:** nessun segnale.
- **Filtro `F41_ADX_BELOW`:** ADX sotto 20 (colonna `adx`), neutro rispetto al lato, su tutti i timeframe. È il contrario di
  `F1_ADX_ABOVE`: i due non stanno mai nella stessa teoria (se la regola delle famiglie non basta, dimmelo).
- Se un numero (`E53`–`E55`, `F41`) è già usato, fermati e dimmelo.

**Identità con il bot.** Lo stesso segnale deve uscire uguale dalla finestra di 4.000 barre del bot e dallo storico intero.
Le somme mobili di pandas dipendono dalle barre precedenti: calcola in modo che il valore dipenda solo dalle barre della
sua finestra, oppure dimostra che i segnali coincidono.

## 3 · Dove

Come per `E46`–`E52`: calcoli in `engine/indicatori.py`, condizioni in `entry_long.py`, `entry_short.py` e
`filter_conditions.py`, blocchi in `engine/fabbrica/blocchi.py`, `BLOCCHI_STANDARD` in `engine/fabbrica/config.py`, frase della
regola in `engine/fabbrica/schede.py`. Il filtro entra da solo fra le colonne del ML, perché queste vengono dalla config.

**Versioni:** cambia la versione della config solo se serve. Scrivi nella PR se le ricerche del 24 e 25/12 si riaprono ancora;
se non si riaprono va bene lo stesso (Mattia, 25/12).

## 4 · Collaudi

1. Ogni trigger e il filtro uguali, barra per barra, a una riscrittura indipendente con un ciclo semplice.
2. Nessuno sguardo al futuro: tagliando i dati in più punti, i segnali prima del taglio non cambiano.
3. Finestra di 4.000 barre e storico intero: stessi segnali sulle ultime barre, su almeno 3 simboli CFD.
4. Long e short speculari su prezzi ribaltati.
5. Eventi nel pezzo di ricerca delle ricerche del 24 e 25/12 (M15). Il revisore ha contato, senza togliere la quarantena:

| famiglia | `E53` long / short | `E54` long / short | `E55` long / short |
|---|---|---|---|
| valute (4 simboli) | 662 / 562 | 2.953 / 2.574 | 1.042 / 1.048 |
| oro | 192 / 144 | 664 / 639 | 243 / 261 |
| indici (3 simboli) | 787 / 304 | 2.175 / 1.583 | 877 / 708 |

   Differenze di poche unità vanno bene; se sono grandi, spiegami da dove vengono. `E53` sull'oro sta sotto i 200 eventi e resta
   fuori dalla classifica: è atteso, `min_eventi` non si tocca.
6. Suite completa una volta, alla fine: `PYTHONIOENCODING=utf-8 python suite_rapida.py --tutte`.

## 5 · Documenti

- `docs/81`: numero dei trigger e dei filtri, dove compare.
- `docs/50` §10: una riga per `E53` (idea dagli articoli di Kryptera su Medium, «How We Built a Dip-Buying Strategy Backwards From
  a Target Profile» e «Which ETF Is Best for Mean Reversion?») e una per `E54` ed `E55` (idea di Mattia).
- `docs/00`: questo incarico, e la voce del conteggio dei bot diventa «in main, PR #160».
- Copia di questo file in `docs/`.

## 6 · Fuori da questo incarico

Uscite nuove, gestione della posizione, target nuovo per il ML, `E52`, notebook. Il notebook non entra nel commit.
