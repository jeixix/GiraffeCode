"""
SavannaCode / GiraffeCode Built-in Level Editor.
Allows players to build custom levels with mandatory solvability verification before playing.
"""
import os
import sys
import json
import copy
from collections import deque
import pygame
from src.levels import Level
from src.sound import sound_manager
from src.ui import Button, get_cached_font
from src.i18n import t, get_lang, toggle_lang
from src.paths import get_base_data_dir, get_resource_path, is_android

def get_custom_levels_path():
    try:
        return os.path.join(get_base_data_dir(), "custom_levels.json")
    except Exception:
        return "custom_levels.json"

def verify_level_solvable(width, height, start_x, start_y, start_dir, goal_x, goal_y, obstacles):
    """
    Mathematical Breadth-First Search solver.
    Returns (is_solvable: bool, message: str, steps: int)
    """
    if width <= 0 or height <= 0:
        return False, "Invalid grid dimensions!", 0

    if not (0 <= start_x < width and 0 <= start_y < height):
        return False, "The hero start tile is outside the grid!", 0

    if not (0 <= goal_x < width and 0 <= goal_y < height):
        return False, "The goal tile is outside the grid!", 0

    if (start_x, start_y) == (goal_x, goal_y):
        return False, "Start and Goal cannot be on the exact same tile!", 0

    obs_set = set(tuple(o) for o in obstacles)
    if (start_x, start_y) in obs_set:
        return False, "The hero start tile cannot be placed on an obstacle!", 0

    if (goal_x, goal_y) in obs_set:
        return False, "The goal tile cannot be placed on an obstacle!", 0

    start_state = (start_x, start_y, start_dir)
    queue = deque([(start_state, 0)])
    visited = {start_state}

    while queue:
        (x, y, d), steps = queue.popleft()
        if (x, y) == (goal_x, goal_y):
            return True, f"Level is solvable! (Optimal path: {steps} steps)", steps

        # 1. Turn Left
        nl = (x, y, (d - 1) % 4)
        if nl not in visited:
            visited.add(nl)
            queue.append((nl, steps + 1))

        # 2. Turn Right
        nr = (x, y, (d + 1) % 4)
        if nr not in visited:
            visited.add(nr)
            queue.append((nr, steps + 1))

        # 3. Move Forward
        dx, dy = 0, 0
        if d == 0: dy = -1   # Up
        elif d == 1: dx = 1  # Right
        elif d == 2: dy = 1  # Down
        elif d == 3: dx = -1 # Left

        nx, ny = x + dx, y + dy
        if 0 <= nx < width and 0 <= ny < height and (nx, ny) not in obs_set:
            nf = (nx, ny, d)
            if nf not in visited:
                visited.add(nf)
                queue.append((nf, steps + 1))

    return False, "Unsolvable level! No path exists from start to goal. Remove some obstacles.", 0

def load_custom_levels():
    path = get_custom_levels_path()
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
    except Exception as e:
        print(f"[LevelEditor] Error loading custom levels: {e}")
    return []

def save_custom_levels(levels_list):
    path = get_custom_levels_path()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(levels_list, f, indent=2)
        return True
    except Exception as e:
        print(f"[LevelEditor] Error saving custom levels: {e}")
        return False

def custom_dict_to_level(data):
    """Converts a custom level dictionary into a playable Level object."""
    width = max(1, int(data.get("width", 7)))
    height = max(1, int(data.get("height", 7)))
    start_x = max(0, min(width - 1, int(data.get("start_x", 0))))
    start_y = max(0, min(height - 1, int(data.get("start_y", 0))))
    goal_x = max(0, min(width - 1, int(data.get("goal_x", width - 1))))
    goal_y = max(0, min(height - 1, int(data.get("goal_y", height - 1))))
    start_dir = int(data.get("start_dir", 1)) % 4
    obstacles = [
        (int(o[0]), int(o[1]))
        for o in (data.get("obstacles") or [])
        if isinstance(o, (list, tuple)) and len(o) == 2
        and 0 <= int(o[0]) < width and 0 <= int(o[1]) < height
        and (int(o[0]), int(o[1])) not in ((start_x, start_y), (goal_x, goal_y))
    ]
    lvl = Level(
        name=data.get("name", "Custom Level"),
        width=width,
        height=height,
        start_x=start_x,
        start_y=start_y,
        start_dir=start_dir,
        goal_x=goal_x,
        goal_y=goal_y,
        obstacles=obstacles,
        habitat=data.get("habitat", "land")
    )
    lvl.name_giraffe = lvl.name
    lvl.name_cheetah = lvl.name
    lvl.name_otter = lvl.name
    lvl.is_custom = True
    lvl.obstacle_types = data.get("obstacle_types", {})
    return lvl

def clone_level_state(lvl_dict):
    s = copy.deepcopy(lvl_dict)
    if "obstacle_types" not in s or not isinstance(s["obstacle_types"], dict):
        s["obstacle_types"] = {f"{o[0]},{o[1]}": "rock" for o in s.get("obstacles", [])}
    return s

