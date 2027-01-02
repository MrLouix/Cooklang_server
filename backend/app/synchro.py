"""Suivi du dossier des recettes (section 7) : changements externes, push Git, journal.

La synchronisation des fichiers avec les autres appareils est assurée par Syncthing, hors du serveur.
Ici, on commite ce qu'elle dépose dans le dossier, et on signale ses copies de conflit.
"""

from __future__ import annotations

import json
import subprocess
import threading

from .config import Config
from .db import Base, maintenant
from .depots import Depot, ErreurGit

CONFLIT = ".sync-conflict-"  # nom donné par Syncthing : `<Nom>.sync-conflict-<date>-<heure>-<appareil>.cook`


class Synchro:
    def __init__(self, config: Config, base: Base, recettes: Depot, agent: Depot):
        self.config = config
        self.base = base
        self.recettes = recettes
        self.agent = agent
        self.verrou = threading.RLock()  # sérialise écritures et commits

    # --- état -------------------------------------------------------------
    def journaliser(
        self, cible: str, resultat: str, fichiers: list[str] | None = None, erreur: str | None = None
    ) -> None:
        self.base.executer(
            "INSERT INTO synchro(date, cible, fichiers, resultat, erreur) VALUES(?, ?, ?, ?, ?)",
            (maintenant(), cible, json.dumps(sorted(fichiers or []), ensure_ascii=False), resultat, erreur),
        )

    def journal(self, limite: int = 100) -> list[dict]:
        lignes = self.base.lignes("SELECT * FROM synchro ORDER BY id DESC LIMIT ?", (limite,))
        for ligne in lignes:
            ligne["fichiers"] = json.loads(ligne["fichiers"])
        return lignes

    def etat(self) -> dict:
        return {
            "github": self.recettes.a_un_distant(),
            "dossier": str(self.recettes.racine),
            "dernier_commit": self.recettes.tete(),
            "conflits": [f for f in self.recettes.fichiers() if CONFLIT in f],
        }

    # --- changements externes ---------------------------------------------
    def importer_externes(self) -> list[str]:
        """S-3 : commite à part ce qui a changé dans le dossier sans passer par le serveur.

        Appelé avant toute écriture : la version reçue est ainsi toujours dans l'historique.
        """
        with self.verrou:
            fichiers = self.recettes.changements()
            if fichiers:
                self.recettes.commiter_tout("Modification externe\n\n" + "\n".join(fichiers))
                self.journaliser("import", "ok", fichiers)
            return fichiers

    # --- après commit -----------------------------------------------------
    def pousser(self, depot: Depot, cible: str) -> bool:
        if not depot.a_un_distant():
            return True
        try:
            depot.pousser()
            self.journaliser(cible, "ok")
            return True
        except (ErreurGit, subprocess.TimeoutExpired) as erreur:
            self.journaliser(cible, "echec", erreur=str(erreur)[:500])
            return False

    def apres_commit(self) -> bool:
        """S-1. Un échec n'annule jamais le commit local : il est journalisé et rejoué au commit suivant."""
        with self.verrou:
            return self.pousser(self.recettes, "github")

    def apres_commit_agent(self) -> bool:
        with self.verrou:
            return self.pousser(self.agent, "github-agent")

    def resynchroniser(self) -> dict:
        """Bouton « Actualiser » (S-5) : commite les changements externes puis rejoue les push."""
        with self.verrou:
            importes = self.importer_externes()
            recettes, agent = self.apres_commit(), self.apres_commit_agent()
            return {"importes": importes, "ok": recettes and agent}
