import os

import pandas as pd
import streamlit as st

import cache_docs as cache
import calculs
from coherence import (CORRESPONDANCES, TITRES_SECTIONS, comparer, decouper_sections, nb_differences,
                       qr_corrige, valeurs_par_section)
import journal
import mise_en_page as mp
from composants import (ATTENTE, ERREUR, ICONES_SECTIONS, INACTIF, OK, afficher_controle,
                        choisir_document, confirmer, entete, etapes, field, generation, lire_qr,
                        morceaux, noter_telechargement, oublier_saisies, page_vide, reglages_ocr,
                        render_section)
from editer_pdf import apercu, appliquer, extraire, grandes_images, localiser_qr, remplacer_qr, structurer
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
    """Sections du document ; les index renvoient à `tous` (texte du PDF, texte lu sur
    les images collées, puis emplacements des champs vides). `reglages` (reglages_ocr()) fait partie de la clé du cache :
    le texte OCR, donc les index, en dépendent."""
    return decouper_sections(morceaux(donnees, reglages))


@st.cache_data(show_spinner=False, max_entries=20)
def champs_qr_cache(donnees: bytes, reglages: tuple) -> dict[int, str]:
    """{index du morceau de texte: champ du QR code auquel il est comparé} (pour l'aide)."""
    tous = morceaux(donnees, reglages)
    par_section = valeurs_par_section(tous, index=True)
    resultat = {}
    for nom, (section, alias, _type) in CORRESPONDANCES.items():
        for a in alias:
            if a in par_section.get(section, {}):
                resultat.setdefault(par_section[section][a], nom)
    return resultat


@st.cache_data(show_spinner=False, max_entries=20)
def champs_calcules_cache(donnees: bytes, reglages: tuple) -> list[calculs.CoutTransport]:
    """Coût de transport théorique de chaque page et les valeurs dont il dépend."""
    return calculs.champs_cout_transport(morceaux(donnees, reglages))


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

# texte du PDF, texte lu (OCR) sur les images collées, puis emplacements des champs vides
# (libellé imprimé sans valeur) : les modifications sont indexées dans cette liste complète
reglages = reglages_ocr()
tous = morceaux(donnees, reglages)
# préfixe des clés de widgets : un index ne désigne le même morceau qu'à réglages égaux ;
# la génération change à chaque remise à zéro (voir composants.oublier_saisies)
prefixe = f"t_{cle}_{generation(cle)}_{abs(hash(reglages))}_"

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

# Coût de transport théorique = Poids net chargé × Coût TKM : recalculé à chaque exécution,
# donc après chaque saisie (les callbacks passent avant). Le champ est en lecture seule ;
# son état de widget est mis à jour ici, avant son affichage.
champs_calcules = champs_calcules_cache(donnees, reglages)
index_calcules = {c.cout for c in champs_calcules}
avant_calcul = {c.cout: modifs.get(c.cout, tous[c.cout]["texte"]) for c in champs_calcules}
changes_calcules = calculs.recalculer(tous, modifs, champs_calcules)
for i in changes_calcules:
    st.session_state[f"{prefixe}{i}"] = modifs.get(i, tous[i]["texte"])
    journal.ajouter("calcul", nom_doc, calculs.FORMULE, champ="Coût de transport théorique",
                    avant=avant_calcul[i], apres=modifs.get(i, tous[i]["texte"]))
if changes_calcules:
    cache.sauver_modifs(cle, modifs, tous)


# --- Actions (callbacks : exécutés avant l'affichage, l'état est donc toujours à jour) -------
def enregistrer(i: int, cle_widget: str, etiquette: str = "") -> None:
    """Garde la modification en mémoire et dans le cache disque, et la note à l'historique
    (champ, valeur avant, valeur après, personne)."""
    texte = st.session_state[cle_widget]
    avant = modifs.get(i, tous[i]["texte"])
    if texte == tous[i]["texte"]:
        modifs.pop(i, None)
    else:
        modifs[i] = texte
    cache.sauver_modifs(cle, modifs, tous)
    if texte != avant:
        journal.ajouter("modification", nom_doc, champ=etiquette or f"Texte n° {i}",
                        avant=avant, apres=texte)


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
    oublier_saisies(cle)
    journal.ajouter("annulation", nom_doc, f"{n} modification(s)")
    st.toast("Modifications annulées.", icon=":material/undo:")


