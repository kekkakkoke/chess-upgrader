# Three / four / five-player free-for-all

The 3–5P mode is an independent implementation of free-for-all chess on
square grids and cross/rectangle/octagon boards, inspired by public
multi-player chess conventions. No 4playerchess.plus code or assets are
used; map geometry was implemented from public descriptions and the
client's publicly served definitions.

## Boards (1.7.0)

| Group | Map | Size | Notes |
|---|---|---|---|
| 4P | Classic Cross | 14×14 | 160 squares, central 8×8 + 3-rank wings |
| 4P | Grand Cross | 16×16 | 192 squares, central 8×8 + 4-rank wings |
| 4P | Compact Cross | 12×12 | 128 squares, 8-wide centre |
| 4P | Mini Cross | 11×11 | 85 squares, 5 pieces + 5 pawns per army, no castling |
| 4P | Open Court | 14×14 | full square, no cut corners |
| 4P | United Front | 16×8 | rectangle, two armies per long side |
| 4P | Deep Front | 16×10 | rectangle |
| 4P | Broad Front | 24×10 | wide rectangle, two armies per side |
| 4P | Center Court | 8×8 | 6 pieces + 6 pawns per army around a 4×4 court |
| 4P | Four Corners | 8×8 | 4 pieces + 4 pawns per corner army, no queens |
| 4P | Corner Kings | 8×8 | Four Corners with king/rook swapped |
| 4P | Twin Queens | 14×14 | classic cross + two extra queens per army + 8 pits |
| 4P | Octagon Cross | 24×24 | 420 squares, one army per edge of a large octagon |
| 4P | Hexagon Cross | 24×16 | 276 squares, wide hexagon frame |
| 3P | Classic Cross 3P | 14×14 | three armies; the fourth wing is open flanking space |
| 3P | Compact Cross 3P | 12×12 | compact three-arm cross |
| 5P | Fortress | 16×16 | four edge armies + a fifth in the centre fortress |
| 5P | Stronghold | 18×18 | full square, fifth army in a central bunker |
| 5P | Citadel | 18×18 | full square, fifth army as a central ring |

The map picker groups these by player count. The old two-map cycle
button is gone.

## Seats and movement

Every map defines seats. A seat stores:

- the colour (red/blue/yellow/green, plus purple for 5P);
- its back-rank coordinates and piece order;
- its pawn-start coordinates and pawn direction;
- its promotion squares (any playable square on the map's promotion
  line);
- whether castling is available.

Current order is:

- 4P: **Red → Blue → Yellow → Green** (clockwise on the classic cross);
- 3P: **Red → Blue → Yellow**;
- 5P: **Red → Blue → Yellow → Green → Purple** (purple is the centre
  army).

Pieces move as in classical chess. Pawns advance along their seat's
direction, capture diagonally, may double-move from a pawn-start square
and promote on the map's promotion line. Twin Queens adds extra queens
and makes eight mid-board squares pits (unplayable, and nothing can
slide through them). Mini/Compact/Four Corners/Center maps may have
smaller armies and no castling. Fortress/Stronghold/Citadel give the
fifth army a central setup; its pawns move upward and promote on the
map's line.

A move is legal only if it does not leave the mover's own king in
check. Multiple enemy armies can give check.

## Elimination and points

- When the player to move has no legal moves:
  - in check → checkmate,
  - not in check → stalemate,
  the army is eliminated.
- The eliminated army's pieces stay on the board as gray, immobile
  objects. They no longer attack, but can still be captured.
- Points (with points enabled):
  - pawn 1, knight 3, bishop 5, rook 5, queen 9;
  - a promoted piece is worth 1 when captured;
  - checkmate or stalemate gives 20 points to the player who delivered
    it (the previous mover).
- The last active army wins. The side panel shows points and who is
  eliminated. A 75-move no-capture/no-pawn rule ends in a draw; other
  draw claims are not implemented yet.

## Settings

In the 3–5P window:

- map (grouped picker);
- auto-queen;
- points on/off;
- castling on/off;
- double pawn move on/off;
- en passant on/off.

Online, the host's map is fixed when the room is created and sent with
the initial state; guests receive the seat count and colour order.
Guests cannot change the host's rules. 3P rooms have three seats, 4P
rooms four seats and 5P rooms five seats. Room chat works in 3–5P rooms
as well. Time Stop is a 2-player setting; 3–5P keeps the existing rules.

## Skins in online play

The armies keep their seat colours for readability, so the piece colour
cannot show the chosen skin. Instead:

- the player roster shows a small king preview and the skin name for
  every online player;
- the moving piece uses that player's skin during the slide animation;
- skin ids are exchanged in the encrypted start/lobby/profile messages
  and update live if a player changes skin;
- custom skins are not transferred; the receiver only renders a skin it
  already has and falls back to its own for unknown ids.

## Not implemented in 1.7.0

- teams (2v2 etc.) and team-specific rules;
- clocks and timeouts;
- bots;
- 6/8/10/12-player formats;
- Breach's falling wall and Nexus's river/forest rules;
- remaining special boards from the site;
- draw claims beyond the long no-progress rule;
- host migration.
