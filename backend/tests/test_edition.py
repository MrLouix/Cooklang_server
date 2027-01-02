import subprocess

from app import cooklang
from app.moteur.factice import BRIOCHE
from app.retouche import extraire

CHEMIN = "Dessert/Flan.cook"
FLAN = """---
title: Flan
servings: 6
course: dessert
---

[- Pourcentages du boulanger
   Calcul exemple : 1 -]

> Bien froid.

== Crème ==

Chauffer @lait entier{500%g} et @?vanille{1%gousse}(fendue) dans une #casserole{}.

Cuire ~cuisson{20%minutes} (20-30 min).
"""


def sujet(client):
    return subprocess.run(
        ["git", "log", "-1", "--format=%B"], cwd=client.ctx.recettes.racine, capture_output=True, text=True
    ).stdout


def creer(client, chemin=CHEMIN, contenu=FLAN, **params):
    return client.put(f"/api/recettes/{chemin}", json={"contenu": contenu}, params=params)


# --- CookCLI ----------------------------------------------------------------


def test_analyse_stricte_et_souple():
    assert cooklang.analyser(FLAN, "cook").valide
    douteux = FLAN.replace("servings: 6", "servings: 6 parts")
    assert any("servings" in e for e in cooklang.analyser(douteux, "cook").erreurs)
    souple = cooklang.analyser(douteux, "cook", strict=False)
    assert souple.valide and any("servings" in a for a in souple.avertissements)


def test_erreurs_toujours_bloquantes():
    def erreurs(contenu):
        return " ".join(cooklang.analyser(contenu, "cook", strict=False).erreurs)

    assert "Ligne 5 : division par zéro" in erreurs("---\ntitle: X\n---\n\nAjouter @sel{1/0%g}.\n")
    assert "Ligne 4 : accolade" in erreurs("---\ntitle: X\n---\nAjouter @sel{1%g\n")
    assert "YAML invalide" in erreurs("---\ntitle: [X\n---\nCuire.\n")
    assert "aucune étape" in erreurs("---\ntitle: X\n---\n")
    assert "title" in erreurs("Cuire.\n")
    assert "CookCLI indisponible" in cooklang.analyser(FLAN, "/absent/cook").erreurs[0]


def test_rendu_et_quantites():
    source = (
        "---\ntitle: X\nservings: 2\n---\n"
        "@eau{1/3%l} @sel{=5%g} @sucre{1-2%g} @poivre @farine{1 1/2%kg} @levure{0.0125%g}\n"
    )
    recette, _ = cooklang.lire(source, "cook", 2)
    rendu = cooklang.rendre(recette, source)
    assert {i["nom"]: i["quantite"] for i in rendu["ingredients"]} == {
        "eau": "0,67 l", "sel": "5 g", "sucre": "2-4 g", "poivre": "", "farine": "3 kg", "levure": "0,025 g",
    }  # fmt: skip
    assert rendu["metadonnees"]["servings"] == 4


def test_ranger_ne_perd_rien():
    sale = (
        FLAN.replace("\n", "\r\n")
        .replace("{500%g}", "{ 500 % g }")
        .replace("== Crème ==\r\n\r\n", "= Crème\r\n")
        .replace("froid.", "froid.  \r\n\r\n\r\n")
    )
    assert cooklang.ranger(sale, "cook") == FLAN
    assert cooklang.ranger(FLAN, "cook") == FLAN
    assert cooklang.ranger(BRIOCHE, "cook") == BRIOCHE
    illisible = "Ajouter @sel{1/0%g}  \n"
    assert cooklang.ranger(illisible, "cook") == illisible


# --- édition directe (F-16) -------------------------------------------------


def test_creer_puis_modifier(client):
    r = creer(client)
    assert r.status_code == 200, r.text
    assert sujet(client).startswith(f"Création : {CHEMIN}\n\nÉdition directe")
    lue = client.get(f"/api/recettes/{CHEMIN}").json()
    assert lue["contenu"] == FLAN and lue["empreinte"] == r.json()["empreinte"]

    corps = {"contenu": FLAN.replace("500", "600"), "empreinte": lue["empreinte"]}
    assert client.put(f"/api/recettes/{CHEMIN}", json=corps).status_code == 200
    assert sujet(client).startswith("Modification")
    assert "600" in client.ctx.recettes.lire(CHEMIN)
    assert len(client.get(f"/api/recettes/{CHEMIN}/historique").json()) == 2


