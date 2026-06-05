import os
import pygame

_BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_FONT_CACHE: dict = {}

_CJK_FONTS = [
    os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", "msjh.ttc"),
    os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", "msjhbd.ttc"),
    os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", "msyh.ttc"),
    os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", "simsun.ttc"),
    os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", "arial.ttf"),
]

_font_path: str | None = None


def _find_font():
    global _font_path
    if _font_path:
        return _font_path
    for p in _CJK_FONTS:
        if os.path.exists(p):
            _font_path = p
            return p
    return None


def get_font(size: int) -> pygame.font.Font:
    key = size
    if key not in _FONT_CACHE:
        path = _find_font()
        try:
            if path:
                _FONT_CACHE[key] = pygame.font.Font(path, size)
            else:
                _FONT_CACHE[key] = pygame.font.SysFont("arial", size)
        except Exception:
            _FONT_CACHE[key] = pygame.font.SysFont(None, size)
    return _FONT_CACHE[key]


def clear_font_cache():
    _FONT_CACHE.clear()


def render_text(surface: pygame.Surface, text: str, size: int, color, cx: int, cy: int,
                anchor: str = "center"):
    font = get_font(size)
    surf = font.render(text, True, color)
    rect = surf.get_rect()
    if anchor == "center":
        rect.center = (cx, cy)
    elif anchor == "midleft":
        rect.midleft = (cx, cy)
    elif anchor == "midright":
        rect.midright = (cx, cy)
    elif anchor == "topleft":
        rect.topleft = (cx, cy)
    surface.blit(surf, rect)
    return rect


def draw_rounded_rect(surface: pygame.Surface, color, rect: pygame.Rect, radius: int = 8,
                       border_color=None, border_width: int = 2):
    pygame.draw.rect(surface, color, rect, border_radius=radius)
    if border_color:
        pygame.draw.rect(surface, border_color, rect, border_width, border_radius=radius)


def draw_button(surface: pygame.Surface, text: str, rect: pygame.Rect, theme: dict,
                hovered: bool = False, active: bool = False, font_size: int = 18) -> pygame.Rect:
    if active:
        color = theme["button_active"]
    elif hovered:
        color = theme["button_hover"]
    else:
        color = theme["button_bg"]
    draw_rounded_rect(surface, color, rect, radius=8)
    render_text(surface, text, font_size, theme["button_text"], rect.centerx, rect.centery)
    return rect


