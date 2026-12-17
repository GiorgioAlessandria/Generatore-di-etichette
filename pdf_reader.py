import io
import re
from typing import Iterable

import pymupdf


ARTICLE_RE = re.compile(
        r"(?<![A-Z0-9])"
        r"(?=[A-Z0-9]{9,20}(?![A-Z0-9]))"
        r"(?=[A-Z]{2}[A-Z0-9]*\d)"
        r"[A-Z]{2}[A-Z0-9]{7,18}"
        r"(?![A-Z0-9])",
        re.IGNORECASE
        )

MATRICOLA_RE = re.compile(r"\b\d{6,8}\b")
MATRICOLA_BREVE_RE = re.compile(r"\b\d{5,8}\b")
CAMPO_ARTICOLO_RE = re.compile(r"\barticolo\b\s*[:=]?\s*", re.IGNORECASE)
DESCRIZIONE_RE = re.compile(r"^descrizione\b(?:\s+articolo\b)?\s*[:=]?\s*(.*)$", re.IGNORECASE)
CAMPO_ODP_RE = re.compile(
    r"(?:^|\s)(?:rif\.|udm\b|numero bluetooth\b|"
    r"(?:commessa|quantit[àa]|matricola|articolo|variante|ordine|data)\b(?=\s*(?::|\d|$)))",
    re.IGNORECASE,
)


def _find_articolo(
        text: str,
        known_articles: Iterable[str] | None = None
        ) -> str:
    lines = _get_lines(text)
    text_norm = re.sub(r"\s+", " ", text.upper())

    # Il campo Articolo identifica la macchina anche se la pagina cita altri codici.
    for line in lines:
        campo = CAMPO_ARTICOLO_RE.search(line)
        if campo:
            codice = ARTICLE_RE.match(line, campo.end())
            if codice:
                return codice[0].upper()

    # Cerca esattamente gli articoli presenti nel DB.
    if known_articles:
        articoli_ordinati = sorted(
                {a.strip().upper() for a in known_articles if a},
                key = len,
                reverse = True
                )

        for articolo in articoli_ordinati:
            pattern = rf"(?<![A-Z0-9]){re.escape(articolo)}(?![A-Z0-9])"
            if re.search(pattern, text_norm):
                return articolo

    candidates: list[str] = []

    # Priorità 1: riga che contiene "Articolo", es. "Articolo MY0323099S Rev."
    for index, line in enumerate(lines):
        upper_line = line.upper()

        if "ARTICOLO" in upper_line:
            candidates.extend(ARTICLE_RE.findall(upper_line))

            if index + 1 < len(lines):
                candidates.extend(ARTICLE_RE.findall(lines[index + 1].upper()))

    # Priorità 2: footer con "Modello MY0323099S ..."
    for index, line in enumerate(lines):
        upper_line = line.upper()

        if "MODELLO" in upper_line:
            candidates.extend(ARTICLE_RE.findall(upper_line))

            if index + 1 < len(lines):
                candidates.extend(ARTICLE_RE.findall(lines[index + 1].upper()))

    # Priorità 3: fallback su tutto il testo pagina.
    candidates.extend(ARTICLE_RE.findall(text_norm))

    for candidate in _unique_keep_order(candidates):
        if _valid_article(candidate):
            return candidate

    return ""

def _clean_line(
        value: str
        ) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _get_lines(
        text: str
        ) -> list[str]:
    return [_clean_line(line) for line in text.splitlines() if _clean_line(line)]


def _descrizione_da_testo(testo: str) -> str:
    righe = _get_lines(testo)
    for indice, riga in enumerate(righe):
        campo = DESCRIZIONE_RE.fullmatch(riga)
        if campo is None:
            continue
        valore = campo[1] or (righe[indice + 1] if indice + 1 < len(righe) else "")
        descrizione = CAMPO_ODP_RE.split(valore, maxsplit=1)[0].strip()
        if descrizione:
            return descrizione
    return ""


