from io import BytesIO

from app import db
from models import associazioni_etichette
from pattern_generator_lissajour import label_generator
from pattern_generator_probake import label_generator_probake


TIPO_ETICHETTA_STANDARD = "standard"

GENERATORI_ETICHETTE = {
    TIPO_ETICHETTA_STANDARD: label_generator,
    "usa": label_generator_probake,
}

ASSOCIAZIONI_PREDEFINITE = {
    TIPO_ETICHETTA_STANDARD: {
        "sito_internet": "www.bernardi.it",
        "url_qrcode": "https://bernardi.it/?matricola={serial}",
    },
    "usa": {
        "sito_internet": "www.missbakerusa.com",
        "url_qrcode": "https://www.missbakerusa.com/?serial_number={serial}",
    },
}


class VarianteEtichettaNonDisponibile(ValueError):
    pass


def normalizza_codice_articolo(codice) -> str:
    return str(codice or "").strip().upper()


def varianti_etichette_disponibili() -> list[str]:
    return sorted(
        nome for nome in GENERATORI_ETICHETTE if nome != TIPO_ETICHETTA_STANDARD
    )


def associazione_predefinita(tipo_etichetta: str) -> dict[str, str]:
    return ASSOCIAZIONI_PREDEFINITE.get(
        tipo_etichetta, ASSOCIAZIONI_PREDEFINITE[TIPO_ETICHETTA_STANDARD]
    ).copy()


def configurazione_etichetta(codice_articolo: str):
    codice = normalizza_codice_articolo(codice_articolo)
    associazione = db.session.get(associazioni_etichette, codice)
    tipo = (
        associazione.Tipo_etichetta
        if associazione is not None
        else TIPO_ETICHETTA_STANDARD
    )

    generatore = GENERATORI_ETICHETTE.get(tipo)
    if generatore is None:
        raise VarianteEtichettaNonDisponibile(
            f"La variante '{tipo}' associata "
            f"all'articolo {codice} non è disponibile."
        )

    predefinita = associazione_predefinita(tipo)
    sito_internet = (
        associazione.Sito_internet
        if associazione is not None and associazione.Sito_internet
        else predefinita["sito_internet"]
    )
    url_qrcode = (
        associazione.Url_qrcode
        if associazione is not None and associazione.Url_qrcode
        else predefinita["url_qrcode"]
    )
    return generatore, sito_internet, url_qrcode


def scegli_generatore_etichetta(codice_articolo: str):
    return configurazione_etichetta(codice_articolo)[0]


def genera_etichetta(dati: dict, config: dict, size_mm: list[str], dpi: int):
    generatore, sito_internet, url_qrcode = configurazione_etichetta(
        dati["modello"]
    )
    argomenti = {
        "serial": dati["matricola"],
        "model": dati["modello"],
        "year": dati["anno"],
        "voltage": dati["voltaggio"],
        "current": dati["corrente"],
        "power_w": dati["potenza"],
        "phases": dati["fasi"],
        "freq": dati["frequenza"],
        "manufacturer": "Bernardi srl",
        "address": sito_internet,
        "qr_url": url_qrcode,
        "priv_path": config["PRIV_KEY_PATH"],
        "size_label": size_mm,
        "dpi": int(dpi),
        "font_path": "Arial",
        "mode": "left",
        "logo_path": config["LOGO_PATH"],
        "ce_path": config["CE_PATH"],
        "moca_path": config["MOCA_PATH"],
        "logo_full_path": config["LOGO_FULL_PATH"],
        "raee_path": config["RAEE_PATH"],
    }

    if generatore is label_generator_probake:
        return generatore(
            weight_lb=dati["peso"],
            probake_path=config["PROBAKE_PATH"],
            **argomenti,
        )

    return generatore(weight_kg=dati["peso"], **argomenti)


def etichette_in_pdf(etichette: list, dpi: int) -> BytesIO:
    if not etichette:
        raise ValueError("Nessuna etichetta da esportare.")

    pdf = BytesIO()
    etichette[0].save(
        pdf,
        format="PDF",
        save_all=True,
        append_images=etichette[1:],
        resolution=float(dpi),
    )
    pdf.seek(0)
    return pdf
