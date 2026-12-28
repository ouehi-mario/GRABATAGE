import importlib.metadata
import io
import os
import subprocess
import sys
import time

import numpy as np
import streamlit as st

import cache_docs as cache
import journal
import ocr_images
import parametres
from composants import confirmer, entete

entete("Intégrations et paramètres",
       "Moteurs utilisés par l'application, leur état, et les réglages des traitements.",
       ":material/extension:")


def version(*paquets: str) -> str | None:
    """Version du premier paquet installé parmi `paquets` (un même module peut venir de
    plusieurs paquets : opencv-python sur Streamlit Cloud, opencv-python-headless en local)."""
    for paquet in paquets:
        try:
            return importlib.metadata.version(paquet)
        except importlib.metadata.PackageNotFoundError:
            continue
    return None


def commande_installation(paquet: str) -> str:
    """Commande pip pour l'interpréteur qui fait tourner l'application (Windows ou Linux).

    rapidocr_onnxruntime dépend d'opencv-python : si c'est opencv-python-headless qui est
    installé, --no-deps évite d'installer un second OpenCV par-dessus (ses autres
    dépendances sont déjà dans requirements.txt)."""
    sans_dependances = " --no-deps" if version("opencv-python-headless") else ""
    return subprocess.list2cmdline([sys.executable]) + f" -m pip install{sans_dependances} {paquet}"


# --- Tests réels de chaque moteur -----------------------------------------------------------
def tester_pdf() -> str:
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Test connaissement", fontsize=12)
    lu = pymupdf.open(stream=doc.tobytes(), filetype="pdf")[0].get_text().strip()
    if lu != "Test connaissement":
        raise RuntimeError(f"texte relu inattendu : {lu!r}")
    return "PDF créé, écrit puis relu correctement."


def tester_qr() -> str:
    import segno
    from lire_qrcode import decoder
    import cv2
    tampon = io.BytesIO()
    segno.make("SC-TEST/123/OK", error="m").save(tampon, kind="png", scale=8, border=4)
    img = cv2.imdecode(np.frombuffer(tampon.getvalue(), np.uint8), cv2.IMREAD_COLOR)
    lus = decoder(img)
    if lus != ["SC-TEST/123/OK"]:
        raise RuntimeError(f"contenu relu inattendu : {lus}")
    return "QR code généré (segno) puis relu (OpenCV) correctement."


def tester_ocr() -> str:
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=120)
    page.insert_text((20, 60), "DESTINATAIRE 350", fontsize=20)
    pix = page.get_pixmap(dpi=150)
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3]
    debut = time.perf_counter()
    lus, _ = ocr_images._ocr()(np.ascontiguousarray(img[:, :, ::-1]))
    texte = " ".join(t for _, t, _ in lus or [])
    if "350" not in texte or "DESTINATAIRE" not in texte.replace(" ", ""):
        raise RuntimeError(f"texte lu inattendu : {texte!r}")
    return f"Texte lu sur une image : « {texte} » ({time.perf_counter() - debut:.1f} s)."


def tester_polices() -> str:
    from editer_pdf import _polices_windows
    n = len(_polices_windows())
    if not n:
        raise RuntimeError("aucune police système trouvée")
    return f"{n} polices système disponibles pour réécrire le texte à l'identique."


p = parametres.charger()
ocr_installe = ocr_images.disponible()

