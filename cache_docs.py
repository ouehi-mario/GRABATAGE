"""Cache disque des connaissements : les PDF d'origine, les PDF modifiés et le suivi des
modifications sont gardés dans le dossier `cache/`, pour les retrouver après un changement
de page ou un redémarrage de l'application.

Rangement :
    cache/originaux/   connaissements d'origine, sous leur nom (ex. « ECAM SC81.pdf »)
    cache/modifies/    connaissements modifiés (ex. « ECAM SC81_modifie.pdf »)
    cache/suivi/       une fiche par document (<clé>.json) : nom, fichiers, modifications
La clé d'un document est l'empreinte MD5 de son contenu.
"""
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

DOSSIER = Path(__file__).parent / "cache"
ORIGINAUX, MODIFIES, SUIVI = "originaux", "modifies", "suivi"
SUFFIXE_MODIFIE = "_modifie"


def dossier_originaux() -> Path:
    return DOSSIER / ORIGINAUX


def dossier_modifies() -> Path:
    return DOSSIER / MODIFIES


def _fiche(cle):
    return DOSSIER / SUIVI / f"{cle}.json"


def _lire_infos(cle):
    _migrer()
    try:
        return json.loads(_fiche(cle).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _ecrire_infos(cle, infos):
    _fiche(cle).parent.mkdir(parents=True, exist_ok=True)
    _fiche(cle).write_text(json.dumps(infos, ensure_ascii=False, indent=1), encoding="utf-8")


def _nom_fichier(nom):
    """Nom de document -> nom de fichier sans extension, valable sous Windows et Linux."""
    base = re.sub(r"\.pdf$", "", Path(str(nom)).name, flags=re.IGNORECASE)
    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base).strip(" .")
    return base[:120] or "document"


def _libre(dossier, base, suffixe=""):
    """Premier nom « base.pdf », « base (2).pdf »... absent du dossier."""
    n = 1
    while True:
        nom = f"{base}{'' if n == 1 else f' ({n})'}{suffixe}.pdf"
        if not (dossier / nom).exists():
            return nom
        n += 1


def _chemin_original(cle, infos=None):
    infos = infos if infos is not None else (_lire_infos(cle) or {})
    return dossier_originaux() / infos["fichier"] if infos.get("fichier") else None


def _chemin_modifie(cle, infos=None):
    infos = infos if infos is not None else (_lire_infos(cle) or {})
    return dossier_modifies() / infos["fichier_modifie"] if infos.get("fichier_modifie") else None


_migre = set()


