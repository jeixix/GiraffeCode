import os
import math
import time
import pygame
from src.sound import sound_manager
from src.i18n import t
from src.paths import get_resource_path

def load_icon(name, size):
    try:
        path = get_resource_path(os.path.join("assets", name))
        if os.path.exists(path):
            img = pygame.image.load(path).convert_alpha()
            return pygame.transform.scale(img, size)
    except Exception:
        pass
    return None

_FONT_CACHE = {}

def get_cached_font(size):
    if size not in _FONT_CACHE:
        _FONT_CACHE[size] = pygame.font.Font(None, size)
    return _FONT_CACHE[size]

class Button:
    def __init__(self, x, y, width, height, text, color, hover_color, action, icon=None, icon_pos="right", font_size=24):
        self.rect = pygame.Rect(x, y, width, height)
        self.text = text
        self.color = color
        self.hover_color = hover_color
        self.action = action
        self.base_font_size = font_size
        self.icon = icon
        self.icon_pos = icon_pos
        self.font = get_cached_font(font_size)
        self._cached_fitted_font = None
        self._last_state = None

    def _get_fitted_font(self):
        state = (self.text, self.rect.width, self.rect.height, self.base_font_size, bool(self.icon))
        if self._last_state == state and self._cached_fitted_font is not None:
            return self._cached_fitted_font

        icon_w = self.icon.get_width() if self.icon else 0
        gap = 6 if (self.icon and self.text) else 0
        # Allow at least 4px padding on each side and 3px on top/bottom
        avail_w = max(10, self.rect.width - icon_w - gap - 8)
        avail_h = max(10, self.rect.height - 6)

        sz = self.base_font_size
        f = get_cached_font(sz)
        tw, th = f.size(self.text)
        while (tw > avail_w or th > avail_h) and sz > 11:
            sz -= 1
            f = get_cached_font(sz)
            tw, th = f.size(self.text)

        self._cached_fitted_font = f
        self._last_state = state
        self.font = f
        return f
        
    def draw(self, surface, mouse_pos):
        color = self.hover_color if self.rect.collidepoint(mouse_pos) else self.color
        pygame.draw.rect(surface, color, self.rect, border_radius=8)
        pygame.draw.rect(surface, (0, 0, 0), self.rect, 2, border_radius=8)
        
        font = self._get_fitted_font()
        text_surf = font.render(self.text, True, (0, 0, 0))
        
        old_clip = surface.get_clip()
        surface.set_clip(self.rect)
        if self.icon:
            gap = 6 if self.text else 0
            total_w = text_surf.get_width() + self.icon.get_width() + gap
            start_x = self.rect.centerx - total_w // 2
            if self.icon_pos == "left":
                icon_rect = self.icon.get_rect(midleft=(start_x, self.rect.centery))
                text_rect = text_surf.get_rect(midleft=(icon_rect.right + gap, self.rect.centery))
            else:
                text_rect = text_surf.get_rect(midleft=(start_x, self.rect.centery))
                icon_rect = self.icon.get_rect(midleft=(text_rect.right + gap, self.rect.centery))
            surface.blit(text_surf, text_rect)
            surface.blit(self.icon, icon_rect)
        else:
            text_rect = text_surf.get_rect(center=self.rect.center)
            surface.blit(text_surf, text_rect)
        surface.set_clip(old_clip)
        
    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                return self.action
        return None

