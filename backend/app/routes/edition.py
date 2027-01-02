"""Éditeur de recettes (F-16, F-17) : rien ici n'écrit de fichier, l'enregistrement est dans `recettes.py`."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import cooklang, retouche
from ..contexte import Contexte
from ..propositions import Refus
from .commun import contexte, refuser
from .discussions import _modele

routeur = APIRouter(prefix="/api/edition", tags=["edition"])
TAILLE_MAX = 200_000


class Brouillon(BaseModel):
    contenu: str = Field(max_length=TAILLE_MAX)


class Retouche(Brouillon):
    instruction: str = Field(min_length=1, max_length=4000)


@routeur.post("/verifier")
def verifier(corps: Brouillon, ctx: Contexte = Depends(contexte)) -> dict:
    """Contrôle en direct pendant la frappe, avec l'aperçu de la recette quand elle est lisible."""
    analyse = cooklang.analyser(corps.contenu, ctx.config.cook_bin, strict=False)
    return {
        "valide": analyse.valide,
        "erreurs": analyse.erreurs,
        "avertissements": analyse.avertissements,
        "rendu": cooklang.rendre(analyse.recette, corps.contenu) if analyse.recette else None,
    }


@routeur.post("/ranger")
def ranger(corps: Brouillon, ctx: Contexte = Depends(contexte)) -> dict:
    return {"contenu": cooklang.ranger(corps.contenu, ctx.config.cook_bin)}


@routeur.post("/retoucher")
async def retoucher(corps: Retouche, ctx: Contexte = Depends(contexte)):
    try:
        return await retouche.retoucher(ctx, corps.contenu, corps.instruction, _modele(ctx, None))
    except Refus as refus:
        return refuser(refus)
