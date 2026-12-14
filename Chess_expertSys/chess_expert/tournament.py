"""Script chạy độc lập: cho các phiên bản trọng số luật mờ đấu vòng tròn để so sánh/chọn.

Không sửa code của features.py, fuzzy_expert.py hay mcts.py.
Chạy từ thư mục Chess_expertSys:
    python -m chess_expert.tournament
"""

from __future__ import annotations

import argparse
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from itertools import combinations

import chess

from . import mcts as mcts_module
from .features import PIECE_VALUES, extract_features
from .fuzzy_expert import Rule, _trap

# Trọng số gốc đang dùng trong fuzzy_expert.py
BASE_WEIGHTS: dict[str, float] = {
    "king": 0.82,
    "check": 0.35,
    "center": 0.34,
    "mobility": 0.22,
    "activity": 0.26,
    "development": 0.20,
    "passed_pawn": 0.62,
    "structure": 0.25,
    "rim": -0.20,
    "wing": -0.20,
    "castled": 0.30,
    "rooks": 0.20,
    "bishops": 0.15,
    "central": 0.30,
}

# Các phiên bản trọng số đem ra đấu thử
CANDIDATES: dict[str, dict[str, float]] = {
    "baseline": dict(BASE_WEIGHTS),
    "king_passed": {
        **BASE_WEIGHTS,
        "king": 1.15,
        "check": 0.45,
        "passed_pawn": 0.85,
        "mobility": 0.16,
    },
    "center_active": {
        **BASE_WEIGHTS,
        "center": 0.55,
        "activity": 0.42,
        "mobility": 0.34,
        "development": 0.32,
        "rooks": 0.30,
    },
    "balanced_tuned": {
        **BASE_WEIGHTS,
        "king": 0.95,
        "center": 0.45,
        "activity": 0.34,
        "passed_pawn": 0.72,
        "structure": 0.35,
        "castled": 0.38,
        "rooks": 0.28,
    },
}

# Các thế khai cuộc cân bằng (mỗi cặp đấu 2 ván đổi màu Trắng/Đen)
OPENINGS: list[tuple[str, str]] = [
    ("Khởi đầu chuẩn", chess.STARTING_FEN),
    ("Italian", "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3"),
    ("Sicilian", "rnbqkbnr/pp2pppp/3p4/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 3"),
    ("Queen's Gambit", "rnbqkbnr/ppp2ppp/4p3/3p4/2PP4/8/PP2PPPP/RNBQKBNR w KQkq - 0 3"),
]


