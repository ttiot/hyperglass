import { AnimatePresence } from 'motion/react';
import dynamic from 'next/dynamic';
import { useEffect } from 'react';
import { Else, If, Then } from 'react-if';
import { useConfig, useMembersReady } from '~/context';
import { Loading } from '~/elements';
import {
  isMembersSearch,
  shareParam,
  useHistoryView,
  useMembersView,
  useShareView,
  useView,
} from '~/hooks';

import type { NextPage } from 'next';

const LookingGlassForm = dynamic<Dict>(
  () => import('~/components/looking-glass-form').then(i => i.LookingGlassForm),
  {
    loading: Loading,
  },
);

const Results = dynamic<Dict>(() => import('~/components/results').then(i => i.Results), {
  loading: Loading,
});

// Query history is in this browser's storage only: render it on the client only, so the
// prerendered page never has markup that hydration would have to replace.
const RecentQueries = dynamic<Dict>(
  () => import('~/components/history').then(i => i.RecentQueries),
  { ssr: false },
);

// The share links created in this browser are in its storage only, like the history.
const SavedShares = dynamic<Dict>(() => import('~/components/share').then(i => i.SavedShares), {
  ssr: false,
});

const HistoryResults = dynamic<Dict>(
  () => import('~/components/history').then(i => i.HistoryResults),
  { ssr: false, loading: Loading },
);

// A shared result comes from the address, which the prerendered page doesn't have.
const SharedResult = dynamic<Dict>(() => import('~/components/share').then(i => i.SharedResult), {
  ssr: false,
  loading: Loading,
});

// A portal's members.
const MembersPage = dynamic<Dict>(() => import('~/components/members').then(i => i.MembersPage), {
  loading: Loading,
});

const MembersButton = dynamic<Dict>(
  () => import('~/components/members').then(i => i.MembersButton),
  { ssr: false },
);

const MemberLookup = dynamic<Dict>(() => import('~/components/members').then(i => i.MemberLookup), {
  ssr: false,
});

const Index: NextPage = () => {
  const view = useView();
  const historyOpen = useHistoryView(s => s.openId !== null);
  const shareOpen = useShareView(s => s.id !== null);

  const { members } = useConfig();
  const membersReady = useMembersReady();
  const membersOpen = useMembersView(s => s.isOpen);

  // A share link (`/?share=<id>`) shows its result in place of the form. Read once the
  // page has mounted, so hydration renders what the prerendered page has; the form
  // ignores its prefill parameters while `share` is in the address.
  useEffect(() => {
    const id = shareParam(window.location.search);
    if (id !== null) {
      useShareView.getState().open(id);
    } else if (members.enable && isMembersSearch(window.location.search)) {
      useMembersView.getState().open();
    }
  }, [members.enable]);

  // The form checks a link's locations when it mounts: they must all be known by then.
  const landing = membersReady ? (
    <>
      {members.enable && <MembersButton />}
      {members.enable && <MemberLookup />}
      <AnimatePresence>
        <LookingGlassForm />
      </AnimatePresence>
      <RecentQueries />
      <SavedShares />
    </>
  ) : (
    <Loading />
  );

  return (
    <If condition={shareOpen}>
      <Then>
        <SharedResult />
      </Then>
      <Else>
        <If condition={view === 'results'}>
          <Then>
            <Results />
          </Then>
          <Else>
            <If condition={historyOpen}>
              <Then>
                <HistoryResults />
              </Then>
              <Else>{members.enable && membersOpen ? <MembersPage /> : landing}</Else>
            </If>
          </Else>
        </If>
      </Else>
    </If>
  );
};

export default Index;
