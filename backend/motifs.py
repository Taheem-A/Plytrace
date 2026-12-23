"""Conservative geometry on a legally replayed board shared by reports and the line player."""

import chess


def positional(b, m):
    if b.is_castling(m):
        return "Castling moves the king and activates the rook."
    if (
        not b.is_capture(m)
        and b.piece_type_at(m.from_square) in (2, 3)
        and chess.square_rank(m.from_square) == (0 if b.turn else 7)
        and chess.square_rank(m.from_square) != chess.square_rank(m.to_square)
    ):
        return f"The {chess.piece_name(b.piece_type_at(m.from_square))} leaves its back rank for {chess.square_name(m.to_square)}."
    return ""


def relation(b, m):
    """Relations only on the exact post-move board. Never predict a material win."""
    origin = m.to_square
    sq = chess.square_name
    attacker = b.piece_at(origin)
    if not attacker or b.is_game_over():
        return None
    side = attacker.color
    # Test a hypothetical capture by the attacker if the turn came back unchanged.
    test = b.copy(stack=False)
    test.turn = side
    test.ep_square = None
    targets = [
        s
        for s in b.attacks(origin)
        if b.color_at(s) == b.turn
        and b.piece_type_at(s) in (2, 3, 4, 5)
        and test.is_legal(chess.Move(origin, s))
    ]
    king = b.king(b.turn)
    if king is not None and origin in b.checkers():
        targets.insert(0, king)
    if len(targets) >= 2:
        return {
            "kind": "fork",
            "reason": "Fork geometry · "
            + sq(origin)
            + " attacks "
            + ", ".join(sq(t) for t in targets)
            + ". The reply still matters.",
            "arrows": [sq(origin) + sq(t) for t in targets],
            "targets": [sq(t) for t in targets],
        }
    for t in targets:
        if (
            king is not None
            and attacker.piece_type in (3, 4, 5)
            and b.is_pinned(b.turn, t)
            and chess.between(king, origin) & chess.BB_SQUARES[t]
            and chess.between(king, origin) & b.occupied == chess.BB_SQUARES[t]
        ):
            return {
                "kind": "absolute pin",
                "reason": f"Absolute pin · {sq(t)} shields the king on {sq(king)} along the line from {sq(origin)}.",
                "arrows": [sq(origin) + sq(king)],
                "targets": [sq(t), sq(king)],
            }
        if attacker.piece_type in (3, 4, 5) and b.piece_type_at(t) in (2, 3, 4):
            for q in b.pieces(chess.QUEEN, b.turn):
                if chess.between(origin, q) & b.occupied != chess.BB_SQUARES[t]:
                    continue
                for reply in b.generate_legal_moves(from_mask=chess.BB_SQUARES[t]):
                    after = b.copy(stack=False)
                    after.push(reply)
                    if after.is_legal(chess.Move(origin, q)):
                        return {
                            "kind": "relative pin",
                            "reason": f"Relative pin · {sq(t)} shields the queen. After {b.san(reply)}, capture on {sq(q)} is legal.",
                            "arrows": [sq(origin) + sq(q)],
                            "targets": [sq(t), sq(q)],
                        }
    if targets:
        t = max(targets, key=lambda s: b.piece_type_at(s) or 0)
        return {
            "kind": "attack",
            "reason": f"The {chess.piece_name(attacker.piece_type)} on {sq(origin)} attacks the {chess.piece_name(b.piece_type_at(t))} on {sq(t)}.",
            "arrows": [sq(origin) + sq(t)],
            "targets": [sq(t)],
        }
    for capture in b.generate_legal_captures():
        t = capture.to_square
        if t == origin or t not in b.attacks(origin) or b.piece_type_at(t) not in (2, 3, 4, 5):
            continue
        after = b.copy(stack=False)
        after.push(capture)
        if after.is_legal(chess.Move(origin, t)):
            return {
                "kind": "defense",
                "reason": f"{sq(origin)} defends {sq(t)}. After {b.san(capture)}, recapture is legal.",
                "arrows": [sq(origin) + sq(t)],
                "targets": [sq(t)],
            }
    if king is not None and b.is_check():
        return {
            "kind": "check",
            "reason": "The king is in check.",
            "arrows": [sq(c) + sq(king) for c in b.checkers()],
            "targets": [sq(king)],
        }
    return None
