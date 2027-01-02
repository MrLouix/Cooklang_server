from app.moteur.claude_cli import MoteurClaudeCLI


def test_la_cle_api_n_est_jamais_transmise_au_cli(config, monkeypatch):
    """Le CLI doit consommer l'abonnement, même si une clé API traîne dans l'environnement."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-x")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "x")
    env = MoteurClaudeCLI(config).environnement()
    assert "PATH" in env and not {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"} & env.keys()
