"""Vérifie que le contenu du QR code d'un connaissement correspond au texte imprimé.

Le connaissement est découpé section par section (en-tête, expéditeur, transporteur,
destinataire, quantités, transport). Chaque champ du QR code est cherché uniquement
dans sa section : « Représentant », « Adresse » ou « Magasin » existent à la fois
chez l'expéditeur et chez le destinataire, il ne faut pas les confondre.
"""
import re
import unicodedata

from editer_pdf import nettoyer_libelle, structurer
from lire_qrcode import analyser

# Sections du connaissement, dans l'ordre de la page : nom -> titre affiché
TITRES_SECTIONS = {
    "entete": "En-tête",
    "expediteur": "Expéditeur",
    "transporteur": "Transporteur",
    "destinataire": "Destinataire",
    "quantites": "Quantités",
    "transport": "Transport",
    "signatures": "Dates et signatures",
}

# Champ du QR code -> (section, libellés possibles dans cette section, type de comparaison)
CORRESPONDANCES = {
    "N° connaissement": ("entete", ["n connaissement"], "texte"),
    "Code expéditeur": ("expediteur", ["expediteur"], "texte"),
    "Origine": ("transport", ["lieu de depart"], "texte"),
    "Code magasin": (None, [], "texte"),  # non imprimé sur la fiche
    "Transporteur": ("transporteur", ["nom transporteur"], "texte"),
    "Immat. véhicule": ("transporteur", ["immat vehicule"], "texte"),
    "Immat. remorque": ("transporteur", ["immat remorque"], "texte"),
    "Chauffeur": ("transporteur", ["nom chauffeur"], "texte"),
    "Code destinataire": ("destinataire", ["destinataire"], "texte"),
    "Poids net (kg)": ("quantites", ["poids net kg"], "nombre"),
}

# Écart vertical maximal (pt) entre un libellé et sa valeur imprimée un peu plus bas
ECART_VALEUR_DECALEE = 15

# Colonne du tableau des quantités qui correspond au QR code (quantité au départ)
COLONNE_QR = "quantite chargee"

CONFORME, DIFFERENT, INTROUVABLE, NON_IMPRIME = "✅ Conforme", "❌ Différent", "⚠️ Introuvable", "— Non imprimé"


def _cle(texte):
    """'N° Connaissement' -> 'n connaissement' (sans accents ni ponctuation)."""
    t = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _texte(v):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", v)).strip().upper()


def _nombre(v):
    try:
        return float(re.sub(r"\s", "", v).replace(",", "."))
    except ValueError:
        return None


def _egal(qr, imprime, type_):
    if type_ == "nombre":
        a, b = _nombre(qr), _nombre(imprime)
        if a is not None and b is not None:
            return abs(a - b) < 0.005
    # sans les espaces : l'OCR des images collées les perd souvent (« SEKOUBAMBA »)
    return re.sub(r"\s", "", _texte(qr)) == re.sub(r"\s", "", _texte(imprime))


def egal(nom_champ, qr, imprime):
    """Compare une valeur du QR et une valeur imprimée selon le type du champ."""
    return _egal(qr, imprime, CORRESPONDANCES.get(nom_champ, (None, [], "texte"))[2])


# Libellés qui n'existent que dans une section : ils permettent de reconnaître la section
# même quand son titre manque (titre collé en image dans le PDF, par exemple).
MARQUEURS = {
    "expediteur": {"expediteur", "departement", "contact s", "sous prefecture"},
    "transporteur": {"transporteur", "nom transporteur", "immat vehicule", "immat remorque",
                     "nom chauffeur"},
    "destinataire": {"destinataire", "contact tel", "destination", "lieu d arrivee"},
    "quantites": {"rubrique"},
    "transport": {"lieu de depart", "distance", "cout tkm"},
    "signatures": {"date edition", "date reception"},
}
_ORDRE = list(TITRES_SECTIONS)


def _section_de_ligne(spans, ligne):
    """Section reconnue d'après le titre ou les libellés de la ligne, ou None.

    Si plusieurs sont reconnues, la plus avancée dans le document est retenue."""
    trouvees = set()
    for g in ligne:
        i = g["libelle"] if g["libelle"] is not None else g["valeurs"][0]
        cle = _cle(spans[i]["texte"])
        for nom, mots in MARQUEURS.items():
            if cle in mots:
                trouvees.add(nom)
    return max(trouvees, key=_ORDRE.index) if trouvees else None


