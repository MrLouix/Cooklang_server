from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel

from .. import cooklang, rangement
from ..contexte import Contexte
from ..parametres import normaliser
from ..propositions import Refus
from ..synchro import CONFLIT
from .commun import chemin_sur, contexte, refuser

routeur = APIRouter(prefix="/api/recettes", tags=["recettes"])


class Restauration(BaseModel):
    sha: str


class Edition(BaseModel):
    contenu: str
    empreinte: str | None = None  # du fichier ouvert dans l'éditeur ; vide = nouvelle recette


class Renommage(BaseModel):
    nom: str
    empreinte: str  # de la version affichée : on ne range pas un fichier modifié entre-temps


def _existant(ctx: Contexte, chemin: str) -> str:
    chemin_sur(ctx.recettes, chemin)
    if not chemin.endswith(".cook") or ctx.recettes.lire(chemin) is None:
        raise HTTPException(404, "Recette introuvable.")
    return chemin


@routeur.get("")
def arborescence(q: str = "", ctx: Contexte = Depends(contexte)) -> dict:
    """F-10 : navigation par catégorie et recherche plein texte."""
    mots = [normaliser(m) for m in q.split() if m]
    categories: dict[str, list[dict]] = {}
    for chemin in rangement.recettes(ctx):
        categorie, _, nom = chemin.rpartition("/")
        entree = {"chemin": chemin, "nom": nom.removesuffix(".cook"), "conflit": CONFLIT in nom}
        if mots:
            contenu = ctx.recettes.lire(chemin) or ""
            cible = normaliser(chemin + "\n" + contenu)
            if not all(m in cible for m in mots):
                continue
            for ligne in contenu.splitlines():
                if mots[0] in normaliser(ligne):
                    entree["extrait"] = ligne.strip()[:160]
                    break
        categories.setdefault(categorie or "Sans catégorie", []).append(entree)
    return {
        "categories": [{"nom": nom, "recettes": recettes} for nom, recettes in sorted(categories.items())]
    }


@routeur.get("/{chemin:path}/historique")
def historique(chemin: str, ctx: Contexte = Depends(contexte)) -> list[dict]:
    return ctx.recettes.historique(_existant(ctx, chemin))


@routeur.get("/{chemin:path}/version/{sha}")
def version(chemin: str, sha: str, ctx: Contexte = Depends(contexte)) -> dict:
    contenu = ctx.recettes.version(chemin_sur(ctx.recettes, chemin), sha)
    if contenu is None:
        raise HTTPException(404, "Version introuvable.")
    return {"chemin": chemin, "sha": sha, "contenu": contenu}


@routeur.get("/{chemin:path}/discussions")
def discussions(chemin: str, ctx: Contexte = Depends(contexte)) -> list[dict]:
    """D-6 : discussions qui ont créé ou modifié la recette."""
    return ctx.base.lignes(
        "SELECT DISTINCT d.id, d.titre, d.modifie_le, p.type, p.commit_sha, p.traite_le FROM propositions p "
        "JOIN discussions d ON d.id = p.discussion_id WHERE p.chemin = ? AND p.cible = 'recette' AND p.etat = 'validee' ORDER BY p.traite_le DESC",
        (chemin,),
    )


@routeur.post("/{chemin:path}/restaurer")
def restaurer(
    chemin: str, corps: Restauration, taches: BackgroundTasks, ctx: Contexte = Depends(contexte)
) -> dict:
    """F-8 : restaure une version par un nouveau commit, sans réécrire l'historique."""
    chemin_sur(ctx.recettes, chemin)
    with ctx.synchro.verrou:
        ctx.synchro.importer_externes()
        try:
            sha = ctx.recettes.restaurer(chemin, corps.sha)
        except Exception as erreur:  # noqa: BLE001
            raise HTTPException(400, str(erreur)) from erreur
    taches.add_task(ctx.synchro.apres_commit)
    return {"chemin": chemin, "commit": sha, "contenu": ctx.recettes.lire(chemin)}


@routeur.post("/{chemin:path}/renommer")
def renommer(chemin: str, corps: Renommage, taches: BackgroundTasks, ctx: Contexte = Depends(contexte)):
    """F-18 : nouveau nom dans la même catégorie."""
    try:
        resultat = rangement.renommer(ctx, _existant(ctx, chemin), corps.nom, corps.empreinte)
    except Refus as refus:
        return refuser(refus)
    taches.add_task(ctx.synchro.apres_commit)
    return resultat


@routeur.delete("/{chemin:path}")
def supprimer(chemin: str, empreinte: str, taches: BackgroundTasks, ctx: Contexte = Depends(contexte)):
    """F-18 : suppression du fichier et de son image ; l'historique Git garde toutes les versions."""
    try:
        resultat = rangement.supprimer(ctx, _existant(ctx, chemin), empreinte)
    except Refus as refus:
        return refuser(refus)
    taches.add_task(ctx.synchro.apres_commit)
    return resultat


@routeur.get("/{chemin:path}/rendu")
def rendu(chemin: str, echelle: float = Query(1, gt=0, le=100), ctx: Contexte = Depends(contexte)) -> dict:
    """F-16 : recette mise en page par CookCLI, quantités à l'échelle demandée."""
    contenu = ctx.recettes.lire(_existant(ctx, chemin)) or ""
    try:
        recette, _ = cooklang.lire(contenu, ctx.config.cook_bin, echelle)
    except cooklang.ErreurCook as erreur:
        return {"rendu": None, "erreurs": erreur.messages}
    return {"rendu": cooklang.rendre(recette, contenu), "erreurs": []}


@routeur.put("/{chemin:path}")
def enregistrer(
    chemin: str, corps: Edition, taches: BackgroundTasks, confirmer_exclusions: bool = False,
    forcer: bool = False, ctx: Contexte = Depends(contexte),
):  # fmt: skip
    """F-16 : création ou modification directe, avec les contrôles d'une proposition."""
    chemin_sur(ctx.recettes, chemin)
    if not chemin.endswith(".cook"):
        raise HTTPException(400, "Une recette est un fichier `.cook`.")
    try:
        resultat = ctx.propositions.enregistrer_edition(
            chemin, corps.contenu, corps.empreinte, confirmer_exclusions, forcer
        )
    except Refus as refus:
        return refuser(refus)
    taches.add_task(ctx.synchro.apres_commit)
    return resultat


@routeur.get("/{chemin:path}")
def lire(chemin: str, ctx: Contexte = Depends(contexte)) -> dict:
    chemin = _existant(ctx, chemin)
    return {
        "chemin": chemin,
        "contenu": ctx.recettes.lire(chemin),
        "empreinte": ctx.recettes.empreinte(chemin),
        "historique": ctx.recettes.historique(chemin),
        "discussions": discussions(chemin, ctx),
        "citee_par": rangement.citee_par(ctx, chemin),
    }
