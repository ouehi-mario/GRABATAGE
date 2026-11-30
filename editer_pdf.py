# """
# Extraction et modification du texte d'un PDF en gardant la police, le style,
# la taille et la couleur d'origine.

# Principe : chaque morceau de texte (« span ») du PDF est extrait avec sa
# position et sa mise en forme. Pour un morceau modifié, l'ancien texte est
# effacé (sans toucher aux images ni aux traits) puis le nouveau texte est écrit
# au même endroit, avec la même taille et la même couleur.

# Choix de la police, par ordre de préférence :
#   1. police standard PDF (Helvetica, Times, Courier) -> rendu identique ;
#   2. police intégrée au PDF, si elle contient tous les caractères du nouveau texte ;
#   3. même police installée sur Windows (Arial, Times New Roman, Calibri...) ;
#   4. à défaut, police standard la plus proche (avec/sans empattement, gras, italique).
# """
# import glob
# import os
# import re
# from functools import lru_cache

# import pymupdf

# # Polices standard PDF -> code pymupdf (rendu identique à l'original)
# BASE14 = {
#     "helvetica": "helv", "helvetica-bold": "hebo", "helvetica-oblique": "heit",
#     "helvetica-boldoblique": "hebi", "times-roman": "tiro", "times-bold": "tibo",
#     "times-italic": "tiit", "times-bolditalic": "tibi", "courier": "cour",
#     "courier-bold": "cobo", "courier-oblique": "coit", "courier-boldoblique": "cobi",
#     "symbol": "symb", "zapfdingbats": "zadb",
# }

# GRAS, ITALIQUE, EMPATTEMENT, CHASSE_FIXE = 16, 2, 4, 8  # flags des spans pymupdf


# def _sans_prefixe(nom):
#     """'BCDEEE+Calibri' -> 'Calibri' (préfixe des polices partielles)."""
#     return re.sub(r"^[A-Z]{6}\+", "", nom)


# def _normaliser(nom):
#     """'TimesNewRomanPS-BoldMT' et 'Times New Roman Bold' -> 'timesnewromanbold'."""
#     n = re.sub(r"[^a-z0-9]", "", _sans_prefixe(nom).lower())
#     return re.sub(r"psmt|mt|ps|regular|normal", "", n)


# @lru_cache(maxsize=1)
# def _polices_windows():
#     """Index {nom normalisé: fichier} des polices installées sous Windows."""
#     dossiers = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
#                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")]
#     index = {}
#     for dossier in dossiers:
#         for f in glob.glob(os.path.join(dossier, "*")):
#             if not f.lower().endswith((".ttf", ".otf", ".ttc")):
#                 continue
#             try:
#                 index.setdefault(_normaliser(pymupdf.Font(fontfile=f).name), f)
#             except Exception:
#                 pass
#     return index


# def _base14_proche(flags):
#     gras, ital = bool(flags & GRAS), bool(flags & ITALIQUE)
#     if flags & CHASSE_FIXE:
#         famille = ("cour", "cobo", "coit", "cobi")
#     elif flags & EMPATTEMENT:
#         famille = ("tiro", "tibo", "tiit", "tibi")
#     else:
#         famille = ("helv", "hebo", "heit", "hebi")
#     return famille[gras + 2 * ital]


# def extraire(donnees):
#     """Liste des morceaux de texte du PDF, avec leur mise en forme."""
#     spans = []
#     with pymupdf.open(stream=donnees, filetype="pdf") as doc:
#         for page in doc:
#             for bloc in page.get_text("dict")["blocks"]:
#                 for ligne in bloc.get("lines", []):
#                     for s in ligne["spans"]:
#                         if not s["text"].strip():
#                             continue
#                         spans.append({
#                             "page": page.number + 1,
#                             # espaces insécables / tirets conditionnels -> caractères normaux
#                             "texte": s["text"].replace("\xa0", " ").replace("\xad", "-"),
#                             "police": _sans_prefixe(s["font"]),
#                             "police_pdf": s["font"],
#                             "taille": round(s["size"], 2),
#                             "couleur": f"#{s['color']:06x}",
#                             "flags": s["flags"],
#                             "bbox": tuple(s["bbox"]),
#                             "origine": tuple(s["origin"]),
#                             "direction": tuple(ligne["dir"]),
#                             "largeur_page": page.rect.width,
#                         })
#     return spans


# def est_libelle(texte):
#     """Un libellé se termine par « : » (ex. 'Nom Chauffeur        :')."""
#     t = texte.strip()
#     return len(t) > 1 and t.endswith(":")


