# Istruzioni per Claude Code — Trading-System-Creator_V4

**REGOLA DI MATTIA (20/11/2026), PRIMA DI TUTTE: tutto DEVE essere super semplice e intuitivo, anche per un non esperto: la pipeline, il notebook, la documentazione e la logica con cui si costruisce il codice. Una strada sola, uguale per tutti i casi; niente interruttori, gate interni, eccezioni o trattamenti diversi per cose che fanno lo stesso lavoro. Ogni passo si deve poter dire in una frase. Una complicazione si propone solo con il vantaggio concreto, e decide Mattia prima che venga scritta. Nel dubbio, la versione più semplice.**

**REGOLA DI MATTIA (06/12/2026): non aggiungere pezzi che possono compromettere inutilmente la pipeline. Ogni controllo, filtro, soglia o confronto in più scarta strategie; messi in fila rendono la ricerca tarata per non far passare niente (un "overfitting al contrario"). Un pezzo nuovo si propone con cosa può scartare e il vantaggio concreto; decide Mattia; nel dubbio non si aggiunge.**

L'utente (Mattia) NON è un informatico. Rispondi sempre in italiano e, a ogni passo,
spiega in parole semplici: cosa hai fatto, come eseguire ogni comando, cosa dovrebbe
vedere come risultato. Ragiona come un trader algoritmico esperto.

## Il progetto
Strumento Python per scovare strategie di trading. Perimetro: crypto da exchange (Binance, Bybit; spot e perpetual;
BTC, ETH, SOL, XRP; per la fabbrica anche ADA perpetual di Binance) e CFD del broker MT5 PEPPERSTONE_RAZOR (solo la
fabbrica). Dataset di sviluppo: BINANCE_PERP_BTCUSDT.
Il lato broker del Lab resta sospeso dal 20/10/2026: file nel repo, regole in docs/00_ARCHIVIO.md.
Regola che viene prima di tutte (docs/00): i risultati sui dati NON sono il metro di
giudizio del progetto; niente commenti tipo "la strategia tiene/non tiene" né proposte
di cambiare asset se non richiesti.
Regola di progetto (Mattia, 10/11): la pipeline deve essere IL PIÙ SEMPLICE POSSIBILE, mantenendo il livello di
qualità dei risultati più alto possibile. Niente blocchi, conferme o meccanismi non richiesti: si propongono a Mattia
e si decidono insieme.

## Cosa leggere
- SEMPRE, e solo: questo CLAUDE.md e docs/00_SCOPO_E_STATO.md (lo stato attuale, una pagina).
- Il resto solo se il lavoro lo richiede, e solo le sezioni utili (ogni documento lungo ha l'indice dei paragrafi in
  testa): la fabbrica → docs/81_FABBRICA_STRATEGIE.md e docs/86; criteri di giudizio e unità → docs/02; money
  management → docs/60; riferimenti e storia → docs/00_ARCHIVIO.md.
- I documenti delle fasi chiuse stanno in docs/archivio/: ogni rimando a quei numeri, anche nel codice, vale per quella
  cartella. «docs/81» da solo indica la proposta sulla confidenza in docs/archivio/; la fabbrica si cita sempre per
  nome intero, docs/81_FABBRICA_STRATEGIE.md.
- I resoconti delle fasi chiuse (segnati *resoconto* negli indici) non si rileggono.
- Se un incarico elenca cosa leggere, si legge solo quello.

## Lavori piccoli e grandi
Lavori piccoli: niente proposta in docs; una descrizione breve in chat, il via di Mattia,
poi il codice. La proposta in docs (studio, domande, decisioni) resta per i lavori grandi.

## Articoli e fonti
Linea ferma: se Mattia porta una fonte, il processo è in docs/50.

## Regole di codice
- Parametri fissati a priori, mai ottimizzati sui dati.
- Nuovi indicatori solo in engine/indicatori.py. Eccezione: gli indicatori e i trigger GENERATI (docs/83) stanno in
  engine/generatore/ e nel file dati_catalogo/generati_v<versione>.json; non si scrivono a mano.
