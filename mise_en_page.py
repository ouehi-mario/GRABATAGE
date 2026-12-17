"""Présentation des champs de la page « Modifier un PDF » : étiquettes et grille.

Fonctions pures (sans Streamlit). À partir des sections de coherence.decouper_sections(),
elles décident pour chaque morceau de texte une étiquette claire, une largeur et une
place dans la grille à deux colonnes. La page n'a plus qu'à dessiner les rangées.

Rien n'est créé ni renuméroté : chaque champ renvoie à l'index de son morceau dans
`tous` (texte du PDF puis texte lu par OCR), exactement comme les modifications.
Les connaissements reçoivent des étiquettes métier (« Code expéditeur », « Heure
d'édition »...) ; tout autre PDF reçoit des étiquettes génériques (« Date », « Texte »).
"""
import re
import unicodedata
from dataclasses import dataclass

from editer_pdf import nettoyer_libelle

# Champ plus long que ce nombre de caractères : toute la largeur de la carte
LONGUEUR_PLEINE = 40


def cle(texte):
    """'N° Connaissement :' -> 'n connaissement' (sans accents ni ponctuation)."""
    t = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


# Libellé du PDF (clé) -> étiquette affichée : une casse, des accents corrects et le même
# vocabulaire dans toutes les sections (« Représentant », « Téléphone », « Adresse »...).
ETIQUETTES = {
    "expediteur": "Code expéditeur",
    "destinataire": "Code destinataire",
    "representant": "Représentant",
    "contact s": "Téléphone",
    "contact": "Téléphone",
    "contact tel": "Téléphone",
    "telephone": "Téléphone",
    "adresse": "Adresse",
    "magasin": "Magasin",
    "departement": "Département",
    "sous prefecture": "Sous-préfecture",
    "nom transporteur": "Nom transporteur",
    "immat vehicule": "Immat. véhicule",
    "immat remorque": "Immat. remorque",
    "nom chauffeur": "Nom chauffeur",
    "destination": "Destination",
    "lieu d arrivee": "Lieu d'arrivée",
    "lieu de depart": "Lieu de départ",
    "campagne": "Campagne",
    "produit": "Produit",
    "recolte": "Récolte",
    "traite": "Traite",
    "port": "Port",
    "n connaissement": "N° connaissement",
    "distance": "Distance",
    "cout tkm": "Coût TKM",
    "cout de transport theorique": "Coût de transport théorique",
    "cout de transport reel": "Coût de transport réel",
    "date edition": "Date d'édition",
    "date reception": "Date de réception",
    "nom": "Nom",
    # tableau des quantités
    "rubrique": "Rubrique",
    "quantite chargee": "Quantité chargée",
    "quantite receptionnee": "Quantité réceptionnée",
    "certification": "Certification",
    "nombre de sacs": "Nombre de sacs",
    "poids brut kg": "Poids brut (kg)",
    "poids net kg": "Poids net (kg)",
}

# Libellés dont la valeur est un code suivi, sur la même ligne, de la raison sociale
CODES_AVEC_NOM = {"expediteur", "destinataire"}
# Titres de section imprimés seuls sur leur ligne
TITRES_SECTION = {"expediteur", "transporteur", "destinataire"}
# Ordre d'affichage imposé dans une section (clés d'étiquette), le reste suit
ORDRE = {
    "transporteur": ["nom transporteur", "nom chauffeur", "immat vehicule", "immat remorque"],
}
# Types de connaissement imprimés seuls dans l'en-tête (« TRACE »)
TYPES_DOCUMENT = {"trace"}
DEVISES = {"fcfa", "xof", "cfa", "eur", "euro", "euros", "usd"}


def etiquette_libelle(texte):
    """Étiquette affichée pour un libellé du PDF (« Representant   : » -> « Représentant »)."""
    propre = nettoyer_libelle(texte)
    if cle(propre) in ETIQUETTES:
        return ETIQUETTES[cle(propre)]
    return propre[:1].upper() + propre[1:].lower() if propre.isupper() else propre


def _etiquette_valeur_seule(section, texte):
    """Étiquette d'un morceau de texte sans libellé « ... : » devant lui."""
    t = texte.strip()
    k = cle(t)
    if re.fullmatch(r"\d{1,2}:\d{2}(:\d{2}){0,2}", t):
        return "Heure d'édition" if section == "entete" else "Heure"
    if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{2,4}", t):
        return "Date d'édition" if section == "entete" else "Date"
    if re.fullmatch(r"\d+\s*/\s*\d+", t):
        return "Numéro de page"
    if section == "entete" and "connaissement" in k:
        return "Titre du document"
    if k in TITRES_SECTION or (k == "rubrique" and section == "quantites"):
        return "Libellé section"
    if section == "entete" and k in TYPES_DOCUMENT:
        return "Type"
    if k.startswith("signature"):
        return "Mention de signature"
    if re.match(r"nb\b", k):
        return "Note"
    if k in DEVISES:
        return "Devise"
    if re.fullmatch(r"-?[\d  ]+([.,]\d+)?", t):
        return "Nombre"
    return "Texte"


