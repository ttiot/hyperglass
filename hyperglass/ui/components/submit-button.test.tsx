import { act, cleanup, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { FormProvider, useForm } from 'react-hook-form';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { IMPORT_WAIT, renderWithProviders } from '~/__tests__/render';
import { useFormState } from '~/hooks';
import { SubmitButton } from './submit-button';

const Form = (): JSX.Element => (
  <FormProvider {...useForm()}>
    <SubmitButton />
  </FormProvider>
);

/** Answer the DNS queries only once `answer` is called. */
function deferredFetch() {
  let answer: () => void = () => undefined;
  const ready = new Promise<void>(resolve => {
    answer = resolve;
  });
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => {
      await ready;
      return new Response(JSON.stringify({ Question: [{ type: 1 }], Answer: [] }));
    }),
  );
  return () => answer();
}

beforeEach(() => {
  act(() => {
    useFormState.getState().reset();
    useFormState.getState().setFormValue('queryTarget', ['host.example.net']);
    useFormState.setState({ target: { display: 'host.example.net' }, loading: true });
    useFormState.getState().resolvedOpen();
  });
});

afterEach(() => {
  // Unmount first: resetting the open window's state inside `act` blocks later renders.
  cleanup();
  useFormState.getState().reset();
  vi.unstubAllGlobals();
});

describe('hostname resolution', () => {
  it('reports a failure only once both lookups ended', async () => {
    const answer = deferredFetch();
    renderWithProviders(<Form />);
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    expect(screen.queryByText(/Unable to resolve/)).toBeNull();

    answer();

    expect(
      await screen.findByText(/Unable to resolve/, undefined, IMPORT_WAIT),
    ).toBeInTheDocument();
  });

  it('keeps the form when closed', async () => {
    deferredFetch()();
    renderWithProviders(<Form />);

    await userEvent.click(await screen.findByText('Try Again', undefined, IMPORT_WAIT));

    const state = useFormState.getState();
    expect(state.resolvedIsOpen).toBe(false);
    expect(state.loading).toBe(false);
    expect(state.form.queryTarget).toEqual(['host.example.net']);
  });
});