def test_jamais_d_ecrasement_silencieux(client):
    creer(client)
    r = creer(client, contenu=FLAN.replace("500", "1"))  # création sur un nom déjà pris
    assert r.status_code == 409 and r.json()["code"] == "fichier_modifie" and r.json()["original"] == FLAN
    perimee = client.put(f"/api/recettes/{CHEMIN}", json={"contenu": FLAN + "\nFin.\n", "empreinte": "0"})
    assert perimee.status_code == 409 and client.ctx.recettes.lire(CHEMIN) == FLAN
    assert creer(client, contenu=FLAN + "\nFin.\n", forcer=True).status_code == 200


def test_refus(client):
    assert creer(client, contenu="Cuire @sel{1/0%g}").json()["code"] == "syntaxe"
    for chemin in ("racine.cook", "Dessert/a:b.cook", "Dessert/x.txt", ".git/x.cook", "a/.cache/x.cook"):
        assert creer(client, chemin=chemin).status_code == 400, chemin
    assert client.ctx.recettes.fichiers() == []


def test_exclusions_strictes(client):
    valeurs = client.get("/api/parametres").json()["valeurs"]
    valeurs["ingredients_a_eviter"] = [{"nom": "lait entier", "niveau": "stricte"}]
    assert client.put("/api/parametres", json=valeurs).status_code == 200
    r = creer(client)
    assert r.status_code == 409 and r.json()["code"] == "exclusions"
    assert creer(client, confirmer_exclusions=True).status_code == 200


def test_rendu_a_l_echelle(client):
    creer(client)
    r = client.get(f"/api/recettes/{CHEMIN}/rendu", params={"echelle": 2}).json()["rendu"]
    assert r["metadonnees"]["servings"] == 12 and r["ingredients"][0]["quantite"] == "1000 g"
    assert r["ingredients"][1]["optionnel"] and r["ingredients"][1]["note"] == "fendue"
    assert r["commentaires"] == ["Pourcentages du boulanger\nCalcul exemple : 1"]
    creme = next(s for s in r["sections"] if s["nom"] == "Crème")
    assert [e["genre"] for e in creme["contenu"][0]["elements"]] == [
        "texte", "ingredient", "texte", "ingredient", "texte", "ustensile", "texte",
    ]  # fmt: skip
    assert client.get(f"/api/recettes/{CHEMIN}/rendu", params={"echelle": 0}).status_code == 422


def test_verifier_et_ranger_n_ecrivent_rien(client):
    r = client.post("/api/edition/verifier", json={"contenu": FLAN}).json()
    assert r["valide"] and r["rendu"]["metadonnees"]["title"] == "Flan"
    r = client.post("/api/edition/verifier", json={"contenu": "@sel{1/0%g}"}).json()
    assert not r["valide"] and r["rendu"] is None
    assert client.post("/api/edition/ranger", json={"contenu": FLAN + "\n\n\n"}).json()["contenu"] == FLAN
    assert client.ctx.recettes.fichiers() == []


# --- retouche par l'assistant (F-17) ----------------------------------------


def test_retouche(client):
    avant = client.ctx.recettes.tete()
    r = client.post("/api/edition/retoucher", json={"contenu": BRIOCHE, "instruction": "plus de sucre"})
    assert r.status_code == 200, r.text
    assert r.json() == {"resume": "Sucre porté à 35 g.", "contenu": BRIOCHE.replace("{30%g}", "{35%g}")}
    demande = client.moteur.demandes[-1]
    assert demande.ephemere and "plus de sucre" in demande.message
    assert client.ctx.recettes.tete() == avant
    quota = client.get("/api/quota").json()
    assert quota["tours"] == 1 and quota["cout"] == 0.0123


def test_retouche_en_erreur(client):
    corps = {"contenu": BRIOCHE, "instruction": "x"}
    client.moteur.erreur = "quota"
    r = client.post("/api/edition/retoucher", json=corps)
    assert r.status_code == 502 and r.json()["code"] == "quota"
    assert client.get("/api/quota").json()["atteint"]
    client.moteur.reponse = "Je ne sais pas."
    assert client.post("/api/edition/retoucher", json=corps).json()["code"] == "reponse"


def test_extraction_de_la_retouche():
    assert extraire("Fait.\n\n````cook\n---\ntitle: X\n---\nCuire.\n````\n") == (
        "Fait.",
        "---\ntitle: X\n---\nCuire.\n",
    )
    assert extraire("rien") is None