class UI:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.commands = []
        self.is_running = False
        
        btn_y = height - 64
        btn_h = 48
        btn_w = 94
        btn_gap = 5
        start_x = 12

        self.icon_undo = load_icon("emoji_undo.png", (16, 16))
        self.icon_clear = load_icon("emoji_trash.png", (16, 16))
        self.icon_run = load_icon("emoji_play.png", (16, 16))
        self.icon_stop = load_icon("emoji_stop.png", (16, 16))
        self.icon_repeat = load_icon("emoji_repeat.png", (16, 16))
        
        # All 8 command buttons with identical uniform size (94x48)
        self.btn_fwd = Button(start_x + 0 * (btn_w + btn_gap), btn_y, btn_w, btn_h, t("cmd_forward"), (100, 255, 100), (150, 255, 150), "FORWARD", font_size=18)
        self.btn_lft = Button(start_x + 1 * (btn_w + btn_gap), btn_y, btn_w, btn_h, t("cmd_left"), (100, 100, 255), (150, 150, 255), "LEFT", font_size=18)
        self.btn_rgt = Button(start_x + 2 * (btn_w + btn_gap), btn_y, btn_w, btn_h, t("cmd_right"), (255, 100, 100), (255, 150, 150), "RIGHT", font_size=18)
        self.btn_rep = Button(start_x + 3 * (btn_w + btn_gap), btn_y, btn_w, btn_h, t("cmd_repeat"), (220, 150, 255), (235, 180, 255), "REPEAT", icon=self.icon_repeat, font_size=18)
        self.btn_undo = Button(start_x + 4 * (btn_w + btn_gap), btn_y, btn_w, btn_h, t("cmd_undo"), (255, 175, 75), (255, 200, 115), "UNDO", icon=self.icon_undo, font_size=18)
        self.btn_clear = Button(start_x + 5 * (btn_w + btn_gap), btn_y, btn_w, btn_h, t("cmd_clear"), (210, 210, 210), (230, 230, 230), "CLEAR", icon=self.icon_clear, font_size=18)
        self.btn_step = Button(start_x + 6 * (btn_w + btn_gap), btn_y, btn_w, btn_h, t("cmd_step"), (110, 200, 255), (155, 230, 255), "STEP", font_size=18)
        self.btn_run = Button(start_x + 7 * (btn_w + btn_gap), btn_y, btn_w, btn_h, t("cmd_run"), (255, 200, 0), (255, 230, 100), "RUN", icon=self.icon_run, font_size=18)
        
        self.buttons = [
            self.btn_fwd,
            self.btn_lft,
            self.btn_rgt,
            self.btn_rep,
            self.btn_undo,
            self.btn_clear,
            self.btn_step,
            self.btn_run
        ]
        self.hint_font = pygame.font.Font(None, 16)
        self.font = pygame.font.Font(None, 20)
        self.arrow_font = pygame.font.Font(None, 20)
        self.empty_font = pygame.font.Font(None, 22)
        self.tut_font = pygame.font.Font(None, 26)

    def refresh_labels(self):
        self.btn_fwd.text = t("cmd_forward")
        self.btn_lft.text = t("cmd_left")
        self.btn_rgt.text = t("cmd_right")
        self.btn_rep.text = t("cmd_repeat")
        self.btn_undo.text = t("cmd_undo")
        self.btn_clear.text = t("cmd_clear")
        self.btn_step.text = t("cmd_step")
        if self.is_running:
            self.btn_run.text = t("cmd_stop")
        else:
            self.btn_run.text = t("cmd_run")
        
    def set_running(self, running):
        self.is_running = running
        if running:
            self.btn_run.text = t("cmd_stop")
            self.btn_run.icon = self.icon_stop
            self.btn_run.color = (255, 80, 80)
            self.btn_run.hover_color = (255, 120, 120)
            self.btn_run.action = "STOP"
        else:
            self.btn_run.text = t("cmd_run")
            self.btn_run.icon = self.icon_run
            self.btn_run.color = (255, 200, 0)
            self.btn_run.hover_color = (255, 230, 100)
            self.btn_run.action = "RUN"
            
    def add_command(self, cmd):
        if not self.is_running:
            if len(self.commands) < 100:
                self.commands.append(cmd)
                sound_manager.play_click()
            else:
                sound_manager.play_error()
            
    def undo_command(self):
        if not self.is_running and self.commands:
            self.commands.pop()
            sound_manager.play_click()
            
    def clear_commands(self):
        if not self.is_running:
            self.commands = []
            sound_manager.play_click()

    def draw(self, surface, active_cmd_idx=None, tutorial_level=None):
        mouse_pos = pygame.mouse.get_pos()
        
        # Draw UI area background
        pygame.draw.rect(surface, (245, 245, 245), (0, self.height - 150, self.width, 150))
        pygame.draw.line(surface, (180, 180, 180), (0, self.height - 150), (self.width, self.height - 150), 2)
        
        # Draw buttons
        for btn in self.buttons:
            btn.draw(surface, mouse_pos)
            
        # Draw keyboard hint on the right
        hint_lines = [
            t("hint_title"),
            t("hint_fwd"),
            t("hint_turn"),
            t("hint_step"),
            t("hint_rep"),
            t("hint_speed"),
            t("hint_fs")
        ]
        for idx, line in enumerate(hint_lines):
            color = (80, 80, 80) if idx == 0 else (120, 120, 120)
            hint_surf = self.hint_font.render(line, True, color)
            surface.blit(hint_surf, (798, self.height - 114 + idx * 15))
            
        # Draw program queue pills (contained strictly within 2 rows above buttons)
        short_names = {
            "FORWARD": t("pill_forward"),
            "LEFT": t("pill_left"),
            "RIGHT": t("pill_right"),
            "REPEAT": t("pill_repeat")
        }
        
        if not self.commands:
            text_surf = self.empty_font.render(t("empty_queue_hint"), True, (110, 110, 110))
            surface.blit(text_surf, (20, self.height - 138))
        else:
            old_clip = surface.get_clip()
            pill_area = pygame.Rect(10, self.height - 146, 782, 76)
            surface.set_clip(pill_area)

            cur_x = 20
            cur_y = self.height - 142
            pill_h = 20
            row_spacing = 24
            max_w = 786
            max_y = self.height - 94  # Max 2 rows (row 0: -142, row 1: -118)

            def _window_fits(s_idx):
                tx = 20
                row = 0
                if s_idx > 0:
                    tx += self.font.size("...")[0] + 8
                n_cmds = len(self.commands)
                for j in range(s_idx, n_cmds):
                    lbl = short_names.get(self.commands[j], self.commands[j])
                    pw = self.font.size(lbl)[0] + 12
                    nd = pw + (14 if j < n_cmds - 1 else 0)
                    if tx + nd > max_w:
                        if row >= 1:
                            return False
                        row += 1
                        tx = 20
                    tx += pw + (14 if j < n_cmds - 1 else 0)
                return True

            # Determine visible window if commands are numerous
            start_idx = 0
            if active_cmd_idx is None:
                if not _window_fits(0):
                    lo, hi = 1, len(self.commands) - 1
                    start_idx = hi
                    while lo <= hi:
                        mid = (lo + hi) // 2
                        if _window_fits(mid):
                            start_idx = mid
                            hi = mid - 1
                        else:
                            lo = mid + 1
            elif active_cmd_idx > 16:
                start_idx = max(0, active_cmd_idx - 10)

            if start_idx > 0:
                more_prev = self.font.render("...", True, (100, 100, 100))
                surface.blit(more_prev, (cur_x, cur_y + 2))
                cur_x += more_prev.get_width() + 8

            for i in range(start_idx, len(self.commands)):
                cmd = self.commands[i]
                label = short_names.get(cmd, cmd)
                text_w, text_h = self.font.size(label)
                pill_w = text_w + 12
                arrow_w = 14
                needed = pill_w + (arrow_w if i < len(self.commands) - 1 else 0)
                
                if cur_x + needed > max_w:
                    if cur_y + row_spacing > max_y:
                        # Cannot fit another row without overlapping buttons; draw +N remaining
                        rem = len(self.commands) - i
                        rem_txt = self.font.render(f"+{rem}", True, (100, 100, 100))
                        surface.blit(rem_txt, (min(cur_x, max_w - 35), cur_y + 2))
                        break
                    cur_x = 20
                    cur_y += row_spacing
                    
                rect = pygame.Rect(cur_x, cur_y, pill_w, pill_h)
                
                # Active highlight vs regular pastel badge
                is_active = (active_cmd_idx is not None and i == active_cmd_idx)
                if is_active:
                    pygame.draw.rect(surface, (255, 255, 140), rect, border_radius=5)
                    pygame.draw.rect(surface, (230, 140, 0), rect, 3, border_radius=5)
                    txt_surf = self.font.render(label, True, (0, 0, 0))
                else:
                    if cmd == "FORWARD":
                        bg_col = (220, 255, 220)
                        bd_col = (80, 180, 80)
                    elif cmd == "LEFT":
                        bg_col = (220, 230, 255)
                        bd_col = (80, 110, 220)
                    elif cmd == "REPEAT":
                        bg_col = (240, 220, 255)
                        bd_col = (160, 100, 220)
                    else:
                        bg_col = (255, 220, 220)
                        bd_col = (220, 80, 80)
                    pygame.draw.rect(surface, bg_col, rect, border_radius=5)
                    pygame.draw.rect(surface, bd_col, rect, 1, border_radius=5)
                    txt_surf = self.font.render(label, True, (20, 20, 20))
                    
                txt_rect = txt_surf.get_rect(center=rect.center)
                surface.blit(txt_surf, txt_rect)
                
                cur_x += pill_w
                
                # Arrow between code blocks
                if i < len(self.commands) - 1:
                    arr_x = cur_x + arrow_w // 2
                    arr_y = cur_y + pill_h // 2
                    pts = [(arr_x - 3, arr_y - 4), (arr_x + 3, arr_y), (arr_x - 3, arr_y + 4)]
                    pygame.draw.polygon(surface, (140, 140, 140), pts)
                    cur_x += arrow_w
                    
            surface.set_clip(old_clip)
                    
        self.draw_tutorial_hints(surface, tutorial_level)
        
    def handle_event(self, event):
        if self.is_running:
            # When running, allow STOP or STEP button click (to pause into single-step mode)
            for btn in (self.btn_run, self.btn_step):
                action = btn.handle_event(event)
                if action:
                    return action
            return None

        for btn in self.buttons:
            action = btn.handle_event(event)
            if action:
                return action
        return None

    def draw_tutorial_hints(self, surface, tutorial_level):
        if self.is_running or tutorial_level is None:
            return
            
        bounce = math.sin(time.time() * 6) * 5
        tut_color = (255, 60, 60)
        
        def draw_hint(text_str, target_rect):
            text = self.tut_font.render(text_str, True, tut_color)
            # Add a white outline for readability
            outline = self.tut_font.render(text_str, True, (255, 255, 255))
            rect = text.get_rect(midbottom=(target_rect.centerx, target_rect.top - 15 + bounce))
            # Clamp text rect horizontally so it never clips off the screen edges
            if rect.left < 12:
                rect.left = 12
            if rect.right > self.width - 12:
                rect.right = self.width - 12
            arrow_x = max(rect.left + 14, min(rect.right - 14, target_rect.centerx))
            
            for dx, dy in [(-1,-1), (1,-1), (-1,1), (1,1), (0,-2), (0,2), (-2,0), (2,0)]:
                surface.blit(outline, (rect.x + dx, rect.y + dy))
            surface.blit(text, rect)
            
            pygame.draw.polygon(surface, tut_color, [
                (arrow_x - 8, rect.bottom + 4),
                (arrow_x + 8, rect.bottom + 4),
                (arrow_x, rect.bottom + 12)
            ])
            pygame.draw.polygon(surface, (255, 255, 255), [
                (arrow_x - 10, rect.bottom + 2),
                (arrow_x + 10, rect.bottom + 2),
                (arrow_x, rect.bottom + 14)
            ], 2)
            
        if tutorial_level == 0:
            if len(self.commands) == 0:
                draw_hint(t("tut_step1"), self.btn_fwd.rect)
            else:
                draw_hint(t("tut_step2"), self.btn_run.rect)
        elif tutorial_level == 1:
            if len(self.commands) == 0:
                # Point roughly between LEFT and RIGHT
                fake_rect = self.btn_lft.rect.copy()
                fake_rect.width += self.btn_rgt.rect.width + 10
                draw_hint(t("tut_turn"), fake_rect)
        elif tutorial_level == 2:
            if len(self.commands) > 0 and "REPEAT" not in self.commands:
                draw_hint(t("tut_repeat"), self.btn_rep.rect)
