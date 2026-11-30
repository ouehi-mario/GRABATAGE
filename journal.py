"""Journal des opérations (ajout, validation, téléchargement, lecture de QR...).

Gardé dans `cache/journal.json` pour alimenter le tableau de bord. Seules les
200 dernières opérations sont conservées.
"""
import json
from datetime import datetime
from pathlib import Path

FICHIER = Path(__file__).parent / "cache" / "journal.json"
TAILLE_MAX = 200

# type d'opération -> (libellé, icône Material)
TYPES = {
    "ajout": ("Document ajouté", ":material/upload_file:"),
    "validation": ("PDF modifié créé", ":material/task_alt:"),
    "telechargement": ("PDF téléchargé", ":material/download:"),
    "superposition": ("QR code superposé", ":material/layers:"),
    "lecture": ("QR codes lus", ":material/qr_code_scanner:"),
    "generation": ("QR code généré", ":material/qr_code_2:"),
    "annulation": ("Modifications annulées", ":material/undo:"),
    "suppression": ("Document retiré du cache", ":material/delete:"),
    "parametres": ("Paramètres modifiés", ":material/settings:"),
}


def lire(n=None):
    """Opérations de la plus récente à la plus ancienne."""
    try:
        entrees = json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        entrees = []
    entrees = list(reversed(entrees))
    return entrees[:n] if n else entrees


def ajouter(type_, document="", detail=""):
    entrees = list(reversed(lire()))
    entrees.append({"date": datetime.now().strftime("%d/%m/%Y %H:%M"), "type": type_,
                    "document": document, "detail": detail})
    FICHIER.parent.mkdir(exist_ok=True)
    FICHIER.write_text(json.dumps(entrees[-TAILLE_MAX:], ensure_ascii=False, indent=1),
                       encoding="utf-8")


def vider():
    FICHIER.unlink(missing_ok=True)