# def nettoyer_libelle(texte):
#     """'Nom Chauffeur        :' -> 'Nom Chauffeur'."""
#     return re.sub(r"\s+", " ", texte).strip().rstrip(":").strip()


# def structurer(spans, tolerance_ligne=4, ecart_section=26, ecart_groupe=25):
#     """Range les morceaux de texte comme sur le document.

#     Renvoie une liste de pages :
#       {"page": n, "largeur": w, "sections": [[ligne, ...], ...]}
#     où chaque ligne est une liste de groupes (de gauche à droite) :
#       {"libelle": index | None, "valeurs": [index, ...], "x0": position}
#     Les index renvoient à la liste `spans`.
#     - une ligne = morceaux à la même hauteur (à `tolerance_ligne` pt près) ;
#     - une section = lignes séparées par moins de `ecart_section` pt ;
#     - un groupe = un libellé (« ... : ») suivi de ses valeurs, ou des valeurs proches.
#     """
#     par_page = {}
#     for i, s in enumerate(spans):
#         par_page.setdefault(s["page"], []).append(i)

#     pages = []
#     for num, idx in sorted(par_page.items()):
#         idx.sort(key=lambda i: spans[i]["origine"][1])
#         lignes = []
#         for i in idx:
#             y = spans[i]["origine"][1]
#             # comparaison avec le dernier morceau ajouté (textes de tailles différentes
#             # sur une même ligne ont des bases légèrement décalées)
#             if lignes and y - lignes[-1]["y_dernier"] <= tolerance_ligne:
#                 lignes[-1]["idx"].append(i)
#                 lignes[-1]["y_dernier"] = y
#             else:
#                 lignes.append({"y": y, "y_dernier": y, "idx": [i]})

#         sections, y_prec = [], None
#         for ligne in lignes:
#             if y_prec is None or ligne["y"] - y_prec > ecart_section:
#                 sections.append([])
#             y_prec = ligne["y"]
#             groupes, fin_prec = [], None
#             for i in sorted(ligne["idx"], key=lambda i: spans[i]["bbox"][0]):
#                 x0, _, x1, _ = spans[i]["bbox"]
#                 libelle = est_libelle(spans[i]["texte"])
#                 libelle_sans_valeur = bool(groupes) and groupes[-1]["libelle"] is not None \
#                     and not groupes[-1]["valeurs"]
#                 if libelle or not groupes or (x0 - fin_prec > ecart_groupe and not libelle_sans_valeur):
#                     groupes.append({"libelle": i if libelle else None,
#                                     "valeurs": [] if libelle else [i], "x0": x0})
#                 else:
#                     groupes[-1]["valeurs"].append(i)
#                 fin_prec = x1
#             sections[-1].append(groupes)

#         pages.append({"page": num, "largeur": spans[idx[0]]["largeur_page"], "sections": sections})
#     return pages


# def _police_integree(doc, page, nom_pdf, texte):
#     """Buffer de la police intégrée au PDF si elle contient tous les caractères."""
#     for xref, _ext, _type, basefont, *_ in page.get_fonts():
#         if _sans_prefixe(basefont) != _sans_prefixe(nom_pdf):
#             continue
#         try:
#             buf = doc.extract_font(xref)[3]
#             if buf:
#                 f = pymupdf.Font(fontbuffer=buf)
#                 if all(f.has_glyph(ord(c)) for c in texte if c != " "):
#                     return buf
#         except Exception:
#             pass
#     return None


# def _choisir_police(doc, page, span, texte, cache):
#     """Renvoie (nom à utiliser dans insert_text, description pour l'utilisateur)."""
#     nom = span["police"]
#     code = BASE14.get(nom.lower().replace(" ", ""))
#     if code:
#         return code, f"{nom} (identique)"

#     buf = _police_integree(doc, page, span["police_pdf"], texte)
#     if buf:
#         cle = f"F{abs(hash(nom)) % 10**8}"
#         if cle not in cache.setdefault(page.number, set()):
#             page.insert_font(fontname=cle, fontbuffer=buf)
#             cache[page.number].add(cle)
#         return cle, f"{nom} (police du PDF)"

#     fichier = _polices_windows().get(_normaliser(nom))
#     if fichier:
#         cle = f"W{abs(hash(fichier)) % 10**8}"
#         if cle not in cache.setdefault(page.number, set()):
#             page.insert_font(fontname=cle, fontfile=fichier)
#             cache[page.number].add(cle)
#         return cle, f"{nom} (police Windows)"

