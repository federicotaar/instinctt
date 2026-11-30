# Collegare i servizi in chat (link sicuri)

Non servono pulsanti: Fred scrive in chat (es. "connetti Google") e l'agente usa lo strumento `connect_service`
(azioni: list, start, status, disconnect).

## Come funziona
1. L'agente genera un link monouso su `127.0.0.1` con porta e token casuali (scade in circa 10 minuti, un solo uso).
2. Si apre un modulo minimo; il segreto va direttamente nel file locale `~/.instinctt/secrets.json`
   (permessi 0600), mai nella chat ne' nei log. I segreti salvati sono in sola scrittura.
3. I valori sono filtrati da log e testo in uscita.
4. Google: prima il modulo per client id e secret, poi OAuth con PKCE sul redirect locale. Scope Gmail con `gmail.compose`:
   permette di inviare: l'agente lo fa solo con l'autonomia accesa (default), via coda di uscita annullabile (docs/AUTONOMY.md).
5. `disconnect` rimuove solo i valori dello store (avvisa se il valore viene da `.env`).

## Tunnel per il telefono
Opzionale e spento di default: `ATLAS_SECURE_TUNNEL=1` avvia un quick tunnel gratuito di Cloudflare (serve `cloudflared`).
Vale solo per i moduli con token, mai per OAuth, e si chiude dopo l'uso.

## Non verificato
Mai provato sul PC reale; tunnel e `cloudflared` mai provati; Google OAuth mai eseguito contro Google
(Fred deve creare una volta un client OAuth gratuito in Google Cloud, non automatizzabile);
il consenso Google funziona solo sul PC. Il pannello impostazioni resta opzionale.
