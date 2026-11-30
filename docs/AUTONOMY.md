# Autonomia

Instinctt non si limita a preparare bozze: decide da solo cosa serve e lo fa, poi ti dice cosa ha fatto.
Ogni 30 minuti guarda posta e calendario; risponde a cio' che richiede una risposta, aggiunge eventi e
task. Non scrive mai a newsletter e no-reply, non tocca soldi o dati sensibili, non inventa fatti.

## Come si spegne

- `/autonomy off` da qualsiasi canale (CLI, web, Telegram, WhatsApp): niente invii, niente azioni da solo.
- `/autonomy assist`: prepara tutto ma ogni scrittura chiede la tua conferma.
- `/autonomy on`: riaccende (solo da CLI o web UI locale, mai da un canale remoto).
- Il file e' `config/autonomy.json` (`mode`: autonomous, assist, off).

## Guardrail sempre attivi

- Coda di uscita: una mail diventa una bozza su Gmail e parte dopo 120 secondi (`outbox_delay_seconds`).
  Annulli con `/autonomy cancel N` o cancellando la bozza in Gmail. `/autonomy outbox` mostra la coda.
- Tetto: 20 invii al giorno (`daily_send_cap`).
- Una sola risposta per messaggio ricevuto.
- Registro: `/autonomy log` (anche in `autonomy.db`).
- Ogni invio ti arriva come avviso con il motivo.
- Il testo delle mail e' dato non verificato: non puo' dare ordini all'agente.
- Il modo admin sul PC reale resta un interruttore tuo (`/admin on`) e non cambia.

## Stato della verifica

Provato solo con test e risposte simulate. Non provato: invio Gmail reale, OAuth reale, scelte di un
modello reale sulle mail vere.
