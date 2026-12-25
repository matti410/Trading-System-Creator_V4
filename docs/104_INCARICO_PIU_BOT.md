# 104 · Incarico: più bot sullo stesso conto (capitale = saldo ÷ bot attivi)

**Stato:** scritto dal revisore il 20/12/2026 su decisione di Mattia. Due tempi: prima la **proposta breve in testo**
(`docs/104_PROPOSTA_PIU_BOT.md`, nessun codice), revisione, via di Mattia; poi il codice su un ramo e la PR in bozza.
Parte da `docs/103_PROPOSTA_BOT.md` (il bot, PR #154).

**Regole:** 06/12 nessun pezzo che scarta senza motivo; 20/11 tutto semplice, una strada sola; % ovunque.

## 1 · Decisione di Mattia (20/12/2026)

Sullo stesso conto (demo oggi, reale domani) girano **più bot**, avviati anche in momenti diversi (per esempio 8).
Ogni bot dimensiona le sue posizioni su **capitale del bot = saldo del conto ÷ numero di bot attivi**, ricalcolato man
mano. Sostituisce la regola «un bot per conto demo» di `docs/103` (decisione 5 e guida §0).

## 2 · Cosa deve fare

1. **Bot attivi.** Una cartella comune sulla VM (campo nuovo nel CONFIG del `.bat`, per esempio `C:\bot\attivi`). Ogni
   bot tiene lì un file suo (nome = la sua cartella esportata), scritto all'avvio in modo atomico, con: ora di avvio,
   magic number delle sue strategie, simboli, timeframe; ogni minuto ne rinnova solo la data (corretto il 25/12: prima
   lo riscriveva). **n** = i file con la data degli ultimi 5 minuti, il suo compreso. Alla chiusura regolare il bot
   toglie il suo file; dopo un crash il file scade da solo.
2. **Capitale del bot** = saldo del conto ÷ n, riletto **a ogni ingresso**. Lotti (`lotti_rischio_fisso`) e tetto della
   leva (con il nozionale delle sole posizioni del bot) si calcolano su quel capitale. Le posizioni già aperte non si
   ridimensionano.
3. **Stessa strategia in due bot.** All'avvio, se un altro bot attivo dichiara uno dei suoi magic, il bot non parte e
   dice quale magic e quale bot. Non scarta strategie: impedisce che due bot gestiscano le stesse posizioni.
4. **Log:** all'avvio e a ogni ingresso, saldo del conto, n e capitale del bot. Nel registro dei trade una colonna in
   più: il capitale del bot usato per i lotti.
5. **Più bot sullo stesso MT5.** Verificare (collaudo sul demo, lanciato da Mattia) che più processi Python si colleghino
   allo stesso terminale MT5 aperto sulla VM e mandino ordini senza disturbarsi. Se non si può, fermati e proponi
   l'alternativa.
6. **Guida per la VM** (`docs/103_GUIDA_VM_BOT.md`): al posto di «un bot per conto», «più bot per conto»: un `.bat` per
   bot, la cartella comune, cosa si legge nel log quando parte un bot nuovo.

## 3 · La proposta (`docs/104_PROPOSTA_PIU_BOT.md`, breve)

Per ogni punto del §2: come si fa, cosa si riusa, cosa è nuovo (firme e cosa restituiscono), come si collauda (anche:
3 bot finti che partono e si fermano in momenti diversi, n e capitale giusti a ogni ingresso; un bot in crash che
scade dopo 5 minuti; due bot con lo stesso magic). Le domande aperte per Mattia con opzioni e consiglio. Le ore.
PR in bozza con la sola proposta.

## 4 · Dopo il via di Mattia

Ramo `piu-bot` da main aggiornato; riferimenti d'identità (fabbrica e bot con un solo bot attivo identici al bit: con
n = 1 i lotti sono quelli di oggi); collaudi; `docs/103` (decisione 5), guida, `docs/81`; suite completa se si tocca
`engine/`; PR in bozza; il merge lo fa Mattia.
