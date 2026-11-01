/** Readable text colour (dark ink or white) for a "#rrggbb" background. */
export function inkFor(hex: string): string {
  const n = parseInt(hex.replace('#', ''), 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  return 0.299 * r + 0.587 * g + 0.114 * b > 150 ? '#2A2145' : '#ffffff';
}