@dataclass
class Champ:
    """Un champ du formulaire : `index` dans `tous`, ou None pour un libellé imprimé
    sans valeur (affiché comme un champ vide, non modifiable)."""
    index: int | None
    etiquette: str
    pleine: bool = False      # occupe toute la largeur de la carte
    libelle_de: str = ""      # champ du libellé lui-même (« Modifier aussi les libellés »)
    compagnon: bool = False   # reste sur la rangée du champ précédent (devise, code CFS...)
    de_libelle: bool = False  # étiquette tirée d'un libellé « ... : » du PDF


@dataclass
class Rangee:
    """Une rangée de la grille : "demi" (1 ou 2 champs, colonnes égales), "pleine"
    (un champ sur toute la largeur) ou "code" (code étroit + raison sociale, [1, 3])."""
    type: str
    champs: list


def _champs_de_ligne(section, ligne, tous, libelles):
    """Champs d'une ligne de editer_pdf.structurer(), de gauche à droite."""
    champs = []
    for k, g in enumerate(ligne):
        if g["libelle"] is not None:
            lib = tous[g["libelle"]]["texte"]
            nom = etiquette_libelle(lib)
            if libelles:
                champs.append(Champ(g["libelle"], f"Libellé « {nom} »", libelle_de=nom))
            if not g["valeurs"]:
                if not libelles:
                    champs.append(Champ(None, nom))
                continue
            for n, i in enumerate(g["valeurs"]):
                if n == 0:
                    etiquette = nom
                elif cle(tous[i]["texte"]) in DEVISES:
                    etiquette = "Devise"
                elif cle(lib).startswith("magasin") and re.match(r"cfs\b", cle(tous[i]["texte"])):
                    etiquette = "Code CFS"
                else:
                    etiquette = f"{nom} (suite)"
                champs.append(Champ(i, etiquette, compagnon=n > 0, de_libelle=n == 0))
            continue
        # valeurs sans libellé : raison sociale après un code, sinon d'après le contenu
        precedent = ligne[k - 1] if k else None
        for n, i in enumerate(g["valeurs"]):
            if (n == 0 and precedent and precedent["libelle"] is not None and precedent["valeurs"]
                    and cle(nettoyer_libelle(tous[precedent["libelle"]]["texte"])) in CODES_AVEC_NOM):
                champs.append(Champ(i, "Raison sociale"))
            else:
                champs.append(Champ(i, _etiquette_valeur_seule(section, tous[i]["texte"])))
    for c in champs:
        texte = tous[c.index]["texte"].strip() if c.index is not None else ""
        c.pleine = (len(texte) > LONGUEUR_PLEINE
                    or c.etiquette in ("Titre du document", "Note"))
    return champs


# Écart horizontal maximal (pt) entre une valeur isolée et la valeur qu'elle complète
ECART_COLONNE = 45


def _parent_valeur_isolee(ligne, nouveaux, precedents, tous):
    """Champ (déjà placé) que complète une valeur seule sur sa ligne, ou None.

    Ex. « Coût TKM : 7,14 » puis, une ligne plus bas et à la même position, « 7,14 ».
    """
    if (len(ligne) != 1 or ligne[0]["libelle"] is not None or len(nouveaux) != 1
            or nouveaux[0].etiquette not in ("Nombre", "Texte")):
        return None
    x0 = tous[nouveaux[0].index]["bbox"][0]
    candidats = [c for c in precedents if c.de_libelle and c.index is not None
                 and abs(tous[c.index]["bbox"][0] - x0) <= ECART_COLONNE]
    return candidats[-1] if candidats else None


def _ordonner(section, champs):
    ordre = ORDRE.get(section)
    if not ordre:
        return champs
    rang = {k: n for n, k in enumerate(ordre)}
    return sorted(champs, key=lambda c: rang.get(cle(c.libelle_de or c.etiquette), len(rang)))


