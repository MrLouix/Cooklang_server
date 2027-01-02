<script>
  import { onMount } from 'svelte';
  import Diff from '../composants/Diff.svelte';
  import Editeur from '../composants/Editeur.svelte';
  import RecetteRendue from '../composants/RecetteRendue.svelte';
  import { api, cheminRecette } from '../lib/api.js';
  import { aller, app, tenter } from '../lib/etat.svelte.js';
  import { deplacerBrouillon } from '../lib/recette.js';
  import { colorerCook, dateComplete } from '../lib/texte.js';

  let { chemin } = $props();
  let recette = $state(null);
  let onglet = $state('recette');
  let version = $state(null); // { sha, contenu }
  let rendu = $state(null); // { rendu, erreurs }
  let echelle = $state(1);
  let edition = $state(false);
  let menu = $state(false);
  const ECHELLES = [
    [0.5, '×½'],
    [1, '×1'],
    [2, '×2'],
    [3, '×3'],
  ];
  const base = $derived('/api/recettes/' + cheminRecette(chemin));
  const nom = $derived(
    chemin
      .split('/')
      .pop()
      .replace(/\.cook$/, ''),
  );

  async function charger() {
    recette = (await tenter(() => api.get(base))) ?? recette;
    await mettreAEchelle(echelle);
  }

  async function mettreAEchelle(valeur) {
    const r = await tenter(() => api.get(`${base}/rendu`, { echelle: valeur }));
    if (!r) return;
    rendu = r;
    echelle = valeur;
  }

  function finEdition(enregistree) {
    edition = false;
    onglet = 'recette';
    if (enregistree) charger();
  }

  async function voir(sha) {
    version = version?.sha === sha ? null : await tenter(() => api.get(`${base}/version/${sha}`));
  }

  async function restaurer(sha) {
    if (!confirm("Restaurer cette version ? Un nouveau commit sera créé, rien n'est effacé.")) return;
    if (await tenter(() => api.post(`${base}/restaurer`, { sha }), 'Version restaurée.')) {
      version = null;
      await charger();
      onglet = 'recette';
    }
  }

  async function renommer() {
    menu = false;
    const nouveau = prompt('Nouveau nom de la recette', nom)?.trim();
    if (!nouveau || nouveau === nom) return;
    const r = await tenter(() => api.post(`${base}/renommer`, { nom: nouveau, empreinte: recette.empreinte }), 'Recette renommée.');
    if (!r) return charger();
    deplacerBrouillon(chemin, r.chemin);
    aller('recettes', r.chemin);
  }

  async function supprimer() {
    menu = false;
    const citations = recette.citee_par.length
      ? `\n\nElle est utilisée par : ${recette.citee_par.join(', ')}. Ces liens seront cassés.`
      : '';
    if (!confirm(`Supprimer « ${nom} » et son image ?${citations}\n\nLe fichier disparaîtra aussi de tes autres appareils.`)) return;
    const r = await tenter(() => api.suppr(`${base}?${new URLSearchParams({ empreinte: recette.empreinte })}`), 'Recette supprimée.');
    if (!r) return charger();
    deplacerBrouillon(chemin);
    aller('recettes');
  }

  async function discuter() {
    const d = await tenter(() => api.post('/api/discussions', { recette: chemin }));
    if (d) aller('discussions', d.id);
  }

  onMount(charger);
</script>

