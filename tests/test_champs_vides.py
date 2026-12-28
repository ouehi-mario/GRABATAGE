"""Tests de champs_vides.py et de l'ajout de texte dans un champ vide (editer_pdf.appliquer)."""
import pymupdf

import champs_vides as cv
import coherence as c
from connaissement import MISE_EN_PAGE, QR, TAILLE, morceau, spans
from editer_pdf import appliquer, extraire

REMORQUE = "AA 735 EX 01"


def sans_remorque():
    return [s for s in spans() if s["texte"] != REMORQUE]


def remorque_vide(liste):
    return next(v for v in cv.emplacements_vides(liste) if v["libelle"] == "Immat. Remorque")


def test_seuls_les_libelles_sans_valeur():
    # sur le connaissement de test, seule « Date reception » n'a pas de valeur
    assert [v["libelle"] for v in cv.emplacements_vides(spans())] == ["Date reception"]


def test_emplacement_dans_la_colonne_des_valeurs_voisines():
    liste = sans_remorque()
    v = remorque_vide(liste)
    voisin = next(s for s in liste if s["texte"] == "AA 621 HN 01")  # Immat. Véhicule
    libelle = next(s for s in liste if s["texte"].startswith("Immat. Remorque"))
    assert v["texte"] == "" and v["vide"] is True
    assert v["origine"] == (voisin["bbox"][0], libelle["origine"][1])
    assert (v["police"], v["taille"], v["couleur"]) == (voisin["police"], voisin["taille"],
                                                         voisin["couleur"])
    assert "ocr" not in v


def test_champ_vide_devient_une_valeur_de_son_libelle():
    liste = sans_remorque()
    tous = liste + cv.emplacements_vides(liste)
    i = c.valeurs_par_section(tous, index=True)["transporteur"]["immat remorque"]
    assert tous[i]["vide"]


def test_valeur_imprimee_plus_bas_pas_d_emplacement():
    liste = [s for s in spans() if s["texte"] not in ("Nom Chauffeur :", "OUEDRAOGO DAOUDA")]
    liste += [morceau(290, 31, "Nom Chauffeur :"), morceau(300, 120, "KONE ADAMA")]
    assert "Nom Chauffeur" not in [v["libelle"] for v in cv.emplacements_vides(liste)]


def test_libelle_sans_voisin_aligne():
    liste = spans() + [morceau(160, 400, "Observation :")]
    v = next(v for v in cv.emplacements_vides(liste) if v["libelle"] == "Observation")
    libelle = liste[-1]
    assert v["origine"][0] == libelle["bbox"][2] + cv.ECART_DEFAUT


def test_qr_corrige_avec_la_valeur_saisie():
    liste = sans_remorque()
    tous = liste + cv.emplacements_vides(liste)
    i = next(k for k, s in enumerate(tous) if s.get("vide"))
    # champ vide non rempli : introuvable (pas un écart), le QR garde sa valeur
    statut = next(r["Statut"] for r in c.comparer(QR, tous) if r["Champ"] == "Immat. remorque")
    assert statut == c.INTROUVABLE
    assert c.qr_corrige(QR, tous) == (QR, [])
    saisi = [dict(s, texte="4521 AB 01") if k == i else s for k, s in enumerate(tous)]
    nouveau, changes = c.qr_corrige(QR, saisi)
    assert changes == [("Immat. remorque", REMORQUE, "4521 AB 01")]
    assert nouveau.split("/")[9] == "4521 AB 01".ljust(len(QR.split("/")[9]))


def test_texte_efface_volontairement_reste_un_ecart():
    liste = [dict(s, texte="") if s["texte"] == REMORQUE else s for s in spans()]
    statut = next(r["Statut"] for r in c.comparer(QR, liste) if r["Champ"] == "Immat. remorque")
    assert statut == c.DIFFERENT


def pdf(sans=()):
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for y, x, texte in MISE_EN_PAGE:
        if texte not in sans:
            page.insert_text((x, y), texte, fontsize=TAILLE, fontname="helv")
    donnees = doc.tobytes()
    doc.close()
    return donnees


def test_ajout_dans_le_pdf():
    donnees = pdf(sans=(REMORQUE,))
    base = extraire(donnees)
    v = remorque_vide(base)
    sortie, rapport = appliquer(donnees, [(v, "4521 AB 01")])
    assert rapport[0]["Avant"] == "(vide)" and rapport[0]["Après"] == "4521 AB 01"
    relu = extraire(sortie)
    ajoute = next(s for s in relu if s["texte"] == "4521 AB 01")
    assert abs(ajoute["origine"][0] - v["origine"][0]) < 0.5
    assert abs(ajoute["origine"][1] - v["origine"][1]) < 0.5
    # rien d'autre n'a été effacé
    assert sorted(s["texte"] for s in relu) == sorted([s["texte"] for s in base] + ["4521 AB 01"])
    # le texte relu est rattaché à son libellé
    assert c.valeurs_par_section(relu)["transporteur"]["immat remorque"] == "4521 AB 01"
