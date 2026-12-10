"""Position features used by the hand-authored fuzzy rule base."""

from __future__ import annotations

import chess

PIECE_VALUES = {
    chess.PAWN: 1.0,
    chess.KNIGHT: 3.2,
    chess.BISHOP: 3.3,
    chess.ROOK: 5.0,
    chess.QUEEN: 9.0,
    chess.KING: 0.0,
}
CENTER = (chess.D4, chess.E4, chess.D5, chess.E5)


def _material(board: chess.Board, color: chess.Color) -> float:
    return sum(
        PIECE_VALUES[piece.piece_type]
        for piece in board.piece_map().values()
        if piece.color == color
    )


def _attacked_value(board: chess.Board, target_color: chess.Color) -> float:
    """Approximate hanging material, discounting pieces adequately defended."""
    total = 0.0
    attacker = not target_color
    for square, piece in board.piece_map().items():
        if piece.color != target_color or piece.piece_type == chess.KING:
            continue
        if not board.is_attacked_by(attacker, square):
            continue
        enemy_attackers = board.attackers(attacker, square)
        friendly_defenders = board.attackers(target_color, square)
        if len(enemy_attackers) > len(friendly_defenders):
            total += PIECE_VALUES[piece.piece_type]
    return total


def _development(board: chess.Board, color: chess.Color) -> float:
    home_rank = 0 if color == chess.WHITE else 7
    developed = 0.0
    for piece_type in (chess.KNIGHT, chess.BISHOP):
        for square in board.pieces(piece_type, color):
            if chess.square_rank(square) != home_rank:
                developed += 1.0
    king = board.king(color)
    original = chess.E1 if color == chess.WHITE else chess.E8
    if king != original:
        developed += 1.0
    return developed


def _passed_pawn_progress(board: chess.Board, color: chess.Color) -> float:
    best = 0.0
    direction = 1 if color == chess.WHITE else -1
    promotion_rank = 7 if color == chess.WHITE else 0
    for square in board.pieces(chess.PAWN, color):
        file_idx, rank = chess.square_file(square), chess.square_rank(square)
        passed = True
        for enemy_square in board.pieces(chess.PAWN, not color):
            enemy_file = chess.square_file(enemy_square)
            enemy_rank = chess.square_rank(enemy_square)
            if abs(enemy_file - file_idx) <= 1 and (enemy_rank - rank) * direction > 0:
                passed = False
                break
        if passed:
            distance = abs(promotion_rank - rank)
            best = max(best, (8 - distance) / 8)
    return best


def extract_features(board: chess.Board, side: chess.Color) -> dict[str, float]:
    """Return signed strategic features from ``side``'s point of view."""
    other = not side
    mat = _material(board, side) - _material(board, other)
    mobility_board = board.copy(stack=False)
    mobility_board.turn = side
    legal_mobility = mobility_board.legal_moves.count()
    mobility_board.turn = other
    opponent_mobility = mobility_board.legal_moves.count()
    mobility = (legal_mobility - opponent_mobility) / max(1, legal_mobility + opponent_mobility)

    center_score = 0.0
    for square in CENTER:
        occupant = board.piece_at(square)
        if occupant:
            center_score += 1.0 if occupant.color == side else -1.0
        if board.is_attacked_by(side, square):
            center_score += 0.25
        if board.is_attacked_by(other, square):
            center_score -= 0.25

    king = board.king(side)
    king_danger = 0.0
    if king is not None:
        king_danger += 2.0 if board.is_attacked_by(other, king) else 0.0
        king_zone = chess.SquareSet(chess.BB_KING_ATTACKS[king] | chess.BB_SQUARES[king])
        king_danger += min(4, sum(board.is_attacked_by(other, sq) for sq in king_zone)) * 0.35
        forward = 1 if side == chess.WHITE else -1
        rank = chess.square_rank(king)
        file_idx = chess.square_file(king)
        shelter = 0
        for df in (-1, 0, 1):
            f, r = file_idx + df, rank + forward
            if 0 <= f < 8 and 0 <= r < 8:
                pawn = board.piece_at(chess.square(f, r))
                if pawn and pawn.color == side and pawn.piece_type == chess.PAWN:
                    shelter += 1
        king_danger -= shelter * 0.25

    # Approximate active piece reach by controlled squares, excluding pawns/kings.
    activity = 0.0
    for square, piece in board.piece_map().items():
        if piece.color == side and piece.piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
            activity += min(8, len(board.attacks(square))) / 8
        elif piece.color == other and piece.piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
            activity -= min(8, len(board.attacks(square))) / 8

    return {
        "material": mat,
        "mobility": mobility,
        "center": center_score,
        "king_danger": king_danger,
        "hanging": _attacked_value(board, other) - _attacked_value(board, side),
        "development": _development(board, side) - _development(board, other),
        "passed_pawn": _passed_pawn_progress(board, side) - _passed_pawn_progress(board, other),
        "activity": activity,
    }
