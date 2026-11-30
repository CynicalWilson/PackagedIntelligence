# Security policy

## Reporting a vulnerability

Please report security problems privately, by email to **[cynicalwilson13@gmail.com](mailto:cynicalwilson13@gmail.com)** or through GitHub's
**Security → Report a vulnerability** on this repository. Do not open a public issue.

You will get an acknowledgement within a week. Fixes are released as a new patch version and noted in
`CHANGELOG.md`.

## Supported versions

Only the latest release gets security fixes while the project is in 0.x.

## Security model (what pi-host does and does not protect)

- pi-host and `llama-server` listen on `127.0.0.1` only, on a random port, and every request needs a random
  bearer token. The token is stored in the user's profile (`%LOCALAPPDATA%\PackagedIntelligence`), so any program
  running as the same Windows user can read it and use the model. This protects against other users and the
  network, not against other software of the same user.
- Bundle files are checked against sizes and SHA-256 hashes in the bundle's own `package.json`. This catches
  corruption, not tampering: whoever ships a bundle controls its manifest.
- The shared store is upgraded by the bundle with the highest `package_version`. **Bundles are not signed yet**,
  so a faulty or tampered bundle from any app can replace pi-host and the runtime used by every PackagedIntelligence
  app of that user. Until signed manifests exist, only share the host between apps whose bundles you trust.
- The only network access is model download by `pi-host fetch` (HTTPS, hash-verified). There is no telemetry.

Reports about any of the above, and ideas for signing bundles, are welcome.