#     code = _base14_proche(span["flags"])
#     return code, f"{nom} indisponible -> police standard proche ({code})"


# def appliquer(donnees, modifications):
#     """Applique les modifications et renvoie (pdf modifié en octets, rapport).

#     modifications : liste de (span, nouveau_texte) — span tel que renvoyé par extraire().
#     rapport : liste de dicts décrivant chaque modification (police utilisée, avertissements).
#     """
#     doc = pymupdf.open(stream=donnees, filetype="pdf")
#     rapport = []
#     par_page = {}
#     for span, nouveau in modifications:
#         par_page.setdefault(span["page"] - 1, []).append((span, nouveau))

#     for num, modifs in par_page.items():
#         page = doc[num]
#         # 1) effacer l'ancien texte, sans fond blanc et sans toucher aux images ni aux traits
#         for span, _ in modifs:
#             x0, y0, x1, y1 = span["bbox"]
#             marge_y = (y1 - y0) * 0.2
#             rect = pymupdf.Rect(x0 + 0.3, y0 + marge_y, x1 - 0.3, y1 - marge_y)
#             page.add_redact_annot(rect, fill=False, cross_out=False)
#         page.apply_redactions(
#             images=pymupdf.PDF_REDACT_IMAGE_NONE,
#             graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
#         )

#         # 2) écrire le nouveau texte au même endroit, même taille et même couleur
#         cache = {}
#         for span, nouveau in modifs:
#             avertissements = []
#             if not nouveau.strip():
#                 rapport.append({"Page": num + 1, "Avant": span["texte"], "Après": "(supprimé)",
#                                 "Police utilisée": "-", "Remarque": ""})
#                 continue
#             fontname, desc = _choisir_police(doc, page, span, nouveau, cache)
#             couleur = tuple(int(span["couleur"][i:i + 2], 16) / 255 for i in (1, 3, 5))
#             dx, dy = span["direction"]
#             rotation = 0
#             if (dx, dy) != (1, 0):
#                 rotation = {(0, -1): 90, (-1, 0): 180, (0, 1): 270}.get((round(dx), round(dy)), 0)
#             page.insert_text(span["origine"], nouveau, fontname=fontname,
#                              fontsize=span["taille"], color=couleur, rotate=rotation)

#             largeur_avant = span["bbox"][2] - span["bbox"][0]
#             try:
#                 largeur_apres = page.get_text_length(nouveau, fontname=fontname,
#                                                      fontsize=span["taille"])
#             except Exception:
#                 largeur_apres = largeur_avant
#             if largeur_apres > largeur_avant * 1.15 and largeur_apres - largeur_avant > 3:
#                 avertissements.append("texte plus long que l'original : risque de chevauchement")
#             if "indisponible" in desc:
#                 avertissements.append("police d'origine non disponible")
#             rapport.append({"Page": num + 1, "Avant": span["texte"], "Après": nouveau,
#                             "Police utilisée": desc, "Remarque": " ; ".join(avertissements)})

#     sortie = doc.tobytes(garbage=3, deflate=True)
#     doc.close()
#     return sortie, rapport


# def grandes_images(donnees):
#     """{numéro de page: nombre d'images couvrant plus de la moitié de la largeur}.

#     Sert à prévenir que du texte visible peut être une image (non lisible ni modifiable).
#     """
#     resultat = {}
#     with pymupdf.open(stream=donnees, filetype="pdf") as doc:
#         for page in doc:
#             n = 0
#             for img in page.get_images():
#                 for r in page.get_image_rects(img[0]):
#                     if r.width > page.rect.width * 0.5:
#                         n += 1
#             if n:
#                 resultat[page.number + 1] = n
#     return resultat


# def apercu(donnees, nom="document.pdf", dpi=110):
#     """Images PNG (octets) de chaque page d'un PDF, ou de l'image elle-même."""
#     if not nom.lower().endswith(".pdf"):
#         return [("image", donnees)]
#     with pymupdf.open(stream=donnees, filetype="pdf") as doc:
#         return [(f"page {p.number + 1}", p.get_pixmap(dpi=dpi).tobytes("png")) for p in doc]



