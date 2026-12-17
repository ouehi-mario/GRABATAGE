import pandas as pd
import streamlit as st

import cache_docs as cache
import journal
from composants import entete, etat_document, etat_vide

entete("Tableau de bord",
       "Vue d'ensemble de vos connaissements : contrôles QR code, corrections en cours et "
       "dernières opérations.", ":material/space_dashboard:")

# --- Raccourcis vers les actions principales ------------------------------------------------
RACCOURCIS = [
    ("app_pages/qr_codes.py", ":material/qr_code_scanner:", "Lire des QR codes",
     "Photos ou PDF : lecture et contrôle avec le texte imprimé."),
    ("app_pages/modifier_pdf.py", ":material/edit_document:", "Corriger un PDF",
     "Modifier les champs en gardant la police et la mise en page."),
    ("app_pages/superposer_qr.py", ":material/layers:", "Remplacer le QR code",
     "Poser un QR à jour sur le connaissement."),
    ("app_pages/generer_qr.py", ":material/qr_code_2:", "Générer un QR code",
     "Texte, lien, contact ou Wi-Fi, en PNG ou SVG."),
]
with st.container(horizontal=True, gap="medium"):
    for page, icone, titre, texte in RACCOURCIS:
        with st.container(border=True, height="stretch"):
            st.page_link(page, label=f"**{titre}**", icon=icone)
            st.caption(texte)

docs = cache.lister()
if not docs:
    etat_vide(":material/inbox:", "Aucun document pour l'instant",
              "Ouvrez « Corriger un PDF » et déposez un connaissement dans la barre latérale, "
              "ou lisez directement des QR codes depuis « Lire des QR codes ».")
    st.stop()

with st.spinner("Contrôle des documents en cache..."):
    etats = {}
    for d in docs:
        try:
            etats[d["cle"]] = etat_document(d["cle"])
        except Exception as e:  # PDF abîmé : on l'affiche quand même, en erreur
            etats[d["cle"]] = {"erreur": str(e)}

# --- Indicateurs -----------------------------------------------------------------------------
valides = [e for e in etats.values() if "erreur" not in e]
nb_ecarts = sum(1 for e in valides if e["ecarts"])
nb_modifs = sum(e["modifs"] for e in valides)
nb_a_revalider = sum(1 for e in valides if e["modifs"] and not e["a_jour"])
nb_conformes = sum(1 for e in valides if e["controle"] in ("Conforme", "QR mis à jour"))

with st.container(horizontal=True, gap="medium"):
    st.metric("Documents en cache", len(docs), icon=":material/folder:", border=True)
    st.metric("Conformes au QR code", f"{nb_conformes} / {len(docs)}",
              icon=":material/verified:", border=True)
    st.metric("Documents avec écarts", nb_ecarts, icon=":material/error:", border=True,
              help="Documents dont le texte imprimé ne correspond pas au QR code "
                   "(modifications en cours comprises).")
    st.metric("Modifications en cours", nb_modifs, icon=":material/edit:", border=True,
              delta=f"{nb_a_revalider} PDF à (re)valider" if nb_a_revalider else None,
              delta_color="off", delta_arrow="off")

# --- Alertes ---------------------------------------------------------------------------------
noms = {d["cle"]: d["nom"] for d in docs}
alertes = [(c, e) for c, e in etats.items() if "erreur" in e or e["ecarts"]
           or (e["modifs"] and not e["a_jour"])]


def ouvrir(cle: str) -> None:
    st.session_state["doc_choisi"] = cle
    st.session_state["aller_modifier"] = True


if st.session_state.pop("aller_modifier", False):
    st.switch_page("app_pages/modifier_pdf.py")


col_gauche, col_droite = st.columns([3, 2], gap="large")

with col_gauche:
    st.subheader(":material/folder_open: Documents", anchor=False)
    if alertes:
        with st.container(border=True):
            st.markdown("**:material/notifications_active: À traiter**")
            for c, e in alertes:
                if "erreur" in e:
                    raison = f":red[PDF illisible : {e['erreur']}]"
                elif e["ecarts"]:
                    raison = f":red[{e['ecarts']} écart(s) avec le QR code]"
                else:
                    raison = f":orange[{e['modifs']} modification(s) non validée(s)]"
                with st.container(horizontal=True, vertical_alignment="center"):
                    st.markdown(f"{noms[c]} — {raison}")
                    st.space("stretch")
                    st.button("Ouvrir", key=f"ouvrir_{c}", icon=":material/arrow_forward:",
                              type="tertiary", on_click=ouvrir, args=(c,))

    lignes = []
    for d in docs:
        e = etats[d["cle"]]
        if "erreur" in e:
            lignes.append({"cle": d["cle"], "Document": d["nom"], "Ajouté le": d["date"],
                           "Contrôle QR": "⚠️ PDF illisible", "Modifications": 0, "PDF modifié": "—"})
            continue
        controle = {"Conforme": "✅ Conforme", "QR mis à jour": "✅ QR mis à jour",
                    "Pas de QR code": "— Pas de QR code",
                    "QR code non reconnu": "❔ QR non reconnu"}.get(e["controle"], f"❌ {e['controle']}")
        pdf = "✅ À jour" if e["a_jour"] else ("🟠 À revalider" if e["valide"] else "— Non créé")
        lignes.append({"cle": d["cle"], "Document": d["nom"], "Ajouté le": d["date"],
                       "Contrôle QR": controle, "Modifications": e["modifs"], "PDF modifié": pdf})
    df = pd.DataFrame(lignes)
    selection = st.dataframe(
        df, hide_index=True, column_order=["Document", "Contrôle QR", "Modifications",
                                           "PDF modifié", "Ajouté le"],
        on_select="rerun", selection_mode="single-row", key="table_docs",
        alt="Documents en cache avec leur état de contrôle et de modification",
    )
    lignes_choisies = selection.selection.rows
    with st.container(horizontal=True):
        st.button("Ouvrir le document sélectionné", icon=":material/edit_document:", type="primary",
                  disabled=not lignes_choisies, on_click=ouvrir,
                  args=(df.iloc[lignes_choisies[0]]["cle"],) if lignes_choisies else ("",))
        st.caption("Sélectionnez une ligne puis ouvrez-la pour la corriger.")

with col_droite:
    st.subheader(":material/history: Dernières opérations", anchor=False)
    # les modifications champ par champ sont détaillées sur la page « Historique »
    operations = [op for op in journal.lire() if op["type"] not in journal.TYPES_CHAMP][:12]
    if not operations:
        st.caption("Aucune opération enregistrée pour l'instant. Les ajouts, validations, "
                   "téléchargements et lectures de QR codes apparaîtront ici.")
    with st.container(border=bool(operations)):
        for op in operations:
            libelle, icone = journal.TYPES.get(op["type"], (op["type"], ":material/info:"))
            with st.container(horizontal=True, gap="small", vertical_alignment="center"):
                st.markdown(f"{icone} **{libelle}**" + (f" — {op['document']}" if op["document"] else "")
                            + (f"  \n:gray[{op['detail']}]" if op["detail"] else ""))
                st.space("stretch")
                st.caption(op["date"][:16], width="content")
