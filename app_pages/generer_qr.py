import io

import segno
import segno.helpers
import streamlit as st

import journal
from composants import entete

entete("Générer un QR code",
       "Créez un QR code (texte, lien, contact ou Wi-Fi) et téléchargez-le en PNG ou en SVG.",
       ":material/qr_code_2:")

col_saisie, col_resultat = st.columns([3, 2], gap="large")

with col_saisie:
    type_qr = st.segmented_control(
        "Type de contenu",
        ["Texte libre", "Lien web", "Contact", "Wi-Fi"],
        default="Texte libre",
        key="type_qr",
    ) or "Texte libre"

    contenu = None
    if type_qr == "Texte libre":
        texte = st.text_area("Texte", placeholder="Saisissez le texte à encoder", height=150)
        contenu = texte or None
    elif type_qr == "Lien web":
        url = st.text_input("Adresse", placeholder="https://www.exemple.com")
        contenu = url.strip() or None
    elif type_qr == "Contact":
        with st.container(horizontal=True):
            prenom = st.text_input("Prénom")
            nom = st.text_input("Nom")
        org = st.text_input("Entreprise")
        with st.container(horizontal=True):
            tel = st.text_input("Téléphone")
            email = st.text_input("E-mail")
        site = st.text_input("Site web")
        if nom or prenom:
            contenu = segno.helpers.make_vcard_data(
                name=f"{nom};{prenom}", displayname=f"{prenom} {nom}".strip(),
                org=org or None, phone=tel or None, email=email or None, url=site or None,
            )
    else:  # Wi-Fi
        ssid = st.text_input("Nom du réseau (SSID)")
        with st.container(horizontal=True, vertical_alignment="bottom"):
            securite = st.selectbox("Sécurité", ["WPA", "WEP", "Aucune"])
            mdp = st.text_input("Mot de passe", type="password", disabled=securite == "Aucune")
        cache = st.checkbox("Réseau masqué")
        if ssid:
            contenu = segno.helpers.make_wifi_data(
                ssid=ssid, password=mdp if securite != "Aucune" else None,
                security=securite if securite != "Aucune" else "nopass", hidden=cache,
            )

    with st.expander("Apparence", icon=":material/palette:"):
        with st.container(horizontal=True, vertical_alignment="bottom"):
            couleur = st.color_picker("Couleur", "#000000")
            fond = st.color_picker("Fond", "#FFFFFF")
            fond_transparent = st.checkbox("Fond transparent")
        echelle = st.slider("Taille d'un module (pixels)", 4, 30, 10)
        marge = st.slider("Marge (modules)", 0, 8, 4)
        correction = st.segmented_control(
            "Correction d'erreurs",
            ["L", "M", "Q", "H"],
            default="M",
            key="correction",
            help="L = 7 %, M = 15 %, Q = 25 %, H = 30 % du code peut être abîmé et rester lisible. "
                 "Plus la correction est élevée, plus le QR code est dense.",
        ) or "M"

with col_resultat:
    st.subheader(":material/visibility: Résultat", anchor=False)
    if not contenu:
        st.info("Renseignez le contenu pour générer le QR code.", icon=":material/edit_note:")
        st.stop()
    try:
        qr = segno.make(contenu, error=correction.lower(), micro=False, boost_error=False)
    except segno.DataOverflowError:
        st.error("Contenu trop long pour un QR code. Raccourcissez-le ou baissez la correction.",
                 title="Trop de données")
        st.stop()

    options = {"scale": echelle, "border": marge, "dark": couleur,
               "light": None if fond_transparent else fond}
    png = io.BytesIO()
    qr.save(png, kind="png", **options)
    svg = io.BytesIO()
    qr.save(svg, kind="svg", xmldecl=True, **options)

    st.image(png.getvalue(), alt="QR code généré", width="content")
    st.caption(f"Version {qr.designator} · {qr.symbol_size(scale=echelle, border=marge)[0]} px de côté")
    with st.container(horizontal=True):
        st.download_button("PNG", png.getvalue(), file_name="qr_code.png", mime="image/png",
                           icon=":material/download:", type="primary",
                           on_click=journal.ajouter, args=("generation", "qr_code.png", type_qr))
        st.download_button("SVG", svg.getvalue(), file_name="qr_code.svg", mime="image/svg+xml",
                           icon=":material/download:",
                           on_click=journal.ajouter, args=("generation", "qr_code.svg", type_qr))
    with st.expander("Contenu encodé"):
        st.code(contenu, language=None, wrap_lines=True)
