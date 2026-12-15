"""Engine tests for chess_upgrader.ChessGame (kept outside the game file)."""

import copy
import sys
import time

from chess_upgrader import (
    ChessGame, FourPlayerGame, FOUR_COLORS, copy_board, side_of,
    find_king, in_check,
)


def load_fen(game, fen):
    parts = fen.split()
    rows = parts[0].split("/")
    board = []
    for row in rows:
        line = []
        for ch in row:
            if ch.isdigit():
                line.extend(["."] * int(ch))
            else:
                line.append(ch)
        assert len(line) == 8, (row, line)
        board.append(line)
    assert len(board) == 8

    game.board = board
    game.turn = parts[1]
    game.castling = set() if parts[2] == "-" else set(parts[2])
    if parts[3] == "-":
        game.en_passant = None
    else:
        game.en_passant = (8 - int(parts[3][1]), ord(parts[3][0]) - ord("a"))
    game.halfmove_clock = int(parts[4]) if len(parts) > 4 else 0
    game.cooldown = {"w": 0, "b": 0}
    game.last_move = set()
    game.game_over = False
    game.result = None
    game.winner = None
    game.check = False
    game.position_counts = {}
    game._record_position()
    game.evaluate_status()


def snapshot(game):
    return (
        copy_board(game.board),
        game.turn,
        set(game.castling),
        game.en_passant,
        dict(game.cooldown),
        set(game.last_move),
        game.game_over,
        game.result,
        game.winner,
        game.check,
        game.halfmove_clock,
        dict(game.position_counts),
    )


def restore(game, snap):
    (board, turn, castling, en_passant, cooldown, last_move,
     game_over, result, winner, check, halfmove_clock, counts) = snap
    game.board = copy_board(board)
    game.turn = turn
    game.castling = set(castling)
    game.en_passant = en_passant
    game.cooldown = dict(cooldown)
    game.last_move = set(last_move)
    game.game_over = game_over
    game.result = result
    game.winner = winner
    game.check = check
    game.halfmove_clock = halfmove_clock
    game.position_counts = dict(counts)


def perft(game, depth):
    if depth == 0:
        return 1
    total = 0
    for move in game.legal_moves():
        snap = snapshot(game)
        game.make_move(move, evaluate=False)
        total += perft(game, depth - 1)
        restore(game, snap)
    return total


def find_move(game, fr, fc, tr, tc, special=None):
    for move in game.legal_moves():
        if (move[0], move[1], move[2], move[3]) == (fr, fc, tr, tc):
            if special is None or move[4] == special:
                return move
    return None


def check(name, condition, detail=""):
    if condition:
        print(f"PASS  {name}")
    else:
        print(f"FAIL  {name}  {detail}")
        raise AssertionError(name)


