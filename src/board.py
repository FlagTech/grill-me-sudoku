import random


class Board:
    def __init__(self):
        self.given = [[0] * 9 for _ in range(9)]
        self.cells = [[0] * 9 for _ in range(9)]
        self.solution = [[0] * 9 for _ in range(9)]
        self.notes = [[set() for _ in range(9)] for _ in range(9)]
        self._history: list = []
        self._future: list = []

    def load_puzzle(self, given: list, solution: list):
        self.given = [row[:] for row in given]
        self.cells = [row[:] for row in given]
        self.solution = [row[:] for row in solution]
        self.notes = [[set() for _ in range(9)] for _ in range(9)]
        self._history.clear()
        self._future.clear()

    def _snapshot(self):
        return (
            [row[:] for row in self.cells],
            [[s.copy() for s in row] for row in self.notes],
        )

    def _push_history(self):
        self._history.append(self._snapshot())
        self._future.clear()

    def undo(self) -> bool:
        if not self._history:
            return False
        self._future.append(self._snapshot())
        cells, notes = self._history.pop()
        self.cells = cells
        self.notes = notes
        return True

    def redo(self) -> bool:
        if not self._future:
            return False
        self._history.append(self._snapshot())
        cells, notes = self._future.pop()
        self.cells = cells
        self.notes = notes
        return True

    def set_cell(self, row: int, col: int, val: int) -> bool:
        if self.given[row][col] != 0:
            return False
        if self.cells[row][col] == val:
            return False
        self._push_history()
        self.cells[row][col] = val
        if val != 0:
            self.notes[row][col].clear()
        return True

    def toggle_note(self, row: int, col: int, num: int) -> bool:
        if self.given[row][col] != 0 or self.cells[row][col] != 0:
            return False
        self._push_history()
        if num in self.notes[row][col]:
            self.notes[row][col].discard(num)
        else:
            self.notes[row][col].add(num)
        return True

    def erase(self, row: int, col: int) -> bool:
        if self.given[row][col] != 0:
            return False
        if self.cells[row][col] == 0 and not self.notes[row][col]:
            return False
        self._push_history()
        self.cells[row][col] = 0
        self.notes[row][col].clear()
        return True

    def is_given(self, row: int, col: int) -> bool:
        return self.given[row][col] != 0

    def has_conflict(self, row: int, col: int) -> bool:
        val = self.cells[row][col]
        if val == 0:
            return False
        for c in range(9):
            if c != col and self.cells[row][c] == val:
                return True
        for r in range(9):
            if r != row and self.cells[r][col] == val:
                return True
        br, bc = (row // 3) * 3, (col // 3) * 3
        for r in range(br, br + 3):
            for c in range(bc, bc + 3):
                if (r, c) != (row, col) and self.cells[r][c] == val:
                    return True
        return False

    def get_all_conflicts(self) -> set:
        conflicts = set()
        for r in range(9):
            for c in range(9):
                if self.has_conflict(r, c):
                    conflicts.add((r, c))
        return conflicts

    def is_complete(self) -> bool:
        for r in range(9):
            for c in range(9):
                if self.cells[r][c] != self.solution[r][c]:
                    return False
        return True

    def count_remaining(self, num: int) -> int:
        placed = sum(1 for r in range(9) for c in range(9) if self.cells[r][c] == num)
        return 9 - placed

    def get_empty_cells(self) -> list:
        return [
            (r, c)
            for r in range(9)
            for c in range(9)
            if self.cells[r][c] == 0 and not self.given[r][c]
        ]

    def reveal_hint(self) -> tuple | None:
        empty = self.get_empty_cells()
        if not empty:
            return None
        r, c = random.choice(empty)
        self._push_history()
        self.cells[r][c] = self.solution[r][c]
        self.notes[r][c].clear()
        return r, c

    def to_dict(self) -> dict:
        return {
            "given": self.given,
            "cells": self.cells,
            "solution": self.solution,
            "notes": [[sorted(s) for s in row] for row in self.notes],
        }

    def from_dict(self, d: dict):
        self.given = d["given"]
        self.cells = d["cells"]
        self.solution = d["solution"]
        self.notes = [[set(s) for s in row] for row in d["notes"]]
        self._history.clear()
        self._future.clear()