def draw_board(surface: pygame.Surface, board, theme: dict,
               board_rect: pygame.Rect, selected: tuple | None,
               conflicts: set, hint_cell: tuple | None, note_mode: bool):
    cell_w = board_rect.width / 9
    cell_h = board_rect.height / 9
    cell_size = min(cell_w, cell_h)
    ox = board_rect.x + (board_rect.width - cell_size * 9) / 2
    oy = board_rect.y + (board_rect.height - cell_size * 9) / 2

    # Determine related cells for selected
    sel_row = sel_col = sel_box_r = sel_box_c = -1
    sel_val = 0
    if selected:
        sel_row, sel_col = selected
        sel_val = board.cells[sel_row][sel_col]
        sel_box_r = (sel_row // 3) * 3
        sel_box_c = (sel_col // 3) * 3

    # Draw cells
    for r in range(9):
        for c in range(9):
            cx = ox + c * cell_size
            cy = oy + r * cell_size
            cell_rect = pygame.Rect(int(cx), int(cy), int(cell_size) + 1, int(cell_size) + 1)

            # Background color
            if selected and (r, c) == selected:
                bg = theme["cell_selected"]
            elif (r, c) in conflicts:
                bg = theme["cell_conflict"]
            elif hint_cell and (r, c) == hint_cell:
                bg = theme["cell_selected"]
            elif selected:
                is_related = (r == sel_row or c == sel_col or
                               (sel_box_r <= r < sel_box_r + 3 and sel_box_c <= c < sel_box_c + 3))
                is_same_num = sel_val != 0 and board.cells[r][c] == sel_val
                if is_same_num:
                    bg = theme["same_number"]
                elif is_related:
                    bg = theme["cell_related"]
                else:
                    bg = theme["cell_bg"]
            else:
                bg = theme["cell_bg"]

            pygame.draw.rect(surface, bg, cell_rect)

    # Draw grid lines
    total_w = cell_size * 9
    total_h = cell_size * 9
    for i in range(10):
        thick = (i % 3 == 0)
        lw = 3 if thick else 1
        color = theme["grid_thick"] if thick else theme["grid_thin"]
        x = int(ox + i * cell_size)
        y = int(oy + i * cell_size)
        pygame.draw.line(surface, color, (x, int(oy)), (x, int(oy + total_h)), lw)
        pygame.draw.line(surface, color, (int(ox), y), (int(ox + total_w), y), lw)

    # Draw numbers and notes
    num_font_size = max(12, int(cell_size * 0.52))
    note_font_size = max(8, int(cell_size * 0.22))

    for r in range(9):
        for c in range(9):
            cx = int(ox + c * cell_size + cell_size / 2)
            cy = int(oy + r * cell_size + cell_size / 2)
            val = board.cells[r][c]

            if val != 0:
                if board.is_given(r, c):
                    color = theme["given_color"]
                elif (r, c) in conflicts:
                    color = theme["error_color"]
                elif hint_cell and (r, c) == hint_cell:
                    color = theme["hint_color"]
                else:
                    color = theme["player_color"]
                render_text(surface, str(val), num_font_size, color, cx, cy)
            else:
                notes = board.notes[r][c]
                if notes:
                    nf = get_font(note_font_size)
                    for n in range(1, 10):
                        if n in notes:
                            nr = (n - 1) // 3
                            nc = (n - 1) % 3
                            nx = int(ox + c * cell_size + cell_size / 6 + nc * cell_size / 3)
                            ny = int(oy + r * cell_size + cell_size / 6 + nr * cell_size / 3)
                            ns = nf.render(str(n), True, theme["note_color"])
                            nrect = ns.get_rect(center=(nx, ny))
                            surface.blit(ns, nrect)


def draw_numpad(surface: pygame.Surface, board, theme: dict, rect: pygame.Rect,
                hover_num: int | None, note_mode: bool) -> list[tuple[int, pygame.Rect]]:
    """Draw number pad. Returns list of (number, rect) pairs. 0 = erase."""
    from i18n import t
    pad_count = 10  # 1-9 + erase
    pad_w = rect.width / pad_count
    pad_h = rect.height
    cell_size = min(pad_w * 0.88, pad_h * 0.88)
    buttons = []

    for i in range(10):
        num = i + 1 if i < 9 else 0
        bx = rect.x + i * pad_w + pad_w / 2
        by = rect.centery
        br = pygame.Rect(int(bx - cell_size / 2), int(by - cell_size / 2),
                         int(cell_size), int(cell_size))

        remaining = board.count_remaining(num) if num != 0 else None
        hovered = (hover_num == num)
        depleted = (remaining == 0 and num != 0)

        if depleted:
            bg = theme["numpad_bg"]
            text_color = theme["numpad_empty"]
        elif hovered:
            bg = theme["numpad_hover"]
            text_color = theme["numpad_text"]
        else:
            bg = theme["numpad_bg"]
            text_color = theme["numpad_text"]

        draw_rounded_rect(surface, bg, br, radius=6)

        label = str(num) if num != 0 else t("erase")
        fs = max(10, int(cell_size * 0.48)) if num != 0 else max(8, int(cell_size * 0.28))
        render_text(surface, label, fs, text_color, br.centerx, br.centery - (4 if num != 0 else 0))

        if num != 0 and remaining is not None:
            rem_fs = max(7, int(cell_size * 0.2))
            rem_color = theme["numpad_empty"] if depleted else theme["numpad_text"]
            render_text(surface, str(remaining), rem_fs, rem_color,
                        br.centerx, br.centery + int(cell_size * 0.25))

        buttons.append((num, br))

    return buttons


def draw_slider(surface: pygame.Surface, theme: dict, rect: pygame.Rect,
                value: float, label: str) -> tuple[pygame.Rect, pygame.Rect]:
    """Draw a labeled slider. Returns (track_rect, knob_rect)."""
    render_text(surface, label, 16, theme["ui_text"], rect.x, rect.centery, anchor="midleft")

    track_x = rect.x + 80
    track_w = rect.width - 85
    track_rect = pygame.Rect(track_x, rect.centery - 4, track_w, 8)
    fill_rect = pygame.Rect(track_x, rect.centery - 4, int(track_w * value), 8)
    pygame.draw.rect(surface, theme["slider_bg"], track_rect, border_radius=4)
    pygame.draw.rect(surface, theme["slider_fill"], fill_rect, border_radius=4)

    knob_x = track_x + int(track_w * value)
    knob_rect = pygame.Rect(knob_x - 8, rect.centery - 8, 16, 16)
    pygame.draw.circle(surface, theme["slider_knob"],
                       (knob_x, rect.centery), 8)
    return track_rect, knob_rect


def draw_overlay(surface: pygame.Surface, theme: dict) -> pygame.Surface:
    """Draw a semi-transparent overlay and return a temp surface for dialog content."""
    overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    fill = theme["overlay_fill"]
    if len(fill) == 4:
        overlay.fill(fill)
    else:
        overlay.fill((*fill, 150))
    surface.blit(overlay, (0, 0))
    return overlay


def draw_fade(surface: pygame.Surface, alpha: int):
    """Draw a black fade overlay."""
    fade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    fade.fill((0, 0, 0, alpha))
    surface.blit(fade, (0, 0))
