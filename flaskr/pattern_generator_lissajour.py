#!/usr/bin/env python3

# -*- coding: utf-8 -*-
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import os
import base64
import hashlib
import numpy as np
from typing import Optional, Tuple
import math
from pathlib import Path
import io
from PIL import Image, ImageDraw, ImageFont, ImageOps
import qrcode
import qrcode.constants
import matplotlib.pyplot as plt
logo_path = "\\\\Serverspring02\\PythonDB\\utilities\\gen_etichette\\Static_in\\logo Bernardi B.png"
ce_path = "\\\\Serverspring02\\PythonDB\\utilities\\gen_etichette\\Static_in\\CE_certificazione.png"
moca_path = "\\\\Serverspring02\\PythonDB\\utilities\\gen_etichette\\Static_in\\Moca_food_safe_certificazione.png"
logo_full_path = "\\\\Serverspring02\\PythonDB\\utilities\\gen_etichette\\Static_in\\logo bernardi intero.png"
raee_path = "\\\\Serverspring02\\PythonDB\\utilities\\gen_etichette\\Static_in\\Raee_certificazione.png"

# -------------------------- util di misura --------------------------

DPI_DEFAULT = 250
MM2IN = 1/25.4
W_MM_BAND, H_MM_BAND = 40, 20
W_PX_BAND = round(W_MM_BAND*MM2IN*DPI_DEFAULT)
H_PX_BAND = round(H_MM_BAND*MM2IN*DPI_DEFAULT)
SIZE_MM_SQ = 20
PX_SQ = round(SIZE_MM_SQ*MM2IN*DPI_DEFAULT)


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


def hash_to_params(s):
    h = hashlib.sha256(s.encode('utf-8')).hexdigest()
    chunks = [int(h[i:i+8], 16) for i in range(0, len(h), 8)]
    R = 100 + (chunks[0] % 200)
    r = 10 + (chunks[1] % 90)
    d = 5 + (chunks[2] % 95)
    layers = 3 + (chunks[3] % 5)
    scale = 1.0 + ((chunks[4] % 50) / 100.0)
    twists = 1 + (chunks[5] % 7)
    density = 4000 + (chunks[6] % 4000)
    stroke = 0.3 + ((chunks[7] % 70)/100.0)
    return dict(R=R, r=r, d=d, layers=layers, scale=scale, twists=twists, density=density, stroke=stroke)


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


def gcd(a, b):
    while b:
        a, b = b, a % b
    return a


def hash_to_lissajous_params(seed: str):
    h = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    chunks = [int(h[i:i+4], 16) for i in range(0, len(h), 4)]
    print(chunks)
    a = 2 + int(chunks[0] % 3)         # 2..9
    b = 3 + int(chunks[1] % 5)         # 3..9
    if gcd(a, b) != 1:                 # forzo coprimi per chiusura pulita
        b = (b % 9) + 1
        if b < 2:
            b = 2
        if gcd(a, b) != 1:
            for k in range(2, 10):
                if gcd(a, k) == 1:
                    b = k
                    break
    delta = (chunks[2] % 360)*math.pi/(int(chunks[1]-chunks[0]))
    rails = 1 + (chunks[3] % 2)     # 2..3 tracce
    lw = 1        # 2..3 px
    # lw = 1 + (chunks[4] % 2)        # 2..3 px
    margin_px = 1 + (chunks[5] % 6)  # 8..13 px
    scale_frac = 0.85 - (chunks[6] % 10)/100.0  # 0.75..0.85
    return dict(a=a, b=b, delta=delta, rails=rails, lw=lw, margin=margin_px, scale_frac=scale_frac)


def lissajous_points(a, b, delta, npts=4000):
    pts = []
    for i in range(npts+1):
        t = 2*math.pi*i/npts
        pts.append((math.sin(a*t+delta), math.sin(b*t)))
    return pts


def render_band_lissajous(seed: str,
                          dim_mm,
                          dpi: int = DPI_DEFAULT,
                          font_path="Arial"):
    width_mm = dim_mm[1]
    height_mm = dim_mm[0]
    p = hash_to_lissajous_params(seed)
    # dimensioni figura
    width_in = float(width_mm) / float(25.4)
    height_in = float(height_mm) / float(25.4)
    W = int(round(width_in * dpi))
    H = int(round(height_in * dpi))

    # band geometry
    mx = 1
    my = 1
    uw = W - 2*mx
    uh = H - 2*my

    band_h = int(uh*0.8)+20
    print(band_h)
    # posizione delle bande centrali
    top = my + (uh - band_h)//2
    cy = top + band_h//2

    # lissajous (npts alto ma non eccessivo per termica)
    npts = 25000
    t = np.linspace(0, 2*np.pi, npts+1)
    xx = np.sin(p["a"]*t + p["delta"])
    yy = np.sin(p["b"]*t)
    sx = p["scale_frac"]*(uw/2.0)
    sy = p["scale_frac"]*(band_h/2.0)

    # tracce parallele
    paths = []
    for r in range(p["rails"]):
        dx = (r - (p["rails"]-1)/1.0) * (p["lw"]*1.2)
        x = mx + uw/2.0 + sx*xx + dx
        y = cy + sy*yy
        y = np.clip(y, top+2, top+band_h-2)
        paths.append((x, y))

    # disegno con Matplotlib (nero su bianco, niente assi)
    fig = plt.figure(figsize=(width_in, height_in), dpi=dpi)

    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)  # sistema in pixel
    ax.axis('off')

    # rettangolo della banda
    ax.plot([mx, mx+uw, mx+uw, mx, mx],
            [top, top, top+band_h, top+band_h, top],
            linewidth=1)

    # lissajous rails
    for (x, y) in paths:
        ax.plot(x, y, linewidth=p["lw"], color="black")
    buf = io.BytesIO()
    fig.savefig(buf, format='png', bbox_inches='tight')
    buf.seek(0)
    image = Image.open(buf)
    image = image.rotate(90)
    draw = ImageDraw.Draw(image)
    draw.text((52, 210), "Lissajous code", fill=(0, 0, 0),
              font=load_font(font_path, size=max(20, int(20 * 0.065))))
    image.show()
    image = image.convert("RGBA")
    return image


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
    print(seed_hex)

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
    pat_size = (19, 19)
    # pat_size = (pattern_w-8,  int(h_px/2)+30)
    if mode == 'Con_pattern':
        g = pattern_grid(seed_hex, grid=32, scale=max(6, pat_size[0] // 32))
        g = g.resize(pat_size, Image.NEAREST)
        gu = render_band_lissajous(seed_hex, pat_size)
        pat = Image.blend(gu, g, alpha=0.52)
    else:
        pat = render_band_lissajous(seed_hex, pat_size)
    payload = f"www.bernardi.it\\SN={serial}SIG={b64u(sig)}"
    qr_side = mm_to_px(90, dpi)  # ~24mm
    qr_img = make_qr(payload, qr_side)
    qr_img = qr_img.resize((255, 255), Image.LANCZOS)

    if pattern_side == "right":
        img.paste(pat, (w_px - m - pattern_w, m))
        img.paste(qr_img, (w_px - m - pattern_w+50, m))
    else:
        img.paste(pat, (5, 45))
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

    base_width = 58
    x_pos = content_x1-57
    y_pos = int(y)+5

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
    list_matr = [243456]  # , 243457, 243458, 243459
    for x in list_matr:
        main(
            x,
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
            "\\\\Serverspring02\\PythonDB\\utilities\\gen_etichette\\Static_in\\ed25519_private.pem",
            f"\\\\Serverspring02\\PythonDB\\utilities\\output\\pattern_{x}.png",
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
