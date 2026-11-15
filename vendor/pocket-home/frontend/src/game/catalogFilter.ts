import { collectionOf, type Collection } from './collections';

export type CatalogFilter = {
  /** A room, or null for all of them. */
  collection: Collection | null;
  query: string;
  favouritesOnly: boolean;
};
export const NO_FILTER: CatalogFilter = { collection: null, query: '', favouritesOnly: false };

export const filterActive = (filter: CatalogFilter) =>
  filter.collection !== null || filter.query.trim() !== '' || filter.favouritesOnly;

/** Keeps the pieces that match every part of the filter, in their original order. */
export function filterPieces<T extends { key: string; name: string }>(
  pieces: readonly T[],
  filter: CatalogFilter,
  favourites: ReadonlySet<string>,
): T[] {
  const query = filter.query.trim().toLowerCase();
  return pieces.filter(
    (piece) =>
      (filter.collection === null || collectionOf(piece.key) === filter.collection) &&
      (!filter.favouritesOnly || favourites.has(piece.key)) &&
      (query === '' || piece.name.toLowerCase().includes(query)),
  );
}
