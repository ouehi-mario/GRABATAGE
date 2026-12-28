"""Champs vides du document : un libellé imprimé sans valeur (« Immat. Remorque : » sans
immatriculation) reçoit un emplacement de texte vide, pour pouvoir y saisir une valeur.

Un emplacement est un morceau de texte comme ceux de editer_pdf.extraire(), avec
texte "" et "vide": True. Il est placé dans la colonne des valeurs voisines (même bloc,
libellés alignés), sur la ligne du libellé, avec la police, la taille et la couleur de
ces valeurs. editer_pdf.appliquer() y écrit le texte saisi sans rien effacer.

Les emplacements s'ajoutent à la fin de la liste « texte du PDF + texte lu par OCR » :
les index des autres morceaux, donc les modifications enregistrées, ne changent pas.
"""
from coherence import _cle, decouper_sections, valeurs_par_section
from editer_pdf import nettoyer_libelle

# Sections sans champ vide à créer : le tableau des quantités a ses propres cellules
SECTIONS_EXCLUES = {"quantites"}
# Écart (pt) entre la fin d'un libellé et sa valeur, quand aucune valeur voisine ne sert de modèle
ECART_DEFAUT = 12
# Tolérance (pt) pour dire que deux libellés sont alignés (même colonne)
TOLERANCE_COLONNE = 4


def _modele(spans, lignes, libelle):
    """Première valeur d'un autre libellé aligné sur celui-ci, la plus proche en hauteur :
    (index du morceau de valeur) ou None."""
    x_lib, y_lib = spans[libelle]["bbox"][0], spans[libelle]["origine"][1]
    candidats = []
    for ligne in lignes:
        for g in ligne:
            if g["libelle"] is None or g["libelle"] == libelle or not g["valeurs"]:
                continue
            if abs(spans[g["libelle"]]["bbox"][0] - x_lib) <= TOLERANCE_COLONNE:
                v = g["valeurs"][0]
                candidats.append((abs(spans[v]["origine"][1] - y_lib), v))
    return min(candidats)[1] if candidats else None


def emplacements_vides(spans: list[dict]) -> list[dict]:
    """Emplacements vides des libellés sans valeur, dans l'ordre du document."""
    vides = []
    for num_page, sections in sorted(decouper_sections(spans).items()):
        page = [s for s in spans if s["page"] == num_page]
        # valeur imprimée un peu plus bas que son libellé : elle existe, pas d'emplacement
        rattachees = valeurs_par_section(page)
        for nom, lignes in sections:
            if nom in SECTIONS_EXCLUES:
                continue
            for ligne in lignes:
                for g in ligne:
                    if g["libelle"] is None or g["valeurs"]:
                        continue
                    lib = spans[g["libelle"]]
                    if _cle(nettoyer_libelle(lib["texte"])) in rattachees.get(nom, {}):
                        continue
                    m = _modele(spans, lignes, g["libelle"])
                    modele = spans[m] if m is not None else lib
                    x = modele["bbox"][0] if m is not None else lib["bbox"][2] + ECART_DEFAUT
                    _, y0, _, y1 = lib["bbox"]
                    vide = {k: v for k, v in modele.items()
                            if k not in ("ocr", "deux_points_ajoutes", "confiance")}
                    vide.update(texte="", bbox=(x, y0, x, y1), origine=(x, lib["origine"][1]),
                                vide=True, libelle=nettoyer_libelle(lib["texte"]))
                    if m is None:  # pas de valeur modèle : texte normal, pas en gras
                        vide.update(flags=lib["flags"] & ~16,
                                    police=lib["police"].replace("-Bold", "").replace(",Bold", ""))
                    vides.append(vide)
    return vides
