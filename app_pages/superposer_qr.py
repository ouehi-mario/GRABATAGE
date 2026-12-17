import os

import cv2
import numpy as np
import pandas as pd
import pymupdf
import streamlit as st

import cache_docs as cache
from coherence import CORRESPONDANCES, format_qr, TITRES_SECTIONS, egal, valeur_imprimee, valeurs_par_section
import journal
from composants import choisir_document, entete, etapes, page_vide, reglages_ocr, texte_des_images
from editer_pdf import (CHAMPS_QR, SEPARATEUR_QR, decouper_qr, extraire, generer_qr_png,
                        localiser_qr, reconstruire_qr, remplacer_qr)
from lire_qrcode import CHAMPS, decoder

MM = 72 / 25.4  # points PDF par millimètre


@st.cache_data(show_spinner=False, max_entries=20)
def qr_existant(donnees: bytes, num_page: int):
    texte, rect = localiser_qr(donnees, num_page)
    return texte, (tuple(rect) if rect is not None else None)


@st.cache_data(show_spinner=False, max_entries=20)
def imprime(donnees: bytes, num_page: int, reglages: tuple) -> dict[str, dict[str, str]]:
    """Valeurs imprimées par section ; `reglages` (reglages_ocr()) fait partie de la clé
    du cache, le texte lu par OCR en dépend."""
    tous = extraire(donnees) + texte_des_images(donnees, reglages)
    return valeurs_par_section([s for s in tous if s["page"] == num_page])


@st.cache_data(show_spinner=False, max_entries=20)
def infos_pages(donnees: bytes) -> list[tuple[float, float]]:
    with pymupdf.open(stream=donnees, filetype="pdf") as doc:
        return [(p.rect.width, p.rect.height) for p in doc]


@st.cache_data(show_spinner=False, max_entries=20)
def superposer(donnees: bytes, texte: str, num_page: int, rect: tuple, fond_blanc: bool,
               correction: str) -> bytes:
    return remplacer_qr(donnees, texte, num_page, pymupdf.Rect(rect), fond_blanc, correction)


@st.cache_data(show_spinner=False, max_entries=20)
def rendu(donnees: bytes, num_page: int, dpi: int = 130) -> bytes:
    with pymupdf.open(stream=donnees, filetype="pdf") as doc:
        return doc[num_page - 1].get_pixmap(dpi=dpi).tobytes("png")


TITRE = "Superposer un QR code"
DESCRIPTION = ("Posez un QR code à jour sur le connaissement, exactement à la place de l'ancien. "
               "Son contenu est pré-rempli avec ce qui est imprimé sur le document. Pour le faire "
               "automatiquement après une correction, validez simplement sur « Modifier un PDF ».")
ICONE = ":material/layers:"

cle = choisir_document()
if cle is None:
    page_vide(TITRE, DESCRIPTION, ICONE)

entete(TITRE, DESCRIPTION, ICONE)
ETAPES = ["Vérifier le contenu", "Ajuster la position", "Contrôler l'aperçu", "Télécharger"]
zone_etapes = st.container()  # rempli en fin de page, quand l'état du QR est connu

resultat = cache.charger_resultat(cle)
version = "Original"
if resultat:
    version = st.segmented_control(
        "Partir de", ["Modifié", "Original"], default="Modifié", key=f"qr_version_{cle}",
        help="« Modifié » : le PDF validé sur la page « Modifier un PDF ».",
    ) or "Modifié"

donnees = resultat[0] if resultat and version == "Modifié" else cache.charger_pdf(cle)
nom_doc = cache.nom_document(cle)
try:
    pages = infos_pages(donnees)
except Exception as e:
    st.error(str(e), title="PDF illisible", icon=":material/error:")
    st.stop()

num_page = 1
if len(pages) > 1:
    num_page = st.selectbox("Page", range(1, len(pages) + 1), format_func=lambda n: f"Page {n}")
largeur_pt, hauteur_pt = pages[num_page - 1]

with st.spinner("Recherche du QR code existant..."):
    texte_ancien, rect_ancien = qr_existant(donnees, num_page)
valeurs_pdf = imprime(donnees, num_page, reglages_ocr())

cle_ui = f"{cle}_{version}_{num_page}"
col_reglages, col_apercu = st.columns([3, 2], gap="large")

