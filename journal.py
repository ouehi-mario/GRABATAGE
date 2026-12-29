"""Journal des opérations (ajout, validation, modification de champ, téléchargement...).

Gardé dans `cache/journal.json` : il alimente le tableau de bord (dernières opérations) et
la page « Historique » (toutes les opérations, avec la personne qui les a faites et, pour
une modification de champ, la valeur avant et après). Seules les TAILLE_MAX dernières
opérations sont conservées.
"""
import json
from datetime import datetime
from pathlib import Path

FICHIER = Path(__file__).parent / "cache" / "journal.json"
TAILLE_MAX = 5000
FORMAT_DATE = "%d/%m/%Y %H:%M:%S"
NON_IDENTIFIE = "Non identifié"

# type d'opération -> (libellé, icône Material)
TYPES = {
    "ajout": ("Document ajouté", ":material/upload_file:"),
    "modification": ("Champ modifié", ":material/edit:"),
    "calcul": ("Champ recalculé", ":material/calculate:"),
    "validation": ("PDF modifié créé", ":material/task_alt:"),
    "telechargement": ("PDF téléchargé", ":material/download:"),
    "superposition": ("QR code superposé", ":material/layers:"),
    "lecture": ("QR codes lus", ":material/qr_code_scanner:"),
    "generation": ("QR code généré", ":material/qr_code_2:"),
    "annulation": ("Modifications annulées", ":material/undo:"),
    "retour_original": ("Retour à l'original", ":material/restore:"),
    "suppression": ("Document retiré du cache", ":material/delete:"),
    "parametres": ("Paramètres modifiés", ":material/settings:"),
}
# modifications champ par champ : détaillées sur la page « Historique », pas au tableau de bord
TYPES_CHAMP = {"modification", "calcul"}


def utilisateur_courant() -> str:
    """Personne connectée (connexion Streamlit, si elle est configurée), sinon le nom saisi
    dans la barre latérale ; "" si aucun (ou hors de l'application, ex. tests)."""
    try:
        import streamlit as st
        try:
            if st.user.is_logged_in:
                return str(st.user.get("name") or st.user.get("email") or "").strip()
        except Exception:  # connexion non configurée
            pass
        return str(st.session_state.get("utilisateur") or "").strip()
    except Exception:
        return ""


def lire(n=None):
    """Opérations de la plus récente à la plus ancienne."""
    try:
        entrees = json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        entrees = []
    entrees = list(reversed(entrees))
    return entrees[:n] if n else entrees


def ajouter(type_, document="", detail="", *, champ=None, avant=None, apres=None,
            utilisateur=None):
    """Ajoute une opération. Pour une modification de champ, passer champ, avant et apres.
    utilisateur : par défaut la personne courante (utilisateur_courant())."""
    entree = {"date": datetime.now().strftime(FORMAT_DATE), "type": type_,
              "utilisateur": utilisateur_courant() if utilisateur is None else utilisateur,
              "document": document, "detail": detail}
    if champ is not None:
        entree.update(champ=champ, avant=avant or "", apres=apres or "")
    entrees = list(reversed(lire()))
    entrees.append(entree)
    FICHIER.parent.mkdir(exist_ok=True)
    FICHIER.write_text(json.dumps(entrees[-TAILLE_MAX:], ensure_ascii=False, indent=1),
                       encoding="utf-8")


def vider():
    FICHIER.unlink(missing_ok=True)
