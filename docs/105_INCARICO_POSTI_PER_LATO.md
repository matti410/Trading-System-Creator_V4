# 105 · Incarico: i 150 posti divisi fra long e short (75 + 75)

**Stato:** scritto dal revisore il 24/12/2026, deciso da Mattia lo stesso giorno. Lavoro piccolo: **si fa direttamente il
codice**, su un ramo, con PR in bozza. Nessuna proposta a parte.

**Regole:** 06/12 nessun pezzo che scarta senza motivo; 20/11 tutto semplice, una strada sola, niente interruttori.

## 1 · Perché

Al turno 2 e all'altopiano vanno le 150 teorie con il t più alto, con i due lati insieme (`engine/fabbrica/ricerca.py`,
le due scelte con `teorie_turno_2` e `teorie_passo_2`). Se un lato ha i t più alti in ricerca, occupa quasi tutti i posti:
nella ricerca `20261218_2d0fe59ea1c9` (10 trigger per lato) all'altopiano sono andate 125 short e 25 long, anche se le
long tenute erano 251.

## 2 · La regola nuova (una sola, uguale nei due punti)

**Prima i migliori 75 di ogni lato; i posti rimasti liberi vanno ai migliori rimasti, di qualunque lato.**

- 75 = metà del valore in `budget` (`n // 2`): i campi `teorie_turno_2` e `teorie_passo_2` restano 150 in tutto. Nessun
  campo nuovo nella config.
- «Migliori» = come oggi: t più alto, a parità l'id più piccolo.
- L'elenco scelto resta ordinato come oggi (t decrescente, poi id), così quello che viene dopo non cambia.
- Con un lato solo (`quanti_long = 0` o `quanti_short = 0`) il risultato è identico a oggi: tutti i 150 posti a quel lato.
- Una funzione sola, usata nei due punti. Proposta di firma:
  `posti_per_lato(righe, posti) -> list` in `ricerca.py`: `righe` = le teorie tenute già ordinate, `posti` = 150;
  restituisce le righe scelte, nello stesso ordine.

## 3 · Cosa non cambia

- **La versione della config resta 10.** Le ricerche già fatte si devono ancora aprire ed esportare con la cella 10
  (`id_ricerca`). Conseguenza accettata: rilanciando la cella 3 con la stessa identica config di una ricerca fatta con la
  regola vecchia, la ripresa può fermarsi con un messaggio; i file restano com'erano.
- Condizioni di qualità, altopiano, selezione, famiglie, cassaforte, ML, MM e bot.
- `budget_massimo`: i posti totali sono gli stessi. Verificalo e scrivilo nella PR.

## 4 · Testi

- Docstring di `ricerca.py` (Passo 1) e di `config.py`, dove dicono «i due lati insieme».
- `docs/81`: §2 «Turno» e §3 punto 5.
- Notebook, glossario, voce «Turno»: «… alle 150 migliori (75 long e 75 short; se un lato ne ha meno, i posti liberi vanno
  all'altro)». Il notebook si salva senza risultati.
- `docs/00`: una riga.

## 5 · Collaudi

1. La funzione da sola: 200 long e 200 short → 75 e 75; 25 long e 300 short → 25 e 125; un lato solo → i primi 150,
   identici a oggi; meno di 150 in tutto → tutte; numero di posti dispari; a parità di t vince l'id più piccolo.
2. Una ricerca piccola con un lato solo: identica al bit a prima della modifica.
3. Una ricerca piccola con due lati: al turno 2 e all'altopiano i posti sono quelli della regola; stesso risultato con 1 e
   con 3 processi; una ricerca interrotta e ripresa dà lo stesso risultato.
4. `test_fabbrica_ricerca.py` e gli altri collaudi con `teorie_turno_2` e `teorie_passo_2`: aggiorna le attese solo dove
   la regola nuova le cambia, e di' quali.
5. Se la foto (`foto_test/`) cambia solo per questa regola, rifalla e di' quali voci sono cambiate.
6. **Prova sui dati veri, senza aprire la cassaforte:** se si può fare in una cartella temporanea, fuori da
   `dati/fabbrica` e dal conto delle prove, rifai turno 2, altopiano e selezione con la config della ricerca
   `20261218_2d0fe59ea1c9`. Riporta solo quante long e quante short arrivano all'altopiano. Se non si può, salta questo
   punto e dillo.
7. Suite completa: `PYTHONIOENCODING=utf-8 python suite_rapida.py --tutte`.