"""
Extraction et modification du texte d'un PDF en gardant la police, le style,
la taille et la couleur d'origine.

Principe : chaque morceau de texte (« span ») du PDF est extrait avec sa
position et sa mise en forme. Pour un morceau modifié, l'ancien texte est
effacé (sans toucher aux images ni aux traits) puis le nouveau texte est écrit
au même endroit, avec la même taille et la même couleur.

Choix de la police, par ordre de préférence :
  1. police standard PDF (Helvetica, Times, Courier) -> rendu identique ;
  2. police intégrée au PDF, si elle contient tous les caractères du nouveau texte ;
  3. même police installée sur Windows (Arial, Times New Roman, Calibri...) ;
  4. à défaut, police standard la plus proche (avec/sans empattement, gras, italique).

Le module contient aussi, en fin de fichier, une section indépendante pour
générer un QR Code modifiable dans une interface Streamlit.
"""
import glob
import os
import re
from functools import lru_cache

import pymupdf

# Polices standard PDF -> code pymupdf (rendu identique à l'original)
BASE14 = {
    "helvetica": "helv", "helvetica-bold": "hebo", "helvetica-oblique": "heit",
    "helvetica-boldoblique": "hebi", "times-roman": "tiro", "times-bold": "tibo",
    "times-italic": "tiit", "times-bolditalic": "tibi", "courier": "cour",
    "courier-bold": "cobo", "courier-oblique": "coit", "courier-boldoblique": "cobi",
    "symbol": "symb", "zapfdingbats": "zadb",
}

GRAS, ITALIQUE, EMPATTEMENT, CHASSE_FIXE = 16, 2, 4, 8  # flags des spans pymupdf


def _sans_prefixe(nom):
    """'BCDEEE+Calibri' -> 'Calibri' (préfixe des polices partielles)."""
    return re.sub(r"^[A-Z]{6}\+", "", nom)


def _normaliser(nom):
    """'TimesNewRomanPS-BoldMT' et 'Times New Roman Bold' -> 'timesnewromanbold'."""
    n = re.sub(r"[^a-z0-9]", "", _sans_prefixe(nom).lower())
    return re.sub(r"psmt|mt|ps|regular|normal", "", n)


# Sous Linux (Streamlit Cloud), polices libres aux mêmes dimensions que les polices
# Microsoft (paquets fonts-liberation et fonts-crosextra-carlito/caladea).
EQUIVALENTS_LIBRES = {
    "liberationsans": "arial",
    "liberationserif": "timesnewroman",
    "liberationmono": "couriernew",
    "carlito": "calibri",
    "caladea": "cambria",
}


@lru_cache(maxsize=1)
def _polices_windows():
    """Index {nom normalisé: fichier} des polices installées (Windows, ou Linux en ligne)."""
    dossiers = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"),
                "/usr/share/fonts", "/usr/local/share/fonts",
                os.path.expanduser("~/.fonts")]
    index = {}
    for dossier in dossiers:
        for f in glob.glob(os.path.join(dossier, "**", "*"), recursive=True):
            if not f.lower().endswith((".ttf", ".otf", ".ttc")):
                continue
            try:
                index.setdefault(_normaliser(pymupdf.Font(fontfile=f).name), f)
            except Exception:
                pass
    for nom, f in list(index.items()):
        for libre, microsoft in EQUIVALENTS_LIBRES.items():
            if nom.startswith(libre):
                index.setdefault(microsoft + nom[len(libre):], f)
    return index


def _base14_proche(flags):
    gras, ital = bool(flags & GRAS), bool(flags & ITALIQUE)
    if flags & CHASSE_FIXE:
        famille = ("cour", "cobo", "coit", "cobi")
    elif flags & EMPATTEMENT:
        famille = ("tiro", "tibo", "tiit", "tibi")
    else:
        famille = ("helv", "hebo", "heit", "hebi")
    return famille[gras + 2 * ital]


def extraire(donnees):
    """Liste des morceaux de texte du PDF, avec leur mise en forme."""
    spans = []
    with pymupdf.open(stream=donnees, filetype="pdf") as doc:
        for page in doc:
            for bloc in page.get_text("dict")["blocks"]:
                for ligne in bloc.get("lines", []):
                    for s in ligne["spans"]:
                        if not s["text"].strip():
                            continue
                        spans.append({
                            "page": page.number + 1,
                            # espaces insécables / tirets conditionnels -> caractères normaux
                            "texte": s["text"].replace("\xa0", " ").replace("\xad", "-"),
                            "police": _sans_prefixe(s["font"]),
                            "police_pdf": s["font"],
                            "taille": round(s["size"], 2),
                            "couleur": f"#{s['color']:06x}",
                            "flags": s["flags"],
                            "bbox": tuple(s["bbox"]),
                            "origine": tuple(s["origin"]),
                            "direction": tuple(ligne["dir"]),
                            "largeur_page": page.rect.width,
                        })
    return spans


