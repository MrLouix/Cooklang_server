import { describe, expect, it } from 'vitest';
import { modeleRecette } from './recette.js';

describe('modeleRecette', () => {
  it('remplit le front matter', () => {
    expect(modeleRecette('Pâte à choux', 'dessert')).toContain('title: Pâte à choux\nlocale: fr\nservings: 4\ncourse: dessert\n');
  });

  it('cite un titre que YAML lirait mal', () => {
    expect(modeleRecette('Brioche: version 2', 'dessert')).toContain('title: "Brioche: version 2"');
    expect(modeleRecette('4 quarts', 'dessert')).toContain('title: "4 quarts"');
  });
});
