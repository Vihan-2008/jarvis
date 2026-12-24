/** The code a computer shows: which computer (its public key) and a word that works once. */
export type PairCode = { computer: string; code: string };

/** Reads what was scanned, pasted or opened: the page's address, the app's own link, or just the two parts. */
export function readPairCode(text: string): PairCode | null {
  const found = /(?:^|[#=/])([0-9a-f]{64})\.([0-9a-f]{32})$/i.exec(text.trim());
  return found ? { computer: found[1].toLowerCase(), code: found[2].toLowerCase() } : null;
}