def level_editor_screen(screen, assets, selected_char, get_screen_fn, is_fullscreen_getter, is_fullscreen_setter, initial_level_idx=0):
    """
    Main interactive Level Editor loop.
    Returns:
      - ("MENU", None) -> Return to main menu
      - ("PLAY_CUSTOM", Level) -> Solvability verified, launch game loop with custom level!
    """
    clock = pygame.time.Clock()
    font_title = pygame.font.Font(None, 42)
    font_ui = pygame.font.Font(None, 24)
    font_ui_bold = pygame.font.Font(None, 28)
    font_toast = pygame.font.Font(None, 28)

    # Load background
    raw_bg = None
    bg_image = None
    bg_path = get_resource_path("assets/menu_bg.jpg")
    if os.path.exists(bg_path):
        try:
            raw_bg = pygame.image.load(bg_path).convert()
            bg_image = pygame.transform.scale(raw_bg, screen.get_size())
        except Exception:
            pass

    menu_overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    menu_overlay.fill((255, 255, 255, 140))

    # Saved levels list
    saved_levels = load_custom_levels()
    if saved_levels:
        current_level_idx = max(0, min(initial_level_idx, len(saved_levels) - 1))
    else:
        current_level_idx = -1

    # Current level state
    def get_default_level_state(idx=0):
        existing_names = {lvl.get("name") for lvl in saved_levels if isinstance(lvl, dict)}
        num = idx + 1
        while f"My Level {num}" in existing_names:
            num += 1
        default_hab = "water" if selected_char == "otter" else "land"
        alt_obs = "land" if default_hab == "water" else "water"
        return {
            "name": f"My Level {num}",
            "width": 7,
            "height": 7,
            "start_x": 0,
            "start_y": 3,
            "start_dir": 1,  # 0: Up, 1: Right, 2: Down, 3: Left
            "goal_x": 6,
            "goal_y": 3,
            "habitat": default_hab,
            "obstacles": [(2, 2), (2, 3), (2, 4), (4, 1), (4, 2), (4, 3)],
            "obstacle_types": {
                "2,2": "rock", "2,3": "rock", "2,4": "rock",
                "4,1": alt_obs, "4,2": alt_obs, "4,3": alt_obs
            }
        }

    if saved_levels and 0 <= current_level_idx < len(saved_levels):
        state = clone_level_state(saved_levels[current_level_idx])
    else:
        state = get_default_level_state(0)

    # Editor tool: "START", "GOAL", "ROCK", "WATER", "ERASE"
    current_tool = "ROCK"

    # Feedback toast
    toast_key = "ed_tip_toast"
    toast_fmt = {}
    toast_msg = t(toast_key)
    toast_color = (40, 100, 40)
    toast_bg = (220, 255, 220)
    toast_expiry = pygame.time.get_ticks() + 4000

    def show_toast(msg="", is_error=False, duration_ms=4500, key=None, fmt=None):
        nonlocal toast_msg, toast_color, toast_bg, toast_expiry, toast_key, toast_fmt
        toast_key = key
        toast_fmt = fmt or {}
        toast_msg = t(key).format(**toast_fmt) if key else msg
        toast_color = (180, 20, 20) if is_error else (20, 120, 20)
        toast_bg = (255, 225, 225) if is_error else (225, 255, 225)
        toast_expiry = pygame.time.get_ticks() + duration_ms

    # Setup Buttons
    btn_menu = Button(20, 15, 140, 40, t("ed_back"), (220, 220, 220), (240, 240, 240), "MENU", font_size=20)
    btn_fs = Button(screen.get_width() - 110, 15, 95, 40,
                    t("windowed") if is_fullscreen_getter() else t("fullscreen"),
                    (100, 150, 255), (150, 200, 255), "TOGGLE_FS", font_size=20)
    btn_lang = Button(btn_fs.rect.left - 8 - 56, 15, 56, 40, get_lang(),
                      (190, 225, 255), (220, 240, 255), "TOGGLE_LANG", font_size=20)
    btn_mute = Button(btn_lang.rect.left - 8 - 110, 15, 110, 40,
                      t("sound_off") if sound_manager.is_muted else t("sound_on"),
                      (255, 180, 180) if sound_manager.is_muted else (210, 240, 210),
                      (255, 205, 205) if sound_manager.is_muted else (230, 250, 230),
                      "TOGGLE_MUTE", font_size=20)

    def is_state_aquatic():
        return selected_char == "otter"

    # Tool selection buttons
    tool_buttons = [
        Button(20, 140, 150, 46, t("ed_hero_start"), (255, 235, 140), (255, 245, 180), "TOOL_START", font_size=20),
        Button(20, 195, 150, 46, t("ed_goal_target"), (140, 240, 140), (180, 255, 180), "TOOL_GOAL", font_size=20),
        Button(20, 250, 150, 46, t("ed_rock"), (210, 210, 210), (230, 230, 230), "TOOL_ROCK", font_size=20),
        Button(20, 305, 150, 46, t("ed_land") if is_state_aquatic() else t("ed_water"),
               (160, 225, 150) if is_state_aquatic() else (160, 210, 255),
               (190, 245, 180) if is_state_aquatic() else (190, 230, 255), "TOOL_WATER", font_size=20),
        Button(20, 360, 150, 46, t("ed_eraser"), (255, 190, 190), (255, 215, 215), "TOOL_ERASE", font_size=20),
    ]

    # Grid size controls
    btn_w_minus = Button(20, 435, 36, 36, "-", (200, 200, 200), (220, 220, 220), "W_MINUS", font_size=22)
    btn_w_plus = Button(134, 435, 36, 36, "+", (200, 200, 200), (220, 220, 220), "W_PLUS", font_size=22)
    btn_h_minus = Button(20, 480, 36, 36, "-", (200, 200, 200), (220, 220, 220), "H_MINUS", font_size=22)
    btn_h_plus = Button(134, 480, 36, 36, "+", (200, 200, 200), (220, 220, 220), "H_PLUS", font_size=22)

    # Level Management Buttons
    btn_prev = Button(20, 545, 45, 36, "<", (210, 210, 210), (230, 230, 230), "PREV_LEVEL", font_size=22)
    btn_next = Button(125, 545, 45, 36, ">", (210, 210, 210), (230, 230, 230), "NEXT_LEVEL", font_size=22)
    btn_new = Button(20, 590, 150, 38, t("ed_new_level"), (255, 220, 130), (255, 235, 170), "NEW_LEVEL", font_size=20)
    btn_clear = Button(20, 636, 150, 38, t("ed_clear_grid"), (230, 230, 230), (245, 245, 245), "CLEAR_GRID", font_size=20)
    btn_del = Button(20, 682, 150, 38, t("ed_delete_lvl"), (255, 160, 160), (255, 190, 190), "DEL_LEVEL", font_size=20)

    icon_play = pygame.transform.scale(assets["emoji_play"], (22, 22)) if assets.get("emoji_play") else None
    icon_save = pygame.transform.scale(assets["emoji_save"], (22, 22)) if assets.get("emoji_save") else None

    # Center Action Buttons (bottom bar)
    btn_test_play = Button(screen.get_width() // 2 - 210, screen.get_height() - 75, 200, 55,
                           t("ed_test_play"), (100, 230, 100), (140, 255, 140), "TEST_PLAY", icon=icon_play, icon_pos="right", font_size=22)
    btn_save = Button(screen.get_width() // 2 + 10, screen.get_height() - 75, 190, 55,
                      t("ed_save_level"), (255, 200, 80), (255, 220, 120), "SAVE_LEVEL", icon=icon_save, icon_pos="right", font_size=22)

    all_ui_buttons = tool_buttons + [
        btn_menu, btn_fs, btn_lang, btn_mute,
        btn_w_minus, btn_w_plus, btn_h_minus, btn_h_plus,
        btn_prev, btn_next, btn_new, btn_clear, btn_del,
        btn_test_play, btn_save
    ]

    def reposition_editor_header():
        scr_w = screen.get_width()
        scr_h = screen.get_height()
        if is_android():
            btn_lang.rect.x = scr_w - 15 - 56
        else:
            btn_fs.rect.x = scr_w - 110
            btn_lang.rect.x = btn_fs.rect.left - 8 - 56
        btn_mute.rect.x = btn_lang.rect.left - 8 - 110
        btn_test_play.rect.x = scr_w // 2 - 210
        btn_test_play.rect.y = scr_h - 75
        btn_save.rect.x = scr_w // 2 + 10
        btn_save.rect.y = scr_h - 75

    reposition_editor_header()

    def refresh_editor_texts():
        nonlocal toast_msg
        btn_menu.text = t("ed_back")
        btn_fs.text = t("windowed") if is_fullscreen_getter() else t("fullscreen")
        btn_lang.text = get_lang()
        btn_mute.text = t("sound_off") if sound_manager.is_muted else t("sound_on")
        btn_mute.color = (255, 180, 180) if sound_manager.is_muted else (210, 240, 210)
        btn_mute.hover_color = (255, 205, 205) if sound_manager.is_muted else (230, 250, 230)
        tool_buttons[0].text = t("ed_hero_start")
        tool_buttons[1].text = t("ed_goal_target")
        tool_buttons[2].text = t("ed_rock")
        tool_buttons[3].text = t("ed_land") if is_state_aquatic() else t("ed_water")
        tool_buttons[3].color = (160, 225, 150) if is_state_aquatic() else (160, 210, 255)
        tool_buttons[3].hover_color = (190, 245, 180) if is_state_aquatic() else (190, 230, 255)
        tool_buttons[4].text = t("ed_eraser")
        btn_new.text = t("ed_new_level")
        btn_clear.text = t("ed_clear_grid")
        btn_del.text = t("ed_delete_lvl")
        btn_test_play.text = t("ed_test_play")
        btn_save.text = t("ed_save_level")
        if toast_key:
            toast_msg = t(toast_key).format(**toast_fmt)

    ed_icon = pygame.transform.scale(assets["emoji_editor"], (30, 30)) if assets.get("emoji_editor") else None

    mouse_down = False
    last_drag_cell = None
    if selected_char == "otter":
        hero_char_key = "otter"
        target_char_key = "fish"
    elif selected_char == "giraffe":
        hero_char_key = "giraffe"
        target_char_key = "tree"
    else:
        hero_char_key = "cheetah"
        target_char_key = "gazelle"
    cached_scaled_tiles = {}

    while True:
        mouse_pos = pygame.mouse.get_pos()
        now = pygame.time.get_ticks()

        # Dynamic Grid Dimensions & Placement (reserve space below top toast at y=76..112)
        grid_w_count = state["width"]
        grid_h_count = state["height"]
        avail_w = screen.get_width() - 250
        avail_h = screen.get_height() - 225
        tile_size = max(32, min(68, avail_w // grid_w_count, avail_h // grid_h_count))
        board_pixel_w = grid_w_count * tile_size
        board_pixel_h = grid_h_count * tile_size
        grid_start_x = 210 + (avail_w - board_pixel_w) // 2
        grid_start_y = 118 + (avail_h - board_pixel_h) // 2
        grid_rect = pygame.Rect(grid_start_x, grid_start_y, board_pixel_w, board_pixel_h)

        def screen_to_cell(pos):
            x, y = pos
            if grid_rect.collidepoint(x, y):
                col = (x - grid_start_x) // tile_size
                row = (y - grid_start_y) // tile_size
                return col, row
            return None

        def apply_tool(col, row):
            nonlocal current_tool
            # Obstacles list as sets for easy manipulation
            obs_map = state.get("obstacle_types", {})
            obs_set = set((int(o[0]), int(o[1])) for o in state.get("obstacles", []))
            key = f"{col},{row}"

            if current_tool == "START":
                if (col, row) == (state["goal_x"], state["goal_y"]):
                    return
                if (col, row) == (state["start_x"], state["start_y"]):
                    # Click again to rotate start direction!
                    state["start_dir"] = (state["start_dir"] + 1) % 4
                    sound_manager.play_turn()
                else:
                    state["start_x"] = col
                    state["start_y"] = row
                    # clear any obstacle on this tile
                    obs_set.discard((col, row))
                    obs_map.pop(key, None)
                    sound_manager.play_click()

            elif current_tool == "GOAL":
                if (col, row) == (state["start_x"], state["start_y"]):
                    return
                state["goal_x"] = col
                state["goal_y"] = row
                # clear any obstacle on this tile
                obs_set.discard((col, row))
                obs_map.pop(key, None)
                sound_manager.play_click()

            elif current_tool in ("ROCK", "WATER"):
                if (col, row) in ((state["start_x"], state["start_y"]), (state["goal_x"], state["goal_y"])):
                    return
                obs_set.add((col, row))
                if current_tool == "ROCK":
                    obs_map[key] = "rock"
                else:
                    obs_map[key] = "land" if is_state_aquatic() else "water"
                sound_manager.play_click()

            elif current_tool == "ERASE":
                obs_set.discard((col, row))
                obs_map.pop(key, None)
                sound_manager.play_click()

            state["obstacles"] = [list(o) for o in obs_set]
            state["obstacle_types"] = obs_map

        # Handle Events
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11:
                    is_fullscreen_setter(not is_fullscreen_getter())
                    screen = get_screen_fn()
                    if raw_bg is not None:
                        bg_image = pygame.transform.scale(raw_bg, screen.get_size())
                    menu_overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
                    menu_overlay.fill((255, 255, 255, 140))
                    btn_fs.text = t("windowed") if is_fullscreen_getter() else t("fullscreen")
                    reposition_editor_header()
                elif event.key == pygame.K_l:
                    toggle_lang()
                    refresh_editor_texts()
                    sound_manager.play_click()
                elif event.key == pygame.K_m:
                    sound_manager.toggle_mute()
                    refresh_editor_texts()
                    sound_manager.play_click()
                elif event.key in (pygame.K_ESCAPE, getattr(pygame, "K_AC_BACK", -999)):
                    sound_manager.play_click()
                    return "MENU", None

            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1: # Left click
                    cell = screen_to_cell(event.pos)
                    if cell:
                        mouse_down = True
                        last_drag_cell = cell
                        apply_tool(cell[0], cell[1])
                    else:
                        mouse_down = False
                        last_drag_cell = None
                elif event.button == 3: # Right click -> Quick eraser!
                    cell = screen_to_cell(event.pos)
                    if cell:
                        prev_tool = current_tool
                        current_tool = "ERASE"
                        apply_tool(cell[0], cell[1])
                        current_tool = prev_tool

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1:
                    mouse_down = False
                    last_drag_cell = None

            elif event.type == pygame.MOUSEMOTION:
                if mouse_down and current_tool in ("ROCK", "WATER", "ERASE"):
                    cell = screen_to_cell(event.pos)
                    if cell and cell != last_drag_cell:
                        last_drag_cell = cell
                        apply_tool(cell[0], cell[1])

            # UI Button handling
            for btn in all_ui_buttons:
                act = btn.handle_event(event)
                if not act:
                    continue

                if act == "MENU":
                    sound_manager.play_click()
                    return "MENU", None

                elif act == "TOGGLE_FS":
                    if is_android():
                        continue
                    is_fullscreen_setter(not is_fullscreen_getter())
                    screen = get_screen_fn()
                    if raw_bg is not None:
                        bg_image = pygame.transform.scale(raw_bg, screen.get_size())
                    menu_overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
                    menu_overlay.fill((255, 255, 255, 140))
                    btn_fs.text = t("windowed") if is_fullscreen_getter() else t("fullscreen")
                    reposition_editor_header()

                elif act == "TOGGLE_LANG":
                    toggle_lang()
                    refresh_editor_texts()
                    sound_manager.play_click()

                elif act == "TOGGLE_MUTE":
                    sound_manager.toggle_mute()
                    refresh_editor_texts()
                    sound_manager.play_click()

                elif act == "TOOL_START":
                    current_tool = "START"
                    sound_manager.play_click()
                elif act == "TOOL_GOAL":
                    current_tool = "GOAL"
                    sound_manager.play_click()
                elif act == "TOOL_ROCK":
                    current_tool = "ROCK"
                    sound_manager.play_click()
                elif act == "TOOL_WATER":
                    current_tool = "WATER"
                    sound_manager.play_click()
                elif act == "TOOL_ERASE":
                    current_tool = "ERASE"
                    sound_manager.play_click()

                elif act in ("W_MINUS", "H_MINUS"):
                    if act == "W_MINUS" and state["width"] > 4:
                        state["width"] -= 1
                    elif act == "H_MINUS" and state["height"] > 4:
                        state["height"] -= 1
                    else:
                        continue

                    # Clamp start and goal within new dimensions
                    state["start_x"] = min(state["start_x"], state["width"] - 1)
                    state["start_y"] = min(state["start_y"], state["height"] - 1)
                    state["goal_x"] = min(state["goal_x"], state["width"] - 1)
                    state["goal_y"] = min(state["goal_y"], state["height"] - 1)
                    if (state["start_x"], state["start_y"]) == (state["goal_x"], state["goal_y"]):
                        state["goal_x"] = max(0, min(state["width"] - 1, state["start_x"] + (1 if state["start_x"] < state["width"] - 1 else -1)))

                    # Prune obstacles and obstacle_types outside new bounds
                    state["obstacles"] = [o for o in state["obstacles"] if o[0] < state["width"] and o[1] < state["height"]]
                    state["obstacle_types"] = {k: v for k, v in state.get("obstacle_types", {}).items() if int(k.split(",")[0]) < state["width"] and int(k.split(",")[1]) < state["height"]}
                    start_pos = (state["start_x"], state["start_y"])
                    goal_pos = (state["goal_x"], state["goal_y"])
                    state["obstacles"] = [o for o in state["obstacles"] if tuple(o) not in (start_pos, goal_pos)]
                    state["obstacle_types"].pop(f"{start_pos[0]},{start_pos[1]}", None)
                    state["obstacle_types"].pop(f"{goal_pos[0]},{goal_pos[1]}", None)
                    sound_manager.play_click()
                elif act == "W_PLUS":
                    if state["width"] < 10:
                        state["width"] += 1
                        sound_manager.play_click()
                elif act == "H_PLUS":
                    if state["height"] < 10:
                        state["height"] += 1
                        sound_manager.play_click()

                elif act == "CLEAR_GRID":
                    state["obstacles"] = []
                    state["obstacle_types"] = {}
                    state["start_x"], state["start_y"] = 0, 0
                    state["goal_x"], state["goal_y"] = state["width"] - 1, state["height"] - 1
                    sound_manager.play_click()
                    show_toast(key="ed_cleared_toast")

                elif act == "PREV_LEVEL":
                    if saved_levels and current_level_idx > 0:
                        current_level_idx -= 1
                        state = clone_level_state(saved_levels[current_level_idx])
                        refresh_editor_texts()
                        sound_manager.play_click()
                        show_toast(key="ed_loaded_toast", fmt={"name": state['name']})
                elif act == "NEXT_LEVEL":
                    if saved_levels and current_level_idx < len(saved_levels) - 1:
                        current_level_idx += 1
                        state = clone_level_state(saved_levels[current_level_idx])
                        refresh_editor_texts()
                        sound_manager.play_click()
                        show_toast(key="ed_loaded_toast", fmt={"name": state['name']})

                elif act == "NEW_LEVEL":
                    current_level_idx = len(saved_levels)
                    state = get_default_level_state(current_level_idx)
                    refresh_editor_texts()
                    sound_manager.play_click()
                    show_toast(key="ed_created_draft_toast")

                elif act == "DEL_LEVEL":
                    if saved_levels and 0 <= current_level_idx < len(saved_levels):
                        del saved_levels[current_level_idx]
                        ok = save_custom_levels(saved_levels)
                        sound_manager.play_click()
                        if saved_levels:
                            current_level_idx = max(0, min(current_level_idx, len(saved_levels) - 1))
                            state = clone_level_state(saved_levels[current_level_idx])
                        else:
                            current_level_idx = -1
                            state = get_default_level_state(0)
                        refresh_editor_texts()
                        if ok:
                            show_toast(key="ed_deleted_ok")
                        else:
                            show_toast(key="ed_save_failed", is_error=True)

                elif act in ("SAVE_LEVEL", "TEST_PLAY"):
                    # MANDATORY SOLVABILITY CHECK!
                    solvable, message, steps = verify_level_solvable(
                        state["width"], state["height"],
                        state["start_x"], state["start_y"], state["start_dir"],
                        state["goal_x"], state["goal_y"],
                        state["obstacles"]
                    )

                    if not solvable:
                        # PLAY CANNOT PROCEED IF UNSOLVABLE!
                        sound_manager.play_error()
                        msg_lower = message.lower()
                        if "same tile" in msg_lower:
                            err_key = "ed_err_same_tile"
                        elif "start tile cannot be placed" in msg_lower:
                            err_key = "ed_err_start_obstacle"
                        elif "goal tile cannot be placed" in msg_lower:
                            err_key = "ed_err_goal_obstacle"
                        else:
                            err_key = "ed_unsolvable"
                        show_toast(key=err_key, is_error=True, duration_ms=5500)
                    else:
                        # Update or append to saved_levels
                        level_dict = clone_level_state(state)
                        if saved_levels and 0 <= current_level_idx < len(saved_levels):
                            saved_levels[current_level_idx] = level_dict
                        else:
                            saved_levels.append(level_dict)
                            current_level_idx = len(saved_levels) - 1
                        ok = save_custom_levels(saved_levels)

                        if not ok:
                            sound_manager.play_error()
                            show_toast(key="ed_save_failed", is_error=True, duration_ms=5500)
                        else:
                            sound_manager.play_win()
                            if act == "SAVE_LEVEL":
                                show_toast(key="ed_saved_ok")
                            else:
                                # Launch custom level directly in gameplay!
                                lvl_obj = custom_dict_to_level(level_dict)
                                lvl_obj.custom_idx = current_level_idx
                                lvl_obj.from_editor = True
                                return "PLAY_CUSTOM", lvl_obj

        # ---------------- RENDER ----------------
        if bg_image:
            screen.blit(bg_image, (0, 0))
            screen.blit(menu_overlay, (0, 0))
        else:
            screen.fill((135, 206, 235))

        # Top Bar
        pygame.draw.rect(screen, (255, 255, 255), (0, 0, screen.get_width(), 70))
        pygame.draw.line(screen, (190, 190, 190), (0, 69), (screen.get_width(), 69), 2)

        if ed_icon:
            screen.blit(ed_icon, (180, 20))
            title = font_title.render(t("level_editor"), True, (0, 100, 0))
            screen.blit(title, (218, 16))
            title_right = 218 + title.get_width()
        else:
            title = font_title.render(t("level_editor"), True, (0, 100, 0))
            screen.blit(title, (180, 16))
            title_right = 180 + title.get_width()

        # Level name badge in header (auto-fitted before mute button)
        level_display_name = state.get("name", "Custom Level")
        lvl_txt = t("ed_editing").format(name=level_display_name)
        lbl_x = max(title_right + 18, 430)
        max_lbl_w = max(80, btn_mute.rect.left - 12 - lbl_x)
        lbl_sz = 28
        lbl_font = get_cached_font(lbl_sz)
        while lbl_font.size(lvl_txt)[0] > max_lbl_w and lbl_sz > 16:
            lbl_sz -= 1
            lbl_font = get_cached_font(lbl_sz)
        lvl_lbl = lbl_font.render(lvl_txt, True, (50, 50, 50))
        screen.blit(lvl_lbl, (lbl_x, 35 - lvl_lbl.get_height() // 2))

        # Left Sidebar Panel
        pygame.draw.rect(screen, (248, 248, 248), (0, 70, 190, screen.get_height() - 70))
        pygame.draw.line(screen, (200, 200, 200), (189, 70), (189, screen.get_height()), 2)

        # Section Labels
        s_tool = font_ui_bold.render(t("ed_tools"), True, (60, 60, 60))
        screen.blit(s_tool, (20, 110))

        s_size = font_ui_bold.render(t("ed_grid_size"), True, (60, 60, 60))
        screen.blit(s_size, (20, 410))

        s_mgm = font_ui_bold.render(t("ed_levels"), True, (60, 60, 60))
        screen.blit(s_mgm, (20, 520))

        # Width and Height values
        w_lbl = font_ui.render(f"W: {state['width']}", True, (30, 30, 30))
        h_lbl = font_ui.render(f"H: {state['height']}", True, (30, 30, 30))
        screen.blit(w_lbl, (68, 444))
        screen.blit(h_lbl, (68, 489))

        # Level index indicator (centered & auto-fitted inside the 60px gap [65..125] between < and >)
        if not saved_levels or current_level_idx >= len(saved_levels) or current_level_idx < 0:
            idx_txt = t("ed_draft")
        else:
            idx_txt = f"{current_level_idx + 1}/{len(saved_levels)}"
        idx_sz = 22
        idx_font = get_cached_font(idx_sz)
        while idx_font.size(idx_txt)[0] > 54 and idx_sz > 12:
            idx_sz -= 1
            idx_font = get_cached_font(idx_sz)
        idx_lbl = idx_font.render(idx_txt, True, (40, 40, 40))
        screen.blit(idx_lbl, idx_lbl.get_rect(center=(95, 563)))

        # Highlight currently selected tool button
        for btn in tool_buttons:
            is_active = (
                (btn.action == "TOOL_START" and current_tool == "START") or
                (btn.action == "TOOL_GOAL" and current_tool == "GOAL") or
                (btn.action == "TOOL_ROCK" and current_tool == "ROCK") or
                (btn.action == "TOOL_WATER" and current_tool == "WATER") or
                (btn.action == "TOOL_ERASE" and current_tool == "ERASE")
            )
            if is_active:
                pygame.draw.rect(screen, (255, 140, 0), btn.rect.inflate(6, 6), 3, border_radius=8)
            btn.draw(screen, mouse_pos)

        # Draw remaining buttons
        btn_menu.draw(screen, mouse_pos)
        btn_mute.draw(screen, mouse_pos)
        if not is_android():
            btn_fs.draw(screen, mouse_pos)
        btn_lang.draw(screen, mouse_pos)
        btn_w_minus.draw(screen, mouse_pos)
        btn_w_plus.draw(screen, mouse_pos)
        btn_h_minus.draw(screen, mouse_pos)
        btn_h_plus.draw(screen, mouse_pos)
        btn_prev.draw(screen, mouse_pos)
        btn_next.draw(screen, mouse_pos)
        btn_new.draw(screen, mouse_pos)
        btn_clear.draw(screen, mouse_pos)
        btn_del.draw(screen, mouse_pos)
        btn_test_play.draw(screen, mouse_pos)
        btn_save.draw(screen, mouse_pos)

        # ---------------- DRAW GRID ----------------
        # Grid frame shadow/background
        pygame.draw.rect(screen, (220, 230, 220), grid_rect.inflate(16, 16), border_radius=12)
        pygame.draw.rect(screen, (160, 180, 160), grid_rect.inflate(16, 16), 3, border_radius=12)

        # Fetch loaded sprites from assets
        grass_img = assets.get("grass")
        rock_img = assets.get("rock")
        water_img = assets.get("water")
        hero_img = assets.get(hero_char_key)
        target_img = assets.get(target_char_key)

        # Cache scaled tile surfaces when tile_size changes (eliminates 6000 transforms/sec)
        if tile_size not in cached_scaled_tiles:
            c_grass = pygame.transform.scale(grass_img, (tile_size, tile_size)) if grass_img else None
            c_rock = pygame.transform.scale(rock_img, (tile_size, tile_size)) if rock_img else None
            c_water = pygame.transform.scale(water_img, (tile_size, tile_size)) if water_img else None
            inner_s = max(1, tile_size - 8)
            c_hero = pygame.transform.scale(hero_img, (inner_s, inner_s)) if hero_img else None
            c_target = pygame.transform.scale(target_img, (inner_s, inner_s)) if target_img else None
            cached_scaled_tiles[tile_size] = {
                "grass": c_grass, "rock": c_rock, "water": c_water,
                "hero": c_hero, "target": c_target
            }
        scaled_tiles = cached_scaled_tiles[tile_size]

        obs_set = set((int(o[0]), int(o[1])) for o in state.get("obstacles", []))
        obs_map = state.get("obstacle_types", {})

        hovered_cell = screen_to_cell(mouse_pos)

        is_aquatic = is_state_aquatic()
        for r in range(grid_h_count):
            for c in range(grid_w_count):
                cell_rect = pygame.Rect(grid_start_x + c * tile_size, grid_start_y + r * tile_size, tile_size, tile_size)

                # 1. Base walkable terrain (Water for Otter/aquatic, Grass for terrestrial)
                if is_aquatic:
                    if scaled_tiles["water"]:
                        screen.blit(scaled_tiles["water"], cell_rect)
                    else:
                        pygame.draw.rect(screen, (50, 120, 230), cell_rect)
                else:
                    if scaled_tiles["grass"]:
                        screen.blit(scaled_tiles["grass"], cell_rect)
                    else:
                        pygame.draw.rect(screen, (130, 200, 120), cell_rect)

                # 2. Obstacle (Rock or Water/Land)
                if (c, r) in obs_set:
                    t_type = obs_map.get(f"{c},{r}", "rock")
                    if is_aquatic:
                        if t_type in ("land", "water"):
                            if scaled_tiles["grass"]:
                                screen.blit(scaled_tiles["grass"], cell_rect)
                            else:
                                pygame.draw.rect(screen, (130, 200, 120), cell_rect)
                        else:
                            if scaled_tiles["rock"]:
                                screen.blit(scaled_tiles["rock"], cell_rect)
                            else:
                                pygame.draw.rect(screen, (120, 120, 120), cell_rect)
                    else:
                        if t_type in ("water", "land"):
                            if scaled_tiles["water"]:
                                screen.blit(scaled_tiles["water"], cell_rect)
                            else:
                                pygame.draw.rect(screen, (50, 120, 230), cell_rect)
                        else:
                            if scaled_tiles["rock"]:
                                screen.blit(scaled_tiles["rock"], cell_rect)
                            else:
                                pygame.draw.rect(screen, (120, 120, 120), cell_rect)

                # 3. Start Tile (Hero)
                if (c, r) == (state["start_x"], state["start_y"]):
                    # Golden start halo
                    pygame.draw.rect(screen, (255, 230, 80, 140), cell_rect, 4, border_radius=6)
                    if scaled_tiles["hero"]:
                        screen.blit(scaled_tiles["hero"], (cell_rect.x + 4, cell_rect.y + 4))

                    # Direction indicator arrow vector triangle (prevents missing-font tofu boxes)
                    ax = cell_rect.centerx
                    ay = cell_rect.centery
                    arrow_d = state["start_dir"] # 0: Up, 1: Right, 2: Down, 3: Left
                    arrow_offset = tile_size // 2 - 4
                    if arrow_d == 0:   # Up
                        tip = (ax, ay - arrow_offset)
                        p1 = (ax - 7, ay - arrow_offset + 12)
                        p2 = (ax + 7, ay - arrow_offset + 12)
                    elif arrow_d == 1: # Right
                        tip = (ax + arrow_offset, ay)
                        p1 = (ax + arrow_offset - 12, ay - 7)
                        p2 = (ax + arrow_offset - 12, ay + 7)
                    elif arrow_d == 2: # Down
                        tip = (ax, ay + arrow_offset)
                        p1 = (ax - 7, ay + arrow_offset - 12)
                        p2 = (ax + 7, ay + arrow_offset - 12)
                    elif arrow_d == 3: # Left
                        tip = (ax - arrow_offset, ay)
                        p1 = (ax - arrow_offset + 12, ay - 7)
                        p2 = (ax - arrow_offset + 12, ay + 7)
                    pygame.draw.polygon(screen, (255, 40, 40), [tip, p1, p2])
                    pygame.draw.polygon(screen, (255, 255, 255), [tip, p1, p2], 2)

                # 4. Goal Tile (Target)
                if (c, r) == (state["goal_x"], state["goal_y"]):
                    # Red target halo
                    pygame.draw.rect(screen, (255, 100, 100, 140), cell_rect, 4, border_radius=6)
                    if scaled_tiles["target"]:
                        screen.blit(scaled_tiles["target"], (cell_rect.x + 4, cell_rect.y + 4))

                # Grid border
                border_col = (70, 150, 210) if is_aquatic else (160, 200, 160)
                pygame.draw.rect(screen, border_col, cell_rect, 1)

                # Cell hover highlight
                if hovered_cell == (c, r):
                    pygame.draw.rect(screen, (255, 255, 255, 100), cell_rect, 3)

        # ---------------- DRAW TOAST NOTIFICATION ----------------
        if now < toast_expiry and toast_msg:
            lines = toast_msg.split("\n")
            line_surfs = [font_toast.render(l, True, toast_color) for l in lines]
            tw = max(s.get_width() for s in line_surfs) + 32
            th = sum(s.get_height() for s in line_surfs) + 16
            t_rect = pygame.Rect(screen.get_width() // 2 - tw // 2, 78, tw, th)

            pygame.draw.rect(screen, toast_bg, t_rect, border_radius=10)
            pygame.draw.rect(screen, toast_color, t_rect, 2, border_radius=10)

            cur_ty = t_rect.y + 8
            for s in line_surfs:
                screen.blit(s, (t_rect.centerx - s.get_width() // 2, cur_ty))
                cur_ty += s.get_height()

        pygame.display.flip()
        clock.tick(60)
