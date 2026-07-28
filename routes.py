import os
import re
import uuid
from datetime import datetime
from io import BytesIO

from flask import flash, make_response, redirect, render_template, request, send_file, url_for
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.utils import secure_filename

from label_service import (
    GENERATORI_ETICHETTE,
    TIPO_ETICHETTA_STANDARD,
    VarianteEtichettaNonDisponibile,
    associazione_predefinita,
    etichette_in_pdf,
    genera_etichetta,
    normalizza_codice_articolo,
)
from models import articoli, associazioni_etichette, parametri
from pdf_reader import ARTICLE_RE, reader


def carica_parametri() -> dict[str, str]:
    return {parametro.Parametro: parametro.Valore for parametro in parametri.query.all()}


def impostazioni_etichetta() -> tuple[list[str], int]:
    valori = carica_parametri()
    dimensioni = str(valori.get("size_label", "80x50")).lower().split("x")
    if len(dimensioni) != 2 or any(float(valore) <= 0 for valore in dimensioni):
        raise ValueError("Il parametro size_label deve avere il formato 80x50.")

    dpi = int(valori.get("DPI_DEFAULT", "250"))
    if dpi <= 0:
        raise ValueError("Il parametro DPI_DEFAULT deve essere maggiore di zero.")

    return dimensioni, dpi


def associazione_da_form(tipo_etichetta: str) -> dict[str, str]:
    predefinita = associazione_predefinita(tipo_etichetta)
    sito_internet = (
        str(request.form.get("sito_internet") or "").strip()
        or predefinita["sito_internet"]
    )
    url_qrcode = (
        str(request.form.get("url_qrcode") or "").strip()
        or predefinita["url_qrcode"]
    )
    if not re.match(r"https?://", url_qrcode, re.IGNORECASE):
        url_qrcode = f"https://{url_qrcode}"
    return {
        "sito_internet": sito_internet,
        "url_qrcode": url_qrcode,
    }


def elenco_articoli_db() -> list[str]:
    return [
        normalizza_codice_articolo(articolo.Codice_articolo)
        for articolo in articoli.query.all()
    ]


def valori_articoli_odp(valori_letti: list[dict]) -> list[dict]:
    codici = {
        normalizza_codice_articolo(valore.get("Articolo"))
        for valore in valori_letti
        if valore.get("Articolo")
    }
    articoli_trovati = {
        normalizza_codice_articolo(articolo.Codice_articolo): articolo
        for articolo in articoli.query.filter(articoli.Codice_articolo.in_(codici)).all()
    }

    risultato = []
    for valore in valori_letti:
        codice = normalizza_codice_articolo(valore.get("Articolo"))
        articolo = articoli_trovati.get(codice)
        if articolo is None:
            continue

        risultato.append(
            {
                "Matricola": str(valore.get("Matricola") or ""),
                "Articolo": codice,
                "Voltaggio": articolo.Voltaggio,
                "Corrente": articolo.Corrente,
                "Potenza": articolo.Potenza,
                "Fase": articolo.Fase,
                "Frequenza": articolo.Frequenza,
                "Peso": articolo.Peso,
            }
        )

    return risultato


def dati_generatore_da_articolo(articolo: dict) -> dict:
    matricola = str(articolo["Matricola"])
    return {
        "matricola": matricola,
        "modello": normalizza_codice_articolo(articolo["Articolo"]),
        "anno": "20" + matricola[:2],
        "voltaggio": str(articolo["Voltaggio"]),
        "corrente": str(articolo["Corrente"]),
        "potenza": str(articolo["Potenza"]),
        "fasi": str(articolo["Fase"]),
        "frequenza": str(articolo["Frequenza"]),
        "peso": str(articolo["Peso"]),
    }


def dati_generatore_da_form() -> dict:
    return {
        "matricola": str(request.form.get("matricola") or "").strip(),
        "modello": normalizza_codice_articolo(request.form.get("modello")),
        "anno": str(request.form.get("anno") or "").strip(),
        "voltaggio": str(request.form.get("voltaggio") or "").strip(),
        "corrente": str(request.form.get("corrente") or "").strip(),
        "potenza": str(request.form.get("potenza") or "").strip(),
        "fasi": str(request.form.get("fasi") or "").strip(),
        "frequenza": str(request.form.get("frequenza") or "").strip(),
        "peso": str(request.form.get("peso") or "").strip(),
    }


