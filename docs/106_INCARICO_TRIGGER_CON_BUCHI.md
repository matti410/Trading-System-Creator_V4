# 106 · Incarico: i trigger generati che si spengono per 500 barre

**Stato:** scritto dal revisore il 24/12/2026. Correzione piccola nel codice, ma cambia i segnali di alcuni trigger:
**si fa direttamente il codice**, su un ramo, con PR in bozza.

**Regole:** 06/12 nessun pezzo che scarta (questa è una correzione, non un filtro); 20/11 una strada sola.

## 1 · Il difetto

- `sv` = volume con il segno del rendimento. Quando il Close è uguale a quello della barra prima, `sv` vale 0 e le ricette
  che dividono per `sv` (e per `r`, `ar`, `pos`, `corpo`, quando valgono 0) su quella barra non hanno valore.
- `_percentili_nb` (`engine/generatore/trigger.py`) dà il percentile solo se **tutte** le 500 barre hanno un valore
  (`if m >= finestra`). Basta una barra ferma per spegnere il trigger per 500 barre.
- Sui CFD il Close resta fermo nell'1,1–1,5% delle barre M15 delle valute. Nel pezzo di ricerca una finestra completa c'è
  solo in poche barre: EURUSD 0,5%, GBPUSD 2,0%, USDJPY 0,4%, NZDUSD 0,3%, XAUUSD 17%, NAS100 9%, GER40 0,3%, US500 mai.
- Quelle poche barre stanno per circa due terzi in marzo e aprile 2020. Il trigger diventa «solo durante il crollo del
  2020», con pochi eventi e un guadagno medio altissimo.

**Effetto visto** (ricerca `20261224_3205051fe2c5`, 4 valute, M15): i primi 42 posti della classifica long sono tutti trigger
a divisione. I 20 presi fanno da 66 a 81 trade ciascuno, sotto i 100 della condizione di qualità 1: tutte le 620 teorie
long sono state scartate, e la curva long (quindi la durata scelta, 38) veniva da loro. Lo stesso difetto spiega perché
nella ricerca del 18/12 le strategie con `G0085_P75_SU` (ar ÷ sv) lavoravano quasi solo sull'oro.

## 2 · La correzione

**Il percentile si calcola sui valori che ci sono nelle ultime 500 barre, se sono almeno la metà (250).**

- Le barre senza valore non entrano nel conto e non danno un evento, come oggi.
- **Il primo percentile resta dov'è oggi per gli indicatori senza buchi:** servono 500 barre passate dal primo valore
  dell'indicatore. Così le ricette senza buchi restano **identiche al bit**.
- La stessa regola per `MEDIA20` (`livello`): almeno 10 valori nelle ultime 20 barre, e 20 barre passate dal primo valore.
- Nessun campo nuovo e nessun parametro da scegliere nel notebook.

Prova del revisore sulle 4 valute (ricerca, 21 barre, ATR calcolato in modo semplificato): `G0087_P75_GIU` long passa da
433 a circa 57.800 eventi, il guadagno medio lordo da 0,08 a 0,002 ATR, gli eventi di marzo–aprile 2020 dal 63% al 5%.

## 3 · Versione

Gli stessi nomi danno segnali diversi, quindi la **versione del catalogo generato passa da 1 a 2** (`VERSIONE` in
`engine/generatore/catalogo.py`, `dati_catalogo/generati_v2.json`, `catalogo_generato` nella config). Le ricette e i nomi
dei trigger non cambiano: controlla che l'elenco sia lo stesso, e se il controllo sul dataset sintetico cambia un esito
fermati e dillo.

Conseguenza accettata: classifiche e ricerche fatte prima restano su disco e nel conto, ma non si riaprono e non si
esportano più. Non ne è stata esportata nessuna. Se un collaudo legge una ricerca vecchia da Drive, dillo.

## 4 · Collaudi

1. Ricette senza buchi: percentili, `MEDIA20` ed eventi identici al bit a prima, su dati veri e sintetici.
2. Ricette con buchi: percentili uguali a un calcolo a mano sui soli valori presenti; con meno di 250 valori, nessun
   percentile.
3. Nessun lookahead: cambiando le barre future, gli eventi passati non cambiano.
4. Stesso risultato quando il bot calcola su una finestra e quando si calcola su tutto lo storico.
5. Sui dati veri M15, solo sul pezzo di ricerca e senza scrivere prove: per i trigger `G0083`–`G0101`, quanti eventi per
   simbolo prima e dopo. Dillo per gli 8 simboli del profilo.
6. Controlla se altri blocchi del catalogo (trigger, filtri, ML) si spengono nello stesso modo per una barra senza valore.
   **Solo da riportare, non da correggere.**
7. Suite completa. Il collaudo 35 di `test_bot` può fallire per il difetto già noto di `bot/attivi.py`.

## 5 · Testi

`docs/81` (§2, una riga), `docs/83` se descrive i percentili, `docs/00` (una riga), docstring. Notebook: solo se un testo
dice il contrario.
