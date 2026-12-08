# 00 · Scopo del progetto e stato attuale

**REGOLA DI MATTIA (20/11/2026), PRIMA DI TUTTE: tutto DEVE essere super semplice e intuitivo, anche per un non esperto: la pipeline, il notebook, la documentazione e la logica con cui si costruisce il codice. Una strada sola, uguale per tutti i casi; niente interruttori, gate interni, eccezioni o trattamenti diversi per cose che fanno lo stesso lavoro. Ogni passo si deve poter dire in una frase. Una complicazione si propone solo con il vantaggio concreto, e decide Mattia prima che venga scritta. Nel dubbio, la versione più semplice.**

**REGOLA DI MATTIA (06/12/2026): non aggiungere pezzi che possono compromettere inutilmente la pipeline. Ogni controllo, filtro, soglia o confronto in più scarta strategie; messi in fila rendono la ricerca tarata per non far passare niente (un "overfitting al contrario"). Un pezzo nuovo si propone con cosa può scartare e il vantaggio concreto; decide Mattia; nel dubbio non si aggiunge.**

## Scopo

Uno strumento per scovare strategie di trading: non è la ricerca di un edge su un symbol. Perimetro: solo crypto da
exchange (Binance e Bybit, spot e perpetual). Il lato broker è sospeso dal 20/10/2026.

> **I risultati sui dati non sono il metro di giudizio del progetto.** Servono a collaudare il tool e si riportano come
> collaudo, non come verdetto. Non si commenta se un sistema «tiene», non si propone di cambiare asset o approccio. La
> decisione di ricerca è di Mattia.

## Stato al 07/12/2026

- **La fabbrica di strategie** (`81_FABBRICA_STRATEGIE.md`, notebook `Fabbrica_Strategie_Crypto.ipynb`) è il lavoro
  vivo: lavora su 5 monete insieme (Binance perp BTC, ETH, XRP, SOL, ADA) e decide l'ATR.
- **Flusso nuovo deciso** (`86_INCARICO_FLUSSO_INTRADAY.md` §7). Il codice è ancora quello di `81_FABBRICA` §3, con la
  rosa netta e l'ottimizzatore genetico, fino alla PR del flusso nuovo.
- Il volume comprato a mercato (`TakerBuyVolume`) e le colonne di flusso (`indicatori.colonne_flusso`) sono nel codice,
  non ancora usati.
- **Notebook sospesi**, in `archivio/`: Lab Crypto, Grid Search, Mappa delle anomalie, Collaudo del catalogo, Lab
  broker. Non si mantengono e non si fanno prove di identità. I moduli di `engine/` restano tutti.
- Versioni bloccate: `TA-Lib==0.8.1`, `backtesting==0.6.6`, `numba==0.68.0`.

## Dove stanno i documenti

- `docs/`: `00` (questo) e `00_ARCHIVIO` (riferimenti e storia), `02` criteri di giudizio, `10` e `11` dati, `20`
  condizioni di tempo, `21` collaudo del catalogo, `50` e `GUIDA_ANALISI_FONTI` fonti, `51` indicatori TradingView, `60`
  money management, `74` registro delle ipotesi, `81` la fabbrica, `86` flusso intraday, `93` quarantena e costi.
- `docs/archivio/`: le proposte e gli incarichi delle fasi chiuse (`61`–`73`, `75`–`80`, `81` confidenza, `82`, `83`,
  `87`). Ogni rimando a quei numeri, anche nel codice, vale per quella cartella.

## Prossimo passo

La proposta del flusso nuovo, `docs/89` (solo testo, poi il via di Mattia e il codice).
