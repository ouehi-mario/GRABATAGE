import os

import pandas as pd
import streamlit as st

import cache_docs as cache
from coherence import TITRES_SECTIONS, comparer, decouper_sections, nb_differences, qr_corrige
import journal
from composants import (ICONES_SECTIONS, afficher_controle, choisir_document, confirmer, entete,
                        etapes, lire_qr, noter_telechargement, page_vide, reglages_ocr,
                        texte_des_images)
from editer_pdf import (apercu, appliquer, extraire, grandes_images, localiser_qr, nettoyer_libelle,
                        remplacer_qr, structurer)
from lire_qrcode import analyser

TITRE = "Modifier un PDF"
DESCRIPTION = ("Corrigez les champs du connaissement : le PDF garde sa police, sa taille et sa "
               "mise en page. Le contrôle avec le QR code se met à jour à chaque saisie.")
ICONE = ":material/edit_document:"


@st.cache_data(show_spinner=False, max_entries=20)
def images_cache(donnees: bytes) -> dict[int, int]:
    return grandes_images(donnees)


def qr_du_pdf(donnees: bytes) -> list[tuple[int, str]]:
    """[(numéro de page, texte du QR code), ...]"""
    return [(int(ou.split()[-1]), t) for ou, textes in lire_qr("document.pdf", donnees) for t in textes]


@st.cache_data(show_spinner=False, max_entries=20)
def extraire_cache(donnees: bytes) -> list[dict]:
    return extraire(donnees)


@st.cache_data(show_spinner=False, max_entries=20)
def structurer_cache(donnees: bytes) -> list[dict]:
    return structurer(extraire(donnees))


@st.cache_data(show_spinner=False, max_entries=20)
def sections_cache(donnees: bytes, reglages: tuple) -> dict[int, list]:
    """Sections du document ; les index renvoient à `tous` (texte du PDF puis texte lu
    sur les images collées). `reglages` (reglages_ocr()) fait partie de la clé du cache :
    le texte OCR, donc les index, en dépendent."""
    return decouper_sections(extraire(donnees) + texte_des_images(donnees, reglages))


@st.cache_data(show_spinner=False, max_entries=20)
def apercu_cache(donnees: bytes) -> list[tuple[str, bytes]]:
    return apercu(donnees, dpi=120)


# {(clé du document, réglages OCR): {index: nouveau texte}} : les index dépendent des
# réglages OCR, les modifications sont rechargées (et ré-indexées) quand ils changent
st.session_state.setdefault("modifs", {})

# --- Document --------------------------------------------------------------------------------
cle = choisir_document()
if cle is None:
    page_vide(TITRE, DESCRIPTION, ICONE)

donnees = cache.charger_pdf(cle)
nom_doc = cache.nom_document(cle)
try:
    spans = extraire_cache(donnees)
    structure = structurer_cache(donnees)
except Exception as e:
    entete(TITRE, DESCRIPTION, ICONE)
    st.error(str(e), title="PDF illisible", icon=":material/error:")
    st.stop()

if not spans:
    entete(TITRE, DESCRIPTION, ICONE)
    st.warning("Aucun texte trouvé : ce PDF est probablement un document scanné (une image). "
               "Il ne peut pas être modifié ici.", title="Pas de texte modifiable")
    st.stop()

# texte du PDF puis texte lu (OCR) sur les images collées : les modifications sont
# indexées dans cette liste complète
reglages = reglages_ocr()
ocr = texte_des_images(donnees, reglages)
tous = spans + ocr
# préfixe des clés de widgets : un index ne désigne le même morceau qu'à réglages égaux
prefixe = f"t_{cle}_{abs(hash(reglages))}_"

cle_modifs = (cle, reglages)
if cle_modifs not in st.session_state["modifs"]:
    for k in [k for k in st.session_state["modifs"] if k[0] == cle]:
        del st.session_state["modifs"][k]  # autres réglages : le disque fait foi
    st.session_state["modifs"][cle_modifs] = cache.charger_modifs(cle, tous)
    perdues = cache.nb_modifs(cle) - len(st.session_state["modifs"][cle_modifs])
    if perdues > 0:
        st.toast(f"{perdues} modification(s) portaient sur du texte lu sur une image qui "
                 "n'est plus lu avec les paramètres OCR actuels : elles sont ignorées, et "
                 "effacées à la prochaine saisie.", icon=":material/warning:", duration="long")
modifs = st.session_state["modifs"][cle_modifs]


# --- Actions (callbacks : exécutés avant l'affichage, l'état est donc toujours à jour) -------
def enregistrer(i: int, cle_widget: str) -> None:
    """Garde la modification en mémoire et dans le cache disque."""
    texte = st.session_state[cle_widget]
    if texte == tous[i]["texte"]:
        modifs.pop(i, None)
    else:
        modifs[i] = texte
    cache.sauver_modifs(cle, modifs, tous)


