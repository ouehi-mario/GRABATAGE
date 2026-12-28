"""Tests de liens.py : lien entre connaissements originaux et modifiés par le N°."""
import liens
from connaissement import QR, spans

N_ORIG, N_MODIF = "SC120104-2026-2-80", "SC120104-2026-2-74"


def fiche(cle, remplacements_modifie=None, original=None, valide=True):
    o = liens.valeurs(spans(original))
    m = liens.valeurs(spans(remplacements_modifie)) if valide else None
    return liens.Fiche(cle, f"{cle}.pdf", o, m)


def test_valeurs_imprimees():
    v = liens.valeurs(spans())
    assert v[liens.NUMERO] == N_ORIG
    assert v["Chauffeur"] == "OUEDRAOGO DAOUDA"
    assert v["Poids net (kg)"] == "44 957,50"
    assert "Code magasin" not in liens.CHAMPS  # non imprimé sur la fiche


def test_valeurs_premiere_page_avec_numero():
    page2 = [dict(s, page=2) for s in spans({N_ORIG: N_MODIF})]
    sans_numero = [s for s in spans() if s["texte"] != N_ORIG]
    assert liens.valeurs(sans_numero + page2)[liens.NUMERO] == N_MODIF


def test_numero_qr():
    assert liens.numero_qr(["https://exemple.com", QR]) == N_ORIG
    assert liens.numero_qr(["texte libre"]) is None
    assert liens.numero_qr([]) is None


def test_numero_change_et_changements():
    f = fiche("a", {N_ORIG: N_MODIF, "OUEDRAOGO DAOUDA": "KONE ADAMA"})
    assert (f.numero_original, f.numero_modifie, f.numero_change) == (N_ORIG, N_MODIF, True)
    assert f.changements == [(liens.NUMERO, N_ORIG, N_MODIF),
                             ("Chauffeur", "OUEDRAOGO DAOUDA", "KONE ADAMA")]


def test_poids_au_format_different_non_compte_comme_change():
    assert liens.differences({"Poids net (kg)": "44 957,50"}, {"Poids net (kg)": "44957.5"}) == []


def test_pas_encore_valide():
    f = fiche("a", valide=False)
    assert (f.numero_modifie, f.numero_change, f.changements, f.qr_a_jour) == (None, False, [], None)


def test_numero_illisible_dans_le_texte_pris_du_qr():
    f = liens.Fiche("a", "a.pdf", {}, {}, qr_original=N_ORIG, qr_modifie=N_MODIF)
    assert (f.numero_original, f.numero_modifie) == (N_ORIG, N_MODIF)


def test_qr_a_jour():
    f = fiche("a", {N_ORIG: N_MODIF})
    f.qr_modifie = N_MODIF
    assert f.qr_a_jour is True
    f.qr_modifie = N_ORIG
    assert f.qr_a_jour is False


def test_relier_modifie_ajoute_de_nouveau():
    # A est modifié en N_MODIF ; B est ce PDF modifié ajouté de nouveau (son original = N_MODIF)
    a = fiche("a", {N_ORIG: N_MODIF})
    b = fiche("b", original={N_ORIG: N_MODIF}, valide=False)
    c = fiche("c", original={N_ORIG: "SC999"}, valide=False)
    assert liens.relier([a, b, c]) == [("a", "b", N_MODIF)]
    assert (a.reutilise_par, b.derive_de, c.derive_de) == (["b"], ["a"], [])


def test_relier_meme_document_ignore():
    a = fiche("a")  # modifié sans changer de N°
    assert liens.relier([a]) == []


def test_relier_ignore_les_espaces_et_la_casse():
    a = liens.Fiche("a", "a.pdf", {liens.NUMERO: "x1"}, {liens.NUMERO: "sc 12"})
    b = liens.Fiche("b", "b.pdf", {liens.NUMERO: "SC12"})
    assert liens.relier([a, b]) == [("a", "b", "sc 12")]


def test_graphe():
    a = fiche("a", {N_ORIG: N_MODIF})
    b = fiche("b", original={N_ORIG: N_MODIF}, valide=False)
    dot = liens.graphe([a, b], liens.relier([a, b]))
    assert dot.startswith("digraph {") and dot.endswith("}")
    assert '"o_a" -> "m_a"' in dot and '"m_a" -> "o_b" [style=dashed' in dot
    assert '"m_b"' not in dot  # b n'a pas de version modifiée


def test_graphe_echappe_les_guillemets():
    f = liens.Fiche("a", 'lot "A".pdf', {liens.NUMERO: "1"})
    assert 'lot \\"A\\".pdf' in liens.graphe([f], [])
