"""Connaissement de test, construit morceau par morceau (sans PDF client).

La mise en page reprend celle des connaissements réels : en-tête, sections Expéditeur,
Transporteur, Destinataire, tableau des quantités, transport, dates. Chaque morceau a
le format de editer_pdf.extraire() : page, texte, cadre (bbox) et origine (ligne de base).
"""
import copy

TAILLE = 8           # taille de police (pt)
LARGEUR_CAR = 4      # largeur moyenne d'un caractère à cette taille (pt)

# (y de la ligne de base, x de début, texte)
MISE_EN_PAGE = [
    # en-tête
    (40, 31, "12:36:49:00"), (40, 525, "28/11/2026"),
    (60, 128, "CONNAISSEMENT ENTREE USINE"),
    (80, 93, "TRACE"), (80, 222, "Port :"), (80, 260, "ABIDJAN"),
    (100, 31, "Campagne :"), (100, 90, "Campagne 2026-2027"),
    (100, 298, "N° Connaissement :"), (100, 380, "SC120104-2026-2-80"),
    (115, 31, "Produit :"), (115, 90, "CACAO"), (115, 229, "Récolte :"), (115, 270, "2026 - 2027"),
    # expéditeur
    (150, 31, "EXPEDITEUR :"), (150, 110, "SC120104"), (150, 206, "ENTREPRISE COOPERATIVE DE MEAGUI"),
    (165, 31, "Représentant :"), (165, 110, "DOUMBIA ASSATA"), (165, 331, "Département :"),
    (165, 400, "MEAGUI"),
    (180, 31, "Contact(s) :"), (180, 110, "07 07 05 32 02"), (180, 331, "Sous-Préfecture :"),
    (180, 400, "MEAGUI"),
    (195, 31, "Adresse :"), (195, 110, "26 BP 988 Abidjan"), (195, 331, "Magasin :"),
    (195, 400, "MAGASIN 13 DE MEAGUI"),
    # transporteur
    (230, 31, "TRANSPORTEUR"),
    (245, 31, "Nom Transporteur :"), (245, 120, "SOMKETA"),
    (260, 31, "Immat. Véhicule :"), (260, 120, "AA 621 HN 01"),
    (275, 31, "Immat. Remorque :"), (275, 120, "AA 735 EX 01"),
    (290, 31, "Nom Chauffeur :"), (290, 120, "OUEDRAOGO DAOUDA"),
    # destinataire
    (320, 31, "DESTINATAIRE :"), (320, 110, "350"), (320, 204, "OCEAN SA"),
    (335, 31, "Representant :"), (335, 110, "Mr PLANTY AUGUSTIN"), (335, 317, "Destination :"),
    (335, 390, "Abidjan"),
    (350, 31, "Contact Tel. :"), (350, 110, "20213720"), (350, 318, "Lieu d'arrivée :"),
    (350, 390, "Abidjan"),
    (365, 31, "Adresse :"), (365, 110, "01 BP 4574 ABIDJAN 01"), (365, 318, "Magasin :"),
    (365, 390, "UA31"),
    # quantités : chaque valeur est sous l'en-tête de sa colonne
    (400, 72, "RUBRIQUE"), (400, 146, "QUANTITE CHARGEE"), (400, 260, "QUANTITE RECEPTIONNEE"),
    (400, 424, "Certification"),
    (415, 72, "Nombre de sacs"), (415, 230, "778"), (415, 369, "0"),
    (430, 72, "Poids brut (Kg)"), (430, 205, "45 735,50"), (430, 356, "0,00"),
    (430, 420, "RAINFOREST"),
    (445, 72, "Poids net (Kg)"), (445, 204, "44 957,50"), (445, 356, "0,00"),
    # transport
    (480, 72, "Lieu de depart :"), (480, 140, "MEAGUI"), (480, 320, "Distance:"), (480, 360, "85"),
    (480, 446, "Coût TKM:"), (480, 504, "7,14"),
    # dates et signatures
    (520, 34, "Date Edition :"), (520, 100, "28/11/2026"), (520, 242, "Date reception :"),
]

# Contenu du QR code correspondant (13 parties séparées par « / », voir lire_qrcode.CHAMPS).
# Le champ « Immat. remorque » est complété par des espaces, comme sur les vrais QR codes.
QR = ("SC120104-2026-2-80/A/B/C/SC120104/MEAGUI/MAG13/SOMKETA/AA 621 HN 01/"
      "AA 735 EX 01   /OUEDRAOGO DAOUDA/350/44957.50")


def morceau(y, x, texte, page=1, ocr=False):
    """Morceau de texte au format editer_pdf.extraire()."""
    s = {
        "page": page, "texte": texte, "police": "Helvetica", "police_pdf": "Helvetica",
        "taille": TAILLE, "couleur": "#000000", "flags": 0,
        "bbox": (x, y - TAILLE, x + LARGEUR_CAR * len(texte), y + 2),
        "origine": (x, y), "direction": (1.0, 0.0), "largeur_page": 595,
    }
    if ocr:
        s["ocr"] = True
    return s


def spans(remplacements=None, ocr=()):
    """Morceaux du connaissement de test.

    remplacements : {texte d'origine: nouveau texte} (simule un texte imprimé différent) ;
    ocr : textes à marquer comme lus par OCR sur une image collée.
    """
    remplacements = remplacements or {}
    return [morceau(y, x, remplacements.get(t, t), ocr=t in ocr) for y, x, t in MISE_EN_PAGE]


def index_de(liste, texte):
    """Index du premier morceau dont le texte est `texte`."""
    return next(i for i, s in enumerate(liste) if s["texte"] == texte)


def copie(liste):
    return copy.deepcopy(liste)
