# docs/103 · Guida: il bot della fabbrica sulla VM

Come far girare sulla VM Windows, su un conto **demo** Pepperstone, le strategie esportate dalla cella 10 del notebook
della fabbrica. Una cosa per paragrafo, con cosa devi vedere. Il progetto è descritto in docs/103_PROPOSTA_BOT.md.

**Indice:** §0 Più bot per conto · §1 Python e l'ambiente · §2 MetaTrader 5 · §3 Il repo al commit giusto ·
§4 Le credenziali · §5 La cartella esportata e il .bat · §6 L'avvio e il log · §7 L'avvio automatico (facoltativo) ·
§8 Aggiornare · §9 Fermare · §10 I file che il bot scrive

---

## §0 · Più bot per conto

**Sullo stesso conto possono girare più bot** (decisione di Mattia, 20/12; `docs/104_PROPOSTA_PIU_BOT.md`), avviati anche
in giorni diversi e tutti sullo stesso MT5 aperto. Ogni bot è una cartella esportata con il suo `.bat`.

- **Il capitale si divide in parti uguali:** ogni bot calcola i lotti su saldo del conto ÷ bot attivi. Il conto si rifà a
  ogni ingresso. Le posizioni già aperte non cambiano.
- **La cartella comune** (`C:\bot\attivi`, voce `ATTIVI` del `.bat`): ogni bot ci tiene un file, scritto all'avvio, e
  ogni minuto ne rinnova la data: così gli altri sanno che c'è. Deve essere **la stessa per tutti i bot dello
  stesso conto**; un altro conto vuole un'altra cartella. Il bot la crea da solo: non serve toccarla.
- **Una strategia sta in un bot solo:** se un altro bot attivo ha una sua strategia, il bot non parte e dice quale.
- **Il saldo:** più bot vuol dire meno capitale a testa, e sotto il lotto minimo l'ingresso salta. Vedi §2, punto 1.
- **Niente trade a mano** sullo stesso conto: cambierebbero saldo e margine di tutti i bot.

Il bot manda ordini veri sul conto a cui MetaTrader 5 è collegato. Prima di avviarlo controlla che sia il conto **demo**.
Il bot controlla solo che il server sia quello del profilo (`PepperstoneUK-Demo`).

## §1 · Python e l'ambiente

1. Installa Miniconda (per il tuo utente) da <https://docs.anaconda.com/miniconda/>. Lascia le scelte di base.
2. Apri «Anaconda Prompt» dal menu Start e crea l'ambiente `bot` con le versioni bloccate del progetto:

   ```
   conda create -n bot python=3.12 -y
   conda activate bot
   pip install TA-Lib==0.8.1 numba==0.68.0 lightgbm==4.7.0 MetaTrader5==5.0.6231 pandas numpy scipy
   ```

   **Cosa devi vedere:** alla fine «Successfully installed …», senza righe rosse «ERROR».
3. Le altre librerie che il motore usa si installano dal repo (§3): `pip install -r requirements.txt` dentro la cartella
   del repo, se il file c'è. Se all'avvio il bot si ferma con «No module named …», installa quel nome con `pip install`
   e riavvia.

## §2 · MetaTrader 5

1. Installa MetaTrader 5 di Pepperstone e accedi al conto **demo** (server `PepperstoneUK-Demo`).
   **Il saldo del demo** si sceglie quando apri il conto, con la tabella del lotto minimo di
   `docs/104_PROPOSTA_PIU_BOT.md` (§1.1): se il saldo è piccolo, molti ingressi saltano perché i lotti sono sotto il
   minimo del broker. Con più bot sullo stesso conto ognuno usa saldo ÷ numero di bot, quindi serve un saldo più alto:
   per esempio **100.000 $ per 8 bot** (12.500 $ a bot). Con quel saldo e il rischio 0,5% a trade, nel conto di
   collaudo sulle valute non salta nessun ingresso e sull'oro ne salta il 34%; con 200.000 $ il 3%.
2. Nel «Market Watch» (Ctrl+M), con il tasto destro → «Simboli», aggiungi tutti i simboli dell'esportazione e quelli
   per il cambio in dollari. La cella 10 li scrive nel `bot.json`, alle voci `simboli` e `simboli_cambio` (per esempio
   EURUSD, GBPUSD, USDJPY, NZDUSD, XAUUSD).
3. Strumenti → Opzioni → Grafici → «Barre max nel grafico»: metti il valore più alto («Unlimited»), poi chiudi e riapri
   MT5. Il bot scarica a ogni barra la finestra scritta nel `bot.json` (per esempio 2.000 barre più la settimana).
4. Strumenti → Opzioni → Expert Advisor: spunta «Consenti il trading algoritmico». In alto il pulsante «Algo Trading»
   deve essere **verde**: se è rosso, MT5 rifiuta gli ordini del bot.
5. Annota il percorso di `terminal64.exe` (di solito `C:\Program Files\Pepperstone MetaTrader 5\terminal64.exe`):
   serve al §4.

## §3 · Il repo al commit giusto