def register_routes(app, db):
    @app.route("/")
    def home():
        return render_template("caricamento_automatico.j2")

    @app.route("/upload", methods=["POST"])
    def inserimento_etichette():
        file = request.files.get("ODP")
        if file is None or not file.filename:
            flash("Seleziona un PDF dell'ordine di produzione.", "danger")
            return render_template("caricamento_automatico.j2"), 400

        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)

        try:
            file.save(filepath)
            valori_letti = reader(filepath, known_articles=elenco_articoli_db())

            if not valori_letti or not any(x.get("Articolo") for x in valori_letti):
                raise ValueError("Nessun codice articolo trovato nel PDF.")
            if not any(x.get("Matricola") for x in valori_letti):
                raise ValueError("Nessuna matricola trovata nel PDF.")

            valori_articoli = valori_articoli_odp(valori_letti)
            if not valori_articoli:
                codici = ", ".join(
                    sorted({x.get("Articolo", "") for x in valori_letti if x.get("Articolo")})
                )
                raise ValueError(
                    f"Codice articolo letto dal PDF ma non trovato in anagrafica: {codici}"
                )

            size_mm, dpi = impostazioni_etichetta()
            etichette = [
                genera_etichetta(
                    dati_generatore_da_articolo(articolo), app.config, size_mm, dpi
                )
                for articolo in valori_articoli
            ]
            pdf = etichette_in_pdf(etichette, dpi)
            nome_pdf = f"etichette_{datetime.now():%Y%m%d_%H%M%S}.pdf"
            risposta = make_response(
                send_file(
                    pdf,
                    as_attachment=True,
                    download_name=nome_pdf,
                    mimetype="application/pdf",
                )
            )
            risposta.headers["Cache-Control"] = "no-store"
            return risposta

        except (ValueError, VarianteEtichettaNonDisponibile) as errore:
            flash(str(errore), "danger")
            return render_template("caricamento_automatico.j2"), 400
        except Exception:
            app.logger.exception("Errore durante la generazione automatica")
            flash("Errore durante la generazione delle etichette.", "danger")
            return render_template("caricamento_automatico.j2"), 500
        finally:
            if os.path.isfile(filepath):
                os.remove(filepath)

    @app.route("/manual-upload", methods=["GET", "POST"])
    def inserimento_manuale_etichette():
        if request.method == "GET":
            return render_template("caricamento_manuale.j2")

        dati = dati_generatore_da_form()
        try:
            size_mm, dpi = impostazioni_etichetta()
            etichetta = genera_etichetta(dati, app.config, size_mm, dpi)
            immagine = BytesIO()
            etichetta.save(immagine, format="PNG", dpi=(dpi, dpi))
            immagine.seek(0)

            filename = f"etichetta_{dati['matricola']}_{datetime.now():%Y%m%d_%H%M%S}.png"
            risposta = make_response(
                send_file(
                    immagine,
                    mimetype="image/png",
                    as_attachment=True,
                    download_name=filename,
                )
            )
            risposta.headers["Cache-Control"] = "no-store"
            return risposta
        except (ValueError, VarianteEtichettaNonDisponibile) as errore:
            flash(str(errore), "danger")
            return render_template("caricamento_manuale.j2"), 400
        except Exception:
            app.logger.exception("Errore durante la generazione manuale")
            flash("Errore durante la generazione dell'etichetta.", "danger")
            return render_template("caricamento_manuale.j2"), 500

    @app.route("/label-associations", methods=["GET", "POST"])
    def gestione_associazioni_etichette():
        if request.method == "POST":
            azione = str(request.form.get("azione") or "").strip().lower()
            codice = normalizza_codice_articolo(request.form.get("codice_articolo"))

            try:
                associazione = db.session.get(associazioni_etichette, codice)

                if azione == "elimina":
                    if associazione is None:
                        flash(f"Nessuna associazione trovata per {codice}.", "warning")
                    else:
                        db.session.delete(associazione)
                        db.session.commit()
                        flash(f"Associazione per {codice} eliminata.", "success")
                elif azione == "salva":
                    tipo = str(request.form.get("tipo_etichetta") or "").strip()
                    configurazione = associazione_da_form(tipo)
                    if db.session.get(articoli, codice) is None:
                        flash(f"Articolo {codice} non presente in anagrafica.", "danger")
                    elif tipo not in GENERATORI_ETICHETTE:
                        flash("Variante etichetta non disponibile.", "danger")
                    else:
                        if associazione is None:
                            associazione = associazioni_etichette(
                                Codice_articolo=codice,
                                Tipo_etichetta=tipo,
                                Sito_internet=configurazione["sito_internet"],
                                Url_qrcode=configurazione["url_qrcode"],
                            )
                            db.session.add(associazione)
                        else:
                            associazione.Tipo_etichetta = tipo
                            associazione.Sito_internet = configurazione[
                                "sito_internet"
                            ]
                            associazione.Url_qrcode = configurazione["url_qrcode"]
                        db.session.commit()
                        flash(f"Associazione {codice} → {tipo} salvata.", "success")
                else:
                    flash("Operazione non valida.", "danger")
            except SQLAlchemyError:
                db.session.rollback()
                app.logger.exception("Errore durante il salvataggio dell'associazione")
                flash("Errore durante il salvataggio dell'associazione.", "danger")

            return redirect(url_for("gestione_associazioni_etichette"))

        return render_template(
            "associazioni_etichette.j2",
            articoli=articoli.query.order_by(articoli.Codice_articolo).all(),
            associazioni=associazioni_etichette.query.order_by(
                associazioni_etichette.Codice_articolo
            ).all(),
            varianti=sorted(GENERATORI_ETICHETTE),
            varianti_registrate=set(GENERATORI_ETICHETTE),
        )

    @app.route("/articles", methods=["GET", "POST"])
    def gestione_anagrafiche():
        if request.method == "POST":
            codice = normalizza_codice_articolo(request.form.get("codice_articolo"))
            tipo_etichetta = str(
                request.form.get("tipo_etichetta") or TIPO_ETICHETTA_STANDARD
            ).strip()
            configurazione = associazione_da_form(tipo_etichetta)
            valori = {
                "Descrizione": str(request.form.get("descrizione") or "").strip(),
                "Voltaggio": str(request.form.get("voltaggio") or "").strip(),
                "Corrente": str(request.form.get("corrente") or "").strip(),
                "Potenza": str(request.form.get("potenza") or "").strip(),
                "Fase": str(request.form.get("fase") or "").strip(),
                "Frequenza": str(request.form.get("frequenza") or "").strip(),
                "Peso": str(request.form.get("peso") or "").strip(),
            }

            try:
                if not ARTICLE_RE.fullmatch(codice):
                    raise ValueError(
                        "Il codice articolo deve contenere da 9 a 11 caratteri, "
                        "iniziare con due lettere e contenere almeno un numero."
                    )
                if any(not valore for valore in valori.values()):
                    raise ValueError("Tutti i campi dell'anagrafica sono obbligatori.")
                if tipo_etichetta not in GENERATORI_ETICHETTE:
                    raise ValueError("Tipologia di etichetta non disponibile.")

                articolo = db.session.get(articoli, codice)
                nuovo = articolo is None
                if nuovo:
                    articolo = articoli(Codice_articolo=codice, **valori)
                    db.session.add(articolo)
                else:
                    for campo, valore in valori.items():
                        setattr(articolo, campo, valore)

                associazione = db.session.get(associazioni_etichette, codice)
                if associazione is None:
                    db.session.add(
                        associazioni_etichette(
                            Codice_articolo=codice,
                            Tipo_etichetta=tipo_etichetta,
                            Sito_internet=configurazione["sito_internet"],
                            Url_qrcode=configurazione["url_qrcode"],
                        )
                    )
                else:
                    associazione.Tipo_etichetta = tipo_etichetta
                    associazione.Sito_internet = configurazione["sito_internet"]
                    associazione.Url_qrcode = configurazione["url_qrcode"]

                db.session.commit()
                operazione = "creata" if nuovo else "aggiornata"
                flash(f"Anagrafica {codice} {operazione} correttamente.", "success")
                return redirect(url_for("gestione_anagrafiche", codice=codice))
            except (ValueError, SQLAlchemyError) as errore:
                db.session.rollback()
                flash(str(errore), "danger")

        codice_selezionato = normalizza_codice_articolo(request.args.get("codice"))
        articolo_modifica = (
            db.session.get(articoli, codice_selezionato)
            if codice_selezionato
            else None
        )
        articoli_elenco = articoli.query.order_by(articoli.Codice_articolo).all()
        associazioni_salvate = {
            associazione.Codice_articolo: associazione
            for associazione in associazioni_etichette.query.all()
        }
        associazioni_per_articolo = {}
        for articolo in articoli_elenco:
            associazione = associazioni_salvate.get(articolo.Codice_articolo)
            tipo = (
                associazione.Tipo_etichetta
                if associazione is not None
                else TIPO_ETICHETTA_STANDARD
            )
            predefinita = associazione_predefinita(tipo)
            associazioni_per_articolo[articolo.Codice_articolo] = {
                "tipo_etichetta": tipo,
                "sito_internet": (
                    associazione.Sito_internet
                    if associazione is not None and associazione.Sito_internet
                    else predefinita["sito_internet"]
                ),
                "url_qrcode": (
                    associazione.Url_qrcode
                    if associazione is not None and associazione.Url_qrcode
                    else predefinita["url_qrcode"]
                ),
            }
        configurazione_selezionata = associazioni_per_articolo.get(
            codice_selezionato
        )
        tipo_etichetta_selezionato = (
            configurazione_selezionata["tipo_etichetta"]
            if configurazione_selezionata
            else TIPO_ETICHETTA_STANDARD
        )
        return render_template(
            "anagrafiche.j2",
            articolo_modifica=articolo_modifica,
            articoli_elenco=articoli_elenco,
            associazioni_per_articolo=associazioni_per_articolo,
            tipi_etichetta=sorted(GENERATORI_ETICHETTE),
            tipo_etichetta_selezionato=tipo_etichetta_selezionato,
            sito_internet_selezionato=(
                configurazione_selezionata["sito_internet"]
                if configurazione_selezionata
                else ""
            ),
            url_qrcode_selezionato=(
                configurazione_selezionata["url_qrcode"]
                if configurazione_selezionata
                else ""
            ),
        )

    @app.route("/parametrization", methods=["GET", "POST"])
    def gestione_parametri():
        if request.method == "POST":
            dimensioni = str(request.form.get("dimensioni_etichette") or "").strip()
            dpi = str(request.form.get("dpi") or "").strip()

            try:
                if not re.fullmatch(r"\d+(?:[.,]\d+)?x\d+(?:[.,]\d+)?", dimensioni):
                    raise ValueError("Le dimensioni devono avere il formato 80x50.")
                if int(dpi) <= 0:
                    raise ValueError("I DPI devono essere maggiori di zero.")

                for nome, valore in (("size_label", dimensioni.replace(",", ".")), ("DPI_DEFAULT", dpi)):
                    parametro = parametri.query.filter_by(Parametro=nome).first()
                    if parametro is None:
                        parametro = parametri(
                            id=str(uuid.uuid4()), Parametro=nome, Valore=valore
                        )
                        db.session.add(parametro)
                    else:
                        parametro.Valore = valore

                db.session.commit()
                flash("Parametri aggiornati correttamente.", "success")
                return redirect(url_for("gestione_parametri"))
            except (ValueError, SQLAlchemyError) as errore:
                db.session.rollback()
                flash(str(errore), "danger")

        valori = carica_parametri()
        return render_template(
            "parametrization.j2",
            dimensioni_etichette=valori.get("size_label", "80x50"),
            dpi=valori.get("DPI_DEFAULT", "250"),
        )
