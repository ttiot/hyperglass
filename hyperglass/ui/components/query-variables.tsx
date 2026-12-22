import { Input } from '@chakra-ui/react';
import { useFormContext } from 'react-hook-form';
import { Select } from '~/components';
import type { SelectOnChange } from '~/components/select';
import { isSingleValue } from '~/components/select';
import { useFormState } from '~/hooks';
import type { DirectiveVariable, SingleOption } from '~/types';
import { isFreeVariable } from '~/util';
import { inputStyle } from './query-target';

interface QueryVariableProps {
  variable: DirectiveVariable;
  onChange(id: string, value: string | null): void;
}

/**
 * What to type, shown while the field is empty: the configured description, or the range of
 * a number variable, such as `1 – 65535`.
 */
function valueHint(variable: DirectiveVariable): string | undefined {
  if (variable.description) {
    return variable.description;
  }
  if (variable.type !== 'int') {
    return undefined;
  }
  const min = variable.min ?? 0;
  return variable.max == null ? `≥ ${min}` : `${min} – ${variable.max}`;
}

export const QueryVariable = (props: QueryVariableProps): JSX.Element => {
  const { variable, onChange } = props;
  const {
    formState: { errors },
  } = useFormContext();
  const selected = useFormState(s => s.form.queryVariables[variable.id] ?? null);

  if (isFreeVariable(variable)) {
    // The user types the value. An empty field is no value, as a cleared select is.
    return (
      <Input
        {...inputStyle}
        size="lg"
        // The field's label is for this ID.
        id={variable.id}
        name={`queryVariables.${variable.id}`}
        value={selected ?? ''}
        // A text input with a numeric keypad: a number input accepts `1e3` and steps
        // on scroll. The iOS keypad has no minus key, so not for a negative range.
        inputMode={variable.type === 'int' && (variable.min ?? 0) >= 0 ? 'numeric' : 'text'}
        autoComplete="off"
        autoCapitalize="off"
        spellCheck={false}
        placeholder={valueHint(variable)}
        aria-required={variable.required}
        // The form reports a missing or invalid value under the variable's ID.
        aria-invalid={variable.id in errors}
        onChange={e => onChange(variable.id, e.target.value === '' ? null : e.target.value)}
      />
    );
  }

  const options: SingleOption[] = variable.options.map(o => ({ value: o.value, label: o.name }));
  const value = options.find(o => o.value === selected) ?? null;

  const handleChange: SelectOnChange<SingleOption> = e => {
    onChange(variable.id, isSingleValue(e) ? e.value : null);
  };

  return (
    <Select<SingleOption, false>
      name={`queryVariables.${variable.id}`}
      // The field's label is for this ID, which names the combobox.
      inputId={variable.id}
      options={options}
      value={value}
      isClearable={!variable.required}
      onChange={handleChange}
      // The form reports a missing required value under the variable's ID.
      isError={variable.id in errors}
    />
  );
};
