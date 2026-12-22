import { describe, expect, it } from 'vitest';
import type { DirectiveVariable } from '~/types';
import { isFreeVariable, variableOffers } from './variables';

const base = { id: 'v', name: 'V', required: false, options: [] };
const select: DirectiveVariable = {
  ...base,
  options: [{ name: 'Internet', value: 'inet', description: null }],
};
const port: DirectiveVariable = { ...base, type: 'int', min: 1, max: 65535 };
const text: DirectiveVariable = { ...base, type: 'text' };

describe('isFreeVariable', () => {
  it('is false for a select, with or without a type', () => {
    expect(isFreeVariable(select)).toBe(false);
    expect(isFreeVariable({ ...select, type: 'select' })).toBe(false);
  });

  it('is true for a number and for text', () => {
    expect(isFreeVariable(port)).toBe(true);
    expect(isFreeVariable(text)).toBe(true);
  });
});

describe('variableOffers', () => {
  it('offers only the options of a select', () => {
    expect(variableOffers(select, 'inet')).toBe(true);
    expect(variableOffers(select, 'vpn')).toBe(false);
    expect(variableOffers(select, '')).toBe(false);
  });

  it.each(['1', '443', '65535'])('offers the number %s in range', value => {
    expect(variableOffers(port, value)).toBe(true);
  });

  it.each(['0', '65536', '-1', '', '0443', '+443', '4 43', '443 ', '4e2', '0x1bb', '４４３'])(
    'does not offer %j as a port',
    value => {
      expect(variableOffers(port, value)).toBe(false);
    },
  );

  it('is not negative unless the minimum says so', () => {
    expect(variableOffers({ ...base, type: 'int' }, '0')).toBe(true);
    expect(variableOffers({ ...base, type: 'int' }, '-1')).toBe(false);
    expect(variableOffers({ ...base, type: 'int' }, '-0')).toBe(false);
    expect(variableOffers({ ...base, type: 'int', min: -10, max: null }, '-10')).toBe(true);
    expect(variableOffers({ ...base, type: 'int', min: -10, max: null }, '-11')).toBe(false);
  });

  it('has no upper limit without a maximum', () => {
    expect(variableOffers({ ...base, type: 'int', min: 0, max: null }, '999999')).toBe(true);
  });

  it('offers one word of text, which the server then matches to its pattern', () => {
    expect(variableOffers(text, 'eth0')).toBe(true);
    expect(variableOffers(text, '')).toBe(false);
    expect(variableOffers(text, 'eth0 -c 9')).toBe(false);
    expect(variableOffers(text, 'eth0\nreload')).toBe(false);
    expect(variableOffers(text, '-oProxyCommand=id')).toBe(false);
  });
});
