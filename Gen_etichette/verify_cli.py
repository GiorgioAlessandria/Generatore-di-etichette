import argparse
import base64

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives import serialization


def b64u_decode(s: str) -> bytes:
    pad = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode(s +

                                    pad)


def load_pub(path: str) -> Ed25519PublicKey:
    with open(path, "rb") as f:
        return serialization.load_pem_public_key(f.read())


def parse_payload(s: str):
    # Formato: LMK1|ALG=ED25519|SN=...|SIG=...
    parts = s.strip().split("|")
    if len(parts) < 4 or parts[0] != "LMK1":
        raise ValueError("Formato payload non valido")
    kv = dict(p.split("=", 1) for p in parts[1:])
    return kv["ALG"], kv["SN"], kv["SIG"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--payload", required=True, help="Testo letto dal QR")

    ap.add_argument("--pub", required=True,
                    help="Chiave pubblica ed25519 (PEM)")
    args = ap.parse_args()

    alg, sn, sig_b64u = parse_payload(args.payload)
    if alg.upper() != "ED25519":
        print("Algoritmo non supportato:", alg)
        raise SystemExit(1)

    pub = load_pub(args.pub)
    sig = b64u_decode(sig_b64u)

    try:
        pub.verify(sig, sn.encode("utf-8"))
        print(f"✅ Autentico – SN={sn}")
    except Exception:
        print("⚠️ Firma NON valida")
