import unittest

from flask import Flask

from app import db
from models import articoli, associazioni_etichette
from routes import (
    GENERATORI_ETICHETTE,
    VarianteEtichettaNonDisponibile,
    register_routes,
    scegli_generatore_etichetta,
)


class LabelSelectionTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SECRET_KEY="test",
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
        )
        db.init_app(self.app)
        register_routes(self.app, db)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        db.session.add(articoli(
            Codice_articolo="TEST00001",
            Descrizione="Articolo di test",
            Voltaggio="230",
            Corrente="1",
            Potenza="100",
            Fase="F 1",
            Frequenza="50",
            Peso="10",
        ))
        db.session.commit()

    def tearDown(self):
        GENERATORI_ETICHETTE.pop("dedicata", None)
        GENERATORI_ETICHETTE.pop("dedicata_2", None)
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_fallback_standard_senza_associazione(self):
        self.assertIs(
            scegli_generatore_etichetta(" test00001 "),
            GENERATORI_ETICHETTE["standard"],
        )

    def test_seleziona_variante_registrata(self):
        generatore_dedicato = lambda *args: args
        GENERATORI_ETICHETTE["dedicata"] = generatore_dedicato
        db.session.add(associazioni_etichette(
            Codice_articolo="TEST00001",
            Tipo_etichetta="dedicata",
        ))
        db.session.commit()

        self.assertIs(
            scegli_generatore_etichetta("TEST00001"),
            generatore_dedicato,
        )

    def test_variante_mancante_blocca_la_generazione(self):
        db.session.add(associazioni_etichette(
            Codice_articolo="TEST00001",
            Tipo_etichetta="non_disponibile",
        ))
        db.session.commit()

        with self.assertRaises(VarianteEtichettaNonDisponibile):
            scegli_generatore_etichetta("TEST00001")

    def test_pagina_crea_aggiorna_ed_elimina_associazione(self):
        GENERATORI_ETICHETTE["dedicata"] = lambda *args: args
        GENERATORI_ETICHETTE["dedicata_2"] = lambda *args: args
        client = self.app.test_client()
        self.assertEqual(client.get("/label-associations").status_code, 200)

        response = client.post("/label-associations", data={
            "azione": "salva",
            "codice_articolo": "test00001",
            "tipo_etichetta": "dedicata",
        })
        self.assertEqual(response.status_code, 302)
        associazione = db.session.get(associazioni_etichette, "TEST00001")
        self.assertEqual(associazione.Tipo_etichetta, "dedicata")

        client.post("/label-associations", data={
            "azione": "salva",
            "codice_articolo": "TEST00001",
            "tipo_etichetta": "dedicata_2",
        })
        self.assertEqual(associazione.Tipo_etichetta, "dedicata_2")

        client.post("/label-associations", data={
            "azione": "elimina",
            "codice_articolo": "TEST00001",
        })
        self.assertIsNone(
            db.session.get(associazioni_etichette, "TEST00001")
        )


if __name__ == "__main__":
    unittest.main()
