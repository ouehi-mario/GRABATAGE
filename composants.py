"""Éléments d'interface partagés entre les pages : en-têtes, étapes, états vides,
confirmations, sélecteur de document, contrôle QR / texte imprimé.

Toutes les pages passent par ces composants pour garder une interface homogène.
"""
import pandas as pd
import streamlit as st

import cache_docs as cache
import champs_vides
import journal
import ocr_images
import parametres
from coherence import CONFORME, DIFFERENT, INTROUVABLE, NON_IMPRIME, comparer, nb_differences
from editer_pdf import extraire
from lire_qrcode import analyser, decoder, images_depuis_octets

# --- Code couleur ---------------------------------------------------------------------------
# Une seule convention dans toute l'application, pour les pastilles d'étapes, les badges et
# le contour des champs modifiés (styles/app.css) :
#   vert   = conforme / terminé
#   orange = modifié / en attente
#   rouge  = erreur
#   gris   = inactif / sans objet
OK, ATTENTE, ERREUR, INACTIF = "green", "orange", "red", "gray"

# Icône de chaque section du connaissement (voir coherence.TITRES_SECTIONS)
ICONES_SECTIONS = {
    "entete": ":material/description:",
    "expediteur": ":material/outbox:",
    "transporteur": ":material/local_shipping:",
    "destinataire": ":material/move_to_inbox:",
    "quantites": ":material/scale:",
    "transport": ":material/route:",
    "signatures": ":material/signature:",
}


# --- Traitements mis en cache ----------------------------------------------------------------
@st.cache_data(show_spinner="Lecture des images collées dans le PDF...", max_entries=30)
def _ocr(donnees: bytes, confiance: float) -> list[dict]:
    return ocr_images.lire_images(donnees, extraire(donnees), score_min=confiance)


def reglages_ocr() -> tuple:
    """Réglages dont dépend le texte lu par OCR : () si l'OCR est désactivé ou non
    installé, sinon (confiance minimale,).

    Toute fonction mise en cache qui utilise le texte OCR doit les recevoir en argument,
    sinon elle garde un résultat (et des index) d'avant un changement de paramètres.
    """
    p = parametres.charger()
    if not p["ocr_actif"] or not ocr_images.disponible():
        return ()
    return (float(p["ocr_confiance"]),)


def texte_des_images(donnees: bytes, reglages: tuple | None = None) -> list[dict]:
    """Texte lu par OCR dans les images collées du PDF (vide si l'OCR est désactivé
    dans les paramètres ou non installé). `reglages` : ceux de reglages_ocr(), lus
    dans les paramètres s'ils ne sont pas fournis."""
    if reglages is None:
        reglages = reglages_ocr()
    return _ocr(donnees, reglages[0]) if reglages else []


@st.cache_data(show_spinner=False, max_entries=20)
def morceaux(donnees: bytes, reglages: tuple | None = None) -> list[dict]:
    """Tous les morceaux de texte modifiables, dans l'ordre où les modifications sont
    indexées : texte du PDF, texte lu sur les images (OCR), puis emplacements des champs
    vides (champs_vides). `reglages` : ceux de reglages_ocr() (lus s'ils manquent)."""
    if reglages is None:
        reglages = reglages_ocr()
    base = extraire(donnees) + texte_des_images(donnees, reglages)
    return base + champs_vides.emplacements_vides(base)


@st.cache_data(show_spinner="Lecture des QR codes...", max_entries=50)
def _qr(nom: str, donnees: bytes, dpi: int) -> list[tuple[str, list[str]]]:
    return [(ou, decoder(img)) for ou, img in images_depuis_octets(nom, donnees, dpi)]


def lire_qr(nom: str, donnees: bytes) -> list[tuple[str, list[str]]]:
    """[(emplacement, [textes des QR codes])] — emplacement : « page n » ou « image »."""
    return _qr(nom, donnees, int(parametres.charger()["qr_dpi"]))


