import hashlib

import pandas as pd
import streamlit as st

import cache_docs as cache
import journal
from coherence import comparer, nb_differences
from composants import (afficher_controle, entete, etapes, etat_vide, lire_qr, noter_telechargement,
                        texte_des_images)
from editer_pdf import apercu, extraire, grandes_images
from lire_qrcode import CHAMPS, analyser


@st.cache_data(show_spinner=False, max_entries=50)
def apercu_fichier(nom: str, donnees: bytes) -> dict[str, bytes]:
    return dict(apercu(donnees, nom))


@st.cache_data(show_spinner=False, max_entries=50)
def images_pdf(donnees: bytes) -> dict[int, int]:
    return grandes_images(donnees)


def texte_pdf(donnees: bytes) -> list[dict]:
    return extraire(donnees) + texte_des_images(donnees)


entete("Lire les QR codes",
       "Lisez les QR codes de photos ou de PDF de connaissements et contrôlez-les avec le texte "
       "imprimé. Exportez le résultat en CSV.", ":material/qr_code_scanner:")
zone_etapes = st.container()
ETAPES = ["Choisir les fichiers", "Lecture", "Résultats", "Export"]

# --- 1. Sélection ----------------------------------------------------------------------------
with st.container(border=True):
    col_ajout, col_cache = st.columns(2, gap="large")
    with col_ajout:
        fichiers = st.file_uploader("Photos (jpg, png) ou PDF", type=["jpg", "jpeg", "png", "pdf"],
                                    accept_multiple_files=True)
    with col_cache:
        docs = {d["cle"]: d["nom"] for d in cache.lister()}
        choisis = st.pills("Ou des documents déjà en cache", list(docs), selection_mode="multi",
                           format_func=docs.get, key="qr_docs_cache") if docs else []
        if not docs:
            st.caption("Les PDF ajoutés sur « Modifier un PDF » apparaîtront aussi ici.")

entrees = [(f.name, f.getvalue()) for f in fichiers or []]
entrees += [(docs[c], cache.charger_pdf(c)) for c in choisis or []]

if not entrees:
    with zone_etapes:
        etapes(ETAPES, 0)
    etat_vide(":material/qr_code_scanner:", "Aucun fichier à lire",
              "Déposez une ou plusieurs photos ou PDF, ou choisissez des documents en cache.")
    st.stop()

# --- 2. Lecture ------------------------------------------------------------------------------
analyses = []
barre = st.progress(0.0, text="Lecture des QR codes...")
for n, (nom, donnees) in enumerate(entrees, 1):
    barre.progress(n / len(entrees), text=f"Lecture de {nom} ({n}/{len(entrees)})...")
    try:
        pages = lire_qr(nom, donnees)
        images = apercu_fichier(nom, donnees)
        analyses.append({"nom": nom, "donnees": donnees, "pages": pages, "images": images})
    except Exception as e:
        analyses.append({"nom": nom, "erreur": str(e)})
barre.empty()

signature = hashlib.md5("|".join(sorted(hashlib.md5(d).hexdigest() for _, d in entrees)).encode()).hexdigest()
if st.session_state.get("derniere_lecture") != signature:
    st.session_state["derniere_lecture"] = signature
    nb_qr = sum(len(t) for a in analyses if "pages" in a for _, t in a["pages"])
    journal.ajouter("lecture", ", ".join(n for n, _ in entrees)[:120], f"{nb_qr} QR code(s) lu(s)")

# Contrôle de chaque QR code au format connaissement
recap = []
for a in analyses:
    a["qr"] = []
    for ou, textes in a.get("pages", []):
        for i, texte in enumerate(textes, 1):
            lignes, complet = analyser(texte)
            ctrl = None
            if complet and a["nom"].lower().endswith(".pdf"):
                num_page = int(ou.split()[-1])
                spans_page = [s for s in texte_pdf(a["donnees"]) if s["page"] == num_page]
                ctrl = comparer(texte, spans_page) if spans_page else None
            a["qr"].append({"ou": ou, "i": i, "texte": texte, "lignes": lignes, "complet": complet,
                            "controle": ctrl})
            if complet:
                recap.append({"Fichier": a["nom"], "Emplacement": ou, **dict(lignes),
                              "Contrôle": ("—" if ctrl is None else
                                           f"{nb_differences(ctrl)} écart(s)" if nb_differences(ctrl)
                                           else "Conforme")})

# --- 3. Résultats ----------------------------------------------------------------------------
nb_qr = sum(len(a["qr"]) for a in analyses)
nb_ecarts = sum(1 for a in analyses for q in a["qr"] if q["controle"] and nb_differences(q["controle"]))
nb_ok = sum(1 for a in analyses for q in a["qr"] if q["controle"] and not nb_differences(q["controle"]))
sans_qr = sum(1 for a in analyses if "erreur" not in a and not a["qr"])

