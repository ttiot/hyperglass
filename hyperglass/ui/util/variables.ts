import type { DirectiveVariable } from '~/types';

// A whole number in the one spelling the server accepts: ASCII digits, no leading zeros,
// no `-0`.
const INTEGER = /^(?:0|-?[1-9][0-9]{0,17})$/;

/** Whether the user types a variable's value, instead of picking it from a list. */
export function isFreeVariable(variable: DirectiveVariable): boolean {
  return variable.type === 'int' || variable.type === 'text';
}

/**
 * Whether `value` can be a value of `variable`, as far as the UI can tell.
 *
 * A select offers its options and a number has a range. A text variable is one word, and
 * the server alone knows its pattern, so the server has the last word on it.
 */
export function variableOffers(variable: DirectiveVariable, value: string): boolean {
  if (variable.type === 'int') {
    if (!INTEGER.test(value)) {
      return false;
    }
    const number = Number(value);
    const min = variable.min ?? 0;
    return number >= min && (variable.max == null || number <= variable.max);
  }
  if (variable.type === 'text') {
    return value.length > 0 && !/\s/.test(value) && !value.startsWith('-');
  }
  return variable.options.some(option => option.value === value);
}
