"""Cooklang par CookCLI (F-7, F-16) : validation, rendu à l'échelle et mise au propre.

Le texte passe toujours par l'entrée standard de `cook recipe -f json` : aucun chemin ni aucune option ne
vient de l'utilisateur. `cook recipe -f cooklang` n'est volontairement pas utilisé pour réécrire un fichier :
il supprime les commentaires `[- … -]`, donc les pourcentages du boulanger.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field


@dataclass
class Analyse:
    erreurs: list[str] = field(default_factory=list)
    avertissements: list[str] = field(default_factory=list)
    ingredients: list[dict] = field(default_factory=list)
    metadonnees: dict = field(default_factory=dict)
    recette: dict | None = None  # JSON de CookCLI, absent si la recette est illisible

    @property
    def valide(self) -> bool:
        return not self.erreurs


class ErreurCook(Exception):
    """CookCLI absent, bloqué, ou recette refusée. `messages` est affichable tel quel."""

    def __init__(self, messages: list[str]):
        super().__init__(" ; ".join(messages))
        self.messages = messages


_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_AVERTISSEMENT = re.compile(r"^\s*WARN\s+Recipe '.*?': (.+)$", re.M)
_LIGNE_FAUTIVE = re.compile(r"^\s*(\d+) │", re.M)
_ACCOLADE_OUVERTE = re.compile(r"[@#~][^{}@#~\n]*\{[^}\n]*$")
_MINUTEUR = re.compile(r"~([^{}\s]*)\{([^}%]*)(?:%([^}]*))?\}")
_ENTETE = re.compile(r"\A---[ \t]*\n.*?^---[ \t]*(?:\n|\Z)", re.M | re.S)
_COMMENTAIRE = re.compile(r"\[-.*?-\]", re.S)
_QUANTITE = re.compile(r"([@#~][^{}@#~\n]*)\{([^{}\n]*)\}")
TRADUCTIONS = [
    (re.compile(r"Unsupported value for key: '(.+)'"), r"valeur non prise en charge pour le champ `\1`"),
    (re.compile(r"Invalid YAML frontmatter syntax: "), "front matter YAML invalide : "),
    (re.compile(r"Invalid timer quantity: missing unit"), "un minuteur n'a pas d'unité"),
    (re.compile(r"Division by zero"), "division par zéro"),
]


def _traduire(message: str) -> str:
    for motif, remplacement in TRADUCTIONS:
        message = motif.sub(remplacement, message)
    return message.strip()


def _messages_erreur(sortie: str) -> list[str]:
    """`Error: <message>` suivi d'un cadre qui donne la ligne fautive."""
    messages = []
    for bloc in re.split(r"(?m)^(?=Error: )", sortie):
        if not bloc.startswith("Error: ") or "Failed to parse recipe" in bloc.partition("\n")[0]:
            continue
        ligne = _LIGNE_FAUTIVE.search(bloc)
        prefixe = f"Ligne {ligne[1]} : " if ligne else ""
        messages.append(prefixe + _traduire(bloc.partition("\n")[0].removeprefix("Error: ")))
    return messages or [_traduire(sortie.strip())[:300] or "recette illisible"]


def lire(source: str, cook: str, echelle: float = 1) -> tuple[dict, list[str]]:
    """Recette en JSON et avertissements du parseur. Lève ErreurCook si CookCLI refuse la recette."""
    try:
        proc = subprocess.run(
            [cook, "recipe", "--format", "json", "--scale", f"{echelle:g}"],
            input=source, capture_output=True, text=True, encoding="utf-8", timeout=15,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired) as erreur:
        raise ErreurCook([f"CookCLI indisponible : {erreur}"]) from erreur
    diagnostics = _ANSI.sub("", proc.stderr)
    if proc.returncode != 0:
        raise ErreurCook([f"Erreur du parseur : {m}" for m in _messages_erreur(diagnostics)])
    try:
        recette = json.loads(proc.stdout)
    except json.JSONDecodeError as erreur:
        raise ErreurCook([f"Réponse illisible de CookCLI : {erreur}"]) from erreur
    return recette, [_traduire(m) for m in _AVERTISSEMENT.findall(diagnostics)]


# --- quantités --------------------------------------------------------------


