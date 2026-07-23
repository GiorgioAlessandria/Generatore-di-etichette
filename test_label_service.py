import unittest
from pathlib import Path

import pymupdf
from flask import Flask
from PIL import Image

from app import db
from label_service import (
    GENERATORI_ETICHETTE,
    VarianteEtichettaNonDisponibile,
    etichette_in_pdf,
    genera_etichetta,
    scegli_generatore_etichetta,
)
from models import articoli, associazioni_etichette
from routes import register_routes


class LabelServiceTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
        )
        db.init_app(self.app)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        db.session.add(
            articoli(
                Codice_articolo="TEST00001",
                Descrizione="Articolo di test",
                Voltaggio="230",
                Corrente="1",
                Potenza="100",
                Fase="F 1",
                Frequenza="50",
                Peso="10",
            )
        )
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_fallback_e_variante_associata(self):
        self.assertIs(
            scegli_generatore_etichetta(" test00001 "),
            GENERATORI_ETICHETTE["standard"],
        )

        db.session.add(
            associazioni_etichette(
                Codice_articolo="TEST00001", Tipo_etichetta="usa"
            )
        )
        db.session.commit()
        self.assertIs(
            scegli_generatore_etichetta("TEST00001"),
            GENERATORI_ETICHETTE["usa"],
        )

    def test_variante_non_registrata_viene_segnalata(self):
        db.session.add(
            associazioni_etichette(
                Codice_articolo="TEST00001", Tipo_etichetta="mancante"
            )
        )
        db.session.commit()
        with self.assertRaises(VarianteEtichettaNonDisponibile):
            scegli_generatore_etichetta("TEST00001")

    def test_pdf_mantiene_80x50_mm(self):
        dpi = 250
        immagine = Image.new(
            "L",
            (round(80 / 25.4 * dpi), round(50 / 25.4 * dpi)),
            255,
        )
        pdf = etichette_in_pdf([immagine], dpi)

        with pymupdf.open(stream=pdf.getvalue(), filetype="pdf") as documento:
            pagina = documento[0]
            self.assertAlmostEqual(pagina.rect.width * 25.4 / 72, 80, places=1)
            self.assertAlmostEqual(pagina.rect.height * 25.4 / 72, 50, places=1)

    def test_pagine_e_gestione_associazione(self):
        self.app.config["SECRET_KEY"] = "test"
        register_routes(self.app, db)
        client = self.app.test_client()

        self.assertEqual(client.get("/").status_code, 200)
        self.assertEqual(client.get("/manual-upload").status_code, 200)
        self.assertEqual(client.get("/parametrization").status_code, 200)
        self.assertEqual(client.get("/label-associations").status_code, 200)
        self.assertEqual(client.get("/articles").status_code, 200)

        risposta = client.post(
            "/label-associations",
            data={
                "azione": "salva",
                "codice_articolo": "test00001",
                "tipo_etichetta": "usa",
            },
        )
        self.assertEqual(risposta.status_code, 302)
        associazione = db.session.get(associazioni_etichette, "TEST00001")
        self.assertEqual(associazione.Tipo_etichetta, "usa")

    def test_creazione_e_modifica_anagrafica(self):
        self.app.config["SECRET_KEY"] = "test"
        register_routes(self.app, db)
        client = self.app.test_client()
        dati = {
            "codice_articolo": "ab1234567",
            "descrizione": "Nuova macchina",
            "voltaggio": "400",
            "corrente": "10",
            "potenza": "5000",
            "fase": "F 3",
            "frequenza": "50",
            "peso": "120",
            "tipo_etichetta": "usa",
        }

        self.assertEqual(client.post("/articles", data=dati).status_code, 302)
        articolo = db.session.get(articoli, "AB1234567")
        self.assertIsNotNone(articolo)
        self.assertEqual(articolo.Descrizione, "Nuova macchina")
        associazione = db.session.get(associazioni_etichette, "AB1234567")
        self.assertEqual(associazione.Tipo_etichetta, "usa")

        dati["descrizione"] = "Macchina aggiornata"
        dati["peso"] = "125"
        dati["tipo_etichetta"] = "standard"
        self.assertEqual(client.post("/articles", data=dati).status_code, 302)
        self.assertEqual(articolo.Descrizione, "Macchina aggiornata")
        self.assertEqual(articolo.Peso, "125")
        self.assertIsNone(db.session.get(associazioni_etichette, "AB1234567"))

    def test_entrambi_i_generatori_usano_la_stessa_interfaccia(self):
        static = Path(__file__).parent / "static"
        config = {
            "PRIV_KEY_PATH": str(static / "ed25519_private.pem"),
            "LOGO_PATH": str(static / "logo Bernardi B.png"),
            "CE_PATH": str(static / "CE_certificazione.png"),
            "MOCA_PATH": str(static / "Moca_food_safe_certificazione.png"),
            "LOGO_FULL_PATH": str(static / "logo bernardi intero.png"),
            "RAEE_PATH": str(static / "Raee_certificazione.svg"),
            "PROBAKE_PATH": str(static / "logo_probake.png"),
        }
        dati = {
            "matricola": "26000001",
            "modello": "TEST00001",
            "anno": "2026",
            "voltaggio": "230",
            "corrente": "1",
            "potenza": "100",
            "fasi": "F 1",
            "frequenza": "50",
            "peso": "10",
        }

        standard = genera_etichetta(dati, config, ["80", "50"], 250)
        self.assertEqual(standard.size, (787, 492))

        db.session.add(
            associazioni_etichette(
                Codice_articolo="TEST00001", Tipo_etichetta="usa"
            )
        )
        db.session.commit()
        probake = genera_etichetta(dati, config, ["80", "50"], 250)
        self.assertEqual(probake.size, standard.size)


if __name__ == "__main__":
    unittest.main()
