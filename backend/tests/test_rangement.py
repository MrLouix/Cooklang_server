from tests.test_edition import CHEMIN, FLAN, creer

NOUVEAU = "Dessert/Flan pâtissier.cook"


def empreinte(client, chemin=CHEMIN):
    return client.get(f"/api/recettes/{chemin}").json()["empreinte"]


def renommer(client, nom="Flan pâtissier", chemin=CHEMIN, e=None):
    return client.post(
        f"/api/recettes/{chemin}/renommer", json={"nom": nom, "empreinte": e or empreinte(client, chemin)}
    )


def supprimer(client, chemin=CHEMIN, e=None):
    return client.delete(f"/api/recettes/{chemin}", params={"empreinte": e or empreinte(client, chemin)})


def test_renommer_suit_image_liens_et_historique(client):
    creer(client)
    creer(
        client,
        "Dessert/Tarte.cook",
        "---\ntitle: Tarte\n---\nVerser @./Dessert/Flan{200%g} et @./Dessert/Flan coco{1%g}.\n",
    )
    (client.ctx.recettes.racine / "Dessert/Flan.jpg").write_bytes(b"image")
    d = client.discussion(recette=CHEMIN)
    creation = client.get(f"/api/recettes/{CHEMIN}").json()["historique"][-1]["sha"]
    assert client.get(f"/api/recettes/{CHEMIN}").json()["citee_par"] == ["Dessert/Tarte.cook"]

    r = renommer(client)
    assert r.status_code == 200, r.text
    assert r.json()["chemin"] == NOUVEAU and r.json()["liees"] == ["Dessert/Tarte.cook"]
    assert client.ctx.recettes.fichiers() == [
        "Dessert/Flan pâtissier.cook",
        "Dessert/Flan pâtissier.jpg",
        "Dessert/Tarte.cook",
    ]
    assert client.ctx.recettes.lire(NOUVEAU) == FLAN.replace("title: Flan", "title: Flan pâtissier")
    tarte = client.ctx.recettes.lire("Dessert/Tarte.cook")
    assert "@./Dessert/Flan pâtissier{200%g}" in tarte and "@./Dessert/Flan coco{1%g}" in tarte
    assert client.get(f"/api/discussions/{d}").json()["recette_contexte"] == NOUVEAU

    # Les versions d'avant le renommage restent lisibles et restaurables sous le nouveau nom.
    assert len(client.get(f"/api/recettes/{NOUVEAU}/historique").json()) == 2
    assert client.get(f"/api/recettes/{NOUVEAU}/version/{creation}").json()["contenu"] == FLAN
    assert client.post(f"/api/recettes/{NOUVEAU}/restaurer", json={"sha": creation}).status_code == 200
    assert client.ctx.recettes.lire(NOUVEAU) == FLAN


def test_titre_choisi_a_part_intact(client):
    creer(client, contenu=FLAN.replace("title: Flan", "title: Flan de mamie"))
    assert renommer(client, "4 quarts").status_code == 200
    assert "title: Flan de mamie\n" in client.ctx.recettes.lire("Dessert/4 quarts.cook")


def test_renommages_refuses(client):
    creer(client)
    creer(client, "Dessert/Tarte.cook")
    for nom in ("", "  ", ".cache", "a/b", "../x", "a:b"):
        assert renommer(client, nom).status_code == 400, nom
    assert renommer(client, "Flan").status_code == 400
    assert renommer(client, "Tarte").json()["code"] == "existe"
    assert renommer(client, e="perimee").json()["code"] == "fichier_modifie"
    assert client.ctx.recettes.fichiers() == ["Dessert/Flan.cook", "Dessert/Tarte.cook"]


def test_supprimer(client):
    creer(client)
    sha = client.ctx.recettes.tete()
    (client.ctx.recettes.racine / "Dessert/Flan.jpg").write_bytes(b"image")
    assert supprimer(client, e="perimee").status_code == 409
    assert client.delete(f"/api/recettes/{CHEMIN}").status_code == 422
    assert supprimer(client).status_code == 200
    assert client.ctx.recettes.fichiers() == [] and client.get(f"/api/recettes/{CHEMIN}").status_code == 404
    assert supprimer(client, e="x").status_code == 404
    assert client.ctx.recettes.version(CHEMIN, sha) == FLAN


def test_changement_externe_avant_rangement(client):
    """Une version reçue par Syncthing depuis l'affichage bloque la suppression et le renommage."""
    creer(client)
    affichee = empreinte(client)
    (client.ctx.recettes.racine / CHEMIN).write_text(FLAN + "\nVersion du PC.\n")
    assert supprimer(client, e=affichee).json()["code"] == "fichier_modifie"
    assert renommer(client, e=affichee).status_code == 409
    assert "Version du PC" in client.ctx.recettes.lire(CHEMIN)
