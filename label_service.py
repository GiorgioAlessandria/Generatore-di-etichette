from io import BytesIO

from app import db
from models import associazioni_etichette
from pattern_generator_domino import SITO_DOMINO, label_generator_domino
from pattern_generator_lissajour import label_generator
from pattern_generator_probake import label_generator_probake
from pattern_generator_simply_bread import CODICE_SIMPLY_BREAD, label_generator_simply_bread
from pattern_generator_waffle import label_generator_waffle

TIPO_ETICHETTA_STANDARD = "standard"

GENERATORI_ETICHETTE = {
    TIPO_ETICHETTA_STANDARD: label_generator,
    "domino": label_generator_domino,
    "usa": label_generator_probake,
    "waffle":label_generator_waffle,
}

ASSOCIAZIONI_PREDEFINITE = {
    TIPO_ETICHETTA_STANDARD: {
        "sito_internet": "www.bernardi.it",
        "url_qrcode": "https://bernardi.it/?matricola={serial}",
    },
    "domino": {
        "sito_internet": SITO_DOMINO,
        "url_qrcode": f"https://{SITO_DOMINO}/",
    },
    "usa": {
        "sito_internet": "www.missbakerusa.com",
        "url_qrcode": "https://www.missbakerusa.com/?serial_number={serial}",
    },
    "waffle": {
        "sito_internet": "wafflefactory.com",
        "url_qrcode": "https://wafflefactory.com/",
    },
}


class VarianteEtichettaNonDisponibile(ValueError):
    pass


class AssociazioneEtichettaAmbigua(ValueError):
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


def configurazione_etichetta(codice_articolo: str, associazione_id=None):
    codice = normalizza_codice_articolo(codice_articolo)
    if codice == CODICE_SIMPLY_BREAD:
        return label_generator_simply_bread, "", ""
    if associazione_id not in (None, ""):
        try:
            associazione_id = int(associazione_id)
        except (TypeError, ValueError) as errore:
            raise ValueError("Profilo etichetta non valido.") from errore
        associazione = db.session.get(associazioni_etichette, associazione_id)
        if associazione is None or associazione.Codice_articolo != codice:
            raise ValueError(
                f"Il profilo selezionato non appartiene al modello {codice}."
            )
    else:
        associazioni = (
            associazioni_etichette.query.filter_by(Codice_articolo=codice)
            .order_by(associazioni_etichette.id)
            .all()
        )
        if len(associazioni) > 1:
            raise AssociazioneEtichettaAmbigua(
                f"Il modello {codice} ha più profili: seleziona il sito da usare."
            )
        associazione = associazioni[0] if associazioni else None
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


def scegli_generatore_etichetta(codice_articolo: str, associazione_id=None):
    return configurazione_etichetta(codice_articolo, associazione_id)[0]


def genera_etichetta(
    dati: dict,
    config: dict,
    size_mm: list[str],
    dpi: int,
    associazione_id=None,
):
    generatore, sito_internet, url_qrcode = configurazione_etichetta(
        dati["modello"], associazione_id
    )
    if generatore is label_generator_domino:
        return generatore(
            dati,
            sito_internet=sito_internet,
            size_label=size_mm,
            dpi=int(dpi),
            ce_path=config["CE_PATH"],
            moca_path=config["MOCA_PATH"],
            raee_path=config["RAEE_PATH"],
        )
    if generatore is label_generator_simply_bread:
        return generatore(
            descrizione=dati.get("descrizione"),
            matricola=dati["matricola"],
            peso=dati["peso"],
            destinazione=dati.get("destinazione"),
            size_label=size_mm,
            dpi=int(dpi),
            logo_full_path=config["LOGO_FULL_PATH"],
            ce_path=config["CE_PATH"],
            raee_path=config["RAEE_PATH"],
            moca_path=config["MOCA_PATH"],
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
            description=dati.get("descrizione") or dati["modello"],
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
