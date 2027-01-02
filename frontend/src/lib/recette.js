// Création d'une recette : rangement par type de plat (table du skill recette-cook) et modèle de fichier.

/** Préfixe des textes non enregistrés gardés sur l'appareil, suivi du chemin de la recette. */
export const BROUILLON = 'ac-brouillon:';

export const COURS = {
  plat: 'Plat',
  entrée: 'Entrée',
  soupe: 'Soupe',
  accompagnement: 'Accompagnement et sauce',
  sauce: 'Accompagnement et sauce',
  dessert: 'Dessert',
  biscuit: 'Biscuit et confiserie',
  confiserie: 'Biscuit et confiserie',
  viennoiserie: 'Boulangerie et viennoiserie',
  boulangerie: 'Boulangerie et viennoiserie',
  boisson: 'Boisson',
};

/** Le titre est cité seulement si YAML le lirait autrement que comme un texte simple. */
const citer = (texte) =>
  /^[\p{L}][\p{L}\p{N} '’(),-]*$/u.test(texte) && !/^(true|false|null|yes|no)$/i.test(texte) ? texte : JSON.stringify(texte);

export const modeleRecette = (nom, cours) => `---
title: ${citer(nom)}
locale: fr
servings: 4
course: ${cours}
---

`;

/** Fait suivre le brouillon d'une recette renommée ; l'efface sans nouveau chemin. */
export function deplacerBrouillon(ancien, nouveau) {
  const brouillon = localStorage.getItem(BROUILLON + ancien);
  localStorage.removeItem(BROUILLON + ancien);
  if (brouillon && nouveau) localStorage.setItem(BROUILLON + nouveau, brouillon);
}