with zone_etapes:
    etapes(ETAPES, 3 if recap else 2)

with st.container(horizontal=True, gap="medium"):
    st.metric("Fichiers analysés", len(analyses), icon=":material/description:", border=True)
    st.metric("QR codes lus", nb_qr, icon=":material/qr_code:", border=True)
    st.metric("Conformes au texte", nb_ok, icon=":material/verified:", border=True)
    st.metric("Avec écarts", nb_ecarts, icon=":material/error:", border=True)


def corriger(nom: str, donnees: bytes) -> None:
    st.session_state["doc_choisi"] = cache.enregistrer_document(nom, donnees)
    st.session_state["aller_modifier"] = True


if st.session_state.pop("aller_modifier", False):
    st.switch_page("app_pages/modifier_pdf.py")

for k, a in enumerate(analyses):
    if "erreur" in a:
        statut, icone = "Fichier illisible", ":material/error:"
    elif not a["qr"]:
        statut, icone = "Aucun QR code lu", ":material/help:"
    elif any(q["controle"] and nb_differences(q["controle"]) for q in a["qr"]):
        statut, icone = "Écarts avec le texte imprimé", ":material/error:"
    elif any(q["controle"] for q in a["qr"]):
        statut, icone = "Conforme", ":material/check_circle:"
    else:
        statut, icone = f"{len(a['qr'])} QR code(s) lu(s)", ":material/qr_code:"
    probleme = statut not in ("Conforme",) and not statut.endswith("lu(s)")
    with st.expander(f"**{a['nom']}** — {statut}", icon=icone, expanded=probleme or len(analyses) == 1):
        if "erreur" in a:
            st.error(a["erreur"], title="Fichier illisible", icon=":material/error:")
            continue
        if a["nom"].lower().endswith(".pdf") and any(q["controle"] for q in a["qr"]):
            st.button("Corriger ce document", key=f"corriger_{k}", icon=":material/edit_document:",
                      on_click=corriger, args=(a["nom"], a["donnees"]),
                      type="primary" if probleme else "secondary",
                      help="Ajoute le PDF au cache et l'ouvre dans « Modifier un PDF ».")
        for ou, textes in a["pages"]:
            col_image, col_resultat = st.columns([2, 3], gap="large")
            with col_image:
                if ou in a["images"]:
                    st.image(a["images"][ou], caption=ou.capitalize(), alt=f"Aperçu de {a['nom']}, {ou}")
            with col_resultat:
                qrs = [q for q in a["qr"] if q["ou"] == ou]
                if not qrs:
                    st.warning(f"Aucun QR code lu ({ou}). Essayez une photo plus nette ou une "
                               "résolution plus haute dans « Intégrations et paramètres ».",
                               icon=":material/help:")
                for q in qrs:
                    st.markdown(f"**{ou.capitalize()} — QR code {q['i']}**")
                    if not q["complet"]:
                        st.warning(f"{len(q['lignes'])} parties trouvées au lieu de {len(CHAMPS)} : "
                                   "format inattendu ou valeur contenant un « / ».",
                                   icon=":material/warning:")
                    if q["controle"]:
                        afficher_controle(q["controle"],
                                          zone_image=int(ou.split()[-1]) in images_pdf(a["donnees"]))
                    elif q["complet"] and a["nom"].lower().endswith(".pdf"):
                        st.caption("Page scannée sans texte : contrôle QR / texte impossible.")
                    elif q["complet"]:
                        st.caption("Contrôle QR / texte disponible uniquement pour les PDF.")
                    with st.expander("Contenu du QR code", icon=":material/data_object:"):
                        st.code(q["texte"], language=None, wrap_lines=True)
                        st.table(pd.DataFrame(q["lignes"], columns=["Champ", "Valeur"]).set_index("Champ"))

# --- 4. Export -------------------------------------------------------------------------------
if recap:
    st.subheader(":material/table_view: Récapitulatif", anchor=False)
    df = pd.DataFrame(recap)
    st.dataframe(df, hide_index=True, alt="Récapitulatif des QR codes lus")
    st.download_button("Télécharger en CSV", df.to_csv(index=False, sep=";").encode("utf-8-sig"),
                       file_name="qr_codes.csv", mime="text/csv", icon=":material/download:",
                       type="primary", on_click=noter_telechargement,
                       args=("qr_codes.csv", f"récapitulatif de {len(recap)} QR code(s)"))
elif sans_qr == len(analyses):
    st.caption("Aucun QR code au format connaissement : rien à exporter.")
