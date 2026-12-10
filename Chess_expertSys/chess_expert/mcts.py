"""Adversarial Monte Carlo tree search using the fuzzy expert at leaf nodes."""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field

import chess

from .fuzzy_expert import evaluate


@dataclass
class Node:
    board: chess.Board
    move: chess.Move | None = None
    parent: "Node | None" = None
    children: list["Node"] = field(default_factory=list)
    unexpanded: list[chess.Move] = field(default_factory=list)
    visits: int = 0
    value_sum: float = 0.0

    def __post_init__(self) -> None:
        if not self.unexpanded and not self.board.is_game_over(claim_draw=True):
            self.unexpanded = list(self.board.legal_moves)


@dataclass
class SearchResult:
    move: chess.Move
    score: float
    simulations: int
    elapsed: float
    candidates: list[tuple[chess.Move, int, float]]


def _terminal_value(board: chess.Board, root_side: chess.Color) -> float:
    outcome = board.outcome(claim_draw=True)
    if outcome is None:
        raise ValueError("Position is not terminal")
    if outcome.winner is None:
        return 0.0
    return 1.0 if outcome.winner == root_side else -1.0


def _rollout(board: chess.Board, root_side: chess.Color, depth: int, rng: random.Random) -> float:
    state = board.copy(stack=True)
    for _ in range(depth):
        if state.is_game_over(claim_draw=True):
            return _terminal_value(state, root_side)
        moves = list(state.legal_moves)
        # Cheap tactical bias: captures and checks are more likely in a rollout.
        weights: list[float] = []
        for move in moves:
            weight = 1.0
            if state.is_capture(move):
                victim = state.piece_at(move.to_square)
                if victim is None and state.is_en_passant(move):
                    victim_value = 1
                else:
                    victim_value = victim.piece_type if victim else 0
                attacker = state.piece_at(move.from_square)
                attacker_value = attacker.piece_type if attacker else 1
                weight += 1.5 + max(0, victim_value - attacker_value) * 0.35
            state.push(move)
            if state.is_check():
                weight += 1.0
            state.pop()
            weights.append(weight)
        state.push(rng.choices(moves, weights=weights, k=1)[0])
    score, _ = evaluate(state, root_side)
    return score


def search(
    board: chess.Board,
    simulations: int = 500,
    rollout_depth: int = 10,
    exploration: float = 1.4,
    time_limit: float | None = None,
    seed: int | None = None,
) -> SearchResult | None:
    """Search from the current position. Returns None for a terminal position."""
    if board.is_game_over(claim_draw=True):
        return None
    if simulations < 1:
        raise ValueError("simulations must be at least 1")
    root_side = board.turn
    root = Node(board.copy(stack=True))
    rng = random.Random(seed)
    start = time.monotonic()
    completed = 0

    while completed < simulations:
        if time_limit is not None and completed and time.monotonic() - start >= time_limit:
            break
        node = root
        state = board.copy(stack=True)

        # Selection: each side maximizes its own outcome in this zero-sum game.
        while not node.unexpanded and node.children and not state.is_game_over(claim_draw=True):
            maximize = state.turn == root_side
            log_parent = math.log(max(1, node.visits))
            def uct(child: Node) -> float:
                if child.visits == 0:
                    return float("inf")
                mean = child.value_sum / child.visits
                exploitation = mean if maximize else -mean
                return exploitation + exploration * math.sqrt(log_parent / child.visits)
            node = max(node.children, key=uct)
            assert node.move is not None
            state.push(node.move)

        # Expansion
        if node.unexpanded and not state.is_game_over(claim_draw=True):
            move = rng.choice(node.unexpanded)
            node.unexpanded.remove(move)
            state.push(move)
            child = Node(state.copy(stack=True), move=move, parent=node)
            node.children.append(child)
            node = child

        value = _terminal_value(state, root_side) if state.is_game_over(claim_draw=True) else _rollout(
            state, root_side, rollout_depth, rng
        )
        while node is not None:
            node.visits += 1
            node.value_sum += value
            node = node.parent
        completed += 1

    if not root.children:
        # A very short time limit can expire before a simulation; still return legal output.
        move = rng.choice(list(board.legal_moves))
        return SearchResult(move, 0.0, 0, time.monotonic() - start, [(move, 0, 0.0)])
    ranked = sorted(
        root.children,
        key=lambda child: (child.visits, child.value_sum / child.visits if child.visits else -1),
        reverse=True,
    )
    candidates = [
        (child.move, child.visits, child.value_sum / child.visits if child.visits else 0.0)
        for child in ranked[:5]
        if child.move is not None
    ]
    best = ranked[0]
    return SearchResult(
        best.move,
        best.value_sum / best.visits if best.visits else 0.0,
        completed,
        time.monotonic() - start,
        candidates,
    )
