# Four-player free-for-all

The 4P mode is an independent implementation of free-for-all chess on a
cross-shaped board, inspired by public 4-player chess conventions. No
4playerchess.plus code or assets are used.

## Boards

- **Classic Cross 14×14**: 160 playable squares. Rows 0–2 and 11–13
  contain columns 3–10; rows 3–10 contain all 14 columns (the four 3×3
  corners are cut out). Central 8×8 plus four three-rank wings.
- **Grand Cross 16×16**: the same idea with a 10×10 centre and 10-wide
  wings, 220 playable squares.

Each army starts on its own outer wing:

- Red at the top (back rank row 0, pawns row 1),
- Blue on the right (back rank column 13, pawns column 12),
- Yellow at the bottom (back rank row 13, pawns row 12),
- Green on the left (back rank column 0, pawns column 1).

The third rank of each wing is empty. Pieces are a normal 16-piece army:
rook, knight, bishop, queen, king, bishop, knight, rook, plus eight
pawns. On Grand Cross the eight pieces are centred on the 10-wide wing.

## Turn order and movement

- Clockwise: **Red → Blue → Yellow → Green**. Eliminated armies are
  skipped.
- Pieces move as in classical chess.
- Pawns move toward the centre. They promote on their owner's eighth
  rank, i.e. the far side of the central board:
  - Red row 8, Yellow row 7, Green column 8, Blue column 7.
- Double pawn move from the start rank, en passant, and castling are
  supported and can be disabled in settings.
- A move is legal only if it does not leave the mover's own king in
  check. Multiple enemy armies can give check.
- Castling is along the player's own back rank. The king and rook must
  be on their home squares, the path must be empty, and the king may
  not start in, pass through, or land on an attacked square.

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
  eliminated. A 75-lap no-capture/no-pawn rule ends in a draw; other
  draw claims are not implemented yet.

## Settings

In the 4P window:

- map: Classic Cross 14×14 / Grand Cross 16×16;
- auto-queen;
- points on/off;
- castling on/off;
- double pawn move on/off;
- en passant on/off.

Online, the host's settings are sent with the initial state; guests
receive them. Guests cannot change the host's rules.

## Not implemented in 1.2.0

- teams (2v2 etc.) and team-specific rules;
- clocks and timeouts;
- bots;
- the other 4playerchess.plus board shapes;
- 3/5/6/8/10/12-player formats;
- draw claims beyond the 75-lap rule;
- host migration.
