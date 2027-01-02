<script>
  import { onMount } from 'svelte';
  import Editeur from '../composants/Editeur.svelte';
  import { api } from '../lib/api.js';
  import { aller } from '../lib/etat.svelte.js';
  import { BROUILLON, COURS, modeleRecette } from '../lib/recette.js';

  let nom = $state('');
  let cours = $state('dessert');
  let existants = $state([]);
  let creation = $state(null); // { chemin, contenu }

  const brouillons = Object.keys(localStorage)
    .filter((cle) => cle.startsWith(BROUILLON))
    .map((cle) => cle.slice(BROUILLON.length));
  const enAttente = $derived(brouillons.filter((b) => !existants.includes(b)));

  const chemin = $derived(`${COURS[cours]}/${nom.trim()}.cook`);
  const interdit = $derived(/[\\/:*?"<>|]/.test(nom) || nom.trim().startsWith('.'));
  const pris = $derived(existants.includes(chemin));

  function commencer(e) {
    e.preventDefault();
    creation = { chemin, contenu: modeleRecette(nom.trim(), cours) };
  }

  function reprendre(b) {
    nom = b
      .split('/')
      .pop()
      .replace(/\.cook$/, '');
    creation = { chemin: b, contenu: '' };
  }

  onMount(async () => {
    const r = await api.get('/api/recettes').catch(() => null);
    existants = r?.categories.flatMap((c) => c.recettes.map((x) => x.chemin)) ?? [];
  });
</script>

<div class="ecran">
  <header class="entete">
    <a class="btn discret icone" href="#/recettes" aria-label="Retour aux recettes">←</a>
    <h1>{creation ? nom.trim() : 'Nouvelle recette'}</h1>
  </header>
  {#if creation}
    <Editeur
      chemin={creation.chemin}
      contenu={creation.contenu}
      empreinte={null}
      surFin={(enregistree) => aller('recettes', enregistree ? creation.chemin : '')}
    />
  {:else}
    <form class="corps" onsubmit={commencer}>
      {#if enAttente.length}
        <section class="carte">
          <h2>Brouillons non enregistrés</h2>
          {#each enAttente as b (b)}<button class="element" type="button" onclick={() => reprendre(b)}>{b}</button>{/each}
        </section>
      {/if}
      <label for="nom">Nom</label>
      <input id="nom" type="text" bind:value={nom} placeholder="Tarte au citron" required style="margin-bottom:12px" />
      <label for="cours">Type de plat</label>
      <select id="cours" bind:value={cours} style="margin-bottom:12px">
        {#each Object.keys(COURS) as c (c)}<option value={c}>{c}</option>{/each}
      </select>
      {#if interdit}<div class="encart danger">Le nom ne peut pas contenir \ / : * ? " &lt; &gt; | ni commencer par un point.</div>
      {:else if pris}<div class="encart danger">Une recette porte déjà ce nom.</div>
      {:else if nom.trim()}<p class="secondaire">Fichier : {chemin}</p>{/if}
      <button class="btn principal" type="submit" disabled={!nom.trim() || interdit || pris}>Commencer</button>
    </form>
  {/if}
</div>