def revenir_original() -> None:
    """Remet le document dans son état d'origine : modifications effacées et PDF modifié
    supprimé. L'original n'a jamais été touché ; il reste en cache."""
    n = len(modifs)
    modifs.clear()
    cache.sauver_modifs(cle, modifs, tous)
    cache.supprimer_resultat(cle)
    oublier_saisies(cle)
    journal.ajouter("retour_original", nom_doc, f"{n} modification(s) effacée(s), PDF modifié supprimé")
    st.toast("Document revenu à l'original.", icon=":material/restore:")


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

# --- En-tête et barre d'actions ------------------------------------------------------------
# Étapes à gauche, actions à droite sur une seule ligne ; un seul bouton principal (Valider).
entete(TITRE, DESCRIPTION, ICONE)
with st.container(horizontal=True, vertical_alignment="center", gap="small"):
    etapes(["Corriger", "Valider", "Télécharger"],
           2 if a_jour and resultat else (1 if a_valider else 0))
    st.space("stretch")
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
        icon=":material/download:", disabled=not resultat, type="secondary",
        on_click=noter_telechargement, args=(nom_doc, "PDF modifié"),
        help=None if a_jour or not resultat else
        "Ce PDF ne contient pas les dernières modifications : validez d'abord.",
    )
    st.download_button(
        "Original", donnees, file_name=nom_doc, mime="application/pdf",
        icon=":material/description:", type="secondary",
        on_click=noter_telechargement, args=(nom_doc, "PDF original"),
        help="Télécharge le connaissement d'origine, tel qu'il a été ajouté (jamais modifié).",
    )
    with st.popover("Options", icon=":material/tune:", type="secondary"):
        st.toggle("Mettre à jour le QR code", value=True, key="auto_qr",
                  help="À la validation, si le texte imprimé ne correspond plus au QR code, un "
                       "nouveau QR est généré avec le texte corrigé et posé exactement à la place "
                       "de l'ancien (même méthode que « Superposer un QR code »).")
        editer_libelles = st.toggle("Modifier aussi les libellés", key="editer_libelles",
                                    help="Affiche aussi les libellés imprimés (« Représentant : », "
                                         "en-têtes du tableau...) comme des champs modifiables.")
    action = st.menu_button("Plus", ["Annuler toutes les modifications", "Revenir à l'original",
                                     "Retirer le document du cache"],
                            key=f"plus_{cle}", icon=":material/more_horiz:", type="secondary")

# État du document, selon le code couleur (vert, orange, rouge, gris)
with st.container(horizontal=True, gap="small"):
    st.badge(nom_doc, icon=":material/picture_as_pdf:", color=INACTIF)
    if modifs:
        st.badge(f"{len(modifs)} modification(s)", icon=":material/edit:", color=ATTENTE)
    if not qr_codes:
        st.badge("Pas de QR code", icon=":material/qr_code:", color=INACTIF)
    elif nb_ecarts and a_jour and qr_mis_a_jour:
        st.badge("QR code mis à jour dans le PDF modifié", icon=":material/qr_code_2:", color=OK)
    elif nb_ecarts and auto_qr:
        st.badge(f"{nb_ecarts} écart(s) : le QR code sera mis à jour à la validation",
                 icon=":material/sync:", color=ATTENTE)
    elif nb_ecarts:
        st.badge(f"{nb_ecarts} écart(s) avec le QR code", icon=":material/error:", color=ERREUR)
    elif controles:
        st.badge("Conforme au QR code", icon=":material/check_circle:", color=OK)
    if a_jour:
        st.badge("PDF modifié à jour", icon=":material/task_alt:", color=OK)
    elif resultat:
        st.badge("PDF modifié à revalider", icon=":material/sync_problem:", color=ATTENTE)

