# !/usr/bin/env python3
from PIL import Image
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
from pattern_generator_lissajour import (
    mm_to_px,
    load_font,
    make_qr,
    )


# -------------------------- pattern --------------------------

def pattern_grid(
        hash_hex: str,
        grid: int,
        scale: int
        ) -> Image.Image:
    bits_needed = grid * grid
    bits = bin(int(hash_hex, 16))[2:]
    if len(bits) < bits_needed:
        reps = (bits_needed + len(bits) - 1) // len(bits)
        bits = (bits * reps)[:bits_needed]
    else:
        bits = bits[:bits_needed]
    arr = np.array([255 if b == '1' else 0 for b in bits], dtype = np.uint8).reshape((grid,

                                                                                      grid))
    img_small = Image.fromarray(arr, mode = 'L')
    return img_small.resize((grid * scale, grid * scale), resample = Image.NEAREST)


def gcd(
        a,
        b
        ):
    while b:
        a, b = b, a % b
    return a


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
        weight_lb: int,
        manufacturer: str,
        address: str,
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
        probake_path: str,
        ) -> Image.Image:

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
    payload = f"https://www.missbakerusa.com/?serial_number={serial}"
    qr_side = mm_to_px(10, int(dpi))  # ~24mm
    qr_img = make_qr(payload, qr_side, logo_path)
    qr_img = qr_img.resize((240, 240), Image.LANCZOS)
    img.paste(qr_img, (-15, 0))
    qr_bottom = qr_img.height

    # QR payload (autosufficiente)

    # font
    font_big = load_font(font_path, size = max(22, int(h_px * 0.06)))
    font_med = load_font(font_path, size = max(20, int(h_px * 0.065)))
    font_small = load_font(font_path, size = max(18, int(h_px * 0.058)))
    font_tiny = load_font(font_path, size = max(16, int(h_px * 0.052)))

    # titoli colonna (riga/colonna stile tabella semplice)
    x = mm_to_px(28, dpi)

    line_gap = int(font_small.size * 0.4)
    cell_h = font_med.size + line_gap + 6
    table_rows = 6
    table_bottom = h_px - m
    y = table_bottom - (table_rows * cell_h)


    def black_func(
            x
            ):
        return 0 if x < 254 else 255


    def row(
            label_it_en: str,
            value: str
            ):
        nonlocal y
        # etichetta a sinistra, valore a destra
        d.rectangle([x, y, content_x1, y + cell_h], outline = 1, width = 2)
        pad = 6
        d.text((x + pad, y + 10), label_it_en, font = font_small, fill = 0)
        # valore allineato a destra
        tw, th = d.textbbox((0, 0), value, font = font_med)[2:]
        d.text((content_x1 - pad - tw, y + 6), value, font = font_med, fill = 0)
        y += cell_h


    d.rectangle([x, y, content_x1, y + cell_h], outline = 0, width = 1)

    d.text((x + 5, y + 9), "Serial num.", font = font_small, fill = 0)
    serial_width = d.textbbox((0, 0), serial, font = font_big)[2]
    d.text((content_x1 - 6 - serial_width, y + font_small.size - 20),
           serial, font = font_big, fill = 10)
    y += cell_h

    row("Model", model)
    row("Year", str(year))
    row("Voltage - Current",
        f"{voltage}V  -  {current}A")
    row("Power - Phases",
        f"{power_w}W  -  {phases}")
    row("Freq - Weight",
        f"{freq}Hz - {weight_lb}lbs")

    certification_height = math.ceil(5 * dpi / 25.4)
    secondary_certification_height = math.ceil(6 * dpi / 25.4)
    certification_gap = mm_to_px(0.5, dpi)
    y_pos = m

    ce_source = Image.open(ce_path).convert('RGBA')
    ce_image = Image.new('L', ce_source.size, 255)
    ce_image.paste(ce_source.convert('L'), mask = ce_source.getchannel('A'))
    ce_height = certification_height
    ce_width = round(ce_image.width * ce_height / ce_image.height)
    ce_image_resized = ce_image.resize(
            (ce_width, ce_height), Image.Resampling.LANCZOS)
    img.paste(ce_image_resized, (content_x1 - ce_width, y_pos))
    y_pos = y_pos + ce_height + certification_gap

    moca_source = Image.open(moca_path).convert('RGBA')
    moca_image = Image.new('L', moca_source.size, 255)
    moca_image.paste(
            moca_source.convert('L'), mask = moca_source.getchannel('A'))
    moca_height = secondary_certification_height
    moca_width = round(moca_image.width * moca_height / moca_image.height)
    moca_image_resized = moca_image.resize(
            (moca_width, moca_height), Image.Resampling.LANCZOS)
    img.paste(moca_image_resized, (content_x1 - moca_width, y_pos))
    y_pos = y_pos + moca_height + certification_gap

    with pymupdf.open(raee_path) as raee_document:
        raee_page = raee_document[0]
        raee_scale = secondary_certification_height / raee_page.rect.height
        raee_pixmap = raee_page.get_pixmap(
                matrix = pymupdf.Matrix(raee_scale, raee_scale),
                alpha = True)
    raee_source = Image.frombytes(
            'RGBA',
            (raee_pixmap.width, raee_pixmap.height),
            raee_pixmap.samples)
    raee_image = Image.new('L', raee_source.size, 255)
    raee_image.paste(
            raee_source.convert('L'), mask = raee_source.getchannel('A'))
    raee_height = secondary_certification_height
    raee_width = round(raee_image.width * raee_height / raee_image.height)
    raee_image_resized = raee_image.resize(
            (raee_width, raee_height), Image.Resampling.LANCZOS)
    img.paste(raee_image_resized, (content_x1 - raee_width, y_pos))

    y_pos_logo = m
    x_pos_logo = int(content_x1) - 535
    logo_width = 450
    logo_int_image = Image.open(logo_full_path).convert('RGBA')
    logo_int_height = int(logo_int_image.height *
                          (logo_width / logo_int_image.width))
    logo_int_resized = logo_int_image.resize(
            (logo_width, logo_int_height), Image.BILINEAR)
    img.paste(logo_int_resized, (x_pos_logo,
                                 y_pos_logo), mask = logo_int_resized)

    probake_image = Image.open(probake_path).convert("RGBA")
    probake_alpha = probake_image.getchannel("A").point(
            lambda
                value: 255 if value >= 96 else 0
            )
    probake_gray = ImageOps.autocontrast(probake_image.convert("L"))
    probake_icon = probake_gray.crop((0, 18, 52, probake_image.height))
    probake_icon = probake_icon.point(
            lambda
                value: 255 if value < 150 else 0
            )
    probake_alpha.paste(probake_icon, (0, 18))
    probake_image = Image.new("RGBA", probake_image.size, (0, 0, 0, 0))
    probake_image.putalpha(probake_alpha)
    probake_max_width = x - (2 * m)
    probake_top = qr_bottom + m
    probake_max_height = table_bottom - probake_top

    caption_size = max(12, int(h_px * 0.035))
    probake_caption = "Manufactured by Bernardi srl\nimported and distributed by ProBake"
    probake_font = load_font(font_path, size = caption_size)
    caption_box_probake = d.multiline_textbbox(
            (0, 0), probake_caption, font = probake_font,
            spacing = 2, align = "center"
            )
    caption_width = caption_box_probake[2] - caption_box_probake[0]
    if caption_width > probake_max_width:
        caption_size = max(10, int(caption_size * probake_max_width / caption_width))
        probake_font = load_font(font_path, size = caption_size)
        caption_box_probake = d.multiline_textbbox(
                (0, 0), probake_caption, font = probake_font,
                spacing = 2, align = "center"
                )
        caption_width = caption_box_probake[2] - caption_box_probake[0]
    caption_height = caption_box_probake[3] - caption_box_probake[1]

    made_in_italy_caption = "Made in Italy"
    made_in_italy_font = load_font(font_path, size = caption_size)
    caption_box_made_in_italy = d.textbbox(
            (0, 0), made_in_italy_caption, font = made_in_italy_font)
    made_in_italy_width = (
            caption_box_made_in_italy[2] - caption_box_made_in_italy[0]
    )
    made_in_italy_height = (
            caption_box_made_in_italy[3] - caption_box_made_in_italy[1]
    )
    caption_gap = 4
    captions_height = made_in_italy_height + caption_gap + caption_height

    block_gap = 6
    logo_max_height = probake_max_height - captions_height - block_gap
    logo_scale = min(
            probake_max_width / probake_image.width,
            logo_max_height / probake_image.height
            )
    logo_size = (
        max(1, int(probake_image.width * logo_scale)),
        max(1, int(probake_image.height * logo_scale))
        )
    probake_image = probake_image.resize(logo_size, Image.LANCZOS)

    block_height = captions_height + block_gap + probake_image.height
    block_y = probake_top + (probake_max_height - block_height) // 2
    made_in_italy_x = m + (
            probake_max_width - made_in_italy_width) // 2
    caption_x = m + (probake_max_width - caption_width) // 2
    probake_x = m + (probake_max_width - probake_image.width) // 2
    probake_caption_y = block_y + made_in_italy_height + caption_gap
    probake_y = block_y + captions_height + block_gap

    d.text(
            (made_in_italy_x,
             block_y - caption_box_made_in_italy[1]),
            made_in_italy_caption,
            font = made_in_italy_font,
            fill = 0
            )

    d.multiline_text(
            (caption_x, probake_caption_y - caption_box_probake[1]),
            probake_caption,
            font = probake_font,
            fill = 0,
            spacing = 2,
            align = "center"
            )
    img.paste(
            probake_image,
            (probake_x, probake_y),
            mask = probake_image
            )

    # Footer subito sotto il logo Bernardi.
    footer = f"{manufacturer} – {address}"
    footer_x = x_pos_logo
    footer_y = y_pos_logo + logo_int_height + 2
    d.text((footer_x, footer_y), footer, font = font_tiny, fill = 0)
    return img


