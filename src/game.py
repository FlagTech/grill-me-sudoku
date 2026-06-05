import sys
import pygame

import save
import i18n
from audio import AudioManager
from board import Board
from generator import generate, generate_daily
from ui.themes import get_theme, THEME_ORDER
from ui import renderer as R
from constants import FPS, DIFFICULTIES, DIFFICULTY_HINTS


class App:
    def __init__(self):
        pygame.init()

        self.data = save.load()
        s = self.data["settings"]
        i18n.set_lang(s["language"])

        flags = pygame.RESIZABLE
        if s.get("fullscreen"):
            flags |= pygame.NOFRAME
        self.screen = pygame.display.set_mode((820, 620), flags)
        pygame.display.set_caption(i18n.t("title"))

        self.audio = AudioManager()
        self.audio.apply_settings(s)
        self.audio.start_music()

        self.clock = pygame.time.Clock()

        # Screen state
        self.screen_name = "menu"

        # Game state
        self.board = Board()
        self.difficulty = "easy"
        self.elapsed = 0.0
        self.hints_remaining = 0
        self.used_hints = False
        self.note_mode = False
        self.selected: tuple | None = None
        self.is_daily = False
        self.daily_date = ""
        self.hint_cell: tuple | None = None
        self.hint_timer = 0.0

        # UI
        self._hover: str | None = None
        self._hover_num: int | None = None
        self._drag_slider: str | None = None
        self._layout: dict = {}
        self._last_size = (0, 0)
        self._complete_alpha = 0
        self._complete_flash = 0.0
        self._fade_alpha = 255
        self._fading_in = True

    # ------------------------------------------------------------------ helpers

    def _cfg(self) -> dict:
        return self.data["settings"]

    def _theme(self) -> dict:
        return get_theme(self._cfg()["theme"])

    def _layout_for(self) -> dict:
        W, H = self.screen.get_size()
        if (W, H) == self._last_size:
            return self._layout
        self._last_size = (W, H)
        R.clear_font_cache()

        topbar_h = max(44, int(H * 0.07))
        sidebar_w = max(170, min(220, int(W * 0.27)))
        numpad_h = max(58, int(H * 0.1))
        padding = 8

        avail_w = W - sidebar_w - padding * 3
        avail_h = H - topbar_h - numpad_h - padding * 3
        board_size = min(avail_w, avail_h)
        board_size = max(board_size, 200)

        board_x = padding + (avail_w - board_size) // 2
        board_y = topbar_h + padding + (avail_h - board_size) // 2

        numpad_y = board_y + board_size + padding
        numpad_rect = pygame.Rect(board_x, numpad_y, board_size, numpad_h)

        sidebar_x = W - sidebar_w - padding
        sidebar_rect = pygame.Rect(sidebar_x, topbar_h, sidebar_w, H - topbar_h)

        self._layout = {
            "W": W, "H": H,
            "topbar": pygame.Rect(0, 0, W, topbar_h),
            "board": pygame.Rect(board_x, board_y, board_size, board_size),
            "numpad": numpad_rect,
            "sidebar": sidebar_rect,
            "sidebar_w": sidebar_w,
            "topbar_h": topbar_h,
        }
        return self._layout

    def _autosave(self):
        if self.screen_name in ("game", "paused"):
            self.data["current_game"] = {
                "board": self.board.to_dict(),
                "difficulty": self.difficulty,
                "elapsed": self.elapsed,
                "hints_remaining": self.hints_remaining,
                "used_hints": self.used_hints,
                "note_mode": self.note_mode,
                "is_daily": self.is_daily,
                "daily_date": self.daily_date,
            }
        save.save(self.data)

    def _go(self, screen: str):
        self._fade_alpha = 0
        self._fading_in = True
        self.screen_name = screen
        self._hover = None
        self._hover_num = None

    def _start_game(self, difficulty: str, is_daily: bool = False, date: str = ""):
        self.difficulty = difficulty
        self.is_daily = is_daily
        self.daily_date = date
        self.elapsed = 0.0
        self.hints_remaining = DIFFICULTY_HINTS[difficulty]
        self.used_hints = False
        self.note_mode = False
        self.selected = None
        self.hint_cell = None
        self.hint_timer = 0.0
        self._complete_alpha = 0

        if is_daily:
            puzzle, solution = generate_daily(date)
        else:
            puzzle, solution = generate(difficulty)

        self.board.load_puzzle(puzzle, solution)
        self.data["current_game"] = None
        self._go("game")

    def _load_saved_game(self):
        cg = self.data.get("current_game")
        if not cg:
            return False
        self.board.from_dict(cg["board"])
        # 若存檔的棋盤已完成，視為無效存檔直接清除
        if self.board.is_complete():
            self.data["current_game"] = None
            save.save(self.data)
            return False
        self.difficulty = cg["difficulty"]
        self.elapsed = cg["elapsed"]
        self.hints_remaining = cg["hints_remaining"]
        self.used_hints = cg["used_hints"]
        self.note_mode = cg.get("note_mode", False)
        self.is_daily = cg.get("is_daily", False)
        self.daily_date = cg.get("daily_date", "")
        self.selected = None
        self.hint_cell = None
        self._complete_alpha = 0
        self._go("game")
        return True

    def _complete_game(self):
        diff_key = "daily" if self.is_daily else self.difficulty
        save.record_completion(self.data, diff_key, self.elapsed, not self.used_hints)
        if self.is_daily:
            self.data["daily"][self.daily_date] = {
                "time": self.elapsed,
                "clean": not self.used_hints,
            }
        self.data["current_game"] = None
        save.save(self.data)  # 直接存檔，不透過 _autosave（_autosave 會因 screen_name=="game" 而覆寫）
        self._complete_alpha = 0
        self._complete_flash = 0.0
        self._go("complete")

    def _toggle_fullscreen(self):
        cfg = self._cfg()
        cfg["fullscreen"] = not cfg["fullscreen"]
        if cfg["fullscreen"]:
            self.screen = pygame.display.set_mode(
                self.screen.get_size(), pygame.RESIZABLE | pygame.NOFRAME
            )
        else:
            self.screen = pygame.display.set_mode(
                self.screen.get_size(), pygame.RESIZABLE
            )
        self._layout = {}
        self._autosave()

    # ------------------------------------------------------------------ update

    def _update(self, dt: float):
        if self._fading_in:
            self._fade_alpha = min(255, self._fade_alpha + 255 * dt * 4)
            if self._fade_alpha >= 255:
                self._fading_in = False

        if self.screen_name == "game":
            self.elapsed += dt
            if self.hint_cell:
                self.hint_timer -= dt
                if self.hint_timer <= 0:
                    self.hint_cell = None

            if self._complete_alpha > 0:
                self._complete_flash += dt

        if self.screen_name == "complete":
            self._complete_alpha = min(255, self._complete_alpha + 255 * dt * 2)

    # ------------------------------------------------------------------ draw

    def _draw(self):
        theme = self._theme()
        surf = self.screen
        surf.fill(theme["bg"])

        if self.screen_name == "menu":
            self._draw_menu(surf, theme)
        elif self.screen_name == "difficulty":
            self._draw_difficulty(surf, theme)
        elif self.screen_name == "game":
            self._draw_game(surf, theme)
        elif self.screen_name == "paused":
            self._draw_paused(surf, theme)
        elif self.screen_name == "complete":
            self._draw_complete(surf, theme)
        elif self.screen_name == "stats":
            self._draw_stats(surf, theme)
        elif self.screen_name == "settings":
            self._draw_settings(surf, theme)
        elif self.screen_name == "daily_done":
            self._draw_daily_done(surf, theme)

        # Fade in overlay
        if self._fading_in and self._fade_alpha < 255:
            alpha = int(255 - self._fade_alpha)
            R.draw_fade(surf, alpha)

    def _btn_rect(self, cx: int, cy: int, w: int, h: int) -> pygame.Rect:
        return pygame.Rect(cx - w // 2, cy - h // 2, w, h)

    # ------------------------------------------------------------------ menu

    def _draw_menu(self, surf: pygame.Surface, theme: dict):
        W, H = surf.get_size()
        cx = W // 2

        R.render_text(surf, i18n.t("title"), max(36, H // 10), theme["given_color"], cx, H // 6)

        buttons = [
            ("new_game", i18n.t("new_game")),
            ("continue", i18n.t("continue_game")),
            ("daily", i18n.t("daily")),
            ("stats", i18n.t("stats")),
            ("settings", i18n.t("settings")),
            ("quit", i18n.t("quit")),
        ]

        btn_w, btn_h = min(260, W - 80), max(38, H // 16)
        spacing = btn_h + 10
        start_y = H // 3

        has_save = bool(self.data.get("current_game"))
        for i, (key, label) in enumerate(buttons):
            if key == "continue" and not has_save:
                continue
            r = self._btn_rect(cx, start_y + i * spacing, btn_w, btn_h)
            R.draw_button(surf, label, r, theme,
                          hovered=(self._hover == key), font_size=max(14, btn_h // 2))

        # Theme picker in corner
        self._draw_theme_picker(surf, theme, W - 10, H - 10, anchor="bottomright")

    def _draw_theme_picker(self, surf, theme, x, y, anchor="bottomright"):
        swatches = [("bright", (100, 140, 210)), ("monochrome", (160, 160, 160)),
                    ("dark", (52, 72, 115))]
        r = 12
        gap = 6
        total = len(swatches) * (r * 2 + gap) - gap
        if anchor == "bottomright":
            sx = x - total
            sy = y - r * 2
        else:
            sx, sy = x, y
        for name, color in swatches:
            br = pygame.Rect(sx, sy, r * 2, r * 2)
            pygame.draw.circle(surf, color, br.center, r)
            if self._cfg()["theme"] == name:
                pygame.draw.circle(surf, theme["grid_thick"], br.center, r, 3)
            sx += r * 2 + gap

    # ------------------------------------------------------------------ difficulty

    def _draw_difficulty(self, surf: pygame.Surface, theme: dict):
        W, H = surf.get_size()
        cx = W // 2
        R.render_text(surf, i18n.t("select_difficulty"), max(24, H // 16),
                      theme["ui_text"], cx, H // 5)

        btn_w, btn_h = min(240, W - 80), max(40, H // 14)
        spacing = btn_h + 12
        start_y = H // 3

        for i, diff in enumerate(DIFFICULTIES):
            r = self._btn_rect(cx, start_y + i * spacing, btn_w, btn_h)
            R.draw_button(surf, i18n.t(diff), r, theme,
                          hovered=(self._hover == diff), font_size=max(14, btn_h // 2))

        back_r = self._btn_rect(cx, start_y + len(DIFFICULTIES) * spacing + 10, btn_w, btn_h)
        R.draw_button(surf, i18n.t("back"), back_r, theme,
                      hovered=(self._hover == "back_diff"), font_size=max(14, btn_h // 2))

    # ------------------------------------------------------------------ game

    def _draw_game(self, surf: pygame.Surface, theme: dict):
        L = self._layout_for()
        conflicts = self.board.get_all_conflicts()

        # Top bar
        pygame.draw.rect(surf, theme["topbar_bg"], L["topbar"])
        time_str = save.format_time(self.elapsed)
        R.render_text(surf, time_str, max(16, L["topbar_h"] // 3),
                      theme["timer_text"], 10, L["topbar"].centery, anchor="midleft")
        diff_label = i18n.t("daily_title") if self.is_daily else i18n.t(self.difficulty)
        R.render_text(surf, diff_label, max(14, L["topbar_h"] // 3),
                      theme["ui_text"], L["W"] // 2, L["topbar"].centery)
        pause_r = pygame.Rect(L["W"] - 90, L["topbar"].y + 5,
                              80, L["topbar_h"] - 10)
        R.draw_button(surf, i18n.t("pause"), pause_r, theme,
                      hovered=(self._hover == "pause"), font_size=max(12, L["topbar_h"] // 3))

        # Board
        R.draw_board(surf, self.board, theme, L["board"],
                     self.selected, conflicts, self.hint_cell, self.note_mode)

        # Number pad
        self._numpad_buttons = R.draw_numpad(
            surf, self.board, theme, L["numpad"], self._hover_num, self.note_mode
        )

        # Sidebar
        self._draw_sidebar(surf, theme, L)

    def _draw_sidebar(self, surf: pygame.Surface, theme: dict, L: dict):
        sr = L["sidebar"]
        pygame.draw.rect(surf, theme["sidebar_bg"], sr)

        buttons = []
        y = sr.y + 12
        bw = sr.width - 16
        bx = sr.x + 8
        bh = max(32, int(L["H"] * 0.055))

        def sbtn(key, label):
            nonlocal y
            r = pygame.Rect(bx, y, bw, bh)
            R.draw_button(surf, label, r, theme,
                          hovered=(self._hover == key), font_size=max(12, bh // 2))
            buttons.append((key, r))
            y += bh + 8

        # Hint button
        hint_label = f"{i18n.t('hint')}  ({self.hints_remaining})"
        sbtn("hint", hint_label)

        # Notes toggle
        notes_label = i18n.t("notes_on") if self.note_mode else i18n.t("notes_off")
        sbtn("notes", notes_label)

        # Undo / Redo
        sbtn("undo", i18n.t("undo"))
        sbtn("redo", i18n.t("redo"))

        y += 4
        sbtn("new_game_s", i18n.t("new_game"))
        sbtn("settings_s", i18n.t("settings"))
        sbtn("stats_s", i18n.t("stats"))

        self._sidebar_buttons = buttons

    # ------------------------------------------------------------------ pause

    def _draw_paused(self, surf: pygame.Surface, theme: dict):
        self._draw_game(surf, theme)
        R.draw_overlay(surf, theme)

        W, H = surf.get_size()
        cx, cy = W // 2, H // 2
        panel_w, panel_h = min(300, W - 60), min(280, H - 60)
        panel = pygame.Rect(cx - panel_w // 2, cy - panel_h // 2, panel_w, panel_h)
        R.draw_rounded_rect(surf, theme["overlay_bg"], panel, radius=16,
                             border_color=theme["overlay_border"])

        R.render_text(surf, i18n.t("paused"), max(22, panel_h // 8),
                      theme["ui_text"], cx, panel.y + panel_h // 6)

        bw, bh = panel_w - 40, max(38, panel_h // 6)
        gap = bh + 10
        sy = panel.centery - gap

        for key, label in [("resume", i18n.t("resume")),
                            ("restart", i18n.t("restart")),
                            ("main_menu", i18n.t("main_menu"))]:
            r = self._btn_rect(cx, sy, bw, bh)
            R.draw_button(surf, label, r, theme,
                          hovered=(self._hover == key), font_size=max(14, bh // 2))
            sy += gap

    # ------------------------------------------------------------------ complete

    def _draw_complete(self, surf: pygame.Surface, theme: dict):
        self._draw_game(surf, theme)

        overlay = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, min(150, int(self._complete_alpha * 0.6))))
        surf.blit(overlay, (0, 0))

        W, H = surf.get_size()
        cx, cy = W // 2, H // 2
        panel_w, panel_h = min(340, W - 60), min(320, H - 60)
        panel = pygame.Rect(cx - panel_w // 2, cy - panel_h // 2, panel_w, panel_h)

        panel_surf = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
        bg = theme["overlay_bg"]
        panel_surf.fill((*bg, min(240, self._complete_alpha)))
        surf.blit(panel_surf, panel.topleft)
        pygame.draw.rect(surf, theme["overlay_border"], panel, 2, border_radius=16)

        diff_key = "daily" if self.is_daily else self.difficulty
        stats = self.data["stats"][diff_key]

        R.render_text(surf, i18n.t("complete_title"), max(22, panel_h // 8),
                      theme["complete_color"], cx, panel.y + panel_h // 8)

        clean_label = i18n.t("complete_clean") if not self.used_hints else i18n.t("complete_hint")
        R.render_text(surf, clean_label, max(14, panel_h // 14),
                      theme["note_color"], cx, panel.y + panel_h // 4)

        time_str = save.format_time(self.elapsed)
        R.render_text(surf, f"{i18n.t('time_label')}: {time_str}", max(18, panel_h // 10),
                      theme["ui_text"], cx, panel.y + panel_h * 0.4)
        best = save.format_time(stats["best_time"])
        R.render_text(surf, f"{i18n.t('best_time')}: {best}", max(14, panel_h // 14),
                      theme["timer_text"], cx, panel.y + panel_h * 0.54)

        bw, bh = panel_w - 40, max(36, panel_h // 7)
        gap = bh + 8
        sy = panel.y + panel_h - gap * 2 - 12

        for key, label in [("next_game", i18n.t("next_game")),
                            ("main_menu_c", i18n.t("main_menu"))]:
            r = self._btn_rect(cx, sy, bw, bh)
            R.draw_button(surf, label, r, theme,
                          hovered=(self._hover == key), font_size=max(14, bh // 2))
            sy += gap

    # ------------------------------------------------------------------ stats

    def _draw_stats(self, surf: pygame.Surface, theme: dict):
        W, H = surf.get_size()
        cx = W // 2
        R.render_text(surf, i18n.t("stats"), max(24, H // 14),
                      theme["ui_text"], cx, H // 10)

        headers = [i18n.t("best_time"), i18n.t("avg_time"),
                   i18n.t("games_won"), i18n.t("win_rate"), i18n.t("clean_wins")]
        diffs = DIFFICULTIES + ["daily"]
        col_w = (W - 80) // (len(headers) + 1)
        row_h = max(28, (H - 200) // (len(diffs) + 2))
        table_x = 40
        table_y = H // 5

        # Header row
        R.render_text(surf, "", 14, theme["ui_text"], table_x, table_y, anchor="midleft")
        for j, h in enumerate(headers):
            R.render_text(surf, h, max(11, row_h // 2), theme["note_color"],
                          table_x + (j + 1) * col_w + col_w // 2, table_y)

        for i, diff in enumerate(diffs):
            ry = table_y + (i + 1) * row_h
            st = self.data["stats"][diff]
            if i % 2 == 0:
                pygame.draw.rect(surf, theme["cell_related"],
                                 pygame.Rect(table_x - 5, ry - row_h // 2, W - 70, row_h))
            label = i18n.t("daily_title") if diff == "daily" else i18n.t(diff)
            R.render_text(surf, label, max(13, row_h // 2), theme["ui_text"],
                          table_x, ry, anchor="midleft")
            vals = [
                save.format_time(st["best_time"]),
                save.avg_time(st),
                str(st["games_won"]),
                save.win_rate(st),
                str(st["clean_wins"]),
            ]
            for j, v in enumerate(vals):
                R.render_text(surf, v, max(13, row_h // 2), theme["player_color"],
                              table_x + (j + 1) * col_w + col_w // 2, ry)

        bw, bh = min(160, W // 3), max(36, H // 16)
        back_r = self._btn_rect(cx, H - bh - 20, bw, bh)
        R.draw_button(surf, i18n.t("back"), back_r, theme,
                      hovered=(self._hover == "back_stats"), font_size=max(14, bh // 2))

    # ------------------------------------------------------------------ settings

    def _draw_settings(self, surf: pygame.Surface, theme: dict):
        W, H = surf.get_size()
        cx = W // 2
        R.render_text(surf, i18n.t("settings"), max(24, H // 14),
                      theme["ui_text"], cx, H // 10)

        cfg = self._cfg()
        row_h = max(42, H // 14)
        bw = min(280, W - 80)
        sx = cx - bw // 2
        y = H // 5

        # Theme
        R.render_text(surf, i18n.t("theme"), max(14, row_h // 3),
                      theme["ui_text"], sx, y, anchor="midleft")
        theme_bw = bw // 3 - 4
        for i, tn in enumerate(THEME_ORDER):
            tr = pygame.Rect(sx + i * (theme_bw + 4), y + 20, theme_bw, max(30, row_h // 2))
            active = cfg["theme"] == tn
            R.draw_button(surf, i18n.t(tn), tr, theme,
                          hovered=(self._hover == f"theme_{tn}"),
                          active=active, font_size=max(11, tr.height // 2))
        y += row_h + 10

        # Language
        R.render_text(surf, i18n.t("language"), max(14, row_h // 3),
                      theme["ui_text"], sx, y, anchor="midleft")
        lang_bw = bw // 2 - 4
        for i, (lk, ll) in enumerate([("zh", i18n.t("zh_label")), ("en", i18n.t("en_label"))]):
            lr = pygame.Rect(sx + i * (lang_bw + 4), y + 20, lang_bw, max(30, row_h // 2))
            active = cfg["language"] == lk
            R.draw_button(surf, ll, lr, theme,
                          hovered=(self._hover == f"lang_{lk}"),
                          active=active, font_size=max(11, lr.height // 2))
        y += row_h + 10

        # Music volume
        music_r = pygame.Rect(sx, y, bw, max(28, row_h // 2))
        track_r, _ = R.draw_slider(surf, theme, music_r, cfg["music_vol"], i18n.t("music_vol"))
        self._music_track = track_r
        y += row_h // 2 + 14

        # SFX volume
        sfx_r = pygame.Rect(sx, y, bw, max(28, row_h // 2))
        track_r2, _ = R.draw_slider(surf, theme, sfx_r, cfg["sfx_vol"], i18n.t("sfx_vol"))
        self._sfx_track = track_r2
        y += row_h // 2 + 14

        # Mute
        mute_label = i18n.t("unmute") if cfg["muted"] else i18n.t("mute")
        mute_r = pygame.Rect(sx, y, bw // 2 - 4, max(32, row_h // 2))
        R.draw_button(surf, mute_label, mute_r, theme,
                      hovered=(self._hover == "mute"),
                      active=cfg["muted"], font_size=max(12, mute_r.height // 2))
        y += row_h // 2 + 14

        # Fullscreen
        fs_r = pygame.Rect(sx, y, bw // 2 - 4, max(32, row_h // 2))
        R.draw_button(surf, i18n.t("fullscreen"), fs_r, theme,
                      hovered=(self._hover == "fullscreen"),
                      active=cfg.get("fullscreen", False),
                      font_size=max(12, fs_r.height // 2))
        y += row_h // 2 + 20

        bh = max(36, H // 16)
        back_r = self._btn_rect(cx, H - bh - 20, min(160, W // 3), bh)
        R.draw_button(surf, i18n.t("back"), back_r, theme,
                      hovered=(self._hover == "back_settings"),
                      font_size=max(14, bh // 2))

    # ------------------------------------------------------------------ daily done

    def _draw_daily_done(self, surf: pygame.Surface, theme: dict):
        W, H = surf.get_size()
        cx = W // 2
        R.render_text(surf, i18n.t("daily_title"), max(28, H // 10),
                      theme["ui_text"], cx, H // 3)
        R.render_text(surf, i18n.t("daily_done"), max(18, H // 16),
                      theme["complete_color"], cx, H // 2)
        R.render_text(surf, i18n.t("daily_done_sub"), max(14, H // 20),
                      theme["note_color"], cx, H // 2 + 40)
        bh = max(36, H // 16)
        back_r = self._btn_rect(cx, H * 2 // 3, min(160, W // 3), bh)
        R.draw_button(surf, i18n.t("back"), back_r, theme,
                      hovered=(self._hover == "back_daily"),
                      font_size=max(14, bh // 2))

    # ------------------------------------------------------------------ events

    def _handle_motion(self, pos: tuple):
        self._hover = None
        self._hover_num = None
        self._handle_hover(pos)

        if self._drag_slider:
            self._handle_slider_drag(pos)

    def _handle_hover(self, pos: tuple):
        W, H = self.screen.get_size()
        cx = W // 2

        if self.screen_name == "menu":
            btn_w, btn_h = min(260, W - 80), max(38, H // 16)
            spacing = btn_h + 10
            start_y = H // 3
            has_save = bool(self.data.get("current_game"))
            keys = ["new_game", "continue", "daily", "stats", "settings", "quit"]
            for i, k in enumerate(keys):
                if k == "continue" and not has_save:
                    continue
                r = self._btn_rect(cx, start_y + i * spacing, btn_w, btn_h)
                if r.collidepoint(pos):
                    self._hover = k
                    return
            # Theme picker
            swatches = ["bright", "monochrome", "dark"]
            sw_r, sw_g = 12, 6
            total = len(swatches) * (sw_r * 2 + sw_g) - sw_g
            sx = W - 10 - total
            sy = H - 10 - sw_r * 2
            for name in swatches:
                br = pygame.Rect(sx, sy, sw_r * 2, sw_r * 2)
                if br.collidepoint(pos):
                    self._hover = f"theme_swatch_{name}"
                    return
                sx += sw_r * 2 + sw_g

        elif self.screen_name == "difficulty":
            btn_w, btn_h = min(240, W - 80), max(40, H // 14)
            spacing = btn_h + 12
            start_y = H // 3
            for i, diff in enumerate(DIFFICULTIES):
                r = self._btn_rect(cx, start_y + i * spacing, btn_w, btn_h)
                if r.collidepoint(pos):
                    self._hover = diff
                    return
            back_r = self._btn_rect(cx, start_y + len(DIFFICULTIES) * spacing + 10, btn_w, btn_h)
            if back_r.collidepoint(pos):
                self._hover = "back_diff"

        elif self.screen_name == "game":
            if hasattr(self, "_sidebar_buttons"):
                for key, r in self._sidebar_buttons:
                    if r.collidepoint(pos):
                        self._hover = key
                        return
            L = self._layout_for()
            pause_r = pygame.Rect(L["W"] - 90, L["topbar"].y + 5, 80, L["topbar_h"] - 10)
            if pause_r.collidepoint(pos):
                self._hover = "pause"
                return
            if hasattr(self, "_numpad_buttons"):
                for num, r in self._numpad_buttons:
                    if r.collidepoint(pos):
                        self._hover_num = num
                        return

        elif self.screen_name == "paused":
            panel_w, panel_h = min(300, W - 60), min(280, H - 60)
            bw, bh = panel_w - 40, max(38, panel_h // 6)
            gap = bh + 10
            sy = H // 2 - gap
            for key in ["resume", "restart", "main_menu"]:
                r = self._btn_rect(cx, sy, bw, bh)
                if r.collidepoint(pos):
                    self._hover = key
                    return
                sy += gap

        elif self.screen_name == "complete":
            panel_w, panel_h = min(340, W - 60), min(320, H - 60)
            bw, bh = panel_w - 40, max(36, panel_h // 7)
            gap = bh + 8
            sy = H // 2 + panel_h // 2 - gap * 2 - 12
            for key in ["next_game", "main_menu_c"]:
                r = self._btn_rect(cx, sy, bw, bh)
                if r.collidepoint(pos):
                    self._hover = key
                    return
                sy += gap

        elif self.screen_name == "stats":
            bw, bh = min(160, W // 3), max(36, H // 16)
            back_r = self._btn_rect(cx, H - bh - 20, bw, bh)
            if back_r.collidepoint(pos):
                self._hover = "back_stats"

        elif self.screen_name == "settings":
            self._check_settings_hover(pos, W, H, cx)

        elif self.screen_name == "daily_done":
            bh = max(36, H // 16)
            back_r = self._btn_rect(cx, H * 2 // 3, min(160, W // 3), bh)
            if back_r.collidepoint(pos):
                self._hover = "back_daily"

    def _check_settings_hover(self, pos, W, H, cx):
        cfg = self._cfg()
        row_h = max(42, H // 14)
        bw = min(280, W - 80)
        sx = cx - bw // 2
        y = H // 5

        theme_bw = bw // 3 - 4
        for i, tn in enumerate(THEME_ORDER):
            tr = pygame.Rect(sx + i * (theme_bw + 4), y + 20, theme_bw, max(30, row_h // 2))
            if tr.collidepoint(pos):
                self._hover = f"theme_{tn}"
                return
        y += row_h + 10

        lang_bw = bw // 2 - 4
        for i, lk in enumerate(["zh", "en"]):
            lr = pygame.Rect(sx + i * (lang_bw + 4), y + 20, lang_bw, max(30, row_h // 2))
            if lr.collidepoint(pos):
                self._hover = f"lang_{lk}"
                return
        y += row_h + 10

        music_r = pygame.Rect(sx, y, bw, max(28, row_h // 2))
        if music_r.collidepoint(pos) or self._drag_slider == "music":
            self._hover = "music_slider"
        y += row_h // 2 + 14

        sfx_r = pygame.Rect(sx, y, bw, max(28, row_h // 2))
        if sfx_r.collidepoint(pos) or self._drag_slider == "sfx":
            self._hover = "sfx_slider"
        y += row_h // 2 + 14

        mute_r = pygame.Rect(sx, y, bw // 2 - 4, max(32, row_h // 2))
        if mute_r.collidepoint(pos):
            self._hover = "mute"
            return
        y += row_h // 2 + 14

        fs_r = pygame.Rect(sx, y, bw // 2 - 4, max(32, row_h // 2))
        if fs_r.collidepoint(pos):
            self._hover = "fullscreen"
            return

        bh = max(36, H // 16)
        back_r = self._btn_rect(cx, H - bh - 20, min(160, W // 3), bh)
        if back_r.collidepoint(pos):
            self._hover = "back_settings"

    def _handle_slider_drag(self, pos: tuple):
        if not self._drag_slider:
            return
        cfg = self._cfg()
        W, H = self.screen.get_size()
        cx = W // 2
        row_h = max(42, H // 14)
        bw = min(280, W - 80)
        sx = cx - bw // 2
        y = H // 5 + row_h + 10 + row_h + 10

        track_x = sx + 80
        track_w = bw - 85
        val = max(0.0, min(1.0, (pos[0] - track_x) / track_w))

        if self._drag_slider == "music":
            cfg["music_vol"] = val
            self.audio.set_music_vol(val)
        elif self._drag_slider == "sfx":
            cfg["sfx_vol"] = val
            self.audio.set_sfx_vol(val)

    def _handle_click(self, pos: tuple, button: int):
        if button != 1:
            return
        sn = self.screen_name
        W, H = self.screen.get_size()
        cx = W // 2

        if sn == "menu":
            self._click_menu(pos, W, H, cx)
        elif sn == "difficulty":
            self._click_difficulty(pos, W, H, cx)
        elif sn == "game":
            self._click_game(pos)
        elif sn == "paused":
            self._click_paused(pos, W, H, cx)
        elif sn == "complete":
            self._click_complete(pos, W, H, cx)
        elif sn == "stats":
            bw, bh = min(160, W // 3), max(36, H // 16)
            if self._btn_rect(cx, H - bh - 20, bw, bh).collidepoint(pos):
                self.audio.play("click")
                self._go("menu")
        elif sn == "settings":
            self._click_settings(pos, W, H, cx)
        elif sn == "daily_done":
            bh = max(36, H // 16)
            if self._btn_rect(cx, H * 2 // 3, min(160, W // 3), bh).collidepoint(pos):
                self.audio.play("click")
                self._go("menu")

    def _click_menu(self, pos, W, H, cx):
        btn_w, btn_h = min(260, W - 80), max(38, H // 16)
        spacing = btn_h + 10
        start_y = H // 3
        has_save = bool(self.data.get("current_game"))

        def at(i): return self._btn_rect(cx, start_y + i * spacing, btn_w, btn_h)

        if at(0).collidepoint(pos):
            self.audio.play("click"); self._go("difficulty")
        elif has_save and at(1).collidepoint(pos):
            self.audio.play("click"); self._load_saved_game()
        elif at(2).collidepoint(pos):
            self.audio.play("click")
            today = save.today_str()
            if today in self.data.get("daily", {}):
                self._go("daily_done")
            else:
                self._start_game("hard", is_daily=True, date=today)
        elif at(3).collidepoint(pos):
            self.audio.play("click"); self._go("stats")
        elif at(4).collidepoint(pos):
            self.audio.play("click"); self._go("settings")
        elif at(5).collidepoint(pos):
            self._autosave(); pygame.quit(); sys.exit()
        else:
            # Theme swatches
            swatches = ["bright", "monochrome", "dark"]
            sw_r, sw_g = 12, 6
            total = len(swatches) * (sw_r * 2 + sw_g) - sw_g
            sx = W - 10 - total
            sy = H - 10 - sw_r * 2
            for name in swatches:
                br = pygame.Rect(sx, sy, sw_r * 2, sw_r * 2)
                if br.collidepoint(pos):
                    self.audio.play("click")
                    self._cfg()["theme"] = name
                    self._autosave()
                    return
                sx += sw_r * 2 + sw_g

    def _click_difficulty(self, pos, W, H, cx):
        btn_w, btn_h = min(240, W - 80), max(40, H // 14)
        spacing = btn_h + 12
        start_y = H // 3
        for i, diff in enumerate(DIFFICULTIES):
            if self._btn_rect(cx, start_y + i * spacing, btn_w, btn_h).collidepoint(pos):
                self.audio.play("click")
                self._start_game(diff)
                return
        back_r = self._btn_rect(cx, start_y + len(DIFFICULTIES) * spacing + 10, btn_w, btn_h)
        if back_r.collidepoint(pos):
            self.audio.play("click"); self._go("menu")

    def _click_game(self, pos: tuple):
        L = self._layout_for()

        # Pause button
        pause_r = pygame.Rect(L["W"] - 90, L["topbar"].y + 5, 80, L["topbar_h"] - 10)
        if pause_r.collidepoint(pos):
            self.audio.play("click"); self._go("paused"); return

        # Sidebar buttons
        if hasattr(self, "_sidebar_buttons"):
            for key, r in self._sidebar_buttons:
                if r.collidepoint(pos):
                    self._click_sidebar(key)
                    return

        # Number pad
        if hasattr(self, "_numpad_buttons"):
            for num, r in self._numpad_buttons:
                if r.collidepoint(pos):
                    self._input_number(num)
                    return

        # Board click
        bd = L["board"]
        cell_size = bd.width / 9
        bx = bd.x + (bd.width - cell_size * 9) / 2
        by = bd.y + (bd.height - cell_size * 9) / 2
        if bd.collidepoint(pos):
            col = int((pos[0] - bx) / cell_size)
            row = int((pos[1] - by) / cell_size)
            if 0 <= row < 9 and 0 <= col < 9:
                if self.selected == (row, col):
                    self.selected = None
                else:
                    self.selected = (row, col)

    def _click_sidebar(self, key: str):
        if key == "hint":
            if self.hints_remaining > 0 and self.selected:
                result = self.board.reveal_hint()
                if result:
                    self.hints_remaining -= 1
                    self.used_hints = True
                    self.hint_cell = result
                    self.hint_timer = 2.0
                    self.audio.play("hint")
                    if self.board.is_complete():
                        self._complete_game()
            elif self.hints_remaining <= 0:
                self.audio.play("error")
        elif key == "notes":
            self.note_mode = not self.note_mode
            self.audio.play("click")
        elif key == "undo":
            if self.board.undo():
                self.audio.play("undo")
        elif key == "redo":
            if self.board.redo():
                self.audio.play("click")
        elif key == "new_game_s":
            self.audio.play("click"); self._autosave(); self._go("difficulty")
        elif key == "settings_s":
            self.audio.play("click"); self._autosave(); self._go("settings")
        elif key == "stats_s":
            self.audio.play("click"); self._go("stats")

    def _input_number(self, num: int):
        if self.selected is None:
            return
        row, col = self.selected
        if self.board.is_given(row, col):
            return
        if num == 0:
            changed = self.board.erase(row, col)
            if changed:
                self.audio.play("click")
        elif self.note_mode:
            if self.board.toggle_note(row, col, num):
                self.audio.play("note")
        else:
            if self.board.set_cell(row, col, num):
                if self.board.has_conflict(row, col):
                    self.audio.play("error")
                else:
                    self.audio.play("click")
                if self.board.is_complete():
                    self._complete_game()

    def _click_paused(self, pos, W, H, cx):
        panel_w, panel_h = min(300, W - 60), min(280, H - 60)
        bw, bh = panel_w - 40, max(38, panel_h // 6)
        gap = bh + 10
        sy = H // 2 - gap
        for key in ["resume", "restart", "main_menu"]:
            r = self._btn_rect(cx, sy, bw, bh)
            if r.collidepoint(pos):
                self.audio.play("click")
                if key == "resume":
                    self._go("game")
                elif key == "restart":
                    self._start_game(self.difficulty, self.is_daily, self.daily_date)
                elif key == "main_menu":
                    self._autosave(); self._go("menu")
                return
            sy += gap

    def _click_complete(self, pos, W, H, cx):
        panel_w, panel_h = min(340, W - 60), min(320, H - 60)
        bw, bh = panel_w - 40, max(36, panel_h // 7)
        gap = bh + 8
        sy = H // 2 + panel_h // 2 - gap * 2 - 12
        for key in ["next_game", "main_menu_c"]:
            r = self._btn_rect(cx, sy, bw, bh)
            if r.collidepoint(pos):
                self.audio.play("click")
                if key == "next_game":
                    self._start_game(self.difficulty)
                else:
                    self._go("menu")
                return
            sy += gap

    def _click_settings(self, pos, W, H, cx):
        cfg = self._cfg()
        row_h = max(42, H // 14)
        bw = min(280, W - 80)
        sx = cx - bw // 2
        y = H // 5

        theme_bw = bw // 3 - 4
        for i, tn in enumerate(THEME_ORDER):
            tr = pygame.Rect(sx + i * (theme_bw + 4), y + 20, theme_bw, max(30, row_h // 2))
            if tr.collidepoint(pos):
                self.audio.play("click"); cfg["theme"] = tn; return
        y += row_h + 10

        lang_bw = bw // 2 - 4
        for i, lk in enumerate(["zh", "en"]):
            lr = pygame.Rect(sx + i * (lang_bw + 4), y + 20, lang_bw, max(30, row_h // 2))
            if lr.collidepoint(pos):
                self.audio.play("click"); cfg["language"] = lk; i18n.set_lang(lk); return
        y += row_h + 10

        # Music slider
        track_x = sx + 80
        track_w = bw - 85
        music_y = y + max(28, row_h // 2) // 2
        music_track = pygame.Rect(track_x, music_y - 8, track_w, 20)
        if music_track.collidepoint(pos):
            self._drag_slider = "music"
            val = max(0.0, min(1.0, (pos[0] - track_x) / track_w))
            cfg["music_vol"] = val; self.audio.set_music_vol(val); return
        y += row_h // 2 + 14

        sfx_y = y + max(28, row_h // 2) // 2
        sfx_track = pygame.Rect(track_x, sfx_y - 8, track_w, 20)
        if sfx_track.collidepoint(pos):
            self._drag_slider = "sfx"
            val = max(0.0, min(1.0, (pos[0] - track_x) / track_w))
            cfg["sfx_vol"] = val; self.audio.set_sfx_vol(val); return
        y += row_h // 2 + 14

        mute_r = pygame.Rect(sx, y, bw // 2 - 4, max(32, row_h // 2))
        if mute_r.collidepoint(pos):
            self.audio.play("click"); cfg["muted"] = not cfg.get("muted", False)
            self.audio.set_muted(cfg["muted"]); return
        y += row_h // 2 + 14

        fs_r = pygame.Rect(sx, y, bw // 2 - 4, max(32, row_h // 2))
        if fs_r.collidepoint(pos):
            self.audio.play("click"); self._toggle_fullscreen(); return

        bh = max(36, H // 16)
        back_r = self._btn_rect(cx, H - bh - 20, min(160, W // 3), bh)
        if back_r.collidepoint(pos):
            self.audio.play("click"); self._autosave(); self._go("menu")

    def _handle_key(self, event: pygame.event.Event):
        key = event.key
        sn = self.screen_name

        if sn == "game":
            self._handle_game_key(key, event.mod)
        elif sn == "paused":
            if key == pygame.K_ESCAPE:
                self._go("game")
        elif key == pygame.K_ESCAPE:
            if sn in ("stats", "settings", "difficulty"):
                self._autosave(); self._go("menu")
            elif sn == "complete":
                self._go("menu")

    def _handle_game_key(self, key: int, mod: int):
        ctrl = mod & pygame.KMOD_CTRL

        if key == pygame.K_ESCAPE:
            self._go("paused"); return

        if ctrl and key == pygame.K_z:
            if self.board.undo(): self.audio.play("undo")
            return
        if ctrl and key == pygame.K_y:
            if self.board.redo(): self.audio.play("click")
            return

        if key == pygame.K_TAB:
            self.note_mode = not self.note_mode
            self.audio.play("click"); return

        # Arrow key navigation
        if self.selected:
            r, c = self.selected
            if key == pygame.K_UP:    self.selected = (max(0, r - 1), c)
            elif key == pygame.K_DOWN:  self.selected = (min(8, r + 1), c)
            elif key == pygame.K_LEFT:  self.selected = (r, max(0, c - 1))
            elif key == pygame.K_RIGHT: self.selected = (r, min(8, c + 1))

        # Number input
        if key in range(pygame.K_1, pygame.K_9 + 1):
            self._input_number(key - pygame.K_0)
        elif key in range(pygame.K_KP1, pygame.K_KP9 + 1):
            self._input_number(key - pygame.K_KP0)
        elif key in (pygame.K_DELETE, pygame.K_BACKSPACE, pygame.K_0, pygame.K_KP0):
            self._input_number(0)

    # ------------------------------------------------------------------ main loop

    def run(self):
        running = True
        while running:
            dt = self.clock.tick(FPS) / 1000.0
            dt = min(dt, 0.1)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_F11:
                        self._toggle_fullscreen()
                    else:
                        self._handle_key(event)
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    self._handle_click(event.pos, event.button)
                elif event.type == pygame.MOUSEBUTTONUP:
                    self._drag_slider = None
                elif event.type == pygame.MOUSEMOTION:
                    self._handle_motion(event.pos)
                elif event.type in (pygame.WINDOWRESIZED, pygame.VIDEORESIZE):
                    self._layout = {}

            self._update(dt)
            self._draw()
            pygame.display.flip()

        self._autosave()
        pygame.quit()
        sys.exit()
