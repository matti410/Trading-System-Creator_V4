# 93 · La pulizia del notebook della fabbrica (lavoro I)

**Decisioni di Mattia del 12/12/2026 (chiuse alle 12:56), codice nella stessa PR.** Il notebook è
`Fabbrica_Strategie_Crypto.ipynb`; la lista è quella scritta sul run M30 `20261212_bd1b928b62b2`. Qui ci sono le
scelte, voce per voce, con il file e la funzione che la toccano.

**Il vincolo: nessun numero dei risultati cambia.** Si cambia solo cosa si mostra e come: testi, colonne, sezioni
chiuse, figure, unità. Ricerca, selezione, cassaforte, ML, MM, prove contate, registro, `mm/*.json` e `ml.json` restano
identici al bit. Le funzioni condivise con il Lab (`engine/vetrina.py`) cambiano solo con un parametro facoltativo:
senza il parametro il Lab resta com'è.

Sigle: **T** tieni · **A** accorcia · **C** chiudi (in una sezione chiusa, che si apre con un clic) · **X** togli.
La regola: resta solo ciò che serve a decidere o a capire una decisione di trading; via i testi che descrivono il
sistema (Colab, file, cartelle, impronte, codice). Unica eccezione: gli avvisi su come non barare (per esempio «la
soglia scelta guardando la selezione si giudica in cassaforte»), che sono informazione di trading e restano.

## Indice
- §0 · Già deciso
- §1 · Testi in alto e glossario
- §2 · Avvio e cella 1
- §3 · Cella 2
- §4 · Cella 3
- §5 · Cella 4
- §6 · Cella 5
- §7 · Cella 6
- §8 · Cella 7
- §9 · Cella 8
- §10 · Cella 9 e i grafici nuovi della cella 1
- §11 · La foto, i test e le misure

Abbreviazioni dei file: **vf** = `engine/vetrina_fabbrica.py`, **ses** = `engine/fabbrica/sessione.py`, **v** =
`engine/vetrina.py` (il Lab), **nb** = il notebook (celle di testo e Avvio), **sch** = `engine/fabbrica/schede.py`.

## §0 · Già deciso

- **D1** % al posto dei bp, dappertutto: nel notebook e nelle schede `.md`. Il valore in % è il valore in bp diviso per
  100, con 2 decimali (61,23 bp → 0,61%). Nelle tabelle dei costi via anche la colonna in pips; i pips restano solo
  nella formula dei lotti per il live. I `.json` non si toccano: nomi dei campi e valori restano.
- **D2** niente filtro «contro tendenza».
- **D4** testi più semplici: glossario del valore standard e «Come leggere» della cella 2 (testi esatti sotto).
- **D5** tabella del ML in percentili («0–10» … «90–100») con la colonna «da qui in su».
- **Cella 1:** due grafici, long e short, una linea per ciascuno dei primi 10 trigger, lordo, con la tratteggiata
  del costo medio (§10).
- **Colonna «Regola»** tolta dalle tabelle della classifica e del portafoglio; le regole in una tabella a parte.
- **Imbuto a trapezi** (§5).

## §1 · Testi in alto e glossario

