# Strumenti dell'agente (Instinctt)

Ogni capacita' e' uno strumento richiamabile dal modello (`ALL_TOOLS`, 40 strumenti), con schema,
regola di permesso e conferma. Il test `backend/tests/test_tool_audit.py` verifica per ciascuno: schema valido,
regola di permesso in ogni modalita', esecuzione attraverso il vero loop tool-calling con un modello finto,
stop se l'utente rifiuta, blocco se l'interruttore locale e' spento.

## Cosa e' verificato e cosa no (onesto)
- **Verificato con test automatici:** schemi, permessi, instradamento nel loop, formato nativo dei provider.
  Nel test del loop i corpi sono sostituiti da registratori (nessun effetto reale); i corpi veri sono provati
  con finti (rete/programmi simulati) nei test di ciascun modulo.
- **Verificato dal vivo (solo URL, non tramite l'agente):** Open-Meteo (geocoding e previsioni), Nominatim e OSRM
  rispondono con JSON reale.
- **NON verificato:** mai eseguito sul PC reale di Fred; nessun account reale collegato; Google OAuth mai fatto
  contro Google; tunnel Cloudflare e `cloudflared` mai provati; Pollinations (immagini cloud) non verificato;
  strumenti che richiedono programmi locali (pdftotext, tesseract, espeak-ng, whisper, xclip, notify-send) dipendono
  da cosa e' installato.

## Privacy
Locale = non esce dal PC. Rete = la richiesta esce verso il servizio indicato.
`weather`, `geocode`, `route`, `rss_read`, `web_search`, `fetch_url`, connettori: rete.
`image_generate`: locale se `ATLAS_IMAGEGEN_CMD`, cloud (Pollinations) solo con `ATLAS_IMAGEGEN_CLOUD=1`.
Gli appunti si leggono solo con conferma (modalita' ask).

## Permessi
Lettura: eseguita. Scrittura/azione: chiede conferma (in yolo no). Scritture dei connettori: sempre conferma.
Admin, sandbox, visione schermo: negati finche' l'interruttore locale e' spento (spenti di default).
Percorsi fuori dal workspace: conferma. `.env` e file protetti: negati.
Gmail: bozze e, con l'autonomia accesa (default), invio tramite coda annullabile (docs/AUTONOMY.md).

## Elenco
| Strumento | Cosa fa | Tipo |
|---|---|---|
| `read_file` | Legge un file di testo dal workspace dell'agente. | lettura |
| `write_file` | Scrive (o sovrascrive) un file di testo nel workspace dell'agente. | scrittura/azione |
| `list_dir` | Elenca il contenuto di una cartella del workspace. | lettura |
| `shell` | Esegue un comando dalla superficie ristretta nel workspace: solo comandi di lettura/ispezione allowlistati (ls | scrittura/azione |
| `web_search` | Cerca sul web con DuckDuckGo: titoli e link dei primi risultati. Per leggere una pagina usa fetch_url. La quer | lettura |
| `fetch_url` | Scarica una pagina web pubblica e ne restituisce il testo. Solo http/https su host pubblici: mai la macchina l | lettura |
| `python_exec` | Esegue codice Python in una sandbox isolata (bubblewrap): niente rete, filesystem di sistema in sola lettura,  | scrittura/azione |
| `google_read` | Legge dai connettori Google autorizzati dell'utente, via ActionEngine (azioni di sola lettura, livello 0): goo | lettura |
| `connector_read` | Legge da un servizio esterno o da cartelle autorizzate dall'utente (token e permessi nel .env). Servizi e azio | lettura |
| `connector_write` | Scrive su un servizio esterno o in una cartella autorizzata: github: comment(repo, number, body); google: cale | scrittura/azione |
| `admin_shell` | MODO ADMIN (solo se Fred l'ha acceso): esegue un comando bash COMPLETO sul PC reale (pacchetti, servizi, file  | scrittura/azione |
| `admin_write` | MODO ADMIN: scrive un file di testo con percorso assoluto ovunque (anche di sistema, se i permessi dell'utente | scrittura/azione |
| `admin_rollback` | MODO ADMIN: ripristina un file allo stato precedente a una admin_write (id del backup). | scrittura/azione |
| `sandbox_shell` | Esegue un comando bash nel TUO computer isolato (container Ubuntu con schermo virtuale, Chromium, file propri; | scrittura/azione |
| `sandbox_gui` | Agisce sullo schermo del computer isolato: click (x,y), scrittura di testo o tasto. Dopo ogni azione fa da sol | scrittura/azione |
| `sandbox_screenshot` | Guarda lo schermo del computer isolato: screenshot e descrizione con il modello vision. | scrittura/azione |
| `describe_image` | Descrive un'immagine (PNG/JPEG/WebP/GIF) del workspace con un modello vision: locale di default (l'immagine no | lettura |
| `screen_look` | Cattura UNA schermata del PC reale di Fred e la descrive. Solo se Fred ha acceso la visione dello schermo (/vi | scrittura/azione |
| `schedule_job` | Crea un promemoria una tantum (kind=once, schedule='YYYY-MM-DD HH:MM') o un job ricorrente (kind=cron, schedul | scrittura/azione |
| `proactive_feedback` | Registra il feedback di Fred sui messaggi proattivi: piu' o meno di una categoria (job, brief, heads-up, remin | scrittura/azione |
| `save_skill` | Salva la procedura di un task a piu' passi riuscito come skill riusabile. Nasce come proposta: Fred la attiva  | scrittura/azione |
| `propose_tool` | Proponi un nuovo tool auto-generato: scrivi codice Python (deve esporre name, description, parameters e run(ar | scrittura/azione |
| `connect_service` | Collega, controlla o scollega un servizio quando Fred lo chiede in chat ("connetti GitHub"). action: list / st | scrittura/azione |
| `clipboard_read` | Legge gli appunti del PC di Fred (testo). Chiede conferma: possono contenere dati privati. | scrittura/azione |
| `clipboard_write` | Copia un testo negli appunti del PC. | scrittura/azione |
| `notify` | Mostra una notifica sul desktop di Fred. | scrittura/azione |
| `system_info` | Info sul PC: sistema, CPU, RAM, disco, GPU, carico. | lettura |
| `time_now` | Data e ora esatte (fuso orario di Fred), giorno della settimana, somma di giorni a una data. Usalo invece di i | lettura |
| `unit_convert` | Converte unita' (lunghezza, massa, volume, velocita', dati, tempo, temperatura c/f/k). | lettura |
| `read_document` | Legge il testo di un PDF, DOCX, TXT, MD, CSV o JSON (locale). | lettura |
| `ocr_image` | Legge il testo scritto in un'immagine o scansione con tesseract (locale). | lettura |
| `image_generate` | Genera un'immagine da un testo. Locale con ATLAS_IMAGEGEN_CMD; il servizio gratuito Pollinations solo con ATLA | scrittura/azione |
| `speech_to_text` | Trascrive un file audio in locale (whisper). | lettura |
| `text_to_speech` | Crea un file audio parlato in locale (espeak-ng o say). | scrittura/azione |
| `rss_read` | Legge un feed RSS/Atom pubblico (notizie, blog). | lettura |
| `weather` | Meteo attuale e previsione (Open-Meteo, gratis). Il nome del luogo esce dal PC. | lettura |
| `geocode` | Coordinate e nome completo di un luogo (OpenStreetMap, gratis). | lettura |
| `route` | Distanza e tempo in auto tra due luoghi (OSRM pubblico, gratis). | lettura |
| `memory_save` | Salva una nota a lungo termine su Fred (preferenze, fatti utili). | scrittura/azione |
| `memory_search` | Cerca nelle note a lungo termine. | lettura |

## Non costruito
- Un tool per ogni azione di ogni connettore: li coprono i generici `connector_read` / `connector_write`
  (la descrizione elenca tutte le azioni; verificato dal test).
- Device-code flow per i servizi diversi da Google: usano il modulo con token.

## Tool-calling nativo
Gia' presente (non nuovo): OpenAI-compat (Gemini, Groq, OpenAI, OpenRouter), Anthropic, Ollama; per i modelli senza
function calling c'e' il ripiego JSON-nel-testo. Il test audit controlla che tutti gli strumenti siano offerti
nel formato di ogni provider.
