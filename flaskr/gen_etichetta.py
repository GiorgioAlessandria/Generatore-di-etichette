#!/usr/bin/env python3

# -*- coding: utf-8 -*-
import os
import argparse
import base64
import hashlib
import numpy as np
from datetime import datetime
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFont, ImageOps
import qrcode
import qrcode.constants

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
logo_path = "\\\\Serverspring02\\PythonDB\\utilities\\gen_etichette\\Static_in\\logo Bernardi B.png"
ce_path = "\\\\Serverspring02\\PythonDB\\utilities\\gen_etichette\\Static_in\\CE_certificazione.png"
moca_path = "\\\\Serverspring02\\PythonDB\\utilities\\gen_etichette\\Static_in\\Moca_food_safe_certificazione.png"
logo_full_path = "\\\\Serverspring02\\PythonDB\\utilities\\gen_etichette\\Static_in\\logo bernardi intero.png"
raee_path = "\\\\Serverspring02\\PythonDB\\utilities\\gen_etichette\\Static_in\\Raee_certificazione.png"

# -------------------------- util di misura --------------------------


def mm_to_px(mm: float, dpi: int) -> int:

    return int(round(mm / 25.4 * dpi))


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


def make_qr(data: str, size_px: int) -> Image.Image:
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
    qr_img = qr.make_image(
        fill_color="black", back_color="white").convert('RGB')

    # Open the logo image
    logo = Image.open(logo_path).convert('RGBA')

    # Resize the logo
    qr_width, qr_height = qr_img.size
    logo_size = int(qr_width*0.30)  # Adjust size as needed
    logo = logo.resize((logo_size, logo_size), Image.LANCZOS)

    # Calculate position for the logo
    logo_position = ((qr_width - logo_size) // 2, (qr_height - logo_size) // 2)

    qr_array = np.array(qr_img)
    qr_array[logo_position[0]:logo_position[0]+logo_size,
             logo_position[1]:logo_position[1]+logo_size] = 255
    qr_img = Image.fromarray(qr_array)

    # Paste the logo onto the QR code
    qr_img.paste(logo, logo_position, mask=logo)
    qr_img.resize((5, 5))

    return qr_img

# -------------------------- pattern --------------------------


def _hash_to_params(hash_hex: str, n: int) -> np.ndarray:
    b = bytes.fromhex(hash_hex)
    vals = np.frombuffer(b, dtype=np.uint8).astype(np.float64)
    if len(vals) < n:
        reps = (n + len(vals) - 1) // len(vals)
        vals = np.tile(vals, reps)
    return (vals[:n] / 255.0)


def pattern_grid(hash_hex: str, grid: int, scale: int) -> Image.Image:
    bits_needed = grid * grid
    bits = bin(int(hash_hex, 16))[2:]
    if len(bits) < bits_needed:
        reps = (bits_needed + len(bits) - 1) // len(bits)
        bits = (bits * reps)[:bits_needed]
    else:
        bits = bits[:bits_needed]
    arr = np.array([255 if b == '1' else 0 for b in bits], dtype=np.uint8).reshape((grid,

                                                                                    grid))
    img_small = Image.fromarray(arr, mode='L')
    return img_small.resize((grid * scale, grid * scale), resample=Image.NEAREST)


def pattern_guilloche(hash_hex: str, size_px: int = 1000, strokes: int = 1) -> Image.Image:
    from PIL import ImageDraw
    img = Image.new("L", (size_px, size_px), 255)
    draw = ImageDraw.Draw(img)
    params = _hash_to_params(hash_hex, 32)
    m = int(size_px * 0.06)
    cx, cy = size_px // 2, size_px // 2
    R = (size_px - 2 * m) // 2

    for i in range(strokes):
        a = 0.6 + 0.35 * params[i]
        b = 0.6 + 0.35 * params[i + 1]

        k1 = 3 + int(params[i + 2] * 9)
        k2 = 4 + int(params[i + 3] * 9)
        k3 = 5 + int(params[i + 4] * 9)
        k4 = 6 + int(params[i + 5] * 9)
        p1 = params[i + 6] * 2 * np.pi
        p2 = params[i + 7] * 2 * np.pi
        p3 = params[i + 8] * 2 * np.pi
        p4 = params[i + 9] * 2 * np.pi

        T = np.linspace(0, 2 * np.pi, 2400, endpoint=True)
        x = cx + (R * (a * np.sin(k1 * T + p1) +
                  b * np.cos(k2 * T + p2)) * 0.5)
        y = cy + (R * (b * np.sin(k3 * T + p3) +
                  a * np.cos(k4 * T + p4)) * 0.5)
        pts = list(zip(x.astype(int), y.astype(int)))
        draw.line(pts, fill=0, width=3)
    return img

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
    priv_path: str,
    out_path: str,
    size_mm: Tuple[float, float] = (51.0, 83.0),
    dpi: int = 250,
    font_path: Optional[str] = None,
    pattern_side: str = "right",
    mode: str = 'Con_pattern'
):  # 'left' | 'right'

    # firma
    sig = sign_serial(serial, priv_path)                    # 64 bytes
    sig8 = hashlib.sha256(sig).hexdigest()[:8]             # short stamp

    seed_hex = hashlib.sha256(sig).hexdigest()             # seed pattern

    # canvas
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
    if mode == 'Con_pattern':
        pat_size = (pattern_w-8,  int(h_px/2)+30)
        g = pattern_grid(seed_hex, grid=32, scale=max(6, pat_size[0] // 32))
        g = g.resize(pat_size, Image.NEAREST)
        gu = pattern_guilloche(seed_hex, size_px=max(pat_size))
        gu = gu.resize(pat_size, Image.LANCZOS)
        pat = Image.blend(gu, g, alpha=0.52)
    else:
        pat_size = (pattern_w-8, int(h_px/2)+45)
        gu = pattern_guilloche(seed_hex, size_px=max(pat_size))
        gu = gu.resize(pat_size, Image.LANCZOS)
        pat = gu

    payload = f"www.bernardi.it\\SN={serial}SIG={b64u(sig)}"
    qr_side = mm_to_px(90, dpi)  # ~24mm
    qr_img = make_qr(payload, qr_side)
    qr_img = qr_img.resize((255, 255), Image.LANCZOS)

    if pattern_side == "right":
        img.paste(pat, (w_px - m - pattern_w, m))
        img.paste(qr_img, (w_px - m - pattern_w+50, m))
    else:
        img.paste(pat, (m, m))
        img.paste(qr_img, (0, m+int(h_px/2)+31))

    # QR payload  (autosufficiente)

    # font
    font_big = load_font(font_path, size=max(22, int(h_px * 0.06)))
    font_med = load_font(font_path, size=max(20, int(h_px * 0.065)))
    font_small = load_font(font_path, size=max(18, int(h_px * 0.058)))
    font_tiny = load_font(font_path, size=max(16, int(h_px * 0.052)))

    # titoli colonna (riga/colonna stile tabella semplice)
    x = content_x0
    y = m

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

    d.rectangle([x, y, content_x1, y + cell_h], outline=0, width=1)

    d.text((x + 6, y + 4), "MATRICOLA serial", font=font_small, fill=0)
    d.text((x + 565, y + font_small.size-20),
           serial, font=font_big, fill=10)
    y += cell_h

    row("MODELLO model", model)
    row("ANNO year", str(year))
    row("Voltage - Current",
        f"{voltage}V  -  {current}A")
    row("Power - Phases",
        f"{power_w}W  -  {phases}")
    row("Frequency - Weight",
        f"{freq}Hz - {weight_kg}Kg")

    base_width = 45
    x_pos = content_x1-45
    y_pos = int(y)+10

    ce_image = Image.open(ce_path).convert('L')
    ce_image = ImageOps.invert(ce_image).point(black_func)
    ce_height = int(ce_image.height*(base_width/ce_image.width))
    ce_image_resized = ce_image.resize((base_width, ce_height), Image.BILINEAR)
    img.paste(ce_image_resized, (x_pos, y_pos))
    y_pos = y_pos+ce_height+10

    moca_image = Image.open(moca_path).convert('L')
    moca_image = ImageOps.autocontrast(moca_image)
    moca_height = int(moca_image.height*(base_width/moca_image.width))
    moca_image_resized = moca_image.resize(
        (base_width, moca_height), Image.BILINEAR)
    img.paste(moca_image_resized, (x_pos, y_pos))
    y_pos = y_pos+moca_height+10

    raee_image = Image.open(raee_path).convert('L')
    raee_image = ImageOps.invert(raee_image).point(black_func)
    raee_height = int(raee_image.height*(base_width/raee_image.width))
    raee_image_resized = raee_image.resize(
        (base_width, raee_height), Image.BILINEAR)
    img.paste(raee_image_resized, (x_pos, y_pos))

    y_pos_logo = int(y)+25
    x_pos_logo = int(content_x1)-580
    logo_width = 450
    logo_int_image = Image.open(logo_full_path).convert('RGBA')
    logo_int_height = int(logo_int_image.height *
                          (logo_width/logo_int_image.width))
    logo_int_resized = logo_int_image.resize(
        (logo_width, logo_int_height), Image.BILINEAR)
    img.paste(logo_int_resized, (x_pos_logo,
              y_pos_logo), mask=logo_int_resized)

    # footer costruttore (testo verticale lungo bordo sinistro dell'area contenuti)
    footer = f"{manufacturer} – {address}"
    # stampiamo in basso a sinistra
    d.text((x, h_px - m - font_tiny.size - 2), footer, font=font_tiny, fill=0)

    # piccola firma visiva dell'etichetta (derivata dalla firma)
    # d.text((content_x1 - 60, h_px - m -
    #         font_tiny.size - 2), f"FIRMA {sig8}", font=font_tiny, fill=0)

    # cornice esterna
    # d.rectangle([0, 0, w_px - 1, h_px - 1], outline=0, width=1)
    img.show()
    img.save(out_path, format="PNG", optimize=True)
    print(f"✅ Etichetta generata: {out_path}")
    # print("   Payload QR (per verifica):")
    # print(payload)


def main(serial, model, year, voltage, current, power_w, phases, freq, weight_kg, manufacturer, address, priv_path, out_path, mode):
    # ap = argparse.ArgumentParser()
    # ap.add_argument("--serial", required=True)
    # ap.add_argument("--model", required=True)
    # ap.add_argument("--year", type=int, required=True)

    # ap.add_argument("--voltage", type=int, required=True)
    # ap.add_argument("--current", type=float, required=True)
    # ap.add_argument("--power", type=int, required=True, help="Potenza in Watt")
    # ap.add_argument("--phases", required=True, help='Es. "F 3+N"')
    # ap.add_argument("--freq", required=True,
    #                 help='Es. "50/60" (solo numero/stringa, "Hz" aggiunto automaticamente)')
    # ap.add_argument("--weight", type=int, required=True)
    # ap.add_argument("--manufacturer", required=True)
    # ap.add_argument("--address", required=True)
    # ap.add_argument("--priv", required=True,
    #                 help="Chiave privata ed25519 (PEM)")
    # ap.add_argument("--out", default="etichetta.png")
    # ap.add_argument("--font", help="TTF opzionale (Arial/DejaVu consigliati)")
    # ap.add_argument("--pattern-side",
    #                 choices=["left", "right"], default="right")
    # ap.add_argument("--dpi", type=int, default=300)
    # args = ap.parse_args()

    compose_label(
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
        priv_path=priv_path,
        out_path=out_path,
        size_mm=(80.0, 50.0),
        dpi=300,
        font_path="Arial",
        pattern_side="left",
        mode=mode
    )


if __name__ == "__main__":
    matricola = 243910
    main(
        matricola,
        "BT2440059",
        2024,
        400,
        7,
        1500,
        "F3+N",
        "50/60",
        140,
        "Bernardi Srl",
        "www.bernardi.it - Italy",
        "ed25519_private.pem",
        f"\\\\Serverspring02\\PythonDB\\utilities\\output\\pattern_{matricola}.png",
        "No_pattern"
    )

# Esempio d’uso (coerente con la tua foto)

# python make_label_offline.py \
#   --serial BT2440059 \
#   --model "Bernardi BT" \
#   --year 2024 \
#   --voltage 400 --current 7 --power 1500 \
#   --phases "F 3+N" --freq "50/60" --weight 140 \
#   --manufacturer "Bernardi Srl" \
#   --address "Villar San Costanzo (CN), IT" \
#   --priv ed25519_private.pem \
#   --out etichetta_BT2440059.png
