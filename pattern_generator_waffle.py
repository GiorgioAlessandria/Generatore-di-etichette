"""Layout Belgaufre / Waffle 80 x 50 mm, compatibile con label_service.

Il marchio originale e' incorporato; ragione sociale e sito sono quelli Waffle.
I parametri degli altri layout (QR, firma, logo Bernardi) sono ignorati.
"""

import re
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont, ImageOps


STAMPI = {
    "01": "liège",
    "02": "Lunchwaf",
    "03": "Waffines",
    "04": "Bruxelles",
}
MATRICOLA_WAFFLE_RE = re.compile(r"WF(?P<stampo>[0-9]{2})[0-9]+")


def stampo_da_matricola(serial):
    """Le due cifre dopo WF identificano lo stampo; il progressivo e' ignorato."""
    match = MATRICOLA_WAFFLE_RE.fullmatch(str(serial).strip().upper())
    if match is None:
        raise ValueError("Matricola Waffle non valida: usa WF + 2 cifre stampo + progressivo numerico (es. WF0123000).")
    codice = match.group("stampo")
    if codice not in STAMPI:
        raise ValueError(f"Codice stampo '{codice}' non riconosciuto: valori ammessi 01, 02, 03, 04.")
    return STAMPI[codice]


def mm_to_px(mm, dpi):
    return round(float(mm) / 25.4 * int(dpi))


def to_binary(image, threshold=200):
    return image.convert("L").point(lambda value: 0 if value < threshold else 255, mode="1")


def load_font(preferred, size):
    for candidate in (preferred, "C:/Windows/Fonts/arial.ttf", "DejaVuSans.ttf"):
        if candidate:
            try:
                return ImageFont.truetype(candidate, size=size)
            except OSError:
                pass
    return ImageFont.load_default(size=size)