if action == "Annuler toutes les modifications":
    confirmer(f"Annuler les **{len(modifs)} modification(s)** en cours sur « {nom_doc} » ? "
              "Le dernier PDF validé reste téléchargeable.", "Annuler les modifications", annuler_tout)
elif action == "Revenir à l'original":
    confirmer(f"Revenir à l'original de « {nom_doc} » ? Les **{len(modifs)} modification(s)** "
              "sont effacées et le PDF modifié est supprimé du dossier « modifiés ». "
              "L'original est gardé.", "Revenir à l'original", revenir_original)
elif action == "Retirer le document du cache":
    confirmer(f"Retirer **« {nom_doc} »** du cache, avec ses modifications et son PDF modifié ? "
              "Le fichier d'origine sur votre disque n'est pas touché.", "Retirer", retirer)


# --- Champs ----------------------------------------------------------------------------------
champs_qr = champs_qr_cache(donnees, reglages)


def aide(i: int) -> str | None:
    """Aide (?) seulement pour les champs qui en ont besoin : lus sur une image, ou
    comparés au QR code."""
    textes = []
    if tous[i].get("vide"):
        textes.append("Vide sur le document : le texte saisi sera ajouté après le libellé, "
                      "avec la police et la taille des valeurs voisines.")
    if i in index_calcules:
        textes.append(f"Calculé automatiquement : {calculs.FORMULE}, arrondi au franc. "
                      "Modifiez le poids net chargé ou le coût TKM pour le changer.")
    if tous[i].get("ocr"):
        textes.append("Lu sur une image collée dans le PDF (OCR) : les espaces peuvent manquer. "
                      "Une fois modifié, la zone de l'image est masquée et le texte réécrit.")
    if i in champs_qr:
        textes.append(f"Comparé au champ « {champs_qr[i]} » du QR code.")
    return " ".join(textes) or None


def dessiner(c: mp.Champ) -> None:
    """Affiche un champ planifié par mise_en_page (index dans `tous`)."""
    if c.index is None:  # libellé imprimé sans valeur : champ vide, non modifiable
        dessiner.vides += 1
        field(c.etiquette, f"{prefixe}vide_{dessiner.vides}", disabled=True,
              placeholder="Non renseigné sur le document")
        return
    cle_widget = f"{prefixe}{c.index}"
    valeur = modifs.get(c.index, tous[c.index]["texte"])
    if c.index in index_calcules and cle_widget in st.session_state:
        valeur = ""  # valeur déjà posée dans l'état du widget par le recalcul (pas de doublon)
    field(c.etiquette + (" :gray[:material/image:]" if tous[c.index].get("ocr") else "")
          + (" :gray[:material/add_notes:]" if tous[c.index].get("vide") else "")
          + (" :gray[:material/calculate:]" if c.index in index_calcules else ""),
          cle_widget, valeur, help=aide(c.index),
          modifie=c.index in modifs, on_change=enregistrer, args=(c.index, cle_widget, c.etiquette),
          disabled=c.index in index_calcules,
          placeholder="Vide sur le document : saisissez pour ajouter"
          if tous[c.index].get("vide") else None)


dessiner.vides = 0


def enregistrer_tableau(cle_editeur: str, cellules: dict, noms: dict) -> None:
    """Callback du tableau des quantités : chaque cellule modifiée devient une modification
    de son morceau de texte, comme un champ (même logique que enregistrer).
    noms : {index: « Rubrique – colonne »} pour l'historique."""
    avant = {i: modifs.get(i, tous[i]["texte"]) for i in cellules.values()}
    ignorees = mp.appliquer_editions(st.session_state[cle_editeur]["edited_rows"], cellules,
                                     tous, modifs)
    cache.sauver_modifs(cle, modifs, tous)
    for i, ancien in avant.items():
        nouveau = modifs.get(i, tous[i]["texte"])
        if nouveau != ancien:
            journal.ajouter("modification", nom_doc, champ=noms.get(i, f"Texte n° {i}"),
                            avant=ancien, apres=nouveau)
    if ignorees:
        st.toast("Cette cellule est vide sur le document : il n'y a pas de texte à remplacer.",
                 icon=":material/info:")


