"""Historique des modifications : toutes les opérations du journal, avec la personne qui les
a faites et, pour une modification de champ, la valeur avant et après."""
from datetime import date

import pandas as pd
import streamlit as st

import journal
from composants import entete, etat_vide

entete("Historique des modifications",
       "Toutes les modifications et opérations faites sur les connaissements : qui, quand, "
       "sur quel document, et pour chaque champ la valeur avant et après.",
       ":material/manage_history:")

entrees = journal.lire()
if not entrees:
    etat_vide(":material/history:", "Aucune opération enregistrée",
              "Les modifications de champs, validations, téléchargements et ajouts de documents "
              "apparaîtront ici, avec le nom de la personne qui les a faits.")
    st.stop()

ACTIONS = {t: libelle for t, (libelle, _icone) in journal.TYPES.items()}
df = pd.DataFrame([{
    "Date": e["date"],
    "Utilisateur": e.get("utilisateur") or journal.NON_IDENTIFIE,
    "Action": ACTIONS.get(e["type"], e["type"]),
    "Document": e.get("document") or "",
    "Champ": e.get("champ", ""),
    "Avant": e.get("avant", ""),
    "Après": e.get("apres", ""),
    "Détail": e.get("detail", ""),
} for e in entrees])
# anciennes entrées sans les secondes : les deux formats sont lus
df["Date"] = pd.to_datetime(df["Date"], format="mixed", dayfirst=True, errors="coerce")

# --- Filtres ---------------------------------------------------------------------------------
with st.container(horizontal=True, gap="small", vertical_alignment="bottom"):
    utilisateurs = st.multiselect("Utilisateur", sorted(df["Utilisateur"].unique()),
                                  placeholder="Tous")
    documents = st.multiselect("Document", sorted(d for d in df["Document"].unique() if d),
                               placeholder="Tous")
    actions = st.multiselect("Action", [a for a in ACTIONS.values() if a in set(df["Action"])],
                             placeholder="Toutes")
    jour_min = df["Date"].min().date() if df["Date"].notna().any() else date.today()
    periode = st.date_input("Période", (jour_min, date.today()), format="DD/MM/YYYY")
recherche = st.text_input("Rechercher", placeholder="Nom de champ, valeur, détail...",
                          icon=":material/search:", label_visibility="collapsed")

vue = df
if utilisateurs:
    vue = vue[vue["Utilisateur"].isin(utilisateurs)]
if documents:
    vue = vue[vue["Document"].isin(documents)]
if actions:
    vue = vue[vue["Action"].isin(actions)]
if isinstance(periode, tuple) and len(periode) == 2:
    debut, fin = periode
    jours = vue["Date"].dt.date
    vue = vue[(jours >= debut) & (jours <= fin)]
if recherche.strip():
    motif = recherche.strip().lower()
    texte = vue[["Champ", "Avant", "Après", "Détail", "Document"]].astype(str).agg(" ".join, axis=1)
    vue = vue[texte.str.lower().str.contains(motif, regex=False)]

# --- Synthèse --------------------------------------------------------------------------------
champs = vue[vue["Champ"] != ""]
with st.container(horizontal=True, gap="medium"):
    st.metric("Opérations", len(vue), icon=":material/history:", border=True)
    st.metric("Champs modifiés", len(champs), icon=":material/edit:", border=True)
    st.metric("Documents", vue.loc[vue["Document"] != "", "Document"].nunique(),
              icon=":material/description:", border=True)
    st.metric("Utilisateurs", vue["Utilisateur"].nunique(), icon=":material/group:", border=True)

if (vue["Utilisateur"] == journal.NON_IDENTIFIE).any():
    st.caption(":orange[:material/person_off:] Certaines opérations ont été faites sans nom : "
               "saisissez « Votre nom » dans la barre latérale pour être identifié.")

# --- Tableau ---------------------------------------------------------------------------------
st.dataframe(
    vue, hide_index=True, width="stretch", height=560,
    column_config={
        "Date": st.column_config.DatetimeColumn("Date", format="DD/MM/YYYY HH:mm:ss", pinned=True),
        "Utilisateur": st.column_config.TextColumn("Utilisateur", pinned=True),
        "Avant": st.column_config.TextColumn("Avant", help="Valeur avant la modification"),
        "Après": st.column_config.TextColumn("Après", help="Valeur après la modification"),
    },
    alt="Historique des modifications et opérations, avec l'utilisateur",
)

with st.container(horizontal=True, vertical_alignment="center"):
    export = vue.assign(Date=vue["Date"].dt.strftime("%d/%m/%Y %H:%M:%S"))
    st.download_button(
        "Exporter en CSV", export.to_csv(index=False, sep=";").encode("utf-8-sig"),
        file_name=f"historique_{date.today():%Y-%m-%d}.csv", mime="text/csv",
        icon=":material/download:", disabled=vue.empty)
    st.caption(f"Les {journal.TAILLE_MAX} dernières opérations sont conservées. "
               "Le CSV s'ouvre directement dans Excel.")
