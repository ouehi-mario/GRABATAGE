"""Tests de coherence.py : contrôle du QR code d'un connaissement avec le texte imprimé.

Les connaissements sont construits par tests/connaissement.py (aucun document client).
"""
import pymupdf
import pytest

import coherence as c
from connaissement import QR, MISE_EN_PAGE, TAILLE, copie, index_de, morceau, spans


def statuts(resultat):
    return {r["Champ"]: r["Statut"] for r in resultat}


# --- Comparaison des valeurs -----------------------------------------------------------------
class TestComparaisonValeurs:
    @pytest.mark.parametrize("texte, attendu", [
        ("N° Connaissement :", "n connaissement"),
        ("Représentant          :", "representant"),
        ("Lieu d'arrivée", "lieu d arrivee"),
        ("Poids net (Kg)", "poids net kg"),
        ("Contact(s)", "contact s"),
    ])
    def test_cle_sans_accents_ni_ponctuation(self, texte, attendu):
        assert c._cle(texte) == attendu

    @pytest.mark.parametrize("texte, attendu", [
        ("44 957,50", 44957.5), ("44957.50", 44957.5), ("778", 778.0), ("-12,5", -12.5),
        ("FCFA", None), ("", None),
    ])
    def test_nombre_au_format_francais_ou_qr(self, texte, attendu):
        assert c._nombre(texte) == attendu

    def test_poids_egal_quel_que_soit_le_format(self):
        assert c.egal("Poids net (kg)", "44957.50", "44 957,50")
        assert c.egal("Poids net (kg)", "44957.5", "44 957,50")
        assert not c.egal("Poids net (kg)", "44957.50", "44 957,51")

    def test_poids_non_numerique_compare_comme_du_texte(self):
        assert c.egal("Poids net (kg)", "N/A", "n/a")
        assert not c.egal("Poids net (kg)", "N/A", "44 957,50")

    def test_texte_sans_tenir_compte_de_la_casse_ni_des_espaces(self):
        # l'OCR des images collées perd souvent les espaces
        assert c.egal("Chauffeur", "SEKOU BAMBA", "SEKOUBAMBA")
        assert c.egal("Chauffeur", "Sekou  Bamba ", "SEKOU BAMBA")
        assert not c.egal("Chauffeur", "SEKOU BAMBA", "SEKOU BAMBO")

    def test_champ_inconnu_compare_comme_du_texte(self):
        assert c.egal("Champ inconnu", "abc", "ABC")

    @pytest.mark.parametrize("champ, imprime, attendu", [
        ("Poids net (kg)", "46 591,58", "46591.58"),
        ("Poids net (kg)", " 778 ", "778"),
        ("Poids net (kg)", "inconnu", "inconnu"),   # pas un nombre : gardé tel quel
        ("Chauffeur", " KONE ADAMA ", "KONE ADAMA"),
    ])
    def test_format_qr(self, champ, imprime, attendu):
        assert c.format_qr(champ, imprime) == attendu


# --- Découpage en sections -------------------------------------------------------------------
class TestSections:
    def test_sections_dans_l_ordre_du_document(self):
        sections = c.decouper_sections(spans())
        assert list(sections) == [1]
        assert [nom for nom, _ in sections[1]] == [
            "entete", "expediteur", "transporteur", "destinataire", "quantites", "transport",
            "signatures"]

    def test_section_reconnue_sans_son_titre(self):
        # titre « TRANSPORTEUR » collé en image (absent du texte) : reconnu par ses libellés
        sans_titre = [s for s in spans() if s["texte"] != "TRANSPORTEUR"]
        noms = [nom for nom, _ in c.decouper_sections(sans_titre)[1]]
        assert "transporteur" in noms
        par_section = c.valeurs_par_section(sans_titre)
        assert par_section["transporteur"]["nom chauffeur"] == "OUEDRAOGO DAOUDA"

    def test_pas_de_retour_a_une_section_precedente(self):
        # un libellé propre à l'expéditeur imprimé après le destinataire reste au destinataire
        liste = spans() + [morceau(372, 31, "Contact(s) :"), morceau(372, 110, "01 02 03 04")]
        par_section = c.valeurs_par_section(liste)
        assert par_section["expediteur"]["contact s"] == "07 07 05 32 02"
        assert par_section["destinataire"]["contact s"] == "01 02 03 04"

    def test_sections_par_page(self):
        page2 = [dict(s, page=2) for s in spans()]
        sections = c.decouper_sections(spans() + page2)
        assert list(sections) == [1, 2]
        assert [n for n, _ in sections[1]] == [n for n, _ in sections[2]]


