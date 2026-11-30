<div align="center">

# Instinctt

<img src="assets/instinctt-banner.svg" alt="Instinctt" width="640">

**Un agente AI proattivo che gira sul tuo computer, ricorda con fonti verificabili e ti scrive su Telegram o WhatsApp.**

![status](https://img.shields.io/badge/status-beta%20aperta-orange)
![cost](https://img.shields.io/badge/costo-0%E2%82%AC%20tutto%20locale-brightgreen)
[![CI](https://github.com/federicotaar/instinctt/actions/workflows/ci.yml/badge.svg)](https://github.com/federicotaar/instinctt/actions/workflows/ci.yml)

</div>

---

Instinctt è un assistente personale che resta attivo in background sul tuo computer. Gli parli come a un contatto, su Telegram o WhatsApp. Ricorda quello che gli dici, ti manda promemoria e un brief la mattina, legge Gmail e Calendar per te e prepara bozze di risposta. La dashboard su `localhost` serve per panoramica, impostazioni e collegamenti.

Dati e memoria restano sul tuo computer. Funziona con modelli gratuiti in locale (Ollama), con provider cloud come ripiego opzionale. Non ci sono costi: i servizi a pagamento vengono segnalati e non usati.

> **Stato: beta aperta.** Il codice è coperto da test automatici e dalla CI, ma Telegram, WhatsApp, Gmail e Google Calendar sono stati provati solo con risposte simulate, non con account reali. L'installazione e l'avvio non sono stati provati su un PC reale, né su macOS e Windows. Vedi [Cosa è stato provato e cosa no](#cosa-è-stato-provato-e-cosa-no).

<div align="center">
<img src="docs/assets/desktop-postlogin-linux.png" alt="Dashboard di Instinctt: pagina Canali con Telegram e WhatsApp" width="720">
<br><sub>La dashboard (screenshot generato dalla CI): collega Telegram o WhatsApp, poi parla con Instinctt dal telefono.</sub>
</div>

## Installazione

**Windows** (PowerShell, un solo comando, senza amministratore):

```powershell
irm https://raw.githubusercontent.com/federicotaar/instinctt/main/scripts/install.ps1 | iex
```

Servono Python 3.12+ (`winget install Python.Python.3.12`) e Node.js 18+ (`winget install OpenJS.NodeJS.LTS`). Poi apri una nuova finestra di PowerShell e lancia `instinctt open`. L'installer è provato dalla CI su un runner Windows (workflow `windows-install`), non ancora su un PC vero.

**Linux e macOS**, un solo comando, nessun `sudo`, nessuna release GitHub:

```bash
curl -fsSL https://raw.githubusercontent.com/federicotaar/instinctt/main/scripts/install.sh | sh
```

Servono `curl`, Python 3.12+ con `venv` e Node.js 18+ con `npm`. Lo script scarica il codice, crea l'ambiente Python, costruisce la dashboard e installa il comando `instinctt` in `~/.local/bin`. Tutto resta nella tua home (`~/.local/share/instinctt`). Per aggiornare rilancia lo stesso comando.

```bash
instinctt open      # avvia il servizio in background e apre la dashboard su localhost
instinctt enable    # parte da solo al login
instinctt status    # stato e indirizzo della dashboard
instinctt logs      # ultime righe del registro
instinctt stop      # lo ferma (disable: non parte più al login)
```

Provato in un Ubuntu 24.04 pulito (installazione, avvio, dashboard, arresto). **Non provato su macOS, Windows o su un PC reale.**

## Come si usa

1. Apri la dashboard (`instinctt open`) e crea il profilo locale con una password. Non serve un indirizzo email.
2. Nella pagina **Canali** collega Telegram (token di un bot creato con @BotFather) oppure WhatsApp (scansione del QR).
3. Scrivi a Instinctt dal telefono. All'inizio è abilitato solo il tuo account; chi altro gli scrive non riceve risposta finché non approvi la sua richiesta di pairing.
4. Scegli il modello: Ollama in locale (`ollama pull llama3.2:3b`, serve un modello con tool-calling) oppure un provider cloud con la tua chiave, dalla pagina impostazioni dell'agente (`/agent`). Le chiavi restano in un file locale con permessi 0600 e non vengono mai mostrate.

## Cosa sa fare

**Memoria con fonti.** Ogni dato ha una fonte, una data e un livello di confidenza. Le memorie dedotte restano marcate come tali, e le correzioni sono nuove memorie che sostituiscono le precedenti: niente viene riscritto. Le risposte citano le memorie usate, oppure dicono «Non lo so».

**Proattività.** Promemoria richiesti per un'ora precisa, brief mattutino e riepilogo, con ore silenziose e un tetto ai messaggi non richiesti. Impara le tue abitudini; si spegne con `/habits off`. Fuso orario esplicito (`/timezone Europe/Rome`) e cambio dell'ora legale gestito senza esecuzioni doppie.

**Strumenti.** File nel suo workspace, shell ristretta in sola lettura, ricerca web e lettura di pagine pubbliche, Python in una sandbox (solo Linux), job pianificati, skill salvate. Può proporre nuovi strumenti, che restano inattivi finché non li approvi.

**Collegamenti.** Gmail (lettura, bozze e invio autonomo con coda annullabile: vedi docs/AUTONOMY.md), Google Calendar, Telegram, WhatsApp, GitHub (sola lettura), Home Assistant, Slack, Notion, Linear, Discord, Spotify, Dropbox, cartelle autorizzate e un browser locale in sola lettura. I servizi si collegano in chat ("connetti Google") con un link monouso locale; i segreti vanno solo nello store locale, mai in chat. Elenco e dettagli in [`docs/CONNECTORS.md`](docs/CONNECTORS.md) e [`docs/TOOLS.md`](docs/TOOLS.md).

**Visione e controllo del PC, spenti di default.** Immagini che gli mandi, pagine web, un desktop isolato e, solo con interruttore e conferma a ogni cattura, il tuo schermo. Modo admin per azioni sul PC vero. Si accendono solo da CLI o dalla dashboard locale, mai da un canale remoto. Rischi e limiti in [`docs/ADMIN_SANDBOX_VISION.md`](docs/ADMIN_SANDBOX_VISION.md).

**Analisi sui dati registrati.** Grafo di entità e relazioni (le proposte restano `pending` finché non le confermi), previsioni con intervalli verificate alla data di scadenza, scenari what-if dichiarati come esplorativi, e una macchina del tempo che ricostruisce lo stato a una data mostrando sempre le lacune.

## Sicurezza

- Ogni azione passa dall'**Action Engine**: gli agenti non eseguono mai direttamente. Le letture hanno permessi per connettore, le modifiche reversibili si annullano, le azioni verso altre persone mostrano un'anteprima e chiedono conferma ogni volta.
- Modalità `ask`, `auto-safe`, `yolo`; registro delle azioni con rollback, backup automatici, filtro dei segreti.
- Il server ascolta solo su `127.0.0.1`.
- Gli strumenti generati e Python girano in `bubblewrap`: niente rete, filesystem di sistema in sola lettura. Dove `bwrap` non c'è (per esempio macOS) l'esecuzione è disabilitata, non spostata sull'host.
- Nessun connettore accede a un tuo account senza il tuo via libera esplicito.

Minacce considerate e contromisure: [`docs/SECURITY.md`](docs/SECURITY.md).

## Cosa è stato provato e cosa no

| Area | Stato |
| --- | --- |
| Memoria, recupero, grafo, previsioni, time machine, Action Engine | Test automatici in CI a ogni commit |
| Build del pacchetto desktop, avvio reale, registrazione locale, salvataggio e richiamo con citazione, persistenza dopo riavvio | Verificati in CI su Linux (Xvfb) |
| Installazione con `scripts/install.sh`, avvio e arresto del servizio | Provati in un Ubuntu 24.04 pulito |
| Telegram, WhatsApp, Gmail, Google Calendar e gli altri connettori | **Solo risposte simulate. Mai provati con account reali.** WhatsApp usa una rotta non ufficiale (`wa-bridge`) che può comportare restrizioni o ban del numero |
| Servizio systemd al login, avvio nel browser | **Non provati su un PC reale** |
| macOS e Windows | **Non provati** |
| Modo admin, visione, computer isolato | **Solo simulazioni** |
| Beta con persone reali | **Ancora aperta** |

Il badge CI in cima è lo stato reale dell'ultimo run: se è rosso, la CI è rossa. Il recupero è misurato su un set sintetico di 8 domande (`scripts/benchmark.py`): 7/8 con il provider lessicale integrato, 8/8 con Ollama. È un set piccolo, indica che il meccanismo funziona e non l'accuratezza su dati reali ([`docs/BENCHMARK.md`](docs/BENCHMARK.md)). Gli agenti Researcher e Critic sono volutamente meccanici; il Planner usa il modello configurato con ripiego a regole. Stato fase per fase in [`docs/ROADMAP-STATUS.md`](docs/ROADMAP-STATUS.md).

Non fattibili: Google Keep (API solo per amministratori Workspace), Google Foto (le app vedono solo ciò che hanno creato), SMS, chiamate vocali. Un agente sempre acceso nel cloud non c'è: Instinctt lavora solo a computer acceso. iMessage è previsto, solo su Mac.

## Sviluppo

```bash
git clone https://github.com/federicotaar/instinctt.git
cd instinctt

# backend (Python 3.12+)
cd backend && pip install -e ".[dev]" && pytest -q

# frontend (Node 18+)
cd ../frontend && npm install && npm test && npm run dev    # http://localhost:5173

# agente da terminale
cd .. && python main.py             # chat; --web per la web UI locale, --headless per i canali
```

Altre vie: API FastAPI (documentazione interattiva su `/docs`), CLI `atlas`, installazione server con Docker Compose (`cp .env.example .env && docker compose up --build`), app desktop Tauri. Il nome `atlas` resta in comandi, variabili `ATLAS_*` e database: sono i nomi interni di prima del cambio di nome.

| Documento | Contenuto |
| --- | --- |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Componenti, flussi e scelte tecniche |
| [`docs/DESKTOP.md`](docs/DESKTOP.md) | App desktop Tauri e servizio in background |
| [`docs/CONNECTORS.md`](docs/CONNECTORS.md), [`docs/CONNECTORS-GOOGLE.md`](docs/CONNECTORS-GOOGLE.md), [`docs/CONNECT.md`](docs/CONNECT.md) | Connettori e collegamento sicuro dei servizi |
| [`docs/TOOLS.md`](docs/TOOLS.md) | Strumenti dell'agente, reali e provati solo con finti |
| [`docs/ADMIN_SANDBOX_VISION.md`](docs/ADMIN_SANDBOX_VISION.md) | Modo admin, visione, computer isolato |
| [`docs/SECURITY.md`](docs/SECURITY.md) | Minacce e contromisure |
| [`docs/API.md`](docs/API.md), [`docs/CLI.md`](docs/CLI.md) | Riferimento HTTP e CLI |
| [`docs/BENCHMARK.md`](docs/BENCHMARK.md), [`docs/PREDICTIONS-VALIDATION.md`](docs/PREDICTIONS-VALIDATION.md), [`docs/TESTING.md`](docs/TESTING.md) | Misure e test |
| [`docs/ROADMAP-STATUS.md`](docs/ROADMAP-STATUS.md) | Stato onesto di ogni fase |

Contribuire: [`CONTRIBUTING.md`](CONTRIBUTING.md). Licenza: [MIT](LICENSE).
