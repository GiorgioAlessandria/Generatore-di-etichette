from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from label_artwork import carica_immagine
from pattern_generator_lissajour import load_font, mm_to_px, to_binary


LOGO_DOMINO = Path(__file__).resolve().parent / "static" / "logo_domino.jpg"
SITO_DOMINO = "www.dominovi.it"


def _valore_con_unita(valore, unita):
    valore = str(valore or "").strip()
    if valore and not valore.lower().endswith(unita.lower()):
        return f"{valore} {unita}"
    return valore


def label_generator_domino(
    dati, *, sito_internet, size_label, dpi, ce_path, moca_path, raee_path
):
    descrizione_pdf = (dati.get("descrizione_pdf") or "").strip()
    modello = descrizione_pdf or (dati.get("descrizione") or "").strip()
    if not modello:
        raise ValueError(
            f'Compila la Descrizione in Anagrafica per l’articolo Domino {dati["modello"]}.'
        )
    larghezza = mm_to_px(size_label[0], dpi)
    altezza = mm_to_px(size_label[1], dpi)
    scala = min(larghezza / 80, altezza / 50)
    offset_x = (larghezza - 80 * scala) / 2
    offset_y = (altezza - 50 * scala) / 2
    immagine = Image.new("L", (larghezza, altezza), 255)
    disegno = ImageDraw.Draw(immagine)

    def punto(x, y):
        return round(offset_x + x * scala), round(offset_y + y * scala)

    def misura(mm):
        return max(1, round(mm * scala))

    def scrivi(testo, x, y, corpo, spazio):
        for dimensione in range(misura(corpo), 0, -1):
            font = load_font(None, dimensione)
            if disegno.textlength(testo, font=font) <= spazio * scala:
                break
        disegno.text(punto(x, y), testo, fill=0, font=font, anchor="lm")

    def inserisci(percorso, centro_x, centro_y, spazio_x, spazio_y):
        grafica = ImageOps.contain(
            carica_immagine(percorso),
            (misura(spazio_x), misura(spazio_y)),
            Image.Resampling.LANCZOS,
        )
        x, y = punto(centro_x, centro_y)
        immagine.paste(grafica, (x - grafica.width // 2, y - grafica.height // 2))

    inserisci(LOGO_DOMINO, 40, 8, 56, 12.5)

    righe = (
        (f"Model: {modello}",),
        (f'Year: {dati["anno"]}', f'Serial: {dati["matricola"]}'),
        (f'Voltage: {_valore_con_unita(dati["voltaggio"], "V")}',
         f'Current: {_valore_con_unita(dati["corrente"], "A")}'),
        (f'Power: {_valore_con_unita(dati["potenza"], "W")}', f'Phases: {dati["fasi"]}'),
        (f'Frequency: {_valore_con_unita(dati["frequenza"], "Hz")}',
         f'Weight: {_valore_con_unita(dati["peso"], "kg")}'),
    )
    sinistra, centro, destra = 2, 40, 78
    alto, passo = 16, 4.4
    basso = alto + len(righe) * passo
    linea = misura(0.2)
    disegno.rectangle((*punto(sinistra, alto), *punto(destra, basso)), outline=0, width=linea)
    disegno.line((punto(centro, alto + passo), punto(centro, basso)), fill=0, width=linea)
    for riga, celle in enumerate(righe):
        y = alto + riga * passo
        if riga:
            disegno.line((punto(sinistra, y), punto(destra, y)), fill=0, width=linea)
        for testo, x in zip(celle, (sinistra, centro)):
            scrivi(testo, x + 1.4, y + passo / 2, 2.9, 73 if riga == 0 else 35)

    centro_piede = 42.8
    scrivi(f"Domino srl - {sito_internet}", 2, centro_piede, 2.7, 42)
    inserisci(ce_path, 50, centro_piede, 10, 6.5)
    inserisci(moca_path, 61.5, centro_piede, 9, 7.5)
    inserisci(raee_path, 73, centro_piede, 9, 7.8)

    contenuto = to_binary(immagine)
    bordo_superiore = ImageOps.invert(contenuto.convert("L")).getbbox()[1]
    risultato = Image.new("1", contenuto.size, 255)
    risultato.paste(contenuto.crop((0, bordo_superiore, larghezza, altezza)), (0, 0))
    risultato.info["dpi"] = (dpi, dpi)
    return risultato