# --- Valeurs imprimées par section -----------------------------------------------------------
class TestValeursParSection:
    def test_libelles_communs_ranges_dans_leur_section(self):
        # « Représentant », « Adresse » et « Magasin » existent chez l'expéditeur et chez
        # le destinataire : chacun doit garder sa valeur
        v = c.valeurs_par_section(spans())
        assert v["expediteur"]["representant"] == "DOUMBIA ASSATA"
        assert v["destinataire"]["representant"] == "Mr PLANTY AUGUSTIN"
        assert v["expediteur"]["adresse"] == "26 BP 988 Abidjan"
        assert v["destinataire"]["adresse"] == "01 BP 4574 ABIDJAN 01"
        assert v["expediteur"]["magasin"] == "MAGASIN 13 DE MEAGUI"
        assert v["destinataire"]["magasin"] == "UA31"

    def test_code_et_valeurs_des_libelles(self):
        v = c.valeurs_par_section(spans())
        assert v["entete"]["n connaissement"] == "SC120104-2026-2-80"
        assert v["expediteur"]["expediteur"] == "SC120104"
        assert v["destinataire"]["destinataire"] == "350"
        assert v["transport"]["lieu de depart"] == "MEAGUI"
        assert v["transporteur"] == {
            "nom transporteur": "SOMKETA", "immat vehicule": "AA 621 HN 01",
            "immat remorque": "AA 735 EX 01", "nom chauffeur": "OUEDRAOGO DAOUDA"}

    def test_tableau_des_quantites_par_colonne(self):
        q = c.valeurs_par_section(spans())["quantites"]
        assert q["poids net kg | quantite chargee"] == "44 957,50"
        assert q["poids net kg | quantite receptionnee"] == "0,00"
        assert q["poids brut kg | certification"] == "RAINFOREST"
        assert q["nombre de sacs | quantite receptionnee"] == "0"
        # sans colonne : la quantité chargée, celle du QR code (coherence.COLONNE_QR)
        assert q["poids net kg"] == "44 957,50"
        assert q["nombre de sacs"] == "778"

    def test_valeur_imprimee_un_peu_plus_bas(self):
        # le libellé est seul sur sa ligne, sa valeur est imprimée juste en dessous
        liste = [m for m in spans() if m["texte"] not in ("Nom Chauffeur :", "OUEDRAOGO DAOUDA")]
        liste += [morceau(290, 31, "Nom Chauffeur :"), morceau(300, 120, "KONE ADAMA")]
        assert c.valeurs_par_section(liste)["transporteur"]["nom chauffeur"] == "KONE ADAMA"

    def test_valeur_trop_basse_non_rattachee(self):
        decalage = c.ECART_VALEUR_DECALEE + 5
        liste = [m for m in spans() if m["texte"] not in ("Nom Chauffeur :", "OUEDRAOGO DAOUDA")]
        liste += [morceau(290, 31, "Nom Chauffeur :"), morceau(290 + decalage, 120, "KONE ADAMA")]
        assert "nom chauffeur" not in c.valeurs_par_section(liste)["transporteur"]

    def test_index_des_morceaux(self):
        liste = spans()
        v = c.valeurs_par_section(liste, index=True)
        assert v["transporteur"]["nom chauffeur"] == index_de(liste, "OUEDRAOGO DAOUDA")

    def test_valeur_imprimee_cherchee_dans_sa_section_seulement(self):
        v = c.valeurs_par_section(spans())
        assert c.valeur_imprimee(v, "Chauffeur") == "OUEDRAOGO DAOUDA"
        assert c.valeur_imprimee(v, "Code destinataire") == "350"
        assert c.valeur_imprimee(v, "Code magasin") is None       # non imprimé
        assert c.valeur_imprimee(v, "Champ inconnu") is None
        sans_transporteur = {k: d for k, d in v.items() if k != "transporteur"}
        assert c.valeur_imprimee(sans_transporteur, "Chauffeur") is None


