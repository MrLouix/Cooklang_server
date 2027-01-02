// Parcours de bout en bout sur la PWA, serveur lancé avec AC_MOTEUR=factice.
//   AC_URL=http://127.0.0.1:8765 node e2e/parcours.cjs [dossier-captures]
const { chromium } = require('playwright');
const assert = require('node:assert/strict');

const URL = process.env.AC_URL || 'http://127.0.0.1:8765';
const captures = process.argv[2];

(async () => {
  const navigateur = await chromium.launch();
  const contexte = await navigateur.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
  const page = await contexte.newPage();
  const erreurs = [];
  page.on('pageerror', (e) => erreurs.push(String(e)));
  page.on('console', (m) => m.type() === 'error' && erreurs.push(m.text()));
  page.on('dialog', (d) => d.accept(d.type() === 'prompt' ? 'Brioche renommée' : undefined));
  const photo = async (nom) => captures && page.screenshot({ path: `${captures}/${nom}.png` });

  // 1. Nouvelle discussion, message, proposition affichée en carte
  await page.goto(URL);
  await page.getByRole('button', { name: /Nouvelle discussion/ }).click();
  await page.getByLabel('Message').fill('Analyse ma brioche : 250 g de farine, 3 œufs, 125 g de beurre');
  await page.getByRole('button', { name: 'Envoyer' }).click();
  const carte = page.getByRole('region', { name: 'Proposition de fichier' });
  await carte.waitFor();
  await assert.doesNotReject(page.getByRole('heading', { name: 'Diagnostic' }).waitFor());
  assert.ok(await page.locator('.tableau table').count(), 'tableau Markdown rendu');
  assert.match(await carte.innerText(), /Brioche du dimanche\.cook/);
  await photo('1-chat-proposition');

  // 2. Enregistrer : la carte passe à « Enregistrée »
  await carte.getByRole('button', { name: 'Enregistrer' }).click();
  await carte.getByText('Enregistrée').waitFor();
  await photo('2-enregistree');

  // 3. Modification : diff ligne à ligne
  await page.getByLabel('Message').fill('modifie ma brioche avec plus de sucre');
  await page.getByRole('button', { name: 'Envoyer' }).click();
  const seconde = page.getByRole('region', { name: 'Proposition de fichier' }).nth(1);
  await seconde.waitFor();
  assert.match(await seconde.locator('pre.diff').innerText(), /\+ .*35%g/);
  await photo('3-diff');
  await seconde.getByRole('button', { name: 'Ignorer' }).click();
  await seconde.getByText('Ignorée').waitFor();

  // 4. Renommer, puis retrouver la discussion dans la liste avec sa recette liée
  await page.getByRole('button', { name: 'Options de la discussion' }).click();
  await photo('4-options');
  await page.getByRole('button', { name: /Renommer/ }).click();
  await page.getByRole('link', { name: 'Retour aux discussions' }).click();
  const element = page.locator('.element').first();
  await element.waitFor();
  assert.match(await element.innerText(), /Brioche renommée[\s\S]*Brioche du dimanche/);
  await photo('5-discussions');

  // 5. Recettes : catégorie, contenu, historique, discussion liée
  await page.getByRole('link', { name: 'Recettes' }).click();
  await page.getByText('Brioche du dimanche').click();
  await page.getByRole('heading', { name: 'Ingrédients' }).waitFor();
  await photo('6-recette');
  await page.getByRole('button', { name: '×2' }).click();
  await page.getByText('500 g', { exact: true }).waitFor();
  await page.getByRole('button', { name: '×1' }).click();
  await page.getByText('250 g', { exact: true }).waitFor();
  await page.getByRole('button', { name: /Historique \(1\)/ }).click();
  await page.getByText('Version actuelle').waitFor();
  await page.getByRole('button', { name: /Discussions \(1\)/ }).click();
  await page.getByText('Brioche renommée').waitFor();

  // 5 bis. Édition directe : erreur signalée en direct, retouche par l'assistant, enregistrement
  await page.getByRole('button', { name: /Modifier/ }).click();
  const zone = page.getByLabel('Recette Cooklang');
  const original = await zone.inputValue();
  await zone.fill(original + '\nAjouter @sel{1/0%g}.\n');
  await page.getByText(/division par zéro/).waitFor();
  assert.ok(await page.getByRole('button', { name: 'Enregistrer' }).isDisabled());
  await photo('6b-edition-erreur');
  await zone.fill(original);
  await page.getByText('Syntaxe Cooklang valide').waitFor();
  await page.getByLabel('Demande de retouche à Claude').fill('plus de sucre');
  await page.getByRole('button', { name: 'Retoucher' }).click();
  await page.getByText('Sucre porté à 35 g.').waitFor();
  await photo('6c-retouche');
  await page.getByRole('button', { name: 'Garder' }).click();
  await page.getByRole('button', { name: 'Enregistrer' }).click();
  await page.getByRole('button', { name: /Historique \(2\)/ }).waitFor();
  await page.getByText('35 g', { exact: true }).waitFor();

  // 5 ter. Nouvelle recette ; le brouillon survit à un changement d'écran
  await page.getByRole('link', { name: 'Retour aux recettes' }).click();
  await page.getByRole('link', { name: '+ Nouvelle' }).click();
  await page.getByLabel('Nom').fill('Sirop simple');
  await page.getByLabel('Type de plat').selectOption('boisson');
  await page.getByRole('button', { name: 'Commencer' }).click();
  await zone.fill((await zone.inputValue()) + 'Bouillir @eau{100%g} et @sucre{100%g}.\n');
  await page.getByRole('link', { name: 'Recettes', exact: true }).click();
  await page.getByRole('link', { name: '+ Nouvelle' }).click();
  await page.getByRole('button', { name: 'Boisson/Sirop simple.cook' }).click();
  await page.getByText('Brouillon non enregistré repris.').waitFor();
  await page.getByRole('button', { name: 'Aperçu' }).click();
  await page.getByText('100 g', { exact: true }).first().waitFor();
  await photo('6d-nouvelle');
  await page.getByRole('button', { name: 'Enregistrer' }).click();
  await page.getByText('Boisson/Sirop simple.cook').waitFor();

  // 5 quater. Renommer puis supprimer (la boîte de dialogue répond « Brioche renommée »)
  await page.getByRole('button', { name: 'Options de la recette' }).click();
  await photo('6e-options-recette');
  await page.getByRole('button', { name: /Renommer/ }).click();
  await page.getByText('Boisson/Brioche renommée.cook').waitFor();
  await page.getByRole('button', { name: /Historique \(2\)/ }).click();
  await page.getByRole('button', { name: 'Comparer à la version actuelle' }).click();
  await page.getByText('title: Sirop simple').waitFor();
  await page.getByRole('button', { name: 'Options de la recette' }).click();
  await page.getByRole('button', { name: /Supprimer/ }).click();
  await page.getByText('1 fichier', { exact: true }).waitFor();

  // 6. Paramètres : changer « Œufs », la consigne est enregistrée
  await page.getByRole('link', { name: 'Paramètres' }).click();
  await page.getByLabel('Œufs').selectOption('grammes');
  await page.getByText(/Enregistré — appliqué/).waitFor();
  const parametres = await (await page.request.get(`${URL}/api/parametres`)).json();
  assert.equal(parametres.valeurs.oeufs, 'grammes');
  await photo('7-parametres');

  // 7. Base documentaire : créer une fiche depuis le gabarit
  await page.getByRole('link', { name: 'Références' }).click();
  await page.getByLabel('Nom de la nouvelle fiche').fill('brioche');
  await page.getByRole('button', { name: 'Créer' }).click();
  await page.getByRole('button', { name: 'Enregistrer' }).click();
  await page.getByRole('button', { name: /Fiches \(1\)/ }).waitFor();
  await photo('8-references');

  // 8. Système : crédit, mémoire, synchro
  await page.getByRole('link', { name: 'Système' }).click();
  await page.getByText('Crédit du mois').waitFor();
  await photo('9-systeme');
  await page.getByRole('button', { name: 'Mémoire' }).click();
  await page.getByText('materiel.md').waitFor();
  await page.getByRole('button', { name: 'Sombre' }).isHidden();

  // 9. Hors connexion : bandeau, envoi désactivé
  await page.getByRole('link', { name: 'Discussions' }).click();
  await page.locator('.element').first().click();
  await page.getByLabel('Message').waitFor();
  await contexte.setOffline(true);
  await page.getByText(/Hors connexion — consultation seule/).waitFor();
  assert.ok(await page.getByLabel('Message').isDisabled());
  await photo('10-hors-ligne');
  await contexte.setOffline(false);

  const utiles = erreurs.filter((e) => !/ERR_INTERNET_DISCONNECTED|Failed to load resource/.test(e));
  assert.deepEqual(utiles, [], 'aucune erreur JavaScript');
  await navigateur.close();
  console.log('Parcours complet : OK');
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
