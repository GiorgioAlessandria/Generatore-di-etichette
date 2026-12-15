from datetime import datetime
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageOps

from pattern_generator_lissajour import load_font, mm_to_px, to_binary


CODICE_SIMPLY_BREAD = "SB2411599D"
DESTINAZIONI_SIMPLY_BREAD = {
    "NA": "North America",
    "EU": "Europe",
    "UK": "United Kingdom",
    "AU": "Australia",
}
PN_SIMPLY_BREAD = "SBE-004-001-01"
LOGO_SIMPLY_BREAD = Path(__file__).resolve().parent / "static" / "logo_simply_bread.png"


def sku_simply_bread(destinazione):
    if destinazione not in DESTINAZIONI_SIMPLY_BREAD:
        raise ValueError("Seleziona una destinazione di spedizione per Simply Bread.")
    return f"SB-P-D1-000-24-{destinazione}"


def _carica_immagine(percorso):
    if Path(percorso).suffix.lower() == ".svg":
        with pymupdf.open(percorso) as documento:
            pagina = documento[0]
            scala = 600 / pagina.rect.height
            pixels = pagina.get_pixmap(matrix=pymupdf.Matrix(scala, scala), alpha=True)
            sorgente = Image.frombytes(
                "RGBA", (pixels.width, pixels.height), pixels.samples
            )
    else:
        with Image.open(percorso) as file:
            sorgente = file.convert("RGBA")
    immagine = Image.new("L", sorgente.size, 255)
    immagine.paste(sorgente.convert("L"), mask=sorgente.getchannel("A"))
    contorno = immagine.point(lambda pixel: 255 if pixel < 225 else 0).getbbox()
    if contorno is None:
        raise ValueError(f"Il file grafico {Path(percorso).name} è vuoto.")
    return immagine.crop(contorno)


def label_generator_simply_bread(
    *,
    descrizione,
    matricola,
    peso,
    destinazione,
    size_label,
    dpi,
    logo_full_path,
    ce_path,
    raee_path,
    moca_path,
):
    sku = sku_simply_bread(destinazione)
    descrizione = str(descrizione or "").strip()
    matricola = str(matricola or "").strip()
    peso = str(peso or "").strip()
    if not all((descrizione, matricola, peso)):
        raise ValueError("Per Simply Bread servono descrizione, matricola e peso.")
    assembled = datetime.now().strftime("%m/%y")
    larghezza = mm_to_px(size_label[0], dpi)
    altezza = mm_to_px(size_label[1], dpi)
    scala = min(larghezza / 80, altezza / 50)
    offset_x = (larghezza - 80 * scala) / 2
    offset_y = (altezza - 50 * scala) / 2
    immagine = Image.new("L", (larghezza, altezza), 255)
    disegno = ImageDraw.Draw(immagine)

    def punto(x, y):
        return round(offset_x + x * scala), round(offset_y + y * scala)

    def spessore(mm):
        return max(1, round(mm * scala))

    def scrivi(contenuto, x, y, dimensione, spazio, anchor="lt", grassetto=False):
        stile = "C:/Windows/Fonts/arialbd.ttf" if grassetto else None
        for misura in range(spessore(dimensione), 0, -1):
            font = load_font(stile, misura)
            if disegno.textlength(contenuto, font=font) <= spazio * scala:
                break
        disegno.text(punto(x, y), contenuto, fill=0, font=font, anchor=anchor)

    def inserisci(percorso, x, y, spazio_x, spazio_y):
        asset = _carica_immagine(percorso)
        asset = ImageOps.contain(
            asset, (spessore(spazio_x), spessore(spazio_y)), Image.Resampling.LANCZOS
        )
        immagine.paste(asset, punto(x, y))

    inserisci(LOGO_SIMPLY_BREAD, 5, 6, 29, 17)
    scrivi("Made in Italy by", 5, 32, 2.8, 28)
    inserisci(logo_full_path, 5, 35.4, 28, 8.5)
    scrivi("Bernardi Srl · Cuneo", 5, 44.2, 3.1, 29)

    for riga, testo in enumerate((
        "Simply Bread Co.", f"Model: {descrizione}", f"SKU: {sku}",
        f"P/N: {PN_SIMPLY_BREAD}", f"S/N: D-{matricola}",
    )):
        scrivi(testo, 35, 4.8 + riga * 3.15, 3.4 if riga == 0 else 2.8, 40, grassetto=riga == 0)

    peso_con_unita = peso if peso.lower().endswith("kg") else f"{peso} kg"
    tabella = (
        ("Power", "1700 W", ""),
        ("Voltage", "115 V", "230 V"),
        ("Current", "15 A", "7,5 A"),
        ("Frequency", "50/60 Hz", ""),
        ("Weight", peso_con_unita, ""),
    )
    sinistra, separatore, centro, destra = 35, 50, 62.5, 75
    alto, passo = 20, 3.1
    basso = alto + len(tabella) * passo
    linea = spessore(0.17)
    disegno.rectangle((*punto(sinistra, alto), *punto(destra, basso)), outline=0, width=linea)
    disegno.line((punto(separatore, alto), punto(separatore, basso)), fill=0, width=linea)
    for riga, (campo, valore, secondo_valore) in enumerate(tabella):
        y = alto + riga * passo
        if riga:
            disegno.line((punto(sinistra, y), punto(destra, y)), fill=0, width=linea)
        scrivi(campo, sinistra + 0.8, y + 0.6, 2.4, 13)
        if secondo_valore:
            disegno.line((punto(centro, y), punto(centro, y + passo)), fill=0, width=linea)
            scrivi(valore, (separatore + centro) / 2, y + 0.6, 2.4, 11, anchor="mt")
            scrivi(secondo_valore, (centro + destra) / 2, y + 0.6, 2.4, 11, anchor="mt")
        else:
            scrivi(valore, centro, y + 0.6, 2.4, 23, anchor="mt")

    scrivi("support@simply-bread.co", 35, 36.9, 2.55, 40, grassetto=True)
    inserisci(ce_path, 35, 41, 8, 5.5)
    inserisci(raee_path, 45, 40, 7, 7)
    inserisci(moca_path, 54, 40.5, 7, 6.5)
    scrivi("Assembled", 68, 40.8, 2.5, 13, anchor="mt", grassetto=True)
    scrivi(assembled, 68, 44, 3.25, 13, anchor="mt")

    margine = mm_to_px(1, dpi)
    margine_inferiore = mm_to_px(3, dpi)
    area_stampa = larghezza - 2 * margine, altezza - margine_inferiore
    contenuto = immagine.crop(ImageOps.invert(immagine).getbbox())
    contenuto = ImageOps.contain(contenuto, area_stampa, Image.Resampling.LANCZOS)
    etichetta = Image.new("L", immagine.size, 255)
    etichetta.paste(
        contenuto,
        ((larghezza - contenuto.width) // 2, 0),
    )
    risultato = to_binary(etichetta)
    risultato.info["dpi"] = (dpi, dpi)
    return risultato
