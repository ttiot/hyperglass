import { describe, expect, it } from 'vitest';
import { contains, parsePrefix } from './ip';

import type { Prefix } from './ip';

describe('parsePrefix', () => {
  it('reads addresses and prefixes', () => {
    expect(parsePrefix(' 10.0.0.1 ')).toEqual({ version: 4, bits: 0x0a000001n, length: 32 });
    expect(parsePrefix('10.0.0.0/8')?.length).toBe(8);
    expect(parsePrefix('::1')).toEqual({ version: 6, bits: 1n, length: 128 });
    expect(parsePrefix('::/0')).toEqual({ version: 6, bits: 0n, length: 0 });
    expect(parsePrefix('1:2:3:4:5:6:7:8')?.bits).toBe(0x00010002000300040005000600070008n);
  });

  it.each([
    '',
    'host.example',
    '10.0.0',
    '10.0.0.256',
    '10.0.0.0/33',
    '1::2::3',
    '1:2:3',
    'g::',
    '::/129',
  ])('refuses %j', text => {
    expect(parsePrefix(text)).toBeNull();
  });
});

describe('contains', () => {
  it.each([
    ['10.0.0.0/8', '10.1.2.3', true],
    ['10.0.0.0/8', '10.0.0.0/8', true],
    ['10.0.0.0/16', '10.0.0.0/8', false],
    ['10.0.0.0/8', '11.0.0.1', false],
    ['0.0.0.0/0', '::1', false],
    ['2001:db8::/32', '2001:db8:1::/48', true],
    ['2001:db8::/32', '2001:db9::1', false],
  ])('%s and %s: %s', (outer, inner, expected) => {
    expect(contains(parsePrefix(outer) as Prefix, parsePrefix(inner) as Prefix)).toBe(expected);
  });
});