def etat_document(cle: str) -> dict:
    """Résumé d'un document en cache pour le tableau de bord."""
    donnees = cache.charger_pdf(cle)
    origine = morceaux(donnees)
    modifs = cache.charger_modifs(cle, origine)
    # texte actuel, modifications en cours comprises (comme sur « Modifier un PDF »)
    tous = [dict(s, texte=modifs.get(i, s["texte"])) for i, s in enumerate(origine)]
    qr = [(int(ou.split()[-1]), t) for ou, textes in lire_qr("document.pdf", donnees) for t in textes]
    ecarts, introuvables, conforme = 0, 0, False
    for num_page, texte in qr:
        if analyser(texte)[1]:
            r = comparer(texte, [s for s in tous if s["page"] == num_page])
            ecarts += nb_differences(r)
            introuvables += sum(x["Statut"] == INTROUVABLE for x in r)
            conforme = True
    resultat = cache.charger_resultat(cle, origine)
    if not qr:
        controle = "Pas de QR code"
    elif not conforme:
        controle = "QR code non reconnu"
    elif ecarts and resultat and resultat[2] == modifs and any(
            r.get("Police utilisée") == "QR code superposé" for r in resultat[1]):
        controle = "QR mis à jour"
        ecarts = 0
    elif ecarts:
        controle = f"{ecarts} écart(s)"
    else:
        controle = "Conforme"
    return {
        "qr": bool(qr), "ecarts": ecarts, "introuvables": introuvables, "controle": controle,
        "modifs": len(modifs), "valide": bool(resultat),
        "a_jour": bool(resultat) and resultat[2] == modifs and controle != f"{ecarts} écart(s)",
    }


# --- Mise en page ----------------------------------------------------------------------------
def entete(titre: str, description: str, icone: str | None = None) -> None:
    """Titre de page + une phrase qui dit à quoi elle sert."""
    st.title(f"{icone} {titre}" if icone else titre, anchor=False)
    st.caption(description)


def etapes(noms: list[str], active: int) -> None:
    """Indicateur d'étapes numérotées, selon le code couleur : terminées en vert, en cours
    en orange, à venir en gris. Prend la largeur de son contenu (barre d'actions)."""
    with st.container(horizontal=True, gap="small", vertical_alignment="center", width="content"):
        for k, nom in enumerate(noms):
            libelle = f"{k + 1}. {nom}"
            if k < active:
                st.badge(libelle, icon=":material/check_circle:", color=OK)
            elif k == active:
                st.badge(libelle, icon=":material/radio_button_checked:", color=ATTENTE)
            else:
                st.badge(libelle, icon=":material/radio_button_unchecked:", color=INACTIF)
            if k < len(noms) - 1:
                st.markdown(":gray[:material/chevron_right:]", width="content")


# --- Formulaire : champ et carte de section --------------------------------------------------
def field(label: str, key: str, value: str = "", *, help: str | None = None, modifie: bool = False,
          on_change=None, args: tuple | None = None, disabled: bool = False,
          placeholder: str | None = None) -> str | None:
    """Champ texte standard du formulaire : étiquette toujours visible, même hauteur et même
    style partout. Un champ modifié porte la mention « ● modifié » et un contour orange
    (code couleur) : il est placé dans un conteneur de clé « modifie-… » que vise app.css.
    `key` est la clé du widget : elle ne dépend pas de l'état modifié, la saisie est gardée."""
    with st.container(key=f"{'modifie' if modifie else 'champ'}-{key}", gap=None):
        return st.text_input(label + (" :orange[● modifié]" if modifie else ""), value=value,
                             key=key, help=help, on_change=on_change, args=args,
                             disabled=disabled, placeholder=placeholder)


def render_section(titre: str, icone: str, rangees: list, dessiner, nb_modifies: int = 0,
                   avant=None) -> None:
    """Carte d'une section du document, toujours construite de la même façon : titre avec
    icône, badge orange « n modifié(s) », puis la grille des champs.

    rangees : mise_en_page.rangees() — "demi" : deux colonnes égales ; "pleine" : toute la
    largeur ; "code" : code étroit + raison sociale ([1, 3]).
    dessiner(champ) affiche un champ ; avant() affiche un contenu avant la grille (tableau).
    """
    with st.container(border=True):
        st.markdown(f"**{icone} {titre}**"
                    + (f" :orange-badge[{nb_modifies} modifié(s)]" if nb_modifies else ""))
        if avant:
            avant()
        for r in rangees:
            if r.type == "pleine":
                dessiner(r.champs[0])
                continue
            colonnes = st.columns([1, 3] if r.type == "code" else [1, 1], gap="medium",
                                  vertical_alignment="bottom")
            for colonne, champ in zip(colonnes, r.champs):
                with colonne:
                    dessiner(champ)


