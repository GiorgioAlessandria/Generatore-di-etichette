import tomllib

from flask import Flask
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text

db = SQLAlchemy()


def create_app(config_override: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True, template_folder="templates")
    app.config.from_file("config.toml", load=tomllib.load, text=False)
    if config_override:
        app.config.update(config_override)
    db.init_app(app)

    import models  # noqa: F401 - registra tutti i modelli SQLAlchemy
    from routes import register_routes

    with app.app_context():
        db.create_all()
        if db.engine.dialect.name == "sqlite":
            tabelle = set(inspect(db.engine).get_table_names())
            if "AssociazioniEtichette" in tabelle:
                colonne = {
                    colonna["name"]
                    for colonna in inspect(db.engine).get_columns(
                        "AssociazioniEtichette"
                    )
                }
                sito_predefinito = (
                    """CASE WHEN "Tipo_etichetta" = 'usa' """
                    """THEN 'www.missbakerusa.com' """
                    """ELSE 'www.bernardi.it' END"""
                )
                qr_predefinito = (
                    """CASE WHEN "Tipo_etichetta" = 'usa' """
                    """THEN 'https://www.missbakerusa.com/?serial_number={serial}' """
                    """ELSE 'https://bernardi.it/?matricola={serial}' END"""
                )
                sito = (
                    f"""COALESCE(NULLIF(TRIM("Sito_internet"), ''), """
                    f"{sito_predefinito})"
                    if "Sito_internet" in colonne
                    else sito_predefinito
                )
                qr = (
                    f"""COALESCE(NULLIF(TRIM("Url_qrcode"), ''), """
                    f"{qr_predefinito})"
                    if "Url_qrcode" in colonne
                    else qr_predefinito
                )
                profili_presenti = db.session.execute(
                    text('SELECT COUNT(*) FROM "ProfiliEtichetta"')
                ).scalar_one()
                if profili_presenti == 0:
                    db.session.execute(
                        text(
                            'INSERT INTO "ProfiliEtichetta" '
                            '("Codice_articolo", "Tipo_etichetta", '
                            '"Sito_internet", "Url_qrcode") '
                            f'SELECT "Codice_articolo", "Tipo_etichetta", '
                            f"{sito}, {qr} FROM \"AssociazioniEtichette\""
                        )
                    )
                if "AssociazioniEtichetteLegacy" not in tabelle:
                    db.session.execute(
                        text(
                            'ALTER TABLE "AssociazioniEtichette" '
                            'RENAME TO "AssociazioniEtichetteLegacy"'
                        )
                    )
            db.session.commit()

    register_routes(app, db)
    Migrate(app, db)
    return app
