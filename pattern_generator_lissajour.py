#!/usr/bin/env python3

# -*- coding: utf-8 -*-
import matplotlib
import pymupdf
import qrcode.constants
import qrcode
from PIL import Image, ImageDraw, ImageFont, ImageOps
import io
from pathlib import Path
import math
from typing import Optional, Tuple
import numpy as np
import hashlib
import base64
import os
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
import matplotlib.pyplot as plt

matplotlib.use("Agg")


def mm_to_px(mm: float, dpi: int) -> int:
    return int(round(float(mm) / 25.4 * int(dpi)))


def to_binary(image: Image.Image, threshold: int = 200) -> Image.Image:
    """Convert an image to pure 1-bit black/white without dithering.

    Pixels below ``threshold`` become black; all others become white.
    Using ``point(..., mode="1")`` avoids Floyd-Steinberg dithering.
    """
    gray = image.convert("L")
    return gray.point(lambda px: 0 if px < threshold else 255, mode="1")


# -------------------------- font --------------------------
def load_font(preferred: Optional[str], size: int) -> ImageFont.FreeTypeFont:
    if preferred and os.path.isfile(preferred):
        try:
            return ImageFont.truetype(preferred, size=size)
        except Exception:
            pass
    for f in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/Library/Fonts/Arial.ttf",
        "C:\\Windows\\Fonts\\arial.ttf",
    ]:
        try:
            if os.path.isfile(f):
                return ImageFont.truetype(f, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


# -------------------------- firma ed25519 --------------------------
def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def load_ed25519_priv(path: str) -> Ed25519PrivateKey:
    with open(path, "rb") as f:
        data = f.read()
    return serialization.load_pem_private_key(data, password=None)


def sign_serial(serial: str, priv_path: str) -> bytes:
    priv = load_ed25519_priv(priv_path)
    serial = str(serial)

    return priv.sign(serial.encode("utf-8"))  # 64 bytes


# -------------------------- QR --------------------------


def make_qr(data: str, size_px: int, logo_path) -> Image.Image:
    # Generate QR code
    qr = qrcode.QRCode(
        version=4,
        error_correction=qrcode.constants.ERROR_CORRECT_H,  # High error correction
        box_size=5,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)

    # Create the QR code image
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("L")

    # Open the logo image
    logo = Image.open(logo_path).convert("RGBA")

    # Resize the logo
    qr_width, qr_height = qr_img.size
    logo_size = int(qr_width * 0.30)  # Adjust size as needed
    logo = logo.resize((logo_size, logo_size), Image.Resampling.LANCZOS)

    # Calculate position for the logo
    logo_position = ((qr_width - logo_size) // 2, (qr_height - logo_size) // 2)

    qr_array = np.array(qr_img)
    qr_array[
        logo_position[0] : logo_position[0] + logo_size,
        logo_position[1] : logo_position[1] + logo_size,
    ] = 255
    qr_img = Image.fromarray(qr_array)

    # Paste the logo onto the QR code, then force pure black/white.
    # The alpha mask can introduce gray edge pixels, so binarize afterward.
    qr_img = qr_img.convert("RGBA")
    qr_img.paste(logo, logo_position, mask=logo)
    qr_img = to_binary(qr_img, threshold=200)

    return qr_img


def build_qr_payload(url_template: str, serial) -> str:
    return str(url_template).replace("{serial}", str(serial))


# -------------------------- pattern --------------------------


def hash_to_params(s):
    h = hashlib.sha256(s.encode("utf-8")).hexdigest()
    chunks = [int(h[i : i + 8], 16) for i in range(0, len(h), 8)]
    R = 100 + (chunks[0] % 200)
    r = 10 + (chunks[1] % 90)
    d = 5 + (chunks[2] % 95)
    layers = 3 + (chunks[3] % 5)
    scale = 1.0 + ((chunks[4] % 50) / 100.0)
    twists = 1 + (chunks[5] % 7)
    density = 4000 + (chunks[6] % 4000)
    stroke = 0.3 + ((chunks[7] % 70) / 100.0)
    return dict(
        R=R,
        r=r,
        d=d,
        layers=layers,
        scale=scale,
        twists=twists,
        density=density,
        stroke=stroke,
    )


def pattern_grid(hash_hex: str, grid: int, scale: int) -> Image.Image:
    bits_needed = grid * grid
    bits = bin(int(hash_hex, 16))[2:]
    if len(bits) < bits_needed:
        reps = (bits_needed + len(bits) - 1) // len(bits)
        bits = (bits * reps)[:bits_needed]
    else:
        bits = bits[:bits_needed]
    arr = np.array([255 if b == "1" else 0 for b in bits], dtype=np.uint8).reshape(
        (grid, grid)
    )
    img_small = Image.fromarray(arr, mode="L")
    return img_small.resize((grid * scale, grid * scale), resample=Image.NEAREST)


def gcd(a, b):
    while b:
        a, b = b, a % b
    return a


def hash_to_lissajous_params(seed: str):
    h = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    chunks = [int(h[i : i + 4], 16) for i in range(0, len(h), 4)]
    a = 2 + int(chunks[0] % 3)  # 2..9
    b = 3 + int(chunks[1] % 5)  # 3..9
    if gcd(a, b) != 1:  # forzo coprimi per chiusura pulita
        b = (b % 9) + 1
        if b < 2:
            b = 2
        if gcd(a, b) != 1:
            for k in range(2, 10):
                if gcd(a, k) == 1:
                    b = k
                    break
    delta = (chunks[2] % 360) * math.pi / (int(chunks[1] - chunks[0]))
    rails = 1 + (chunks[3] % 2)  # 2..3 tracce
    lw = 1  # 2..3 px
    # lw = 1 + (chunks[4] % 2)        # 2..3 px
    margin_px = 1 + (chunks[5] % 6)  # 8..13 px
    scale_frac = 0.85 - (chunks[6] % 10) / 100.0  # 0.75..0.85
    return dict(
        a=a,
        b=b,
        delta=delta,
        rails=rails,
        lw=lw,
        margin=margin_px,
        scale_frac=scale_frac,
    )


def lissajous_points(a, b, delta, npts=4000):
    pts = []
    for i in range(npts + 1):
        t = 2 * math.pi * i / npts
        pts.append((math.sin(a * t + delta), math.sin(b * t)))
    return pts


def render_band_lissajous(seed: str, dim_mm, dpi: int, font_path="Arial"):
    width_mm = dim_mm[1]
    height_mm = dim_mm[0]
    p = hash_to_lissajous_params(seed)
    # dimensioni figura
    width_in = float(width_mm) / float(25.4)
    height_in = float(height_mm) / float(25.4)
    W = int(round(width_in * dpi))
    H = int(round(height_in * dpi))

    # band geometry
    mx = 2
    my = 2
    uw = W - 2 * mx
    uh = H - 2 * my
    band_h = int(uh * 0.8) + 20

    # posizione delle bande centrali
    top = my + (uh - band_h) // 2
    cy = top + band_h // 2

    # lissajous (npts alto ma non eccessivo per termica)
    npts = 25000
    t = np.linspace(0, 2 * np.pi, npts + 1)
    xx = np.sin(p["a"] * t + p["delta"])
    yy = np.sin(p["b"] * t)
    sx = p["scale_frac"] * (uw / 2.0)
    sy = p["scale_frac"] * (band_h / 2.0)

    # tracce parallele
    paths = []
    for r in range(p["rails"]):
        dx = (r - (p["rails"] - 1) / 1.0) * (p["lw"] * 1.2)
        x = mx + uw / 2.0 + sx * xx + dx
        y = cy + sy * yy
        y = np.clip(y, top + 2, top + band_h - 2)
        paths.append((x, y))

    # disegno con Matplotlib (nero su bianco, niente assi)
    fig = plt.figure(figsize=(width_in, height_in), dpi=dpi)

    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)  # sistema in pixel
    ax.axis("off")

    # rettangolo della banda
    ax.plot(
        [mx, mx + uw, mx + uw, mx, mx],
        [top, top, top + band_h, top + band_h, top],
        linewidth=1,
    )

    # lissajous rails
    for x, y in paths:
        ax.plot(x, y, linewidth=p["lw"], color="black")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    buf.seek(0)
    image = Image.open(buf)
    image = image.rotate(90)
    draw = ImageDraw.Draw(image)
    draw.text(
        (57, 215),
        "Lissajous code",
        fill=(0, 0, 0),
        font=load_font(font_path, size=max(20, int(20 * 0.065))),
    )
    return to_binary(image, threshold=200)


# -------------------------- layout --------------------------


def compose_label(
    serial: str,
    model: str,
    year: int,
    voltage: int,
    current: float,
    power_w: int,
    phases: str,
    freq: str,
    weight_kg: int,
    manufacturer: str,
    address: str,
    qr_url: str,
    priv_path: str,
    size_mm: list[float],
    dpi: int,
    font_path: str,
    pattern_side: str,
    mode: str,
    logo_path: str,
    ce_path: str,
    moca_path: str,
    logo_full_path: str,
    raee_path: str,
) -> Image.Image:

    # firma
    sig = sign_serial(serial, priv_path)  # 64 bytes
    sig8 = hashlib.sha256(sig).hexdigest()[:8]  # short stamp

    seed_hex = hashlib.sha256(sig).hexdigest()  # seed pattern
    w_px = mm_to_px(size_mm[0], dpi)
    h_px = mm_to_px(size_mm[1], dpi)
    img = Image.new("L", (w_px, h_px), 255)
    d = ImageDraw.Draw(img)

    # margini dell'etichetta
    m = mm_to_px(1, dpi)
    # area pattern (striscia verticale ~ 18 mm)
    pattern_w_mm = 20.0
    pattern_w = mm_to_px(pattern_w_mm, dpi)
    content_x0 = m + (pattern_w if pattern_side == "left" else 0)
    content_x1 = w_px - m - (pattern_w if pattern_side == "right" else 0)

    # dimensioni pattern x e y
    pat_size = (20, 20)
    # pat_size = (pattern_w-8,  int(h_px/2)+30)
    if mode == "Con_pattern":
        g = pattern_grid(seed_hex, grid=32, scale=max(6, pat_size[0] // 32))
        g = g.resize(pat_size, Image.NEAREST)
        gu = render_band_lissajous(seed_hex, pat_size, int(dpi))
        pat = Image.blend(gu.convert("L"), g.convert("L"), alpha=0.52)
        pat = to_binary(pat, threshold=200)
    else:
        pat = render_band_lissajous(seed_hex, pat_size, int(dpi))
    payload = build_qr_payload(qr_url, serial)
    qr_side = mm_to_px(90, int(dpi))  # ~24mm
    qr_img = make_qr(payload, qr_side, logo_path)
    qr_size = 215
    qr_img = qr_img.resize((qr_size, qr_size), Image.Resampling.NEAREST)
    pattern_center_x = m + pattern_w // 2
    img.paste(pat, (pattern_center_x - pat.width // 2, pat_size[1] - 15))
    img.paste(qr_img, (pattern_center_x - qr_size // 2, h_px - m - qr_size))

    # QR payload  (autosufficiente)

    # font
    font_big = load_font(font_path, size=max(22, int(h_px * 0.06)))
    font_med = load_font(font_path, size=max(20, int(h_px * 0.065)))
    font_small = load_font(font_path, size=max(18, int(h_px * 0.058)))
    font_tiny = load_font(font_path, size=max(16, int(h_px * 0.052)))

    # titoli colonna (riga/colonna stile tabella semplice)
    x = content_x0
    y = max(2, m - mm_to_px(0.8, dpi))

    line_gap = int(font_small.size * 0.4)
    cell_h = font_med.size + line_gap + 6

    def black_func(x):
        return 0 if x < 254 else 255

    def row(label_it_en: str, value: str):
        nonlocal y
        # etichetta a sinistra, valore a destra
        d.rectangle([x, y, content_x1, y + cell_h], outline=1, width=2)
        pad = 6
        d.text((x + pad, y + 10), label_it_en, font=font_small, fill=0)
        # valore allineato a destra
        tw, th = d.textbbox((0, 0), value, font=font_med)[2:]
        d.text((content_x1 - pad - tw, y + 6), value, font=font_med, fill=0)
        y += cell_h

    def split_row(
        left_label: str,
        left_value: str,
        right_label: str,
        right_value: str,
    ):
        nonlocal y
        middle = (x + content_x1) // 2
        d.rectangle([x, y, content_x1, y + cell_h], outline=1, width=2)
        d.line((middle, y, middle, y + cell_h), fill=0, width=2)
        for cell_x0, cell_x1, label, value in (
            (x, middle, left_label, left_value),
            (middle, content_x1, right_label, right_value),
        ):
            d.text((cell_x0 + 4, y + 10), label, font=font_small, fill=0)
            value_width = d.textbbox((0, 0), value, font=font_med)[2]
            d.text(
                (cell_x1 - 4 - value_width, y + 6),
                value,
                font=font_med,
                fill=0,
            )
        y += cell_h

    d.rectangle([x, y, content_x1, y + cell_h], outline=0, width=1)

    d.text((x + 5, y + 9), "MATRICOLA serial", font=font_small, fill=0)
    serial_width = d.textbbox((0, 0), serial, font=font_big)[2]
    d.text((content_x1 - 6 - serial_width, y + 6), serial, font=font_big, fill=0)
    y += cell_h

    row("MODELLO model", model)
    row("ANNO year", str(year))
    split_row("Voltage", f"{voltage}V", "Current", f"{current}A")
    split_row("Power", f"{power_w}W", "Phases", str(phases))
    split_row("Frequency", f"{freq}Hz", "Weight", f"{weight_kg}Kg")

    ce_height = math.ceil(5 * dpi / 25.4)
    moca_height = math.ceil(5.5 * dpi / 25.4)
    raee_height = math.ceil(7.2 * dpi / 25.4)
    certification_gap = max(1, math.ceil(0.3 * dpi / 25.4))
    y_pos = int(y) + 2

    ce_source = Image.open(ce_path).convert("RGBA")
    ce_image = Image.new("L", ce_source.size, 255)
    ce_image.paste(ce_source.convert("L"), mask=ce_source.getchannel("A"))
    ce_width = round(ce_image.width * ce_height / ce_image.height)
    ce_image = ce_image.resize((ce_width, ce_height), Image.Resampling.LANCZOS)
    ce_image = to_binary(ce_image, threshold=200)
    img.paste(ce_image, (content_x1 - ce_width, y_pos))
    y_pos += ce_height + certification_gap

    moca_source = Image.open(moca_path).convert("RGBA")
    moca_image = Image.new("L", moca_source.size, 255)
    moca_image.paste(moca_source.convert("L"), mask=moca_source.getchannel("A"))
    moca_width = round(moca_image.width * moca_height / moca_image.height)
    moca_image = moca_image.resize((moca_width, moca_height), Image.Resampling.LANCZOS)
    moca_image = to_binary(moca_image, threshold=200)
    img.paste(moca_image, (content_x1 - moca_width, y_pos))
    y_pos += moca_height + certification_gap

    with pymupdf.open(raee_path) as raee_document:
        raee_page = raee_document[0]
        raee_scale = (raee_height * 4) / raee_page.rect.height
        raee_pixmap = raee_page.get_pixmap(
            matrix=pymupdf.Matrix(raee_scale, raee_scale), alpha=True
        )
    raee_source = Image.frombytes(
        "RGBA", (raee_pixmap.width, raee_pixmap.height), raee_pixmap.samples
    )
    raee_image = Image.new("L", raee_source.size, 255)
    raee_image.paste(raee_source.convert("L"), mask=raee_source.getchannel("A"))
    raee_ink = raee_image.point(lambda value: 255 if value < 250 else 0)
    raee_bbox = raee_ink.getbbox()
    if raee_bbox is None:
        raise ValueError("Il file RAEE SVG non contiene un simbolo visibile")
    raee_image = raee_image.crop(raee_bbox)
    bar_start = raee_image.height - 1
    while (
        bar_start > 0
        and raee_ink.crop(
            (
                raee_bbox[0],
                raee_bbox[1] + bar_start - 1,
                raee_bbox[2],
                raee_bbox[1] + bar_start,
            )
        ).getbbox()
    ):
        bar_start -= 1
    bar_height = round(
        (raee_image.height - bar_start) * raee_height / raee_image.height
    )
    if bar_height < math.ceil(dpi / 25.4):
        raise ValueError("La barra RAEE deve essere alta almeno 1 mm")
    raee_width = round(raee_image.width * raee_height / raee_image.height)
    raee_image = raee_image.resize((raee_width, raee_height), Image.Resampling.LANCZOS)
    raee_image = to_binary(raee_image, threshold=200)
    if y_pos + raee_height > h_px - m:
        raise ValueError("I simboli di certificazione superano l'etichetta")
    img.paste(raee_image, (content_x1 - raee_width, y_pos))

    y_pos_logo = int(y) + 9
    x_pos_logo = int(content_x1) - 535
    logo_width = 400
    logo_int_image = Image.open(logo_full_path).convert("RGBA")
    logo_int_height = int(logo_int_image.height * (logo_width / logo_int_image.width))
    logo_int_resized = logo_int_image.resize(
        (logo_width, logo_int_height), Image.Resampling.LANCZOS
    )
    # Composite transparent logo on white first, then binarize.
    logo_bg = Image.new("RGBA", logo_int_resized.size, "white")
    logo_bg.alpha_composite(logo_int_resized)
    logo_int_bw = to_binary(logo_bg, threshold=200)
    img.paste(logo_int_bw, (x_pos_logo, y_pos_logo))

    footer = f"{manufacturer} - {address}"
    footer_width = d.textbbox((0, 0), footer, font=font_tiny)[2]
    footer_x = (w_px - footer_width) // 2
    d.text((footer_x, h_px - m - font_tiny.size - 2), footer, font=font_tiny, fill=0)

    # Final safety pass: the label leaves compose_label as a true 1-bit image.
    # This removes anti-aliased gray pixels from text, lines and imported graphics.
    return to_binary(img, threshold=200)


def label_generator(
    serial,
    model,
    year,
    voltage,
    current,
    power_w,
    phases,
    freq,
    weight_kg,
    manufacturer,
    address,
    qr_url,
    priv_path,
    size_label,
    dpi,
    font_path,
    mode,
    logo_path,
    ce_path,
    moca_path,
    logo_full_path,
    raee_path,
) -> Image.Image:
    Image = compose_label(
        serial=serial,
        model=model,
        year=year,
        voltage=voltage,
        current=current,
        power_w=power_w,
        phases=phases,
        freq=freq,
        weight_kg=weight_kg,
        manufacturer=manufacturer,
        address=address,
        qr_url=qr_url,
        priv_path=priv_path,
        size_mm=size_label,
        dpi=dpi,
        font_path=font_path,
        pattern_side="left",
        mode=mode,
        logo_path=logo_path,
        ce_path=ce_path,
        moca_path=moca_path,
        logo_full_path=logo_full_path,
        raee_path=raee_path,
    )
    return Image


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent
    static_dir = base_dir / "static"

    preview = label_generator(
        serial="260001",
        model="MODELLO-LISS",
        year=2026,
        voltage="110/120",
        current="2,6",
        power_w=360,
        phases=1,
        freq="60",
        weight_kg=61.7,
        manufacturer="Bernardi srl",
        address="www.bernardi.it",
        qr_url="https://bernardi.it/?matricola={serial}",
        priv_path=str(static_dir / "ed25519_private.pem"),
        size_label=[80, 50],
        dpi=250,
        font_path="Arial",
        mode="left",
        logo_path=str(static_dir / "logo Bernardi B.png"),
        ce_path=str(static_dir / "CE_certificazione.png"),
        moca_path=str(static_dir / "Moca_certificazione.png"),
        logo_full_path=str(static_dir / "logo bernardi intero.png"),
        raee_path=str(static_dir / "Raee_certificazione.svg"),
    )

    output_path = base_dir / "preview_lissajous.png"
    preview.save(output_path)
    preview.show()
    print(f"Anteprima salvata in: {output_path}")