def est_libelle(texte):
    """Un libellé se termine par « : » (ex. 'Nom Chauffeur        :')."""
    t = texte.strip()
    return len(t) > 1 and t.endswith(":")


def nettoyer_libelle(texte):
    """'Nom Chauffeur        :' -> 'Nom Chauffeur'."""
    return re.sub(r"\s+", " ", texte).strip().rstrip(":").strip()


def structurer(spans, tolerance_ligne=4, ecart_section=26, ecart_groupe=25):
    """Range les morceaux de texte comme sur le document.

    Renvoie une liste de pages :
      {"page": n, "largeur": w, "sections": [[ligne, ...], ...]}
    où chaque ligne est une liste de groupes (de gauche à droite) :
      {"libelle": index | None, "valeurs": [index, ...], "x0": position}
    Les index renvoient à la liste `spans`.
    - une ligne = morceaux à la même hauteur (à `tolerance_ligne` pt près) ;
    - une section = lignes séparées par moins de `ecart_section` pt ;
    - un groupe = un libellé (« ... : ») suivi de ses valeurs, ou des valeurs proches.
    """
    par_page = {}
    for i, s in enumerate(spans):
        par_page.setdefault(s["page"], []).append(i)

    pages = []
    for num, idx in sorted(par_page.items()):
        idx.sort(key=lambda i: spans[i]["origine"][1])
        lignes = []
        for i in idx:
            y = spans[i]["origine"][1]
            # comparaison avec le dernier morceau ajouté (textes de tailles différentes
            # sur une même ligne ont des bases légèrement décalées)
            if lignes and y - lignes[-1]["y_dernier"] <= tolerance_ligne:
                lignes[-1]["idx"].append(i)
                lignes[-1]["y_dernier"] = y
            else:
                lignes.append({"y": y, "y_dernier": y, "idx": [i]})

        sections, y_prec = [], None
        for ligne in lignes:
            if y_prec is None or ligne["y"] - y_prec > ecart_section:
                sections.append([])
            y_prec = ligne["y"]
            groupes, fin_prec = [], None
            for i in sorted(ligne["idx"], key=lambda i: spans[i]["bbox"][0]):
                x0, _, x1, _ = spans[i]["bbox"]
                libelle = est_libelle(spans[i]["texte"])
                libelle_sans_valeur = bool(groupes) and groupes[-1]["libelle"] is not None \
                    and not groupes[-1]["valeurs"]
                if libelle or not groupes or (x0 - fin_prec > ecart_groupe and not libelle_sans_valeur):
                    groupes.append({"libelle": i if libelle else None,
                                    "valeurs": [] if libelle else [i], "x0": x0})
                else:
                    groupes[-1]["valeurs"].append(i)
                fin_prec = x1
            sections[-1].append(groupes)

        pages.append({"page": num, "largeur": spans[idx[0]]["largeur_page"], "sections": sections})
    return pages


def _police_integree(doc, page, nom_pdf, texte):
    """Buffer de la police intégrée au PDF si elle contient tous les caractères."""
    for xref, _ext, _type, basefont, *_ in page.get_fonts():
        if _sans_prefixe(basefont) != _sans_prefixe(nom_pdf):
            continue
        try:
            buf = doc.extract_font(xref)[3]
            if buf:
                f = pymupdf.Font(fontbuffer=buf)
                if all(f.has_glyph(ord(c)) for c in texte if c != " "):
                    return buf
        except Exception:
            pass
    return None


def _choisir_police(doc, page, span, texte, cache):
    """Renvoie (nom à utiliser dans insert_text, description pour l'utilisateur)."""
    nom = span["police"]
    code = BASE14.get(nom.lower().replace(" ", ""))
    if code:
        return code, f"{nom} (identique)"

    buf = _police_integree(doc, page, span["police_pdf"], texte)
    if buf:
        cle = f"F{abs(hash(nom)) % 10**8}"
        if cle not in cache.setdefault(page.number, set()):
            page.insert_font(fontname=cle, fontbuffer=buf)
            cache[page.number].add(cle)
        return cle, f"{nom} (police du PDF)"

    fichier = _polices_windows().get(_normaliser(nom))
    if fichier:
        cle = f"W{abs(hash(fichier)) % 10**8}"
        if cle not in cache.setdefault(page.number, set()):
            page.insert_font(fontname=cle, fontfile=fichier)
            cache[page.number].add(cle)
        return cle, f"{nom} (police Windows)"

    code = _base14_proche(span["flags"])
    return code, f"{nom} indisponible -> police standard proche ({code})"


