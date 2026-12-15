@../phosh-toolkit/agents/core.md
@../phosh-toolkit/agents/gtk-app.md

# Reperio (Find My Device)

Find, ring and lock a lost Phosh phone, compatible with the
[FMD](docs/fmd-project.md) server. App id `de.nexumia.Reperio`.

- Knowledge: [docs/index.md](docs/index.md). Read
  [docs/overview.md](docs/overview.md) first.
- The FMD wire formats are fixed by upstream: never change a context
  string, key size or JSON field without the upstream source that
  says so ([protocol](docs/fmd-server-protocol.md),
  [API](docs/fmd-server-api.md)).
- No FMD code is copied; Reperio implements the published protocol
  ([backend reuse](docs/fmd-backend-reuse.md#licence)).
- Never log or report passphrases, keys, access tokens or locations.
