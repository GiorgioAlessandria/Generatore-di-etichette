# Percorsi da impostare
from flask import render_template, request, send_from_directory
from models import modello_db

import os
import datetime
from datetime import datetime
try:
    from icecream import ic
except:
    pass
# reparti = list(Reparto.query.all())


def register_routes(app, db):
    @app.route("/da sostituire")
    def da_sostituire():
        return render_template()
