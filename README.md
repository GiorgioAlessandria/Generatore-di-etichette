# Generatore di etichette

Applicazione Flask per generare etichette da un ordine di produzione oppure da inserimento manuale.

## Struttura

- `app.py`: crea e configura l'applicazione Flask.
- `run.py`: avvia il sistema in locale usando i file della cartella corrente.
- `routes.py`: contiene solamente le pagine web e la gestione delle richieste.
- `label_service.py`: seleziona il layout, applica il fallback standard e crea PNG/PDF.
- `pattern_generator_lissajour.py`: layout standard.
- `pattern_generator_probake.py`: layout ProBake/USA.
- `models.py`: anagrafica articoli, parametri e associazioni modello-layout.
- `pdf_reader.py`: legge matricola e articolo dall'ordine di produzione.
- `templates/` e `static/`: interfaccia e risorse grafiche.

## Selezione del layout

Le varianti disponibili sono registrate in `label_service.py`:

```python
GENERATORI_ETICHETTE = {
    "standard": label_generator,
    "usa": label_generator_probake,
}
```

Ogni articolo può avere più profili etichetta. Ciascun profilo associa layout, sito stampato e URL del QR code, per esempio un profilo Bernardi e uno per ogni rivenditore. Un articolo senza profili usa i valori predefiniti del layout `standard`. Nell'URL QR si può usare `{serial}` come segnaposto della matricola, per esempio `https://bernardi.it/?matricola={serial}`.

Nel layout ProBake la descrizione dell'anagrafica è centrata nella prima riga e il modello occupa la seconda. Dalla terza riga la tabella è divisa in due celle: anno/matricola, voltaggio/corrente, potenza/fasi e frequenza/peso. La tabella più stretta lascia maggiore spazio al logo ProBake.

## Anagrafiche articoli

La pagina `Anagrafiche articoli` permette di creare nuovi codici e modificare quelli esistenti. I profili si aggiungono dalla pagina `Associazioni etichette`; più righe possono usare lo stesso codice articolo. Il codice viene normalizzato in maiuscolo e, durante la modifica, resta bloccato per non interrompere le associazioni già configurate.

Nella sezione `Profili attivi`, il pulsante `Modifica` carica variante, sito e URL QR nel modulo superiore. Il modello resta bloccato e il salvataggio aggiorna il profilo esistente.

In generazione manuale si sceglie un profilo dall'elenco. In generazione automatica il sistema analizza prima il PDF: i modelli con zero o un solo profilo vengono gestiti automaticamente, mentre per ciascun modello con più profili viene richiesta una sola scelta. Il profilo scelto viene applicato a tutte le etichette di quel modello presenti nel PDF; gli altri modelli non richiedono intervento.

## Installazione

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Avvio locale

```powershell
.\.venv\Scripts\python.exe run.py
```

Aprire poi `http://127.0.0.1:5000`. `run.py` usa automaticamente il database, la cartella upload e le immagini presenti nel progetto; non è necessario modificare i percorsi IIS in `instance/config.toml`.

Per la distribuzione IIS, verificare invece tutti i percorsi in `instance/config.toml`, in particolare `RAEE_PATH` e `PROBAKE_PATH`.

## Verifica

Nel Creatore manuale, scegliere il profilo del modello e usare **Genera PDF per stampa**
per aprire una pagina con le dimensioni dell'etichetta. Stampare al 100%, senza
adattamento alla pagina. **Scarica PNG** mantiene il download dell'immagine.
Il layout `waffle` riconosce lo stampo dalla matricola `WF` + due cifre + progressivo:
01 = liège, 02 = Lunchwaf, 03 = Waffines, 04 = Bruxelles. Occorre associare il
profilo `waffle` all'articolo nella pagina Associazioni etichette.
Per le matricole WF usare il Creatore manuale: il lettore ODP attuale riconosce
matricole numeriche e il flusso automatico ricava l'anno dalle prime due cifre.

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

Il test controlla il fallback, la selezione ProBake, gli errori di configurazione, la dimensione fisica 80 x 50 mm del PDF e il flusso automatico con modelli a profilo unico o multiplo.

## Distribuzione IIS

1. Eseguire una copia di sicurezza di `db/db_elenco.db` e `instance/config.toml`.
2. Copiare i file dell'applicazione nella directory configurata in IIS.
3. Ricreare o aggiornare `.venv` tramite `requirements.txt`.
4. Riciclare l'application pool IIS.

All'avvio le vecchie associazioni vengono copiate nella tabella uno-a-molti `ProfiliEtichetta`; la tabella precedente viene conservata come `AssociazioniEtichetteLegacy`.