def rangees(section, lignes, tous, libelles=False):
    """Rangées de la grille pour une section (liste de lignes de structurer()).

    Les champs suivent l'ordre de lecture du document (ou l'ordre imposé par ORDRE) et
    remplissent deux colonnes égales ; un champ long prend toute la largeur ; un code
    suivi de sa raison sociale forme une rangée [1, 3].
    """
    resultat, en_attente = [], []

    def vider():
        for n in range(0, len(en_attente), 2):
            resultat.append(Rangee("demi", en_attente[n:n + 2]))
        en_attente.clear()

    champs = []
    for ligne in lignes:
        nouveaux = _champs_de_ligne(section, ligne, tous, libelles)
        parent = _parent_valeur_isolee(ligne, nouveaux, champs, tous)
        if parent is not None:
            # valeur seule sur sa ligne, sous la valeur d'un libellé : elle le complète
            nouveaux[0].etiquette = f"{parent.etiquette} (2ᵉ ligne)"
            nouveaux[0].compagnon = True
            champs.insert(champs.index(parent) + 1, nouveaux[0])
        else:
            champs.extend(nouveaux)
    champs = _ordonner(section, champs)
    n = 0
    while n < len(champs):
        c = champs[n]
        suivant = champs[n + 1] if n + 1 < len(champs) else None
        if (suivant and suivant.etiquette == "Raison sociale"
                and c.etiquette in ("Code expéditeur", "Code destinataire")):
            vider()
            resultat.append(Rangee("code", [c, suivant]))
            n += 2
            continue
        if suivant and suivant.compagnon and not c.pleine and not suivant.pleine:
            vider()
            resultat.append(Rangee("demi", [c, suivant]))
            n += 2
            continue
        if c.pleine:
            vider()
            resultat.append(Rangee("pleine", [c]))
        else:
            en_attente.append(c)
        n += 1
    vider()
    return resultat


# --- Tableau des quantités ---------------------------------------------------------------
COLONNE_RUBRIQUE = "Rubrique"


def _centre(span):
    return (span["bbox"][0] + span["bbox"][2]) / 2


def tableau(lignes, tous):
    """Lit le tableau des quantités d'une section, ou None s'il n'y en a pas.

    Renvoie {"colonnes": [étiquette], "entetes": {étiquette: index},
             "rangees": [{"rubrique": index, "cellules": {étiquette: index}}],
             "autres": [lignes hors tableau], "orphelins": [(étiquette, index)]}.
    Chaque valeur est rangée sous l'en-tête le plus proche horizontalement (comme
    coherence._valeurs_tableau) ; une deuxième valeur pour la même cellule devient un
    champ « orphelin » affiché sous le tableau, pour ne rien perdre.
    """
    entete, colonnes, rangees_t, autres, orphelins = None, [], [], [], []
    for ligne in lignes:
        indices = [i for g in ligne for i in ([g["libelle"]] if g["libelle"] is not None else [])
                   + g["valeurs"]]
        textes = [cle(tous[i]["texte"]) for i in indices]
        if entete is None and textes and textes[0] == "rubrique":
            entete = {etiquette_libelle(tous[i]["texte"]): i for i in indices}
            colonnes = [(etiquette_libelle(tous[i]["texte"]), _centre(tous[i])) for i in indices[1:]]
            continue
        if entete is None or len(indices) < 2 or ligne[0]["libelle"] is not None:
            autres.append(ligne)
            continue
        cellules = {}
        for i in indices[1:]:
            col = min(colonnes, key=lambda c: abs(c[1] - _centre(tous[i])))[0]
            if col in cellules:
                orphelins.append((f"{etiquette_libelle(tous[indices[0]]['texte'])} – {col}", i))
            else:
                cellules[col] = i
        rangees_t.append({"rubrique": indices[0], "cellules": cellules})
    if entete is None or not rangees_t:
        return None
    return {"colonnes": [c for c, _ in colonnes], "entetes": entete, "rangees": rangees_t,
            "autres": autres, "orphelins": orphelins}


def appliquer_editions(lignes_editees, cellules, tous, modifs):
    """Reporte les cellules modifiées du tableau (« edited_rows » de st.data_editor) dans
    `modifs` ({index: texte}), comme une saisie dans un champ : un texte revenu à l'original
    retire la modification. Renvoie le nombre de cellules ignorées car vides sur le document
    (aucun morceau de texte à remplacer).

    cellules : {(numéro de ligne, colonne): index du morceau de texte}.
    """
    ignorees = 0
    for ligne, changes in lignes_editees.items():
        for colonne, valeur in changes.items():
            i = cellules.get((int(ligne), colonne))
            if i is None:
                ignorees += 1
                continue
            texte = "" if valeur is None else str(valeur)
            if texte == tous[i]["texte"] or texte == tous[i]["texte"].strip():
                modifs.pop(i, None)
            else:
                modifs[i] = texte
    return ignorees
