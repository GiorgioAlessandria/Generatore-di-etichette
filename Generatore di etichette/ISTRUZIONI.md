# Selezione automatica delle varianti di etichetta

Questa patch va sovrapposta alla nuova versione di `Gen_etichette` mantenendo
la stessa struttura delle cartelle. Prima dell'installazione fare una copia di
sicurezza dell'applicazione e del database SQLite.

La nuova tabella `AssociazioniEtichette` viene creata automaticamente al primo
avvio. Non sono inclusi database, configurazioni, chiavi, log o ambiente
virtuale di production.

## Registrare un nuovo layout

In `routes.py` importare la funzione Python del nuovo layout e aggiungerla a
`GENERATORI_ETICHETTE`:

```python
from nuovo_layout import label_generator_speciale

GENERATORI_ETICHETTE = {
    "standard": label_generator,
    "speciale": label_generator_speciale,
}
```

La funzione deve accettare gli stessi argomenti di `label_generator` e deve
restituire un oggetto `PIL.Image.Image`. La voce `standard` non va rimossa o
rinominata.

Dopo il riavvio, la variante compare nella pagina **Parametri → Gestisci
associazioni**. Da lì l'operatore può associare un articolo, cambiare variante
o rimuovere l'associazione. Gli articoli senza associazione usano sempre il
layout standard.

Se un'associazione fa riferimento a una variante non più registrata, la
generazione viene bloccata con un messaggio esplicito.

## Controllo

Con l'ambiente virtuale attivo:

```powershell
python -m unittest -v test_label_selection.py
```