# Nombre au format français : « 44 220,00 », « 778 », « -12,5 »
NOMBRE_FR = r"^$|^-?\d[\d  ]*(,\d+)?$"


def dessiner_tableau(t: dict, num_page: int) -> None:
    """Tableau des quantités : en-têtes fixes, une ligne par rubrique, rubrique en lecture
    seule, quantités alignées à droite au format du document (format français)."""
    colonnes = [mp.COLONNE_RUBRIQUE] + t["colonnes"]
    lignes, cellules, modifiees, noms = [], {}, [], {}
    for n, r in enumerate(t["rangees"]):
        rubrique = mp.etiquette_libelle(modifs.get(r["rubrique"], tous[r["rubrique"]]["texte"]))
        ligne = {mp.COLONNE_RUBRIQUE: rubrique}
        for col in t["colonnes"]:
            i = r["cellules"].get(col)
            ligne[col] = "" if i is None else modifs.get(i, tous[i]["texte"]).strip()
            if i is not None:
                cellules[(n, col)] = i
                noms[i] = f"{rubrique} – {col}"
                if i in modifs:
                    modifiees.append(f"{rubrique} – {col}")
        lignes.append(ligne)
    config = {mp.COLONNE_RUBRIQUE: st.column_config.TextColumn(mp.COLONNE_RUBRIQUE, disabled=True,
                                                               pinned=True)}
    for col in t["colonnes"]:
        nombre = col.lower().startswith("quantit")
        config[col] = st.column_config.TextColumn(
            col, alignment="right" if nombre else "left", validate=NOMBRE_FR if nombre else None,
            help="Nombre au format du document, ex. 44 220,00" if nombre else None)
    cle_editeur = f"{prefixe}quantites_{num_page}"
    st.data_editor(pd.DataFrame(lignes, columns=colonnes), key=cle_editeur, hide_index=True,
                   num_rows="fixed", column_config=config, width="stretch",
                   on_change=enregistrer_tableau, args=(cle_editeur, cellules, noms),
                   alt="Tableau des quantités du connaissement")
    if modifiees:
        st.caption(":orange[● modifié] " + " · ".join(modifiees))


col_doc, col_droite = st.columns([3, 2], gap="large")

# Formulaire (3/5) et aperçu (2/5) ; la colonne de l'aperçu reste visible pendant le
# défilement du formulaire (styles/app.css, clé « apercu »).
with col_doc:
    for page in structure:
        if len(structure) > 1:
            st.subheader(f"Page {page['page']}", anchor=False)
        for nom_section, section in sections_cache(donnees, reglages)[page["page"]]:
            nb = sum(1 for ligne in section for g in ligne
                     for i in ([g["libelle"]] if g["libelle"] is not None else []) + g["valeurs"]
                     if i in modifs)
            t = mp.tableau(section, tous) if nom_section == "quantites" else None
            lignes = section
            avant = None
            if t:
                lignes = t["autres"]
                avant = (lambda t=t, p=page["page"]: dessiner_tableau(t, p))
            rangees = mp.rangees(nom_section, lignes, tous, editer_libelles)
            if t:
                extra = [mp.Champ(i, e) for e, i in t["orphelins"]]
                if editer_libelles:
                    extra += [mp.Champ(i, f"En-tête « {e} »") for e, i in t["entetes"].items()]
                    extra += [mp.Champ(r["rubrique"], f"Rubrique « {mp.etiquette_libelle(tous[r['rubrique']]['texte'])} »")
                              for r in t["rangees"]]
                rangees += [mp.Rangee("demi", extra[n:n + 2]) for n in range(0, len(extra), 2)]
            render_section(TITRES_SECTIONS[nom_section], ICONES_SECTIONS[nom_section], rangees,
                           dessiner, nb, avant)

# --- Panneau de droite : aperçu, contrôle, détail --------------------------------------------
with col_droite, st.container(key="apercu", border=False):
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
