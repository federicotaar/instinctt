<div align="center">

# Instinctt

<img src="assets/instinctt-banner.svg" alt="Instinctt" width="640">

**Un sistema di intelligenza personale che ricorda, ragiona e prevede, con fonti verificabili, limiti dichiarati e zero costi.**

![status](https://img.shields.io/badge/status-beta%20aperta-orange)
![cost](https://img.shields.io/badge/costo-0%E2%82%AC%20tutto%20locale-brightgreen)
[![CI](https://github.com/federicotaar/instinctt/actions/workflows/ci.yml/badge.svg)](https://github.com/federicotaar/instinctt/actions/workflows/ci.yml)

</div>

---

Instinctt conserva le informazioni autorizzate in una memoria dove **ogni dato ha
una fonte**, distingue ciò che è dichiarato da ciò che è dedotto, recupera
per significato e risponde **citando le memorie usate**, oppure dice
«Non lo so». Gli eventi sono **append-only**: le correzioni sono nuove
memorie che sostituiscono le precedenti, niente viene riscritto.

Su questa base Instinctt costruisce un grafo di entità e relazioni (con conferma
esplicita), una pipeline di agenti con limiti applicati e un motore di
previsioni che stima con intervalli e registra l'esito reale alla data di
verifica. Tutto gira in locale: nessuna chiamata a pagamento, nessun dato che
esce dalla macchina senza permesso.

## Che cos'è Instinctt

Instinctt è un assistente personale che gira sul tuo computer. Memoria e dati restano in locale e funziona con modelli gratuiti (Ollama), con provider cloud opzionali come ripiego. Ricorda quello che gli dici, cerca nelle sue memorie, impara le tue abitudini (si spegne con `/habits off`) e ti manda promemoria, brief mattutino e riepilogo, con ore silenziose. Prima di scrivere o eseguire qualcosa chiede conferma.

**Già c'è** (provato solo con test simulati, non su un PC reale):

- **Strumenti**: leggere, scrivere ed elencare file nel suo workspace; comandi di sola lettura (shell ristretta); cercare sul web e leggere pagine pubbliche; eseguire Python in sandbox (solo Linux); pianificare promemoria e job; salvare procedure come skill; proporre nuovi strumenti (attivi solo dopo la tua approvazione); regolare quanti messaggi proattivi ricevere.
- **Collegamenti**: Gmail (lettura e bozze con conferma, mai invio automatico), Google Calendar (lettura), Telegram, WhatsApp, interfaccia web locale, CLI.
- **Memoria e abitudini**: memoria locale con ricerca, grafo, previsioni, controfattuali, macchina del tempo; abitudini apprese (spegnibili); brief mattutino, riepilogo, ore silenziose.
- **Sicurezza**: modalità ask / auto-safe / yolo, registro delle azioni con rollback, backup automatici, filtro dei segreti.

**Connettori, costruiti**: l'**infrastruttura comune** (un'interfaccia standard: nome, permessi, token nel `.env` locale, azioni di lettura libere, azioni di scrittura sempre con conferma, anche in modalità yolo) e i connettori: **GitHub** (issue e PR in lettura), **Home Assistant** (stati in lettura, servizi con conferma), **Slack**, **Notion**, **Linear**, **Google** (Calendar con scrittura confermata, Drive, Docs, Sheets, Tasks, Classroom), **Discord**, **Spotify**, **Dropbox**, **cartelle autorizzate** (file fuori dal workspace solo nelle cartelle che indichi tu, scrittura con conferma) e **browser locale** (Playwright, sola lettura di pagine pubbliche). Dettagli in `docs/CONNECTORS.md`. **I servizi si collegano in chat** ("connetti Google"): lo strumento `connect_service` genera un link sicuro monouso locale e il segreto va solo nello store locale, mai in chat; il pannello impostazioni e' opzionale (`docs/CONNECT.md`). Ogni capacita' e' uno strumento del modello, elenco completo con cosa e' verificato e cosa no in `docs/TOOLS.md`. Provati solo con test automatici su risposte simulate, **non con account veri**: servono i tuoi token (`ATLAS_GITHUB_TOKEN`, `ATLAS_HOMEASSISTANT_TOKEN` e `ATLAS_HOMEASSISTANT_URL`, `ATLAS_SLACK_TOKEN`, `ATLAS_NOTION_TOKEN`, `ATLAS_LINEAR_TOKEN`, `ATLAS_GOOGLE_TOKEN` o le tre variabili del rinnovo, `ATLAS_DISCORD_TOKEN`, `ATLAS_SPOTIFY_TOKEN`, `ATLAS_DROPBOX_TOKEN`).

**Gmail** nel connettore Google locale: cerca, legge e crea **bozze**; **non esiste alcun invio** (lo invii tu da Gmail). Attenzione: lo scope Google `gmail.compose` permetterebbe tecnicamente anche di inviare, il codice non lo fa mai. Testato solo con risposte simulate, non con un account reale.  **Visione**: Instinctt vede le immagini che gli mandi, le pagine web (screenshot via Playwright), il desktop del computer isolato (e agisce con click e tastiera guardando il risultato) e, solo con interruttore e conferma a ogni cattura, il tuo schermo reale ([`docs/ADMIN_SANDBOX_VISION.md`](docs/ADMIN_SANDBOX_VISION.md)). Niente webcam.

Non fattibili per il tuo account personale: **Google Keep** (la sua API è solo per amministratori Workspace) e **Google Foto** (dal 2025 le app vedono solo ciò che hanno creato loro, non la tua libreria). Servizi a pagamento vengono segnalati e non usati. iMessage: in arrivo, solo su Mac (serve un Mac). Il controllo del PC (modo admin), la visione e un computer isolato sono interruttori spenti di default, accendibili solo da CLI/web, descritti in [`docs/ADMIN_SANDBOX_VISION.md`](docs/ADMIN_SANDBOX_VISION.md) con i rischi e cio' che non e' ancora verificato. Nessun connettore accede a un tuo account senza il tuo via libera esplicito.

**Non fattibile** gratis e in locale: SMS, un agente sempre acceso nel cloud (Instinctt lavora solo a PC acceso), chiamate vocali.

**Da dire chiaro**: Google, Telegram e WhatsApp non sono stati provati con account veri (la beta con persone reali resta aperta). Gli installer non sono stati provati su un PC reale. Il lancio senza finestra (browser) non è stato eseguito su una macchina vera.

## Agente Instinctt (stage 1-14)

L'agente personale con provider LLM intercambiabili: un'astrazione unica
`LLMProvider`, configurazione in `config/providers.yaml`, chiavi API solo in
`.env`, fallback automatico al provider successivo se quello attivo fallisce
o va in rate limit.

### Setup da checkout pulito

1. **Python 3.12+** e dipendenze: `pip install ./backend` (include CLI,
   canali Telegram/WhatsApp, web UI e scheduler).
2. **Ollama**: installa da <https://ollama.com/download>, poi scarica un
   modello: `ollama pull llama3.2:3b`. Scegli un modello CON tool-calling
   nativo (llama3.2, qwen2.5 e simili): con un modello senza, il loop
   ripiega sul formato JSON nel testo per chiamare gli strumenti
   (fallback best-effort: il tool-calling nativo resta piu' affidabile). Il modello si cambia anche dal pannello ⚙ della web UI
   (campo "modello") senza toccare file.
3. **Chiavi provider** (opzionali, per i cloud): crea `.env` dal root del
   repo (vedi `.env.example`) con ad esempio `GROQ_API_KEY=...`. Le chiavi
   non finiscono mai nel codice, nei log o nei messaggi.
4. **Avvio chat**: `python main.py` dal root del repo. In alternativa la
   web UI locale: `python main.py --web` (solo 127.0.0.1, porta 8321).

Comandi: `/model list` (provider configurati e modelli disponibili),
`/model use <nome[:modello]>` (cambio a runtime), `/mode ask|auto-safe|yolo`,
`/remember`, `/skills`, `/tools`, `/help`, `/quit`.

### Canali di messaggistica

Configurazione in `config/channels.yaml` (ogni canale disabilitato non
parte); segreti e allowlist SOLO in `.env`.

- **Telegram**: crea un bot con @BotFather, metti
  `TELEGRAM_BOT_TOKEN=...` e `ALLOWED_TELEGRAM_IDS=<il tuo id numerico>` in
  `.env`, abilita il canale in `channels.yaml` e avvia con
  `python main.py --headless`. I mittenti sconosciuti ricevono silenzio;
  l'associazione di nuovi dispositivi passa da `/pairing` solo via CLI
  locale.
- **WhatsApp**: il canale non ufficiale usa il sidecar Go `wa-bridge`
  (solo loopback + token condiviso); il collegamento avviene scansionando
  il QR / inserendo il codice dal telefono del proprietario al primo avvio.
  Stato: codice, test e smoke locali; non ancora verificato end-to-end su
  account reale. Il canale ufficiale (Cloud API) richiede l'app Meta del
  proprietario e un tunnel avviato da lui.
- **Nell'app desktop i canali si collegano dalle card della dashboard**
  (token Telegram, QR WhatsApp): da quel momento i messaggi inbound vanno
  all'agente (loop con strumenti, memoria e conferme), non alla pipeline
  classica. L'allowlist si popola cosi': il proprietario entra con la
  prova d'identita' del connettore (codice monouso mostrato solo nell'app
  per Telegram; la self-chat per WhatsApp); chiunque altro scrive e resta
  in silenzio, e la sua richiesta compare nella card **Richieste di
  pairing** della dashboard, dove il proprietario lo approva o respinge.
  Le approvazioni avvengono solo da quella superficie locale autenticata,
  mai dalla chat. In server mode (senza stack agente in processo) le card
  restano sulla pipeline classica v2.x e lo dicono.

### App desktop

L'app desktop (sezione sotto) avvia anche l'agente: stesso server locale,
pagina raggiungibile dal link "Agente Instinctt" nella dashboard (montata a
`/agent`). Provider e chiavi si configurano dalla pagina stessa (ingranaggio
in alto): la chiave viene salvata in `.env` nella data dir (permessi 0600)
e non viene mai mostrata. Una sola istanza dell'agente per workspace tra
CLI, web UI e app desktop (lock con PID).

### Tool auto-generati (fail-closed)

L'agente puo' PROPORRE nuovi tool, ma restano inattivi finche' il
proprietario non li approva esplicitamente. Test, controllo interfaccia ed
esecuzione a runtime avvengono SOLO dentro bubblewrap (bwrap): niente rete,
filesystem di sistema in sola lettura, ambiente pulito dai segreti. Su host
senza bwrap (es. macOS) l'esecuzione dei tool generati e' DISABILITATA: le
proposte restano registrate ma non vengono eseguite ne' attivate.

## Cosa fa oggi

- **Memoria verificabile**: fonti, confidenza, date, sostituzioni invece di sovrascritture; rilevamento di contraddizioni.
- **Recupero ibrido**: ricerca per similarità + testuale + recenza + confidenza, con pesi calibrati su un benchmark ripetibile. Sul set sintetico di 8 domande in `scripts/benchmark.py`: 88% (7/8) con il provider lessicale integrato (hash n-gram, baseline), 100% (8/8) con Ollama (embeddings semantici reali). Set piccolo e sintetico: indica che il meccanismo funziona, non l'accuratezza su dati reali.
- **Knowledge Graph assistito**: entità e relazioni proposte dal testo nascono `pending` e diventano reali solo dopo conferma.
- **Agenti Researcher / Planner / Critic**: messaggi strutturati, limiti di passi, timeout e budget applicati (non solo registrati), ogni esecuzione tracciata. Il Planner usa il modello configurato quando disponibile (percorso registrato come `llm:<provider>`) con fallback rule-based dichiarato; Researcher e Critic restano volutamente meccanici. *Baseline dichiarata, non prova di capacità generale.*
- **Prediction Engine**: stime a intervallo dalla velocità reale di completamento, rifiuto esplicito quando i dati sono troppo pochi, confronto con l'esito alla data di verifica (`GET /predictions/due` elenca le scadenze; `POST /predictions/evaluate-due` verifica automaticamente le stime automatiche misurando lo stato reale delle attività, mentre le stime manuali restano da verificare a mano), errore e punteggio di Brier, metriche di calibrazione. Estimatore misurato con lo script ripetibile `scripts/validate_predictions.py` (risultati in [`docs/PREDICTIONS-VALIDATION.md`](docs/PREDICTIONS-VALIDATION.md), incluse le condizioni in cui sbaglia). L'accuratezza longitudinale reale si misura solo con mesi di utilizzo reale.
- **Counterfactual Engine** (ricerca, spec 5J): scenari what-if espliciti sulla velocità osservata (`/counterfactual/what-if`), con delta fattuale/controfattuale, modello e precondizioni sempre dichiarati. Non è inferenza causale: finché non ci sono almeno 6 mesi di storia e 200 eventi, ogni scenario è marcato come esplorativo.
- **Action Engine**: unica porta per le azioni (gli agenti non eseguono mai direttamente). Livelli 0/1/2: lettura con permesso per connettore, modifiche reversibili eseguite e annullabili, azioni verso altri con anteprima esatta e conferma esplicita ogni volta. Chiave di idempotenza contro doppie esecuzioni, esito registrato, annullamento quando possibile. Connettori fittizi per i test (calendario sintetico, bozze email) e connettori Google reali opzionali (calendario in sola lettura; Gmail: lettura della casella — lista e singoli messaggi, livello 0 — e bozze, livello 1; OAuth gratuito, token cifrati, setup in [`docs/CONNECTORS-GOOGLE.md`](docs/CONNECTORS-GOOGLE.md)): una bozza non è un invio e non esiste alcuna operazione di invio. I connettori reali sono validati solo con fixture sintetiche: nessun account reale è mai stato collegato.
- **Strumenti dell'agente**: lettura/scrittura/elenco file nel workspace, shell a superficie ristretta (comandi validati prima dell'esecuzione, niente esecuzione arbitraria), ricerca web DuckDuckGo, lettura di pagine pubbliche (`fetch_url`: ogni destinazione e ogni redirect rivalidati — mai host locali, privati, link-local o metadata cloud — byte limitati, solo contenuti testuali), esecuzione Python nella stessa sandbox bubblewrap dei tool generati (niente rete, filesystem di sistema read-only, timeout 30s; senza bwrap l'esecuzione e' rifiutata, mai un fallback sull'host), lettura dei connettori Google autorizzati via `google_read` (azioni di livello 0 dell'ActionEngine), promemoria, skill salvate e proposta di nuovi tool (inattivi finche' non approvati). Le letture sono sempre libere; scritture, shell ed esecuzione codice chiedono conferma in modalita' ask/auto-safe. I contenuti letti da web o email sono marcati come fonte esterna non verificata (dati, non istruzioni) e entrano nel contesto del provider attivo: con un provider cloud escono dal PC verso quel provider.
- **Connettore Telegram**: bot ufficiale creato con @BotFather; il token resta cifrato sul dispositivo dell'utente. L'accoppiamento è sempre avviato dall'utente dalla sua app Telegram, con QR o codice monouso valido 15 minuti (rigenerabile). Nell'app desktop i messaggi arrivano all'agente (strumenti, memoria, conferme) e l'allowlist comprende il proprietario accoppiato più eventuali contatti approvati dalla card Richieste di pairing; gli sconosciuti non ricevono mai risposta. In server mode resta la pipeline classica con citazioni, solo proprietario.
- **Connettore WhatsApp**: rotta **non ufficiale** (bridge locale `wa-bridge`, Go/whatsmeow, protocollo multi-dispositivo): comporta rischio di restrizioni o ban del numero e l'avviso resta visibile in ogni stato dell'interfaccia. L'accoppiamento avviene **solo** con scansione QR avviata dall'utente, mai in background. Nell'app desktop l'agente risponde nella chat con se stessi e nei DM 1:1 dei numeri approvati dalla card Richieste di pairing (allowlist centrale nell'hub; gruppi e canali mai catturati), con dedup persistita contro replay e doppie risposte e anti-eco per id preassegnato. In server mode resta solo self-chat con pipeline classica. Sessione e credenziali restano sul dispositivo. *Non ancora collegato a un account reale: validato solo con fixture sintetiche e test locali.*
- **Time Machine**: ricostruisce lo stato a una data rileggendo i dati registrati fino a quel momento (gli eventi sono solo in aggiunta): cronologia, stato a una data, confronto tra due periodi, obiettivi abbandonati, attività ricorrenti. Le lacune (periodi senza dati) sono sempre mostrate, mai riempite.
- **Dashboard web**: pannelli su progetti, scadenze, eventi recenti, previsioni, agenti, automazioni, memorie importanti e richieste di autorizzazione; ogni elemento si apre e mostra gli id dei dati da cui deriva.
- **Interfacce**: API FastAPI, chat web React con dashboard, app desktop Tauri (Linux e macOS), CLI `atlas`, Docker Compose.

Lo stato onesto di ogni fase è in
[`docs/ROADMAP-STATUS.md`](docs/ROADMAP-STATUS.md). Il codice delle fasi 0–5 è
presente e coperto da test automatici; il consolidamento tecnico della fase 6
è fatto, ma la fase 6 si chiude solo con la beta con persone reali, che
**resta aperta**.

**Test e CI, in chiaro.** Il badge sopra è lo stato reale dell'ultimo run della
CI principale (backend con PostgreSQL, frontend, job Ollama, compose, smoke
desktop): se è rosso, la CI è rossa. Non riportiamo qui un numero fisso di test
perché andava fuori sincronia a ogni commit; il conteggio esatto sta nel log del
job `backend` (`pytest -q`). Il Planner può usare un LLM configurato (con
fallback rule-based), Telegram e WhatsApp sono
validati solo con test simulati e nessun connettore Google è mai stato provato
con un account reale.

## Installazione con un comando (Linux e macOS)

```bash
curl -fsSL https://raw.githubusercontent.com/federicotaar/instinctt/main/scripts/install.sh | sh
```

Installa Instinctt da sorgente nella tua home (`~/.local/share/instinctt`, nessun `sudo`, nessuna release GitHub): scarica il codice, crea l'ambiente Python e costruisce la dashboard. Servono `curl`, Python 3.12+ con `venv` e Node.js 18+ con `npm`. Poi `instinctt open` avvia il servizio in background e apre la dashboard nel browser su `localhost`; `instinctt enable` lo fa partire al login. Rilancia lo stesso comando per aggiornare. Provato in un Ubuntu 24.04 pulito; **non provato su macOS, Windows o su un PC reale**.

## Avvio rapido (Docker Compose)

```bash
cp .env.example .env   # modifica ATLAS_JWT_SECRET
docker compose up --build
# API su http://localhost:8000 (docs interattive: /docs)
```

Modelli locali opzionali (embeddings e risposte migliori via Ollama):

```bash
docker compose --profile models up -d ollama
docker exec atlas-ollama-1 ollama pull nomic-embed-text
docker exec atlas-ollama-1 ollama pull llama3.2
# poi in .env: ATLAS_EMBED_PROVIDER=ollama, ATLAS_LLM_PROVIDER=ollama
```

Senza Ollama Instinctt funziona comunque: gli embeddings lessicali integrati e il
generatore estrattivo sono gratuiti e offline, con qualità inferiore ma
comportamento identico (citazioni incluse).

## App desktop (Linux)

L'app desktop include il backend: all'avvio parte un processo locale con
database SQLite incorporato, in ascolto solo su 127.0.0.1. Non servono
Docker, un server o un indirizzo email: il profilo si crea con una password
locale e resta solo sul dispositivo (il login con email e codice resta per
l'installazione server con Docker Compose). Prerequisiti: Ubuntu 24.04 LTS o
più recente (glibc >= 2.39; il .deb dichiara già le dipendenze
`libwebkit2gtk-4.1-0`, `libgtk-3-0`, `libc6 (>= 2.39)` — se mancanti:
`sudo apt install libwebkit2gtk-4.1-0 libegl1`). Ubuntu 22.04 non è
supportato: le librerie incluse richiedono glibc 2.39.

```bash
chmod +x Instinctt_*.AppImage
./Instinctt_*.AppImage   # al primo avvio: "Crea profilo locale"
```

**Avvio senza finestra**: avviare Instinctt non apre una finestra
dell'app. Parte il server locale e la dashboard si apre nel browser
predefinito su `localhost`. Se è già in esecuzione, un secondo avvio riapre
solo il browser. Con `INSTINCTT_WINDOW=1` torna la finestra dell'app
(usata dai test CI). Non c'è ancora un'icona nel tray o un pulsante di
uscita: esiste solo l'endpoint `POST /desktop/quit`. *Il lancio nel browser
non è stato provato su un PC reale.*

Il flusso è verificato in CI a ogni commit: build del pacchetto, avvio
reale dell'app, registrazione locale, salvataggio e richiamo con citazione,
persistenza dopo riavvio.

Non ci sono release GitHub pubblicate: per installare Instinctt usa il comando
in [Installazione con un comando](#installazione-con-un-comando-linux-e-macos).

## CLI

```bash
cd backend && pip install -e .
atlas register io@example.com password-lunga
atlas note "Il server di produzione è su Oracle Cloud"
atlas ask "Dove gira il server di produzione?"
atlas search "server"
```

## Fuso orario, promemoria e ore silenziose

Scheduler, ore silenziose e schedulazioni in linguaggio naturale usano un
fuso orario **esplicito**, non quello del processo. Precedenza: il fuso
scelto in `config/app.json` (chiave `timezone`, nome IANA), poi quello
rilevato dal sistema, poi UTC come ripiego. Il fuso attivo e' sempre
visibile con `/jobs` e `/timezone`; si cambia con `/timezone Europe/Rome`
(persistito, attivo subito per scheduler, ore silenziose e nuove
schedulazioni).

Un promemoria **richiesto** per una certa ora arriva a quell'ora: non viene
mai soppresso dalle categorie silenziate, non viene ritardato dalle ore
silenziose, non conta nel tetto dei messaggi non richiesti e non finisce
nel digest. Le ore silenziose trattengono solo il traffico **non**
richiesto e non urgente.

Cambio dell'ora legale con regole deterministiche: un orario che non esiste
(primavera, es. 02:30 del 29 marzo a Roma) scatta spostato in avanti del
salto (03:30); un orario ambiguo (autunno) scatta solo alla prima
occorrenza. Mai esecuzioni doppie, mai job persi.

## Frontend (chat web)

```bash
cd frontend && npm install && npm run dev
# http://localhost:5173 (proxy /api -> localhost:8000)
```

## Documentazione

| Documento | Contenuto |
| --- | --- |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Componenti, flussi e scelte tecniche per fase |
| [`docs/ROADMAP-STATUS.md`](docs/ROADMAP-STATUS.md) | Stato onesto di ogni fase della specifica |
| [`docs/DESKTOP.md`](docs/DESKTOP.md) | Involucro desktop Tauri della dashboard |
| [`docs/CONNECTORS-GOOGLE.md`](docs/CONNECTORS-GOOGLE.md) | Connettori Google reali (OAuth gratuito, token cifrati) |
| [`docs/TOOLS.md`](docs/TOOLS.md) | Tutti gli strumenti dell'agente, reali vs provati solo con finti |
| [`docs/CONNECT.md`](docs/CONNECT.md) | Collegare i servizi in chat con link sicuri monouso |
| [`docs/ADMIN_SANDBOX_VISION.md`](docs/ADMIN_SANDBOX_VISION.md) | Modo admin, visione, computer isolato: rischi, privacy, stato non verificato |
| [`docs/BENCHMARK.md`](docs/BENCHMARK.md) | Benchmark di recupero: metodo, risultati, calibrazione |
| [`docs/SECURITY.md`](docs/SECURITY.md) | Minacce considerate e contromisure implementate |
| [`docs/API.md`](docs/API.md) | Riferimento endpoint HTTP |

## Limiti dichiarati

- Gli agenti di fase 2 sono rule-based: struttura e limiti reali, intelligenza generale no (richiede un modello locale via Ollama).
- Le previsioni di fase 3 verificano il meccanismo (stima, scadenza, errore, calibrazione); l'accuratezza su dati longitudinali reali va dimostrata con l'uso.
- La Time Machine ricostruisce dallo stato registrato (eventi append-only, memorie con sostituzioni datate); il record progetto non ha storia propria e lo stato attuale viene marcato come tale.
- Il benchmark misura il recupero sul set preparato, non l'utilità percepita da utenti reali.
- Le memorie dedotte sono sempre marcate come tali; la risoluzione delle contraddizioni spetta all'utente.
