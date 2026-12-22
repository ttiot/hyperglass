import { create } from 'zustand';
import { withDev } from '~/util';

/** Query parameter of the members page: `/?view=members`. */
const VIEW = 'members';

interface MembersViewState {
  isOpen: boolean;
  open(): void;
  close(): void;
}

/** Whether the portal's page with its members is shown in place of the form. */
export const useMembersView = create<MembersViewState>()(
  withDev<MembersViewState>(
    set => ({
      isOpen: false,
      open(): void {
        set({ isOpen: true });
      },
      close(): void {
        set({ isOpen: false });
      },
    }),
    'useMembersView',
  ),
);

/** Whether the address is the members page's. */
export function isMembersSearch(search: string): boolean {
  return new URLSearchParams(search).get('view') === VIEW;
}

/** The members page's address on this page's path, or the form's. */
export function membersAddress(open: boolean, pathname: string): string {
  return open ? `${pathname}?view=${VIEW}` : pathname;
}
