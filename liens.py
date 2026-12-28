"""Liens entre connaissements originaux et modifiés, par le N° de connaissement.

Fonctions pures : elles reçoivent les morceaux de texte (editer_pdf.extraire) et les textes
de QR code déjà lus, pour être testées sans Streamlit.
"""
from dataclasses import dataclass, field

from coherence import CORRESPONDANCES, egal, valeur_imprimee, valeurs_par_section
from lire_qrcode import analyser

NUMERO = "N° connaissement"
# champs comparés entre l'original et le modifié (ceux du QR code imprimés sur la fiche)
CHAMPS = [c for c, (section, _a, _t) in CORRESPONDANCES.items() if section]


def valeurs(spans: list[dict]) -> dict[str, str]:
    """{champ: valeur imprimée} de la première page qui porte un N° de connaissement."""
    pages = sorted({s["page"] for s in spans})
    for page in pages:
        par_section = valeurs_par_section([s for s in spans if s["page"] == page])
        resultat = {c: v.strip() for c in CHAMPS
                    if (v := valeur_imprimee(par_section, c)) is not None}
        if resultat.get(NUMERO) or page == pages[-1]:
            return resultat
    return {}


def numero_qr(textes_qr: list[str]) -> str | None:
    """N° de connaissement du premier QR code au format connaissement."""
    for t in textes_qr:
        lignes, complet = analyser(t)
        if complet:
            return dict(lignes).get(NUMERO) or None
    return None


def differences(original: dict[str, str], modifie: dict[str, str]) -> list[tuple[str, str, str]]:
    """[(champ, valeur d'origine, valeur modifiée)] des champs qui ont changé."""
    return [(c, original.get(c, ""), modifie.get(c, "")) for c in CHAMPS
            if (c in original or c in modifie)
            and not egal(c, original.get(c, ""), modifie.get(c, ""))]


@dataclass
class Fiche:
    """Un connaissement en cache : son original et, s'il a été validé, sa version modifiée."""
    cle: str
    nom: str
    original: dict[str, str]
    modifie: dict[str, str] | None = None
    qr_original: str | None = None   # N° lu dans le QR code
    qr_modifie: str | None = None
    derive_de: list[str] = field(default_factory=list)   # clés des documents d'où il vient
    reutilise_par: list[str] = field(default_factory=list)

    @property
    def numero_original(self) -> str | None:
        return self.original.get(NUMERO) or self.qr_original

    @property
    def numero_modifie(self) -> str | None:
        if self.modifie is None:
            return None
        return self.modifie.get(NUMERO) or self.qr_modifie

    @property
    def numero_change(self) -> bool:
        return (self.numero_modifie is not None and self.numero_original is not None
                and not egal(NUMERO, self.numero_original, self.numero_modifie))

    @property
    def changements(self) -> list[tuple[str, str, str]]:
        return [] if self.modifie is None else differences(self.original, self.modifie)

    @property
    def qr_a_jour(self) -> bool | None:
        """Le QR du PDF modifié porte-t-il le N° imprimé ? None si rien à comparer."""
        if self.modifie is None or not self.qr_modifie or not self.numero_modifie:
            return None
        return egal(NUMERO, self.qr_modifie, self.numero_modifie)


def relier(fiches: list[Fiche]) -> list[tuple[str, str, str]]:
    """Liens entre documents : le N° d'une version modifiée est le N° d'origine d'un autre
    document (PDF modifié puis ajouté de nouveau, par exemple). Remplit derive_de et
    reutilise_par ; renvoie [(clé source, clé cible, N°)]."""
    par_numero: dict[str, list[Fiche]] = {}
    for f in fiches:
        f.derive_de, f.reutilise_par = [], []
        if f.numero_original:
            par_numero.setdefault(f.numero_original.replace(" ", "").upper(), []).append(f)
    liens = []
    for source in fiches:
        n = source.numero_modifie
        if not n:
            continue
        for cible in par_numero.get(n.replace(" ", "").upper(), []):
            if cible.cle != source.cle:
                liens.append((source.cle, cible.cle, n))
                source.reutilise_par.append(cible.cle)
                cible.derive_de.append(source.cle)
    return liens


def _dot(texte: str) -> str:
    return str(texte).replace("\\", "\\\\").replace('"', '\\"')


def graphe(fiches: list[Fiche], liens: list[tuple[str, str, str]]) -> str:
    """Schéma Graphviz (DOT) : original -> modifié pour chaque document, et en pointillés
    les liens par N° entre un modifié et l'original d'un autre document."""
    lignes = ["digraph {", "rankdir=LR;", 'bgcolor="transparent";', "nodesep=0.15;", "ranksep=0.9;",
              'node [shape=box, style="rounded,filled", fontname="sans-serif", fontsize=10];',
              'edge [fontname="sans-serif", fontsize=9, fontcolor="#6b7280"];']
    for f in fiches:
        lignes.append(f'"o_{f.cle}" [label="{_dot(f.numero_original or "N° illisible")}\\n'
                      f'{_dot(f.nom)}", fillcolor="#e5e7eb", color="#6b7280"];')
        if f.modifie is not None:
            couleur = "#fed7aa" if f.numero_change else "#bbf7d0"
            lignes.append(f'"m_{f.cle}" [label="{_dot(f.numero_modifie or "N° illisible")}\\n'
                          f'modifié", fillcolor="{couleur}", color="#9a3412"];')
            n = len(f.changements)
            etiquette = f"{n} champ(s) changé(s)" if n else "aucun champ changé"
            lignes.append(f'"o_{f.cle}" -> "m_{f.cle}" [label="{etiquette}", color="#d97706"];')
    for source, cible, numero in liens:
        lignes.append(f'"m_{source}" -> "o_{cible}" [style=dashed, color="#2563eb", '
                      f'label="même N°", fontcolor="#2563eb"];')
    lignes.append("}")
    return "\n".join(lignes)
