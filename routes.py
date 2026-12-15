import os
import re
import uuid
from datetime import datetime
from io import BytesIO
from secrets import token_urlsafe

from flask import flash, make_response, redirect, render_template, request, send_file, session, url_for
from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError

from label_service import (
    GENERATORI_ETICHETTE,
    VarianteEtichettaNonDisponibile,
    associazione_predefinita,
    etichette_in_pdf,
    genera_etichetta,
    normalizza_codice_articolo,
)
from models import articoli, associazioni_etichette, parametri
from pattern_generator_simply_bread import CODICE_SIMPLY_BREAD, DESTINAZIONI_SIMPLY_BREAD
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


def profili_etichette():
    return associazioni_etichette.query.order_by(
        associazioni_etichette.Codice_articolo,
        associazioni_etichette.id,
    ).all()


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
                "Descrizione": articolo.Descrizione,
                "Descrizione_pdf": valore.get("Descrizione") or "",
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
        "descrizione": str(articolo["Descrizione"]),
        "descrizione_pdf": articolo.get("Descrizione_pdf", ""),
        "anno": "20" + matricola[:2],
        "voltaggio": str(articolo["Voltaggio"]),
        "corrente": str(articolo["Corrente"]),
        "potenza": str(articolo["Potenza"]),
        "fasi": str(articolo["Fase"]),
        "frequenza": str(articolo["Frequenza"]),
        "peso": str(articolo["Peso"]),
    }


def dati_generatore_da_form() -> dict:
    modello = normalizza_codice_articolo(request.form.get("modello"))
    articolo = articoli.query.filter_by(Codice_articolo=modello).first()
    if modello == CODICE_SIMPLY_BREAD:
        return {
            "matricola": str(request.form.get("matricola") or "").strip(),
            "modello": modello,
            "descrizione": articolo.Descrizione if articolo else None,
            "peso": articolo.Peso if articolo else None,
            "destinazione": request.form.get("destinazione"),
            "associazione_id": None,
        }
    return {
        "matricola": str(request.form.get("matricola") or "").strip(),
        "modello": modello,
        "descrizione": articolo.Descrizione if articolo else modello,
        "anno": str(request.form.get("anno") or "").strip(),
        "voltaggio": str(request.form.get("voltaggio") or "").strip(),
        "corrente": str(request.form.get("corrente") or "").strip(),
        "potenza": str(request.form.get("potenza") or "").strip(),
        "fasi": str(request.form.get("fasi") or "").strip(),
        "frequenza": str(request.form.get("frequenza") or "").strip(),
        "peso": str(request.form.get("peso") or "").strip(),
        "associazione_id": str(request.form.get("associazione_id") or "").strip(),
    }