def main():
    # -------- perft --------
    game = ChessGame()
    t0 = time.time()
    n1 = perft(game, 1)
    n2 = perft(game, 2)
    n3 = perft(game, 3)
    n4 = perft(game, 4)
    print(f"start perft 1/2/3/4 = {n1}/{n2}/{n3}/{n4}  ({time.time()-t0:.2f}s)")
    check("start perft 1", n1 == 20, n1)
    check("start perft 2", n2 == 400, n2)
    check("start perft 3", n3 == 8902, n3)
    check("start perft 4", n4 == 197281, n4)

    kiwi = ChessGame()
    load_fen(kiwi, "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1")
    t0 = time.time()
    k1 = perft(kiwi, 1)
    k2 = perft(kiwi, 2)
    k3 = perft(kiwi, 3)
    print(f"kiwipete perft 1/2/3 = {k1}/{k2}/{k3}  ({time.time()-t0:.2f}s)")
    check("kiwipete perft 1", k1 == 48, k1)
    check("kiwipete perft 2", k2 == 2039, k2)
    check("kiwipete perft 3", k3 == 97862, k3)

    # -------- en passant --------
    ep = ChessGame()
    load_fen(ep, "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1")
    move = find_move(ep, 3, 4, 2, 3, "ep")
    check("en passant generated", move is not None, ep.legal_moves())
    ep.make_move(move)
    check("en passant moves pawn", ep.board[2][3] == "P", ep.board)
    check("en passant removes victim", ep.board[3][3] == ".", ep.board)

    pinned_ep = ChessGame()
    load_fen(pinned_ep, "k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 1")
    check("pinned ep is illegal",
          find_move(pinned_ep, 3, 4, 2, 3, "ep") is None,
          pinned_ep.legal_moves())

    # -------- castling --------
    castle = ChessGame()
    load_fen(castle, "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    check("kingside castle generated", find_move(castle, 7, 4, 7, 6, "castle") is not None)
    check("queenside castle generated", find_move(castle, 7, 4, 7, 2, "castle") is not None)

    castle.make_move(find_move(castle, 7, 0, 6, 0))
    check("rook move drops queenside right", "Q" not in castle.castling, castle.castling)

    castle2 = ChessGame()
    load_fen(castle2, "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    castle2.make_move(find_move(castle2, 7, 4, 6, 4))
    check("king move drops both rights",
          "K" not in castle2.castling and "Q" not in castle2.castling,
          castle2.castling)

    # -------- checkmate / stalemate / draws --------
    mate = ChessGame()
    load_fen(mate, "7k/6Q1/6K1/8/8/8/8/8 b - - 0 1")
    check("checkmate detected", mate.game_over and mate.result == "checkmate", mate.result)
    check("checkmate winner", mate.winner == "w", mate.winner)

    stale = ChessGame()
    load_fen(stale, "7k/5K2/6Q1/8/8/8/8/8 b - - 0 1")
    check("stalemate detected", stale.game_over and stale.result == "stalemate", stale.result)

    bare = ChessGame()
    load_fen(bare, "4k3/8/8/8/8/8/8/4K3 w - - 0 1")
    check("bare kings draw", bare.game_over and bare.result == "material", bare.result)

    bishop = ChessGame()
    load_fen(bishop, "4k3/8/8/8/8/8/8/3BK3 w - - 0 1")
    check("K+B vs K draw", bishop.game_over and bishop.result == "material", bishop.result)

    fifty = ChessGame()
    load_fen(fifty, "4k3/8/8/8/8/8/8/R3K3 w - - 99 1")
    fifty.make_move(find_move(fifty, 7, 0, 6, 0))
    check("fifty-move draw", fifty.game_over and fifty.result == "fifty", fifty.result)

    rep = ChessGame()
    cycle = [((7, 1, 5, 2), (0, 1, 2, 2)),
             ((5, 2, 7, 1), (2, 2, 0, 1))]
    for _ in range(2):
        for white, black in cycle:
            move = find_move(rep, *white)
            check("repetition white move", move is not None)
            rep.make_move(move)
            move = find_move(rep, *black)
            check("repetition black move", move is not None)
            rep.make_move(move)
    check("threefold repetition draw",
          rep.game_over and rep.result == "repetition", rep.result)

    # -------- promotion --------
    promo = ChessGame()
    load_fen(promo, "4k3/P7/8/8/8/8/8/4K3 w - - 50 1")
    move = find_move(promo, 1, 0, 0, 0)
    info = promo.make_move(move, promotion="N")
    check("promotion choice knight", promo.board[0][0] == "N", promo.board[0][0])
    check("promotion flag", info["promoted"] is True, info)
    check("promotion kind reported", info["promotion"] == "N", info)
    check("promotion resets halfmove clock", promo.halfmove_clock == 0,
          promo.halfmove_clock)

    promo_q = ChessGame()
    load_fen(promo_q, "4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
    info_q = promo_q.make_move(find_move(promo_q, 1, 0, 0, 0))
    check("promotion defaults to queen", promo_q.board[0][0] == "Q",
          promo_q.board[0][0])
    check("promotion default kind", info_q["promotion"] == "Q", info_q)

    # -------- failed captures --------
    fc = ChessGame()
    load_fen(fc, "4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1")
    move = find_move(fc, 4, 4, 3, 3)
    check("failed capture move exists", move is not None)
    ok = fc.fail_capture(move)
    check("failed capture returns true", ok is True)
    check("failed capture removes attacker", fc.board[4][4] == ".", fc.board)
    check("failed capture keeps target", fc.board[3][3] == "p", fc.board)
    check("failed capture switches turn", fc.turn == "b", fc.turn)

    fc_ep = ChessGame()
    load_fen(fc_ep, "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1")
    move = find_move(fc_ep, 3, 4, 2, 3, "ep")
    ok = fc_ep.fail_capture(move)
    check("failed ep capture returns true", ok is True)
    check("failed ep removes attacker", fc_ep.board[3][4] == ".", fc_ep.board)
    check("failed ep keeps victim", fc_ep.board[3][3] == "p", fc_ep.board)

    fc_check = ChessGame()
    load_fen(fc_check, "4r1k1/8/8/1B6/8/8/8/4K3 w - - 0 1")
    move = find_move(fc_check, 3, 1, 0, 4)
    check("check-resolving capture is legal", move is not None)
    check("failed capture rejects still-in-check",
          fc_check.fail_capture(move) is False)
    check("failed capture leaves bishop", fc_check.board[3][1] == "B",
          fc_check.board)

    # -------- upgrader --------
    up = ChessGame()
    check("upgrader legal", up.do_upgrade(6, 4, "Q", True, 3) is True)
    check("upgrader places target", up.board[6][4] == "Q", up.board[6][4])
    check("upgrader cooldown", up.cooldown["w"] == 3, up.cooldown)
    check("upgrader consumes turn", up.turn == "b", up.turn)

    up_fail = ChessGame()
    check("upgrader failure legal", up_fail.do_upgrade(6, 4, "Q", False, 3) is True)
    check("upgrader failure removes piece", up_fail.board[6][4] == ".", up_fail.board[6][4])
    check("upgrader failure consumes turn", up_fail.turn == "b", up_fail.turn)

    up_same = ChessGame()
    check("same-kind upgrade rejected",
          up_same.do_upgrade(6, 4, "P", True, 3) is False)
    check("same-kind upgrade keeps piece", up_same.board[6][4] == "P",
          up_same.board[6][4])
    check("same-kind upgrade keeps turn", up_same.turn == "w", up_same.turn)
    check("same-kind upgrade keeps cooldown", up_same.cooldown["w"] == 0,
          up_same.cooldown)

    cap = ChessGame()
    load_fen(cap, "4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1")
    cap.cooldown = {"w": 3, "b": 0}
    cap_move = find_move(cap, 4, 4, 3, 3)
    check("capture setup exists", cap_move is not None)
    cap_info = cap.make_move(cap_move)
    check("capture is flagged", cap_info["captured"] is True)
    check("capture counts for upgrader cooldown", cap.cooldown["w"] == 2,
          cap.cooldown)

    cap_fail = ChessGame()
    load_fen(cap_fail, "4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1")
    cap_fail.cooldown = {"w": 3, "b": 0}
    fail_move = find_move(cap_fail, 4, 4, 3, 3)
    check("failed capture counts for upgrader cooldown",
          cap_fail.fail_capture(fail_move) is True
          and cap_fail.cooldown["w"] == 2, cap_fail.cooldown)

    up_rook = ChessGame()
    load_fen(up_rook, "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    check("upgrader rook succeeds", up_rook.do_upgrade(7, 7, "N", False, 3) is True)
    check("upgrader drops rook right", "K" not in up_rook.castling, up_rook.castling)

    pinned_up = ChessGame()
    load_fen(pinned_up, "4r1k1/8/8/8/8/8/4R3/4K3 w - - 0 1")
    check("pinned rook cannot be removed", pinned_up.can_remove(6, 4) is False)
    check("pinned rook excluded", (6, 4) not in [(r, c) for r, c, _ in pinned_up.upgradable_squares()])
    check("pinned rook upgrade rejected", pinned_up.do_upgrade(6, 4, "Q", True, 3) is False)

    back_rank = ChessGame()
    load_fen(back_rank, "N3k3/7p/8/8/8/8/8/4K3 w - - 0 1")
    check("pawn on back rank rejected", back_rank.do_upgrade(0, 0, "P", True, 3) is False)

    # -------- four-player free-for-all --------
    fp = FourPlayerGame()
    check("4p classic board size", fp.size == 14, fp.size)
    check("4p classic playable squares", len(fp.playable) == 160,
          len(fp.playable))
    check("4p four active armies", fp.active == list(FOUR_COLORS), fp.active)
    check("4p red starts", fp.current() == "R", fp.current())
    for color in FOUR_COLORS:
        check(f"4p {color} opening moves", len(fp.legal_moves(color)) == 20,
              len(fp.legal_moves(color)))

    fp_turn = FourPlayerGame()
    move = next(m for m in fp_turn.legal_moves() if (m[0], m[1]) == (1, 3))
    fp_turn.make_move(move)
    check("4p turn after red", fp_turn.current() == "B", fp_turn.current())
    move = next(m for m in fp_turn.legal_moves() if (m[0], m[1]) == (3, 12))
    fp_turn.make_move(move)
    check("4p turn after blue", fp_turn.current() == "Y", fp_turn.current())
    move = next(m for m in fp_turn.legal_moves() if (m[0], m[1]) == (12, 3))
    fp_turn.make_move(move)
    check("4p turn after yellow", fp_turn.current() == "G", fp_turn.current())
    move = next(m for m in fp_turn.legal_moves() if (m[0], m[1]) == (3, 1))
    fp_turn.make_move(move)
    check("4p turn after green", fp_turn.current() == "R", fp_turn.current())

    promo = FourPlayerGame()
    promo.board = [["." for _ in range(promo.size)]
                   for _ in range(promo.size)]
    promo.board[0][7] = "RK"
    promo.board[13][7] = "YK"
    promo.board[7][0] = "GK"
    promo.board[7][13] = "BK"
    promo.board[6][3] = "RP"
    promo.turn_index = 0
    move = next(m for m in promo.legal_moves()
                if (m[0], m[1]) == (6, 3) and m[2] == 7)
    info = promo.make_move(move)
    check("4p pawn promotes", info["promoted"] is True, info)
    check("4p promoted queen", promo.board[7][3] == "RQ", promo.board[7][3])
    check("4p promotion tracked", (7, 3) in promo.promoted, promo.promoted)

    castle = FourPlayerGame()
    castle.board = [["." for _ in range(castle.size)]
                    for _ in range(castle.size)]
    castle.board[0][3] = "RR"
    castle.board[0][7] = "RK"
    castle.board[0][10] = "RR"
    castle.board[13][7] = "YK"
    castle.board[7][0] = "GK"
    castle.board[7][13] = "BK"
    castle.turn_index = 0
    move = next(m for m in castle.legal_moves()
                if (m[0], m[1]) == (0, 7) and m[3] == 9)
    castle.make_move(move)
    check("4p castle king", castle.board[0][9] == "RK", castle.board[0][9])
    check("4p castle rook", castle.board[0][8] == "RR", castle.board[0][8])

    ep = FourPlayerGame()
    ep.board = [["." for _ in range(ep.size)] for _ in range(ep.size)]
    ep.board[0][7] = "RK"
    ep.board[13][7] = "YK"
    ep.board[7][0] = "GK"
    ep.board[7][13] = "BK"
    ep.board[5][10] = "YP"
    ep.board[4][12] = "BP"
    ep.turn_index = 1
    move = next(m for m in ep.legal_moves()
                if (m[0], m[1]) == (4, 12) and (m[2], m[3]) == (4, 10))
    ep.make_move(move)
    check("4p en passant target", ep.en_passant == (4, 11), ep.en_passant)
    move = next(m for m in ep.legal_moves()
                if (m[0], m[1]) == (5, 10) and m[4] == "ep")
    ep.make_move(move)
    check("4p en passant victim", ep.board[4][10] == ".", ep.board[4][10])
    check("4p en passant pawn", ep.board[4][11] == "YP", ep.board[4][11])

    check_game = FourPlayerGame()
    check_game.board = [["." for _ in range(check_game.size)]
                        for _ in range(check_game.size)]
    check_game.board[3][7] = "RK"
    check_game.board[3][13] = "BR"
    check_game.board[13][7] = "YK"
    check_game.board[7][0] = "GK"
    check_game.turn_index = 0
    check("4p rook check", check_game.in_check("R") is True, check_game.check)
    check("4p check has escapes", len(check_game.legal_moves("R")) > 0,
          check_game.legal_moves("R"))

    elim = FourPlayerGame()
    elim.board = [["." for _ in range(elim.size)] for _ in range(elim.size)]
    elim.board[0][7] = "RK"
    elim.board[13][7] = "YK"
    elim.board[7][0] = "GK"
    elim.board[7][13] = "BK"
    elim.turn_index = 1
    elim.eliminate("B", "checkmate", "R")
    check("4p elimination removes army", "B" not in elim.active, elim.active)
    check("4p checkmate points", elim.points["R"] == 20, elim.points)
    check("4p skipped eliminated turn", elim.current() == "Y", elim.current())

    state = fp.to_state()
    loaded = FourPlayerGame()
    loaded.load_state(state)
    check("4p state roundtrip", loaded.to_state() == state)
    check("4p state board shape", len(loaded.board) == 14
          and len(loaded.board[0]) == 14, loaded.board)

    grand = FourPlayerGame("grand_cross_16")
    check("grand cross size", grand.size == 16, grand.size)
    check("grand cross squares", len(grand.playable) == 192,
          len(grand.playable))
    for color in FOUR_COLORS:
        check(f"grand {color} opening", len(grand.legal_moves(color)) == 20,
              len(grand.legal_moves(color)))

    # New maps: rectangular, compact, corner and five-player.
    for vid, count in (("united_front_16", 128), ("deep_front_16", 160),
                       ("broad_front_24", 240), ("compact_cross_12", 128),
                       ("mini_cross_11", 85), ("open_court_14", 196),
                       ("octagon_cross_24", 420), ("hexagon_cross_24", 276),
                       ("twin_queens_14", 152), ("center_court_8", 64),
                       ("four_corners_8", 64), ("corner_kings_8", 64),
                       ("classic_cross_3p", 160),
                       ("compact_cross_3p", 128)):
        game = FourPlayerGame(vid)
        check(f"{vid} squares", len(game.playable) == count,
              len(game.playable))
        expected = 3 if vid.endswith("_3p") else 4
        check(f"{vid} seats", len(game.colors) == expected, game.colors)
        check(f"{vid} legal opening", all(game.legal_moves(c) for c in
                                          game.colors), vid)
    five = FourPlayerGame("fortress_16")
    check("fortress seats", five.colors == ["R", "B", "Y", "G", "P"],
          five.colors)
    check("fortress purple opening", len(five.legal_moves("P")) > 0, five)
    five_state = five.to_state()
    five_loaded = FourPlayerGame()
    five_loaded.load_state(five_state)
    check("fortress state roundtrip", five_loaded.to_state() == five_state,
          "fortress")
    check("fortress state colors", five_loaded.colors ==
          ["R", "B", "Y", "G", "P"], five_loaded.colors)

    # Promotion on a different map and a fifth player.
    mini = FourPlayerGame("mini_cross_11")
    mini.board = [["." for _ in range(mini.cols)] for _ in range(mini.rows)]
    for color, pos in (("B", (6, 10)), ("Y", (10, 5)), ("G", (5, 0))):
        mini.board[pos[0]][pos[1]] = color + "K"
    mini.board[0][7] = "RK"
    mini.board[6][3] = "RP"
    mini.turn_index = mini.colors.index("R")
    mini_move = next(m for m in mini.legal_moves("R")
                     if (m[0], m[1]) == (6, 3) and m[2] == 7)
    mini_info = mini.make_move(mini_move)
    check("mini cross promotion", mini_info["promoted"] is True, mini_info)
    check("mini cross queen", mini.board[7][3] == "RQ", mini.board[7][3])

    fortress = FourPlayerGame("fortress_16")
    fortress.board = [["." for _ in range(fortress.cols)]
                      for _ in range(fortress.rows)]
    fortress.board[0][7] = "RK"
    fortress.board[7][14] = "BK"
    fortress.board[15][7] = "YK"
    fortress.board[7][0] = "GK"
    fortress.board[8][8] = "PK"
    fortress.board[2][7] = "PP"
    fortress.turn_index = fortress.colors.index("P")
    p_move = next(m for m in fortress.legal_moves("P")
                  if (m[0], m[1]) == (2, 7) and m[2] == 1)
    p_info = fortress.make_move(p_move)
    check("fortress centre promotion", p_info["promoted"] is True, p_info)
    check("fortress centre queen", fortress.board[1][7] == "PQ",
          fortress.board[1][7])

    three = FourPlayerGame("classic_cross_3p")
    check("3p colors", three.colors == ["R", "B", "Y"], three.colors)
    three.board = [["." for _ in range(three.cols)]
                   for _ in range(three.rows)]
    three.board[0][7] = "RK"
    three.board[7][13] = "BK"
    three.board[13][7] = "YK"
    three.turn_index = 1
    three.eliminate("B", "checkmate", "R")
    check("3p skips eliminated", three.current() == "Y", three.current())

    rect = FourPlayerGame("united_front_16")
    rect.board = [["." for _ in range(rect.cols)] for _ in range(rect.rows)]
    rect.board[0][4] = "RK"
    rect.board[0][12] = "YK"
    rect.board[7][3] = "BK"
    rect.board[7][11] = "GK"
    rect.board[1][5] = "BP"
    rect.turn_index = rect.colors.index("B")
    rect_move = next(m for m in rect.legal_moves("B")
                     if (m[0], m[1]) == (1, 5) and m[2] == 0)
    rect_info = rect.make_move(rect_move)
    check("rect promotion", rect_info["promoted"] is True, rect_info)
    check("rect queen", rect.board[0][5] == "BQ", rect.board[0][5])

    # -------- time stop (2P fun setting) --------
    ts = ChessGame()
    ts.time_stop_enabled = True
    ts.time_stop_charge["w"] = 3
    ts.make_move(find_move(ts, 6, 4, 4, 4))
    check("time stop charge after move", ts.time_stop_charge["w"] == 4,
          ts.time_stop_charge)
    ts.make_move(find_move(ts, 1, 4, 3, 4))
    check("time stop ready", ts.time_stop_available() is True)
    check("time stop grants two moves", ts.time_stop_moves() == 2,
          ts.time_stop_moves())
    check("time stop activates", ts.activate_time_stop() == 2)
    check("time stop starts on owner turn", ts.turn == "w", ts.turn)
    ts.make_move(find_move(ts, 7, 6, 5, 5))
    check("time stop keeps turn after first move",
          ts.turn == "w" and ts.time_stop_left == 1,
          (ts.turn, ts.time_stop_left))
    ts.make_move(find_move(ts, 7, 5, 4, 2))
    check("time stop ends after two moves",
          ts.turn == "b" and ts.time_stop_active is None
          and ts.time_stop_left == 0,
          (ts.turn, ts.time_stop_active, ts.time_stop_left))
    check("time stop charge resets", ts.time_stop_charge["w"] == 0,
          ts.time_stop_charge)

    longer = ChessGame()
    longer.time_stop_enabled = True
    longer.time_stop_charge["w"] = 6
    check("time stop longer charge grants three",
          longer.time_stop_moves() == 3, longer.time_stop_moves())
    check("time stop longer activates", longer.activate_time_stop() == 3)

    state = longer.to_state()
    loaded_ts = ChessGame()
    loaded_ts.load_state(state)
    check("time stop state roundtrip",
          loaded_ts.time_stop_enabled and loaded_ts.time_stop_active == "w"
          and loaded_ts.time_stop_left == 3,
          (loaded_ts.time_stop_enabled, loaded_ts.time_stop_active,
           loaded_ts.time_stop_left))

    mate = ChessGame()
    load_fen(mate, "7k/5Q2/6K1/8/8/8/8/8 w - - 0 1")
    mate.time_stop_enabled = True
    mate.time_stop_charge["w"] = 6
    mate.activate_time_stop()
    mate_info = mate.make_move(find_move(mate, 1, 5, 1, 6))
    check("time stop detects mate on an extra move",
          mate_info["game_over"] and mate_info["result"] == "checkmate"
          and mate.winner == "w",
          mate_info)
    check("time stop clears after mate", mate.time_stop_active is None,
          mate.time_stop_active)

    print("\nALL TESTS PASSED")


if __name__ == "__main__":
    try:
        main()
    except AssertionError:
        sys.exit(1)