QR_SUPERPOSE = "QR code superposé"


def superposer_qr_corrige(pdf: bytes, rapport: list) -> tuple[bytes, int]:
    """Met le QR code à jour avec le texte corrigé : pour chaque page dont le QR diffère
    du texte imprimé, un nouveau QR est posé exactement à la place de l'ancien (fond
    blanc puis nouveau QR, comme sur la page « Superposer un QR code »)."""
    nb = 0
    for num_page, texte_qr in qr_du_pdf(donnees):
        spans_page = [dict(s, texte=modifs.get(i, s["texte"])) for i, s in enumerate(tous)
                      if s["page"] == num_page]
        nouveau, changes = qr_corrige(texte_qr, spans_page)
        if not nouveau or not changes:
            continue
        detail = " ; ".join(f"{c} : {a or '—'} → {n}" for c, a, n in changes)
        _, rect = localiser_qr(donnees, num_page)  # position lue sur le PDF d'origine
        if rect is None:
            rapport.append({"Page": num_page, "Avant": texte_qr, "Après": nouveau,
                            "Police utilisée": "-",
                            "Remarque": f"QR code non localisé : pas de superposition ({detail})"})
            continue
        pdf = remplacer_qr(pdf, nouveau, num_page, rect)
        rapport.append({"Page": num_page, "Avant": texte_qr, "Après": nouveau,
                        "Police utilisée": QR_SUPERPOSE, "Remarque": detail})
        nb += 1
    return pdf, nb


def valider() -> None:
    pdf, rapport = appliquer(donnees, [(tous[i], t) for i, t in sorted(modifs.items())
                                       if i < len(tous)])
    nb_qr = 0
    if st.session_state.get("auto_qr", True):
        pdf, nb_qr = superposer_qr_corrige(pdf, rapport)
    cache.sauver_resultat(cle, pdf, rapport, modifs, tous)
    journal.ajouter("validation", nom_doc, f"{len(modifs)} modification(s)"
                    + (f", {nb_qr} QR code(s) mis à jour" if nb_qr else ""))
    if nb_qr:
        journal.ajouter("superposition", nom_doc, "QR code mis à jour avec le texte corrigé")
    st.toast("PDF modifié créé" + (" et QR code mis à jour" if nb_qr else "")
             + " : vous pouvez le télécharger.", icon=":material/check_circle:")


def annuler_tout() -> None:
    n = len(modifs)
    modifs.clear()
    cache.sauver_modifs(cle, modifs, tous)
    for k in [k for k in st.session_state if str(k).startswith(f"t_{cle}_")]:
        del st.session_state[k]
    journal.ajouter("annulation", nom_doc, f"{n} modification(s)")
    st.toast("Modifications annulées.", icon=":material/undo:")


def retirer() -> None:
    cache.supprimer(cle)
    st.session_state["modifs"].pop(cle_modifs, None)
    st.session_state.pop("doc_courant", None)
    st.session_state.pop("doc_choisi", None)
    journal.ajouter("suppression", nom_doc)
    st.toast(f"« {nom_doc} » retiré du cache.", icon=":material/delete:")


# --- État du document ------------------------------------------------------------------------
resultat = cache.charger_resultat(cle, tous)
a_jour = bool(resultat) and resultat[2] == modifs
qr_codes = qr_du_pdf(donnees)
spans_actuels = [dict(s, texte=modifs.get(i, s["texte"])) for i, s in enumerate(tous)]
controles = []
for num_page, texte_qr in qr_codes:
    if analyser(texte_qr)[1]:
        controles.append((num_page, texte_qr,
                          comparer(texte_qr, [s for s in spans_actuels if s["page"] == num_page])))
nb_ecarts = sum(nb_differences(r) for _, _, r in controles if r)
auto_qr = st.session_state.get("auto_qr", True)
qr_mis_a_jour = bool(resultat) and any(r.get("Police utilisée") == QR_SUPERPOSE for r in resultat[1])
# un PDF validé sans QR mis à jour (ou avant cette option) n'est pas à jour s'il reste des écarts
if a_jour and auto_qr and nb_ecarts and not qr_mis_a_jour:
    a_jour = False
# il y a quelque chose à valider : des modifications, ou un QR à remettre en accord avec le texte
a_valider = (bool(modifs) or (auto_qr and nb_ecarts > 0)) and not a_jour

entete(TITRE, DESCRIPTION, ICONE)
etapes(["Corriger les champs", "Valider", "Télécharger"],
       2 if a_jour and resultat else (1 if a_valider else 0))
