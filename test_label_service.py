import unittest
import re
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf
from flask import Flask
from PIL import Image

from app import db
from label_service import (
    AssociazioneEtichettaAmbigua,
    GENERATORI_ETICHETTE,
    VarianteEtichettaNonDisponibile,
    configurazione_etichetta,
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

        profilo_usa = associazioni_etichette(
            Codice_articolo="TEST00001",
            Tipo_etichetta="usa",
            Sito_internet="www.modello-test.it",
            Url_qrcode="https://modello-test.it/{serial}",
        )
        db.session.add(profilo_usa)
        db.session.commit()
        self.assertIs(
            scegli_generatore_etichetta("TEST00001"),
            GENERATORI_ETICHETTE["usa"],
        )
        _, sito_internet, url_qrcode = configurazione_etichetta("TEST00001")
        self.assertEqual(sito_internet, "www.modello-test.it")
        self.assertEqual(url_qrcode, "https://modello-test.it/{serial}")

        profilo_rivenditore = associazioni_etichette(
            Codice_articolo="TEST00001",
            Tipo_etichetta="standard",
            Sito_internet="www.rivenditore.it",
            Url_qrcode="https://rivenditore.it/{serial}",
        )
        db.session.add(profilo_rivenditore)
        db.session.commit()
        with self.assertRaises(AssociazioneEtichettaAmbigua):
            configurazione_etichetta("TEST00001")
        generatore, sito_internet, url_qrcode = configurazione_etichetta(
            "TEST00001", profilo_rivenditore.id
        )
        self.assertIs(generatore, GENERATORI_ETICHETTE["standard"])
        self.assertEqual(sito_internet, "www.rivenditore.it")
        self.assertEqual(url_qrcode, "https://rivenditore.it/{serial}")

    def test_variante_non_registrata_viene_segnalata(self):
        db.session.add(
            associazioni_etichette(
                Codice_articolo="TEST00001",
                Tipo_etichetta="mancante",
                Sito_internet="www.mancante.it",
                Url_qrcode="https://mancante.it/{serial}",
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

        for sito in ("www.associato.it", "www.rivenditore.it"):
            risposta = client.post(
                "/label-associations",
                data={
                    "azione": "salva",
                    "codice_articolo": "test00001",
                    "tipo_etichetta": "usa",
                    "sito_internet": sito,
                    "url_qrcode": f"https://{sito}/{{serial}}",
                },
            )
            self.assertEqual(risposta.status_code, 302)
        associazioni = associazioni_etichette.query.filter_by(
            Codice_articolo="TEST00001"
        ).all()
        self.assertEqual(len(associazioni), 2)
        self.assertEqual(
            {associazione.Sito_internet for associazione in associazioni},
            {"www.associato.it", "www.rivenditore.it"},
        )
        profilo_da_modificare = associazioni[0]
        risposta = client.get(
            f"/label-associations?modifica={profilo_da_modificare.id}"
        )
        self.assertEqual(risposta.status_code, 200)
        self.assertIn(b"Salva modifiche", risposta.data)
        self.assertIn(
            f'value="{profilo_da_modificare.Sito_internet}"'.encode(),
            risposta.data,
        )

        risposta = client.post(
            "/label-associations",
            data={
                "azione": "salva",
                "associazione_id": profilo_da_modificare.id,
                "codice_articolo": "TEST00001",
                "tipo_etichetta": "standard",
                "sito_internet": "www.profilo-modificato.it",
                "url_qrcode": "https://profilo-modificato.it/{serial}",
            },
        )
        self.assertEqual(risposta.status_code, 302)
        db.session.refresh(profilo_da_modificare)
        self.assertEqual(profilo_da_modificare.Tipo_etichetta, "standard")
        self.assertEqual(
            profilo_da_modificare.Sito_internet,
            "www.profilo-modificato.it",
        )
        self.assertEqual(
            associazioni_etichette.query.filter_by(
                Codice_articolo="TEST00001"
            ).count(),
            2,
        )

        risposta = client.post(
            "/label-associations",
            data={
                "azione": "elimina",
                "associazione_id": profilo_da_modificare.id,
            },
        )
        self.assertEqual(risposta.status_code, 302)
        self.assertEqual(
            associazioni_etichette.query.filter_by(
                Codice_articolo="TEST00001"
            ).count(),
            1,
        )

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
        }

        self.assertEqual(client.post("/articles", data=dati).status_code, 302)
        articolo = db.session.get(articoli, "AB1234567")
        self.assertIsNotNone(articolo)
        self.assertEqual(articolo.Descrizione, "Nuova macchina")
        self.assertEqual(
            associazioni_etichette.query.filter_by(
                Codice_articolo="AB1234567"
            ).count(),
            0,
        )

        dati["descrizione"] = "Macchina aggiornata"
        dati["peso"] = "125"
        self.assertEqual(client.post("/articles", data=dati).status_code, 302)
        self.assertEqual(articolo.Descrizione, "Macchina aggiornata")
        self.assertEqual(articolo.Peso, "125")

    def test_upload_chiede_solo_i_modelli_con_piu_profili(self):
        articolo_univoco = articoli(
            Codice_articolo="SOLO00001",
            Descrizione="Articolo con un solo profilo",
            Voltaggio="400",
            Corrente="2",
            Potenza="200",
            Fase="F 3",
            Frequenza="50",
            Peso="20",
        )
        profilo_bernardi = associazioni_etichette(
            Codice_articolo="TEST00001",
            Tipo_etichetta="standard",
            Sito_internet="www.bernardi.it",
            Url_qrcode="https://bernardi.it/?matricola={serial}",
        )
        profilo_rivenditore = associazioni_etichette(
            Codice_articolo="TEST00001",
            Tipo_etichetta="usa",
            Sito_internet="www.rivenditore.it",
            Url_qrcode="https://rivenditore.it/{serial}",
        )
        profilo_univoco = associazioni_etichette(
            Codice_articolo="SOLO00001",
            Tipo_etichetta="standard",
            Sito_internet="www.bernardi.it",
            Url_qrcode="https://bernardi.it/?matricola={serial}",
        )
        db.session.add_all(
            [
                articolo_univoco,
                profilo_bernardi,
                profilo_rivenditore,
                profilo_univoco,
            ]
        )
        db.session.commit()

        valori_pdf = [
            {"Articolo": "TEST00001", "Matricola": "26000001"},
            {"Articolo": "TEST00001", "Matricola": "26000002"},
            {"Articolo": "SOLO00001", "Matricola": "26000003"},
        ]
        self.app.config["SECRET_KEY"] = "test"
        with TemporaryDirectory() as cartella_upload:
            self.app.config["UPLOAD_FOLDER"] = cartella_upload
            register_routes(self.app, db)
            client = self.app.test_client()

            with (
                patch("routes.reader", return_value=valori_pdf),
                patch(
                    "routes.genera_etichetta",
                    side_effect=lambda *args, **kwargs: Image.new("L", (10, 10), 255),
                ) as genera,
            ):
                risposta = client.post(
                    "/upload",
                    data={"ODP": (BytesIO(b"PDF di test"), "ordine.pdf")},
                )
                self.assertEqual(risposta.status_code, 200)
                self.assertIn(b'name="profilo_TEST00001"', risposta.data)
                self.assertNotIn(b'name="profilo_SOLO00001"', risposta.data)
                genera.assert_not_called()

                corrispondenza = re.search(
                    rb'name="upload_token" value="([^"]+)"',
                    risposta.data,
                )
                self.assertIsNotNone(corrispondenza)
                upload_token = corrispondenza.group(1).decode()
                self.assertTrue((Path(cartella_upload) / upload_token).is_file())

                risposta = client.post(
                    "/upload",
                    data={
                        "upload_token": upload_token,
                        "profilo_TEST00001": str(profilo_rivenditore.id),
                    },
                )
                self.assertEqual(risposta.status_code, 200)
                self.assertEqual(risposta.mimetype, "application/pdf")
                self.assertEqual(
                    [
                        chiamata.kwargs["associazione_id"]
                        for chiamata in genera.call_args_list
                    ],
                    [
                        profilo_rivenditore.id,
                        profilo_rivenditore.id,
                        profilo_univoco.id,
                    ],
                )
                self.assertEqual(
                    genera.call_args_list[0].args[0]["descrizione"],
                    "Articolo di test",
                )
                self.assertFalse((Path(cartella_upload) / upload_token).exists())

    def test_upload_genera_subito_se_ogni_modello_ha_un_solo_profilo(self):
        profilo = associazioni_etichette(
            Codice_articolo="TEST00001",
            Tipo_etichetta="standard",
            Sito_internet="www.bernardi.it",
            Url_qrcode="https://bernardi.it/?matricola={serial}",
        )
        db.session.add(profilo)
        db.session.commit()

        self.app.config["SECRET_KEY"] = "test"
        with TemporaryDirectory() as cartella_upload:
            self.app.config["UPLOAD_FOLDER"] = cartella_upload
            register_routes(self.app, db)
            client = self.app.test_client()
            with (
                patch(
                    "routes.reader",
                    return_value=[
                        {"Articolo": "TEST00001", "Matricola": "26000001"}
                    ],
                ),
                patch(
                    "routes.genera_etichetta",
                    return_value=Image.new("L", (10, 10), 255),
                ) as genera,
            ):
                risposta = client.post(
                    "/upload",
                    data={"ODP": (BytesIO(b"PDF di test"), "ordine.pdf")},
                )

        self.assertEqual(risposta.status_code, 200)
        self.assertEqual(risposta.mimetype, "application/pdf")
        self.assertEqual(genera.call_count, 1)
        self.assertEqual(genera.call_args.kwargs["associazione_id"], profilo.id)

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
                Codice_articolo="TEST00001",
                Tipo_etichetta="usa",
                Sito_internet="www.missbakerusa.com",
                Url_qrcode="https://www.missbakerusa.com/?serial_number={serial}",
            )
        )
        db.session.commit()
        probake = genera_etichetta(dati, config, ["80", "50"], 250)
        self.assertEqual(probake.size, standard.size)


if __name__ == "__main__":
    unittest.main()