MOTEURS = [
    {
        "nom": "PyMuPDF", "icone": ":material/picture_as_pdf:", "paquet": "pymupdf",
        "role": "Lecture du texte des PDF, réécriture des champs, aperçus, insertion des QR codes.",
        "utilise": "Modifier un PDF · Superposer un QR code · Lire les QR codes",
        "test": tester_pdf, "etat": "actif",
    },
    {
        "nom": "OpenCV", "icone": ":material/qr_code_scanner:",
        "paquet": ("opencv-python", "opencv-python-headless", "opencv-contrib-python"),
        "role": "Détection et décodage des QR codes sur les photos et les pages de PDF.",
        "utilise": "Lire les QR codes · Contrôle QR · Superposer un QR code",
        "test": tester_qr, "etat": "actif",
    },
    {
        "nom": "RapidOCR", "icone": ":material/document_scanner:", "paquet": "rapidocr_onnxruntime",
        "role": "Lecture du texte des images collées dans les PDF (ex. bloc Transporteur, "
                "ligne Destinataire), pour les contrôler et les modifier.",
        "utilise": "Contrôle QR · Modifier un PDF · Superposer un QR code",
        "test": tester_ocr,
        "etat": "actif" if ocr_installe and p["ocr_actif"] else ("desactive" if ocr_installe else "absent"),
        "installation": commande_installation("rapidocr_onnxruntime"),
    },
    {
        "nom": "segno", "icone": ":material/qr_code_2:", "paquet": "segno",
        "role": "Création des QR codes (PNG, SVG) et des QR superposés sur les connaissements.",
        "utilise": "Générer un QR code · Superposer un QR code",
        "test": tester_qr, "etat": "actif",
    },
    {
        "nom": "Polices système", "icone": ":material/font_download:", "paquet": None,
        "role": "Polices utilisées quand celle du PDF n'est pas réutilisable, pour garder le "
                "même rendu du texte modifié.",
        "utilise": "Modifier un PDF",
        "test": tester_polices, "etat": "actif",
    },
]
ETATS = {
    "actif": ("Actif", ":material/check_circle:", "green"),
    "desactive": ("Désactivé", ":material/pause_circle:", "gray"),
    "absent": ("Non installé", ":material/error:", "red"),
}

onglet = st.segmented_control(
    "Rubrique", [":material/extension: Moteurs", ":material/tune: Paramètres",
                 ":material/database: Stockage"],
    default=":material/extension: Moteurs", key="rubrique_integrations",
    label_visibility="collapsed",
) or ":material/extension: Moteurs"

# --- Moteurs ---------------------------------------------------------------------------------
if onglet.endswith("Moteurs"):
    st.info("Tous les traitements tournent sur ce poste : aucun service en ligne, aucune clé "
            "d'API, aucun document envoyé à l'extérieur.", icon=":material/lock:",
            title="Fonctionnement 100 % local")
    with st.container(horizontal=True, gap="medium"):
        for m in MOTEURS:
            libelle, icone_etat, couleur = ETATS[m["etat"]]
            paquets = m["paquet"] if isinstance(m["paquet"], tuple) else (m["paquet"],)
            v = version(*paquets) if m["paquet"] else None
            with st.container(border=True, width=360, height="stretch"):
                with st.container(horizontal=True, vertical_alignment="center"):
                    st.markdown(f"#### {m['icone']} {m['nom']}")
                    st.space("stretch")
                    st.badge(libelle, icon=icone_etat, color=couleur)
                st.caption(m["role"])
                st.markdown(f":gray[:material/apps: {m['utilise']}]  \n"
                            f":gray[:material/lock: Accès : fichiers ouverts dans l'application, "
                            f"aucun accès réseau]"
                            + (f"  \n:gray[:material/sell: Version {v}]" if v else ""))
                if m["etat"] == "absent":
                    st.caption("Pour l'installer sur ce poste, lancez dans un terminal (en ligne, "
                               "il est installé d'après requirements.txt) :")
                    st.code(m["installation"], language=None, wrap_lines=True)
                elif m["etat"] == "desactive":
                    st.caption("Réactivez-le dans l'onglet « Paramètres ».")
                if st.button("Tester", key=f"test_{m['nom']}", icon=":material/play_arrow:",
                             disabled=m["etat"] == "absent"):
                    with st.spinner(f"Test de {m['nom']}..."):
                        try:
                            st.success(m["test"](), icon=":material/check_circle:")
                        except Exception as e:
                            st.error(f"Le test a échoué : {e}", icon=":material/error:")

