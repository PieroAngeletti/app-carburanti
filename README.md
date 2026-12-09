# Carburanti

Prima versione sperimentale di una web app mobile per consultare i prezzi MIMIT e salvare distributori preferiti.

## Stato e limiti

- L'app prova a consultare direttamente l'endpoint pubblico usato dal portale Osservaprezzi (`ospzApi/search/zone`) e il dettaglio impianto (`ospzApi/registry/servicearea/{id}`). Il Ministero dichiara che il portale mostra i prezzi comunicati dai gestori in tempo reale; non abbiamo trovato una specifica API ufficiale per sviluppatori né una garanzia documentata per uso da siti di terzi.
- L'accesso da browser può essere bloccato dalle regole CORS del MIMIT. In quel caso i prezzi live non funzionano finché non verifichiamo una strada autorizzata; l'app mostra un errore chiaro e non sostituisce i prezzi con esempi inventati.
- La voce "Prova la schermata con dati simulati" usa esempi inventati, marcati in modo evidente e non salvabili come prezzi reali.
- Mappa basata su Leaflet e tessere OpenStreetMap con attribuzione. I server di mappe pubblici hanno regole d'uso e non garantiscono capacità o disponibilità illimitate.
- La scheda Percorsi è predisposta ma la ricerca lungo itinerario viene dopo la verifica dei servizi gratuiti e dei loro limiti.

## Privacy

Nessun account, analytics, pubblicità, server dell'app o tracciamento in background. La posizione è richiesta solo dopo aver premuto "Usa la mia posizione". Preferiti e impostazioni restano nel localStorage del browser e possono essere persi cancellando i dati del sito. È possibile esportare/importare un backup JSON.

## Installazione su Android

Quando GitHub Pages è attivo, aprire il link del sito in Chrome, toccare il menu ⋮ e scegliere "Aggiungi a schermata Home" o "Installa app". I prezzi richiedono connessione Internet. La pagina e le preferenze restano consultabili offline; la mappa e i dati live richiedono rete.

## Riferimenti

- Fonte dati: MIMIT, Osservaprezzi Carburanti.
- API non ufficiale/documentata dal Ministero: endpoint osservati nel sito e descritti da documentazione comunitaria. Non è un'app ufficiale del MIMIT.
- Cartografia: © OpenStreetMap contributors; libreria Leaflet.

## Licenza

Nessuna licenza del software è stata aggiunta in questa fase. La scelta verrà fatta in seguito. I marchi dei distributori e i dati ministeriali restano soggetti ai rispettivi titolari e condizioni.
