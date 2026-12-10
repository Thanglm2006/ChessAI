"""Tkinter graphical chess game backed by the fuzzy expert and MCTS."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

import chess

from .fuzzy_expert import evaluate
from .mcts import SearchResult, search

SQUARE_SIZE = 72
BOARD_SIZE = SQUARE_SIZE * 8
LIGHT = "#eee8dc"
DARK = "#79936f"
SELECTED = "#edc85c"
LEGAL = "#90ad63"
LAST_MOVE = "#d9c978"
PIECE_SYMBOLS = {
    "P": "♙", "N": "♘", "B": "♗", "R": "♖", "Q": "♕", "K": "♔",
    "p": "♟", "n": "♞", "b": "♝", "r": "♜", "q": "♛", "k": "♚",
}


class ChessGame:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Chess Expert — Cờ vua hệ chuyên gia")
        self.root.resizable(False, False)
        self.root.configure(bg="#eef1f4")
        style = ttk.Style(root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("App.TFrame", background="#eef1f4")
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("Title.TLabel", background="#eef1f4", foreground="#17212b", font=("TkDefaultFont", 21, "bold"))
        style.configure("Sub.TLabel", background="#eef1f4", foreground="#66727e", font=("TkDefaultFont", 10))
        style.configure("CardTitle.TLabel", background="#ffffff", foreground="#24313d", font=("TkDefaultFont", 11, "bold"))
        style.configure("CardText.TLabel", background="#ffffff", foreground="#56616c", font=("TkDefaultFont", 10))
        style.configure("TButton", padding=(10, 7), font=("TkDefaultFont", 10, "bold"))
        style.configure("TRadiobutton", background="#ffffff", foreground="#34414d")
        style.configure("TSpinbox", padding=5)
        self.board = chess.Board()
        self.human_color = chess.WHITE
        self.mode_var = tk.StringVar(value="human")
        self.auto_play = False
        self.selected: chess.Square | None = None
        self.legal_targets: set[chess.Square] = set()
        self.hint_move: chess.Move | None = None
        self.engine_busy = False
        self.search_token = 0

        outer = ttk.Frame(root, padding=(24, 18, 24, 22), style="App.TFrame")
        outer.grid(row=0, column=0, sticky="nsew")
        header = ttk.Frame(outer, style="App.TFrame")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 16))
        ttk.Label(header, text="Chess Expert", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, text="Cờ vua chiến lược · Fuzzy rules + MCTS", style="Sub.TLabel").grid(row=1, column=0, sticky="w", pady=(2, 0))

        board_frame = tk.Frame(outer, bg="#d5dbe1", padx=8, pady=8)
        board_frame.grid(row=1, column=0, sticky="n")
        self.canvas = tk.Canvas(board_frame, width=BOARD_SIZE, height=BOARD_SIZE, highlightthickness=0, cursor="hand2")
        self.canvas.grid(row=0, column=0)
        self.canvas.bind("<Button-1>", self.on_board_click)

        panel = ttk.Frame(outer, padding=18, style="Card.TFrame")
        panel.grid(row=1, column=1, sticky="nsew", padx=(16, 0))
        panel.columnconfigure(0, weight=1)
        ttk.Label(panel, text="TRẬN ĐẤU", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 10))
        ttk.Label(panel, text="Chế độ", style="CardText.TLabel").grid(row=1, column=0, sticky="w")
        mode_row = ttk.Frame(panel, style="Card.TFrame")
        mode_row.grid(row=2, column=0, sticky="w", pady=(3, 8))
        ttk.Radiobutton(mode_row, text="Người đấu máy", variable=self.mode_var, value="human").grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(mode_row, text="Máy đấu máy", variable=self.mode_var, value="auto").grid(row=1, column=0, sticky="w")
        ttk.Label(panel, text="Bạn chơi quân", style="CardText.TLabel").grid(row=3, column=0, sticky="w")
        self.color_var = tk.StringVar(value="white")
        color_row = ttk.Frame(panel, style="Card.TFrame")
        color_row.grid(row=4, column=0, sticky="w", pady=(3, 10))
        ttk.Radiobutton(color_row, text="Trắng", variable=self.color_var, value="white").grid(row=0, column=0, padx=(0, 8))
        ttk.Radiobutton(color_row, text="Đen", variable=self.color_var, value="black").grid(row=0, column=1)

        ttk.Label(panel, text="Số mô phỏng MCTS", style="CardText.TLabel").grid(row=5, column=0, sticky="w")
        self.simulations_var = tk.IntVar(value=500)
        ttk.Spinbox(panel, from_=50, to=10000, increment=100, textvariable=self.simulations_var, width=12).grid(row=6, column=0, sticky="ew", pady=(4, 12))

        button_row = ttk.Frame(panel, style="Card.TFrame")
        button_row.grid(row=7, column=0, sticky="ew", pady=(0, 7))
        ttk.Button(button_row, text="Ván mới", command=self.new_game).grid(row=0, column=0, sticky="ew", padx=(0, 5))
        ttk.Button(button_row, text="Đi lại", command=self.undo).grid(row=0, column=1, sticky="ew")
        button_row.columnconfigure(0, weight=1)
        button_row.columnconfigure(1, weight=1)
        self.hint_button = ttk.Button(panel, text="Gợi ý nước đi", command=self.request_hint)
        self.hint_button.grid(row=8, column=0, sticky="ew", pady=(0, 14))

        self.auto_button = ttk.Button(panel, text="Tạm dừng tự chơi", command=self.toggle_auto_play)
        self.auto_button.grid(row=9, column=0, sticky="ew", pady=(0, 12))

        ttk.Separator(panel).grid(row=10, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(panel, text="TRẠNG THÁI", style="CardTitle.TLabel").grid(row=11, column=0, sticky="w")
        self.status_var = tk.StringVar(value="Bạn cầm Trắng. Đến lượt Trắng.")
        ttk.Label(panel, textvariable=self.status_var, wraplength=230, justify="left", style="CardText.TLabel").grid(row=12, column=0, sticky="nw", pady=(4, 12))
        ttk.Label(panel, text="GIẢI THÍCH", style="CardTitle.TLabel").grid(row=13, column=0, sticky="w")
        self.explanation_var = tk.StringVar(value="Chọn một quân để xem các ô có thể đi.")
        ttk.Label(panel, textvariable=self.explanation_var, wraplength=230, justify="left", style="CardText.TLabel").grid(row=14, column=0, sticky="nw", pady=(4, 12))
        ttk.Separator(panel).grid(row=15, column=0, sticky="ew", pady=(0, 9))
        ttk.Label(panel, text="LỊCH SỬ NƯỚC ĐI", style="CardTitle.TLabel").grid(row=16, column=0, sticky="w", pady=(0, 5))
        history_frame = ttk.Frame(panel, style="Card.TFrame")
        history_frame.grid(row=17, column=0, sticky="nsew")
        self.history = tk.Listbox(history_frame, height=7, width=30, borderwidth=0, highlightthickness=0,
                                  bg="#f4f6f8", fg="#34414d", selectbackground="#dce6d6",
                                  font=("TkFixedFont", 10), activestyle="none")
        self.history.grid(row=0, column=0, sticky="nsew")
        history_scroll = ttk.Scrollbar(history_frame, orient="vertical", command=self.history.yview)
        history_scroll.grid(row=0, column=1, sticky="ns")
        self.history.configure(yscrollcommand=history_scroll.set)

        self.draw_board()

    def oriented_square(self, file_idx: int, row_idx: int) -> chess.Square:
        if self.human_color == chess.WHITE:
            file_on_board, rank = file_idx, 7 - row_idx
        else:
            file_on_board, rank = 7 - file_idx, row_idx
        return chess.square(file_on_board, rank)

    def square_xy(self, square: chess.Square) -> tuple[int, int]:
        file_idx, rank = chess.square_file(square), chess.square_rank(square)
        if self.human_color == chess.WHITE:
            col, row = file_idx, 7 - rank
        else:
            col, row = 7 - file_idx, rank
        return col * SQUARE_SIZE, row * SQUARE_SIZE

    def draw_board(self) -> None:
        self.canvas.delete("all")
        last = self.board.peek() if self.board.move_stack else None
        last_squares = {last.from_square, last.to_square} if last else set()
        checked_king = self.board.king(self.board.turn) if self.board.is_check() else None
        for row in range(8):
            for col in range(8):
                square = self.oriented_square(col, row)
                x, y = col * SQUARE_SIZE, row * SQUARE_SIZE
                is_light = (chess.square_file(square) + chess.square_rank(square)) % 2 == 1
                fill = LIGHT if is_light else DARK
                if square in last_squares:
                    fill = LAST_MOVE
                if self.hint_move and square == self.hint_move.from_square:
                    fill = "#86b7d8"
                if self.hint_move and square == self.hint_move.to_square:
                    fill = "#48a6cf"
                if square == self.selected:
                    fill = SELECTED
                self.canvas.create_rectangle(x, y, x + SQUARE_SIZE, y + SQUARE_SIZE, fill=fill, outline=fill)
                if square == checked_king:
                    self.canvas.create_rectangle(x + 2, y + 2, x + SQUARE_SIZE - 2, y + SQUARE_SIZE - 2,
                                                 outline="#d65b55", width=4)
                piece = self.board.piece_at(square)
                if square in self.legal_targets:
                    cx, cy = x + SQUARE_SIZE / 2, y + SQUARE_SIZE / 2
                    if piece:
                        self.canvas.create_oval(cx - 25, cy - 25, cx + 25, cy + 25,
                                                outline=LEGAL, width=5)
                    else:
                        self.canvas.create_oval(cx - 8, cy - 8, cx + 8, cy + 8,
                                                fill=LEGAL, outline=LEGAL)
                if piece:
                    symbol = PIECE_SYMBOLS[piece.symbol()]
                    color = "#fffdf4" if piece.color == chess.WHITE else "#202020"
                    outline = "#222222" if piece.color == chess.WHITE else "#e8e8e8"
                    cx, cy = x + SQUARE_SIZE / 2, y + SQUARE_SIZE / 2 - 1
                    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                        self.canvas.create_text(cx + dx, cy + dy, text=symbol,
                                                font=("Arial", 46), fill=outline)
                    self.canvas.create_text(cx, cy, text=symbol, font=("Arial", 46), fill=color)
                if col == 0:
                    rank_label = str(chess.square_rank(square) + 1)
                    label_color = "#f4f1e9" if not is_light else "#6c8062"
                    self.canvas.create_text(x + 5, y + 5, text=rank_label, anchor="nw",
                                            font=("TkDefaultFont", 9, "bold"), fill=label_color)
                if row == 7:
                    file_label = chess.FILE_NAMES[chess.square_file(square)]
                    label_color = "#f4f1e9" if not is_light else "#6c8062"
                    self.canvas.create_text(x + SQUARE_SIZE - 5, y + SQUARE_SIZE - 5,
                                            text=file_label, anchor="se",
                                            font=("TkDefaultFont", 9, "bold"), fill=label_color)
        if self.hint_move:
            x1, y1 = self.square_xy(self.hint_move.from_square)
            x2, y2 = self.square_xy(self.hint_move.to_square)
            self.canvas.create_line(
                x1 + SQUARE_SIZE / 2, y1 + SQUARE_SIZE / 2,
                x2 + SQUARE_SIZE / 2, y2 + SQUARE_SIZE / 2,
                fill="#1685b5", width=5, arrow=tk.LAST, arrowshape=(16, 19, 7),
                capstyle=tk.ROUND, smooth=True,
            )
        self.update_history()

    def update_history(self) -> None:
        self.history.delete(0, tk.END)
        position = self.board.root()
        moves = self.board.move_stack
        for index in range(0, len(moves), 2):
            white_move = moves[index]
            fullmove = (index // 2) + 1
            white_san = position.san(white_move)
            position.push(white_move)
            row = f"{fullmove:>2}. {white_san:<8}"
            if index + 1 < len(moves):
                black_move = moves[index + 1]
                black_san = position.san(black_move)
                position.push(black_move)
                row += black_san
            self.history.insert(tk.END, row)
        if self.history.size():
            self.history.see(tk.END)

    def on_board_click(self, event: tk.Event) -> None:
        if self.mode_var.get() == "auto" or self.engine_busy or self.board.turn != self.human_color or self.board.is_game_over(claim_draw=True):
            return
        square = self.oriented_square(event.x // SQUARE_SIZE, event.y // SQUARE_SIZE)
        if self.selected is not None and square in self.legal_targets:
            self.play_human_move(self.selected, square)
            return
        piece = self.board.piece_at(square)
        if piece and piece.color == self.human_color:
            self.selected = square
            self.legal_targets = {move.to_square for move in self.board.legal_moves if move.from_square == square}
            self.explanation_var.set(f"{piece_name(piece)} tại {chess.square_name(square)}. Các ô xanh là nước hợp lệ.")
        else:
            self.selected = None
            self.legal_targets.clear()
        self.draw_board()

    def play_human_move(self, origin: chess.Square, target: chess.Square) -> None:
        candidates = [m for m in self.board.legal_moves if m.from_square == origin and m.to_square == target]
        if not candidates:
            return
        # For promotion, default to queen; users can immediately play a new game to restart.
        move = next((m for m in candidates if m.promotion == chess.QUEEN), candidates[0])
        self.hint_move = None
        self.board.push(move)
        self.selected = None
        self.legal_targets.clear()
        self.draw_board()
        if self.finish_if_over():
            return
        self.start_engine_turn()

    def new_game(self) -> None:
        self.search_token += 1
        self.engine_busy = False
        self.auto_play = self.mode_var.get() == "auto"
        self.auto_button.configure(state="normal" if self.auto_play else "disabled",
                                   text="Tạm dừng tự chơi")
        self.human_color = chess.WHITE if self.color_var.get() == "white" else chess.BLACK
        self.board.reset()
        self.selected = None
        self.legal_targets.clear()
        self.hint_move = None
        self.explanation_var.set("Chọn một quân để xem các ô có thể đi.")
        self.status_var.set("Hai máy sẵn sàng. Đến lượt Trắng." if self.auto_play else
                            f"Bạn cầm {'Trắng' if self.human_color else 'Đen'}. Đến lượt Trắng.")
        self.draw_board()
        if self.auto_play or self.human_color == chess.BLACK:
            self.start_engine_turn()

    def toggle_auto_play(self) -> None:
        if self.mode_var.get() != "auto":
            return
        self.auto_play = not self.auto_play
        self.auto_button.configure(text="Tạm dừng tự chơi" if self.auto_play else "Tiếp tục tự chơi")
        if self.auto_play and not self.engine_busy:
            self.start_engine_turn()

    def undo(self) -> None:
        if self.engine_busy or not self.board.move_stack:
            return
        self.search_token += 1
        self.selected = None
        self.legal_targets.clear()
        self.hint_move = None
        if self.board.move_stack:
            self.board.pop()
        if self.mode_var.get() != "auto" and self.board.move_stack and self.board.turn != self.human_color:
            self.board.pop()
        self.status_var.set("Đã lùi lại. Đến lượt bạn.")
        self.draw_board()
        if self.mode_var.get() == "auto" and self.auto_play:
            self.start_engine_turn()
        elif self.mode_var.get() != "auto" and self.board.turn != self.human_color:
            self.start_engine_turn()

    def request_hint(self) -> None:
        if self.engine_busy or self.auto_play or self.board.is_game_over(claim_draw=True):
            return
        token = self.search_token
        board_copy = self.board.copy(stack=True)
        self.engine_busy = True
        self.hint_button.configure(state="disabled")
        self.status_var.set("Đang tìm nước gợi ý…")
        self.run_search(board_copy, token, is_hint=True)

    def start_engine_turn(self) -> None:
        if (self.mode_var.get() != "auto" and self.board.turn == self.human_color) or self.board.is_game_over(claim_draw=True):
            self.finish_if_over()
            return
        self.engine_busy = True
        self.hint_button.configure(state="disabled")
        self.status_var.set("Máy đang suy nghĩ…")
        token = self.search_token
        self.run_search(self.board.copy(stack=True), token, is_hint=False)

    def run_search(self, board_copy: chess.Board, token: int, is_hint: bool) -> None:
        try:
            count = max(1, int(self.simulations_var.get()))
        except (ValueError, tk.TclError):
            count = 500

        def worker() -> None:
            try:
                result = search(board_copy, simulations=count, rollout_depth=10, seed=None)
                error = None
            except Exception as exc:  # Surface worker errors in the UI instead of losing the thread.
                result, error = None, str(exc)
            self.root.after(0, lambda: self.on_search_done(token, is_hint, result, error))

        threading.Thread(target=worker, daemon=True).start()

    def on_search_done(self, token: int, is_hint: bool, result: SearchResult | None, error: str | None) -> None:
        if token != self.search_token:
            return
        self.engine_busy = False
        self.hint_button.configure(state="normal")
        if error:
            self.status_var.set("Tìm kiếm gặp lỗi.")
            messagebox.showerror("Lỗi tìm kiếm", error)
            return
        if result is None:
            self.finish_if_over()
            return
        if is_hint:
            san = board_san(self.board, result.move)
            piece = self.board.piece_at(result.move.from_square)
            mover = piece_name(piece) if piece else "Quân cờ"
            origin = chess.square_name(result.move.from_square)
            target = chess.square_name(result.move.to_square)
            self.hint_move = result.move
            self.status_var.set(f"Gợi ý: đi {mover} từ {origin} đến {target} ({san}).")
            score, rules = evaluate(self.board, self.board.turn)
            rule_text = "; ".join(rule.name for rule in rules) or "Chọn biến thể có điểm đánh giá tốt nhất."
            self.explanation_var.set(f"{mover}: {origin} → {target}. Điểm thế cờ {score:+.2f}; {rule_text}")
            self.draw_board()
            return
        # Ignore a stale worker result if the current position changed.
        if (self.mode_var.get() != "auto" and self.board.turn == self.human_color) or result.move not in self.board.legal_moves:
            return
        san = self.board.san(result.move)
        self.hint_move = None
        self.board.push(result.move)
        self.selected = None
        self.legal_targets.clear()
        mover = "Trắng" if not self.board.turn else "Đen"
        self.status_var.set(f"{mover} đi {san}. Đến lượt {'Trắng' if self.board.turn else 'Đen'}.")
        score, rules = evaluate(self.board, not self.board.turn)
        rule_text = ", ".join(rule.name for rule in rules)
        self.explanation_var.set(f"Đánh giá sau nước máy: {score:+.2f}. {rule_text}")
        self.draw_board()
        if not self.finish_if_over() and self.auto_play:
            self.root.after(250, self.start_engine_turn)

    def finish_if_over(self) -> bool:
        if not self.board.is_game_over(claim_draw=True):
            return False
        outcome = self.board.outcome(claim_draw=True)
        if outcome is None:
            return False
        result = self.board.result(claim_draw=True)
        if outcome.winner is None:
            message = f"Ván hòa ({outcome.termination.name})."
        elif self.mode_var.get() != "auto" and outcome.winner == self.human_color:
            message = f"Bạn thắng! ({outcome.termination.name})"
        elif self.mode_var.get() == "auto":
            message = f"Ván tự chơi kết thúc: {'Trắng thắng' if outcome.winner else 'Đen thắng'} ({outcome.termination.name})."
        else:
            message = f"Máy thắng. ({outcome.termination.name})"
        self.status_var.set(f"Ván kết thúc: {result}")
        self.explanation_var.set(message)
        self.draw_board()
        messagebox.showinfo("Kết thúc ván", message)
        return True


def piece_name(piece: chess.Piece) -> str:
    names = {chess.PAWN: "Tốt", chess.KNIGHT: "Mã", chess.BISHOP: "Tượng",
             chess.ROOK: "Xe", chess.QUEEN: "Hậu", chess.KING: "Vua"}
    return names[piece.piece_type]


def board_san(board: chess.Board, move: chess.Move) -> str:
    try:
        return board.san(move)
    except ValueError:
        return move.uci()


def main() -> None:
    root = tk.Tk()
    ChessGame(root)
    root.mainloop()


if __name__ == "__main__":
    main()