| voce | scelta | dove |
|---|---|---|
| 1 Pulsante «Open in Colab» | T | nb, cella 0 |
| 2 Introduzione | A a tre frasi: cosa fa, come si usa (▶ in ordine dall'alto), «i numeri descrivono, la decisione è tua». Via Lab separato, registro, «dati dagli exchange» | nb, cella 1 |
| 3 Glossario | T le voci di trading; la condizione di qualità con i numeri veri (1: almeno 100 trade, EV sopra zero, trade migliore ≤ 10% dei guadagni, totale ≥ drawdown; 2: almeno 50 trade, trade migliore ≤ 15%, totale ≥ metà del drawdown) | nb, cella 2 |
| 4 Glossario | X bp, trade sovrapposti, modello, teoria, budget | nb, cella 2 |
| 5 Glossario | A: «asset» e «lista di monete» in una voce; trigger generato, modello ML e flusso in una riga ciascuno (via «Bybit non lo dà») | nb, cella 2 |
| 6 Glossario, t | T con la soglia indicativa (testo esatto sotto) | nb, cella 2 |
| D4 Valore standard | testo esatto sotto | nb, cella 2 |

**t:** «t: quanto il guadagno medio per trade si distingue dal caso. Solo da leggere, non decide. Sotto 1 il risultato
non si distingue dal caso; fra 1 e 2 è debole; sopra 2, per una strategia presa da sola, difficilmente è fortuna. Le
strategie però sono le migliori fra migliaia di prove: anche con t sopra 2 una parte può restare fortuna, per questo
il giudizio è la cassaforte.»

**Valore standard:** «Valore standard: i numeri d'uso comune degli indicatori (per esempio RSI di 14 barre) e
dell'uscita (durata scritta alla cella 3, stop di emergenza). Sono fissi: la fabbrica non cerca i numeri migliori. Solo
nell'altopiano si spostano un po' per vedere se la strategia regge.»

## §2 · Avvio e cella 1 (Dati e classifica)

| voce | scelta | dove |
|---|---|---|
| 7 Markdown dell'Avvio | A a una riga: «premi ▶; nel campo il nome del PC (pc)» | nb, cella 3 |
| 8 «Dati dalla cartella di Google Drive…», «Fabbrica pronta · macchina…» | X | nb, Avvio (la stampa di `v.cartella_dati_avvio` trattenuta con `capture_output`); vf `avvio` |
| 9 «Dati trovati: 35 file» | C | vf `avvio` |
| 10 «Ricerche già fatte» | X (la funzione le ritorna ancora) | vf `avvio` |
| 11 Markdown della cella 1 | A: i tre pezzi, come leggere classifica e grafici, «cambiare un numero delle celle 1–3 = ricerca nuova, le prove si sommano» | nb |
| 12 Le righe «Aggiorno… / Dati aggiornati…» | A a una riga, «Dati aggiornati al 12/12/2026 08:30 UTC, 5 monete»: mentre gira una riga che cambia («Aggiorno BTC…»), alla fine resta quella | vf `aggiorna_dati`, `classifica`, `_RigaCheCambia` (nuova) |
| 13 «Volume comprato a mercato … completo» | X quando è completo; compare solo se mancano barre o qualcosa non torna | vf `_volume_comprato` |
| 14 «Indicatori e colonne di flusso…», «Preparazione … salvati in …» | X (la prima passa nella riga che cambia) | vf `_studio`, `classifica` |
| 15 «Inizio della ricerca…» e la tabella dei tre pezzi | T in una tabella sola (l'inizio e il perché nel titolo) | vf `_pezzi`, `_riga_inizio` |
| 16 Confini dei filtri di flusso | C | vf `_flusso` |
| 17 Riepilogo; primi 20 long e short | T senza la colonna «Regola»; sotto, chiusa, «Le regole dei trigger» (sigla → frase) per i primi 20 di ogni lato | vf `_mostra_classifica`, `_vista_classifica`, `_regole_trigger` (nuova) |
| 18 Nota «Lordo = …» | A, in % (Mattia ha scelto il lordo, §10) | vf `_mostra_classifica` |
| 19 «La classifica intera» | C, senza regole | vf `_mostra_classifica` |
| 20 «Blocchi tolti su M30» | C qui, X nella cella 3 | vf `_blocchi_esclusi`, `ricerca` |

Nelle tabelle della classifica «lordo (bp)» diventa «lordo (%)».

## §3 · Cella 2 (Portafoglio e curva)

| voce | scelta | dove |
|---|---|---|
| 21 Markdown | A con il testo D4 (sotto) | nb |
| 22 «Curva dell'orizzonte…» | X (passa nella riga che cambia, che alla fine si svuota) | vf `curva` |
| 23 Portafoglio long e short | T senza «Regola»; «in comune» e «con» restano | vf `curva`, `_vista_classifica` |
| 24 Grafico | T, lordo | vf `curva` |
| 25 «La curva in numeri» | C con tre colonne: barre, netto (ATR), netto (%); una tabella per lato | vf `curva` |
| 26 Nota sotto il grafico | X | vf `curva` |

**Come leggere (D4):** «La linea blu è il guadagno medio prima dei costi se resti in posizione 1, 2, 3 … barre; la
tratteggiata è il costo. Il guadagno netto è la distanza fra le due. Scegli una durata dove la blu sta ben sopra la
tratteggiata in modo stabile (non un picco isolato), e dove smette di salire: restare di più aggiunge rischio senza
guadagno. Per esempio long: netto 0,04 a 21 barre, 0,10 a 45 e poi piatto → 45. Se un lato non sta mai bene sopra il
costo, puoi non usarlo (0 trigger alla cella 2).»

Netto = lordo − costo − funding, gli stessi numeri della curva di oggi.

## §4 · Cella 3 (La ricerca)

| voce | scelta | dove |
|---|---|---|
| 27 Markdown | A: «fa la ricerca; non c'è niente da decidere qui; se la fermi, rilancia e riparte» | nb |
| 28 Riga iniziale | A a «Durata 21 barre long, 21 short · circa 2 minuti». Via teorie massime, tetto, impronta | vf `ricerca` |
| 29 Avanzamento e «finita» | T | vf `_stampa_avanzamento` |
| 30 «5.517 prove … 2,6 minuti» | T in una riga; via la frase sui valori degeneri | vf `ricerca` |
| 31 «Valori degeneri tolti all'avvio» | X | vf `ricerca` |

## §5 · Cella 4 (L'imbuto)

| voce | scelta | dove |
|---|---|---|
| 32 Figura | imbuto a trapezi: a ogni livello il numero grande e una frase semplice («si tengono i 20 migliori trigger», «2 anni di dati nuovi: 86 passano», «86 strategie = 9 idee diverse»); colore per pezzo di dati (ricerca, selezione, cassaforte); larghezze a gradini uguali, non in proporzione | vf `imbuto`, `_figura_imbuto` (nuova) |
| 33 Tabella «passo / quante» | X (la funzione la ritorna ancora) | vf `imbuto` |
| 34 «Un imbuto che resta vuoto non è un errore: è una risposta» | T | vf `imbuto` |
| 35 «I motivi di scarto» | C | vf `imbuto` |

## §6 · Cella 5 (Le strategie rimaste)

| voce | scelta | dove |
|---|---|---|
| 36 Markdown | A (via «stessa famiglia», scartate, conto delle prove) | nb |
| 37 Titolo | A a «Le strategie rimaste» | vf `strategie_rimaste` |
| 38 Tabella delle scelte | T con la regola intera; X «esito», X «trade / EV / t ricerca»; EV in % | vf `strategie_rimaste` (la tabella ritornata non cambia) |
| 39 Nota | A: «passa chi supera la condizione 2 con EV netto sopra zero»; conto delle prove e soglia del t restano nella scheda | vf `strategie_rimaste` |
| 40 «Moneta per moneta» | C, EV in % | vf `_per_moneta` |
| 41 «Stessa famiglia» | X (il numero resta nella colonna «simili») | vf `strategie_rimaste` |
| 42 «Le scartate» | X (i motivi sono nell'imbuto) | vf `strategie_rimaste` |

## §7 · Cella 6 (Il ML)

| voce | scelta | dove |
|---|---|---|
| 43 Markdown | A con D5 | nb |
| 44 Righe di attesa, «Modelli addestrati … ml.json», impronta nel titolo | X | vf `ml` |
| 45 «Addestrato su 13.222 casi …» | A a «ha imparato su 13.222 eventi della ricerca; in selezione 7.500 eventi con un voto» | vf `ml` |
| 46 Tabelle dei decili | T in percentili (D5): righe «percentile 0–10» … «90–100», casi, netto in ATR e in %, più «da qui in su» = la media del netto in ATR di tutti i casi con percentile ≥ il limite basso della riga (il risultato con quella soglia) | vf `ml`, `engine/fabbrica/ml.py` `tabella_percentili` (nuova) |
| 47 «Le strategie ML» | T, EV in % | vf `ml` |
| 48 «Il numero serve alla 7 e alla 8…», «La soglia l'hai scelta guardando la selezione…» | T | vf `ml` |

## §8 · Cella 7 (La cassaforte)

| voce | scelta | dove |
|---|---|---|
| 49 Markdown | A | nb |
| 50 Titolo | A a «La cassaforte · dal 28/07/2025 al 12/12/2026» | vf `cassaforte` |
| 51 Tabella; «Moneta per moneta»; buy & hold | T (EV in %); C; T in % | vf `cassaforte`, `_per_moneta` |
| 52 Nota | A a «passa chi ha EV netto sopra zero» | vf `cassaforte` |

## §9 · Cella 8 (MM, stress test, verifica)

Le voci 54–63 stanno dentro `v.money_management_trade`, la funzione del Lab: si fanno con il parametro facoltativo
`vista_corta` (False di base = il Lab com'è; la fabbrica lo passa True da `ses.money_management`). Per mettere un testo
in una sezione chiusa, `v._dettaglio` prende il parametro facoltativo `testo` (None di base = com'è).

| voce | scelta | dove |
|---|---|---|
| 53 Markdown | A | nb |
| 54 «Capitale iniziale 10.000 $ · drawdown accettato…» | A a capitale, drawdown accettato, modello | v `money_management_trade` |
| 55 «I due modelli a confronto» e la sua nota | T | — |
| 56 «Il rischio dei tuoi trade» | C | v `money_management_trade` |
| 57 «Ha deciso: …» | T | — |
| 58 «Rischio in percentuale contro stessa esposizione» e la sua nota | X (calcolato come prima, nel risultato) | v `money_management_trade` |
| 59 Grafico della scelta della percentuale, grafico del conto | T | — |
| 60 «Con il 0,50% di rischio per trade» | T senza le righe dei lotti (restano nel riassunto) | v `money_management_trade` |
| 61 «Dove cade l'out-of-sample…» | T | — |
| 62 «Tabella di controllo per il live», «Per il live: lotti = …» | C, insieme | v `money_management_trade`, v `_dettaglio` |
| 63 «Cosa stai guardando / Come capire se è buono / Cosa fare adesso» e «Limiti da conoscere» | A a tre righe in tutto | v `money_management_trade` |
| 64 «In-sample = selezione…», «Più strategie o più monete insieme…» | A a due righe | vf `mm_e_stress` |
| 65 Stress test | X esposizione e lotti consigliati (calcolati come prima, nel riassunto); X la figura «Yardstick»; C sintesi, tabella di controllo, drawdown simulato e 100 curve; A i testi; drawdown e importi in **dollari** = bp × la cifra a trade della curva senza MM ÷ 10.000 | ses `stress_test` |
| 66 «Quanto ha portato ogni strategia» | T solo con un portafoglio; l'avviso sui membri T | vf `mm_e_stress` |
| 67 Verifica dei trade | A a una riga, «Verifica: tutte le regole OK, 5 monete, 1.750 trade»; il dettaglio di una moneta solo se una regola non è OK; uscite e segnali C, una tabella per tutte le monete; costi medi per trade C, una tabella sola, in %; nota sul funding e «mark price» X | ses `verifica_trade` (la verifica del Lab gira com'è, senza mostrare; la fabbrica mostra i suoi risultati) |
| 68 «Riassunto salvato: …» | X | vf `mm_e_stress` |

Le figure delle sezioni chiuse (stress test) si mettono nella sezione come immagine: vf `_dettaglio_figure` (nuova).
La cifra a trade è quella della linea «senza MM» del grafico del conto (`mm["senza_mm"]["cifra"]`); se manca (nessuna
percentuale rispetta il drawdown, o nessun trade fuori campione), lo stress test resta in % della cifra di un trade
(D1).

## §10 · Cella 9 e i grafici nuovi della cella 1

| voce | scelta | dove |
|---|---|---|
| 69 Cella 9 | A: solo il nome del file della scheda; la scheda sotto T | vf `schede` |
| 70–71 Grafici della cella 1 | due figure, long e short; in ognuna una linea per ciascuno dei primi 10 trigger della classifica: il guadagno medio **lordo** in ATR a 1, 2, … 2 × H teorico barre, sul pezzo di ricerca, calcolato come la curva della cella 2 ma trigger per trigger; la tratteggiata del costo medio dei 10 insieme (come la cella 2), la riga verticale all'H teorico, la legenda con la sigla. Non è una prova: non va nel conto | vf `_grafici_classifica` (nuova); `engine/fabbrica/ricerca.py` `curve_trigger` (nuova); `engine/fabbrica/classifica.py` `curva_orizzonte` (il calcolo per gruppi, stessi numeri) |
| D1 Schede `.md` | EV, lordo, buy & hold e stress test in % (bp ÷ 100); il `.json` resta com'è | sch `testo_md` |

## §11 · La foto, i test e le misure

- **La foto** (`foto_test/celle_5_8_9.pkl`): `mm/<strategia>.json` e tutti i numeri identici al bit. Si aggiornano solo
  le voci di presentazione, in un commit a parte, con l'elenco voce per voce di cosa è cambiato. Per ogni tabella
  passata in %, il test controlla che ogni valore sia il bp di prima diviso 100.
- **Test nuovi:** cella 1 con due figure da 10 linee; nessuna colonna «Regola» nelle tabelle delle celle 1 e 2; «da qui
  in su» uguale alla media fatta a mano; dollari dello stress test = bp × cifra ÷ 10.000; la verifica in una riga quando
  tutto è OK e con il dettaglio quando una regola è forzata a non OK; il Lab con i suoi valori di default invariato.
- **Misure prima/dopo** sui dati sintetici (`engine/fabbrica/sintetici`): tempo della cella 1 e della cella 8, peso del
  notebook salvato (MB).