def evaluate_with_weights(
    board: chess.Board,
    side: chess.Color,
    weights: dict[str, float],
) -> tuple[float, list[Rule]]:
    """Đánh giá thế cờ bằng bộ trọng số `weights` (cùng cấu trúc 28 luật với fuzzy_expert.py)."""
    outcome = board.outcome(claim_draw=True)
    if outcome:
        if outcome.winner is None:
            return 0.0, []
        return (1.0 if outcome.winner == side else -1.0), []

    f = extract_features(board, side)
    other = not side
    king = f["king_danger"] - extract_features(board, other)["king_danger"]

    structure, rim, wing, castled = 0, 0, 0, 0
    opening = board.fullmove_number <= 10
    for color, sign in ((side, 1), (other, -1)):
        files = [chess.square_file(s) for s in board.pieces(chess.PAWN, color)]
        doubled = len(files) - len(set(files))
        isolated = sum(1 for x in files if x - 1 not in files and x + 1 not in files)
        structure -= sign * (doubled + isolated)
        if opening:
            home = 1 if color == chess.WHITE else 6
            rim += sign * sum(chess.square_file(s) in (0, 7) for s in board.pieces(chess.KNIGHT, color))
            wing += sign * sum(
                chess.square_file(s) in (0, 7) and chess.square_rank(s) != home
                for s in board.pieces(chess.PAWN, color)
            )
            back = 0 if color == chess.WHITE else 7
            castled += sign * (board.king(color) in (chess.square(6, back), chess.square(2, back)))

    rooks, bishops, central = 0, 0, 0.0
    heavy = sum(PIECE_VALUES[p.piece_type] for p in board.piece_map().values() if p.piece_type != chess.PAWN)
    endgame = heavy <= 13
    for color, sign in ((side, 1), (other, -1)):
        pawn_files = {chess.square_file(s) for s in board.pieces(chess.PAWN, color)}
        rooks += sign * sum(chess.square_file(s) not in pawn_files for s in board.pieces(chess.ROOK, color))
        bishops += sign * (len(board.pieces(chess.BISHOP, color)) >= 2)
        if endgame:
            k = board.king(color)
            central += sign * (3.5 - max(abs(chess.square_file(k) - 3.5), abs(chess.square_rank(k) - 3.5)))
    if endgame:
        king, f["development"] = 0.0, 0.0
    f.update(structure=structure, rim=rim, wing=wing, castled=castled,
             rooks=rooks, bishops=bishops, central=central)

    inf = math.inf
    check = board.is_check()
    total = (
        _trap(king, 0.0, 3.0, inf, inf) * (-weights["king"])
        + _trap(-king, 0.0, 3.0, inf, inf) * weights["king"]
        + float(check and board.turn == side) * (-weights["check"])
        + float(check and board.turn != side) * weights["check"]
    )
    thresholds = [
        ("center", 0.0, 3.0),
        ("mobility", 0.0, 0.5),
        ("activity", 0.0, 4.0),
        ("development", 0.0, 3.0),
        ("passed_pawn", 0.1, 0.875),
        ("structure", 0.0, 3.0),
        ("rim", 0.0, 1.0),
        ("wing", 0.0, 1.0),
        ("castled", 0.0, 1.0),
        ("rooks", 0.0, 2.0),
        ("bishops", 0.0, 1.0),
        ("central", 0.0, 3.0),
    ]
    for key, low, high in thresholds:
        w = weights[key]
        total += _trap(f[key], low, high, inf, inf) * w
        total += _trap(-f[key], low, high, inf, inf) * (-w)

    return 0.95 * math.tanh(total), []


@dataclass(frozen=True)
class GameTask:
    white_name: str
    black_name: str
    fen: str
    simulations: int
    time_limit: float | None
    max_plies: int


@dataclass(frozen=True)
class GameResult:
    white_name: str
    black_name: str
    white_score: float
    plies: int
    reason: str


def _play_game(task: GameTask) -> GameResult:
    board = chess.Board(task.fen)
    white_w = CANDIDATES[task.white_name]
    black_w = CANDIDATES[task.black_name]
    plies = 0

    while plies < task.max_plies and not board.is_game_over(claim_draw=True):
        active_w = white_w if board.turn == chess.WHITE else black_w
        mcts_module.evaluate = lambda b, s, w=active_w: evaluate_with_weights(b, s, w)
        res = mcts_module.search(board, simulations=task.simulations, time_limit=task.time_limit)
        if res is None:
            break
        board.push(res.move)
        plies += 1

    outcome = board.outcome(claim_draw=True)
    if outcome is not None:
        if outcome.winner is None:
            return GameResult(task.white_name, task.black_name, 0.5, plies, outcome.termination.name)
        return GameResult(
            task.white_name,
            task.black_name,
            1.0 if outcome.winner == chess.WHITE else 0.0,
            plies,
            outcome.termination.name,
        )

    diff = sum(
        PIECE_VALUES[p.piece_type] * (1.0 if p.color == chess.WHITE else -1.0)
        for p in board.piece_map().values()
    )
    if diff >= 4.0:
        return GameResult(task.white_name, task.black_name, 1.0, plies, "ADJUDICATED_MAT")
    if diff <= -4.0:
        return GameResult(task.white_name, task.black_name, 0.0, plies, "ADJUDICATED_MAT")
    return GameResult(task.white_name, task.black_name, 0.5, plies, "MAX_PLIES_DRAW")


