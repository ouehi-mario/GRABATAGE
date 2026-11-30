"""
Lit le contenu des QR codes d'une image (jpg/png) ou d'un PDF.

Installation :
    pip install opencv-python pymupdf numpy

Utilisation :
    python lire_qrcode.py photo.jpg
    python lire_qrcode.py "RA N° 03.pdf"
    python lire_qrcode.py photo.jpg "RA N° 03.pdf"   (plusieurs fichiers)

Application web :
    streamlit run streamlit_app.py
"""
import sys

import cv2
import numpy as np

CHAMPS = [
    "N° connaissement", "?", "?", "?", "Code expéditeur", "Origine",
    "Code magasin", "Transporteur", "Immat. véhicule", "Immat. remorque",
    "Chauffeur", "Code destinataire", "Poids net (kg)",
]


def decoder(img):
    """Renvoie la liste (sans doublons) des textes de tous les QR codes lus."""
    det = cv2.QRCodeDetector()
    trouves = []

    def ajouter(textes):
        for t in textes or ():
            if t and t not in trouves:
                trouves.append(t)

    ok, textes, _, _ = det.detectAndDecodeMulti(img)
    if ok:
        ajouter(textes)
    if trouves:
        return trouves

    # Rien de lisible (aucun QR détecté, ou détecté mais non décodé) :
    # niveaux de gris + agrandissement + noir et blanc, en gardant tous les QR trouvés.
    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    for echelle in (1, 2, 3):
        g = gris if echelle == 1 else cv2.resize(
            gris, None, fx=echelle, fy=echelle, interpolation=cv2.INTER_CUBIC)
        _, nb = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        for essai in (g, nb):
            ok, textes, _, _ = det.detectAndDecodeMulti(essai)
            if ok:
                ajouter(textes)
            t, _, _ = det.detectAndDecode(essai)
            ajouter([t])
    return trouves


def images_depuis_octets(nom, donnees, dpi=200):
    """Génère des couples (emplacement, image BGR) à partir du contenu d'un fichier."""
    if nom.lower().endswith(".pdf"):
        import pymupdf
        with pymupdf.open(stream=donnees, filetype="pdf") as doc:
            for n, page in enumerate(doc, 1):
                pix = page.get_pixmap(dpi=dpi)
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)
                if pix.n == 4:
                    img = cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)
                elif pix.n == 3:
                    img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
                yield f"page {n}", img
    else:
        # imdecode au lieu de imread : fonctionne avec les chemins accentués sous Windows
        img = cv2.imdecode(np.frombuffer(donnees, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"Impossible de lire l'image {nom}")
        yield "image", img


def images_du_fichier(chemin):
    with open(chemin, "rb") as f:
        donnees = f.read()
    yield from images_depuis_octets(chemin, donnees)


def analyser(texte):
    """Découpe le texte du QR code.

    Renvoie (lignes, complet) : lignes = [(nom, valeur), ...].
    Si le nombre de parties correspond aux CHAMPS, les noms sont ceux des champs ;
    sinon les parties sont numérotées pour que rien ne soit perdu.
    """
    parties = [p.strip() for p in texte.split("/")]
    if len(parties) == len(CHAMPS):
        return [(nom, val) for nom, val in zip(CHAMPS, parties) if nom != "?"], True
    return [(f"Partie {i}", val) for i, val in enumerate(parties, 1)], False


def afficher(texte):
    print("  Texte brut :", texte)
    lignes, complet = analyser(texte)
    if not complet:
        print(f"    /!\\ {len(lignes)} parties trouvées au lieu de {len(CHAMPS)} "
              "(format inattendu ou valeur contenant un « / ») :")
    for nom, val in lignes:
        print(f"    {nom:<20}: {val}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    for fichier in sys.argv[1:]:
        print(f"\n=== {fichier}")
        try:
            for ou, img in images_du_fichier(fichier):
                resultats = decoder(img)
                if not resultats:
                    print(f"  ({ou}) aucun QR code lu")
                for r in resultats:
                    print(f"  ({ou})")
                    afficher(r)
        except (OSError, ValueError) as e:
            print(f"  Erreur : {e}")
