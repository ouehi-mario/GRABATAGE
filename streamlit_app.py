"""Application web : contrôle et correction des connaissements (QR code et PDF).

Lancement :
    streamlit run streamlit_app.py
"""
from pathlib import Path

import streamlit as st

import journal
import ocr_images
import parametres

st.set_page_config(page_title="Connaissements", page_icon=":material/local_shipping:",
                   layout="wide")
# Feuille de style unique (le thème lui-même est dans .streamlit/config.toml)
CSS = (Path(__file__).parent / "styles" / "app.css").read_text(encoding="utf-8")
st.html(f"<style>{CSS}</style>")

page = st.navigation({
    "": [
        st.Page("app_pages/accueil.py", title="Tableau de bord", icon=":material/space_dashboard:",
                default=True),
    ],
    "Contrôler": [
        st.Page("app_pages/qr_codes.py", title="Lire les QR codes", icon=":material/qr_code_scanner:"),
    ],
    "Corriger": [
        st.Page("app_pages/modifier_pdf.py", title="Modifier un PDF", icon=":material/edit_document:"),
        st.Page("app_pages/superposer_qr.py", title="Superposer un QR code", icon=":material/layers:"),
    ],
    "Suivi": [
        st.Page("app_pages/liens_documents.py", title="Originaux et modifiés",
                icon=":material/account_tree:"),
        st.Page("app_pages/historique.py", title="Historique des modifications",
                icon=":material/manage_history:"),
    ],
    "Outils": [
        st.Page("app_pages/generer_qr.py", title="Générer un QR code", icon=":material/qr_code_2:"),
        st.Page("app_pages/integrations.py", title="Intégrations et paramètres",
                icon=":material/extension:"),
    ],
})

# Personne qui travaille : notée avec chaque opération (page « Historique des modifications »).
# Avec la connexion Streamlit (st.login), c'est le compte connecté ; sinon un nom saisi ici,
# gardé pendant la session.
with st.sidebar.container(key="identite"):
    try:
        connecte = st.user.is_logged_in
    except Exception:  # connexion non configurée
        connecte = False
    if connecte:
        st.caption(f":material/person: {journal.utilisateur_courant()}")
    else:
        st.text_input("Votre nom", key="utilisateur", placeholder="Prénom Nom",
                      icon=":material/person:",
                      help="Noté avec chaque modification dans l'historique.")

# État des moteurs, sur toutes les pages : écrit avant page.run() (une page peut arrêter le
# script avec st.stop()), mais affiché en bas de la barre latérale (styles/app.css).
with st.sidebar.container(key="etat_moteurs", gap="xsmall"):
    ocr = ocr_images.disponible() and parametres.charger()["ocr_actif"]
    st.caption(":material/lock: Traitements 100 % locaux")
    st.caption(":green[:material/check_circle:] Lecture des images (OCR) active" if ocr
               else ":gray[:material/pause_circle:] Lecture des images (OCR) inactive")

page.run()