- Condizioni nei dizionari di entry_long.py, entry_short.py, filter_conditions.py, exit_*.py.
- Modifiche all'engine il più possibile additive; se non lo sono, dichiaralo.
- Nessun lookahead: ogni condizione passa verifica_lookahead e verifica_degenerazione.
- Il pip è FISSO per symbol: l'unica fonte è engine/simboli.py (pip_symbol, info_symbol). Mai dedurlo dal prezzo; un
  symbol fuori tabella deve fermarsi con errore. I symbol da exchange stanno in SIMBOLI_EXCHANGE, LOTTI_EXCHANGE,
  LEVA_EXCHANGE (valori letti dall'exchange con ccxt, nome EXCHANGE_MERCATO_COPPIA, es. BINANCE_PERP_BTCUSDT).
- Prima di ogni commit lancia la suite rapida (su Windows con PYTHONIOENCODING=utf-8):
  l'ultima riga di ognuno deve essere "RISULTATO: n/n test superati" con n = totale.
  Se un test fallisce, fermati e spiega.
- Durante il lavoro basta la suite rapida, `python suite_rapida.py` (le suite legate al codice cambiato, 2-3 minuti).
  La completa, `python suite_rapida.py --tutte` (3 suite alla volta, circa 28 minuti; alla fine «SUITE COMPLETA: n/n»),
  e' obbligatoria prima di ogni Pull request.
- Tutte le suite test_*.py si lanciano comunque, comprese quelle sui symbol del broker (non chiedono MT5): se una si
  rompe, si e' toccato codice condiviso.

## Dati
- CFD: li scarica la cella 1 da MetaTrader 5 aperto sul PC, in sola lettura (mai ordini).
- Crypto: i dati si scaricano solo con scarica_dati_crypto.py, sul PC (Binance e Bybit bloccano Colab): 16 symbol = Binance e
  Bybit x spot e perpetual x BTC, ETH, SOL, XRP, M15 dal 2/1/2020, piu' BINANCE_PERP_ADAUSDT per la fabbrica. Date gia'
  in UTC, nessun rollover.
- ccxt, funzioni ammesse (tutte pubbliche, sola lettura): load_markets, fetch_ohlcv,
  fetch_funding_rate_history. MAI chiavi API, MAI funzioni di ordine o di saldo.
- I dati scaricati vanno in dati/ (non vanno su GitHub, è nel .gitignore).
- I notebook leggono dati/{symbol}_{timeframe}.csv: in locale dalla cartella dati/,
  su Colab da Google Drive (Il mio Drive/Trading-System-Creator_V4/dati/).
- I CSV di Binance hanno la colonna TakerBuyVolume (volume comprato a mercato, dalla risposta grezza della stessa
  fetch_ohlcv; vuota su Bybit); leggi_csv non la legge (docs/87 §2).
- Costi: commissione taker per lato dal listino ufficiale, livello base (COMMISSIONI in engine/exchange.py); valori
  nuovi solo dal listino, con la fonte.
- Il funding dei perpetual e' contato (dati/<SYMBOL>_FUNDING.csv).
- Leva: mai oltre il tetto italiano (perpetual 2, spot 1).
- Dopo ogni download: controlla buchi e barre in quarantena (docs/10, docs/11) e riporta il risultato.

## Il notebook
- Un solo notebook vivo: Fabbrica_Strategie_Crypto.ipynb (la fabbrica, docs/81_FABBRICA_STRATEGIE.md); le celle
  chiamano solo engine/vetrina_fabbrica.py. La fabbrica lavora su crypto e CFD, su una lista di simboli di un profilo
  (profili/; di base Binance perp BTC, ETH, XRP, SOL, ADA) e decide l'ATR.
- Gli altri notebook stanno in archivio/, sospesi: non si aggiornano, non si collaudano, niente prove di identità.

## Git e invio su GitHub (procedura completa)
1. Parti da main aggiornato: `git switch main`, `git fetch origin --prune`,
   `git merge --ff-only origin/main`.
2. Un ramo per argomento (es. articolo-NN-nome): `git switch -c <ramo>`. Mai lavorare su main.
3. Fai le modifiche, lancia la suite rapida (vedi sopra); se un test fallisce, fermati.
4. Commit con messaggio chiaro in italiano, uno per gruppo di modifiche; mai --force;
   mai cancellare file senza chiedere.
5. Invio: o Mattia clicca Publish Branch in VS Code, o lo fai tu con
   `git push -u origin <ramo>` e `gh pr create --base main` (GitHub CLI è collegato come
   matti410; in una shell aperta prima dell'installazione ricarica il PATH).
6. Spiega a Mattia cosa cliccare su GitHub: Compare & pull request → controlla
   `base: main ← compare: <ramo>` → Create pull request → guarda Files changed →
   Merge pull request → Confirm merge → (facoltativo) Delete branch.
   Il Merge lo fa SEMPRE Mattia.
7. Dopo il merge: `git switch main`, `git fetch origin --prune`,
   `git merge --ff-only origin/main`, `git branch -d <ramo>`.