def _descrizione_da_tabella(pagina, articolo: str) -> str:
    parole = pagina.get_text("words")
    for x0, y0, _, _, testo, *_ in parole:
        if testo.casefold() != "descrizione":
            continue
        intestazioni = [p for p in parole if abs(p[1] - y0) <= 2]
        if not any(p[0] < x0 and p[4].casefold() == "articolo" for p in intestazioni):
            continue
        sinistra = max(p[2] for p in intestazioni if p[0] < x0)
        destra = min((p[0] for p in intestazioni if p[0] > x0), default=pagina.rect.width)
        for codice in parole:
            if codice[1] <= y0 or codice[2] > sinistra or codice[4].upper() != articolo:
                continue
            valori = sorted(
                (p for p in parole if sinistra <= p[0] < destra and abs(p[1] - codice[1]) <= 2),
                key=lambda p: p[0],
            )
            if valori:
                return " ".join(p[4] for p in valori)
    return ""


def _unique_keep_order(
        values: Iterable[str]
        ) -> list[str]:
    seen = set()
    out = []

    for value in values:
        value = value.strip().upper()
        if value and value not in seen:
            seen.add(value)
            out.append(value)

    return out


def _valid_article(
        candidate: str,
        known_articles: set[str] | None = None
        ) -> bool:
    candidate = candidate.strip().upper()

    if not ARTICLE_RE.fullmatch(candidate):
        return False

    if known_articles and candidate not in known_articles:
        return False

    return True



def _find_matricola(
        text: str,
        accetta_matricola_breve: bool = False,
        ) -> str:
    lines = _get_lines(text)
    pattern = MATRICOLA_BREVE_RE if accetta_matricola_breve else MATRICOLA_RE

    for index, line in enumerate(lines):
        upper_line = line.upper()

        if "MATRICOLA" not in upper_line:
            continue

        # Caso nuovo/compatto: "Matricola 264954 Numero Bluetooth 20260361"
        after_label = re.split(
                r"matricola",
                line,
                flags = re.IGNORECASE,
                maxsplit = 1
                )[-1]

        numbers = pattern.findall(after_label)
        if numbers:
            return numbers[0]

        # Caso vecchio: "Matricola" su una riga, valore sulla successiva.
        for next_line in lines[index + 1:index + 4]:
            if "NUMERO BLUETOOTH" in next_line.upper():
                continue

            numbers = pattern.findall(next_line)
            if numbers:
                return numbers[0]

    return ""


def _ocr_page(
        page,
        dpi: int = 300
        ) -> str:
    """
    Fallback OCR opzionale.
    Serve solo se il PDF è scannerizzato o PyMuPDF non riesce a estrarre testo.
    Richiede:
        pip install pytesseract pillow
    e Tesseract installato su Windows.
    """
    try:
        import pytesseract
        from PIL import Image
    except ImportError:
        return ""

    pix = page.get_pixmap(dpi = dpi, alpha = False)
    image = Image.open(io.BytesIO(pix.tobytes("png")))

    return pytesseract.image_to_string(
            image,
            lang = "ita+eng",
            config = "--psm 6"
            )


def reader(
        path_in: str,
        known_articles: Iterable[str] | None = None,
        use_ocr_fallback: bool = True,
        *,
        articolo_matricola_breve: str = "",
        ) -> list[dict]:
    list_dati = []

    with pymupdf.open(path_in) as doc:
        for page in doc:
            text = page.get_text("text") or ""

            articolo = _find_articolo(text, known_articles)
            matricola = _find_matricola(
                text, bool(articolo and articolo == articolo_matricola_breve)
            )
            descrizione = _descrizione_da_testo(text)
            if not descrizione and articolo:
                descrizione = _descrizione_da_tabella(page, articolo)

            # Fallback OCR solo se manca qualcosa.
            # Nei due PDF che hai allegato non serve, perché il testo è già estraibile.
            if use_ocr_fallback and (not articolo or not matricola):
                ocr_text = _ocr_page(page)

                if ocr_text:
                    articolo = articolo or _find_articolo(ocr_text, known_articles)
                    matricola = matricola or _find_matricola(
                        ocr_text, bool(articolo and articolo == articolo_matricola_breve)
                    )
                    descrizione = descrizione or _descrizione_da_testo(ocr_text)

            list_dati.append({
                "Matricola": matricola,
                "Articolo": articolo,
                "Descrizione": descrizione,
                })

    return list_dati
