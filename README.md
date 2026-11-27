# Riepilogo mattutino

Ogni mattina verso le 6:47 ricevi su Telegram:
- **meteo** di Bagnolo Mella, anche ora per ora
- **impegni** di FamilyWall, ognuno con il nome della persona
- **cose da fare** dalla tua lista Todoist
- **concorsi pubblici** aperti in provincia di Brescia per ingegneria informatica, a tempo indeterminato, con 🆕 sui nuovi

In allegato arriva anche la **pagina grafica** (`riepilogo-AAAA-MM-GG.html`): toccala per aprirla nel browser.

Gira gratis su GitHub Actions e funziona anche col PC spento. Non usa Claude.

---

## Configurazione (circa 15 minuti, una volta sola)

### 1. Crea il bot Telegram
1. Su Telegram apri **@BotFather** e scrivi `/newbot`.
2. Scegli un nome (es. "Riepilogo Leonardo") e uno username che finisca con `bot`.
3. BotFather ti dà un **token** (tipo `123456:ABC-...`): copialo, è il `TELEGRAM_BOT_TOKEN`.
4. Apri la chat con il tuo nuovo bot e scrivigli un messaggio qualsiasi (es. "ciao").
5. Dal browser apri `https://api.telegram.org/bot<TOKEN>/getUpdates` (al posto di `<TOKEN>` metti il tuo token).
   Cerca `"chat":{"id":` e copia il numero: è il `TELEGRAM_CHAT_ID`.

### 2. Prendi il token di Todoist
Todoist → **Impostazioni → Integrazioni → Sviluppatore** → copia il **token API**. È il `TODOIST_TOKEN`.

### 3. Crea il repository su GitHub
1. Su github.com crea un nuovo repository **privato** (es. `riepilogo`).
2. Carica tutti i file di questa cartella con *Add file → Upload files*, **compresa la cartella `.github`**.
   Se dal browser non riesci a caricarla, crea a mano il file `.github/workflows/riepilogo.yml` con *Add file → Create new file*
   e incolla il contenuto.

### 4. Aggiungi le chiavi segrete
Nel repository: **Settings → Secrets and variables → Actions → New repository secret**. Creane quattro:

| Nome | Valore |
|---|---|
| `FAMILYWALL_ICS_URL` | il link iCal di "Noi 4" in FamilyWall (Calendario → Noi 4 → Copia) |
| `TODOIST_TOKEN` | il token del punto 2 |
| `TELEGRAM_BOT_TOKEN` | il token del punto 1 |
| `TELEGRAM_CHAT_ID` | il numero del punto 1 |

I segreti restano privati: non compaiono nel codice né nei log.

### 5. Prova subito
Scheda **Actions** → *Riepilogo mattutino* → **Run workflow**. Dopo un minuto circa ti arriva il messaggio su Telegram.
Da domani parte da solo ogni mattina.

---

## Personalizzare
In cima a `brief.py`:
- `LAT`, `LON`, `LUOGO`: posizione del meteo
- `IO`: il tuo nome in FamilyWall (i tuoi impegni compaiono come "tu")
- `ORA_INVIO`: ora del riepilogo; se la cambi, cambia anche i due orari `cron` nel file del workflow
- in `concorsi.py`: `PROFILO` (profili cercati), `ESCLUDI` (cosa scartare), `ENTE_BRESCIA` (enti della Gazzetta)

I colori delle persone sono in `pagina.py` (dizionario `COL`).

## Prova sul PC
```
pip install -r requirements.txt
set FAMILYWALL_ICS_URL=...        (su Mac/Linux: export FAMILYWALL_ICS_URL=...)
python brief.py --prova
```
`--prova` non invia niente: salva la pagina e stampa il testo. Con `--data 2026-12-01` lo generi per un altro giorno.

## Limiti da sapere
- **Concorsi**: il programma usa due fonti ufficiali. **inPA**, il portale del reclutamento pubblico, da cui legge
  tutti i bandi aperti con sede in provincia di Brescia. La **Gazzetta Ufficiale**, serie Concorsi, ultimi 30 giorni,
  dove la sanità (ASST, ATS, IZSLER) pubblica i suoi bandi. Tiene i profili informatici (informatico, ICT, sistemi
  informativi, analista, dirigente ingegnere...) e scarta mobilità, incarichi, tempo determinato e bandi scaduti.
  I profili tecnici generici (es. "funzionario tecnico" dei comuni) li esclude, perché di solito chiedono ingegneria
  civile o architettura. I comuni che pubblicano solo sul proprio albo e non su inPA possono sfuggire.
- **Orario**: GitHub a volte avvia i programmi programmati con 10-30 minuti di ritardo.
- **Quota GitHub**: con un repository privato hai 2000 minuti gratis al mese; questo programma ne usa circa 1-2 al giorno.
- Se GitHub non vede attività nel repository per 60 giorni, sospende i programmi automatici: ti avvisa per email e
  basta riattivarli dalla scheda Actions. Il commit giornaliero dei concorsi visti di solito lo evita.
