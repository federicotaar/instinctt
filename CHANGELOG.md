# Changelog

Modifiche rilevanti di ATLAS, dalle piu recenti.

## Non rilasciato

- GitHub: chiude issue (`close_issue`, con motivo facoltativo completed/not_planned) e aggiunge etichette a issue e PR (`label_issue`). Entrambe restano azioni che chiedono conferma, come l'apertura di issue. Test dedicati; provato solo con risposte simulate.

- Connettori, secondo giro: Spotify controlla la riproduzione (`play`, `next_track`, `previous_track`, `volume`, serve Premium); Slack legge le discussioni (`thread`) e risponde dentro (`reply_thread`); Classroom mostra i materiali dei corsi (`classroom_materials`); Drive carica file di testo veri con upload multipart (`drive_upload`, con link pronto: il trasporto HTTP ora sa inviare corpi grezzi, provato end-to-end con un server reale su loopback). In modalita' autonoma partono da sole `play`/`next_track`/`previous_track`, `reply_thread` e `drive_upload` (azioni additive, come creare un Doc); il volume resta dietro conferma. Test dedicati per ogni azione; provato solo con risposte simulate, nessun account reale collegato.

- Connettori, potenziamento: Google impara a modificare ed eliminare eventi di Calendar (`calendar_update`, `calendar_delete`), completare attivita' di Tasks (`tasks_complete`), creare un Google Doc con un testo (`docs_create`, con link pronto) e leggere gli annunci di Classroom (`classroom_announcements`); GitHub apre issue (`create_issue`). In modalita' autonoma puo' usare da solo solo `docs_create` e `tasks_complete`; modifiche/eliminazioni di eventi e apertura di issue restano dietro conferma. Il giro autonomo ora sa lasciarti i contenuti lunghi in un Doc con il link invece di un muro di testo. Test dedicati per ogni azione; provato solo con risposte simulate, nessun account reale collegato.
- Autonomia, robustezza: un valore corrotto in `last_decision` non fa piu' saltare il giro decisionale con ValueError; il contatore riparte da adesso. Due test di regressione.
- Nuovo comando `instinctt upgrade`: scarica l'ultimo codice dal ramo main, aggiorna backend e dashboard, riavvia il servizio se era acceso. Dati, configurazione e memoria restano al loro posto; se qualcosa va storto a meta' giro, l'installazione precedente viene ripristinata. 18 test dedicati (`tests/test_upgrade.py`). Non provato su un'installazione reale: testato su installazioni finte e con server locale.
- Terminale piu' bello: `instinctt upgrade` e gli installer (install.sh, install.ps1) mostrano banner, colori e avanzamento animato; quando l'output non e' un terminale (log, pipe, NO_COLOR) tornano automaticamente a testo semplice. install.sh provato davvero con un'installazione completa in sandbox (download, venv, pip, build npm): funziona in entrambi i modi. install.ps1 non provato su Windows reale.
- install.ps1, fix: la prima versione colorata ignorava INSTINCTT_HOME e INSTINCTT_BRANCH e cambiava il launcher (la CI windows-install e' stata rossa per questo); comportamento precedente ripristinato, resta la nuova grafica.
- fetch_url riparato: dal 9 novembre OGNI pagina reale falliva con TypeError (`putrequest` non accetta `headers=`; le intestazioni ora vanno con `putheader`). In piu': le pagine oltre 256 KB vengono troncate e lette invece di dare errore, il charset dichiarato dal server e' rispettato (siti vecchi in latin-1), User-Agent aggiornato a Instinctt. Aggiunti 6 test end-to-end con un server HTTP vero (prima il trasporto era coperto solo da mock e il bug non emergeva). Provato davvero su example.com, Wikipedia, Repubblica, GitHub e ilMeteo dalla sandbox di build: testo estratto corretto.
- Autonomia, fix: `sent_at` restava valorizzato anche sulle mail annullate o fallite, facendole sembrare partite. Ora e' valorizzato solo sugli invii veri.
- Autonomia, test: suite dedicata (`tests/test_autonomy.py`, 26 test) per config, interruttore e livelli, coda di uscita, annulli, giro decisionale e registro. Gira senza database esterno.
- Autonomia: Instinctt decide da solo cosa fare e lo fa (risponde alle mail che lo richiedono, aggiunge eventi e task) e ti avvisa dopo. Acceso di default; guardrail sempre attivi: coda di uscita di 120 s con annullo, tetto di 20 invii al giorno, una sola risposta per messaggio, registro, interruttore `/autonomy off`. Dettagli in `docs/AUTONOMY.md`. Il modo admin sul PC non cambia.
- Non provato: nessun invio Gmail reale, nessun OAuth reale, nessuna decisione di un modello reale; solo test con risposte simulate.

## 2026-11-28 - v3.0.5

- Unione delle due linee di sviluppo: l'agente locale (v3.0.x: strumenti, Gmail in lettura, web, python_exec in sandbox, Telegram/WhatsApp) e il lavoro su `main` (Counterfactual Engine esplorativo, Planner LLM con fallback, validazione delle previsioni, filtro citazioni Ollama, `describe_conflict`, test di sicurezza e privacy, CI riparata).
- Rinomina: il prodotto si chiama **Instinctt** (nome visibile in app, finestra, installer, README e documenti; nuovo logo). Restano con il nome vecchio, per non rompere installazioni e dati esistenti: variabili `ATLAS_*`, comando `atlas`, nomi dei database, identificatore dell'app, nome del repo, URL atlas.federicotaranu.* e il bot Telegram @atlasofficiallocal_bot.
- Avvio senza finestra: aprendo Instinctt parte il server locale e la dashboard si apre nel browser predefinito su `http://127.0.0.1:8000/` (o sulla prima porta libera tra 8100 e 8108). Un secondo avvio riapre solo la dashboard. Il backend serve la dashboard e solo su loopback. Per chiudere Instinctt: `curl -X POST -H "X-Instinctt-Quit: 1" http://127.0.0.1:8000/desktop/quit` (cambia porta se serve). `INSTINCTT_WINDOW=1` riporta la vecchia finestra desktop (usata dai test CI).
- Nessuna funzionalita' dell'agente rimossa nell'unione. Conflitti risolti a mano in README, `.env.example`, `dashboard.py`.
- Non provato: gli installer non sono stati provati su una macchina reale; Google, Telegram e WhatsApp restano validati solo con fixture sintetiche.

## 2026-11-24

- Backend: helper date condivisi `days_between`, `start_of_day`, `week_start` e `to_iso_z`.
- Backend: nuova relazione `collabora_con` nel grafo; saluti ("Ciao", "Grazie", ...) esclusi dalle entita candidate.
- Test unitari aggiunti per embeddings, generatori (Ollama simulato), predizioni, contraddizioni, router e credenziali.

## 2026-11-19

- Backend: nuovi pattern relazionali nel grafo (`studia_a`, `abita_a`, `fa_parte_di`).
- Backend: `extract_relations()` estratta come funzione pura e coperta da test.
- Backend: piu avverbi e indicazioni temporali esclusi dalle entita candidate
  ("Forse ...", "Ecco ...", "Stasera ...").
- Backend: "Progetto X" non viene piu classificato come persona.
- Backend: i promemoria ("ricordami di ...", "non dimenticare ...") si salvano
  come nuova informazione invece di essere classificati come azioni.
- Backend: il classifier riconosce "dimmi ..." come domanda.
- Backend: numeri con punto migliaia ("1.000") letti bene nel rilevamento
  contraddizioni: "1.000 euro" e "1000 euro" non sono piu un falso conflitto.
- Test: copertura unitaria pura per entities, contradictions ed embeddings.
- Backend: matematica delle stime (`_interval`) e curva di calibrazione
  (`calibration_buckets`) estratte come funzioni pure e coperte da test
  (brier_score, chiave settimana ISO incluse).
- Backend: `_choose_bucket_days` e `_gap_runs` della time machine estratte
  come funzioni pure e testate.
- Backend: nuovo endpoint `GET /graph/stats` con i conteggi del grafo
  (entita e relazioni per tipo/stato), coperto da test su DB reale.
- Backend: validazione delle memorie estratta in `validate_memory_input`
  (pura) e coperta da test.
- Backend: `LocalHashEmbedder` rifiuta dimensioni non positive invece di
  fallire con una divisione per zero al primo testo.
- Test: copertura pura per LocalHashEmbedder ed ExtractiveGenerator.
- Backend: il helper `_aware` (naive = UTC), copiato in tre servizi, vive
  ora in `app/services/dates.py` come `aware()` condiviso e testato.
- Backend: anche l'Action Engine usa il helper condiviso `aware()`.
- Test: fallback locale del ModelRouter e forma d'errore API stabile.
