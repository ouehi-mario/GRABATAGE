"""Tests de cache_docs.py : connaissements originaux et modifiés rangés dans deux dossiers."""
import json

import pytest

import cache_docs as cache

PDF_A, PDF_B = b"%PDF-1.4 document A", b"%PDF-1.4 document B"


@pytest.fixture(autouse=True)
def cache_temporaire(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "DOSSIER", tmp_path / "cache")
    cache._migre.clear()
    return tmp_path / "cache"


def test_original_range_sous_son_nom(cache_temporaire):
    cle = cache.enregistrer_document("ECAM SC81.pdf", PDF_A)
    assert (cache_temporaire / "originaux" / "ECAM SC81.pdf").read_bytes() == PDF_A
    assert cache.charger_pdf(cle) == PDF_A
    assert not (cache_temporaire / "modifies").exists()


def test_meme_document_ajoute_deux_fois(cache_temporaire):
    assert cache.enregistrer_document("a.pdf", PDF_A) == cache.enregistrer_document("a.pdf", PDF_A)
    assert len(list((cache_temporaire / "originaux").iterdir())) == 1


def test_meme_nom_contenu_different(cache_temporaire):
    cle_a = cache.enregistrer_document("ECAM.pdf", PDF_A)
    cle_b = cache.enregistrer_document("ECAM.pdf", PDF_B)
    assert sorted(f.name for f in (cache_temporaire / "originaux").iterdir()) == [
        "ECAM (2).pdf", "ECAM.pdf"]
    assert (cache.charger_pdf(cle_a), cache.charger_pdf(cle_b)) == (PDF_A, PDF_B)


def test_caracteres_interdits_dans_le_nom(cache_temporaire):
    cle = cache.enregistrer_document('RA N° 02 : "lot"?.PDF', PDF_A)
    assert [f.name for f in (cache_temporaire / "originaux").iterdir()] == ["RA N° 02 _ _lot__.pdf"]
    assert cache.nom_document(cle) == 'RA N° 02 : "lot"?.PDF'


def test_modifie_range_a_part_et_remplace(cache_temporaire):
    cle = cache.enregistrer_document("ECAM SC81.pdf", PDF_A)
    cache.sauver_resultat(cle, b"version 1", [], {3: "X"})
    cache.sauver_resultat(cle, b"version 2", [{"Page": 1}], {3: "Y"})
    assert [f.name for f in (cache_temporaire / "modifies").iterdir()] == ["ECAM SC81_modifie.pdf"]
    assert cache.charger_resultat(cle) == (b"version 2", [{"Page": 1}], {3: "Y"})
    assert cache.charger_pdf(cle) == PDF_A  # l'original n'est jamais touché


def test_lister(cache_temporaire):
    cle_a = cache.enregistrer_document("a.pdf", PDF_A)
    cache.enregistrer_document("b.pdf", PDF_B)
    cache.sauver_resultat(cle_a, b"modifie", [], {})
    docs = {d["nom"]: d for d in cache.lister()}
    assert docs["a.pdf"]["modifie"] == cache_temporaire / "modifies" / "a_modifie.pdf"
    assert docs["b.pdf"]["modifie"] is None
    assert docs["b.pdf"]["original"] == cache_temporaire / "originaux" / "b.pdf"


def test_supprimer(cache_temporaire):
    cle = cache.enregistrer_document("a.pdf", PDF_A)
    cache.sauver_resultat(cle, b"modifie", [], {})
    cache.supprimer(cle)
    assert cache.lister() == []
    assert not any(f.is_file() for f in cache_temporaire.rglob("*"))


def test_migration_de_l_ancien_rangement(cache_temporaire):
    import hashlib
    cache_temporaire.mkdir()
    cle = hashlib.md5(PDF_A).hexdigest()
    (cache_temporaire / f"{cle}.pdf").write_bytes(PDF_A)
    (cache_temporaire / f"{cle}_modifie.pdf").write_bytes(b"modifie")
    (cache_temporaire / f"{cle}.json").write_text(json.dumps({
        "nom": "YEYASSO.pdf", "date": "01/12/2026 10:00", "modifs": {"4": "X"},
        "resultat": {"rapport": [], "modifs": {"4": "X"}}}), encoding="utf-8")
    (cache_temporaire / "journal.json").write_text("[]", encoding="utf-8")

    docs = cache.lister()
    assert [d["nom"] for d in docs] == ["YEYASSO.pdf"]
    assert (cache_temporaire / "originaux" / "YEYASSO.pdf").read_bytes() == PDF_A
    assert (cache_temporaire / "modifies" / "YEYASSO_modifie.pdf").read_bytes() == b"modifie"
    assert cache.charger_modifs(cle) == {4: "X"}
    assert cache.charger_resultat(cle)[0] == b"modifie"
    # plus rien à plat, sauf le journal
    assert sorted(f.name for f in cache_temporaire.iterdir()) == [
        "journal.json", "modifies", "originaux", "suivi"]


def test_revenir_a_l_original(cache_temporaire):
    cle = cache.enregistrer_document("ECAM SC81.pdf", PDF_A)
    cache.sauver_modifs(cle, {3: "X"})
    cache.sauver_resultat(cle, b"modifie", [], {3: "X"})
    cache.sauver_modifs(cle, {})
    cache.supprimer_resultat(cle)
    assert cache.charger_resultat(cle) is None
    assert list((cache_temporaire / "modifies").iterdir()) == []
    assert cache.charger_pdf(cle) == PDF_A and cache.charger_modifs(cle) == {}
    assert [d["modifie"] for d in cache.lister()] == [None]
    # une nouvelle validation recrée le PDF modifié sous le même nom
    cache.sauver_resultat(cle, b"v2", [], {})
    assert [f.name for f in (cache_temporaire / "modifies").iterdir()] == ["ECAM SC81_modifie.pdf"]


def test_redepot_du_meme_contenu_repart_de_l_original(cache_temporaire):
    cle = cache.enregistrer_document("ECAM SC81.pdf", PDF_A)
    assert cache.contient(cle) and cache.cle_document(PDF_A) == cle
    cache.sauver_modifs(cle, {3: "X"})
    cache.sauver_resultat(cle, b"modifie", [], {3: "X"})
    assert cache.enregistrer_document("copie.pdf", PDF_A, repartir_de_l_original=True) == cle
    assert cache.charger_modifs(cle) == {} and cache.charger_resultat(cle) is None
    assert cache.nom_document(cle) == "copie.pdf"
    assert list((cache_temporaire / "modifies").iterdir()) == []
    assert [f.name for f in (cache_temporaire / "originaux").iterdir()] == ["ECAM SC81.pdf"]


def test_redepot_sans_option_garde_les_modifications(cache_temporaire):
    cle = cache.enregistrer_document("a.pdf", PDF_A)
    cache.sauver_modifs(cle, {3: "X"})
    cache.enregistrer_document("a.pdf", PDF_A)
    assert cache.charger_modifs(cle) == {3: "X"}


def test_nouveau_document_avec_option(cache_temporaire):
    assert not cache.contient(cache.cle_document(PDF_B))
    cle = cache.enregistrer_document("b.pdf", PDF_B, repartir_de_l_original=True)
    assert cache.contient(cle) and cache.charger_pdf(cle) == PDF_B
