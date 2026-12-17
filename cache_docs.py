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


# Les modifications sont indexées par la position du morceau de texte dans la liste
# « texte du PDF + texte lu par OCR ». Les morceaux OCR changent avec les paramètres
# (OCR activé, confiance minimale) : leurs index aussi. Chaque modification est donc
# enregistrée avec une ancre (page, cadre, texte d'origine) qui permet de retrouver
# son morceau dans la liste actuelle.
def _ancre(span):
    return [span["page"], *(round(v, 1) for v in span["bbox"]), span["texte"]]


def _encoder(modifs, tous):
    """{index: texte} -> (modifs, ancres) au format JSON."""
    donnees = {str(k): v for k, v in sorted(modifs.items())}
    ancres = {str(k): _ancre(tous[k]) for k in modifs if tous is not None and k < len(tous)}
    return donnees, ancres


def _decoder(modifs, ancres, tous):
    """Modifications enregistrées -> {index dans `tous`: texte}.

    Une modification dont le morceau n'existe plus dans `tous` (texte lu par OCR avec
    d'autres paramètres) est écartée. Sans `tous`, ou pour une modification enregistrée
    sans ancre (ancien format), l'index enregistré est gardé tel quel.
    """
    ancres = ancres or {}
    actuels = {} if tous is None else {tuple(_ancre(s)): i for i, s in enumerate(tous)}
    resultat = {}
    for k, v in modifs.items():
        if tous is None or k not in ancres:
            if tous is None or int(k) < len(tous):
                resultat[int(k)] = v
        elif tuple(ancres[k]) in actuels:
            resultat[actuels[tuple(ancres[k])]] = v
    return resultat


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


def nb_modifs(cle):
    """Nombre de modifications enregistrées (y compris celles introuvables dans le texte actuel)."""
    return len((_lire_infos(cle) or {}).get("modifs", {}))


def charger_modifs(cle, tous=None):
    """{index du morceau de texte dans `tous`: nouveau texte}

    tous : texte du PDF + texte lu par OCR, tel qu'affiché. À fournir dès que l'OCR
    peut être actif, pour que chaque modification retrouve son morceau.
    """
    infos = _lire_infos(cle) or {}
    return _decoder(infos.get("modifs", {}), infos.get("ancres"), tous)


def sauver_modifs(cle, modifs, tous=None):
    infos = _lire_infos(cle) or {"nom": "document.pdf", "date": ""}
    infos["modifs"], infos["ancres"] = _encoder(modifs, tous)
    _ecrire_infos(cle, infos)


def sauver_resultat(cle, pdf, rapport, modifs, tous=None):
    _chemin(cle, "_modifie.pdf").write_bytes(pdf)
    infos = _lire_infos(cle) or {}
    donnees, ancres = _encoder(modifs, tous)
    infos["resultat"] = {"rapport": rapport, "modifs": donnees, "ancres": ancres}
    _ecrire_infos(cle, infos)


def charger_resultat(cle, tous=None):
    """(pdf modifié, rapport, modifs utilisées) ou None (voir charger_modifs pour `tous`)."""
    infos = _lire_infos(cle) or {}
    if "resultat" not in infos or not _chemin(cle, "_modifie.pdf").exists():
        return None
    r = infos["resultat"]
    return (_chemin(cle, "_modifie.pdf").read_bytes(), r["rapport"],
            _decoder(r["modifs"], r.get("ancres"), tous))


def supprimer(cle):
    for suffixe in (".pdf", ".json", "_modifie.pdf"):
        _chemin(cle, suffixe).unlink(missing_ok=True)