def appliquer(donnees, modifications):
    """Applique les modifications et renvoie (pdf modifié en octets, rapport).

    modifications : liste de (span, nouveau_texte) — span tel que renvoyé par extraire(),
    ou par ocr_images.lire_images() (texte lu sur une image collée, marqué "ocr").
    rapport : liste de dicts décrivant chaque modification (police utilisée, avertissements).
    Un texte lu sur une image ne peut pas être effacé de l'image : sa zone est recouverte
    d'un rectangle blanc, puis le nouveau texte est écrit par-dessus.
    """
    doc = pymupdf.open(stream=donnees, filetype="pdf")
    rapport = []
    par_page = {}
    for span, nouveau in modifications:
        par_page.setdefault(span["page"] - 1, []).append((span, nouveau))

    for num, modifs in par_page.items():
        page = doc[num]
        # 1) effacer l'ancien texte, sans fond blanc et sans toucher aux images ni aux traits
        texte_pdf = [span for span, _ in modifs if not span.get("ocr")]
        for span in texte_pdf:
            x0, y0, x1, y1 = span["bbox"]
            marge_y = (y1 - y0) * 0.2
            rect = pymupdf.Rect(x0 + 0.3, y0 + marge_y, x1 - 0.3, y1 - marge_y)
            page.add_redact_annot(rect, fill=False, cross_out=False)
        if texte_pdf:
            page.apply_redactions(
                images=pymupdf.PDF_REDACT_IMAGE_NONE,
                graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
            )
        # texte lu sur une image : on masque sa zone dans l'image
        for span, _ in modifs:
            if span.get("ocr"):
                x0, y0, x1, y1 = span["bbox"]
                marge = (y1 - y0) * 0.15
                page.draw_rect(pymupdf.Rect(x0 - marge, y0 - marge, x1 + marge, y1 + marge),
                               color=None, fill=(1, 1, 1), overlay=True)

        # 2) écrire le nouveau texte au même endroit, même taille et même couleur
        cache = {}
        for span, nouveau in modifs:
            avertissements = []
            if not nouveau.strip():
                rapport.append({"Page": num + 1, "Avant": span["texte"], "Après": "(supprimé)",
                                "Police utilisée": "-", "Remarque": ""})
                continue
            if span.get("deux_points_ajoutes"):
                # le « : » de ce libellé est imprimé à part sur l'image : ne pas le doubler
                nouveau = nouveau.rstrip().rstrip(":").rstrip()
            fontname, desc = _choisir_police(doc, page, span, nouveau, cache)
            couleur = tuple(int(span["couleur"][i:i + 2], 16) / 255 for i in (1, 3, 5))
            dx, dy = span["direction"]
            rotation = 0
            if (dx, dy) != (1, 0):
                rotation = {(0, -1): 90, (-1, 0): 180, (0, 1): 270}.get((round(dx), round(dy)), 0)
            page.insert_text(span["origine"], nouveau, fontname=fontname,
                             fontsize=span["taille"], color=couleur, rotate=rotation)

            largeur_avant = span["bbox"][2] - span["bbox"][0]
            try:
                largeur_apres = page.get_text_length(nouveau, fontname=fontname,
                                                     fontsize=span["taille"])
            except Exception:
                largeur_apres = largeur_avant
            if largeur_apres > largeur_avant * 1.15 and largeur_apres - largeur_avant > 3:
                avertissements.append("texte plus long que l'original : risque de chevauchement")
            if "indisponible" in desc:
                avertissements.append("police d'origine non disponible")
            if span.get("ocr"):
                desc = f"{desc} — sur image (OCR)"
                avertissements.append("texte d'une image : taille estimée, vérifiez l'aperçu")
            rapport.append({"Page": num + 1, "Avant": span["texte"], "Après": nouveau,
                            "Police utilisée": desc, "Remarque": " ; ".join(avertissements)})

    sortie = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return sortie, rapport


def grandes_images(donnees):
    """{numéro de page: nombre d'images couvrant plus de la moitié de la largeur}.

    Sert à prévenir que du texte visible peut être une image (non lisible ni modifiable).
    """
    resultat = {}
    with pymupdf.open(stream=donnees, filetype="pdf") as doc:
        for page in doc:
            n = 0
            for img in page.get_images():
                for r in page.get_image_rects(img[0]):
                    if r.width > page.rect.width * 0.5:
                        n += 1
            if n:
                resultat[page.number + 1] = n
    return resultat