def decouper_sections(spans):
    """{numéro de page: [(nom de section, [lignes])]} en suivant le document.

    Les lignes sont celles de editer_pdf.structurer(), de haut en bas. Une ligne qui
    contient le titre d'une section (« EXPEDITEUR », « TRANSPORTEUR », « RUBRIQUE »...) ou
    un libellé propre à une section (« Contact Tel. », « Destination »...) fait passer à
    cette section ; les suivantes lui appartiennent jusqu'à la section suivante.
    Le document se lit dans l'ordre : on ne revient jamais à une section précédente.
    """
    resultat = {}
    for page in structurer(spans):
        sections = [("entete", [])]
        for bloc in page["sections"]:
            for ligne in bloc:
                nom = _section_de_ligne(spans, ligne)
                if nom and _ORDRE.index(nom) > _ORDRE.index(sections[-1][0]):
                    sections.append((nom, []))
                sections[-1][1].append(ligne)
        resultat[page["page"]] = [s for s in sections if s[1]]
    return resultat


def _centre(span):
    x0, _, x1, _ = span["bbox"]
    return (x0 + x1) / 2


def _valeurs_tableau(spans, lignes, valeurs):
    """Lignes de tableau « Poids net (Kg) | 49 876,11 | 0,00 » : chaque valeur est rangée
    sous la colonne dont l'en-tête est le plus proche horizontalement."""
    colonnes = []  # [(clé de colonne, centre x)]
    for ligne in lignes:
        indices = [i for g in ligne for i in ([g["libelle"]] if g["libelle"] is not None else []) + g["valeurs"]]
        textes = [_cle(spans[i]["texte"]) for i in indices]
        if not colonnes and textes and textes[0] == "rubrique":
            colonnes = [(t, _centre(spans[i])) for t, i in zip(textes[1:], indices[1:])]
            continue
        if not colonnes or len(indices) < 2 or ligne[0]["libelle"] is not None:
            continue
        rubrique = textes[0]
        for i in indices[1:]:
            col = min(colonnes, key=lambda c: abs(c[1] - _centre(spans[i])))[0]
            valeurs.setdefault(f"{rubrique} | {col}", i)
            if col == COLONNE_QR:
                valeurs.setdefault(rubrique, i)


def valeurs_par_section(spans, index=False):
    """{section: {libellé normalisé: première valeur imprimée}}.

    Avec index=True, la valeur est l'index du morceau de texte dans `spans`
    (pour savoir, par exemple, s'il a été lu sur une image).
    Passer les morceaux de texte d'une seule page pour contrôler un QR code de cette page.
    """
    resultat = {}
    for _num, sections in sorted(decouper_sections(spans).items()):
        for nom, lignes in sections:
            valeurs = resultat.setdefault(nom, {})
            if nom == "quantites":
                _valeurs_tableau(spans, lignes, valeurs)
            # libellés restés sans valeur sur la ligne précédente : leur valeur est parfois
            # imprimée un peu plus bas (lue comme une autre ligne)
            # -> [(clé, fin x du libellé, hauteur y du libellé)]
            en_attente = []
            for ligne in lignes:
                rattaches = set()
                for k, g in enumerate(ligne):
                    if g["libelle"] is None and g["valeurs"] and en_attente:
                        y = spans[g["valeurs"][0]]["origine"][1]
                        avant = [a for a in en_attente
                                 if a[1] <= g["x0"] + 2 and abs(y - a[2]) <= ECART_VALEUR_DECALEE]
                        if avant:
                            a = max(avant, key=lambda a: a[1])
                            en_attente.remove(a)
                            valeurs.setdefault(a[0], g["valeurs"][0])
                            rattaches.add(k)
                nouveaux = []
                for k, g in enumerate(ligne):
                    if g["libelle"] is not None:
                        cle = _cle(nettoyer_libelle(spans[g["libelle"]]["texte"]))
                        if g["valeurs"]:
                            valeurs.setdefault(cle, g["valeurs"][0])
                        else:
                            nouveaux.append((cle, spans[g["libelle"]]["bbox"][2],
                                             spans[g["libelle"]]["origine"][1]))
                    elif (nom != "quantites" and k == 0 and not rattaches and g["valeurs"]
                          and len(ligne) > 1 and ligne[1]["valeurs"]):
                        valeurs.setdefault(_cle(spans[g["valeurs"][0]]["texte"]),
                                           ligne[1]["valeurs"][0])
                en_attente = nouveaux
    if index:
        return resultat
    return {nom: {k: spans[i]["texte"] for k, i in v.items()} for nom, v in resultat.items()}