def etat_vide(icone: str, titre: str, texte: str) -> None:
    with st.container(border=True, horizontal_alignment="center"):
        st.markdown(f"### {icone} {titre}", text_alignment="center")
        st.caption(texte, text_alignment="center")


def page_vide(titre_page: str, description: str = "", icone: str | None = None) -> None:
    """Écran d'accueil d'une page d'édition quand aucun document n'est en cache."""
    entete(titre_page, description, icone)
    etat_vide(":material/upload_file:", "Ajoutez un connaissement pour commencer",
              "Déposez un PDF dans la barre latérale, à gauche. Il restera disponible dans le "
              "cache, avec vos modifications, d'une session à l'autre.")
    st.stop()


@st.dialog("Confirmer l'action")
def confirmer(message: str, libelle: str, action, *args) -> None:
    """Fenêtre de confirmation pour les actions irréversibles."""
    st.markdown(message)
    with st.container(horizontal=True, horizontal_alignment="right"):
        if st.button("Retour", key="confirmer_non"):
            st.rerun()
        if st.button(libelle, type="primary", key="confirmer_oui"):
            action(*args)
            st.rerun()


def noter_telechargement(document: str, detail: str = "") -> None:
    """Callback de st.download_button : garde la trace dans le journal."""
    journal.ajouter("telechargement", document, detail)


# --- Sélecteur de document (barre latérale) --------------------------------------------------
def generation(cle: str) -> int:
    """Numéro de « génération » des champs d'un document, dans les clés de ses widgets."""
    return st.session_state.get("generations", {}).get(cle, 0)


def oublier_saisies(cle: str) -> None:
    """Remise à zéro des champs d'un document (retour à l'original, annulation, nouveau dépôt).

    Effacer l'état des widgets ne suffit pas : le navigateur garde la dernière valeur saisie
    et la renverrait au clic suivant, ce qui réappliquerait l'ancienne modification. Changer
    la génération donne aux champs de nouvelles clés : ils repartent du texte imprimé."""
    gens = st.session_state.setdefault("generations", {})
    gens[cle] = gens.get(cle, 0) + 1
    for k in [k for k in st.session_state.get("modifs", {}) if k[0] == cle]:
        del st.session_state["modifs"][k]
    for k in [k for k in st.session_state if str(k).startswith(f"t_{cle}_")]:
        del st.session_state[k]


def _deposer() -> None:
    """Callback du dépôt d'un PDF : l'enregistre une seule fois et le sélectionne.

    Un PDF dont le contenu est déjà en cache repart de l'original propre : ses anciennes
    modifications et son PDF modifié sont effacés."""
    cle_widget = f"ajout_pdf_{st.session_state.get('nb_depots', 0)}"
    fichier = st.session_state.get(cle_widget)
    st.session_state["nb_depots"] = st.session_state.get("nb_depots", 0) + 1
    if not fichier:
        return
    donnees = fichier.getvalue()
    cle = cache.cle_document(donnees)
    deja = cache.contient(cle)
    cache.enregistrer_document(fichier.name, donnees, repartir_de_l_original=True)
    oublier_saisies(cle)  # modifications en mémoire et valeurs des champs : on repart de zéro
    st.session_state["doc_choisi"] = cle
    if deja:
        journal.ajouter("ajout", fichier.name,
                        "déjà en cache : reparti de l'original (modifications et PDF modifié effacés)")
        st.toast(f"« {fichier.name} » était déjà en cache : il repart de l'original, sans "
                 "modification.", icon=":material/restore:")
    else:
        journal.ajouter("ajout", fichier.name)
        st.toast(f"« {fichier.name} » ajouté au cache.", icon=":material/upload_file:")


