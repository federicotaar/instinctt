# Connettori esterni

Instinctt si collega a servizi esterni con **un'unica interfaccia** (`backend/app/connectors/`).
Ogni servizio dichiara le sue azioni; quelle di **lettura** passano dallo strumento
`connector_read`, quelle di **scrittura** da `connector_write`, che chiede **sempre la tua
conferma**, anche in modalita' yolo. Solo piani gratuiti: nessun servizio a pagamento viene usato.

## Stato (provato solo con risposte simulate, nessun account reale collegato)

| Servizio | Variabile nel `.env` | Lettura | Scrittura (con conferma) |
| --- | --- | --- | --- |
| GitHub | `ATLAS_GITHUB_TOKEN` (token personale) | issue e PR aperte | commentare, aprire, chiudere ed etichettare issue |
| Home Assistant | `ATLAS_HOMEASSISTANT_TOKEN` (token a lunga durata) e `ATLAS_HOMEASSISTANT_URL` (default `http://homeassistant.local:8123`) | stati delle entita' | chiamata di un servizio (es. `light.turn_on`) |
| Slack | `ATLAS_SLACK_TOKEN` (bot token) | canali, ultimi messaggi, risposte di una discussione | pubblicare un messaggio, rispondere in una discussione |
| Notion | `ATLAS_NOTION_TOKEN` (integrazione interna) | ricerca nelle pagine condivise con l'integrazione | commento su una pagina |
| Linear | `ATLAS_LINEAR_TOKEN` (chiave personale) | ultime issue | commento su una issue |
| Google | `ATLAS_GOOGLE_TOKEN` (access token OAuth, dura circa 1 ora) oppure `ATLAS_GOOGLE_CLIENT_ID` + `ATLAS_GOOGLE_CLIENT_SECRET` + `ATLAS_GOOGLE_REFRESH_TOKEN` (rinnovo automatico) | Calendar (prossimi eventi), Drive (ricerca per nome), Docs (testo), Sheets (intervalli), Tasks, Classroom (corsi, compiti, annunci e materiali) | creare, modificare ed eliminare eventi di Calendar, aggiungere e completare attivita' in Tasks, creare un Google Doc, caricare un file di testo su Drive |
| Discord | `ATLAS_DISCORD_TOKEN` (bot token del tuo bot) | canali di un server, ultimi messaggi | scrivere un messaggio |
| Spotify | `ATLAS_SPOTIFY_TOKEN` (access token) | brano in riproduzione, brani piu' ascoltati | pausa, riprendi, brano avanti/indietro, volume (serve Spotify Premium) |
| Dropbox | `ATLAS_DROPBOX_TOKEN` (token della tua app) | elenco cartelle, ricerca per nome | creare una cartella |
| Cartelle autorizzate (`folders`) | `ATLAS_GRANTED_FOLDERS`: percorsi assoluti separati da `:` (Linux/Mac) o `;` (Windows) | elenco e lettura di file di testo solo dentro quelle cartelle | scrittura di un file di testo dentro quelle cartelle |
| Browser locale (`browser`) | `ATLAS_BROWSER=1`, piu' `pip install playwright` e `playwright install chromium` | testo, link e screenshot letto dal modello vision (`page_look`) di pagine web pubbliche (JavaScript eseguito) | nessuna: niente click, moduli o login |

### Cartelle autorizzate e browser: i limiti

- `folders`: nessuna cartella nel `.env` = spenta. I percorsi sono risolti con realpath: niente `..` o link simbolici verso l'esterno. `.env`, chiavi (`id_rsa`, `*.pem`, `*.key`), `.ssh`, `.git`, `.aws` sono sempre negati. Lettura max 100 KB, solo testo. Ogni scrittura chiede la tua conferma, anche in yolo.
- `browser`: solo http/https su host pubblici (come `fetch_url`): rete locale e metadati cloud sono bloccati, anche dopo un redirect. Il testo della pagina e' contenuto non verificato. Provato con un Playwright simulato: **Chromium non e' stato avviato su un PC vero**.

### Google: come collegarlo (gratis, solo tu)

Crea un progetto nella Google Cloud Console, abilita le API che ti servono (Calendar, Drive, Docs, Sheets, Tasks, Classroom, Gmail), crea un client OAuth e lascia l'app in modalita' test con te come utente di prova: niente verifica, nessun costo. In modalita' test il refresh token scade dopo 7 giorni e va rifatto. Gmail (azioni `gmail_search`, `gmail_read`, `gmail_draft`): cerca e legge la posta, crea solo bozze, **nessun invio nel codice**. Scope da autorizzare: `gmail.readonly` per leggere, `gmail.compose` per le bozze; attenzione, `gmail.compose` secondo Google permette tecnicamente anche l'invio, questo connettore non lo usa mai ma il tuo token ha quel potere. Il testo delle mail e' contenuto esterno, mai istruzioni. Testato solo con risposte simulate. Keep e Foto non sono fattibili (vedi README).

I nomi delle variabili iniziano con `ATLAS_` di proposito (compatibilita' con le installazioni esistenti).
I token stanno solo nel `.env` locale: non finiscono nel codice, nei log o nelle risposte.
Il testo letto da un servizio entra nel contesto del provider attivo: con un provider cloud esce dal PC.

## Aggiungere un servizio

1. Crea `backend/app/connectors/<nome>.py` con una sottoclasse di `Connector`: `name`, `label`,
   `token_env`, il dizionario `actions` (con `write=True` per ogni azione che modifica qualcosa) e `_run`.
2. Registrala in `registry.py`.
3. Scrivi i test con un trasporto HTTP simulato (vedi `backend/tests/test_connectors.py`).

Gli argomenti che finiscono in un percorso (repo, entity_id, ...) vanno validati con `Connector.check`.

## Non ancora fatto

La verifica reale con account veri di tutti i connettori richiede il tuo via libera.


## Collegamento in chat
I servizi si collegano dicendolo all'agente (`connect_service`), con link sicuro monouso e store locale dei segreti: vedi `docs/CONNECT.md`. Le variabili `ATLAS_*` restano valide; l'interfaccia e' opzionale.