def register_routes(app, db):
    def pagina_caricamento_automatico(
        upload_token=None,
        modelli_ambigui=None,
        scelte_profili=None,
        contiene_simply_bread=False,
        destinazione=None,
    ):
        return render_template(
            "caricamento_automatico.j2",
            upload_token=upload_token,
            modelli_ambigui=modelli_ambigui or {},
            scelte_profili=scelte_profili or {},
            codice_simply_bread=CODICE_SIMPLY_BREAD,
            destinazioni=DESTINAZIONI_SIMPLY_BREAD if contiene_simply_bread else {},
            destinazione=destinazione,
        )

    def pagina_caricamento_manuale(dati_simply=None):
        dati_simply = dati_simply or {}
        return render_template(
            "caricamento_manuale.j2",
            associazioni=profili_etichette(),
            codice_simply_bread=CODICE_SIMPLY_BREAD,
            destinazioni=DESTINAZIONI_SIMPLY_BREAD,
            destinazione=dati_simply.get("destinazione"),
            dati_simply=dati_simply,
        )

    @app.route("/")
    def home():
        return pagina_caricamento_automatico()

    @app.route("/upload", methods=["POST"])
    def inserimento_etichette():
        upload_token = str(request.form.get("upload_token") or "").strip()
        filepath = None
        conserva_upload = False

        try:
            if upload_token:
                if not re.fullmatch(r"[0-9a-f]{32}\.pdf", upload_token):
                    raise ValueError("Riferimento al PDF non valido.")
                filepath = os.path.join(app.config["UPLOAD_FOLDER"], upload_token)
                if request.form.get("azione") == "annulla":
                    flash("Generazione annullata.", "info")
                    return redirect(url_for("home"))
                if not os.path.isfile(filepath):
                    raise ValueError(
                        "Il PDF temporaneo non è più disponibile: caricalo nuovamente."
                    )
            else:
                file = request.files.get("ODP")
                if file is None or not file.filename:
                    raise ValueError("Seleziona un PDF dell'ordine di produzione.")
                os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
                upload_token = f"{uuid.uuid4().hex}.pdf"
                filepath = os.path.join(app.config["UPLOAD_FOLDER"], upload_token)
                file.save(filepath)

            valori_letti = reader(
                filepath,
                known_articles=elenco_articoli_db(),
                articolo_matricola_breve=CODICE_SIMPLY_BREAD,
            )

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

            codici_modello = sorted(
                {articolo["Articolo"] for articolo in valori_articoli} - {CODICE_SIMPLY_BREAD}
            )
            contiene_simply_bread = any(
                articolo["Articolo"] == CODICE_SIMPLY_BREAD for articolo in valori_articoli
            )
            ha_scelta = bool(request.form.get("upload_token"))
            destinazione = request.form.get("destinazione") if ha_scelta else None
            profili_per_modello = {codice: [] for codice in codici_modello}
            profili_trovati = (
                associazioni_etichette.query.filter(
                    associazioni_etichette.Codice_articolo.in_(codici_modello)
                )
                .order_by(
                    associazioni_etichette.Codice_articolo,
                    associazioni_etichette.id,
                )
                .all()
            )
            for profilo in profili_trovati:
                profili_per_modello[profilo.Codice_articolo].append(profilo)

            modelli_ambigui = {
                codice: profili
                for codice, profili in profili_per_modello.items()
                if len(profili) > 1
            }
            scelte_profili = {}
            for codice, profili in modelli_ambigui.items():
                valore = str(request.form.get(f"profilo_{codice}") or "").strip()
                if not valore:
                    continue
                try:
                    profilo_id = int(valore)
                except ValueError as errore:
                    raise ValueError(
                        f"Il profilo selezionato per {codice} non è valido."
                    ) from errore
                if not any(profilo.id == profilo_id for profilo in profili):
                    raise ValueError(
                        f"Il profilo selezionato non appartiene al modello {codice}."
                    )
                scelte_profili[codice] = profilo_id

            modelli_senza_scelta = set(modelli_ambigui) - set(scelte_profili)
            manca_destinazione = (
                contiene_simply_bread and destinazione not in DESTINAZIONI_SIMPLY_BREAD
            )
            if modelli_senza_scelta or manca_destinazione:
                if ha_scelta:
                    flash(
                        "Completa le scelte indicate prima di generare le etichette.",
                        "warning",
                    )
                conserva_upload = True
                return pagina_caricamento_automatico(
                    upload_token=upload_token,
                    modelli_ambigui=modelli_ambigui,
                    scelte_profili=scelte_profili,
                    contiene_simply_bread=contiene_simply_bread,
                    destinazione=destinazione,
                )

            profilo_scelto_per_modello = {
                codice: (
                    scelte_profili[codice]
                    if len(profili) > 1
                    else profili[0].id if profili else None
                )
                for codice, profili in profili_per_modello.items()
            }

            size_mm, dpi = impostazioni_etichetta()
            etichette = []
            for articolo in valori_articoli:
                dati = dati_generatore_da_articolo(articolo)
                if dati["modello"] == CODICE_SIMPLY_BREAD:
                    dati["destinazione"] = destinazione
                etichette.append(
                    genera_etichetta(
                        dati,
                        app.config,
                        size_mm,
                        dpi,
                        associazione_id=profilo_scelto_per_modello.get(dati["modello"]),
                    )
                )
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
            return pagina_caricamento_automatico(), 400
        except Exception:
            app.logger.exception("Errore durante la generazione automatica")
            flash("Errore durante la generazione delle etichette.", "danger")
            return pagina_caricamento_automatico(), 500
        finally:
            if (
                filepath is not None
                and not conserva_upload
                and os.path.isfile(filepath)
            ):
                os.remove(filepath)

    @app.route("/manual-upload", methods=["GET", "POST"])
    def inserimento_manuale_etichette():
        if request.method == "GET":
            return pagina_caricamento_manuale()

        dati = dati_generatore_da_form()
        try:
            size_mm, dpi = impostazioni_etichetta()
            etichetta = genera_etichetta(
                dati,
                app.config,
                size_mm,
                dpi,
                associazione_id=dati["associazione_id"] or None,
            )
            formato = str(request.form.get("formato") or "png").lower()
            if formato == "pdf":
                documento = etichette_in_pdf([etichetta], dpi)
                mimetype = "application/pdf"
            elif formato == "png":
                documento = BytesIO()
                etichetta.save(documento, format="PNG", dpi=(dpi, dpi))
                documento.seek(0)
                mimetype = "image/png"
            else:
                raise ValueError("Formato etichetta non valido: scegli PDF o PNG.")

            filename = f"etichetta_{dati['matricola']}_{datetime.now():%Y%m%d_%H%M%S}.{formato}"
            risposta = make_response(
                send_file(
                    documento,
                    mimetype=mimetype,
                    as_attachment=formato == "png",
                    download_name=filename,
                )
            )
            risposta.headers["Cache-Control"] = "no-store"
            return risposta
        except (ValueError, VarianteEtichettaNonDisponibile) as errore:
            flash(str(errore), "danger")
            dati_simply = dati if dati["modello"] == CODICE_SIMPLY_BREAD else None
            return pagina_caricamento_manuale(dati_simply), 400
        except Exception:
            app.logger.exception("Errore durante la generazione manuale")
            flash("Errore durante la generazione dell'etichetta.", "danger")
            return pagina_caricamento_manuale(), 500

    @app.route("/label-associations", methods=["GET", "POST"])
    def gestione_associazioni_etichette():
        if request.method == "POST":
            azione = str(request.form.get("azione") or "").strip().lower()
            codice = normalizza_codice_articolo(request.form.get("codice_articolo"))

            try:
                if azione == "elimina":
                    associazione_id = int(request.form.get("associazione_id") or 0)
                    associazione = db.session.get(
                        associazioni_etichette, associazione_id
                    )
                    if associazione is None:
                        flash("Profilo etichetta non trovato.", "warning")
                    else:
                        sito_internet = associazione.Sito_internet
                        db.session.delete(associazione)
                        db.session.commit()
                        flash(
                            f"Profilo {sito_internet} eliminato.",
                            "success",
                        )
                elif azione == "salva":
                    if codice == CODICE_SIMPLY_BREAD:
                        raise ValueError(
                            f"L'articolo {codice} usa il layout Simply Bread dedicato."
                        )
                    associazione_id = str(
                        request.form.get("associazione_id") or ""
                    ).strip()
                    associazione = None
                    if associazione_id:
                        associazione = db.session.get(
                            associazioni_etichette, int(associazione_id)
                        )
                        if associazione is None:
                            raise ValueError("Profilo etichetta non trovato.")
                        if associazione.Codice_articolo != codice:
                            raise ValueError(
                                "Il profilo non appartiene al modello selezionato."
                            )

                    tipo = str(request.form.get("tipo_etichetta") or "").strip()
                    configurazione = associazione_da_form(tipo)
                    if db.session.get(articoli, codice) is None:
                        flash(
                            f"Articolo {codice} non presente in anagrafica.",
                            "danger",
                        )
                    elif tipo not in GENERATORI_ETICHETTE:
                        flash("Variante etichetta non disponibile.", "danger")
                    else:
                        duplicato = associazioni_etichette.query.filter_by(
                            Codice_articolo=codice,
                            Tipo_etichetta=tipo,
                            Sito_internet=configurazione["sito_internet"],
                            Url_qrcode=configurazione["url_qrcode"],
                        )
                        if associazione is not None:
                            duplicato = duplicato.filter(
                                associazioni_etichette.id != associazione.id
                            )
                        duplicato = duplicato.first()
                        if duplicato is not None:
                            raise ValueError(
                                "Esiste già un profilo identico per questo modello."
                            )
                        if associazione is None:
                            associazione = associazioni_etichette(
                                Codice_articolo=codice
                            )
                            db.session.add(associazione)
                        associazione.Tipo_etichetta = tipo
                        associazione.Sito_internet = configurazione[
                            "sito_internet"
                        ]
                        associazione.Url_qrcode = configurazione["url_qrcode"]
                        db.session.commit()
                        flash(
                            f"Profilo {codice} → "
                            f"{configurazione['sito_internet']} salvato.",
                            "success",
                        )
                else:
                    flash("Operazione non valida.", "danger")
            except (TypeError, ValueError, SQLAlchemyError) as errore:
                db.session.rollback()
                if isinstance(errore, SQLAlchemyError):
                    app.logger.exception(
                        "Errore durante il salvataggio dell'associazione"
                    )
                    flash(
                        "Errore durante il salvataggio dell'associazione.",
                        "danger",
                    )
                else:
                    flash(str(errore), "danger")

            return redirect(url_for("gestione_associazioni_etichette"))

        profilo_id = request.args.get("modifica", type=int)
        profilo_modifica = (
            db.session.get(associazioni_etichette, profilo_id)
            if profilo_id
            else None
        )
        return render_template(
            "associazioni_etichette.j2",
            articoli=articoli.query.order_by(articoli.Codice_articolo).all(),
            associazioni=associazioni_etichette.query.order_by(
                associazioni_etichette.Codice_articolo,
                associazioni_etichette.id,
            ).all(),
            varianti=sorted(GENERATORI_ETICHETTE),
            varianti_registrate=set(GENERATORI_ETICHETTE),
            codice_selezionato=normalizza_codice_articolo(
                profilo_modifica.Codice_articolo
                if profilo_modifica
                else request.args.get("codice")
            ),
            profilo_modifica=profilo_modifica,
        )

    @app.route("/articles", methods=["GET", "POST"])
    def gestione_anagrafiche():
        if request.method == "POST":
            codice = normalizza_codice_articolo(request.form.get("codice_articolo"))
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

                articolo = db.session.get(articoli, codice)
                nuovo = articolo is None
                if nuovo:
                    articolo = articoli(Codice_articolo=codice, **valori)
                    db.session.add(articolo)
                else:
                    for campo, valore in valori.items():
                        setattr(articolo, campo, valore)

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
        associazioni_per_articolo = {}
        for associazione in profili_etichette():
            associazioni_per_articolo.setdefault(
                associazione.Codice_articolo, []
            ).append(associazione)

        codice_elimina = request.args.get("elimina")
        articolo_elimina = db.session.get(articoli, codice_elimina) if codice_elimina else None
        token_elimina = None
        if articolo_elimina is not None:
            token_elimina = token_urlsafe(24)
            session["eliminazione_anagrafica"] = [codice_elimina, token_elimina]
        else:
            session.pop("eliminazione_anagrafica", None)

        return render_template(
            "anagrafiche.j2",
            articolo_modifica=articolo_modifica,
            articoli_elenco=articoli_elenco,
            associazioni_per_articolo=associazioni_per_articolo,
            articolo_elimina=articolo_elimina,
            token_elimina=token_elimina,
        )

    @app.post("/articles/delete")
    def elimina_anagrafica():
        codice = request.form.get("codice_articolo")
        token = request.form.get("token_elimina")
        if not token or session.get("eliminazione_anagrafica") != [codice, token]:
            flash("Riapri la conferma per eliminare l'anagrafica.", "warning")
            return redirect(url_for("gestione_anagrafiche"))

        session.pop("eliminazione_anagrafica")
        try:
            db.session.execute(
                delete(associazioni_etichette).where(associazioni_etichette.Codice_articolo == codice)
            )
            risultato = db.session.execute(
                delete(articoli).where(articoli.Codice_articolo == codice)
            )
            if risultato.rowcount:
                db.session.commit()
                flash(f"Anagrafica {codice} eliminata.", "success")
            else:
                db.session.rollback()
                flash(f"Anagrafica {codice} non trovata.", "warning")
        except SQLAlchemyError:
            db.session.rollback()
            app.logger.exception("Errore durante l'eliminazione dell'anagrafica %s", codice)
            flash(f"Impossibile eliminare l'anagrafica {codice}.", "danger")
        return redirect(url_for("gestione_anagrafiche"))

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