def valeur_imprimee(par_section, nom_champ):
    """Valeur imprimée correspondant à un champ du QR, cherchée dans sa section uniquement."""
    section, alias, _type = CORRESPONDANCES.get(nom_champ, (None, [], "texte"))
    valeurs = par_section.get(section, {})
    return next((valeurs[a] for a in alias if a in valeurs), None)


def _vide_non_rempli(span):
    """Emplacement d'un champ vide du document (champs_vides) où rien n'a été saisi : il ne
    donne aucune valeur imprimée (le QR garde la sienne, il n'est pas « différent »)."""
    return bool(span.get("vide")) and not span["texte"].strip()


def comparer(texte_qr, spans):
    """Liste de lignes {Champ, Section, QR code, Texte imprimé, Lu sur, Statut}, ou None si
    le QR n'a pas le format attendu.

    `spans` peut contenir des morceaux lus par OCR sur les images collées (ocr_images) :
    ils sont signalés « image (OCR) » dans la colonne « Lu sur »."""
    lignes, complet = analyser(texte_qr)
    if not complet:
        return None
    par_index = valeurs_par_section(spans, index=True)
    par_section = {nom: {k: spans[i]["texte"] for k, i in v.items() if not _vide_non_rempli(spans[i])}
                   for nom, v in par_index.items()}
    resultat = []
    for nom, val_qr in lignes:
        section, alias, type_ = CORRESPONDANCES.get(nom, (None, [], "texte"))
        val_pdf = valeur_imprimee(par_section, nom)
        if not alias:
            statut = NON_IMPRIME
        elif val_pdf is None:
            statut = INTROUVABLE
        else:
            statut = CONFORME if _egal(val_qr, val_pdf, type_) else DIFFERENT
        i = next((par_index.get(section, {}).get(a) for a in alias
                  if a in par_index.get(section, {})), None)
        lu_sur = "" if i is None else ("image (OCR)" if spans[i].get("ocr") else "texte")
        resultat.append({"Champ": nom, "Section": TITRES_SECTIONS.get(section, "—"),
                         "QR code": val_qr, "Texte imprimé": (val_pdf or "").strip(),
                         "Lu sur": lu_sur, "Statut": statut})
    return resultat


def nb_differences(resultat):
    return sum(r["Statut"] == DIFFERENT for r in resultat)


def format_qr(nom_champ, valeur):
    """Met une valeur imprimée au format du QR (ex. poids '46 591,58' -> '46591.58')."""
    valeur = valeur.strip()
    if CORRESPONDANCES.get(nom_champ, (None, [], "texte"))[2] == "nombre":
        v = re.sub(r"\s", "", valeur).replace(",", ".")
        return v if re.fullmatch(r"-?\d+(\.\d+)?", v) else valeur
    return valeur


def qr_corrige(texte_qr, spans):
    """Contenu du QR code mis à jour avec le texte imprimé, section par section.

    Chaque champ du QR dont la valeur imprimée diffère est remplacé par celle-ci (au
    format du QR) ; les champs non imprimés ou introuvables gardent leur valeur.
    Renvoie (nouveau contenu, [(champ, ancienne valeur, nouvelle valeur)]), ou
    (None, []) si le QR n'a pas le format d'un connaissement.
    """
    from editer_pdf import CHAMPS_QR, decouper_qr, reconstruire_qr
    if not analyser(texte_qr)[1]:
        return None, []
    champs = decouper_qr(texte_qr)
    par_section = {nom: {k: spans[i]["texte"] for k, i in v.items() if not _vide_non_rempli(spans[i])}
                   for nom, v in valeurs_par_section(spans, index=True).items()}
    nouvelles, changes = {}, []
    for pos, nom in CHAMPS_QR.items():
        imprime = valeur_imprimee(par_section, nom)
        ancien = champs[pos].strip()
        if imprime is None or egal(nom, ancien, imprime):
            continue
        nouvelles[pos] = format_qr(nom, imprime)
        changes.append((nom, ancien, nouvelles[pos]))
    return reconstruire_qr(champs, nouvelles), changes