# --- Paramètres ------------------------------------------------------------------------------
elif onglet.endswith("Paramètres"):
    with st.form("parametres", border=True):
        st.markdown("**:material/document_scanner: Lecture des images collées (OCR)**")
        ocr_actif = st.toggle("Lire le texte des images collées dans les PDF", value=p["ocr_actif"],
                              disabled=not ocr_installe,
                              help="Désactivé : les champs en image restent « Introuvables » "
                                   "et ne sont ni contrôlés ni modifiables.")
        confiance = st.slider("Confiance minimale d'un texte lu", 0.5, 0.99,
                              float(p["ocr_confiance"]), 0.01, disabled=not ocr_installe,
                              help="Plus elle est haute, moins l'OCR propose de textes, mais "
                                   "plus ils sont fiables.")
        st.markdown("**:material/qr_code_scanner: Lecture des QR codes**")
        dpi = st.select_slider("Résolution de lecture des pages PDF", [150, 200, 300],
                               value=int(p["qr_dpi"]),
                               format_func=lambda d: f"{d} dpi",
                               help="Augmentez-la si un petit QR code n'est pas lu (plus lent).")
        if st.form_submit_button("Enregistrer", type="primary", icon=":material/save:"):
            nouveaux = {"ocr_actif": ocr_actif, "ocr_confiance": round(confiance, 2), "qr_dpi": dpi}
            if nouveaux != {k: p[k] for k in nouveaux}:
                parametres.sauver(nouveaux)
                journal.ajouter("parametres", detail=", ".join(
                    f"{k} = {v}" for k, v in nouveaux.items() if p[k] != v))
                st.toast("Paramètres enregistrés.", icon=":material/check_circle:")
            else:
                st.toast("Aucun changement.", icon=":material/info:")
    if st.button("Rétablir les valeurs par défaut", icon=":material/restart_alt:", type="tertiary"):
        parametres.sauver(parametres.DEFAUTS)
        journal.ajouter("parametres", detail="valeurs par défaut")
        st.toast("Valeurs par défaut rétablies.", icon=":material/restart_alt:")
        st.rerun()

# --- Stockage --------------------------------------------------------------------------------
else:
    docs = cache.lister()
    taille = (sum(f.stat().st_size for f in cache.DOSSIER.rglob("*") if f.is_file())
              if cache.DOSSIER.exists() else 0)
    with st.container(horizontal=True, gap="medium"):
        st.metric("Connaissements originaux", len(docs), icon=":material/folder:", border=True)
        st.metric("Connaissements modifiés", sum(1 for d in docs if d["modifie"]),
                  icon=":material/folder_special:", border=True)
        st.metric("Espace utilisé", f"{taille / 1e6:.1f} Mo", icon=":material/hard_drive:", border=True)
        st.metric("Opérations au journal", len(journal.lire()), icon=":material/history:", border=True)

    def ouvrir_dossier(dossier):
        dossier.mkdir(parents=True, exist_ok=True)
        os.startfile(dossier)  # Windows uniquement (bouton masqué ailleurs)

    # Les PDF y sont rangés sous le nom du document : originaux et modifiés à part
    for titre, icone, dossier in [("Connaissements originaux", ":material/folder:", cache.dossier_originaux()),
                                  ("Connaissements modifiés", ":material/folder_special:", cache.dossier_modifies())]:
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.caption(f"{icone} {titre} : `{dossier}`")
            if hasattr(os, "startfile"):
                st.button("Ouvrir", key=f"ouvrir_{dossier.name}", icon=":material/folder_open:",
                          type="tertiary", on_click=ouvrir_dossier, args=(dossier,))

    def vider_documents():
        for d in cache.lister():
            cache.supprimer(d["cle"])
        st.session_state.pop("modifs", None)
        st.session_state.pop("doc_choisi", None)
        journal.ajouter("suppression", detail=f"{len(docs)} document(s) — cache vidé")
        st.toast("Cache des documents vidé.", icon=":material/delete:")

    def vider_journal():
        journal.vider()
        st.toast("Journal vidé.", icon=":material/delete:")

    with st.container(border=True):
        st.markdown("**:material/warning: Zone de nettoyage**")
        st.caption("Ces actions sont définitives. Les PDF d'origine sur votre disque ne sont pas "
                   "touchés, seulement les copies gardées par l'application.")
        with st.container(horizontal=True):
            if st.button("Vider le cache des documents", icon=":material/delete_sweep:",
                         disabled=not docs):
                confirmer(f"Retirer définitivement les **{len(docs)} document(s)** du cache, avec "
                          "leurs modifications en cours et les PDF modifiés ?",
                          "Vider le cache", vider_documents)
            if st.button("Vider le journal des opérations", icon=":material/history_toggle_off:",
                         disabled=not journal.lire()):
                confirmer("Effacer définitivement l'historique des opérations (tableau de bord et "
                          "page « Historique des modifications ») ?",
                          "Vider le journal", vider_journal)
