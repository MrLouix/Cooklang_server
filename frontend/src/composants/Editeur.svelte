<script>
  import { onMount } from 'svelte';
  import { api, cheminRecette } from '../lib/api.js';
  import { app, notifier, tenter } from '../lib/etat.svelte.js';
  import { BROUILLON } from '../lib/recette.js';
  import Diff from './Diff.svelte';
  import RecetteRendue from './RecetteRendue.svelte';

  /** empreinte : version du fichier ouverte, null pour une nouvelle recette. surFin(enregistree). */
  let { chemin, contenu, empreinte, surFin } = $props();

  // Le brouillon part du fichier ouvert, puis vit sa vie : seules les valeurs initiales comptent.
  // svelte-ignore state_referenced_locally
  const CLE = BROUILLON + chemin;
  const brouillon = lireBrouillon();
  // svelte-ignore state_referenced_locally
  let texte = $state(brouillon?.texte ?? contenu);
  // svelte-ignore state_referenced_locally
  let base = $state(brouillon ? brouillon.empreinte : empreinte);
  let repris = $state(Boolean(brouillon));
  let vue = $state('texte');
  let verif = $state(null);
  let occupe = $state('');
  let blocage = $state(null); // { code, message, erreurs?, alertes?, original? }
  let instruction = $state('');
  let retouche = $state(null); // { avant, resume }
  let zone = $state();
  let numero = 0;

  const modifie = $derived(texte !== contenu);
  const INSERTIONS = [
    ['@', 'Ingrédient', '@', '{%g}', 'ingrédient'],
    ['#', 'Ustensile', '#', '{}', 'ustensile'],
    ['~', 'Minuteur', '~', '{10%minutes}', 'cuisson'],
    ['==', 'Section', '\n== ', ' ==\n\n', 'Section'],
    ['>', 'Note', '\n> ', '\n', 'Note'],
  ];

  function lireBrouillon() {
    try {
      const b = JSON.parse(localStorage.getItem(CLE));
      return b && b.texte !== contenu ? b : null;
    } catch {
      return null;
    }
  }

  // Un brouillon survit à un changement d'écran ou à la fermeture de l'appli.
  $effect(() => {
    try {
      if (modifie) localStorage.setItem(CLE, JSON.stringify({ texte, empreinte: base }));
      else localStorage.removeItem(CLE);
    } catch {
      /* stockage plein ou refusé : l'éditeur fonctionne sans brouillon */
    }
  });

  $effect(() => {
    const corps = { contenu: texte };
    if (!app.enLigne) return;
    const minuteur = setTimeout(async () => {
      const mien = ++numero;
      const r = await api.post('/api/edition/verifier', corps).catch(() => null);
      if (mien === numero) verif = r;
    }, 350);
    return () => clearTimeout(minuteur);
  });

  onMount(() => {
    const avertir = (e) => modifie && e.preventDefault();
    window.addEventListener('beforeunload', avertir);
    return () => window.removeEventListener('beforeunload', avertir);
  });

  /** Entoure la sélection (ou un nom par défaut) avec la syntaxe Cooklang. */
  function inserer([, , avant, apres, defaut]) {
    const { selectionStart: debut, selectionEnd: fin } = zone;
    const nom = texte.slice(debut, fin) || defaut;
    zone.setRangeText(avant + nom + apres, debut, fin, 'end');
    texte = zone.value;
    zone.focus();
    const quantite = apres.startsWith('{%');
    const position = debut + avant.length + (quantite ? nom.length + 1 : 0);
    zone.setSelectionRange(position, quantite ? position : position + nom.length);
  }

  async function ranger() {
    const r = await tenter(() => api.post('/api/edition/ranger', { contenu: texte }));
    if (!r) return;
    notifier(r.contenu === texte ? 'Rien à remettre en forme.' : 'Mise en page remise au propre.');
    texte = r.contenu;
  }

  async function demander(e) {
    e.preventDefault();
    if (!instruction.trim()) return;
    occupe = 'retouche';
    const avant = texte;
    const r = await tenter(() => api.post('/api/edition/retoucher', { contenu: avant, instruction: instruction.trim() }));
    occupe = '';
    if (!r) return;
    retouche = { avant, resume: r.resume };
    texte = r.contenu;
    instruction = '';
  }

  function annulerRetouche() {
    texte = retouche.avant;
    retouche = null;
  }

  async function enregistrer(params) {
    occupe = 'enregistrement';
    try {
      await api.put(`/api/recettes/${cheminRecette(chemin)}`, { contenu: texte, empreinte: base }, params);
      localStorage.removeItem(CLE);
      notifier('Enregistré.');
      surFin(true);
    } catch (erreur) {
      if (erreur.corps?.code) blocage = erreur.corps;
      else notifier(app.enLigne ? erreur.message : 'Hors connexion.', 'erreur');
    } finally {
      occupe = '';
    }
  }

  function abandonner() {
    if (modifie && !confirm('Abandonner les modifications ?')) return;
    localStorage.removeItem(CLE);
    surFin(false);
  }

  function reprendreFichier() {
    texte = contenu;
    base = empreinte;
    repris = false;
  }

  function raccourci(e) {
    if ((e.ctrlKey || e.metaKey) && e.key === 's') {
      e.preventDefault();
      if (!occupe && app.enLigne) enregistrer();
    }
  }
</script>

<svelte:window onkeydown={raccourci} />