def label_generator_waffle(
    serial, model, year, voltage, current, power_w, phases, freq, weight_kg,
    size_label=(80, 50), dpi=250, font_path="Arial",
    ce_path=None, moca_path=None, raee_path=None, **_unused,
) -> Image.Image:
    stampo = stampo_da_matricola(serial)
    if len(size_label) != 2 or any(float(value) <= 0 for value in size_label) or int(dpi) <= 0:
        raise ValueError("Dimensioni etichetta e DPI devono essere positivi.")
    width, height = (mm_to_px(value, dpi) for value in size_label)
    if width < 80 or height < 50:
        raise ValueError("Risoluzione insufficiente per il layout Waffle.")
    image = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(image)
    x = lambda mm: round(mm * width / 80)
    y = lambda mm: round(mm * height / 50)
    stroke = max(1, mm_to_px(0.15, dpi))

    def text(value, box, size_mm, centered=False):
        value = str(value)
        left, top, right, bottom = box
        for size in range(max(1, y(size_mm)), max(1, y(1.5)) - 1, -1):
            font = load_font(font_path, size)
            bbox = draw.textbbox((0, 0), value, font=font)
            if bbox[2] - bbox[0] <= right - left and bbox[3] - bbox[1] <= bottom - top:
                break
        else:
            raise ValueError(f"Il testo '{value}' non entra nel layout Waffle.")
        tx = (left + right - bbox[2] + bbox[0]) / 2 if centered else left
        ty = (top + bottom - bbox[3] + bbox[1]) / 2
        draw.text((round(tx - bbox[0]), round(ty - bbox[1])), value, font=font, fill=0)

    def symbol(path, box):
        left, top, right, bottom = box
        if isinstance(path, bytes) or Path(path).suffix.lower() == ".svg":
            document = (pymupdf.open(stream=path, filetype="svg") if isinstance(path, bytes)
                        else pymupdf.open(path))
            with document:
                page = document[0]
                scale = 4 * max((right - left) / page.rect.width,
                                (bottom - top) / page.rect.height)
                pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=True)
            source = Image.frombytes("RGBA", (pixmap.width, pixmap.height), pixmap.samples)
        else:
            with Image.open(path) as opened:
                source = opened.convert("RGBA")
        white = Image.new("RGBA", source.size, "white")
        white.alpha_composite(source)
        source = white.convert("L")
        # La stampa termica richiede anche il giallo del marchio in nero pieno.
        bounds = ImageOps.invert(to_binary(source, threshold=200).convert("L")).getbbox()
        if bounds is None:
            raise ValueError("Una risorsa grafica del layout Waffle non contiene simboli visibili.")
        source = ImageOps.contain(source.crop(bounds), (right - left, bottom - top),
                                  Image.Resampling.LANCZOS)
        image.paste(to_binary(source, threshold=200),
                    (left + (right - left - source.width) // 2,
                     top + (bottom - top - source.height) // 2))

    static = Path(__file__).resolve().parent / "static"
    ce_path = ce_path or static / "CE_certificazione.png"
    raee_path = raee_path or static / "Raee_certificazione.svg"
    # Nel progetto il file MOCA ha questo nome, anche se vecchie config ne usano un altro.
    if not moca_path or not Path(moca_path).is_file():
        moca_path = static / "Moca_certificazione.png"

    symbol(WAFFLE_LOGO_SVG.encode("utf-8"), (x(3), y(2.5), x(43), y(16)))
    symbol(ce_path, (x(46), y(5), x(57), y(12)))
    symbol(raee_path, (x(60), y(3.5), x(67), y(13)))
    symbol(moca_path, (x(70), y(5), x(77), y(12)))

    left, divider, right = x(3), x(33.5), x(77)
    top, row_height, bottom = y(17.5), y(4.1), y(40.5)
    table_end = top + row_height * 4
    draw.rectangle((left, top, right, bottom), outline=0, width=stroke)
    draw.line((divider, top, divider, table_end), fill=0, width=stroke)
    for index, (title, value) in enumerate((
        ("MODELLO model", model), ("MATRICOLA serial", serial),
        ("stampo - mould", stampo), ("ANNO year", year),
    )):
        row_top = top + row_height * index
        row_bottom = row_top + row_height
        draw.line((left, row_bottom, right, row_bottom), fill=0, width=stroke)
        text(title, (left + x(1), row_top + stroke, divider - x(1), row_bottom), 2.3)
        text(value, (divider + x(1.5), row_top + stroke, right - x(1), row_bottom), 2.6)

    middle = (table_end + bottom) // 2
    text(f"{voltage} V - {current} A - {power_w} W",
         (left + x(1), table_end + stroke, right - x(1), middle), 2.5, centered=True)
    text(f"{phases} - {freq} Hz - {weight_kg} kg",
         (left + x(1), middle, right - x(1), bottom - stroke), 2.5, centered=True)
    text("Belgaufre srl", (left, y(41.5), right, y(45)), 2.6, centered=True)
    text("wafflefactory.com", (left, y(45), right, y(48.5)), 2.3, centered=True)
    return to_binary(image, threshold=200)


# Logo originale fornito dal cliente, conservato come tracciati SVG.
WAFFLE_LOGO_SVG = '<?xml version="1.0" encoding="UTF-8"?>\n<svg id="Calque_1" data-name="Calque 1" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 453.54">\n  <defs>\n    <style>\n      .cls-1 {\n        fill: #ffb736;\n      }\n\n      .cls-2 {\n        fill: #212222;\n      }\n    </style>\n  </defs>\n  <path class="cls-1" d="M208.06,262.11c-1.79,0-4.23-2.13-5.42-4.73l-72.03-157.64c-1.19-2.6.45-4.73,3.64-4.73h30.34c3.19,0,6.76,2.14,7.94,4.75l33.26,74.06c1.17,2.61,3.08,2.61,4.25,0l32.25-72.44c1.16-2.61,2.52-4.75,3.03-4.75s1.86,2.14,3.02,4.75l32.26,72.44c1.16,2.62,3.07,2.62,4.25,0l33.26-74.06c1.17-2.61,4.74-4.75,7.94-4.75h30.35c3.2,0,4.83,2.13,3.64,4.73l-71.77,156.95c-1.19,2.61-3.69,4.73-5.56,4.73s-4.39-2.12-5.61-4.72l-29.7-63.13c-1.22-2.59-3.21-2.59-4.41,0l-29.51,63.81c-1.2,2.6-3.65,4.73-5.44,4.73"/>\n  <path class="cls-1" d="M539.86,127.74c-3.2,0-5.81,2.3-5.81,5.1v22.53c0,2.8,2.61,5.1,5.81,5.1h35.81c3.19,0,5.81,2.3,5.81,5.1v22.53c0,2.81-2.61,5.11-5.81,5.11h-35.81c-3.2,0-5.81,2.29-5.81,5.1v58.06c0,2.81-2.61,5.1-5.81,5.1h-25.65c-3.2,0-5.81-2.29-5.81-5.1V100.11c0-2.81,2.61-5.11,5.81-5.11h81.41c3.2,0,5.81,2.29,5.81,5.11v22.53c0,2.8-2.61,5.1-5.81,5.1h-44.15Z"/>\n  <path class="cls-1" d="M657.26,127.74c-3.19,0-5.81,2.3-5.81,5.1v22.53c0,2.8,2.61,5.1,5.81,5.1h35.82c3.19,0,5.81,2.3,5.81,5.1v22.53c0,2.81-2.61,5.11-5.81,5.11h-35.82c-3.19,0-5.81,2.29-5.81,5.1v58.06c0,2.81-2.61,5.1-5.81,5.1h-25.65c-3.2,0-5.81-2.29-5.81-5.1V100.11c0-2.81,2.61-5.11,5.81-5.11h81.42c3.2,0,5.8,2.29,5.8,5.11v22.53c0,2.8-2.61,5.1-5.8,5.1h-44.16Z"/>\n  <path class="cls-1" d="M764.01,94.54c3.19,0,5.81,2.29,5.81,5.1v124.47c0,2.81,2.61,5.11,5.81,5.11h47.54c3.19,0,5.81,2.29,5.81,5.1v22.53c0,2.8-2.61,5.1-5.81,5.1h-84.81c-3.2,0-5.81-2.3-5.81-5.1V99.64c0-2.81,2.61-5.1,5.81-5.1h25.66Z"/>\n  <path class="cls-1" d="M859.16,261.48c-3.2,0-5.81-2.29-5.81-5.11V100.11c0-2.81,2.61-5.11,5.81-5.11h81.68c3.19,0,5.81,2.29,5.81,5.11v22.53c0,2.8-2.61,5.1-5.81,5.1h-44.42c-3.19,0-5.81,2.3-5.81,5.1v22.53c0,2.8,2.61,5.1,5.81,5.1h37.38c3.19,0,5.81,2.3,5.81,5.1v22.53c0,2.81-2.61,5.11-5.81,5.11h-37.38c-3.19,0-5.81,2.29-5.81,5.1v22.53c0,2.81,2.61,5.11,5.81,5.11h47.54c3.2,0,5.81,2.29,5.81,5.1v25.32c0,2.81-2.61,5.11-5.81,5.11h-84.8Z"/>\n  <path class="cls-1" d="M375.1,134.93c-1.08-2.64-1.05-6.95.08-9.57l11.1-25.86c1.13-2.63,2.93-4.77,4.01-4.77s2.95,2.12,4.17,4.71l74.01,157.56c1.22,2.59-.4,4.72-3.59,4.72h-30.35c-3.2,0-6.73-2.15-7.85-4.78l-3.46-8.08c-1.12-2.63-4.66-4.78-7.85-4.78h-57.83c-3.19,0-4.86-2.14-3.7-4.76l9.35-21.16c1.16-2.61,4.71-4.75,7.91-4.75h30.46c3.19,0,4.92-2.16,3.84-4.8l-30.28-73.68Z"/>\n  <g>\n    <path class="cls-2" d="M216.81,327.04c0-23.28,4.81-31.5,15.49-31.5s14.96,7.79,14.96,25.11h-12.08c.44-11.81-.79-16.71-2.8-16.71-2.19,0-3.5,6.39-3.5,23.1s.88,23.1,3.5,23.1c2.28,0,3.94-4.38,3.5-17.68h-4.11v-6.91h15.84v6.91c0,18.73-5.25,26.08-15.05,26.08-11.64,0-15.75-7-15.75-31.5"/>\n    <path class="cls-2" d="M257.24,296.41h17.41l7.88,61.25h-11.99l-1.05-10.59h-7.7l-1.05,10.59h-11.38l7.88-61.25ZM268.7,338.59l-3.06-31.33-3.06,31.33h6.13Z"/>\n    <path class="cls-2" d="M285.24,341.04v-44.63h11.99v45.94c0,4.81,1.14,7.18,3.33,7.18s3.33-2.36,3.33-7.18v-45.94h11.99v44.63c0,12.08-5.08,17.5-15.31,17.5s-15.31-5.43-15.31-17.5"/>\n    <polygon class="cls-2" points="321.29 296.41 343.34 296.41 343.34 304.46 333.28 304.46 333.28 317.59 342.47 317.59 342.47 325.2 333.28 325.2 333.28 357.67 321.29 357.67 321.29 296.41"/>\n    <path class="cls-2" d="M347.02,296.41h11.46c11.99,0,19.6,5.69,19.6,16.54s-8.49,16.8-15.23,17.68l8.14,1.66,7.44,25.38h-12.43l-7-26.95v26.95h-11.99v-61.25ZM365.92,314.26c0-6.21-2.8-10.15-6.91-10.15v21.44c4.55-1.4,6.91-5.6,6.91-11.29"/>\n    <polygon class="cls-2" points="381.85 296.41 404.25 296.41 404.25 304.64 393.84 304.64 393.84 317.59 402.5 317.59 402.5 325.2 393.84 325.2 393.84 349.44 404.6 349.44 404.6 357.67 381.85 357.67 381.85 296.41"/>\n    <path class="cls-2" d="M406.35,333.95h11.73c-.7,8.05-.44,16.01,3.5,16.01,2.19,0,3.06-2.28,3.06-4.99,0-14.7-17.76-17.06-17.76-34.74,0-8.14,5.08-14.7,14-14.7,11.46,0,15.93,8.05,14.88,21.79h-11.2c.61-7.26-.09-13.21-3.41-13.21-1.75,0-2.8,1.66-2.8,4.11,0,12.34,18.11,16.19,18.11,34.21,0,9.89-5.6,16.1-15.14,16.1s-16.36-6.56-14.96-24.59"/>\n    <path class="cls-2" d="M447.39,333.95h11.73c-.7,8.05-.44,16.01,3.5,16.01,2.19,0,3.06-2.28,3.06-4.99,0-14.7-17.76-17.06-17.76-34.74,0-8.14,5.08-14.7,14-14.7,11.46,0,15.93,8.05,14.88,21.79h-11.2c.61-7.26-.09-13.21-3.41-13.21-1.75,0-2.8,1.66-2.8,4.11,0,12.34,18.11,16.19,18.11,34.21,0,9.89-5.6,16.1-15.14,16.1s-16.36-6.56-14.96-24.59"/>\n    <path class="cls-2" d="M481.52,341.04v-44.63h11.99v45.94c0,4.81,1.14,7.18,3.33,7.18s3.33-2.36,3.33-7.18v-45.94h11.99v44.63c0,12.08-5.08,17.5-15.31,17.5s-15.31-5.43-15.31-17.5"/>\n    <path class="cls-2" d="M516.52,327.04c0-23.28,4.9-31.5,15.4-31.5s15.14,8.4,14.88,25.46h-12.08c.44-11.2-.79-17.06-2.8-17.06-2.19,0-3.33,6.39-3.33,23.1s1.14,23.1,3.33,23.1c2.01,0,3.32-4.9,2.97-21.61h12.08c.26,22.05-4.9,30.01-15.05,30.01-10.76,0-15.4-7.88-15.4-31.5"/>\n    <path class="cls-2" d="M551.44,296.41h11.46c11.99,0,19.6,5.69,19.6,16.54s-8.49,16.8-15.23,17.68l8.14,1.66,7.44,25.38h-12.43l-7-26.95v26.95h-11.99v-61.25ZM570.34,314.26c0-6.21-2.8-10.15-6.91-10.15v21.44c4.55-1.4,6.91-5.6,6.91-11.29"/>\n    <path class="cls-2" d="M586.27,296.41h22.4v8.23h-10.41v12.95h8.66v7.61h-8.66v24.24h10.76v8.23h-22.75v-61.25ZM588.11,286.79h18.73v7h-18.73v-7Z"/>\n    <polygon class="cls-2" points="612.87 296.41 635.27 296.41 635.27 304.64 624.86 304.64 624.86 317.59 633.52 317.59 633.52 325.2 624.86 325.2 624.86 349.44 635.62 349.44 635.62 357.67 612.87 357.67 612.87 296.41"/>\n    <path class="cls-2" d="M637.37,333.95h11.73c-.7,8.05-.44,16.01,3.5,16.01,2.19,0,3.06-2.28,3.06-4.99,0-14.7-17.76-17.06-17.76-34.74,0-8.14,5.08-14.7,14-14.7,11.46,0,15.93,8.05,14.88,21.79h-11.2c.61-7.26-.09-13.21-3.41-13.21-1.75,0-2.8,1.66-2.8,4.11,0,12.34,18.11,16.19,18.11,34.21,0,9.89-5.6,16.1-15.14,16.1s-16.36-6.56-14.96-24.59"/>\n    <path class="cls-2" d="M678.07,343.49c0-7.18,4.2-12.51,8.93-17.24-2.89-6.21-4.73-11.81-4.73-16.8,0-8.31,5.16-13.74,13.56-13.74,7.88,0,12.43,4.73,12.43,12.86,0,7.61-4.38,12.86-8.75,17.76,1.58,3.15,3.5,6.56,5.51,10.15.79-3.32,1.22-7.18,1.22-11.38h7.7c0,6.83-1.31,13.91-3.85,19.86,2.45,4.2,4.99,8.49,7.35,12.69h-12.6c-.61-1.05-1.14-2.01-1.75-2.97-2.89,2.28-6.39,3.68-10.59,3.68-8.23,0-14.44-5.51-14.44-14.88M695.22,349.44c1.31,0,2.63-.53,3.85-1.49-2.45-4.2-4.9-8.23-7.18-12.16-1.14,2.1-1.84,4.38-1.84,6.91,0,4.64,2.45,6.74,5.16,6.74M695.48,317.76c2.36-2.8,4.03-5.6,4.03-8.75,0-2.8-1.14-4.81-2.98-4.81s-3.06,2.01-3.06,5.08c0,2.28.7,5.16,2.01,8.49"/>\n    <path class="cls-2" d="M726.55,333.95h11.73c-.7,8.05-.44,16.01,3.5,16.01,2.19,0,3.06-2.28,3.06-4.99,0-14.7-17.76-17.06-17.76-34.74,0-8.14,5.08-14.7,14-14.7,11.46,0,15.93,8.05,14.88,21.79h-11.2c.61-7.26-.09-13.21-3.41-13.21-1.75,0-2.8,1.66-2.8,4.11,0,12.34,18.11,16.19,18.11,34.21,0,9.89-5.6,16.1-15.14,16.1s-16.36-6.56-14.96-24.59"/>\n    <path class="cls-2" d="M766.45,296.41h17.41l7.88,61.25h-11.99l-1.05-10.59h-7.7l-1.05,10.59h-11.38l7.88-61.25ZM777.91,338.59l-3.06-31.33-3.06,31.33h6.13Z"/>\n    <polygon class="cls-2" points="795.07 296.41 807.05 296.41 807.05 349.44 817.2 349.44 817.2 357.67 795.07 357.67 795.07 296.41"/>\n    <path class="cls-2" d="M820.35,296.41h22.4v8.23h-10.41v12.95h8.66v7.61h-8.66v24.24h10.76v8.23h-22.75v-61.25ZM822.19,286.79h18.73v7h-18.73v-7Z"/>\n    <polygon class="cls-2" points="846.96 296.41 869.36 296.41 869.36 304.64 858.94 304.64 858.94 317.59 867.61 317.59 867.61 325.2 858.94 325.2 858.94 349.44 869.71 349.44 869.71 357.67 846.96 357.67 846.96 296.41"/>\n    <path class="cls-2" d="M871.46,333.95h11.73c-.7,8.05-.44,16.01,3.5,16.01,2.19,0,3.06-2.28,3.06-4.99,0-14.7-17.76-17.06-17.76-34.74,0-8.14,5.08-14.7,14-14.7,11.46,0,15.93,8.05,14.88,21.79h-11.2c.61-7.26-.09-13.21-3.41-13.21-1.75,0-2.8,1.66-2.8,4.11,0,12.34,18.11,16.19,18.11,34.21,0,9.89-5.6,16.1-15.14,16.1s-16.36-6.56-14.96-24.59"/>\n  </g>\n</svg>'
