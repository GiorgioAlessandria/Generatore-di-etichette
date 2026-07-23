import tomllib

from flask import Flask
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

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

    register_routes(app, db)
    Migrate(app, db)
    return app