with st.container(horizontal=True, gap="small"):
    st.badge(nom_doc, icon=":material/picture_as_pdf:", color="gray")
    if modifs:
        st.badge(f"{len(modifs)} modification(s)", icon=":material/edit:", color="orange")
    if not qr_codes:
        st.badge("Pas de QR code", icon=":material/qr_code:", color="gray")
    elif nb_ecarts and a_jour and qr_mis_a_jour:
        st.badge("QR code mis à jour dans le PDF modifié", icon=":material/qr_code_2:", color="green")
    elif nb_ecarts and auto_qr:
        st.badge(f"{nb_ecarts} écart(s) : le QR code sera mis à jour à la validation",
                 icon=":material/sync:", color="orange")
    elif nb_ecarts:
        st.badge(f"{nb_ecarts} écart(s) avec le QR code", icon=":material/error:", color="red")
    elif controles:
        st.badge("Conforme au QR code", icon=":material/check_circle:", color="green")
    if a_jour:
        st.badge("PDF modifié à jour", icon=":material/task_alt:", color="green")
    elif resultat:
        st.badge("PDF modifié à revalider", icon=":material/sync_problem:", color="orange")

# --- Barre d'actions -------------------------------------------------------------------------
with st.container(horizontal=True, vertical_alignment="center", gap="small"):
    st.button("PDF à jour" if a_jour and resultat
              else (f"Valider ({len(modifs)})" if modifs else "Valider (mettre à jour le QR)"),
              type="primary",
              icon=":material/task_alt:" if a_jour and resultat else ":material/check:",
              disabled=not a_valider, on_click=valider,
              help="Crée le PDF modifié avec la police, la taille et la couleur d'origine"
                   + (", et pose un QR code à jour à la place de l'ancien." if auto_qr else "."))
    st.download_button(
        "Télécharger", resultat[0] if resultat else b"",
        file_name=f"{os.path.splitext(nom_doc)[0]}_modifie.pdf", mime="application/pdf",
        icon=":material/download:", disabled=not resultat, type="primary" if a_jour else "secondary",
        on_click=noter_telechargement, args=(nom_doc, "PDF modifié"),
        help=None if a_jour or not resultat else
        "Ce PDF ne contient pas les dernières modifications : validez d'abord.",
    )
    action = st.menu_button("Plus", ["Annuler toutes les modifications", "Retirer le document du cache"],
                            key=f"plus_{cle}", icon=":material/more_horiz:", type="tertiary")
    st.space("stretch")
    st.toggle("Mettre à jour le QR code", value=True, key="auto_qr",
              help="À la validation, si le texte imprimé ne correspond plus au QR code, un "
                   "nouveau QR est généré avec le texte corrigé et posé exactement à la place "
                   "de l'ancien (même méthode que « Superposer un QR code »).")
    editer_libelles = st.toggle("Modifier aussi les libellés", key="editer_libelles")

if action == "Annuler toutes les modifications":
    confirmer(f"Annuler les **{len(modifs)} modification(s)** en cours sur « {nom_doc} » ? "
              "Le dernier PDF validé reste téléchargeable.", "Annuler les modifications", annuler_tout)
elif action == "Retirer le document du cache":
    confirmer(f"Retirer **« {nom_doc} »** du cache, avec ses modifications et son PDF modifié ? "
              "Le fichier d'origine sur votre disque n'est pas touché.", "Retirer", retirer)


# --- Champs ----------------------------------------------------------------------------------
def champ(i: int, libelle: str, visibilite: str = "visible") -> None:
    s = tous[i]
    cle_widget = f"{prefixe}{i}"
    if i in modifs:
        libelle += " :orange[● modifié]"
    if s.get("ocr"):
        libelle += " :gray[:material/image:]"
    st.text_input(
        libelle or f"Élément {i}",
        value=modifs.get(i, s["texte"]),
        key=cle_widget,
        label_visibility=visibilite,
        on_change=enregistrer,
        args=(i, cle_widget),
        help=(f"Lu sur une image collée dans le PDF (OCR, les espaces peuvent manquer). "
              f"Une fois modifié, la zone de l'image est masquée et le texte réécrit en "
              f"{s['police']} {s['taille']:g} pt." if s.get("ocr")
              else f"{s['police']} · {s['taille']:g} pt · couleur {s['couleur']}"),
    )


