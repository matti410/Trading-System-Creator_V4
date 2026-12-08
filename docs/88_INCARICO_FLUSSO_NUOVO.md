# 88 · Incarico: il flusso nuovo (fabbrica e ML)

**Incarico del 07/12/2026** (Mattia e il revisore, per Claude Code). **Repo: V4.** Bozza decisa da Mattia il 07/12;
concetto in `docs/86` §7. Lavoro grande:
1. proposta in `docs/89_PROPOSTA_FLUSSO_NUOVO.md`, solo testo, nessun codice;
2. revisione;
3. via di Mattia;
4. codice su un ramo, collaudo, suite completa, PR in bozza;
5. merge fatto da Mattia.

**Da leggere, e solo questo:** `CLAUDE.md`, `docs/00`, `docs/86` §3 e §7, `docs/81_FABBRICA_STRATEGIE.md` §2–§5, questo
file. Per i riusi, firme e docstring dei file nominati qui sotto. `docs/archivio/82` e `docs/archivio/85` (PR #127,
chiusa senza unire) solo se serve la storia di un pezzo.

**Regole che valgono sopra tutto:** la regola del 20/11 (tutto super semplice, una strada sola) e la **regola del
06/12: nessun pezzo in più.** Ogni pezzo nuovo che la proposta aggiunge oltre questo file si presenta con cosa può
scartare e il vantaggio concreto, e decide Mattia.

«Portafoglio di trigger» = i trigger scelti da Mattia al passo 4; non è la rosa di `docs/82` §15, che si toglie.

## §1 · I passi (una frase ciascuno, con cosa si riusa e cosa si toglie)

| # | Passo | Si riusa | Si toglie |
|---|---|---|---|
| 1 | **Dati:** le 5 monete, il timeframe scelto, tre pezzi (ricerca 51%, selezione 29%, cassaforte 20% sigillata). | `dati.carica_pezzi`, `aggiorna_dati` (con `TakerBuyVolume`), confini, permesso della cassaforte | niente |
| 2 | **Config:** Mattia scrive un orizzonte teorico H, in barre (es. 21): serve solo alla classifica. | `config.py`, impronta, budget | nel campo `rosa`: i 3 orizzonti (4/16/32), `soglia_famiglia`, `rho_max` |
| 3 | **Event study (cella 1):** per ogni trigger (catalogo e generati) e lato, sul pezzo di ricerca: eventi e guadagno medio lordo a H barre, in ATR con i bp accanto; il costo medio accanto, solo da leggere. | `generatore.togli_degeneri` e `segnali_trigger`; `rosa_lista.base_moneta` (rendimento in ATR, ATR al segnale, quarantena, orologio comune); `min_eventi` = 200 | nella misura: mercato della stessa ora, costo, t netto e soglia 1,96, due metà, famiglie, rho; i processi in parallelo (D13) |
| 4 | **Classifica e scelta:** per lato, i trigger sopra zero dal più alto; Mattia sceglie quanti long e quanti short: è il portafoglio. | salvataggio e rilettura (`ricerca.scrivi_rosa` / `leggi_rosa`), conto delle prove solo da leggere | `orizzonti_rosa` a più orizzonti; nessuna esclusione per i costi |
| 5 | **Curva dell'orizzonte:** per lato, il guadagno medio lordo di tutti gli eventi del portafoglio insieme, a ogni H da 1 a 2 × H teorico, con il costo medio accanto; Mattia guarda la curva e sceglie un H per il long e uno per lo short. I trigger non cambiano. | la misura del passo 3, ripetuta barra per barra | niente |
| 6 | **Fabbrica, filtri a rotazione (cella 2):** trigger da solo, +1 filtro, +2 filtri sulle 150 migliori; ogni teoria al netto vero (commissione, passo, funding intero). Fra i filtri anche i 10 stati del flusso. | `generatore.teorie_turno_1/2`, `ValutatoreLista` (motore veloce), qualità 1, budget, ripresa | uscite X1 e X3 |
| 7 | **Uscita:** a H barre del suo lato, con lo stop di emergenza al 90° percentile delle escursioni delle ultime 500 barre. | uscita X0, durata, `perc_stop` = 90, target spento | niente |
| 8 | **Filtri di flusso:** `sbil_14` e `pct_14` in tre fasce (terzili del solo pezzo di ricerca, uguali per tutte le monete), `accordo_14` sì/no, `assorb_14` sopra o sotto la mediana: 10 blocchi filtro (`docs/86` §3). | `indicatori.colonne_flusso` (`FINESTRE_FABBRICA`), `verifica_lookahead` e `verifica_degenerazione` | niente |
| 9 | **Altopiano:** la strategia regge con i valori vicini (±15% dei quattro blocchi con parametri e della durata, stop 80 e 95). | `ricerca.vicini`, `giudica_altopiano` | niente |
| 10 | **Selezione:** qualità 2, test individuale, famiglie fra le strategie. | `selezione.seleziona` | il gemello (§4) |
| 11 | **Cassaforte, MM, stress, schede** (celle 5–7). | tutto com'è | niente |
| 12 | **ML, i casi:** ogni evento dei trigger del portafoglio, per lato; etichetta = rendimento netto vero in ATR dello stesso trade della fabbrica (uscita a H del lato, stop di emergenza), evento per evento, meno commissione, passo e funding vero. | `base_moneta`, lo stop del valutatore, `exchange.funding_per_trade`, `dati.orologio`, i pezzi | da `docs/85`: etichetta «batte il mercato della stessa ora», Q9, un modello solo per i due lati |
| 13 | **ML, le feature:** i filtri della fabbrica (sì/no alla barra del segnale), quale trigger ha dato il caso, le colonne di flusso continue a 5/14/50/200 barre. | maschere dei filtri dalla cache dei blocchi, `indicatori.colonne_flusso` (`FINESTRE_ML`) | niente |
| 14 | **ML, il modello:** un LightGBM per il long e uno per lo short, profondità 3 (D4), parametri fissati prima, addestrato sul pezzo di ricerca; impara se il netto vero è sopra zero, ogni caso pesa \|netto\|: a ogni trade dà una probabilità. | il peso del rendimento (deciso il 01/12) | logistica di controllo, XGBoost, AdaBoost (per ora) |
| 15 | **ML, selezione (dati non visti):** previsioni sui casi della selezione; percentile di ogni trade sugli ultimi 500 trade del lato (§4); tabella dei 10 decili (trade, netto medio), solo da leggere; Mattia scrive per lato la soglia di percentile da cui si entra; i trade con il motore, uno alla volta per moneta, costi veri. | `ValutatoreLista.valuta` con i segnali dati, `selezione.pezzo_selezione` | 18 strategie, regola del t più alto e gemello ML di `docs/85` |
| 16 | **ML, giudizio:** una volta in cassaforte, dopo il sigillo: netto con costi veri e test individuale come la fabbrica; buy & hold accanto, solo da leggere; poi MM e scheda come la fabbrica. | `cassaforte.py` (sigillo, registro), `giudizio.t_stat`, il buy & hold di `vetrina.py` | niente |