# --- Contrôle QR code / texte imprimé ------------------------------------------------------
class TestComparer:
    def test_connaissement_conforme(self):
        resultat = c.comparer(QR, spans())
        assert c.nb_differences(resultat) == 0
        assert statuts(resultat) == {
            "N° connaissement": c.CONFORME, "Code expéditeur": c.CONFORME,
            "Origine": c.CONFORME, "Code magasin": c.NON_IMPRIME,
            "Transporteur": c.CONFORME, "Immat. véhicule": c.CONFORME,
            "Immat. remorque": c.CONFORME, "Chauffeur": c.CONFORME,
            "Code destinataire": c.CONFORME, "Poids net (kg)": c.CONFORME}

    def test_lignes_du_resultat(self):
        ligne = next(r for r in c.comparer(QR, spans()) if r["Champ"] == "Poids net (kg)")
        assert ligne == {"Champ": "Poids net (kg)", "Section": "Quantités", "QR code": "44957.50",
                         "Texte imprimé": "44 957,50", "Lu sur": "texte", "Statut": c.CONFORME}

    def test_valeur_differente(self):
        resultat = c.comparer(QR, spans({"OUEDRAOGO DAOUDA": "KONE ADAMA"}))
        assert c.nb_differences(resultat) == 1
        ligne = next(r for r in resultat if r["Champ"] == "Chauffeur")
        assert (ligne["Statut"], ligne["QR code"], ligne["Texte imprimé"]) == (
            c.DIFFERENT, "OUEDRAOGO DAOUDA", "KONE ADAMA")

    def test_poids_different(self):
        resultat = c.comparer(QR, spans({"44 957,50": "44 000,00"}))
        assert statuts(resultat)["Poids net (kg)"] == c.DIFFERENT

    def test_valeur_introuvable(self):
        sans_chauffeur = [s for s in spans() if s["texte"] != "OUEDRAOGO DAOUDA"]
        resultat = c.comparer(QR, sans_chauffeur)
        assert statuts(resultat)["Chauffeur"] == c.INTROUVABLE
        assert c.nb_differences(resultat) == 0

    def test_valeur_lue_sur_une_image(self):
        # bloc Transporteur collé en image : lu par OCR, sans les espaces
        liste = spans({"OUEDRAOGO DAOUDA": "OUEDRAOGODAOUDA"}, ocr={"OUEDRAOGO DAOUDA"})
        ligne = next(r for r in c.comparer(QR, liste) if r["Champ"] == "Chauffeur")
        assert ligne["Lu sur"] == "image (OCR)"
        assert ligne["Statut"] == c.CONFORME

    @pytest.mark.parametrize("qr", ["https://exemple.com", "A/B/C", QR + "/en trop"])
    def test_qr_qui_n_est_pas_un_connaissement(self, qr):
        assert c.comparer(qr, spans()) is None

    def test_spans_d_une_autre_page_ignores_si_filtres(self):
        # l'appelant passe les morceaux de la page du QR code (comme composants.etat_document)
        page2 = [dict(s, page=2) for s in spans({"OUEDRAOGO DAOUDA": "KONE ADAMA"})]
        tous = spans() + page2
        assert c.nb_differences(c.comparer(QR, [s for s in tous if s["page"] == 1])) == 0
        assert c.nb_differences(c.comparer(QR, [s for s in tous if s["page"] == 2])) == 1


