"""A small, transparent Sugeno-style fuzzy expert system.

All rules are hand-authored. The evaluator does not train or update its rules.
"""

from __future__ import annotations

from dataclasses import dataclass

import chess

from .features import extract_features


@dataclass(frozen=True)
class Rule:
    name: str
    strength: float
    output: float


def _triangle(x: float, left: float, peak: float, right: float) -> float:
    if x == peak:
        return 1.0
    if x <= left or x >= right:
        return 0.0
    if x < peak:
        return (x - left) / (peak - left)
    return (right - x) / (right - peak)


def _trap(x: float, a: float, b: float, c: float, d: float) -> float:
    if b <= x <= c:
        return 1.0
    if a < x < b:
        return (x - a) / (b - a)
    if c < x < d:
        return (d - x) / (d - c)
    return 0.0


def evaluate(board: chess.Board, side: chess.Color) -> tuple[float, list[Rule]]:
    """Return position score in [-1, 1] for side-to-move perspective and rule trace."""
    outcome = board.outcome(claim_draw=True)
    if outcome:
        if outcome.winner is None:
            return 0.0, [Rule("Thế cờ hòa", 1.0, 0.0)]
        return (1.0 if outcome.winner == side else -1.0), [
            Rule("Kết quả ván cờ đã được xác định", 1.0, 1.0 if outcome.winner == side else -1.0)
        ]

    f = extract_features(board, side)
    # Membership degrees. Inputs are clipped to keep the rule base interpretable.
    material_up = _trap(f["material"], 0.0, 1.5, 4.0, 8.0)
    material_down = _trap(-f["material"], 0.0, 1.5, 4.0, 8.0)
    danger = _trap(f["king_danger"], 0.3, 1.0, 2.5, 4.0)
    safe = _trap(-f["king_danger"], 0.0, 0.5, 1.5, 2.5)
    center = _trap(f["center"], 0.0, 1.0, 2.0, 3.0)
    mobility = _trap(f["mobility"], 0.0, 0.15, 0.4, 0.8)
    activity = _trap(f["activity"], 0.0, 1.0, 2.5, 5.0)
    hanging = _trap(f["hanging"], 0.0, 1.0, 3.0, 6.0)
    development = _trap(f["development"], 0.0, 0.5, 2.0, 4.0)
    passed = _trap(f["passed_pawn"], 0.1, 0.35, 0.7, 1.0)

    rules = [
        Rule("Hơn quân tạo ưu thế vật chất", material_up, 0.72),
        Rule("Kém quân làm giảm ưu thế", material_down, -0.72),
        Rule("Vua đang bị đe dọa", danger, -0.82),
        Rule("Vua tương đối an toàn", safe, 0.18),
        Rule("Kiểm soát trung tâm", center, 0.34),
        Rule("Có nhiều nước đi cơ động", mobility, 0.22),
        Rule("Quân hoạt động tích cực", activity, 0.26),
        Rule("Đối phương có quân dễ bị bắt", hanging, 0.48),
        Rule("Phát triển quân tốt", development, 0.20),
        Rule("Tốt thông có khả năng phong cấp", passed, 0.62),
        Rule("Đang bị chiếu: ưu tiên xử lý an toàn vua", 1.0 if board.is_check() else 0.0, -0.35),
    ]

    # Baseline material term ensures every position has a meaningful estimate.
    material_score = max(-0.8, min(0.8, f["material"] / 10.0))
    numerator = 1.35 * material_score
    denominator = 1.35
    for rule in rules:
        numerator += rule.strength * rule.output
        denominator += rule.strength
    score = max(-0.95, min(0.95, numerator / denominator))
    active = sorted((r for r in rules if r.strength >= 0.2), key=lambda r: r.strength, reverse=True)
    return score, active[:3]
