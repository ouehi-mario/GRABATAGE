"""Cache disque des PDF à modifier : le document, les modifications en cours
et le dernier PDF validé sont gardés dans le dossier `cache/`, pour les retrouver
après un changement de page ou un redémarrage de l'application."""
import hashlib
import json
from datetime import datetime
from pathlib import Path

DOSSIER = Path(__file__).parent / "cache"


def _chemin(cle, suffixe):
    return DOSSIER / f"{cle}{suffixe}"


def _lire_infos(cle):
    try:
        return json.loads(_chemin(cle, ".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _ecrire_infos(cle, infos):
    _chemin(cle, ".json").write_text(json.dumps(infos, ensure_ascii=False, indent=1), encoding="utf-8")


def enregistrer_document(nom, donnees):
    """Met le PDF en cache (s'il n'y est pas déjà) et renvoie sa clé."""
    DOSSIER.mkdir(exist_ok=True)
    cle = hashlib.md5(donnees).hexdigest()
    if not _chemin(cle, ".pdf").exists():
        _chemin(cle, ".pdf").write_bytes(donnees)
    if _lire_infos(cle) is None:
        _ecrire_infos(cle, {"nom": nom, "date": datetime.now().strftime("%d/%m/%Y %H:%M"),
                            "modifs": {}})
    return cle


def lister():
    """Documents en cache, du plus récent au plus ancien."""
    if not DOSSIER.exists():
        return []
    docs = []
    for f in DOSSIER.glob("*.json"):
        infos = _lire_infos(f.stem)
        if infos and _chemin(f.stem, ".pdf").exists():
            docs.append({"cle": f.stem, "nom": infos["nom"], "date": infos["date"],
                         "nb_modifs": len(infos.get("modifs", {})), "mtime": f.stat().st_mtime})
    return sorted(docs, key=lambda d: d["mtime"], reverse=True)


def charger_pdf(cle):
    return _chemin(cle, ".pdf").read_bytes()


def nom_document(cle):
    return (_lire_infos(cle) or {}).get("nom", "document.pdf")


def charger_modifs(cle):
    """{index du morceau de texte: nouveau texte}"""
    return {int(k): v for k, v in (_lire_infos(cle) or {}).get("modifs", {}).items()}


def sauver_modifs(cle, modifs):
    infos = _lire_infos(cle) or {"nom": "document.pdf", "date": ""}
    infos["modifs"] = {str(k): v for k, v in sorted(modifs.items())}
    _ecrire_infos(cle, infos)


def sauver_resultat(cle, pdf, rapport, modifs):
    _chemin(cle, "_modifie.pdf").write_bytes(pdf)
    infos = _lire_infos(cle) or {}
    infos["resultat"] = {"rapport": rapport, "modifs": {str(k): v for k, v in modifs.items()}}
    _ecrire_infos(cle, infos)


def charger_resultat(cle):
    """(pdf modifié, rapport, modifs utilisées) ou None."""
    infos = _lire_infos(cle) or {}
    if "resultat" not in infos or not _chemin(cle, "_modifie.pdf").exists():
        return None
    r = infos["resultat"]
    return (_chemin(cle, "_modifie.pdf").read_bytes(), r["rapport"],
            {int(k): v for k, v in r["modifs"].items()})


def supprimer(cle):
    for suffixe in (".pdf", ".json", "_modifie.pdf"):
        _chemin(cle, suffixe).unlink(missing_ok=True)
