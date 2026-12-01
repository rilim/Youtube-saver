"""Įmonių tinkluose šifruotas srautas dažnai tikrinamas įmonės sertifikatu, kurio nėra
standartiniame (certifi) sąraše -> „CERTIFICATE_VERIFY_FAILED“. Čia sujungiame certifi
ir Windows sertifikatų saugyklą į vieną failą ir liepiame visiems komponentams jį naudoti."""
import os
import ssl
from pathlib import Path

import certifi

BUNDLE = Path(__file__).resolve().parent / "tmp_ca_bundle.pem"


def apply():
    parts = [Path(certifi.where()).read_text("utf-8")]
    if hasattr(ssl, "enum_certificates"):  # tik Windows
        for store in ("ROOT", "CA"):
            try:
                for cert, enc, _trust in ssl.enum_certificates(store):
                    if enc == "x509_asn":
                        parts.append(ssl.DER_cert_to_PEM_cert(cert))
            except OSError:
                pass
    BUNDLE.write_text("\n".join(parts), "utf-8")
    path = str(BUNDLE)
    certifi.where = lambda: path  # yt-dlp (urllib, requests, curl-cffi) kviečia certifi.where()
    os.environ["SSL_CERT_FILE"] = path
    os.environ["REQUESTS_CA_BUNDLE"] = path
    os.environ["CURL_CA_BUNDLE"] = path
