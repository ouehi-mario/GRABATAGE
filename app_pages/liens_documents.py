"""Tableau de bord des liens entre connaissements originaux et modifiés, par N° de connaissement."""
import pandas as pd
import streamlit as st

import cache_docs as cache
import journal
import liens
from composants import entete, etat_vide, lire_qr, noter_telechargement, reglages_ocr, texte_des_images
from editer_pdf import extraire

entete("Originaux et modifiés",
       "Lien entre chaque connaissement original et sa version modifiée, par le N° de "
       "connaissement : ce qui a changé, qui a validé, et les documents qui se suivent.",
       ":material/account_tree:")


@st.cache_data(show_spinner=False, max_entries=100)
def lire_pdf(donnees: bytes, reglages: tuple) -> tuple[dict, list[str]]:
    """(valeurs imprimées par champ, textes des QR codes) d'un PDF."""
    spans = extraire(donnees) + texte_des_images(donnees, reglages)
    return liens.valeurs(spans), [t for _ou, textes in lire_qr("document.pdf", donnees) for t in textes]


def ouvrir(cle: str) -> None:
    st.session_state["doc_choisi"] = cle
    st.session_state["aller_modifier"] = True


if st.session_state.pop("aller_modifier", False):
    st.switch_page("app_pages/modifier_pdf.py")

docs = cache.lister()
if not docs:
    etat_vide(":material/account_tree:", "Aucun connaissement en cache",
              "Ajoutez un PDF sur « Modifier un PDF » : il apparaîtra ici avec sa version "
              "modifiée une fois validée.")
    st.stop()

# --- Lecture des originaux et des modifiés ---------------------------------------------------
reglages = reglages_ocr()
fiches, erreurs = [], []
with st.spinner("Lecture des N° de connaissement..."):
    for d in docs:
        try:
            original, qr_o = lire_pdf(cache.charger_pdf(d["cle"]), reglages)
            modifie, qr_m = (lire_pdf(d["modifie"].read_bytes(), reglages) if d["modifie"]
                             else (None, []))
        except Exception as e:  # PDF abîmé : signalé, le reste s'affiche
            erreurs.append(f"{d['nom']} : {e}")
            continue
        fiches.append(liens.Fiche(d["cle"], d["nom"], original, modifie,
                                  liens.numero_qr(qr_o), liens.numero_qr(qr_m)))
liens_docs = liens.relier(fiches)
par_cle = {f.cle: f for f in fiches}
infos_docs = {d["cle"]: d for d in docs}

# dernière validation de chaque document (date, personne), d'après l'historique
validations = {}
for e in journal.lire():  # du plus récent au plus ancien
    if e["type"] == "validation" and e.get("document"):
        validations.setdefault(e["document"], e)

for message in erreurs:
    st.warning(message, title="PDF illisible", icon=":material/error:")

# --- Indicateurs -----------------------------------------------------------------------------
modifies = [f for f in fiches if f.modifie is not None]
with st.container(horizontal=True, gap="medium"):
    st.metric("Connaissements originaux", len(fiches), icon=":material/folder:", border=True)
    st.metric("Versions modifiées", len(modifies), icon=":material/folder_special:", border=True)
    st.metric("N° de connaissement changés", sum(f.numero_change for f in modifies),
              icon=":material/swap_horiz:", border=True,
              help="Versions modifiées dont le N° de connaissement n'est plus celui de l'original.")
    st.metric("Liens entre documents", len(liens_docs), icon=":material/link:", border=True,
              help="Un document ajouté porte le N° de la version modifiée d'un autre document.")

recherche = st.text_input("Rechercher", placeholder="N° de connaissement ou nom du document",
                          icon=":material/search:", label_visibility="collapsed")
if recherche.strip():
    motif = recherche.strip().replace(" ", "").upper()
    gardees = {f.cle for f in fiches
               if any(motif in (x or "").replace(" ", "").upper()
                      for x in (f.nom, f.numero_original, f.numero_modifie))}
    # garder aussi les documents liés, pour ne pas couper une chaîne
    for s, c, _n in liens_docs:
        if s in gardees or c in gardees:
            gardees |= {s, c}
    affichees = [f for f in fiches if f.cle in gardees]
else:
    affichees = fiches

# --- Schéma des liens ------------------------------------------------------------------------
with st.container(border=True):
    st.markdown("**:material/account_tree: Schéma des liens par N° de connaissement**")
    if affichees:
        cles = {f.cle for f in affichees}
        st.graphviz_chart(liens.graphe(affichees, [l for l in liens_docs
                                                    if l[0] in cles and l[1] in cles]),
                          width="content")
        st.caption(":gray-badge[Original] :orange-badge[Modifié, N° changé] "
                   ":green-badge[Modifié, même N°] :blue[- - -] même N° qu'un autre document "
                   "(version modifiée ajoutée de nouveau)")
    else:
        st.caption("Aucun document ne correspond à la recherche.")

