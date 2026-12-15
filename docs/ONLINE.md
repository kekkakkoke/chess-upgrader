# Online rooms

This document describes the 1.7.0 online implementation. It is an
invite-only, peer-synchronized game over a public MQTT relay. There is
no game server and no account system.

## Components

- **Relay:** public HiveMQ MQTT over TLS, `broker.hivemq.com:8883`.
  The topic is `chessupgrader/v1/<mode>/<sha256(room_code)[:24]>`.
  The room code itself is not sent to the broker.
- **Transport:** paho-mqtt, QoS 1, no retained messages.
- **Encryption:** AES-GCM with a 32-byte key derived from the room code
  using `scrypt` (`n=2^14, r=8, p=1`). The topic is the AEAD associated
  data, so a message cannot be replayed into another topic.
- **Identity:** each installation has an Ed25519 key pair in
  `identity.json`. Every envelope is signed; the receiver verifies the
  signature before decrypting. The private key never leaves the device.
- **Room code:** 12 characters from a 32-character alphabet, displayed
  as `XXXX-XXXX-XXXX` (about 60 bits of entropy). Treat it as the
  invitation secret.

## Room lifecycle

1. Host creates a room; the client becomes room owner and MQTT
   subscriber.
2. A guest connects with the same code and publishes `hello` (name,
   public key, seats).
3. The host sees a pending request and explicitly accepts or rejects
   it. No guest receives game state until accepted.
4. The host starts when all seats are accepted. Colors are assigned in
   join order (host first).
5. After start, the player whose turn it is applies the move locally
   and broadcasts the full game state. Every other client loads that
   state. There is no per-move server validation; the host is a logical
   arbiter for settings/start, not a dedicated authority.
6. A room status window shows the code, players and colors, and allows
   leaving. If the host leaves, the room stops; host migration is not
   implemented.

## Messages

All messages are JSON inside the encrypted envelope. The important
kinds are:

| kind | purpose |
|---|---|
| `hello` | guest asks to join |
| `lobby` | accepted player list and colors |
| `start` | initial full state + player list |
| `state` | full game state + event info (move/capture/upgrade/etc.) |
| `profile` | a player changed skins; carries the new skin id |
| `reject` | host refused a request |
| `leave` | player left |
| `chat` | lobby/in-game chat text (max 300 chars) |

Every signed message also carries a `skin` field with the sender's
current skin id. The receiver only uses it to render that player's
pieces/avatar; unknown ids are ignored. Skins are selected locally and
are not downloaded from other players.

Chat messages use the same encrypted envelope and are appended to the
local room log; they are not part of the game state. State messages
carry a per-sender `seq`; older duplicates are dropped.
The full state is sent after every action, so a reconnect can resume
from the latest snapshot.

Until the game starts, each side re-sends `hello` about every 2.2 s.
This retries a hello lost before the other client subscribed, a lost
`lobby` after host approval, and a lost `start`. A duplicate `start`
with the same state is ignored; after a reconnect the host sends the
latest state, so a guest can resync. QoS 1 and paho's automatic
reconnect (1–8 s backoff) cover short broker drops.

## What the relay can see

The broker sees:

- hashed room topic and MQTT client IDs;
- ciphertext, nonce, public key, signature, approximate sizes;
- connection timing and IP addresses;
- that some room exists and how active it is.

It cannot see names, moves, chat, board state, room code or account
data. Chat text is inside the same E2E envelope. E2E protects content, not metadata. If metadata is unacceptable,
the only stronger option is direct WebRTC with a trusted signaling
path; that is not implemented because NAT/TURN complexity is high.

## Security properties and limits

- Room code + host approval keep random outsiders out.
- E2E means a compromised relay cannot read the game.
- A malicious accepted player can still send a forged but validly
  signed state: the protocol is for friends, not anti-cheat.
- A leaked room code or a compromised client breaks the model.
- No forward secrecy: the room key is derived from the code and stays
  in memory for the session.
- The public broker has no SLA and may be blocked or rate-limited.

## Replacing the relay

`NetworkSession` is intentionally small: MQTT publish/subscribe plus
envelope encryption. A Firebase Realtime Database, Supabase Realtime or
self-hosted MQTT adapter can replace the transport while keeping the
same room code, crypto and message format. This is planned, not part of
1.7.0.