def afficher_groupe(groupe: dict) -> None:
    lib = groupe["libelle"]
    valeurs = groupe["valeurs"]
    titre = nettoyer_libelle(tous[lib]["texte"]) if lib is not None else ""
    if lib is not None and editer_libelles:
        champ(lib, f"Libellé « {titre} »", "collapsed")
    if not valeurs:
        if not editer_libelles:
            st.markdown(f"**{titre}**")
        return
    if len(valeurs) == 1:
        champ(valeurs[0], titre or tous[valeurs[0]]["texte"].strip(),
              "visible" if titre else "collapsed")
        return
    with st.container(horizontal=True, gap="small"):
        for k, i in enumerate(valeurs):
            if titre:
                champ(i, titre if k == 0 else tous[i]["texte"].strip(),
                      "visible" if k == 0 else "hidden")
            else:
                champ(i, tous[i]["texte"].strip(), "collapsed")


col_doc, col_droite = st.columns([3, 2], gap="large")

with col_doc:
    for page in structure:
        if len(structure) > 1:
            st.subheader(f"Page {page['page']}", anchor=False)
        largeur = page["largeur"]
        for nom_section, section in sections_cache(donnees, reglages)[page["page"]]:
            nb = sum(1 for ligne in section for g in ligne
                     for i in ([g["libelle"]] if g["libelle"] is not None else []) + g["valeurs"]
                     if i in modifs)
            with st.container(border=True):
                st.markdown(f"**{ICONES_SECTIONS[nom_section]} {TITRES_SECTIONS[nom_section]}**"
                            + (f" &nbsp;:orange-badge[{nb} modifié(s)]" if nb else ""))
                for ligne in section:
                    debuts = [g["x0"] for g in ligne]
                    bords = debuts + [largeur * 0.95]
                    tailles = [max(bords[k + 1] - bords[k], largeur * 0.06) for k in range(len(ligne))]
                    marge = debuts[0] - largeur * 0.05
                    avec_marge = marge > largeur * 0.06
                    colonnes = st.columns(([marge] if avec_marge else []) + tailles,
                                          gap="small", vertical_alignment="bottom")
                    colonnes = colonnes[1:] if avec_marge else colonnes
                    for colonne, groupe in zip(colonnes, ligne):
                        with colonne:
                            afficher_groupe(groupe)

# --- Panneau de droite : aperçu, contrôle, détail --------------------------------------------
with col_droite:
    vue = st.segmented_control(
        "Vue", [":material/visibility: Aperçu", ":material/qr_code_scanner: Contrôle QR",
                ":material/list_alt: Détail"],
        default=":material/visibility: Aperçu", key="vue_modifier",
        label_visibility="collapsed", width="stretch",
    ) or ":material/visibility: Aperçu"

    if vue.endswith("Aperçu"):
        versions = ["Modifié", "Original"] if resultat else ["Original"]
        choix = st.segmented_control("Version", versions, default=versions[0],
                                     key=f"version_{cle}_{bool(resultat)}",
                                     label_visibility="collapsed") or versions[0]
        if resultat and choix == "Modifié" and not a_jour:
            st.caption(":orange[:material/sync_problem:] Aperçu de la dernière validation : "
                       "les modifications plus récentes n'y figurent pas.")
        pdf_affiche = resultat[0] if resultat and choix == "Modifié" else donnees
        for ou, png in apercu_cache(pdf_affiche):
            st.image(png, caption=f"{choix} — {ou}", alt=f"Aperçu {choix.lower()}, {ou}")

    elif vue.endswith("Contrôle QR"):
        if not qr_codes:
            st.caption("Aucun QR code trouvé dans ce PDF.")
        for num_page, texte_qr in qr_codes:
            lignes_qr, complet = analyser(texte_qr)
            if complet:
                resultat_ctrl = next(r for p, t, r in controles if (p, t) == (num_page, texte_qr))
                afficher_controle(resultat_ctrl, zone_image=num_page in images_cache(donnees))
                if modifs:
                    st.caption("Le contrôle tient compte des modifications en cours.")
            with st.expander(f"Contenu brut du QR code (page {num_page})", icon=":material/qr_code:"):
                st.code(texte_qr, language=None, wrap_lines=True)
                st.table(pd.DataFrame(lignes_qr, columns=["Champ", "Valeur"]).set_index("Champ"))

    else:
        if not resultat:
            st.caption("Rien n'a encore été validé. Modifiez des champs puis cliquez sur « Valider ».")
        else:
            df_rapport = pd.DataFrame(resultat[1])
            if not df_rapport.empty and (df_rapport["Remarque"] != "").any():
                st.warning("Certaines modifications ont une remarque : vérifiez l'aperçu.",
                           title="À vérifier")
            st.dataframe(df_rapport, hide_index=True, alt="Liste des modifications appliquées")
            st.caption("Les images du document ne sont pas modifiées, sauf les textes lus sur "
                       "une image, qui sont masqués puis réécrits. Le QR code est remplacé "
                       f"seulement si « Mettre à jour le QR code » est activé (ligne « {QR_SUPERPOSE} »).")