# --- QR code corrigé avec le texte imprimé -------------------------------------------------
class TestQrCorrige:
    def test_rien_a_changer_si_conforme(self):
        nouveau, changes = c.qr_corrige(QR, spans())
        assert (nouveau, changes) == (QR, [])

    def test_champ_remplace_par_le_texte_imprime(self):
        nouveau, changes = c.qr_corrige(QR, spans({"OUEDRAOGO DAOUDA": "KONE ADAMA"}))
        assert changes == [("Chauffeur", "OUEDRAOGO DAOUDA", "KONE ADAMA")]
        assert nouveau.split("/")[10] == "KONE ADAMA"
        # les autres parties, non contrôlées comprises, sont gardées
        assert [p for k, p in enumerate(nouveau.split("/")) if k != 10] == \
               [p for k, p in enumerate(QR.split("/")) if k != 10]

    def test_poids_au_format_du_qr(self):
        nouveau, changes = c.qr_corrige(QR, spans({"44 957,50": "46 591,58"}))
        assert changes == [("Poids net (kg)", "44957.50", "46591.58")]
        assert nouveau.split("/")[12] == "46591.58"

    def test_champ_complete_par_des_espaces_garde_sa_longueur(self):
        nouveau, _ = c.qr_corrige(QR, spans({"AA 735 EX 01": "AB 12"}))
        ancien = QR.split("/")[9]
        assert nouveau.split("/")[9] == "AB 12".ljust(len(ancien))

    def test_separateur_dans_la_valeur_remplace(self):
        nouveau, _ = c.qr_corrige(QR, spans({"OUEDRAOGO DAOUDA": "KONE/ADAMA"}))
        assert nouveau.split("/")[10] == "KONE-ADAMA"
        assert len(nouveau.split("/")) == len(QR.split("/"))

    def test_champ_introuvable_garde_sa_valeur(self):
        sans_chauffeur = [s for s in spans() if s["texte"] != "OUEDRAOGO DAOUDA"]
        nouveau, changes = c.qr_corrige(QR, sans_chauffeur)
        assert (nouveau, changes) == (QR, [])

    def test_qr_qui_n_est_pas_un_connaissement(self):
        assert c.qr_corrige("https://exemple.com", spans()) == (None, [])

    def test_qr_corrige_devient_conforme(self):
        liste = spans({"OUEDRAOGO DAOUDA": "KONE ADAMA", "44 957,50": "46 591,58"})
        nouveau, _ = c.qr_corrige(QR, liste)
        assert c.nb_differences(c.comparer(nouveau, liste)) == 0


# --- De bout en bout, sur un vrai PDF ---------------------------------------------------------
def pdf_connaissement(remplacements=None):
    """PDF généré avec PyMuPDF, avec la mise en page du connaissement de test."""
    remplacements = remplacements or {}
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for y, x, texte in MISE_EN_PAGE:
        page.insert_text((x, y), remplacements.get(texte, texte), fontsize=TAILLE, fontname="helv")
    donnees = doc.tobytes()
    doc.close()
    return donnees


class TestDeBoutEnBout:
    def test_pdf_conforme(self):
        from editer_pdf import extraire
        resultat = c.comparer(QR, extraire(pdf_connaissement()))
        assert {s for s in statuts(resultat).values()} == {c.CONFORME, c.NON_IMPRIME}

    def test_pdf_corrige_puis_qr_mis_a_jour(self):
        from editer_pdf import appliquer, extraire
        donnees = pdf_connaissement()
        liste = extraire(donnees)
        # correction du chauffeur dans le PDF, comme sur la page « Modifier un PDF »
        pdf, _ = appliquer(donnees, [(liste[index_de(liste, "OUEDRAOGO DAOUDA")], "KONE ADAMA")])
        relu = extraire(pdf)
        assert statuts(c.comparer(QR, relu))["Chauffeur"] == c.DIFFERENT
        nouveau, changes = c.qr_corrige(QR, relu)
        assert changes == [("Chauffeur", "OUEDRAOGO DAOUDA", "KONE ADAMA")]
        assert c.nb_differences(c.comparer(nouveau, relu)) == 0

    def test_independance_des_donnees_de_test(self):
        # les fonctions testées ne modifient pas les morceaux reçus
        liste = spans()
        avant = copie(liste)
        c.comparer(QR, liste)
        c.qr_corrige(QR, liste)
        c.valeurs_par_section(liste)
        assert liste == avant