def _nombre(valeur: dict) -> float:
    if valeur["type"] == "fraction":
        f = valeur["value"]
        return f["whole"] + f["num"] / f["den"] + f.get("err", 0)
    return valeur["value"]


def _valeur(quantite: dict | None) -> float | str | None:
    """Nombre, ou texte pour une plage et une quantité libre."""
    if not quantite:
        return None
    valeur = quantite["value"]
    if valeur["type"] == "number":
        return _nombre(valeur["value"])
    if valeur["type"] == "range":
        bornes = valeur["value"]
        return f"{_ecrire(_nombre(bornes['start']))}-{_ecrire(_nombre(bornes['end']))}"
    return str(valeur["value"])


def _ecrire(nombre: float) -> str:
    """Deux décimales au plus, virgule française ; trois chiffres significatifs sous l'unité."""
    texte = f"{nombre:.3g}" if 0 < abs(nombre) < 0.1 else f"{nombre:.2f}".rstrip("0").rstrip(".")
    return texte.replace(".", ",")


def _quantite(quantite: dict | None) -> str:
    valeur = _valeur(quantite)
    if valeur is None:
        return ""
    texte = valeur if isinstance(valeur, str) else _ecrire(valeur)
    return f"{texte} {quantite['unit']}" if quantite.get("unit") else texte


# --- validation (F-7) -------------------------------------------------------


def analyser(source: str, cook: str, exiger_titre: bool = True, strict: bool = True) -> Analyse:
    """`strict` : tout avertissement du parseur est bloquant, comme le demande le skill pour l'assistant.

    À la main (`strict=False`), ils sont seulement affichés : une recette ancienne reste modifiable.
    """
    analyse = Analyse()
    try:
        recette, avertissements = lire(source, cook)
    except ErreurCook as erreur:
        analyse.erreurs += erreur.messages
        return analyse

    analyse.recette = recette
    analyse.metadonnees = recette["metadata"]["map"]
    analyse.ingredients = [
        {
            "nom": i["name"],
            "optionnel": "OPT" in i["modifiers"],
            "quantite": _valeur(i["quantity"]),
            "unite": (i["quantity"] or {}).get("unit"),
        }
        for i in recette["ingredients"]
    ]
    for message in avertissements:
        bloquant = strict or message.startswith("front matter YAML invalide")
        (analyse.erreurs if bloquant else analyse.avertissements).append(
            f"Avertissement du parseur : {message}"
        )
    if not any(e["type"] == "step" for s in recette["sections"] for e in s["content"]):
        analyse.erreurs.append("La recette ne contient aucune étape.")
    if exiger_titre and not analyse.metadonnees.get("title"):
        analyse.erreurs.append("Le front matter doit contenir un champ `title`.")
    if "yield" in analyse.metadonnees:
        (analyse.erreurs if strict else analyse.avertissements).append(
            "Le champ `yield` est rejeté : indiquer le rendement dans `description`."
        )
    for numero, ligne in enumerate(source.splitlines(), 1):
        # CookCLI lit « @farine{250%g » comme du texte, sans rien signaler.
        if _ACCOLADE_OUVERTE.search(ligne):
            analyse.erreurs.append(f"Ligne {numero} : accolade non fermée.")
        for nom, valeur, unite in _MINUTEUR.findall(ligne):
            if not re.fullmatch(r"\d+", valeur.strip()):
                analyse.avertissements.append(
                    f"Ligne {numero} : le minuteur ~{nom} doit avoir une valeur entière unique."
                )
            if not (unite or "").strip():
                analyse.avertissements.append(f"Ligne {numero} : le minuteur ~{nom} n'a pas d'unité.")
    for ingredient in recette["ingredients"]:
        quantite = ingredient["quantity"]
        if quantite and quantite["value"]["type"] == "text" and quantite["unit"]:
            analyse.avertissements.append(f"Quantité non numérique pour « {ingredient['name']} ».")
    return analyse


# --- rendu (F-16) -----------------------------------------------------------


