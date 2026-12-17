"""Lecture (OCR) du texte des images collées dans un PDF.

Sur certains connaissements, une partie du document (bloc TRANSPORTEUR, ligne
« DESTINATAIRE : 350 Ocean »...) est une image et non du texte. Ce module la lit
avec RapidOCR et renvoie des morceaux de texte au même format que
editer_pdf.extraire(), marqués `"ocr": True`. Ils servent au contrôle, au
découpage par section et peuvent être modifiés : editer_pdf.appliquer() masque
alors la zone de l'image et écrit le nouveau texte par-dessus.

Installation : pip install rapidocr_onnxruntime (déjà dans requirements.txt). Avec
opencv-python-headless, ajouter --no-deps pour ne pas installer un second OpenCV : ses
autres dépendances sont déjà dans requirements.txt.
"""
import re
import unicodedata

import numpy as np
import pymupdf

DPI = 200
SCORE_MIN = 0.8  # confiance minimale de l'OCR
SEUIL_GRAS = 0.32  # part d'encre dans le cadre au-delà de laquelle le texte est en gras

# Libellés connus du connaissement (clé sans espaces -> texte du libellé).
# L'OCR perd souvent les espaces et les « : » : on les rétablit pour que le libellé
# soit reconnu comme dans le texte du PDF.
LIBELLES = {re.sub(r"[^a-z0-9]", "", l.lower()): l for l in [
    "Expediteur", "Representant", "Departement", "Contact(s)", "Sous-Prefecture", "Adresse",
    "Magasin", "Nom Transporteur", "Immat. Vehicule", "Immat. Remorque", "Nom Chauffeur",
    "Destinataire", "Destination", "Contact Tel.", "Lieu d'arrivee", "Campagne", "Produit",
    "N Connaissement", "Recolte", "Traite", "Port", "Lieu de depart", "Distance", "Cout TKM",
    "Date Edition", "Date reception",
]}
# Titres de section, sans « : » (ex. « TRANSPORTEUR » seul sur sa ligne)
TITRES = {"transporteur"}

_moteur = None


def _ocr():
    global _moteur
    if _moteur is None:
        from rapidocr_onnxruntime import RapidOCR
        _moteur = RapidOCR()
    return _moteur


def disponible():
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except ImportError:
        return False


def _cle_compacte(texte):
    t = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", t)


def _normaliser(texte):
    """Rétablit le libellé (« NomTransporteur: » -> « Nom Transporteur : »)."""
    brut = texte.strip()
    cle = _cle_compacte(brut)
    if cle in LIBELLES and cle not in TITRES:
        libelle = LIBELLES[cle]
        lettres = re.sub(r"[^A-Za-z]", "", brut)
        return (libelle.upper() if lettres.isupper() else libelle) + " :"
    return brut


def _chevauche(a, b, seuil=0.5):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    if x1 <= x0 or y1 <= y0:
        return False
    aire = (a[2] - a[0]) * (a[3] - a[1])
    return aire > 0 and (x1 - x0) * (y1 - y0) / aire > seuil


def lire_images(donnees, spans_texte=(), score_min=SCORE_MIN):
    """Morceaux de texte lus dans les grandes images du PDF (format editer_pdf.extraire).

    Les morceaux déjà présents en vrai texte (`spans_texte`) ne sont pas répétés.
    """
    resultat = []
    with pymupdf.open(stream=donnees, filetype="pdf") as doc:
        for page in doc:
            zones = []
            for img in page.get_images():
                for r in page.get_image_rects(img[0]):
                    if r.width > page.rect.width * 0.5:
                        zones.append(r & page.rect)
            textes_page = [s["bbox"] for s in spans_texte if s["page"] == page.number + 1]
            for zone in zones:
                pix = page.get_pixmap(dpi=DPI, clip=zone)
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3]
                lus, _ = _ocr()(np.ascontiguousarray(img[:, :, ::-1]))
                for boite, texte, score in lus or []:
                    if score < score_min or not texte.strip() or texte.strip() == ":":
                        continue
                    xs = [p[0] for p in boite]
                    ys = [p[1] for p in boite]
                    k = 72 / DPI
                    bbox = (zone.x0 + min(xs) * k, zone.y0 + min(ys) * k,
                            zone.x0 + max(xs) * k, zone.y0 + max(ys) * k)
                    if any(_chevauche(bbox, t) for t in textes_page):
                        continue
                    lu = texte.strip()
                    texte = _normaliser(lu)
                    hauteur = bbox[3] - bbox[1]
                    largeur = bbox[2] - bbox[0]
                    est_libelle = texte != lu or _cle_compacte(texte) in TITRES
                    # Gras : trait plus épais, donc plus d'encre dans le cadre
                    # (mesuré : ~0,35 en gras contre 0,22-0,28 en normal pour les valeurs).
                    gris = page.get_pixmap(dpi=300, clip=pymupdf.Rect(bbox), colorspace=pymupdf.csGRAY)
                    encre = (np.frombuffer(gris.samples, np.uint8) < 128).mean()
                    gras = est_libelle or encre >= SEUIL_GRAS
                    # Taille de police : d'après la largeur du texte lu (plus fiable que la
                    # hauteur du cadre), bornée par la hauteur. Ligne de base : bas du cadre,
                    # relevé s'il y a des jambages (g, p, q, y...).
                    jambages = bool(re.search(r"[gjpqy(),]", texte))
                    taille = hauteur * (1.0 if jambages else 1.2)
                    unite = pymupdf.get_text_length(texte, fontname="hebo" if gras else "helv",
                                                    fontsize=1)
                    if unite > 0:
                        taille = min(max(largeur / unite, hauteur * 0.9), hauteur * 1.8)
                    base = bbox[3] - hauteur * (0.22 if jambages else 0.08)
                    resultat.append({
                        "page": page.number + 1,
                        "texte": texte,
                        "police": "Helvetica-Bold" if gras else "Helvetica",
                        "police_pdf": "",
                        "taille": round(min(max(taille, 6), 14), 1),
                        "couleur": "#000000",
                        "flags": 16 if gras else 0,
                        "bbox": bbox,
                        "origine": (bbox[0], base),
                        "direction": (1.0, 0.0),
                        "largeur_page": page.rect.width,
                        "ocr": True,
                        # « : » ajouté par _normaliser (absent de la zone lue sur l'image)
                        "deux_points_ajoutes": texte.endswith(":") and not lu.endswith(":"),
                        "score": round(float(score), 2),
                    })
    return resultat
