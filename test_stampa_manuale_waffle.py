"""Verifica il percorso reale modulo -> profilo Waffle -> layout -> PDF/PNG."""

import unittest
from io import BytesIO
from pathlib import Path

import pymupdf
from PIL import Image

from app import create_app, db
from models import articoli, associazioni_etichette
from pattern_generator_waffle import stampo_da_matricola


class StampaManualeWaffleTest(unittest.TestCase):
    def setUp(self):
        static = Path(__file__).resolve().parent / "static"
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "test",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "LOGO_PATH": str(static / "logo Bernardi B.png"),
            "CE_PATH": str(static / "CE_certificazione.png"),
            "MOCA_PATH": str(static / "Moca_certificazione.png"),
            "LOGO_FULL_PATH": str(static / "logo bernardi intero.png"),
            "RAEE_PATH": str(static / "Raee_certificazione.svg"),
            "PRIV_KEY_PATH": str(static / "ed25519_private.pem"),
        })
        self.context = self.app.app_context()
        self.context.push()
        db.session.add(articoli(
            Codice_articolo="TEST00001", Descrizione="Piastra Waffle",
            Voltaggio="230", Corrente="2", Potenza="500", Fase="F 1",
            Frequenza="50/60", Peso="33"))
        db.session.flush()
        self.profilo = associazioni_etichette(
            Codice_articolo="TEST00001", Tipo_etichetta="waffle",
            Sito_internet="wafflefactory.com", Url_qrcode="https://wafflefactory.com/")
        db.session.add(self.profilo)
        db.session.add(associazioni_etichette(
            Codice_articolo="TEST00001", Tipo_etichetta="standard",
            Sito_internet="www.bernardi.it", Url_qrcode="https://bernardi.it/{serial}"))
        db.session.commit()
        self.client = self.app.test_client()
        self.form = dict(
            matricola="WF0123000", modello="TEST00001", anno="2026",
            voltaggio="230", corrente="2", potenza="500", fasi="F 1",
            frequenza="50/60", peso="33", associazione_id=str(self.profilo.id))

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_pagina_offre_profilo_waffle_pdf_e_png(self):
        response = self.client.get("/manual-upload")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"wafflefactory.com", response.data)
        self.assertIn(b'value="pdf"', response.data)
        self.assertIn(b'value="png"', response.data)

    def test_pdf_reale_per_tutti_gli_stampi(self):
        for code, mould in (("01", "liège"), ("02", "Lunchwaf"),
                            ("03", "Waffines"), ("04", "Bruxelles")):
            with self.subTest(stampo=mould):
                serial = f"WF{code}23000"
                self.assertEqual(stampo_da_matricola(serial), mould)
                response = self.client.post("/manual-upload", data={
                    **self.form, "matricola": serial, "formato": "pdf"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "application/pdf")
                self.assertTrue(response.headers["Content-Disposition"].startswith("inline;"))
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                with pymupdf.open(stream=response.data, filetype="pdf") as pdf:
                    self.assertEqual(len(pdf), 1)
                    self.assertAlmostEqual(pdf[0].rect.width * 25.4 / 72, 80, places=1)
                    self.assertAlmostEqual(pdf[0].rect.height * 25.4 / 72, 50, places=1)
                    self.assertGreater(len(pdf[0].get_images()), 0)

    def test_png_esplicito_e_richiesta_precedente(self):
        for extra in ({"formato": "png"}, {}):
            response = self.client.post("/manual-upload", data={**self.form, **extra})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.mimetype, "image/png")
            self.assertTrue(response.headers["Content-Disposition"].startswith("attachment;"))
            with Image.open(BytesIO(response.data)) as image:
                self.assertEqual(image.size, (787, 492))
                self.assertAlmostEqual(image.info["dpi"][0], 250, places=1)

    def test_errori_matricola_profilo_e_formato(self):
        cases = (
            ({"matricola": "WF0523000"}, "Codice stampo"),
            ({"matricola": "233237"}, "Matricola Waffle non valida"),
            ({"associazione_id": ""}, "ha più profili"),
            ({"modello": "ALTRO0001"}, "non appartiene"),
            ({"formato": "exe"}, "Formato etichetta non valido"),
        )
        for changes, message in cases:
            with self.subTest(changes=changes):
                response = self.client.post("/manual-upload", data={
                    **self.form, "formato": "pdf", **changes})
                self.assertEqual(response.status_code, 400)
                self.assertIn(message.encode("utf-8"), response.data)


if __name__ == "__main__":
    unittest.main()