Al passo 3: con la salita 2023–2025 molti long saranno sopra zero e pochi short. È atteso: la classifica li ordina
comunque. Al passo 5: la media è su tutti gli eventi insieme (un trigger frequente pesa di più, come nei casi del ML);
il guadagno lordo in ATR tende a crescere con le barre in posizione: si vede sulla curva e sceglie Mattia.

## §2 · Codice da togliere (nella stessa PR del flusso nuovo)

| file | si toglie | resta |
|---|---|---|
| `engine/fabbrica/rosa_lista.py` | `scegli_rosa`, `_motivo`, `_due_meta`; nella misura: t per trigger (`errore_sovrapposti`), serie giornaliere per rho, mercato della stessa ora, costo nel giudizio | `base_moneta`, la misura del guadagno lordo, i processi |
| `engine/fabbrica/generatore.py` | `rosa_dei_trigger` (diventa la classifica), `orizzonti_rosa` a più orizzonti | degeneri, segnali, teorie dei due turni |
| `engine/fabbrica/config.py` | in `ROSA_STANDARD`: `orizzonti_barre`, `soglia_famiglia`, `rho_max` e i loro controlli | `min_eventi`, `catalogo_generato`; versione nuova (le ricerche vecchie restano su disco) |
| `engine/fabbrica/blocchi.py` | `ORIZZONTI_STANDARD`; X1 e X3 dalla config standard della fabbrica | X1 e X3 nel catalogo |
| `engine/fabbrica/ricerca.py` | in `prepara`: la rosa a più orizzonti, l'arresto per «nessun trigger con t ≥ 1,96»; `cerca` | salvataggio e rilettura, conto delle prove |
| `engine/fabbrica/ottimizzatore.py`, `funzioni_prova.py`, `test_fabbrica_ottimizzatore.py` | `genetico` e tutto ciò che serve solo a lui (Mattia, 07/12: ogni teoria ha un punto solo; le combinazioni trigger/filtro le provano già i due turni) | i tipi `Spazio`, `Intero`, `Categoria`, `Reale` usati dai blocchi |
| `engine/vetrina_fabbrica.py` | la schermata della rosa (`_soglia_rosa`, `_rosa_vuota`, `_tabella_rosa`, la riga dei costi della rosa) | tutto il resto; nuove: classifica e curva |
| `engine/fabbrica/gemello.py`, `test_fabbrica_gemello.py` | il gemello a ingresso casuale, in fabbrica e nel ML (Mattia, 08/12: non gli serve) e le sue righe in celle, schede e cartella della ricerca | — |
| suite `test_fabbrica_*` | i collaudi della rosa netta e del genetico | `test_rosa.py` (la rosa del Lab, sospeso) |
| notebook della fabbrica e `docs/81` §2–§5 | i testi su rosa, orizzonti 4/16/32, X1, X3, genetico | — |

