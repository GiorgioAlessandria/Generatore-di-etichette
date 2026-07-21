# LIBRERIE ESTERNE
from flask import render_template, request, send_file, make_response, redirect, url_for, flash
from werkzeug.utils import secure_filename
import os
import datetime
from sqlalchemy.exc import SQLAlchemyError
import uuid
from datetime import datetime
import pandas as pd
from io import BytesIO
try:
    from icecream import ic
except:
    pass
#### USER IMPORT ####
from app import db
from pattern_generator_lissajour import label_generator
from pdf_reader import reader


TIPO_ETICHETTA_STANDARD = "standard"

# Per aggiungere un layout: importare la relativa funzione Python e registrarla qui.
# Tutti i generatori devono accettare gli stessi argomenti di label_generator.
GENERATORI_ETICHETTE = {
    TIPO_ETICHETTA_STANDARD: label_generator,
}


class VarianteEtichettaNonDisponibile(ValueError):
    pass


def normalizza_codice_articolo(codice) -> str:
    return str(codice or "").strip().upper()


def varianti_etichette_disponibili() -> list[str]:
    return sorted(
        nome for nome in GENERATORI_ETICHETTE
        if nome != TIPO_ETICHETTA_STANDARD
    )


def scegli_generatore_etichetta(codice_articolo: str):
    from models import associazioni_etichette

    codice = normalizza_codice_articolo(codice_articolo)
    associazione = db.session.get(associazioni_etichette, codice)

    if associazione is None:
        return GENERATORI_ETICHETTE[TIPO_ETICHETTA_STANDARD]

    generatore = GENERATORI_ETICHETTE.get(associazione.Tipo_etichetta)
    if generatore is None:
        raise VarianteEtichettaNonDisponibile(
            f"La variante '{associazione.Tipo_etichetta}' associata "
            f"all'articolo {codice} non è disponibile."
        )

    return generatore


def elenco_articoli_db() -> list[str]:
    from models import articoli

    out = []

    for x in articoli.query.all():
        parti = str(x).split("_")
        if parti and parti[0]:
            out.append(parti[0].strip().upper())

    return out