def run_tournament(
    simulations: int = 15,
    time_limit: float | None = 0.03,
    max_plies: int = 80,
    workers: int | None = None,
) -> list[dict]:
    tasks: list[GameTask] = []
    for a, b in combinations(CANDIDATES.keys(), 2):
        for _, fen in OPENINGS:
            tasks.append(GameTask(a, b, fen, simulations, time_limit, max_plies))
            tasks.append(GameTask(b, a, fen, simulations, time_limit, max_plies))

    stats = {
        name: {"name": name, "wins": 0, "draws": 0, "losses": 0, "points": 0.0, "games": 0}
        for name in CANDIDATES
    }
    pool_workers = workers or min(16, os.cpu_count() or 4)
    total = len(tasks)
    start = time.monotonic()
    print(f"Đấu vòng tròn {total} ván ({len(CANDIDATES)} phiên bản, {pool_workers} tiến trình)...", flush=True)

    with ProcessPoolExecutor(max_workers=pool_workers) as executor:
        futures = [executor.submit(_play_game, task) for task in tasks]
        for done, fut in enumerate(as_completed(futures), 1):
            res = fut.result()
            w = stats[res.white_name]
            b = stats[res.black_name]
            w["games"] += 1
            b["games"] += 1
            if res.white_score == 1.0:
                w["wins"] += 1
                w["points"] += 1.0
                b["losses"] += 1
            elif res.white_score == 0.0:
                b["wins"] += 1
                b["points"] += 1.0
                w["losses"] += 1
            else:
                w["draws"] += 1
                b["draws"] += 1
                w["points"] += 0.5
                b["points"] += 0.5
            if done % 12 == 0 or done == total:
                print(f"  Tiến độ: {done}/{total} ván ({time.monotonic() - start:.1f}s)", flush=True)

    elapsed = time.monotonic() - start
    ranking = sorted(stats.values(), key=lambda x: (x["points"], x["wins"]), reverse=True)
    print(f"\nKết quả sau {elapsed:.2f}s (simulations={simulations}, time_limit={time_limit}s, max_plies={max_plies}):")
    print("-" * 68)
    print(f"{'Hạng':<5} {'Phiên bản':<18} {'Ván':>4} {'Thắng':>6} {'Hòa':>5} {'Thua':>6} {'Điểm':>7} {'Tỷ lệ':>7}")
    print("-" * 68)
    for idx, row in enumerate(ranking, 1):
        rate = (row["points"] / row["games"] * 100.0) if row["games"] else 0.0
        print(f"{idx:<5} {row['name']:<18} {row['games']:>4} {row['wins']:>6} "
              f"{row['draws']:>5} {row['losses']:>6} {row['points']:>7.1f} {rate:>6.1f}%")
    print("-" * 68)
    print(f"Phiên bản đứng đầu: {ranking[0]['name']}")
    return ranking


def main() -> None:
    parser = argparse.ArgumentParser(description="Đấu vòng tròn các phiên bản trọng số luật mờ")
    parser.add_argument("--simulations", type=int, default=15, help="Ngân sách search mỗi nước (mặc định: 15)")
    parser.add_argument("--time-limit", type=float, default=0.03, help="Giới hạn giây mỗi nước (mặc định: 0.03)")
    parser.add_argument("--max-plies", type=int, default=80, help="Số nửa nước tối đa mỗi ván (mặc định: 80)")
    parser.add_argument("--workers", type=int, default=None, help="Số tiến trình song song")
    args = parser.parse_args()
    run_tournament(
        simulations=args.simulations,
        time_limit=args.time_limit,
        max_plies=args.max_plies,
        workers=args.workers,
    )


if __name__ == "__main__":
    main()

