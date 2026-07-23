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


class VarianteEtichettaNonDisponibile(ValueError):
    pass


def normalizza_codice_articolo(codice) -> str:
    return str(codice or "").strip().upper()


def varianti_etichette_disponibili() -> list[str]:
    return sorted(
        nome for nome in GENERATORI_ETICHETTE if nome != TIPO_ETICHETTA_STANDARD
    )


def scegli_generatore_etichetta(codice_articolo: str):
    codice = normalizza_codice_articolo(codice_articolo)
    associazione = db.session.get(associazioni_etichette, codice)

    if associazione is None:
        return GENERATORI_ETICHETTE[TIPO_ETICHETTA_STANDARD]

    generatore = GENERATORI_ETICHETTE.get(associazione.Tipo_etichetta)
    if generatore is None:
        raise VarianteEtichettaNonDisponibile(
            f"La variante '{associazione.Tipo_etichetta}' associata "
            f"all'articolo {codice} non è disponibile."
        )

    return generatore


def genera_etichetta(dati: dict, config: dict, size_mm: list[str], dpi: int):
    generatore = scegli_generatore_etichetta(dati["modello"])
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
        "address": "www.bernardi.it",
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
