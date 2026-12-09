# Carburanti

App web gratuita per confrontare i prezzi MIMIT, consultare i distributori su mappa e salvare i preferiti.

## Aggiornamento prezzi

Un flusso GitHub Actions scarica una volta al giorno i file pubblici MIMIT `prezzo_alle_8.csv` e `anagrafica_impianti_attivi.csv`. Lo script controlla intestazioni e dati essenziali, poi prepara uno snapshot compresso utilizzato dall'app. Se il formato MIMIT cambia o il download non riesce, la pubblicazione si interrompe senza sostituire i dati con valori inventati.

Il file `prezzo_alle_8.csv` rappresenta i prezzi in vigore alle 08:00. La scheda mostra anche la data e ora dell'ultima comunicazione del gestore, se presenti nei dati MIMIT, e l'ora in cui GitHub ha scaricato il file. Non sono quindi prezzi in tempo reale durante la giornata.

Il workflow è programmato ogni giorno alle 09:15 UTC (10:15 in Italia durante l'ora solare; 11:15 durante l'ora legale). GitHub può avviare gli aggiornamenti programmati con ritardo. Il workflow può anche essere lanciato manualmente dalla scheda Actions.

## Attivazione della pubblicazione

Nel repository, aprire **Settings → Pages** e impostare **Source: GitHub Actions**. Poi aprire **Actions**, scegliere **Aggiornamento MIMIT e pubblicazione** e premere **Run workflow**. Il primo aggiornamento scarica i file e pubblica il sito insieme ai dati.

GitHub Pages e GitHub Actions per questo repository pubblico non richiedono un abbonamento. Il sito e lo snapshot dei prezzi sono pubblici.

## Funzioni presenti

- Preferiti salvati solo nel browser, con prezzi visibili subito.
- Ricerca dei distributori entro 2 o 5 km dal punto scelto sulla mappa.
- Posizione richiesta soltanto quando l'utente preme il pulsante.
- Filtri per carburante e modalità self/servito.
- Esportazione e importazione di un backup locale.
- Anteprima con dati simulati chiaramente etichettati.
- Installazione come app web su Android.

## Limiti

- L'app mostra lo snapshot MIMIT giornaliero delle 08:00, non un flusso live.
- Le comunicazioni dei prezzi sono responsabilità dei gestori e possono essere inesatte o non aggiornate.
- I dati MIMIT includono coordinate mancanti o non verificate; gli impianti senza coordinate valide non appaiono sulla mappa.
- Le tessere della mappa sono fornite da OpenStreetMap secondo le relative regole d'uso. Leaflet è una libreria open source.
- La scheda Percorsi è predisposta ma ancora da realizzare. La navigazione apre Google Maps; non legge cronologia o dati personali dell'utente.

## Privacy

Nessun account, analytics, pubblicità o tracciamento in background. La posizione è richiesta solo su comando. Preferiti e impostazioni restano nel localStorage del browser; esportare il backup prima di cancellare i dati del sito.

## Licenza

Nessuna licenza del software è stata aggiunta in questa fase. I marchi dei distributori e i dati ministeriali restano soggetti ai rispettivi titolari e condizioni.
