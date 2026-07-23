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

Un articolo associato a `usa` usa il layout ProBake. Un articolo senza associazione usa sempre `standard`. La stessa regola vale per generazione automatica e manuale.

## Anagrafiche articoli

La pagina `Anagrafiche articoli` permette di creare nuovi codici e modificare quelli esistenti. Il nome dell'anagrafica si modifica nel campo `Nome / descrizione`. Dalla stessa pagina si sceglie anche il layout: `Standard` usa il fallback principale, mentre `USA / ProBake` crea l'associazione dedicata. Il codice viene normalizzato in maiuscolo e, durante la modifica, resta bloccato per non interrompere le associazioni già configurate.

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

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

Il test controlla il fallback, la selezione ProBake, gli errori di configurazione e la dimensione fisica 80 x 50 mm del PDF.

## Distribuzione IIS

1. Eseguire una copia di sicurezza di `db/db_elenco.db` e `instance/config.toml`.
2. Copiare i file dell'applicazione nella directory configurata in IIS.
3. Ricreare o aggiornare `.venv` tramite `requirements.txt`.
4. Riciclare l'application pool IIS.

La tabella `AssociazioniEtichette` viene creata automaticamente all'avvio senza cancellare le tabelle esistenti.
