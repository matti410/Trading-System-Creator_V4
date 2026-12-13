# 94 · Costo massimo, linea «senza costi», pips in % (lavoro J)

**Decisioni di Mattia del 12–13/12/2026, chiuse; proposta e codice sullo stesso ramo (`costo-massimo`), un solo
merge.** Il notebook è `Fabbrica_Strategie_Crypto.ipynb`. Qui, voce per voce, cosa cambia e il file e la funzione che
la toccano.

**Il vincolo: nessun numero dei risultati cambia.** Tutto ciò che si aggiunge è **solo da leggere**: non decide, non
scarta, non conta prove. Ricerca, selezione, cassaforte, ML, MM, stress test, prove contate, registro, `mm/*.json`,
`ml.json` e scheda `.json` restano identici al bit (nella scheda `.json` cambia solo «software»). Le funzioni
condivise con il Lab (`engine/vetrina.py`, `engine/vetrina_verifica.py`) cambiano solo con un parametro facoltativo:
senza il parametro il Lab resta com'è (controllo di `foto_test/lab_mm_testo.txt`).

## Indice
- §1 · Il costo massimo: cosa è e come si calcola
- §2 · Dove si vede (celle 7, 8 e scheda)
- §3 · La linea «senza costi» nel grafico del conto
- §4 · Pips → % nella cella 8
- §5 · L'avviso dell'Avvio
- §6 · Testi
- §7 · La foto e i test

Abbreviazioni dei file: **vf** = `engine/vetrina_fabbrica.py`, **ses** = `engine/fabbrica/sessione.py`, **val** =
`engine/fabbrica/valutatore.py`, **sch** = `engine/fabbrica/schede.py`, **v** = `engine/vetrina.py` (il Lab), **vv** =
`engine/vetrina_verifica.py` (il Lab), **nb** = il notebook.

## §1 · Il costo massimo

Sugli stessi trade già calcolati dal motore, ognuno con il suo lordo e il suo netto in bp del prezzo d'ingresso
(`metriche.bp_per_trade`, colonne `BpLordi` e `BpNetti`):

- **costo pagato** = la media di (lordo − netto): commissione, passo di prezzo (lo spread) e funding. Il funding
  incassato ha il segno meno e conta in meno;
- **costo massimo** = il guadagno medio prima di tutti i costi = EV netto + costo pagato: il costo per trade a cui la
  strategia va in pareggio;
- **margine** = costo massimo − costo pagato = l'EV netto (può essere negativo).

Tutti e tre in %, a trade (bp ÷ 100). Una funzione sola fa il conto, una sola scrive la riga:

| cosa | dove |
|---|---|
| il conto: `costo_massimo(lordi_bp, netti_bp)` → costo pagato, costo massimo, margine (in %), trade | val `costo_massimo` (nuova) |
| la riga «Costo massimo 0,30% a trade, oggi paghi 0,13%: margine 0,17%.» | sch `riga_costo_massimo` (nuova) |

## §2 · Dove si vede

| voce | cosa | dove |
|---|---|---|
| 1 Cella 7 | due colonne nella tabella, «costo pagato (%)» e «costo massimo (%)», sui trade della cassaforte di ogni strategia (tutte le monete insieme), anche per le strategie ML. La tabella ritornata (`c.tabella`) non cambia | vf `cassaforte` |
| 2 Cella 8 | una riga sotto la tabella «Con il …% di rischio per trade», sui trade fuori campione (selezione + cassaforte, gli stessi della curva); con un portafoglio, tutti i trade del portafoglio. Il calcolo lo fa la fabbrica; il Lab la scrive solo se riceve il parametro facoltativo `costi_oos` (None = niente, il Lab com'è). Senza una percentuale che rispetti il drawdown, o senza trade fuori campione, la tabella non c'è e la riga nemmeno | ses `money_management`, `_lista` (i bp e i pips lordi di ogni riga della tabella dei trade, fuori dalla tabella, come «strategia_oos»); v `money_management_trade` (parametro `costi_oos`) |
| 3 Scheda `.md` | la stessa riga per selezione e cassaforte, sotto il cammino. Il `.json` non cambia: i numeri arrivano al testo da fuori | vf `schede` (i trade di selezione sono quelli della cella 8, dalle Sessioni; quelli di cassaforte da `c.trade`); sch `scrivi_scheda` e `testo_md` (parametro facoltativo `costi`) |

## §3 · La linea «senza costi»

| voce | cosa | dove |
|---|---|---|
| 4 Grafico del conto, cella 8 | la curva **senza MM** (la stessa cifra in dollari a ogni trade) con il guadagno **prima di tutti i costi**: stesso colore della curva senza MM, punteggiata e più sottile, etichetta «senza MM e senza costi». La distanza fra le due linee = quanto sono costati i trade in dollari. Stessi lotti della curva senza MM, con i pips lordi al posto dei netti | v `money_management_trade` (con `costi_oos`; None = nessuna linea); i guadagni della linea anche nel risultato, in `senza_mm["guadagni_senza_costi"]`, solo da leggere |

## §4 · Pips → % nella cella 8

Solo con l'opzione della fabbrica; nel Lab tutto resta in pips.

| voce | cosa | dove |
|---|---|---|
| 5 «Il rischio dei tuoi trade» (sezione chiusa) | rischio (o volatilità) mediano e medio per trade in %: pips × valore di 1 pip ÷ nozionale di 1 lotto × 100 = pips × pip ÷ prezzo del segnale × 100, lo stesso prezzo con cui il MM misura il rischio | v `money_management_trade` (con `vista_corta`, che la fabbrica passa già) |
| 6 «La sintesi del money management» | nella tabella «Con il …% di rischio per trade» non ci sono pips: non si fa niente (vedi la nota sotto) | — |
| 7 Il trade da vedere | titolo del grafico, riquadro al passaggio del mouse e riga «Risultato» della tabella «Il trade in chiaro» in %: pips netti × pip ÷ prezzo d'ingresso × 100, come il motore (`BpNetti` ÷ 100) | vv `lente` (parametro facoltativo `in_percento`, False = il Lab com'è); vf `mm_e_stress` lo passa True |

