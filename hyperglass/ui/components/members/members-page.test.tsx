import { act, cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { makeMember, membersFetch } from '~/__tests__/members';
import { IMPORT_WAIT, makeConfig, renderWithProviders } from '~/__tests__/render';
import { Layout } from '~/components';
import { MembersProvider } from '~/context';
import { useMembersView } from '~/hooks';
import Index from '../../pages/index';

import type { Member } from '~/types';

vi.mock('~/components/looking-glass-form', () => ({
  LookingGlassForm: () => <form aria-label="looking glass form" />,
}));

const config = makeConfig({
  members: { enable: true, keepalive: 30 },
  web: { text: { membersTitle: 'Socles' } },
});

function renderPortal(members: Member[], status = 200) {
  vi.stubGlobal(
    'fetch',
    status === 200
      ? membersFetch(() => ({ members }))
      : async () => new Response('', { status, statusText: 'Error' }),
  );
  window.scrollTo = vi.fn() as never;
  return renderWithProviders(
    <MembersProvider>
      <Layout>
        <Index />
      </Layout>
    </MembersProvider>,
    { config },
  );
}

afterEach(() => {
  cleanup();
  act(() => useMembersView.getState().close());
  window.history.replaceState(null, '', '/');
  vi.unstubAllGlobals();
});

describe('members page', () => {
  it('opens from the form, at an address of its own, and Back closes it', async () => {
    renderPortal([makeMember('rmp'), makeMember('crs', { state: 'down' })]);
    const open = await screen.findByRole(
      'button',
      { name: 'Socles (1 of 2 available)' },
      IMPORT_WAIT,
    );
    await userEvent.click(open);
    expect(await screen.findByRole('heading', { name: 'Socles' }, IMPORT_WAIT)).toHaveFocus();
    expect(window.location.search).toBe('?view=members');
    expect(screen.queryByRole('form', { name: 'looking glass form' })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Back' }));
    expect(
      await screen.findByRole('form', { name: 'looking glass form' }, IMPORT_WAIT),
    ).toBeInTheDocument();
    expect(window.location.search).toBe('');
  });

  it('opens from its address, and Back shows the form', async () => {
    window.history.replaceState(null, '', '/?view=members');
    renderPortal([makeMember('rmp')]);
    await userEvent.click(await screen.findByRole('button', { name: 'Back' }, IMPORT_WAIT));
    expect(
      await screen.findByRole('form', { name: 'looking glass form' }, IMPORT_WAIT),
    ).toBeInTheDocument();
    expect(window.location.search).toBe('');
  });

  it('shows the state of each member', async () => {
    window.history.replaceState(null, '', '/?view=members');
    renderPortal([
      makeMember('rmp', { logos: ['light'] }),
      makeMember('crs', { state: 'maintenance', maintenance: 'Router upgrade' }),
      makeMember('ocp', { state: 'degraded' }),
      makeMember('data', { state: 'down' }),
    ]);
    const rmp = await screen.findByRole('article', { name: 'RMP' }, IMPORT_WAIT);
    expect(within(rmp).getByText('Available')).toBeInTheDocument();
    expect(within(rmp).getByText('RMP Paris')).toBeInTheDocument();
    expect(within(rmp).getByText('Socle RMP · AS65000')).toBeInTheDocument();
    expect(within(rmp).getByRole('link')).toHaveAttribute('href', 'http://rmp.example/');
    expect(rmp.querySelector('img')).toHaveAttribute('src', '/api/members/rmp/logo/light');
    expect(within(rmp).queryByText('Last seen')).not.toBeInTheDocument();
    const crs = screen.getByRole('article', { name: 'CRS' });
    expect(within(crs).getByText('Router upgrade')).toBeInTheDocument();
    expect(within(screen.getByRole('article', { name: 'OCP' })).getByText('Unreachable'));
    expect(within(screen.getByRole('article', { name: 'DATA' })).getByText('Last seen'));
  });

  it('says when there is no member, and when they could not be read', async () => {
    window.history.replaceState(null, '', '/?view=members');
    const { unmount } = renderPortal([]);
    expect(
      await screen.findByText('No network is registered yet.', {}, IMPORT_WAIT),
    ).toBeInTheDocument();
    unmount();
    renderPortal([], 500);
    await waitFor(
      () => expect(screen.getByText(/could not be loaded/)).toBeInTheDocument(),
      IMPORT_WAIT,
    );
  });
});