Il bot usa le funzioni della ricerca. Per questo non parte se il codice della VM è diverso da quello con cui la cella
10 ha esportato (decisione 7): rispetto al commit scritto nel `bot.json` (voce `commit`) non deve essere cambiato niente
fuori da `bot/`, `docs/`, dai notebook e dai collaudi (`test_*.py`, `suite_rapida.py`), nemmeno con modifiche non
salvate.

1. Installa Git per Windows (<https://git-scm.com/download/win>), con le scelte di base.
2. Nell'Anaconda Prompt:

   ```
   cd C:\
   git clone https://github.com/matti410/Trading-System-Creator_V4.git
   cd Trading-System-Creator_V4
   git checkout <commit>
   ```

   Al posto di `<commit>` scrivi il numero alla voce `"commit"` del `bot.json` (40 lettere e cifre).
   **Cosa devi vedere:** «HEAD is now at …» con l'inizio di quel numero.

**Con più bot:** quelli esportati con lo stesso commit usano la stessa copia del repo. Un bot esportato con un altro
commit vuole la sua copia, in un'altra cartella: ripeti il punto 2 con
`git clone https://github.com/matti410/Trading-System-Creator_V4.git repo_<inizio del commit>`, e usa il `.bat` di quella
copia. Non cambiare il commit di una copia che un altro bot sta usando.

**Le esportazioni fatte prima di «più bot»** (dal codice dopo la PR #154): il loro commit ha ancora il bot vecchio, che
non conta gli altri. Al posto di `git checkout <commit>` lascia il repo su `main` aggiornato: se nel frattempo sono
cambiati solo bot, documenti, notebook e collaudi il bot parte; se no lo dice, e l'esportazione si rifà. Prima di avviare
più bot ferma quelli vecchi ancora accesi: non si vedono con gli altri.

Se il bot si ferma con «rispetto al commit … sono cambiati N file …», il messaggio elenca i file cambiati. Riporta il
repo a quel commit: `git status` mostra cosa è cambiato e `git checkout <commit>` lo riporta.

## §4 · Le credenziali

Il repo è pubblico: le credenziali stanno in un file **fuori dal repo**, per esempio `C:\bot\credenziali_mt5.txt`, con
quattro righe:

```
login=12345678
password=la-password-del-conto-demo
server=PepperstoneUK-Demo
path=C:\Program Files\Pepperstone MetaTrader 5\terminal64.exe
```

Il bot legge il file all'avvio. Login e password non finiscono mai nel log. Non mettere mai questo file nella cartella
del repo.

## §5 · La cartella esportata e il .bat

1. Copia sulla VM la cartella che la cella 10 ha scritto nella cartella della ricerca, per esempio in
   `C:\bot\bot_20261219_0926_1-2-3-4-5-6-7`. Dentro ci sono `bot.json` e la copia del profilo (`PEPPERSTONE_RAZOR.json`).
2. Nella cartella `C:\Trading-System-Creator_V4\bot` fai una **copia** di `avvia_bot.bat` per ogni bot, lì accanto:
   `avvia_bot_1.bat`, `avvia_bot_2.bat`, … L'originale resta com'è, così gli aggiornamenti del repo non si scontrano con
   le tue modifiche.
3. Apri la copia con il Blocco note e scrivi nella parte CONFIG:
   - `CARTELLA` = la cartella copiata al punto 1 (è l'unica voce che cambia da un bot all'altro);
   - `CREDENZIALI` = il file del §4, lo stesso per tutti i bot del conto;
   - `ATTIVI` = `C:\bot\attivi`, la stessa per tutti i bot del conto;
   - `PYTHON_ENV` = `bot` e `MINICONDA` = la cartella di Miniconda (di solito va bene com'è).
4. Salva. Il `.bat` sta in `bot/` e quindi non ferma il bot (decisione 7).

## §6 · L'avvio e il log

Apri MT5 (§2), poi fai doppio clic sul `.bat` del bot (`bot\avvia_bot_1.bat`). Si apre una finestra nera con il log: una
finestra per bot. Ogni riga comincia con l'ora UTC e un'etichetta:

| etichetta | cosa vuol dire |
|---|---|
| `[STATO]` | all'avvio: commit, esportazione, simboli, rischio, finestra, saldo, bot attivi e capitale del bot, strategie con il magic; posizioni ritrovate |
| `[LOOP]` | una barra nuova di un simbolo lavorata, con i secondi di calcolo e le posizioni aperte |
| `[SEGNALE]` | una strategia ha il segnale sulla barra appena chiusa (con lo stop in %) |
| `[ENTRY]` | ordine eseguito: lotti, prezzo, stop, ticket, saldo, bot attivi e capitale del bot |
| `[EXIT]` | posizione chiusa dal bot dopo N barre |
| `[SL]` | posizione chiusa dal broker allo stop di emergenza |
| `[SKIP]` | ingresso saltato: lotto sotto il minimo, margine che non basta, ordine rifiutato 3 volte |
| `[REGISTRO]` | riga scritta nel registro dei trade: netto teorico accanto a quello vero |
| `[ERRORE]` | qualcosa non va: il messaggio dice cosa e a che tentativo; il bot rifà la stessa barra al giro dopo (ogni secondo), finché riesce o finché arriva la barra successiva (allora una riga dice che la barra è stata lasciata) |

**Cosa devi vedere nei primi minuti:**
1. Alcune righe `[STATO]`, con «MT5 collegato al server PepperstoneUK-Demo» e alla fine «pronto: 0 posizioni aperte del
   bot; si comincia dalla prossima barra nuova». Se ci sono strategie ML, prima le righe «ML …: N casi recuperati».
2. All'inizio della barra dopo (su M15: al quarto d'ora) una riga `[LOOP]` per simbolo. Il calcolo dura meno di un
   secondo per simbolo con la finestra di 2.000 barre.
3. Le righe `[SEGNALE]` ed `[ENTRY]` solo quando una strategia ha il segnale: anche per ore può non succedere niente.

**Quando parte un bot nuovo**, per esempio il terzo su un conto da 100.000 $:
- nel suo log, all'avvio: `[STATO] saldo 100000.00 $, 3 bot attivi, capitale del bot 33333.33 $ (attivi: …)`, con i nomi
  dei tre bot. **Controlla che ci siano tutti:** se ne manca uno acceso, il suo `.bat` ha un'altra cartella `ATTIVI`;
- nei log degli altri due il numero nuovo compare al loro prossimo ingresso (riga `[ENTRY]` o `[SKIP]`).

**Se il bot non parte:**
- «è già avviato in un'altra finestra»: hai lanciato due volte lo stesso `.bat`. Chiudi la finestra nuova.
- «la strategia con magic … è già nel bot …»: quella strategia gira già in un altro bot. Se quel bot è andato in crash,
  aspetta 5 minuti e riprova.

Il log si scrive anche in `<cartella esportata>\log\AAAAMMGG.log`, un file al giorno.

## §7 · L'avvio automatico (facoltativo)

Per far ripartire il bot quando la VM si riaccende: Utilità di pianificazione di Windows → «Crea attività di base» →
«All'accesso» → «Avvia programma» → scegli `avvia_bot.bat`. Al riavvio il bot ritrova le sue posizioni aperte dai
magic number e dal commento degli ordini, conta le barre già passate e chiude subito quelle oltre le N barre.

Con più bot fai un'attività per bot. Metti nell'avvio automatico anche MT5, e in ogni attività (Proprietà → Trigger →
Modifica) spunta «Ritarda attività di»: 1 minuto per il primo bot, 2 per il secondo, e così via. MT5 si apre così prima
dei bot.

## §8 · Aggiornare

- **Strategie nuove:** lancia la cella 10 per le nuove strategie, copia la nuova cartella sulla VM e cambia `CARTELLA`
  nel `.bat` (se la cartella nuova ha strategie che un bot sta già usando, ferma prima quel bot). Per far girare le nuove
  **insieme** alle vecchie, fai un `.bat` in più (§5). Se la nuova cartella ha un commit diverso, vedi §3.
- **Le posizioni aperte quando cambi esportazione:** il nuovo bot non tocca le posizioni con magic number che non
  conosce (lo scrive in una riga `[STATO]`). Prima di cambiare, aspetta che le vecchie posizioni si chiudano (al più N
  barre) oppure chiudile a mano in MT5.
- **Codice nuovo:** il repo va sempre al commit dell'esportazione (`git fetch`, poi `git checkout <commit>`), mai a un
  commit più nuovo. L'unica eccezione è quella delle esportazioni fatte prima di «più bot» (§3).

## §9 · Fermare

Chiudi la finestra nera (o premi Ctrl+C). Gli stop di emergenza restano sul broker. Le posizioni aperte restano aperte:
il bot le ritrova quando lo riavvii (§7). Se non vuoi riavviarlo, chiudile a mano in MT5.

Gli altri bot si dividono il saldo in uno di meno dal loro prossimo ingresso. Se invece un bot va in crash, se ne accorgono
dopo 5 minuti; le sue posizioni restano aperte sul broker con il loro stop. Riavvialo con il suo `.bat`: riparte subito.

## §10 · I file che il bot scrive

Tutti nella cartella esportata:
- `registro_trade.csv`: una riga per trade arrivato a N barre (anche per un ingresso saltato, con il motivo). Accanto
  ci sono il trade teorico del motore e quello vero del broker, con le differenze in % e in ATR, e il capitale del bot
  usato per i lotti (`capitale_bot_usd`). Il file si scrive
  solo in aggiunta.
- `registro_in_attesa.json`: i trade che non sono ancora arrivati a N barre (serve al riavvio).
- `casi_ml.csv`: solo con strategie ML, i casi del modello visti dal bot (servono al percentile dopo un riavvio).
- `dati/`: le barre dell'ultima finestra scaricata (si riscrivono a ogni barra).
- `log/`: il log, un file al giorno.

Nella cartella comune (`C:\bot\attivi`): `<nome del bot>.json`, il segno che il bot è attivo, e `<nome del bot>.lock`, il
lucchetto contro il doppio avvio. Spariscono alla chiusura; dopo un crash restano, ma non danno fastidio.
