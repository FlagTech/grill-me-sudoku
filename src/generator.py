import random
from constants import DIFFICULTY_CLUES


def _is_valid(grid: list, row: int, col: int, num: int) -> bool:
    if num in grid[row]:
        return False
    for r in range(9):
        if grid[r][col] == num:
            return False
    br, bc = (row // 3) * 3, (col // 3) * 3
    for r in range(br, br + 3):
        for c in range(bc, bc + 3):
            if grid[r][c] == num:
                return False
    return True


def _fill(grid: list, rng: random.Random) -> bool:
    for row in range(9):
        for col in range(9):
            if grid[row][col] == 0:
                nums = list(range(1, 10))
                rng.shuffle(nums)
                for n in nums:
                    if _is_valid(grid, row, col, n):
                        grid[row][col] = n
                        if _fill(grid, rng):
                            return True
                        grid[row][col] = 0
                return False
    return True


def _count_solutions(grid: list, limit: int = 2) -> int:
    for row in range(9):
        for col in range(9):
            if grid[row][col] == 0:
                count = 0
                for n in range(1, 10):
                    if _is_valid(grid, row, col, n):
                        grid[row][col] = n
                        count += _count_solutions(grid, limit)
                        grid[row][col] = 0
                        if count >= limit:
                            return count
                return count
    return 1


def generate(difficulty: str, seed=None) -> tuple[list, list]:
    rng = random.Random(seed)

    solution = [[0] * 9 for _ in range(9)]
    _fill(solution, rng)

    puzzle = [row[:] for row in solution]
    target_clues = DIFFICULTY_CLUES[difficulty]
    cells = list(range(81))
    rng.shuffle(cells)

    removed = 0
    target_remove = 81 - target_clues

    for idx in cells:
        if removed >= target_remove:
            break
        r, c = divmod(idx, 9)
        backup = puzzle[r][c]
        puzzle[r][c] = 0
        test = [row[:] for row in puzzle]
        if _count_solutions(test) == 1:
            removed += 1
        else:
            puzzle[r][c] = backup

    return puzzle, solution


def generate_daily(date_str: str) -> tuple[list, list]:
    seed = int(date_str.replace("-", ""))
    return generate("hard", seed=seed)
