# Agent instructions

This repository installs a cloud Android phone in four parts, in this order,
plus an optional fifth:

| Part | Read first |
|---|---|
| `01-server-system-setup/` | its `AGENTS.md` |
| `02-wireguard-server/` | its `AGENTS.md` |
| `03-android-emulator/` | its `AGENTS.md` |
| `04-cloud-phone-app/` | its `AGENTS.md` |
| `05-plugins/` (optional) | its `AGENTS.md` |

Each part's `AGENTS.md` is the installation procedure; development and
reference docs are linked from there. Execution model and safety rules:
`docs/METHOD.md`.

## Changing this repository

- Never commit passwords, private keys, tokens, signed URLs, host addresses,
  personal names or e-mail addresses, transcripts, or claims about a server's
  current state.
- Checks stay read-only and deterministic; Apply stays idempotent. A behaviour
  change updates the part's `scripts/verify.sh` in the same commit.
- One source of truth: runbooks call the part's scripts instead of copying
  their commands; the release tarball has the repository's layout.
- After a production deployment, the deploying agent sends an ntfy message
  explicitly identified as **Agent Codex — déploiement**, not as Cloud Phone
  or the plugin. Include the version, shipped changes and actual verification
  outcome; distinguish deployed code from unverified gameplay. Report failure
  truthfully. Use the existing notification configuration without exposing its
  private topic or changing subscription settings.
  Use authenticated `POST /api/v1/notify/deployment` with `version`, `changes`
  and `verification` strings so deployment notices share the central delivery
  queue, deduplication and backoff; do not post directly to ntfy.
- Agent questions and progress reports for this project go on the Cloud
  Phone ntfy topic (the server's notification configuration), never on
  another project's topic (TowerReFall, Hyperboop).
- After changing the video frontend or reconnect path, validate the published
  page through its configured user-facing origin, including HTTPS when used.
  In real Firefox and Chromium, require advancing decoded frames and media
  time before and after Retry, plus accessible Options without a stream.
  API/service health alone is not video acceptance. Record any untested path.
- Before committing:

```sh
git diff --check
shellcheck -x -P SCRIPTDIR */scripts/*.sh packaging/*.sh lib/common.sh */files/libexec/*
packaging/build-release.sh          # when parts 03–05 or packaging changed
```