I pips restano solo nella formula dei lotti per il live (sezione chiusa).

**Nota sulla voce 6.** L'incarico chiede la sintesi del money management in %, ma la tabella di sintesi (trade,
capitale, rendimento, drawdown, perdita peggiore) non ha pips. Gli unici pips della cella 8, oltre alla formula dei
lotti, sono il rischio dei trade (voce 5) e il trade da vedere: titolo del grafico e riga «Risultato» della tabella
«Il trade in chiaro» che sta sotto (voce 7). Il titolo e la riga dicono lo stesso numero dello stesso trade: passano in
% insieme, così sotto il grafico non resta un numero in pips diverso da quello del titolo.

## §5 · L'avviso dell'Avvio

| voce | cosa | dove |
|---|---|---|
| 8 «In dati/ ci sono N file più recenti di quelli su Drive…» | torna, solo quando è vero (sul PC, con Google Drive per desktop e CSV in `dati/` più recenti di quelli su Drive). Le altre righe di `cartella_dati_avvio` restano nascoste come dopo il lavoro 93 | vf `cartella_dati_pc` (nuova: chiama `v.cartella_dati_avvio` com'è, tiene solo quella riga); nb Avvio |

## §6 · Testi

| voce | cosa | dove |
|---|---|---|
| 9 Glossario | «Costo massimo: il costo per trade a cui la strategia va in pareggio (il guadagno medio prima dei costi). Margine = costo massimo meno il costo che paghi oggi: sopra zero la strategia copre i costi, con un po' di spazio. Solo da leggere.» | nb, cella 2 |
| 10 Markdown della cella 7 | una frase sulle due colonne | nb |
| 11 Markdown della cella 8 | una frase sulla riga del costo massimo e sulla linea «senza costi» | nb |
| 12 `docs/81` | §3 punti 10–12 e §5 allineati | `docs/81_FABBRICA_STRATEGIE.md` |

## §7 · La foto e i test

- **La foto** (`foto_test/celle_5_8_9.pkl`): tutti i numeri identici al bit; si aggiornano solo le voci di
  presentazione nuove, in un commit a parte, con l'elenco voce per voce: le due righe del rischio in % (`mm/rischio`)
  e le righe del costo massimo nella scheda `.md`. I guadagni della linea «senza costi» stanno dentro `senza_mm`, che
  la foto non ha (è del codice di prima del portafoglio): non la toccano.
- **Test nuovi** (`test_vetrina_fabbrica.py`):
  - costo massimo = EV netto + costo pagato e margine = EV netto, a mano su un elenco di trade;
  - il funding incassato riduce il costo pagato;
  - le due colonne della cella 7: margine = «EV cassaforte (%)» della stessa riga;
  - la riga della cella 8 e quelle della scheda (selezione e cassaforte) con i numeri fatti a mano dai trade;
  - alla fine della curva, linea «senza costi» − curva senza MM = la somma dei costi dei trade × la cifra a trade;
  - i punti della cella 8 in % (valore = pips × pip ÷ prezzo × 100);
  - il Lab invariato (testo del MM con i valori di default, lente senza `in_percento`);
  - l'avviso dell'Avvio compare con un file più recente e non compare senza.
- Poi la suite completa: `PYTHONIOENCODING=utf-8 python suite_rapida.py --tutte`.
