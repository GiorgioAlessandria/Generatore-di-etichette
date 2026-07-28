# MODELLO DATABASE
from app import db


class articoli(db.Model):
    __tablename__ = "Articoli"
    Codice_articolo = db.Column(db.String(255), nullable=False,
                                unique=True, primary_key=True)
    Descrizione = db.Column(db.String(255), nullable=False)
    Voltaggio = db.Column(db.String(255), nullable=False)
    Corrente = db.Column(db.String(255), nullable=False)
    Potenza = db.Column(db.String(255), nullable=False)
    Fase = db.Column(db.String(255), nullable=False)
    Frequenza = db.Column(db.String(255), nullable=False)
    Peso = db.Column(db.String(255), nullable=False)

    def __repr__(self) -> str:
        return f"{self.Codice_articolo}_{self.Descrizione}_{self.Voltaggio}_{self.Corrente}_{self.Potenza}_{self.Fase}_{self.Frequenza}_{self.Peso}"


class parametri(db.Model):
    __tablename__ = "Parametri"
    Parametro = db.Column(db.String(255), nullable=False)
    Valore = db.Column(db.String(255), nullable=False)
    id = db.Column(db.String(255), nullable=False, primary_key=True)

    def __repr__(self) -> str:
        return f"{self.Parametro},{self.Valore}"


class associazioni_etichette(db.Model):
    __tablename__ = "ProfiliEtichetta"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    Codice_articolo = db.Column(
        db.String(255),
        db.ForeignKey("Articoli.Codice_articolo"),
        index=True,
        nullable=False,
    )
    Tipo_etichetta = db.Column(db.String(100), nullable=False)
    Sito_internet = db.Column(db.String(255), nullable=False)
    Url_qrcode = db.Column(db.String(500), nullable=False)

    def __repr__(self) -> str:
        return (
            f"{self.id},{self.Codice_articolo},{self.Tipo_etichetta},"
            f"{self.Sito_internet},{self.Url_qrcode}"
        )
