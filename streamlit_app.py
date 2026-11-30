"""Application web : contrôle et correction des connaissements (QR code et PDF).

Lancement :
    streamlit run streamlit_app.py
"""
import streamlit as st

import ocr_images
import parametres

st.set_page_config(page_title="Connaissements", page_icon=":material/local_shipping:",
                   layout="wide")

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
    "Outils": [
        st.Page("app_pages/generer_qr.py", title="Générer un QR code", icon=":material/qr_code_2:"),
        st.Page("app_pages/integrations.py", title="Intégrations et paramètres",
                icon=":material/extension:"),
    ],
})

# État des moteurs, sous le menu, sur toutes les pages (avant page.run() : une page
# peut arrêter le script avec st.stop())
with st.sidebar:
    ocr = ocr_images.disponible() and parametres.charger()["ocr_actif"]
    st.caption(":material/lock: Traitements 100 % locaux  \n"
               + (":green[:material/check_circle:] Lecture des images (OCR) active" if ocr
                  else ":gray[:material/pause_circle:] Lecture des images (OCR) inactive"))

page.run()