## §3 · Cosa contiene la proposta (`docs/89`)

Per ogni passo di §1: come si fa, cosa si riusa (file e funzione), cosa è nuovo (file, funzioni con firma e cosa
restituiscono), come si collauda. In più:
- **dove Mattia scrive i numeri** (H teorico, quanti trigger per lato, H long e H short, la soglia di percentile del ML) e come
  entrano nella config e nell'impronta, con le celle del notebook in ordine e la bozza dei markdown (Cosa fa / Come
  leggere / Poi, massimo 6 righe);
- **il ML in una cella nuova** del notebook della fabbrica, dopo la ricerca, e come le celle 5–7 accettano le
  strategie ML;
- **confini senza fughe:** nessun caso della ricerca con l'uscita nel pezzo di selezione; terzili e mediane del flusso
  solo dal pezzo di ricerca; maschere e colonne allineate per data e ora, mai per posizione (errore delle 300 barre
  della Fase B); collaudi sui dati veri, non solo su dati inventati;
- **il conto delle prove:** come si contano le prove della classifica, della curva, della fabbrica e del ML (solo da
  leggere, come oggi);
- **tempi e memoria misurati** su H1 con 5 monete (cella 1, curva, cella 2, ML), PC con 16 GB di RAM;
- **le prove di identità:** cosa resta uguale al bit (valutatore, selezione, cassaforte, MM) e su cosa si collauda;
- **le domande aperte per Mattia**, ognuna con le opzioni e un consiglio; nessuna scelta presa al posto suo;
- **i lavori**, se la proposta li divide, con i tempi stimati.

Le installazioni nuove (LightGBM) si dicono con il comando esatto e la versione da bloccare.

## §4 · Decisioni di Mattia sulla proposta `docs/89` (08/12/2026)

Valgono sopra `docs/89` dove divergono. Regola ripetuta da Mattia: **semplice, niente sovrastrutture e retrocontrolli.**

- **Soglia di ingresso del ML, impostabile:** per ogni lato Mattia scrive un percentile (es. 70) nella cella del ML; si
  entra solo nei trade con probabilità a quel percentile o sopra. La tabella dei 10 decili resta, solo da leggere.
- **Percentile «rolling» (D5):** il percentile di un trade si misura contro le probabilità degli **ultimi 500 trade dello
  stesso lato**, guardando solo indietro (10 gruppi = i decili). La finestra parte dalla selezione: i primi 500 casi la
  riempiono e lì non si entra; le probabilità sulla ricerca non si usano (il modello le ha viste). In cassaforte la
  finestra continua da dove finisce la selezione. Al posto dei bordi fissi presi dalla selezione.
- **MM:** si applica alla curva di equity **fuori campione = selezione più cassaforte**, per la fabbrica e per il ML (una
  strada sola; sostituisce D7). Si mostrano due curve: con MM e senza.
- **D17 (rischio del MM):** la frazione f si sceglie con il Monte Carlo sui **soli trade della selezione** (regola di
  oggi: la più alta con il drawdown al 95° percentile entro il limite di Mattia), poi si applica a tutta la curva fuori
  campione, selezione più cassaforte: il pezzo in cassaforte è la verifica pulita del MM.
- **D18 («senza MM»):** ogni trade vale la **stessa cifra in dollari**, su tutte le monete.
- **D8:** il conto delle prove resta com'è; **nessuna prova in più** per la curva e per i decili.
- **D9 e gemello:** il gemello a ingresso casuale **si toglie del tutto**, anche dalla fabbrica (§2). Accanto al ML solo il
  buy & hold.
- **D10:** buy & hold per moneta più la media, come proposto.
- **D13:** via i processi in parallelo dalla classifica.
- **D1, D2, D3, D4, D6, D11, D12, D14, D15, D16:** come i consigli di `docs/89` (D4 = profondità 3, 8 foglie, 200 alberi,
  passo 0,05, almeno 200 casi per foglia; D16 = due PR, prima la fabbrica (A), poi il ML (B)).