def _element(item: dict, recette: dict) -> dict:
    genre = item["type"]
    if genre == "text":
        return {"genre": "texte", "texte": item["value"]}
    if genre == "ingredient":
        i = recette["ingredients"][item["index"]]
        return {"genre": "ingredient", "texte": i["alias"] or i["name"], "quantite": _quantite(i["quantity"])}
    if genre == "cookware":
        u = recette["cookware"][item["index"]]
        return {"genre": "ustensile", "texte": u["alias"] or u["name"], "quantite": ""}
    if genre == "timer":
        m = recette["timers"][item["index"]]
        return {"genre": "minuteur", "texte": _quantite(m["quantity"]) or m["name"] or "", "quantite": ""}
    return {"genre": "texte", "texte": _quantite(recette["inline_quantities"][item["index"]])}


def rendre(recette: dict, source: str) -> dict:
    """Recette prête à afficher : ingrédients, sections, étapes et notes, quantités déjà mises en forme."""
    return {
        "metadonnees": recette["metadata"]["map"],
        "ingredients": [
            {
                "nom": i["alias"] or i["name"],
                "quantite": _quantite(i["quantity"]),
                "note": i["note"] or "",
                "optionnel": "OPT" in i["modifiers"],
            }
            for i in recette["ingredients"]
            if i["relation"]["relation"]["type"] != "reference" or i["quantity"]
        ],
        "sections": [
            {
                "nom": section["name"],
                "contenu": [
                    {"genre": "note", "texte": bloc["value"]}
                    if bloc["type"] == "text"
                    else {
                        "genre": "etape",
                        "numero": bloc["value"]["number"],
                        "elements": [_element(item, recette) for item in bloc["value"]["items"]],
                    }
                    for bloc in section["content"]
                ],
            }
            for section in recette["sections"]
        ],
        # CookCLI ignore les commentaires : on les relit dans la source, où vivent les pourcentages du boulanger.
        "commentaires": [
            "\n".join(ligne.strip() for ligne in c[2:-2].strip().splitlines())
            for c in _COMMENTAIRE.findall(_ENTETE.sub("", source, count=1))
        ],
    }


# --- mise au propre (F-16) --------------------------------------------------


def _sens(valeur):
    """Recette comparable : CookCLI garde dans les notes les espaces de fin de ligne, qui ne comptent pas."""
    if isinstance(valeur, str):
        return " ".join(valeur.split())
    if isinstance(valeur, dict):
        return {cle: _sens(v) for cle, v in valeur.items()}
    return [_sens(v) for v in valeur] if isinstance(valeur, list | tuple) else valeur


def _ranger_corps(corps: str) -> str:
    def quantite(trouve: re.Match) -> str:
        morceaux = [m.strip() for m in trouve[2].split("%")]
        return f"{trouve[1].rstrip()}{{{'%'.join(morceaux)}}}"

    corps = _QUANTITE.sub(quantite, corps)
    corps = re.sub(r"(?m)^(=+)[ \t]*([^=\n]+?)[ \t]*=*$", r"\n== \2 ==\n", corps)
    return re.sub(r"\n{3,}", "\n\n", corps).strip("\n")


def ranger(source: str, cook: str) -> str:
    """Met au propre la mise en page sans toucher au sens ni aux commentaires.

    Le résultat est relu par CookCLI : s'il ne donne pas exactement la même recette, l'original est rendu.
    """
    texte = "\n".join(ligne.rstrip() for ligne in source.replace("\r\n", "\n").split("\n")).strip("\n") + "\n"
    trouve = _ENTETE.match(texte)
    entete = trouve[0].rstrip("\n") if trouve else ""
    corps = texte[trouve.end() :] if trouve else texte
    # Les commentaires (pourcentages du boulanger) sont recopiés tels quels.
    morceaux, commentaires = _COMMENTAIRE.split(corps), _COMMENTAIRE.findall(corps)
    jeton = "\x00{}\x00"
    marque = morceaux[0] + "".join(jeton.format(i) + m for i, m in enumerate(morceaux[1:]))
    propre = re.sub(r"\x00(\d+)\x00", lambda m: commentaires[int(m[1])], _ranger_corps(marque))
    propre = f"{entete}\n\n{propre}\n" if entete else f"{propre}\n"
    try:
        identique = _sens(lire(propre, cook)) == _sens(lire(source, cook))
    except ErreurCook:
        return source
    return propre if identique else source