def _migrer():
    """Ancien rangement (cache/<clé>.pdf, <clé>_modifie.pdf, <clé>.json, tout à plat) ->
    dossiers originaux / modifies / suivi. Sans effet si rien n'est à déplacer."""
    if DOSSIER in _migre or not DOSSIER.exists():
        return
    _migre.add(DOSSIER)
    for ancien_json in DOSSIER.glob("*.json"):
        cle = ancien_json.stem
        pdf = DOSSIER / f"{cle}.pdf"
        if not re.fullmatch(r"[0-9a-f]{32}", cle) or not pdf.exists():
            continue  # journal.json, parametres.json...
        try:
            infos = json.loads(ancien_json.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        base = _nom_fichier(infos.get("nom", "document"))
        dossier_originaux().mkdir(parents=True, exist_ok=True)
        infos["fichier"] = _libre(dossier_originaux(), base)
        os.replace(pdf, dossier_originaux() / infos["fichier"])
        modifie = DOSSIER / f"{cle}_modifie.pdf"
        if modifie.exists():
            dossier_modifies().mkdir(parents=True, exist_ok=True)
            infos["fichier_modifie"] = _libre(dossier_modifies(), base, SUFFIXE_MODIFIE)
            os.replace(modifie, dossier_modifies() / infos["fichier_modifie"])
        _ecrire_infos(cle, infos)
        ancien_json.unlink()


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


def cle_document(donnees):
    """Clé d'un PDF : empreinte de son contenu (le même contenu donne la même clé)."""
    return hashlib.md5(donnees).hexdigest()


def contient(cle):
    """Le document est-il déjà en cache (fiche de suivi et original présents) ?"""
    infos = _lire_infos(cle)
    return bool(infos) and (_chemin_original(cle, infos) or Path()).is_file()


def enregistrer_document(nom, donnees, repartir_de_l_original=False):
    """Met le PDF dans « originaux » (s'il n'y est pas déjà) et renvoie sa clé.

    repartir_de_l_original : si le même contenu est déjà en cache, ses modifications et
    son PDF modifié sont effacés, et il prend le nom et la date du nouveau dépôt.
    """
    _migrer()
    cle = cle_document(donnees)
    if repartir_de_l_original and contient(cle):
        supprimer_resultat(cle)
        infos = _lire_infos(cle)
        infos.update(nom=nom, date=datetime.now().strftime("%d/%m/%Y %H:%M"), modifs={})
        infos.pop("ancres", None)
        _ecrire_infos(cle, infos)
        return cle
    infos = _lire_infos(cle)
    if infos is None or not (_chemin_original(cle, infos) or Path()).is_file():
        infos = infos or {"nom": nom, "date": datetime.now().strftime("%d/%m/%Y %H:%M"),
                          "modifs": {}}
        dossier_originaux().mkdir(parents=True, exist_ok=True)
        infos["fichier"] = _libre(dossier_originaux(), _nom_fichier(nom))
        (dossier_originaux() / infos["fichier"]).write_bytes(donnees)
        _ecrire_infos(cle, infos)
    return cle


def lister():
    """Documents en cache, du plus récent au plus ancien."""
    _migrer()
    if not (DOSSIER / SUIVI).exists():
        return []
    docs = []
    for f in (DOSSIER / SUIVI).glob("*.json"):
        infos = _lire_infos(f.stem)
        original = _chemin_original(f.stem, infos or {})
        if infos and original and original.is_file():
            modifie = _chemin_modifie(f.stem, infos)
            docs.append({"cle": f.stem, "nom": infos["nom"], "date": infos["date"],
                         "nb_modifs": len(infos.get("modifs", {})), "mtime": f.stat().st_mtime,
                         "original": original,
                         "modifie": modifie if modifie and modifie.is_file() else None})
    return sorted(docs, key=lambda d: d["mtime"], reverse=True)


def charger_pdf(cle):
    return _chemin_original(cle).read_bytes()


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
    """Écrit le PDF modifié dans « modifies » (en remplaçant la version précédente)."""
    infos = _lire_infos(cle) or {}
    if not infos.get("fichier_modifie"):
        dossier_modifies().mkdir(parents=True, exist_ok=True)
        base = Path(infos.get("fichier") or _nom_fichier(infos.get("nom", "document"))).stem
        infos["fichier_modifie"] = _libre(dossier_modifies(), base, SUFFIXE_MODIFIE)
    dossier_modifies().mkdir(parents=True, exist_ok=True)
    _chemin_modifie(cle, infos).write_bytes(pdf)
    donnees, ancres = _encoder(modifs, tous)
    infos["resultat"] = {"rapport": rapport, "modifs": donnees, "ancres": ancres}
    _ecrire_infos(cle, infos)


def charger_resultat(cle, tous=None):
    """(pdf modifié, rapport, modifs utilisées) ou None (voir charger_modifs pour `tous`)."""
    infos = _lire_infos(cle) or {}
    modifie = _chemin_modifie(cle, infos)
    if "resultat" not in infos or not modifie or not modifie.is_file():
        return None
    r = infos["resultat"]
    return (modifie.read_bytes(), r["rapport"], _decoder(r["modifs"], r.get("ancres"), tous))


def supprimer_resultat(cle):
    """Retour à l'original : supprime le PDF modifié (dossier « modifies ») et le résultat
    de la validation. L'original et la fiche de suivi sont gardés."""
    infos = _lire_infos(cle)
    if not infos:
        return
    modifie = _chemin_modifie(cle, infos)
    if modifie:
        modifie.unlink(missing_ok=True)
    infos.pop("resultat", None)
    infos.pop("fichier_modifie", None)
    _ecrire_infos(cle, infos)


def supprimer(cle):
    infos = _lire_infos(cle) or {}
    for chemin in (_chemin_original(cle, infos), _chemin_modifie(cle, infos), _fiche(cle)):
        if chemin:
            chemin.unlink(missing_ok=True)
