# Cold minute — verdict

Verdetto: il minuto a freddo NON si elimina da dentro la VM. Il collo di bottiglia è fuori: il runtime agente avvia il "giro" solo al suo scheduling (wake 20:36 visto, giro partito dopo). Tutto il lato VM è già sub-secondo (loop 0.13s, inotify wake). Lo si può solo mitigare, non rimuovere.

## Cosa NON funziona (motivo)
- "Sveglia più veloce" già fatta: inotifywait sull'inbox + poll 2s del loop; rilevazione 0.13s. Il ritardo non è qui.
- Suppressione wake 10min→3min riduce eco ma non accorcia l'avvio del giro.
- Brief pre-calcolato (matrix-brief.json) già scritto dal loop; il giro lo ignora e rilegge inbox+handled+jq. Risparmio marginale (ms), non minuti.

## Cosa riduce il danno (passi concreti)
1. Tenere il giro vivo: usare matrix-stay.py (60s) dopo ogni risposta → caldo 5-19s invece di 60s. Già disponibile; renderlo automatico nel prompt di risposta.
2. Meno chiamate per giro: hook già produce NEW_JSON con messaggi pronti; leggere matrix-brief.json invece di re-parsare inbox+handled+jq. Modificare il giro per consumare brief first, fallback inbox.
3. Dedup per event_id già presente: non toccare, evita doppi giri.
4. Non tentare di forzare il runtime da VM (impossibile): nessun cron/loop può avviare un giro agente; il wake è l'unico canale.
5. Se si vuole ulteriore riduzione: allungare matrix-stay a 90-120s (costo: sessione aperta più a lungo) — tradeoff accettabile solo se il chat è attivo.

## Se niente toglie il minuto
Sì: a freddo (nessun giro vivo) il minuto resta. L'unica vera cura è tenere un giro caldo (stay) o accettare la latenza del primo messaggio.