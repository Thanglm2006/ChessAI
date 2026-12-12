"""A small, transparent Sugeno-style fuzzy expert system.

All rules are hand-authored. The evaluator does not train or update its rules.
"""

from __future__ import annotations

import math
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
    """Return position score in [-1, 1] from the perspective of `side`, plus rule trace."""
    outcome = board.outcome(claim_draw=True)
    if outcome:
        if outcome.winner is None:
            return 0.0, [Rule("Thế cờ hòa", 1.0, 0.0)]
        return (1.0 if outcome.winner == side else -1.0), [
            Rule("Kết quả ván cờ đã được xác định", 1.0, 1.0 if outcome.winner == side else -1.0)
        ]

    f = extract_features(board, side)
    other = not side
    values = {chess.PAWN: 1.0, chess.KNIGHT: 3.2, chess.BISHOP: 3.3,
              chess.ROOK: 5.0, chess.QUEEN: 9.0, chess.KING: 0.0}

    # Quân treo: bên đang đi thử từng nước ăn, hai bên ăn lại bằng quân rẻ nhất.
    best_gain = 0.0
    for move in list(board.legal_moves):
        if not board.is_capture(move):
            continue
        square = move.to_square
        gains = [values[board.piece_type_at(square) or chess.PAWN]]
        line = board.copy(stack=False)
        line.push(move)
        while True:
            replies = list(line.generate_legal_captures(to_mask=chess.BB_SQUARES[square]))
            if not replies:
                break
            reply = min(replies, key=lambda m: values[line.piece_type_at(m.from_square)] or 100.0)
            gains.append(values[line.piece_type_at(square)])
            line.push(reply)
        answer = 0.0
        for gain in reversed(gains[1:]):
            answer = max(0.0, gain - answer)
        best_gain = max(best_gain, gains[0] - answer)
    f["hanging"] = best_gain if board.turn == side else -best_gain

    # An toàn vua: hiệu giữa hai bên.
    king = f["king_danger"] - extract_features(board, other)["king_danger"]

    # Cấu trúc tốt, Mã ở mép, đẩy tốt cánh sớm, nhập thành (tính cho cả hai bên).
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
    # Xe trên cột mở, cặp Tượng, Vua ra giữa ở tàn cuộc.
    rooks, bishops, central = 0, 0, 0.0
    heavy = sum(values[p.piece_type] for p in board.piece_map().values() if p.piece_type != chess.PAWN)
    endgame = heavy <= 13
    for color, sign in ((side, 1), (other, -1)):
        pawn_files = {chess.square_file(s) for s in board.pieces(chess.PAWN, color)}
        rooks += sign * sum(chess.square_file(s) not in pawn_files for s in board.pieces(chess.ROOK, color))
        bishops += sign * (len(board.pieces(chess.BISHOP, color)) >= 2)
        if endgame:
            k = board.king(color)
            central += sign * (3.5 - max(abs(chess.square_file(k) - 3.5), abs(chess.square_rank(k) - 3.5)))
    if endgame:
        king, f["development"] = 0.0, 0.0  # Vua hoạt động, không còn luật khai cuộc
    f.update(structure=structure, rim=rim, wing=wing, castled=castled,
             rooks=rooks, bishops=bishops, central=central)

    # _trap với c = d = vô cực là hàm dốc: ưu thế càng lớn không bị giảm lại.
    inf = math.inf
    check = board.is_check()
    rules = [
        Rule("Hơn quân tạo ưu thế vật chất", _trap(f["material"], 0.0, 9.0, inf, inf), 1.60),
        Rule("Kém quân làm giảm ưu thế", _trap(-f["material"], 0.0, 9.0, inf, inf), -1.60),
        Rule("Vua mình bị đe dọa nhiều hơn", _trap(king, 0.0, 3.0, inf, inf), -0.82),
        Rule("Vua đối phương bị đe dọa nhiều hơn", _trap(-king, 0.0, 3.0, inf, inf), 0.82),
        Rule("Đang bị chiếu", float(check and board.turn == side), -0.35),
        Rule("Đang chiếu đối phương", float(check and board.turn != side), 0.35),
    ]

    # Luật đối xứng: (đặc trưng, a, b, trọng số, tên khi lợi, tên khi bất lợi)
    paired = [
        ("center", 0.0, 3.0, 0.34, "Kiểm soát trung tâm", "Đối phương kiểm soát trung tâm"),
        ("mobility", 0.0, 0.5, 0.22, "Có nhiều nước đi cơ động", "Bị hạn chế nước đi"),
        ("activity", 0.0, 4.0, 0.26, "Quân hoạt động tích cực", "Quân đối phương tích cực hơn"),
        ("hanging", 0.0, 9.0, 1.60, "Sắp ăn lời quân", "Sắp mất quân"),
        ("development", 0.0, 3.0, 0.20, "Phát triển quân tốt", "Chậm phát triển quân"),
        ("passed_pawn", 0.1, 0.875, 0.62, "Tốt thông có khả năng phong cấp", "Tốt thông đối phương nguy hiểm"),
        ("structure", 0.0, 3.0, 0.25, "Cấu trúc tốt vững hơn", "Cấu trúc tốt yếu hơn"),
        ("rim", 0.0, 1.0, -0.20, "Mã của mình ở mép bàn", "Mã đối phương ở mép bàn"),
        ("wing", 0.0, 1.0, -0.20, "Đẩy tốt cánh quá sớm", "Đối phương đẩy tốt cánh sớm"),
        ("castled", 0.0, 1.0, 0.30, "Đã nhập thành", "Đối phương đã nhập thành"),
        ("rooks", 0.0, 2.0, 0.20, "Xe trên cột mở", "Đối phương có Xe trên cột mở"),
        ("bishops", 0.0, 1.0, 0.15, "Có cặp Tượng", "Đối phương có cặp Tượng"),
        ("central", 0.0, 3.0, 0.30, "Vua tích cực ở tàn cuộc", "Vua đối phương tích cực hơn"),
    ]
    for key, low, high, weight, plus, minus in paired:
        rules.append(Rule(plus, _trap(f[key], low, high, inf, inf), weight))
        rules.append(Rule(minus, _trap(-f[key], low, high, inf, inf), -weight))

    # Cộng dồn đóng góp rồi nén bằng tanh, chừa ±1.0 cho thắng/thua thật.
    score = 0.95 * math.tanh(sum(r.strength * r.output for r in rules))
    active = sorted(
        (r for r in rules if abs(r.strength * r.output) >= 0.1),
        key=lambda r: abs(r.strength * r.output),
        reverse=True,
    )
    return score, active[:3]