def apercu(donnees, nom="document.pdf", dpi=110):
    """Images PNG (octets) de chaque page d'un PDF, ou de l'image elle-même."""
    if not nom.lower().endswith(".pdf"):
        return [("image", donnees)]
    with pymupdf.open(stream=donnees, filetype="pdf") as doc:
        return [(f"page {p.number + 1}", p.get_pixmap(dpi=dpi).tobytes("png")) for p in doc]


# ==========================================================
# QR CODE - CONTENU MODIFIABLE (AJOUT)
# Cette section est indépendante des fonctions de traitement PDF ci-dessus.
# Les imports (streamlit, qrcode) restent locaux : le module PDF reste
# utilisable même sans ces bibliothèques installées.
# ==========================================================
def afficher_qr_code_modifiable():
    """Affiche dans Streamlit un QR Code dont le contenu est modifiable."""
    import streamlit as st
    import qrcode
    from io import BytesIO

    st.subheader("QR Code")
    contenu_qr = st.text_area(
        "Contenu du QR Code",
        value="https://example.com",
        height=100,
        key="contenu_qr_editable",
    )
    if contenu_qr.strip():
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_H,
            box_size=10,
            border=4,
        )
        qr.add_data(contenu_qr)
        qr.make(fit=True)
        image_qr = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        st.image(image_qr, caption="QR Code généré", width=250)
        buffer = BytesIO()
        image_qr.save(buffer, format="PNG")
        buffer.seek(0)
        st.download_button(
            label="Télécharger le QR Code",
            data=buffer,
            file_name="QR_Code.png",
            mime="image/png",
            key="download_qr_code",
        )
    else:
        st.warning("Veuillez saisir un contenu pour générer le QR Code.")


# ==========================================================
# QR CODE DU PDF - LECTURE, MODIFICATION ET REMPLACEMENT
# Le contenu du QR code est découpé en champs (séparateur « / »), les champs
# connus sont modifiables, puis un nouveau QR code est dessiné exactement à
# la place de l'ancien, sur la même page.
# ==========================================================
SEPARATEUR_QR = "/"

# position du champ dans le contenu du QR -> libellé affiché
# (les positions absentes de ce dictionnaire sont conservées telles quelles)
CHAMPS_QR = {
    0: "N° connaissement",
    4: "Code expéditeur",
    5: "Origine",
    6: "Code magasin",
    7: "Transporteur",
    8: "Immat. véhicule",
    9: "Immat. remorque",
    10: "Chauffeur",
    11: "Code destinataire",
    12: "Poids net (kg)",
}


def decouper_qr(texte):
    """'A/B/C' -> ['A', 'B', 'C'] (les espaces de remplissage sont gardés)."""
    return texte.split(SEPARATEUR_QR)


def reconstruire_qr(champs_origine, nouvelles_valeurs):
    """Reconstruit le contenu du QR avec les valeurs modifiées.

    nouvelles_valeurs : {position: nouvelle valeur}.
    Si un champ d'origine était complété par des espaces (ex. '5395EE01       '),
    la nouvelle valeur est complétée à la même longueur pour garder le format.
    """
    champs = list(champs_origine)
    for pos, valeur in nouvelles_valeurs.items():
        if pos >= len(champs):
            continue
        valeur = str(valeur).strip().replace(SEPARATEUR_QR, "-")
        origine = champs[pos]
        if origine != origine.rstrip():
            valeur = valeur.ljust(len(origine))
        champs[pos] = valeur
    return SEPARATEUR_QR.join(champs)


def _rendu_page(page, dpi):
    import numpy as np
    pix = page.get_pixmap(dpi=dpi)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    return img[:, :, :3].copy()