def register_routes(app, db):
    def valori_default_etichette_modifica() -> pd.DataFrame:
        from models import parametri
        dict_params = dict()
        for x in parametri.query.all():
            x = str(x).split(",")
            dict_params[x[0]] = x[1]
        parametri = pd.DataFrame([
            dict_params])
        return parametri

    def valori_default_etichette() -> pd.DataFrame:
        from models import parametri
        dict_params = dict()
        for x in parametri.query.all():
            x = str(x).split(",")
            dict_params[x[0]] = x[1]
        parametri = pd.DataFrame([
            dict_params])
        return parametri

    def valori_articoli_odp(dict_in) -> pd.DataFrame:
        from models import articoli
        df_in = pd.DataFrame(dict_in, columns=["Matricola", "Articolo"])
        articoli_in = df_in['Articolo'].drop_duplicates().to_list()
        list_articoli = list()
        for x in articoli.query.all():
            x = str(x).split("_")
            list_articoli.append(x)
        df_articoli_query = pd.DataFrame(
            list_articoli, columns=['Articolo', 'Descrizione', 'Voltaggio', 'Corrente', 'Potenza', 'Fase', 'Frequenza', 'Peso'])
        df_out = pd.merge(df_in, df_articoli_query, on='Articolo', how='inner')
        return df_out

    @app.route("/")
    def home():
        print(app.config['UPLOAD_FOLDER'])
        return render_template("caricamento_automatico.j2")

    @app.route("/upload", methods=["POST"])
    def inserimento_etichette():
        if 'ODP' in request.files:
            filepath = None
            try:
                file = request.files['ODP']
                filename = secure_filename(str(file.filename))
                file.save(os.path.join(
                    app.config['UPLOAD_FOLDER'], str(filename))
                )
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], str(filename))

                known_articles = elenco_articoli_db()
                dict_odp_values = reader(filepath, known_articles = known_articles)

                print("VALORI LETTI DAL PDF:", dict_odp_values)

                if not dict_odp_values or not any(x.get("Articolo") for x in dict_odp_values):
                    flash("Nessun codice articolo trovato nel PDF.", "danger")
                    os.remove(filepath)
                    return render_template("caricamento_automatico.j2"), 400

                if not any(x.get("Matricola") for x in dict_odp_values):
                    flash("Nessuna matricola trovata nel PDF.", "danger")
                    os.remove(filepath)
                    return render_template("caricamento_automatico.j2"), 400

                valori_default = valori_default_etichette()
                df_articoli = valori_articoli_odp(dict_odp_values)

                if df_articoli.empty:
                    codici_letti = ", ".join(
                            sorted({x.get("Articolo", "") for x in dict_odp_values if x.get("Articolo")})
                            )
                    flash(
                            f"Codice articolo letto dal PDF ma non trovato in anagrafica: {codici_letti}",
                            "danger"
                            )
                    os.remove(filepath)
                    return render_template("caricamento_automatico.j2"), 400

                list_label = []
                for _, articolo in df_articoli.iterrows():
                    matricola = str(articolo['Matricola'])
                    modello = str(articolo['Articolo'])
                    anno = "20" + articolo['Matricola'][0:2]
                    voltaggio = str(articolo['Voltaggio'])
                    corrente = str(articolo['Corrente'])
                    potenza = str(articolo['Potenza'])
                    fasi = str(articolo['Fase'])
                    frequenza = str(articolo['Frequenza'])
                    peso = str(articolo['Peso'])
                    size_mm = list(
                        str(valori_default['size_label'][0]).split("x"))
                    dpi = str(valori_default['DPI_DEFAULT'][0])
                    generatore = scegli_generatore_etichetta(modello)
                    label = generatore(
                        matricola,
                        modello,
                        anno,
                        voltaggio,
                        corrente,
                        potenza,
                        fasi,
                        frequenza,
                        peso,
                        "Bernardi srl",
                        "www.bernardi.it",
                        app.config['PRIV_KEY_PATH'],
                        size_mm,
                        dpi,
                        'Arial',
                        'left',
                        app.config['LOGO_PATH'],
                        app.config['CE_PATH'],
                        app.config['MOCA_PATH'],
                        app.config['LOGO_FULL_PATH'],
                        app.config['RAEE_PATH']
                    )
                    list_label.append(label)
                pdf_buf = BytesIO()
                list_label[0].save(
                        pdf_buf,
                        format = "PDF",
                        save_all = True,
                        append_images = list_label[1:]
                        )
                pdf_buf.seek(0)

                nome_pdf = f"etichette_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"

                resp = make_response(send_file(
                        pdf_buf,
                        as_attachment = True,
                        download_name = nome_pdf,
                        mimetype = "application/pdf"
                        ))
                resp.headers["Cache-Control"] = "no-store"
                filepath = os.path.join(
                    app.config['UPLOAD_FOLDER'], str(filename))
                os.remove(filepath)
            except VarianteEtichettaNonDisponibile as e:
                if filepath and os.path.isfile(filepath):
                    os.remove(filepath)
                flash(str(e), "danger")
                return render_template("caricamento_automatico.j2"), 500
            except:
                return render_template("caricamento_automatico.j2")
            return resp

        return "Errore nel caricamento del file"

    @app.route("/manual-upload", methods=["GET", "POST"])
    def inserimento_manuale_etichette():
        val = valori_default_etichette()
        if request.method == "POST":
            matricola = str(request.form.get('matricola'))
            modello = normalizza_codice_articolo(request.form.get('modello'))
            anno = str(request.form.get('anno'))
            voltaggio = str(request.form.get('voltaggio'))
            corrente = str(request.form.get('corrente'))
            potenza = str(request.form.get('potenza'))
            fasi = str(request.form.get('fasi'))
            frequenza = str(request.form.get('frequenza'))
            peso = str(request.form.get('peso'))
            size_mm = list(str(val['size_label'][0]).split("x"))
            dpi = str(val['DPI_DEFAULT'][0])
            try:
                generatore = scegli_generatore_etichetta(modello)
            except VarianteEtichettaNonDisponibile as e:
                flash(str(e), "danger")
                return render_template("caricamento_manuale.j2"), 500

            label = generatore(
                matricola,
                modello,
                anno,
                voltaggio,
                corrente,
                potenza,
                fasi,
                frequenza,
                peso,
                "Bernardi srl",
                "www.bernardi.it",
                app.config['PRIV_KEY_PATH'],
                size_mm,
                dpi,
                'Arial',
                'left',
                app.config['LOGO_PATH'],
                app.config['CE_PATH'],
                app.config['MOCA_PATH'],
                app.config['LOGO_FULL_PATH'],
                app.config['RAEE_PATH']
            )
            buf = BytesIO()
            label.save(buf, format="PNG")
            buf.seek(0)

            filename = f"etichetta_{matricola}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            resp = make_response(send_file(
                    buf,
                    mimetype = "image/png",
                    as_attachment = True,
                    download_name = filename,
                    ))
            resp.headers["Cache-Control"] = "no-store"
            return resp
        else:
            return render_template("caricamento_manuale.j2")

    @app.route("/label-associations", methods=["GET", "POST"])
    def gestione_associazioni_etichette():
        from models import articoli as Articolo
        from models import associazioni_etichette as AssociazioneEtichetta

        if request.method == "POST":
            azione = (request.form.get("azione") or "").strip().lower()
            codice = normalizza_codice_articolo(
                request.form.get("codice_articolo")
            )

            try:
                associazione = db.session.get(AssociazioneEtichetta, codice)

                if azione == "elimina":
                    if associazione is not None:
                        db.session.delete(associazione)
                        db.session.commit()
                        flash(f"Associazione per {codice} eliminata.", "success")
                    else:
                        flash(f"Nessuna associazione trovata per {codice}.", "warning")

                elif azione == "salva":
                    tipo_etichetta = (
                        request.form.get("tipo_etichetta") or ""
                    ).strip()

                    if db.session.get(Articolo, codice) is None:
                        flash(f"Articolo {codice} non presente in anagrafica.", "danger")
                    elif tipo_etichetta not in varianti_etichette_disponibili():
                        flash("Variante etichetta non disponibile.", "danger")
                    else:
                        if associazione is None:
                            associazione = AssociazioneEtichetta(
                                Codice_articolo=codice,
                                Tipo_etichetta=tipo_etichetta
                            )
                            db.session.add(associazione)
                        else:
                            associazione.Tipo_etichetta = tipo_etichetta

                        db.session.commit()
                        flash(
                            f"Associazione {codice} → {tipo_etichetta} salvata.",
                            "success"
                        )
                else:
                    flash("Operazione non valida.", "danger")

            except SQLAlchemyError as e:
                db.session.rollback()
                flash(f"Errore durante il salvataggio: {e}", "danger")

            return redirect(url_for("gestione_associazioni_etichette"))

        articoli_disponibili = Articolo.query.order_by(
            Articolo.Codice_articolo
        ).all()
        associazioni_attive = AssociazioneEtichetta.query.order_by(
            AssociazioneEtichetta.Codice_articolo
        ).all()

        return render_template(
            "associazioni_etichette.j2",
            articoli=articoli_disponibili,
            associazioni=associazioni_attive,
            varianti=varianti_etichette_disponibili(),
            varianti_registrate=set(GENERATORI_ETICHETTE)
        )

    @app.route("/parametrization", methods=["GET", "POST"])
    def parametri():
        from models import parametri as ParametriModel  # se necessario qui
        messaggio = None
        errore = None

        if request.method == "POST":
            dimensioni = (request.form.get(
                "dimensioni_etichette") or "").strip()
            dpi = (request.form.get("dpi") or "").strip()
            aggiornato = False
            try:
                # size_label
                if dimensioni:
                    parametro_dimensioni = ParametriModel.query.filter_by(
                        Parametro="size_label").first()
                    if parametro_dimensioni:
                        parametro_dimensioni.Valore = dimensioni
                    else:
                        db.session.add(ParametriModel(
                            id=str(uuid.uuid4()),
                            Parametro="size_label",
                            Valore=dimensioni
                        ))
                    aggiornato = True
                # DPI_DEFAULT
                if dpi:
                    parametro_dpi = ParametriModel.query.filter_by(
                        Parametro="DPI_DEFAULT").first()
                    if parametro_dpi:
                        parametro_dpi.Valore = dpi
                    else:
                        db.session.add(ParametriModel(
                            id=str(uuid.uuid4()),
                            Parametro="DPI_DEFAULT",
                            Valore=dpi
                        ))
                    aggiornato = True

                if aggiornato:
                    db.session.commit()
                    # usa flash/redirect (PRG) oppure passa messaggio via querystring
                    flash("Parametri aggiornati correttamente.", "success")
                    return redirect(url_for("parametri"))
                else:
                    errore = "Nessun valore valido fornito."

            except SQLAlchemyError as e:
                db.session.rollback()
                errore = f"Errore durante il salvataggio: {str(e)}"

            # In caso di POST senza aggiornamenti o con errore, continua e renderizza sotto.

        # --- GET (e anche POST con errore) ---
        # Ricava i valori correnti con fallback safe
        dimensioni_correnti = ""
        dpi_corrente = ""

        try:
            # deve restituire un df o dict
            valori_correnti = valori_default_etichette_modifica()
            # Se è un DataFrame come nel tuo codice:
            if hasattr(valori_correnti, "columns") and len(getattr(valori_correnti, "index", [])) > 0:
                if "size_label" in valori_correnti.columns:
                    dimensioni_correnti = valori_correnti.at[0, "size_label"]
                if "DPI_DEFAULT" in valori_correnti.columns:
                    dpi_corrente = valori_correnti.at[0, "DPI_DEFAULT"]
            # In alternativa, se fosse un dict:
            elif isinstance(valori_correnti, dict):
                dimensioni_correnti = valori_correnti.get("size_label", "")
                dpi_corrente = valori_correnti.get("DPI_DEFAULT", "")
        except Exception as e:
            import traceback
            traceback.print_exc()
            flash(f"Errore generazione etichette: {e}", "danger")
            return render_template("caricamento_automatico.j2"), 500

        # Se hai usato flash per i messaggi, puoi non passare messaggio/errore qui.
        return render_template(
            "parametrization.j2",
            dimensioni_etichette=dimensioni_correnti,
            dpi=dpi_corrente,
            messaggio=messaggio,
            errore=errore
        )
