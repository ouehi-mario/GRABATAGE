"""Tests de journal.py : historique des opérations, avec l'utilisateur et le détail des champs."""
import pytest

import journal


@pytest.fixture(autouse=True)
def journal_temporaire(tmp_path, monkeypatch):
    monkeypatch.setattr(journal, "FICHIER", tmp_path / "journal.json")


def test_vide():
    assert journal.lire() == []


def test_modification_de_champ():
    journal.ajouter("modification", "doc.pdf", champ="Nom chauffeur", avant="OUEDRAOGO DAOUDA",
                    apres="KONE ADAMA", utilisateur="Awa Koné")
    e = journal.lire()[0]
    assert {k: e[k] for k in ("type", "document", "champ", "avant", "apres", "utilisateur")} == {
        "type": "modification", "document": "doc.pdf", "champ": "Nom chauffeur",
        "avant": "OUEDRAOGO DAOUDA", "apres": "KONE ADAMA", "utilisateur": "Awa Koné"}


def test_operation_sans_champ():
    journal.ajouter("validation", "doc.pdf", "2 modification(s)", utilisateur="Awa Koné")
    assert "champ" not in journal.lire()[0]


def test_utilisateur_hors_application():
    journal.ajouter("ajout", "doc.pdf")  # pas de session Streamlit : pas de nom
    assert journal.lire()[0]["utilisateur"] == ""


def test_plus_recente_en_premier_et_taille_max(monkeypatch):
    monkeypatch.setattr(journal, "TAILLE_MAX", 3)
    for n in range(5):
        journal.ajouter("ajout", f"doc{n}.pdf", utilisateur="x")
    assert [e["document"] for e in journal.lire()] == ["doc4.pdf", "doc3.pdf", "doc2.pdf"]
    assert [e["document"] for e in journal.lire(1)] == ["doc4.pdf"]


def test_types_connus():
    assert journal.TYPES_CHAMP <= set(journal.TYPES)