<div class="corps">
  <div class="secondaire" style="margin-bottom:10px">{chemin}</div>
  {#if repris}
    <div class="encart alerte">
      Brouillon non enregistré repris.
      <button class="btn petit" onclick={reprendreFichier}>Ignorer le brouillon</button>
    </div>
  {/if}

  {#if retouche}
    <section class="carte" aria-label="Retouche proposée">
      <h2>Retouche de Claude</h2>
      {#if retouche.resume}<p>{retouche.resume}</p>{/if}
      <Diff avant={retouche.avant} apres={texte} />
      <div class="rangee" style="margin-top:10px">
        <button class="btn principal" onclick={() => (retouche = null)}>Garder</button>
        <button class="btn" onclick={annulerRetouche}>Annuler la retouche</button>
      </div>
      <p class="secondaire" style="margin-bottom:0">Rien n'est écrit tant que tu n'enregistres pas.</p>
    </section>
  {:else}
    <div class="onglets" role="tablist">
      <button class:actif={vue === 'texte'} onclick={() => (vue = 'texte')}>Texte</button>
      <button class:actif={vue === 'apercu'} onclick={() => (vue = 'apercu')}>Aperçu</button>
      <button class:actif={vue === 'diff'} onclick={() => (vue = 'diff')}>Différences</button>
    </div>

    {#if vue === 'texte'}
      <div class="rangee outils">
        {#each INSERTIONS as insertion (insertion[0])}
          <button class="btn petit" onclick={() => inserer(insertion)} title={insertion[1]} aria-label={`Insérer : ${insertion[1]}`}
            >{insertion[0]}</button
          >
        {/each}
        <button class="btn petit pousser" onclick={ranger} disabled={!app.enLigne || Boolean(occupe)}>Mettre au propre</button>
      </div>
      <textarea
        class="code"
        bind:this={zone}
        bind:value={texte}
        readonly={occupe === 'retouche'}
        aria-label="Recette Cooklang"
        spellcheck="false"
        autocapitalize="off"></textarea>
    {:else if vue === 'diff'}
      {#if modifie}<Diff avant={contenu} apres={texte} />{:else}<div class="vide">Aucune modification.</div>{/if}
    {:else if verif?.rendu}
      <RecetteRendue rendu={verif.rendu} />
    {:else}
      <div class="vide">Aperçu indisponible : la recette n'est pas lisible.</div>
    {/if}

    {#if verif}
      {#if verif.erreurs.length}
        <div class="encart danger" role="status">
          <ul>
            {#each verif.erreurs as e}<li>{e}</li>{/each}
          </ul>
        </div>
      {/if}
      {#if verif.avertissements.length}
        <div class="encart alerte" role="status">
          <ul>
            {#each verif.avertissements as a}<li>{a}</li>{/each}
          </ul>
        </div>
      {/if}
      {#if verif.valide && !verif.avertissements.length}<div class="secondaire" role="status">✓ Syntaxe Cooklang valide</div>{/if}
    {/if}

    <form class="rangee demande" onsubmit={demander}>
      <input
        type="text"
        bind:value={instruction}
        placeholder="Demander à Claude : « moins 20 % de sucre »"
        aria-label="Demande de retouche à Claude"
        disabled={occupe === 'retouche'}
      />
      <button class="btn" type="submit" disabled={Boolean(occupe) || !app.enLigne || !instruction.trim()}
        >{occupe === 'retouche' ? 'En cours…' : 'Retoucher'}</button
      >
    </form>
  {/if}

  {#if blocage}
    <div class="encart danger" role="alert">
      <strong>{blocage.message}</strong>
      <ul>
        {#each blocage.erreurs ?? [] as e}<li>{e}</li>{/each}
        {#each blocage.alertes ?? [] as a}<li>{a.ingredient} — {a.exclusion}</li>{/each}
      </ul>
      {#if blocage.code === 'exclusions'}
        <button class="btn petit danger" disabled={Boolean(occupe)} onclick={() => enregistrer({ confirmer_exclusions: true })}
          >Enregistrer quand même</button
        >
      {:else if blocage.code === 'fichier_modifie'}
        <Diff avant={blocage.original} apres={texte} />
        <button
          class="btn petit danger"
          style="margin-top:8px"
          disabled={Boolean(occupe)}
          onclick={() => enregistrer({ forcer: true, confirmer_exclusions: true })}>Remplacer la version actuelle</button
        >
      {/if}
    </div>
  {/if}
</div>

<div class="rangee barre">
  <button class="btn" onclick={abandonner} disabled={Boolean(occupe)}>Annuler</button>
  <button
    class="btn principal"
    onclick={() => enregistrer()}
    disabled={Boolean(occupe) || Boolean(retouche) || !app.enLigne || verif?.valide === false || (!modifie && empreinte !== null)}
    >{occupe === 'enregistrement' ? 'Enregistrement…' : 'Enregistrer'}</button
  >
</div>

<style>
  .outils {
    margin-bottom: 8px;
    gap: 6px;
  }
  .outils .btn:not(.pousser) {
    min-width: 40px;
    font-family: ui-monospace, Menlo, Consolas, monospace;
  }
  textarea.code {
    min-height: 46dvh;
    font-size: 16px; /* en dessous, iOS zoome à la saisie */
  }
  .demande {
    flex-wrap: nowrap;
    margin-top: 12px;
  }
  .barre {
    flex: none;
    flex-wrap: nowrap;
    padding: 10px 14px;
    border-top: 1px solid var(--bord);
  }
  .barre .principal {
    flex: 1;
  }
</style>
