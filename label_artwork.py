from pathlib import Path

import pymupdf
from PIL import Image


def carica_immagine(percorso):
    percorso = Path(percorso)
    if percorso.suffix.lower() == ".svg":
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
        raise ValueError(f"Il file grafico {percorso.name} è vuoto.")
    return immagine.crop(contorno)
