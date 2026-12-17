"""Champs calculés du connaissement.

Coût de transport théorique = Poids net chargé (kg) × Coût TKM, arrondi au franc
(comme sur les documents : 36 939,84 × 7,14 = 263 750).

Fonctions pures : `tous` est la liste des morceaux de texte (PDF puis OCR) et `modifs`
le dict {index: nouveau texte} de la page « Modifier un PDF ».
"""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
import re

from coherence import valeurs_par_section

LIBELLE_COUT = "cout de transport theorique"
LIBELLE_TKM = "cout tkm"
LIBELLE_POIDS = "poids net kg | quantite chargee"
FORMULE = "Poids net chargé × Coût TKM"


@dataclass(frozen=True)
class CoutTransport:
    """Index (dans `tous`) du coût calculé et des deux valeurs dont il dépend."""
    cout: int
    poids: int
    tkm: int


def champs_cout_transport(tous: list[dict]) -> list[CoutTransport]:
    """Un CoutTransport par page où le coût, le poids net chargé et le coût TKM sont imprimés."""
    resultat = []
    for page in sorted({s["page"] for s in tous}):
        indices = [i for i, s in enumerate(tous) if s["page"] == page]
        v = valeurs_par_section([tous[i] for i in indices], index=True)
        transport, quantites = v.get("transport", {}), v.get("quantites", {})
        if LIBELLE_COUT in transport and LIBELLE_TKM in transport and LIBELLE_POIDS in quantites:
            resultat.append(CoutTransport(indices[transport[LIBELLE_COUT]],
                                          indices[quantites[LIBELLE_POIDS]],
                                          indices[transport[LIBELLE_TKM]]))
    return resultat


def _decimal(texte: str) -> Decimal | None:
    """« 44 957,50 » -> Decimal("44957.50") ; None si ce n'est pas un nombre."""
    t = re.sub(r"\s", "", texte or "").replace(",", ".")
    if not re.fullmatch(r"-?\d+(\.\d+)?", t):
        return None
    try:
        return Decimal(t)
    except InvalidOperation:
        return None


def cout_transport(poids: str, tkm: str) -> str | None:
    """Coût au format du document (« 263 750 ») ; None si une valeur n'est pas un nombre."""
    p, k = _decimal(poids), _decimal(tkm)
    if p is None or k is None:
        return None
    montant = int((p * k).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return f"{montant:,}".replace(",", " ")


def recalculer(tous: list[dict], modifs: dict[int, str], champs: list[CoutTransport]) -> list[int]:
    """Met à jour dans `modifs` le coût de transport de chaque page avec les valeurs
    actuelles (modifiées ou imprimées). Si le résultat est le texte imprimé, il n'y a pas de
    modification. Renvoie les index des coûts dont la valeur a changé."""
    changes = []
    for c in champs:
        texte = lambda i: modifs.get(i, tous[i]["texte"])
        nouveau = cout_transport(texte(c.poids), texte(c.tkm))
        if nouveau is None:  # valeur illisible (vide...) : le coût n'est pas touché
            continue
        avant = texte(c.cout)
        if nouveau == tous[c.cout]["texte"].strip():
            modifs.pop(c.cout, None)
        else:
            modifs[c.cout] = nouveau
        if texte(c.cout) != avant:
            changes.append(c.cout)
    return changes
