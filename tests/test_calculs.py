"""Tests de calculs.py : Coût de transport théorique = Poids net chargé × Coût TKM."""
import pytest

import calculs
from connaissement import index_de, morceau, spans


@pytest.mark.parametrize("poids, tkm, attendu", [
    ("36 939,84", "7,14", "263 750"),     # montants imprimés sur de vrais connaissements
    ("46 591,58", "19,43", "905 274"),
    ("40 759,94", "15,71", "640 339"),
    ("44 957,50", "7,14", "320 997"),     # 320 996,55 : arrondi au franc supérieur
    ("100", "0,5", "50"),
    ("0,00", "7,14", "0"),
    ("1 000 000", "7,14", "7 140 000"),
])
def test_cout_transport(poids, tkm, attendu):
    assert calculs.cout_transport(poids, tkm) == attendu


@pytest.mark.parametrize("poids, tkm", [("", "7,14"), ("44 957,50", ""), ("abc", "7,14"),
                                        ("44 957,50", "7,14 FCFA")])
def test_cout_transport_valeur_illisible(poids, tkm):
    assert calculs.cout_transport(poids, tkm) is None


def connaissement_avec_cout(cout="320 997"):
    """Connaissement de test avec la ligne « Coût de transport théorique »."""
    return spans() + [morceau(505, 72, "Coût de transport théorique :"), morceau(505, 274, cout),
                      morceau(505, 316, "FCFA")]


def test_champs_reperes():
    tous = connaissement_avec_cout()
    assert calculs.champs_cout_transport(tous) == [calculs.CoutTransport(
        cout=index_de(tous, "320 997"), poids=index_de(tous, "44 957,50"),
        tkm=index_de(tous, "7,14"))]


def test_pas_de_cout_imprime():
    assert calculs.champs_cout_transport(spans()) == []


def test_une_entree_par_page():
    page1 = connaissement_avec_cout()
    tous = page1 + [dict(s, page=2) for s in page1]
    champs = calculs.champs_cout_transport(tous)
    assert [tous[c.cout]["page"] for c in champs] == [1, 2]
    assert champs[1].cout == champs[0].cout + len(page1)


class TestRecalculer:
    def setup_method(self):
        self.tous = connaissement_avec_cout()
        self.champs = calculs.champs_cout_transport(self.tous)
        self.cout = self.champs[0].cout

    def test_document_coherent_sans_modification(self):
        modifs = {}
        assert calculs.recalculer(self.tous, modifs, self.champs) == []
        assert modifs == {}

    def test_poids_modifie(self):
        modifs = {index_de(self.tous, "44 957,50"): "46 591,58"}
        assert calculs.recalculer(self.tous, modifs, self.champs) == [self.cout]
        assert modifs[self.cout] == "332 664"          # 46 591,58 × 7,14 = 332 663,88

    def test_tkm_modifie(self):
        modifs = {index_de(self.tous, "7,14"): "15,71"}
        calculs.recalculer(self.tous, modifs, self.champs)
        assert modifs[self.cout] == "706 282"          # 44 957,50 × 15,71 = 706 282,33

    def test_saisie_manuelle_du_cout_remplacee(self):
        modifs = {self.cout: "294 960"}
        assert calculs.recalculer(self.tous, modifs, self.champs) == [self.cout]
        assert self.cout not in modifs                 # le calcul redonne le texte imprimé

    def test_retour_a_la_valeur_d_origine(self):
        i_poids = index_de(self.tous, "44 957,50")
        modifs = {i_poids: "46 591,58"}
        calculs.recalculer(self.tous, modifs, self.champs)
        del modifs[i_poids]
        assert calculs.recalculer(self.tous, modifs, self.champs) == [self.cout]
        assert modifs == {}

    def test_cout_imprime_faux_corrige(self):
        tous = connaissement_avec_cout("294 960")
        modifs = {}
        calculs.recalculer(tous, modifs, calculs.champs_cout_transport(tous))
        assert modifs == {index_de(tous, "294 960"): "320 997"}

    def test_poids_illisible_cout_inchange(self):
        modifs = {index_de(self.tous, "44 957,50"): ""}
        assert calculs.recalculer(self.tous, modifs, self.champs) == []
        assert self.cout not in modifs

    def test_idempotent(self):
        modifs = {index_de(self.tous, "7,14"): "15,71"}
        calculs.recalculer(self.tous, modifs, self.champs)
        avant = dict(modifs)
        assert calculs.recalculer(self.tous, modifs, self.champs) == []
        assert modifs == avant
