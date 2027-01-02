#!/usr/bin/env bash
# Installe CookCLI à version figée, somme de contrôle vérifiée.
#   deploiement/installer-cook.sh [dossier]      (défaut : ~/.local/bin)
# Mise à jour : changer VERSION et les sommes (fichiers .sha256 de la release), puis relancer les tests du backend.
set -euo pipefail

VERSION=0.45.0
case "$(uname -m)" in
    x86_64) ARCH=x86_64 SOMME=cd4939d633c363737217dd3a1e3b91fe79cc175a7f53765c65c2a1144f4c0bef ;;
    aarch64) ARCH=aarch64 SOMME=f8cd875609ca17855782b83ce4faa2f3179c1bd9a62bd57ae742537246aa5c43 ;;
    *) echo "Architecture non prise en charge : $(uname -m)" >&2; exit 1 ;;
esac

CIBLE="${1:-$HOME/.local/bin}"
TRAVAIL="$(mktemp -d)"
trap 'rm -rf "$TRAVAIL"' EXIT

curl -fsSL -o "$TRAVAIL/cook.tar.gz" \
    "https://github.com/cooklang/cookcli/releases/download/v$VERSION/cook-$VERSION-linux-$ARCH-musl.tar.gz"
echo "$SOMME  $TRAVAIL/cook.tar.gz" | sha256sum -c --quiet -
tar -xzf "$TRAVAIL/cook.tar.gz" -C "$TRAVAIL" cook
mkdir -p "$CIBLE"
install -m 755 "$TRAVAIL/cook" "$CIBLE/cook"
"$CIBLE/cook" --version
