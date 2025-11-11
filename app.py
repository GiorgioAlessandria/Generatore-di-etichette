import tomllib
from flask_sqlalchemy import SQLAlchemy
from flask import Flask, request, render_template
from flask_migrate import Migrate
import pandas as pd
try:
    from icecream import ic
except:
    pass
db = SQLAlchemy()


def create_app() -> Flask:
    # create and configure the app
    app = Flask(__name__, instance_relative_config=True,
                template_folder='flaskr/templates')
    app.config.from_file("config.toml",
                         load=tomllib.load, text=False)
    db.init_app(app)

    with app.app_context():
        db.create_all()
    from flaskr.routes import register_routes
    register_routes(app, db)
    migrate = Migrate(app, db)
    return app