def localiser_qr(donnees, num_page=1, dpi=200):
    """Renvoie (contenu, rectangle pymupdf) du QR code de la page, ou (None, None).

    Le QR doit être décodé (pas seulement détecté) pour que sa position soit sûre.
    Plusieurs résolutions et prétraitements sont essayés : selon le PDF, OpenCV ne
    décode le QR qu'à 300 dpi, ou seulement en noir et blanc.
    """
    import cv2
    import numpy as np
    det = cv2.QRCodeDetector()
    with pymupdf.open(stream=donnees, filetype="pdf") as doc:
        page = doc[num_page - 1]
        for d in dict.fromkeys((dpi, 300, 400, 150)):
            img = _rendu_page(page, d)
            gris = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
            _, nb = cv2.threshold(gris, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            for essai in (img, gris, nb):
                ok, textes, points, _ = det.detectAndDecodeMulti(essai)
                trouves = [(t, p) for t, p in zip(textes, points)] if ok and points is not None else []
                texte, pts = next(((t, p) for t, p in trouves if t), (None, None))
                if texte is None:
                    t, p, _ = det.detectAndDecode(essai)
                    texte, pts = (t, p) if t and p is not None else (None, None)
                if texte:
                    pts = np.asarray(pts).reshape(-1, 2) * 72 / d
                    rect = pymupdf.Rect(pts[:, 0].min(), pts[:, 1].min(),
                                        pts[:, 0].max(), pts[:, 1].max())
                    if page.rotation:
                        rect = rect * page.derotation_matrix
                    return texte, rect
    return None, None


def generer_qr_png(texte, border=0, correction="m"):
    """Image PNG (octets) d'un QR code contenant `texte`."""
    import segno
    from io import BytesIO
    buffer = BytesIO()
    segno.make(texte, error=correction, micro=False, boost_error=False).save(
        buffer, kind="png", scale=10, border=border, dark="black", light="white")
    return buffer.getvalue()


def remplacer_qr(donnees, nouveau_texte, num_page=1, rect=None, fond_blanc=True, correction="m"):
    """Superpose un QR code contenant `nouveau_texte` sur la page.

    Sans `rect`, le QR existant de la page est localisé et le nouveau est posé
    exactement à sa place et à sa taille. Avec `fond_blanc`, ce qui se trouve
    dessous est d'abord recouvert d'un rectangle blanc. Renvoie le PDF en octets.
    """
    if rect is None:
        _, rect = localiser_qr(donnees, num_page)
        if rect is None:
            raise ValueError(f"Aucun QR code détecté sur la page {num_page}.")
    doc = pymupdf.open(stream=donnees, filetype="pdf")
    page = doc[num_page - 1]
    if fond_blanc:
        marge = rect.width * 0.02
        fond = pymupdf.Rect(rect.x0 - marge, rect.y0 - marge, rect.x1 + marge, rect.y1 + marge)
        page.draw_rect(fond, color=None, fill=(1, 1, 1), overlay=True)
    page.insert_image(rect, stream=generer_qr_png(nouveau_texte, correction=correction),
                      keep_proportion=True, overlay=True)
    sortie = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return sortie


def afficher_qr_pdf_modifiable(donnees, num_page=1, texte_qr=None):
    """Bloc Streamlit « Contenu du QR code » modifiable.

    Renvoie le nouveau contenu du QR si l'utilisateur a modifié un champ, sinon None.
    Utilisation :
        nouveau_qr = afficher_qr_pdf_modifiable(donnees_pdf, 1)
        if nouveau_qr:
            pdf_final = remplacer_qr(pdf_final, nouveau_qr, 1)
    """
    import pandas as pd
    import streamlit as st

    if texte_qr is None:
        texte_qr, _ = localiser_qr(donnees, num_page)
    if not texte_qr:
        st.info(f"Aucun QR code lisible sur la page {num_page}.")
        return None

    champs = decouper_qr(texte_qr)
    positions = [p for p in CHAMPS_QR if p < len(champs)]

    with st.expander(f"Contenu du QR code (page {num_page}, modifiable)", expanded=True):
        tableau = pd.DataFrame({"Champ": [CHAMPS_QR[p] for p in positions],
                                "Valeur": [champs[p].strip() for p in positions]})
        modifie = st.data_editor(tableau, disabled=["Champ"], hide_index=True,
                                 use_container_width=True, key=f"qr_pdf_editeur_{num_page}")

        valeurs = dict(zip(positions, modifie["Valeur"].fillna("").astype(str)))
        if any(SEPARATEUR_QR in v for v in valeurs.values()):
            st.warning("Le caractère « / » sert de séparateur : il sera remplacé par « - ».")
        nouveau = reconstruire_qr(champs, valeurs)

        if nouveau == texte_qr:
            st.code(texte_qr, language=None)
            return None

        st.caption("Nouveau contenu du QR code :")
        st.code(nouveau, language=None)
        col1, col2 = st.columns(2)
        col1.image(generer_qr_png(texte_qr, border=2), caption="Avant", width=180)
        col2.image(generer_qr_png(nouveau, border=2), caption="Après", width=180)
        return nouveau
