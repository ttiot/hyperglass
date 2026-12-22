"""Portal: one Hyperglass instance that queries others, its members.

- `registry`: the members a portal knows, in SQLite.
- `portal`: the portal's side: checks its members and relays queries to them.
- `member`: a member's side: registers with its portal and describes what it offers.
- `periodic`: runs a task in one worker at a time.
"""
