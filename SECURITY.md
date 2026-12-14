# Security policy

## Supported versions

Security fixes are applied to the latest 1.1.x release. Older 1.0.x
releases are kept for history but are not supported.

## Reporting a vulnerability

Please **do not open a public issue** for a security problem. Use
GitHub's private vulnerability reporting:

https://github.com/kekkakkoke/chess-upgrader/security/advisories/new

Include the version, platform, steps to reproduce, impact, and any
relevant logs. Do not include private room codes, identity files or
other people's data.

## Threat model (short)

- Online room content is end-to-end encrypted with AES-GCM and signed
  with Ed25519. The relay (public MQTT) cannot read names, moves, chat
  or the game state.
- The relay and network operator can see connection metadata: IP
  addresses, timing, message sizes and that a room exists. E2E does not
  hide metadata.
- There are no accounts, passwords or email addresses in the online
  protocol. The room code is the invitation secret; the host must
  approve each join.
- A compromised client, a malicious accepted player, a leaked room code
  or a weak code is outside the encryption model. The protocol is aimed
  at games between friends, not at anti-cheat or public matchmaking.
- The public HiveMQ broker is free and has no SLA. It may be blocked,
  rate-limited or unavailable.
- Local data (`identity.json`, `profile.json`, skins) stays in the
  user's data directory. Do not commit it.

## Scope

In scope: cryptographic mistakes in the room protocol, room-code
handling, host-approval bypass, state spoofing by an unaccepted peer,
path traversal in skin import, unsafe map/data parsing, crashes on
malformed network input.

Out of scope: cheating by an accepted friend who modifies their own
client, denial of service by the public broker, and metadata visible to
the network operator.
