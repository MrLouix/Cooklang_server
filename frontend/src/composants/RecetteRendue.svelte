<script>
  /** rendu : recette mise en page par l'API (CookCLI), quantités déjà à l'échelle. */
  let { rendu } = $props();

  const INFOS = [
    ['servings', 'Portions'],
    ['time.prep', 'Préparation'],
    ['time.cook', 'Cuisson'],
    ['difficulty', 'Difficulté'],
  ];
  const infos = $derived(INFOS.filter(([cle]) => rendu.metadonnees[cle] != null));
  const source = $derived(rendu.metadonnees.source);
</script>

<div class="rendu">
  {#if infos.length}
    <div class="rangee infos">
      {#each infos as [cle, nom] (cle)}<span class="etiquette">{nom} : {rendu.metadonnees[cle]}</span>{/each}
    </div>
  {/if}
  {#if rendu.metadonnees.description}<p class="secondaire">{rendu.metadonnees.description}</p>{/if}

  {#if rendu.ingredients.length}
    <section class="carte">
      <h2>Ingrédients</h2>
      <ul class="ingredients">
        {#each rendu.ingredients as i}
          <li>
            <span
              >{i.nom}{#if i.note}<span class="secondaire"> ({i.note})</span>{/if}{#if i.optionnel}<span class="secondaire">
                  — facultatif</span
                >{/if}</span
            >
            <strong>{i.quantite}</strong>
          </li>
        {/each}
      </ul>
    </section>
  {/if}

  {#each rendu.sections as section}
    {#if section.nom}<h2 class="section">{section.nom}</h2>{/if}
    {#each section.contenu as bloc}
      {#if bloc.genre === 'note'}
        <p class="note">{bloc.texte}</p>
      {:else}
        <div class="etape">
          <span class="numero" aria-hidden="true">{bloc.numero}</span>
          <p>
            {#each bloc.elements as e}{#if e.genre === 'texte'}{e.texte}{:else if e.genre === 'ingredient'}<span class="c-ing"
                  >{e.texte}{e.quantite ? ` (${e.quantite})` : ''}</span
                >{:else}<span class={e.genre === 'ustensile' ? 'c-ust' : 'c-min'}>{e.texte}</span>{/if}{/each}
          </p>
        </div>
      {/if}
    {/each}
  {/each}

  {#each rendu.commentaires as commentaire}
    <details class="carte">
      <summary>{commentaire.split('\n')[0]}</summary>
      <p class="commentaire">{commentaire.split('\n').slice(1).join('\n')}</p>
    </details>
  {/each}

  {#if /^https?:\/\//.test(source ?? '')}
    <a class="secondaire" href={source} target="_blank" rel="noopener noreferrer">Source : {source}</a>
  {/if}
</div>

<style>
  .infos {
    margin-bottom: 10px;
  }
  .ingredients {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .ingredients li {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    padding: 6px 0;
    border-bottom: 1px solid var(--bord);
  }
  .ingredients li:last-child {
    border-bottom: 0;
  }
  .ingredients strong {
    white-space: nowrap;
  }
  .section {
    margin: 18px 0 8px;
  }
  .etape {
    display: flex;
    gap: 10px;
    margin-bottom: 10px;
  }
  .etape p {
    margin: 0;
    min-width: 0;
  }
  .numero {
    flex: none;
    width: 26px;
    height: 26px;
    border-radius: 50%;
    background: var(--accent-doux);
    color: var(--accent);
    font-size: 0.85rem;
    font-weight: 650;
    display: grid;
    place-items: center;
  }
  .note {
    margin: 0 0 10px;
    padding-left: 12px;
    border-left: 3px solid var(--bord);
    color: var(--texte-2);
  }
  .commentaire {
    margin: 8px 0 0;
    white-space: pre-line;
    font-size: 0.9rem;
  }
  summary {
    cursor: pointer;
    font-weight: 600;
  }
  a {
    word-break: break-all;
  }
</style>
