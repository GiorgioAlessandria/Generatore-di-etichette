from pathlib import Path

from app import create_app


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
UPLOAD_DIR = BASE_DIR / "flask_file_upload"
UPLOAD_DIR.mkdir(exist_ok=True)

app = create_app(
    {
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(BASE_DIR / 'db' / 'db_elenco.db').as_posix()}",
        "UPLOAD_FOLDER": str(UPLOAD_DIR),
        "LOGO_PATH": str(STATIC_DIR / "logo Bernardi B.png"),
        "CE_PATH": str(STATIC_DIR / "CE_certificazione.png"),
        "MOCA_PATH": str(STATIC_DIR / "Moca_food_safe_certificazione.png"),
        "LOGO_FULL_PATH": str(STATIC_DIR / "logo bernardi intero.png"),
        "RAEE_PATH": str(STATIC_DIR / "Raee_certificazione.svg"),
        "PROBAKE_PATH": str(STATIC_DIR / "logo_probake.png"),
        "PRIV_KEY_PATH": str(STATIC_DIR / "ed25519_private.pem"),
    }
)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