<div class="ecran">
  <header class="entete">
    <a class="btn discret icone" href="#/recettes" aria-label="Retour aux recettes">←</a>
    <h1>{nom}</h1>
    {#if !edition}
      <button class="btn petit" onclick={() => (edition = true)} disabled={!recette || !app.enLigne}>✏️ Modifier</button>
      <button class="btn discret icone" onclick={() => (menu = true)} disabled={!recette || !app.enLigne} aria-label="Options de la recette"
        >⋯</button
      >
    {/if}
  </header>
  {#if edition}
    <Editeur {chemin} contenu={recette.contenu} empreinte={recette.empreinte} surFin={finEdition} />
  {:else}
    <div class="corps">
      {#if !recette}
        <div class="vide">Chargement…</div>
      {:else}
        <div class="secondaire" style="margin-bottom:10px">{chemin}</div>
        <div class="onglets" role="tablist">
          <button class:actif={onglet === 'recette'} onclick={() => (onglet = 'recette')}>Recette</button>
          <button class:actif={onglet === 'historique'} onclick={() => (onglet = 'historique')}
            >Historique ({recette.historique.length})</button
          >
          <button class:actif={onglet === 'discussions'} onclick={() => (onglet = 'discussions')}
            >Discussions ({recette.discussions.length})</button
          >
        </div>

        {#if onglet === 'recette'}
          {#if rendu?.rendu}
            <div class="onglets" role="group" aria-label="Quantités">
              {#each ECHELLES as [valeur, libelle] (valeur)}
                <button class:actif={echelle === valeur} aria-pressed={echelle === valeur} onclick={() => mettreAEchelle(valeur)}
                  >{libelle}</button
                >
              {/each}
            </div>
            {#if echelle !== 1}<div class="encart alerte">
                Quantités recalculées ; les nombres écrits en toutes lettres dans le texte ne changent pas.
              </div>{/if}
            <RecetteRendue rendu={rendu.rendu} />
          {:else if rendu}
            <div class="encart danger">
              CookCLI ne lit pas cette recette :
              <ul>
                {#each rendu.erreurs as e}<li>{e}</li>{/each}
              </ul>
            </div>
          {/if}
          <details class="carte" open={!rendu?.rendu}>
            <summary>Fichier .cook</summary>
            <!-- colorerCook échappe tout le texte avant d'ajouter ses balises -->
            <pre class="cook" style="margin-top:10px">{@html colorerCook(recette.contenu)}</pre>
          </details>
        {:else if onglet === 'historique'}
          <ul class="liste">
            {#each recette.historique as h, i (h.sha)}
              <li class="carte">
                <div class="rangee">
                  <strong style="flex:1;min-width:0">{h.sujet}</strong>
                  {#if i === 0}<span class="etiquette ok">Version actuelle</span>{/if}
                </div>
                <div class="secondaire">{dateComplete(h.date)} · {h.sha.slice(0, 8)}</div>
                {#if h.corps}<div class="secondaire" style="white-space:pre-wrap">{h.corps}</div>{/if}
                {#if i > 0}
                  <div class="rangee" style="margin-top:8px">
                    <button class="btn petit" onclick={() => voir(h.sha)}
                      >{version?.sha === h.sha ? 'Masquer' : 'Comparer à la version actuelle'}</button
                    >
                    <button class="btn petit" onclick={() => restaurer(h.sha)} disabled={!app.enLigne}>Restaurer</button>
                  </div>
                  {#if version?.sha === h.sha}
                    <div style="margin-top:10px"><Diff avant={recette.contenu} apres={version.contenu} /></div>
                  {/if}
                {/if}
              </li>
            {/each}
          </ul>
        {:else}
          {#if recette.discussions.length === 0}
            <div class="vide">Aucune discussion n'a créé ou modifié cette recette.</div>
          {/if}
          <ul class="liste">
            {#each recette.discussions as d (d.id + d.commit_sha)}
              <li>
                <a class="element" href={'#/discussions/' + d.id}>
                  <div class="titre">{d.titre}</div>
                  <div class="secondaire">{d.type} · {dateComplete(d.traite_le)}</div>
                </a>
              </li>
            {/each}
          </ul>
        {/if}
      {/if}
    </div>
    <button class="btn principal" style="margin:0 14px 12px;flex:none" onclick={discuter} disabled={!app.enLigne || !recette}
      >💬 Discuter de cette recette</button
    >
  {/if}
</div>

{#if menu}
  <div class="voile" onclick={(e) => e.target === e.currentTarget && (menu = false)} role="presentation">
    <div class="feuille" role="dialog" aria-label="Options de la recette">
      <h2>{nom}</h2>
      <button class="btn" onclick={renommer}>✏️ Renommer</button>
      <button class="btn danger" onclick={supprimer}>🗑 Supprimer</button>
      <button class="btn discret" onclick={() => (menu = false)}>Fermer</button>
    </div>
  </div>
{/if}