# --- Tableau ---------------------------------------------------------------------------------
QR_ETAT = {True: "À jour", False: "Ancien N°", None: "—"}
lignes = []
for f in affichees:
    v = validations.get(f.nom, {})
    lignes.append({
        "cle": f.cle,
        "Document": f.nom,
        "N° original": f.numero_original or "Illisible",
        "N° modifié": (f.numero_modifie or "Illisible") if f.modifie is not None else "Pas encore validé",
        "N° changé": f.numero_change,
        "Champs changés": len(f.changements),
        "Changements": " ; ".join(f"{c} : {a or '—'} → {n or '—'}" for c, a, n in f.changements),
        "QR modifié": QR_ETAT[f.qr_a_jour],
        "Validé le": v.get("date", "")[:16],
        "Par": (v.get("utilisateur") or journal.NON_IDENTIFIE) if v else "",
        "Lié à": ", ".join(par_cle[c].nom for c in f.derive_de + f.reutilise_par),
    })
df = pd.DataFrame(lignes)

st.subheader(":material/table_rows: Correspondance des N°", anchor=False)
selection = st.dataframe(
    df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
    column_order=["Document", "N° original", "N° modifié", "N° changé", "Champs changés",
                  "Changements", "QR modifié", "Validé le", "Par", "Lié à"],
    column_config={
        "N° original": st.column_config.TextColumn(pinned=True),
        "N° changé": st.column_config.CheckboxColumn(),
        "Champs changés": st.column_config.NumberColumn(format="%d"),
        "Changements": st.column_config.TextColumn(width="large"),
        "QR modifié": st.column_config.TextColumn(
            help="N° lu dans le QR code du PDF modifié : « À jour » s'il est le N° imprimé."),
        "Lié à": st.column_config.TextColumn(
            help="Documents qui portent le même N° (avant ou après modification)."),
    },
    alt="Correspondance entre les N° de connaissement originaux et modifiés",
) if not df.empty else None

with st.container(horizontal=True, vertical_alignment="center"):
    if not df.empty:
        st.download_button("Exporter en CSV",
                           df.drop(columns="cle").to_csv(index=False, sep=";").encode("utf-8-sig"),
                           file_name="originaux_et_modifies.csv", mime="text/csv",
                           icon=":material/download:")
    st.caption("Sélectionnez une ligne pour comparer l'original et le modifié champ par champ.")

# --- Détail d'un document --------------------------------------------------------------------
lignes_choisies = selection.selection.rows if selection else []
if lignes_choisies:
    f = par_cle[df.iloc[lignes_choisies[0]]["cle"]]
    d = infos_docs[f.cle]
    with st.container(border=True):
        st.markdown(f"**:material/compare: {f.nom}** — "
                    f"`{f.numero_original or '?'}` → `{f.numero_modifie or 'pas encore validé'}`")
        comparaison = pd.DataFrame([{
            "Champ": c,
            "Original": f.original.get(c, ""),
            "Modifié": "" if f.modifie is None else f.modifie.get(c, ""),
            "État": "Modifié" if any(c == x for x, _a, _n in f.changements) else "Identique",
        } for c in liens.CHAMPS])
        st.dataframe(comparaison, hide_index=True, width="stretch",
                     column_config={"État": st.column_config.TextColumn(width="small")},
                     alt=f"Comparaison champ par champ de {f.nom}")
        if f.derive_de:
            st.caption(":blue[:material/link:] Ce document porte le N° de la version modifiée de : "
                       + ", ".join(f"« {par_cle[c].nom} »" for c in f.derive_de))
        if f.reutilise_par:
            st.caption(":blue[:material/link:] Sa version modifiée a été ajoutée de nouveau : "
                       + ", ".join(f"« {par_cle[c].nom} »" for c in f.reutilise_par))
        with st.container(horizontal=True):
            st.download_button("Original", cache.charger_pdf(f.cle), file_name=d["original"].name,
                               mime="application/pdf", icon=":material/download:",
                               key=f"dl_o_{f.cle}", on_click=noter_telechargement,
                               args=(f.nom, "PDF original"))
            if d["modifie"]:
                st.download_button("Modifié", d["modifie"].read_bytes(), file_name=d["modifie"].name,
                                   mime="application/pdf", icon=":material/download:",
                                   key=f"dl_m_{f.cle}", on_click=noter_telechargement,
                                   args=(f.nom, "PDF modifié"))
            st.button("Ouvrir dans « Modifier un PDF »", icon=":material/edit_document:",
                      type="primary", on_click=ouvrir, args=(f.cle,))