with col_reglages:
    if texte_ancien:
        st.badge(f"QR code existant trouvé page {num_page} : le nouveau sera posé à sa place",
                 icon=":material/check_circle:", color="green")
    else:
        st.warning("Aucun QR code lisible sur cette page : choisissez la position à la main.",
                   title="Pas de QR code existant")

    # --- Contenu --------------------------------------------------------------------------
    st.subheader(":material/edit_note: 1. Contenu du QR code", anchor=False)
    sources = ["Texte du connaissement", "Texte libre"]
    if texte_ancien:
        sources.insert(1, "Ancien QR code")
    source = st.segmented_control("Pré-remplir avec", sources, default=sources[0],
                                  key=f"source_{cle_ui}") or sources[0]

    if source == "Texte libre":
        contenu = st.text_area("Texte", value=texte_ancien or "", height=120, key=f"libre_{cle_ui}")
    else:
        champs = decouper_qr(texte_ancien) if texte_ancien else [""] * len(CHAMPS)
        if len(champs) != len(CHAMPS):
            st.warning("L'ancien QR code n'a pas le format d'un connaissement : les champs "
                       "sont créés à partir du texte imprimé.")
            champs = [""] * len(CHAMPS)
        positions = list(CHAMPS_QR)
        lignes = []
        for p in positions:
            nom = CHAMPS_QR[p]
            ancien = champs[p].strip()
            section = CORRESPONDANCES.get(nom, (None, [], ""))[0]
            pdf = valeur_imprimee(valeurs_pdf, nom)
            pdf = format_qr(nom, pdf) if pdf is not None else None
            if pdf is not None and ancien and egal(nom, pdf, ancien):
                pdf = ancien  # même valeur : garder l'écriture du QR (espaces perdus par l'OCR)
            if source == "Ancien QR code":
                propose = ancien
            else:
                propose = pdf if pdf is not None else ancien
            lignes.append({"Champ": nom, "Section": TITRES_SECTIONS.get(section, "Non imprimé"),
                           "Valeur": propose, "Ancien QR": ancien,
                           "Imprimé": pdf if pdf is not None else "—"})
        tableau = st.data_editor(
            pd.DataFrame(lignes), hide_index=True,
            disabled=["Champ", "Section", "Ancien QR", "Imprimé"],
            key=f"editeur_{cle_ui}_{source}",
            column_config={"Valeur": st.column_config.TextColumn("Valeur du nouveau QR",
                                                                 required=False)},
        )
        valeurs = dict(zip(positions, tableau["Valeur"].fillna("").astype(str)))
        if any(SEPARATEUR_QR in v for v in valeurs.values()):
            st.warning("Le caractère « / » sert de séparateur : il sera remplacé par « - ».")
        contenu = reconstruire_qr(champs, valeurs)
        differents = [CHAMPS_QR[p] for p in positions
                      if champs[p].strip() and not egal(CHAMPS_QR[p], valeurs[p], champs[p].strip())]
        if texte_ancien and differents:
            st.info("Changé par rapport à l'ancien QR : " + ", ".join(differents) + ".")
        elif texte_ancien:
            st.caption("Le contenu est identique à l'ancien QR code.")
        with st.expander("Contenu encodé"):
            st.code(contenu, language=None, wrap_lines=True)

    # --- Position et apparence ---------------------------------------------------------------
    st.subheader(":material/open_with: 2. Position", anchor=False)
    if rect_ancien:
        x0, y0, x1, y1 = rect_ancien
        defaut = (x0 / MM, y0 / MM, max(x1 - x0, y1 - y0) / MM)
    else:
        defaut = (largeur_pt / MM - 45, 15.0, 35.0)
    cles_pos = [f"x_{cle_ui}", f"y_{cle_ui}", f"t_{cle_ui}"]
    if rect_ancien and st.button("Recaler sur l'ancien QR code", icon=":material/center_focus_strong:"):
        for k in cles_pos:
            st.session_state.pop(k, None)
    for k, v in zip(cles_pos, defaut):
        st.session_state.setdefault(k, round(v, 1))
    with st.container(horizontal=True):
        x_mm = st.number_input("Gauche (mm)", 0.0, largeur_pt / MM, step=0.5, key=cles_pos[0])
        y_mm = st.number_input("Haut (mm)", 0.0, hauteur_pt / MM, step=0.5, key=cles_pos[1])
        taille_mm = st.number_input("Taille (mm)", 5.0, min(largeur_pt, hauteur_pt) / MM,
                                    step=0.5, key=cles_pos[2])
    with st.container(horizontal=True, vertical_alignment="bottom"):
        fond_blanc = st.checkbox("Masquer ce qui est dessous (fond blanc)", value=True,
                                 key=f"fond_{cle_ui}")
        correction = st.segmented_control(
            "Correction d'erreurs", ["L", "M", "Q", "H"], default="M", key=f"corr_{cle_ui}",
            help="Plus la correction est élevée, plus le QR code est dense.",
        ) or "M"

rect = (x_mm * MM, y_mm * MM, (x_mm + taille_mm) * MM, (y_mm + taille_mm) * MM)

# --- Aperçu, vérification et téléchargement ----------------------------------------------
with col_apercu:
    st.subheader(":material/visibility: Aperçu et export", anchor=False)
    if not contenu.strip():
        with zone_etapes:
            etapes(ETAPES, 0)
        st.info("Renseignez le contenu pour générer le QR code.", icon=":material/edit_note:")
        st.stop()
    try:
        with st.spinner("Superposition du QR code..."):
            pdf = superposer(donnees, contenu, num_page, rect, fond_blanc, correction.lower())
    except Exception as e:
        st.error(str(e), title="Superposition impossible")
        st.stop()

    image = rendu(pdf, num_page)
    lus = decoder(cv2.imdecode(np.frombuffer(rendu(pdf, num_page, 200), np.uint8), cv2.IMREAD_COLOR))
    with zone_etapes:
        etapes(ETAPES, 3 if contenu in lus else 2)
    if contenu in lus:
        st.success("Le nouveau QR code se lit correctement sur le PDF.", title="Vérifié",
                   icon=":material/verified:")
    elif lus:
        st.warning("Un QR code lu sur la page ne correspond pas au nouveau contenu : l'ancien "
                   "est peut-être encore visible. Cochez « fond blanc » ou recalez la position.",
                   title="À vérifier")
    else:
        st.warning("Le QR code n'a pas pu être relu sur l'aperçu : agrandissez-le.",
                   title="À vérifier")

    nom = os.path.splitext(nom_doc)[0]
    with st.container(horizontal=True):
        st.download_button("Télécharger le PDF", pdf, file_name=f"{nom}_qr.pdf",
                           mime="application/pdf", type="primary", icon=":material/download:",
                           on_click=journal.ajouter, args=("superposition", nom_doc, contenu))
        st.download_button("QR code seul (PNG)", generer_qr_png(contenu, border=4, correction=correction.lower()),
                           file_name=f"{nom}_qr.png", mime="image/png", icon=":material/qr_code_2:")
    st.image(image, caption=f"Page {num_page} avec le nouveau QR code",
             alt=f"Aperçu de la page {num_page} avec le QR code superposé")