def choisir_document():
    """Sélecteur de document partagé par les pages d'édition, dans la barre latérale.

    Ajouter un PDF le met en cache et le sélectionne. Renvoie la clé du document
    choisi, ou None s'il n'y a encore aucun document.
    """
    with st.sidebar:
        # même style que les titres de groupe du menu (styles/app.css)
        with st.container(key="titre_document"):
            st.markdown("Document")
        # clé changée après chaque dépôt : la zone se vide, et le fichier n'est enregistré
        # qu'une fois (sinon il revenait dans le cache à chaque action, même retiré)
        st.file_uploader("Ajouter un PDF", type=["pdf"],
                         key=f"ajout_pdf_{st.session_state.get('nb_depots', 0)}",
                         on_change=_deposer)

        docs = {d["cle"]: d for d in cache.lister()}
        if not docs:
            st.caption("Aucun document en cache pour l'instant.")
            return None
        # « doc_choisi » survit aux changements de page (la clé du widget, non)
        demande = st.session_state.get("doc_choisi")
        if demande in docs and st.session_state.get("doc_courant") != demande:
            st.session_state["doc_courant"] = demande
        if st.session_state.get("doc_courant") not in docs:
            st.session_state["doc_courant"] = next(iter(docs))
        cle = st.selectbox("Document en cache", list(docs), key="doc_courant",
                           format_func=lambda c: docs[c]["nom"],
                           on_change=lambda: st.session_state.update(
                               doc_choisi=st.session_state["doc_courant"]))
        st.session_state["doc_choisi"] = cle
        d = docs[cle]
        st.caption(f"Ajouté le {d['date']}"
                   + (f" · {d['nb_modifs']} modification(s) en cours" if d["nb_modifs"] else ""))
    return cle


# --- Contrôle QR code / texte imprimé --------------------------------------------------------
def afficher_controle(resultat, zone_image=False, titre="Contrôle QR code / texte imprimé"):
    """Affiche le résultat de coherence.comparer().

    zone_image : la page contient une grande image (une partie du texte visible
    peut être une image, donc non lisible pour le contrôle).
    """
    if resultat is None:
        st.info("Le QR code n'a pas le format d'un connaissement : contrôle impossible.")
        return
    n = nb_differences(resultat)
    introuvables = sum(r["Statut"] == INTROUVABLE for r in resultat)
    if n:
        st.error(f"{n} champ(s) du texte imprimé ne correspondent pas au QR code.", title=titre,
                 icon=":material/error:")
    elif introuvables:
        st.warning(f"Aucune différence trouvée, mais {introuvables} champ(s) n'ont pas pu être "
                   "vérifiés : ils sont absents du texte du PDF.", title=titre,
                   icon=":material/warning:")
    else:
        st.success("Le texte imprimé correspond au QR code.", title=titre,
                   icon=":material/check_circle:")
    if introuvables and zone_image:
        st.warning(
            "Cette page contient une grande image collée dans le document. Les champs "
            "« Introuvable » y figurent probablement. Activez la lecture des images (OCR) dans "
            "« Intégrations et paramètres », ou comparez-les à l'œil avec le contenu du QR code.",
            title="Partie du document en image",
        )
    if any(r.get("Lu sur") == "image (OCR)" for r in resultat):
        st.caption(":material/image: « image (OCR) » : valeur lue automatiquement sur une image "
                   "collée dans le PDF (les espaces peuvent manquer). Elle est modifiable sur la "
                   "page « Modifier un PDF ».")

    # Statuts de coherence affichés sans émoji (une seule famille d'icônes : Material) ; la
    # couleur de la ligne porte le code couleur : rouge = erreur, orange = à vérifier.
    statuts = {CONFORME: "Conforme", DIFFERENT: "Différent", INTROUVABLE: "Introuvable",
               NON_IMPRIME: "Non imprimé"}
    fonds = {"Différent": "background-color: rgba(198, 40, 40, 0.15)",
             "Introuvable": "background-color: rgba(217, 119, 6, 0.15)"}
    df = pd.DataFrame(resultat)
    df["Statut"] = df["Statut"].map(lambda s: statuts.get(s, s))

    def couleur(ligne):
        return [fonds.get(ligne["Statut"], "")] * len(ligne)

    # colonnes utiles d'abord : le tableau est souvent affiché dans un panneau étroit
    ordre = [c for c in ["Champ", "Statut", "QR code", "Texte imprimé", "Section", "Lu sur"]
             if c in df.columns]
    st.dataframe(df.style.apply(couleur, axis=1), hide_index=True, column_order=ordre,
                 column_config={"Texte imprimé": st.column_config.TextColumn("Imprimé")},
                 alt="Comparaison entre le contenu du QR code et le texte imprimé")
