"""Command line interface for Chess Expert."""

from __future__ import annotations

import argparse
import chess

from .fuzzy_expert import evaluate
from .mcts import search


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Cờ vua hệ chuyên gia: fuzzy rules + MCTS (không học máy)")
    parser.add_argument("--fen", help="Thế cờ FEN; mặc định là thế xuất phát")
    parser.add_argument("--simulations", type=int, default=500, help="Số mô phỏng MCTS (mặc định: 500)")
    parser.add_argument("--rollout-depth", type=int, default=10, help="Độ sâu rollout tính theo ply (mặc định: 10)")
    parser.add_argument("--time", type=float, default=None, help="Giới hạn thời gian tìm kiếm tính bằng giây")
    parser.add_argument("--seed", type=int, default=None, help="Seed để tái lập lựa chọn ngẫu nhiên")
    parser.add_argument("--play", action="store_true", help="Chơi với máy bằng giao diện dòng lệnh")
    parser.add_argument("--human", choices=("white", "black"), default="white", help="Màu người chơi khi dùng --play")
    return parser.parse_args()


def _print_recommendation(board: chess.Board, simulations: int, rollout_depth: int, time_limit: float | None, seed: int | None) -> chess.Move | None:
    if board.is_game_over(claim_draw=True):
        print(f"Ván đã kết thúc: {board.result(claim_draw=True)} ({board.outcome(claim_draw=True).termination.name})")
        return None
    side = board.turn
    score_before, trace = evaluate(board, side)
    result = search(board, simulations, rollout_depth, time_limit=time_limit, seed=seed)
    assert result is not None
    san = board.san(result.move)
    print(f"Đề xuất cho {'Trắng' if side else 'Đen'}: {san} ({result.move.uci()})")
    print(f"Điểm fuzzy tại gốc: {score_before:+.3f} | Điểm nước chọn: {result.score:+.3f} | "
          f"Mô phỏng: {result.simulations} | Thời gian: {result.elapsed:.2f}s")
    if trace:
        print("Luật fuzzy nổi bật: " + "; ".join(f"{r.name} ({r.strength:.2f})" for r in trace))
    if len(result.candidates) > 1:
        print("Các ứng viên:")
        for move, visits, value in result.candidates:
            print(f"  {board.san(move):8} visits={visits:5} value={value:+.3f}")
    return result.move


def main() -> None:
    args = _parse_args()
    try:
        board = chess.Board(args.fen) if args.fen else chess.Board()
    except ValueError as exc:
        raise SystemExit(f"FEN không hợp lệ: {exc}") from exc
    if not board.is_valid():
        raise SystemExit("Thế cờ không hợp lệ theo luật cờ vua.")

    if not args.play:
        print(board, "\n")
        _print_recommendation(board, args.simulations, args.rollout_depth, args.time, args.seed)
        return

    human_color = chess.WHITE if args.human == "white" else chess.BLACK
    while not board.is_game_over(claim_draw=True):
        print("\n" + str(board) + "\n")
        if board.turn == human_color:
            raw = input("Nước của bạn (SAN/UCI, 'hint' để xin gợi ý, 'quit' để thoát): ").strip()
            if raw.lower() == "quit":
                return
            if raw.lower() == "hint":
                _print_recommendation(board, args.simulations, args.rollout_depth, args.time, args.seed)
                continue
            try:
                try:
                    move = board.parse_san(raw)
                except ValueError:
                    move = chess.Move.from_uci(raw)
                    if move not in board.legal_moves:
                        raise ValueError("Nước đi không hợp lệ")
                board.push(move)
            except ValueError as exc:
                print(f"Không đọc được nước đi: {exc}")
        else:
            move = _print_recommendation(board, args.simulations, args.rollout_depth, args.time, args.seed)
            if move is not None:
                board.push(move)
    print("\n" + str(board) + "\n")
    print(f"Kết quả: {board.result(claim_draw=True)} ({board.outcome(claim_draw=True).termination.name})")


if __name__ == "__main__":
    main()