def label_generator_usa(
        serial,
        model,
        year,
        voltage,
        current,
        power_w,
        phases,
        freq,
        weight_lb,
        manufacturer,
        address,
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
        probake_path,
        ) -> Image.Image:
    return compose_label(
            serial = serial,
            model = model,
            year = year,
            voltage = voltage,
            current = current,
            power_w = power_w,
            phases = phases,
            freq = freq,
            weight_lb = weight_lb,
            manufacturer = manufacturer,
            address = address,
            priv_path = priv_path,
            size_mm = size_label,
            dpi = dpi,
            font_path = font_path,
            pattern_side = "left",
            mode = mode,
            logo_path = logo_path,
            ce_path = ce_path,
            moca_path = moca_path,
            logo_full_path = logo_full_path,
            raee_path = raee_path,
            probake_path = probake_path,
            )


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent
    static_dir = base_dir / "static"

    preview = label_generator_usa(
            serial = "260001",
            model = "MODELLO-USA",
            year = 2026,
            voltage = "110/120",
            current = "2,6",
            power_w = 360,
            phases = 1,
            freq = "60",
            weight_lb = 61.7,
            manufacturer = "Bernardi srl",
            address = "www.missbakerusa.com",
            priv_path = str(static_dir / "ed25519_private.pem"),
            size_label = [80, 50],
            dpi = 250,
            font_path = "Arial",
            mode = "left",
            logo_path = str(static_dir / "logo Bernardi B.png"),
            ce_path = str(static_dir / "CE_certificazione.png"),
            moca_path = str(static_dir / "Moca_certificazione.png"),
            logo_full_path = str(static_dir / "logo bernardi intero.png"),
            raee_path = str(static_dir / "Raee_certificazione.svg"),
            probake_path = str(static_dir / "logo_probake.png"),
            )

    output_path = base_dir / "preview_usa.png"
    preview.save(output_path)
    preview.show()
    print(f"Anteprima salvata in: {output_path}")
