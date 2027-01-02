"""Renommer et supprimer une recette (F-18) : image, liens des autres recettes et discussions suivent."""

from __future__ import annotations

import json
import re
from pathlib import PurePosixPath

from .propositions import INTERDITS, Refus

IMAGES = (".jpg", ".jpeg", ".png", ".webp")
_TITRE_SIMPLE = re.compile(r"[^\W\d_][\w '’(),-]*")


def recettes(ctx) -> list[str]:
    racine = ctx.recettes.racine
    return sorted(
        str(f.relative_to(racine))
        for f in racine.rglob("*.cook")
        if not any(p.startswith(".") for p in f.relative_to(racine).parts)
    )


def _lien(chemin: str) -> re.Pattern:
    """Référence Cooklang à une recette : `@./Dossier/Nom{…}`, avec ou sans extension."""
    return re.compile(r"(@[&?+\-]*\./)" + re.escape(chemin.removesuffix(".cook")) + r"(\.cook)?(?=\{)")


def citee_par(ctx, chemin: str) -> list[str]:
    lien = _lien(chemin)
    return [c for c in recettes(ctx) if c != chemin and lien.search(ctx.recettes.lire(c) or "")]


def _images(ctx, chemin: str) -> list[str]:
    base = PurePosixPath(chemin)
    candidats = [str(base.with_name(base.stem + ext)) for ext in IMAGES]
    return [c for c in candidats if (ctx.recettes.racine / c).is_file()]


def _retitrer(contenu: str, ancien: str, nouveau: str) -> str:
    """Le titre suit le nom du fichier s'ils étaient identiques ; un titre choisi à part reste intact."""
    entete, separateur, corps = contenu.partition("\n---")
    if not contenu.startswith("---") or not separateur:
        return contenu
    titre = nouveau if _TITRE_SIMPLE.fullmatch(nouveau) else json.dumps(nouveau, ensure_ascii=False)
    motif = re.compile(rf"(?m)^title:[ \t]*([\"']?){re.escape(ancien)}\1[ \t]*$")
    return motif.sub(lambda _: f"title: {titre}", entete, count=1) + separateur + corps


def _preparer(ctx, chemin: str, empreinte: str) -> None:
    """Commite d'abord les changements externes, puis refuse si la recette n'est plus celle affichée."""
    ctx.synchro.importer_externes()
    ctx.propositions.verifier_base(ctx.recettes, chemin, empreinte, forcer=False)


def renommer(ctx, chemin: str, nom: str, empreinte: str) -> dict:
    nom = nom.strip().removesuffix(".cook").strip()
    if not nom or nom.startswith(".") or "/" in nom or INTERDITS.search(nom):
        raise Refus(
            400, "chemin", 'Nom refusé : vide, commençant par un point ou contenant / \\ : * ? " < > |'
        )
    p = PurePosixPath(chemin)
    nouveau = str(p.with_name(nom + ".cook"))
    if nouveau == chemin:
        raise Refus(400, "chemin", "La recette porte déjà ce nom.")
    with ctx.synchro.verrou:
        _preparer(ctx, chemin, empreinte)
        deplacements = {chemin: nouveau} | {
            image: str(PurePosixPath(image).with_name(nom + PurePosixPath(image).suffix))
            for image in _images(ctx, chemin)
        }
        for cible in deplacements.values():
            if (ctx.recettes.racine / cible).exists():
                raise Refus(409, "existe", f"Un fichier porte déjà ce nom : {cible}")
        lien, cible = _lien(chemin), nouveau.removesuffix(".cook")
        liees = citee_par(ctx, chemin)
        ecritures = {
            c: lien.sub(lambda m: m[1] + cible + (m[2] or ""), ctx.recettes.lire(c) or "") for c in liees
        }
        contenu = ctx.recettes.lire(chemin) or ""
        retitre = _retitrer(contenu, p.stem, nom)
        if retitre != contenu:
            ecritures[nouveau] = retitre
        sha = ctx.recettes.reorganiser(f"Renommage : {chemin} → {nouveau}", deplacements, ecritures)
        ctx.base.executer(
            "UPDATE propositions SET chemin = ? WHERE chemin = ? AND cible = 'recette'", (nouveau, chemin)
        )
        ctx.base.executer(
            "UPDATE discussions SET recette_contexte = ? WHERE recette_contexte = ?", (nouveau, chemin)
        )
    return {"chemin": nouveau, "commit": sha, "liees": liees}


def supprimer(ctx, chemin: str, empreinte: str) -> dict:
    """Retire le fichier et son image ; les versions restent dans l'historique Git."""
    with ctx.synchro.verrou:
        _preparer(ctx, chemin, empreinte)
        sha = ctx.recettes.reorganiser(
            f"Suppression : {chemin}", suppressions=[chemin, *_images(ctx, chemin)]
        )
        ctx.base.executer(
            "UPDATE discussions SET recette_contexte = NULL WHERE recette_contexte = ?", (chemin,)
        )
    return {"chemin": chemin, "commit": sha}
