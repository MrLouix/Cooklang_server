import subprocess

import pytest

from app.config import Config
from app.main import creer_application
from tests.conftest import Client

CHEMIN = "Boulangerie et viennoiserie/Brioche du dimanche.cook"


@pytest.fixture
def client(tmp_path, moteur):
    """Un dépôt Git nu tient lieu de GitHub ; écrire dans le dossier des recettes imite Syncthing."""
    nu = tmp_path / "github.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(nu)], check=True)
    config = Config(
        racine=tmp_path / "srv", moteur="factice", front=tmp_path / "absent",
        recettes=tmp_path / "Syncthing" / "Recettes", git_remote_recettes=str(nu), intervalle_controle=3600,
    )  # fmt: skip
    with Client(creer_application(config, moteur)) as c:
        c.ctx, c.moteur, c.nu, c.dossier = c.app.state.ctx, moteur, nu, config.recettes
        yield c


def enregistrer(client, texte="Analyse ma brioche", **params):
    _, p = client.proposer(texte)
    r = client.post(f"/api/propositions/{p['id']}/valider", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_commit_et_push(client):
    """S-1 : après validation, le fichier est dans le dossier partagé et sur le dépôt distant."""
    r = enregistrer(client)
    assert (client.dossier / CHEMIN).read_text() == r["proposition"]["contenu"]
    log = subprocess.run(
        ["git", "log", "--format=%s", "main"], cwd=client.nu, capture_output=True, text=True
    ).stdout
    assert f"Création : {CHEMIN}" in log
    synchro = client.get("/api/synchro").json()
    assert [(j["cible"], j["resultat"]) for j in synchro["journal"]] == [("github", "ok")]
    assert synchro["etat"]["dossier"] == str(client.dossier)


def test_modification_externe_commitee_a_part(client):
    """S-3 : ce que Syncthing dépose est commité avant toute écriture, sans se mêler à celle-ci."""
    enregistrer(client)
    flan = client.dossier / "Dessert" / "Flan.cook"
    flan.parent.mkdir()
    flan.write_text("---\ntitle: Flan\n---\nCuire le @lait{500%g}.\n")
    enregistrer(client, "modifie ma brioche")
    sujets = [h["sujet"] for h in client.ctx.recettes.historique()]
    assert sujets[:2] == [f"Modification : {CHEMIN}", "Modification externe"]
    assert client.ctx.recettes.historique()[1]["corps"] == "Dessert/Flan.cook"


def test_fichier_cible_modifie_dehors(client):
    """Le fichier à écrire a changé entre-temps : refus, et la version reçue reste dans l'historique."""
    enregistrer(client)
    _, p = client.proposer("modifie ma brioche")
    recue = "---\ntitle: Version du PC\n---\nPétrir la @farine{300%g}.\n"
    (client.dossier / CHEMIN).write_text(recue)
    r = client.post(f"/api/propositions/{p['id']}/valider")
    assert r.status_code == 409 and r.json()["code"] == "fichier_modifie" and r.json()["original"] == recue
    assert client.post(f"/api/propositions/{p['id']}/valider", params={"forcer": True}).status_code == 200
    avant = client.ctx.recettes.historique(CHEMIN)[1]
    assert avant["sujet"] == "Modification externe"
    assert client.ctx.recettes.version(CHEMIN, avant["sha"]) == recue


def test_copies_de_conflit_signalees(client):
    """S-4 : les copies de conflit de Syncthing apparaissent dans l'appli."""
    enregistrer(client)
    copie = CHEMIN.replace(".cook", ".sync-conflict-20270102-101500-ABCDEFG.cook")
    (client.dossier / copie).write_text("---\ntitle: X\n---\nCuire.\n")
    r = client.post("/api/synchro").json()
    assert r["bilan"] == {"importes": [copie], "ok": True} and r["etat"]["conflits"] == [copie]
    recettes = client.get("/api/recettes").json()["categories"][0]["recettes"]
    assert [x["conflit"] for x in recettes] == [True, False] or [x["conflit"] for x in recettes] == [
        False,
        True,
    ]
    assert client.post("/api/synchro").json()["bilan"]["importes"] == []


def test_fichiers_techniques_ignores(client):
    """Les fichiers cachés de l'appli Cook et de Syncthing ne sont pas versionnés, et `.git` n'est pas partagé."""
    assert "/.git" in (client.dossier / ".stignore").read_text().splitlines()
    (client.dossier / ".shopping-list").write_text("farine")
    (client.dossier / ".stfolder").mkdir()
    (client.dossier / ".stfolder" / "marqueur").write_text("x")
    (client.dossier / ".syncthing.Flan.cook.tmp").write_text("x")
    assert client.post("/api/synchro").json()["bilan"]["importes"] == []
    assert (client.dossier / ".shopping-list").exists()


def test_echec_du_push_n_annule_pas_le_commit(client):
    client.ctx.recettes.configurer_distant("/inexistant.git")
    assert enregistrer(client)["commit"]
    assert client.get("/api/synchro").json()["journal"][0]["resultat"] == "echec"
    client.ctx.recettes.configurer_distant(str(client.nu))
    assert client.post("/api/synchro").json()["bilan"]["ok"]
