{% raw %}
---
name: car-team-admin
description: Configure CAR collaboration membership, device trust, worker sharing, and shared-skill publication within the user's authorized administrative scope. Use for enrollment or grants, rather than ordinary peer messaging.
---

# Administer CAR collaboration

Discover the deployed contract with `car capabilities --json` before changing
configuration. Use CAR's existing host/operator CLI or package client for the
operation; a coding assistant's peer-message tool is not an administration API.

Keep four decisions separate:

- Discovery locates a device or peer. An mDNS advertisement does not establish trust.
- Membership identifies a user in an organization. It does not volunteer a machine.
- Device enrollment establishes the device's verified identity and context.
- Worker consent grants bounded execution for specified repositories and capacity.

Use `car fleet status`, `car fleet enroll --help`, and `car fleet revoke --help`
for the existing personal fleet workflow. Personal fleet membership is not proof
of support for another user's organization worker. Consult the running daemon's
capability catalog for organization operations; if the required admission is
unavailable, report the missing contract without changing to a personal route.

Within authorized scope, prepare a concrete grant naming account/authority,
organization, device, repositories, capabilities, expiry, and budgets supported
by that contract. Preserve the identity of existing work when defaults change.
Report effective grants and observed receipts, rather than treating a saved
setting as proof a worker accepted a task. Membership revocation and worker
revocation are separate lifecycle operations.

For Lattice connections between colleagues, an org admin attests each member's CAR
key once per device with `car lattice org attest` after the member states its
fingerprint through another channel; `car lattice org status` lists pending CARs
without fingerprints. Attestation establishes identity only. It cannot create,
accept, or widen a connection. An org policy (`car lattice org policy`) can only
narrow connections, and revocation (`car lattice org revoke`) ends that member's
org-verified connections. Both require org-scope sync and a granter key; report
when either is missing instead of falling back to fingerprint invites.

To start an org's org scope, an Owner or Admin runs `car lattice org create
--org <org>`: it makes their login-derived key (from their sync passphrase) a
granter and prints the enrollment code and fingerprint. Keep at least two key
holders: the second admin runs `car lattice org granter-key --org <org>`, reads
the key's fingerprint to the first another way, and the first runs `car
lattice org add-granter --org <org> <key>` (`remove-granter` never removes the
last one). Each change prints a new code that every member joins again. These
commands need no running daemon and never print the passphrase or a seed.

To give a new member's CAR the org's granter keys, run `car lattice org
enroll-code` and pass the member the code; read them its fingerprint through
another channel, and have them run `car lattice org join <code> --fingerprint
<fingerprint>`. Each member then reads you the `org_key_fingerprint` from their
`car lattice org status --org <org>`, and you run `car lattice org grant --org
<org> --confirm <account>:<fingerprint>` (repeatable): it wraps the org key for
those members, members whose CAR you already attested (`org_key_pins`), and
yourself, and a fingerprint that does not match the key the directory
publishes refuses the whole grant as possible poisoning. Granted members
restart their daemon; only then can their CAR announce itself for
attestation. A later round for new members uses `--epoch <n+1>`; `--rekey`
replaces an epoch on purpose.

For shared procedures, publish an explicit candidate with content digest,
version, publisher, applicable scope, and required capabilities. The receiving
context makes its own adoption/deployment decision and records local outcomes.
Do not forward a sender's approvals or treat a signature on a detached manifest
as a signature on arbitrary skill content. Avoid direct import (daemon `skill.import`, or an MCP/binding tool such as
`skill_import`) as a substitute for governed organizational adoption. A separately
user-authorized personal import remains a personal operation and cannot establish
organization adoption or execution authority. Authored `SKILL.md` files remain reusable
across organizations; tenant-specific data belongs in authorized runtime context,
not copied into the reusable instruction package.

{% endraw %}
