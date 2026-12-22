/** An IP prefix: its first address as a number, and its length. An address has the full length. */
export interface Prefix {
  version: 4 | 6;
  bits: bigint;
  length: number;
}

function parseV4(text: string): bigint | null {
  const parts = text.split('.');
  if (parts.length !== 4 || !parts.every(part => /^\d{1,3}$/.test(part) && Number(part) <= 255)) {
    return null;
  }
  return parts.reduce((bits, part) => (bits << 8n) | BigInt(part), 0n);
}

function parseV6(text: string): bigint | null {
  const halves = text.split('::');
  if (halves.length > 2) {
    return null;
  }
  const [head, tail = []] = halves.map(half => (half === '' ? [] : half.split(':')));
  const missing = 8 - head.length - tail.length;
  if (halves.length === 2 ? missing < 1 : missing !== 0) {
    return null;
  }
  const groups = [...head, ...Array<string>(missing).fill('0'), ...tail];
  if (!groups.every(group => /^[\da-f]{1,4}$/i.test(group))) {
    return null;
  }
  return groups.reduce((bits, group) => (bits << 16n) | BigInt(`0x${group}`), 0n);
}

/** Read an address or a prefix. `null` for anything else, such as a hostname. */
export function parsePrefix(text: string): Prefix | null {
  const match = /^([^/]+)(?:\/(\d{1,3}))?$/.exec(text.trim());
  if (match === null) {
    return null;
  }
  const version = match[1].includes(':') ? 6 : 4;
  const bits = version === 6 ? parseV6(match[1]) : parseV4(match[1]);
  const full = version === 6 ? 128 : 32;
  const length = match[2] === undefined ? full : Number(match[2]);
  return bits === null || length > full ? null : { version, bits, length };
}

/** Whether `inner` is part of `outer`. */
export function contains(outer: Prefix, inner: Prefix): boolean {
  if (outer.version !== inner.version || outer.length > inner.length) {
    return false;
  }
  const host = BigInt((outer.version === 6 ? 128 : 32) - outer.length);
  return outer.bits >> host === inner.bits >> host;
}
