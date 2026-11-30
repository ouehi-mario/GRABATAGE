"""Paramètres de l'application, modifiables depuis la page « Intégrations et paramètres ».

Gardés dans `cache/parametres.json`. Aucune clé d'API ni secret n'est nécessaire :
tous les traitements (lecture PDF, QR code, OCR) tournent sur ce poste.
"""
import json
from pathlib import Path

FICHIER = Path(__file__).parent / "cache" / "parametres.json"

DEFAUTS = {
    "ocr_actif": True,       # lire le texte des images collées dans les PDF
    "ocr_confiance": 0.8,    # confiance minimale d'un texte lu par OCR (0 à 1)
    "qr_dpi": 200,           # résolution de rendu des pages pour lire les QR codes
}


def charger():
    try:
        valeurs = json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        valeurs = {}
    return {**DEFAUTS, **{k: v for k, v in valeurs.items() if k in DEFAUTS}}


def sauver(valeurs):
    FICHIER.parent.mkdir(exist_ok=True)
    FICHIER.write_text(json.dumps({k: valeurs[k] for k in DEFAUTS if k in valeurs},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
