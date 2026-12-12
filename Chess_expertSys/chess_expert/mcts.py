"""Tìm nước đi bằng alpha-beta, chấm lá bằng hệ mờ.

Giữ tên file, hàm search() và SearchResult cũ để CLI/GUI/API không phải sửa.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

import chess

from .features import PIECE_VALUES
from .fuzzy_expert import evaluate

MATE = 10_000.0

@dataclass
class SearchResult:
    move: chess.Move
    score: float
    simulations: int
    elapsed: float
    candidates: list[tuple[chess.Move, int, float]]


class _Stop(Exception):
    pass


def _terminal_value(board: chess.Board, root_side: chess.Color) -> float:
    outcome = board.outcome(claim_draw=True)
    if outcome is None:
        raise ValueError("Position is not terminal")
    if outcome.winner is None:
        return 0.0
    return 1.0 if outcome.winner == root_side else -1.0


def _alphabeta(board, depth, alpha, beta, ply, limits) -> float:
    """Điểm theo bên đang đi. limits = [số lần chấm, ngân sách, hạn giờ, được dừng]."""
    if limits[3] and (limits[0] >= limits[1] or time.monotonic() >= limits[2]):
        raise _Stop
    moves = list(board.legal_moves)
    if not moves:
        return -MATE + ply if board.is_check() else 0.0
    if board.is_insufficient_material() or board.halfmove_clock >= 100 or board.is_repetition(2):
        return 0.0

    best = -MATE
    # Hết độ sâu thì chỉ tính tiếp các nước ăn quân (hoặc đỡ chiếu) rồi mới chấm.
    if depth <= 0 and (not board.is_check() or depth <= -4):
        material = sum(
            PIECE_VALUES[p.piece_type] * (1 if p.color == board.turn else -1)
            for p in board.piece_map().values()
        )
        limits[0] += 1
        best = material + 1.5 * evaluate(board, board.turn)[0]
        if best >= beta or depth <= -6:
            return best
        alpha = max(alpha, best)
        moves = [m for m in moves if board.is_capture(m) or m.promotion]

    # Thử trước: ăn quân lớn bằng quân nhỏ, phong cấp.
    moves.sort(
        key=lambda m: (
            10 * PIECE_VALUES[board.piece_type_at(m.to_square) or chess.PAWN]
            - PIECE_VALUES[board.piece_type_at(m.from_square)] + 20
            if board.is_capture(m) else 0
        ) + (90 if m.promotion == chess.QUEEN else 0),
        reverse=True,
    )
    for move in moves:
        board.push(move)
        score = -_alphabeta(board, depth - 1, -beta, -alpha, ply + 1, limits)
        board.pop()
        best = max(best, score)
        alpha = max(alpha, score)
        if alpha >= beta:
            break
    return best


def search(
    board: chess.Board,
    simulations: int = 500,
    rollout_depth: int = 10,
    exploration: float = 1.4,
    time_limit: float | None = None,
    seed: int | None = None,
) -> SearchResult | None:
    """Search from the current position. Returns None for a terminal position.

    `simulations` x 10 là số thế cờ tối đa được chấm. `rollout_depth` và
    `exploration` chỉ giữ lại cho tương thích, alpha-beta không dùng.
    """
    if board.is_game_over(claim_draw=True):
        return None
    if simulations < 1:
        raise ValueError("simulations must be at least 1")
    start = time.monotonic()

    deadline = start + time_limit if time_limit is not None else math.inf
    limits = [0, simulations * 10, deadline, False]
    scores = {move: 0.0 for move in board.legal_moves}
    order = list(scores)

    for depth in range(1, 21):
        work = board.copy()
        current, alpha = {}, -MATE
        try:
            for move in order:
                work.push(move)
                score = -_alphabeta(work, depth - 1, -MATE, -alpha, 1, limits)
                work.pop()
                # Nước không vượt alpha chỉ có cận trên: xếp sau nước tốt nhất.
                current[move] = score if score > alpha else min(score, alpha - 0.01)
                alpha = max(alpha, score)
        except _Stop:
            break
        scores = current
        order.sort(key=scores.get, reverse=True)
        limits[3] = True  # luôn tính xong độ sâu 1 rồi mới được dừng
        if abs(alpha) > MATE - 100:
            break

    def value(score):  # đổi về [-1, 1] như giao diện cũ mong đợi
        if abs(score) > MATE - 100:
            return math.copysign(1.0, score)
        return 0.95 * math.tanh(score / 4)

    candidates = [
        (move, max(1, round(100 * math.exp(scores[move] - scores[order[0]]))), value(scores[move]))
        for move in order[:5]
    ]
    return SearchResult(order[0], value(scores[order[0]]), limits[0],
                        time.monotonic() - start, candidates)