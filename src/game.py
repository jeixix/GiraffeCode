import pygame
import sys
import os
import json
import random
import math
from src.levels import Level, get_levels_for_char
from src.game_state import GameState
from src.ui import UI, Button, get_cached_font
from src.executor import Executor
from src.sound import sound_manager
from src.editor import level_editor_screen, custom_dict_to_level, load_custom_levels
from src.i18n import t, get_lang, toggle_lang
from src.particles import particles
from src.otter_assets import load_or_generate_otter_assets
from src.paths import get_base_data_dir, get_resource_path, is_android

TILE_SIZE = 80
UI_HEIGHT = 150
MARGIN = 40

LOGICAL_WIDTH = 1024
LOGICAL_HEIGHT = 768
IS_FULLSCREEN = True

def set_fullscreen(val):
    global IS_FULLSCREEN
    IS_FULLSCREEN = val

def get_screen():
    use_fs = IS_FULLSCREEN or is_android()
    flags = pygame.SCALED | pygame.FULLSCREEN if use_fs else pygame.SCALED
    return pygame.display.set_mode((LOGICAL_WIDTH, LOGICAL_HEIGHT), flags)

def get_char_info(char_key):
    if char_key == "giraffe":
        return {
            "name": "Giraffe" if get_lang() == "EN" else "Jirafa",
            "emoji": "🦒",
            "character_sprite": "giraffe",
            "target_sprite": "tree",
            "target_name": "Acacia Tree" if get_lang() == "EN" else "Árbol de Acacia",
            "win_text": t("win_giraffe"),
            "btn_color": (100, 230, 100),
            "btn_hover": (150, 255, 150),
            "theme_color": (34, 139, 34),
            "desc": "Guide the giraffe to the acacia leaves!" if get_lang() == "EN" else "¡Guía a la jirafa hacia las hojas!"
        }
    elif char_key == "otter":
        return {
            "name": "Otter" if get_lang() == "EN" else "Nutria",
            "emoji": "🦦",
            "character_sprite": "otter",
            "target_sprite": "fish",
            "target_name": "River Fish" if get_lang() == "EN" else "Pez de Río",
            "win_text": t("win_otter"),
            "btn_color": (70, 190, 245),
            "btn_hover": (120, 215, 255),
            "theme_color": (0, 115, 175),
            "desc": "Swim through the water to catch the fish!" if get_lang() == "EN" else "¡Nada por el agua para atrapar el pez!"
        }
    else:
        return {
            "name": "Cheetah" if get_lang() == "EN" else "Guepardo",
            "emoji": "🐆",
            "character_sprite": "cheetah",
            "target_sprite": "gazelle",
            "target_name": "Gazelle" if get_lang() == "EN" else "Gacela",
            "win_text": t("win_cheetah"),
            "btn_color": (255, 170, 50),
            "btn_hover": (255, 200, 100),
            "theme_color": (204, 102, 0),
            "desc": "Guide the fast cheetah to the gazelle!" if get_lang() == "EN" else "¡Guía al veloz guepardo hacia la gacela!"
        }

class CharacterDict(dict):
    def __getitem__(self, key):
        return get_char_info(key)
    def get(self, key, default=None):
        if key in ("giraffe", "cheetah", "otter"):
            return get_char_info(key)
        return default

CHARACTERS = CharacterDict({"giraffe": None, "cheetah": None, "otter": None})

def get_save_file_path():
    try:
        return os.path.join(get_base_data_dir(), "progress.json")
    except Exception:
        return "progress.json"

def load_progress(char_key="giraffe"):
    path = get_save_file_path()
    key = "completed_levels_otter" if char_key == "otter" else "completed_levels"
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return set(data.get(key, []))
    except Exception as e:
        print(f"Failed to load progress: {e}")
    return set()

def save_progress(completed_levels, char_key="giraffe"):
    path = get_save_file_path()
    key = "completed_levels_otter" if char_key == "otter" else "completed_levels"
    try:
        data = {}
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        data = loaded
            except Exception:
                data = {}
        data[key] = sorted(list(completed_levels))
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"Failed to save progress: {e}")

def generate_terrain(level, level_idx, is_aquatic=None):
    """
    Deterministically generates terrain distribution:
    - Terrestrial (Giraffe / Cheetah): grass/dry/dirt walkable ground with rock and water obstacles.
    - Aquatic (Otter): water walkable channels with grassy/sandy land banks and river rock obstacles.
    """
    seed = (level_idx + 1) * 7919 + level.width * 313 + level.height * 1009 + level.start_x * 47 + level.goal_y * 89
    rng = random.Random(seed)
    aquatic_mode = (getattr(level, "habitat", "land") == "water") if is_aquatic is None else bool(is_aquatic)

    if aquatic_mode:
        obstacle_types = {}
        if level.obstacles:
            rock_anchor = rng.choice(level.obstacles)
            for (ox, oy) in level.obstacles:
                on_border = (ox == 0 or oy == 0 or ox == level.width - 1 or oy == level.height - 1)
                d_rock = math.hypot(ox - rock_anchor[0], oy - rock_anchor[1])
                if on_border and rng.random() < 0.82:
                    obstacle_types[(ox, oy)] = "land" if rng.random() < 0.78 else "dirt"
                elif d_rock <= 1.8 and rng.random() < 0.65:
                    obstacle_types[(ox, oy)] = "rock"
                else:
                    r_val = rng.random()
                    if r_val < 0.58:
                        obstacle_types[(ox, oy)] = "land"
                    elif r_val < 0.74:
                        obstacle_types[(ox, oy)] = "dirt"
                    else:
                        obstacle_types[(ox, oy)] = "rock"

        ground_types = {}
        for y in range(level.height):
            for x in range(level.width):
                if (x, y) not in obstacle_types:
                    ground_types[(x, y)] = "water"
        return obstacle_types, ground_types

    # 1. Obstacle types: cluster water together into natural ponds / creeks
    obstacle_types = {}
    if level.obstacles:
        name_lower = level.name.lower()
        has_water_theme = any(w in name_lower for w in ["river", "creek", "pool", "water", "splash", "crossing", "hippo", "crocodile"])
        has_water = has_water_theme or (rng.random() < 0.55)

        if has_water and len(level.obstacles) > 0:
            water_anchor = rng.choice(level.obstacles)
            water_radius = rng.uniform(1.2, 2.6)
            for (ox, oy) in level.obstacles:
                d = math.hypot(ox - water_anchor[0], oy - water_anchor[1])
                if d <= water_radius:
                    obstacle_types[(ox, oy)] = "water"
                else:
                    obstacle_types[(ox, oy)] = "rock"
        else:
            for o in level.obstacles:
                obstacle_types[o] = "rock"

    water_tiles = [pos for pos, t in obstacle_types.items() if t == "water"]

    # 2. Ground biome features
    dry_cx = rng.uniform(0, level.width)
    dry_cy = rng.uniform(0, level.height)
    dry_radius = rng.uniform(1.8, 3.4)

    trail_cx = rng.uniform(0, level.width)
    trail_cy = rng.uniform(0, level.height)

    ground_types = {}
    for y in range(level.height):
        for x in range(level.width):
            if (x, y) in obstacle_types:
                continue

            # Proximity to water (muddy banks)
            if water_tiles:
                min_water_dist = min(math.hypot(x - wx, y - wy) for (wx, wy) in water_tiles)
            else:
                min_water_dist = 999.0

            # Muddy shorelines around water
            if min_water_dist <= 1.05:
                ground_types[(x, y)] = "dirt" if rng.random() < 0.85 else "grass"
                continue
            elif min_water_dist <= 1.6:
                if rng.random() < 0.45:
                    ground_types[(x, y)] = "dirt"
                    continue

            # Dry savanna patch with organic noise
            dist_dry = math.hypot(x - dry_cx, y - dry_cy)
            noise = (math.sin(x * 1.5 + seed) * math.cos(y * 1.5 + seed * 0.5)) * 0.6
            effective_dry_dist = dist_dry + noise

            if effective_dry_dist < dry_radius:
                prob = 1.0 - (effective_dry_dist / dry_radius) * 0.5
                ground_types[(x, y)] = "dry" if rng.random() < prob else "grass"
            else:
                # Small animal trail / dirt patch
                dist_trail = math.hypot(x - trail_cx, y - trail_cy)
                if dist_trail < 1.3 and rng.random() < 0.4:
                    ground_types[(x, y)] = "dirt"
                elif rng.random() < 0.06:
                    ground_types[(x, y)] = "dry"
                else:
                    ground_types[(x, y)] = "grass"

    return obstacle_types, ground_types

def draw_grid(surface, level, offset_x, offset_y, tile_size, assets, obstacle_types, ground_types, target_sprite="tree", is_aquatic=None):
    aquatic_mode = (getattr(level, "habitat", "land") == "water") if is_aquatic is None else bool(is_aquatic)
    # Draw background grid
    for y in range(level.height):
        for x in range(level.width):
            rect = pygame.Rect(offset_x + x * tile_size, offset_y + y * tile_size, tile_size, tile_size)

            if aquatic_mode:
                # Base water channel
                if assets.get("water"):
                    surface.blit(assets["water"], rect)
                else:
                    pygame.draw.rect(surface, (50, 130, 220), rect)

                # Obstacles in aquatic mode: Land banks (grass/dirt) or River Rocks
                if (x, y) in level.obstacles:
                    obs_type = obstacle_types.get((x, y), "land")
                    if obs_type == "dirt" and assets.get("grass_dirt"):
                        surface.blit(assets["grass_dirt"], rect)
                        pygame.draw.rect(surface, (140, 120, 80), rect, 2)
                    elif obs_type in ("land", "water", "grass") and assets.get("grass"):
                        surface.blit(assets["grass"], rect)
                        pygame.draw.rect(surface, (85, 155, 85), rect, 2)
                    elif assets.get("rock"):
                        rock_rect = assets["rock"].get_rect(center=rect.center)
                        surface.blit(assets["rock"], rock_rect)
                    else:
                        color = (110, 180, 100) if obs_type in ("land", "grass") else (140, 140, 140)
                        pygame.draw.rect(surface, color, rect)
                elif x == level.goal_x and y == level.goal_y:
                    target_img = assets.get(target_sprite) or assets.get("fish") or assets.get("tree")
                    if target_img:
                        target_rect = target_img.get_rect(center=rect.center)
                        surface.blit(target_img, target_rect)
                    else:
                        pygame.draw.circle(surface, (255, 165, 0), rect.center, tile_size // 3)

                pygame.draw.rect(surface, (70, 150, 210), rect, 2)
            else:
                # Ground texture
                g_type = ground_types.get((x, y), "grass")
                if g_type == "dry" and assets.get("grass_dry"):
                    grass_img = assets["grass_dry"]
                elif g_type == "dirt" and assets.get("grass_dirt"):
                    grass_img = assets["grass_dirt"]
                else:
                    grass_img = assets.get("grass")

                if grass_img:
                    surface.blit(grass_img, rect)
                else:
                    pygame.draw.rect(surface, (200, 255, 200), rect)

                # Obstacles
                if (x, y) in level.obstacles:
                    obs_type = obstacle_types.get((x, y), "rock")
                    if obs_type == "water" and assets.get("water"):
                        surface.blit(assets["water"], rect)
                    elif assets.get("rock"):
                        rock_rect = assets["rock"].get_rect(center=rect.center)
                        surface.blit(assets["rock"], rock_rect)
                    else:
                        color = (50, 100, 200) if obs_type == "water" else (150, 150, 150)
                        pygame.draw.rect(surface, color, rect)

                # Goal
                elif x == level.goal_x and y == level.goal_y:
                    target_img = assets.get(target_sprite) or assets.get("tree")
                    if target_img:
                        target_rect = target_img.get_rect(center=rect.center)
                        surface.blit(target_img, target_rect)
                    else:
                        pygame.draw.circle(surface, (50, 200, 50), rect.center, tile_size // 3)

                pygame.draw.rect(surface, (150, 200, 150), rect, 2) # Grid lines
def character_select_menu(screen, assets):
    """Start menu screen to choose between Giraffe, Cheetah, and Otter"""
    global IS_FULLSCREEN
    clock = pygame.time.Clock()
    font_title = pygame.font.Font(None, 52)
    font_sub = pygame.font.Font(None, 30)
    font_card_title = pygame.font.Font(None, 38)
    font_card_desc = pygame.font.Font(None, 22)
    bg_image = None
    try:
        raw_bg = assets.get("menu_bg_raw")
        if raw_bg:
            bg_image = pygame.transform.scale(raw_bg, screen.get_size())
    except Exception:
        pass
    card_w, card_h = 285, 420
    gap = 26
    tot_cards_w = 3 * card_w + 2 * gap
    start_x = (screen.get_width() - tot_cards_w) // 2
    card1_rect = pygame.Rect(start_x, 160, card_w, card_h)
    card2_rect = pygame.Rect(start_x + card_w + gap, 160, card_w, card_h)
    card3_rect = pygame.Rect(start_x + 2 * (card_w + gap), 160, card_w, card_h)

    btn_fs = Button(screen.get_width() - 110, 12, 95, 34,
                    t("windowed") if IS_FULLSCREEN else t("fullscreen"),
                    (110, 160, 255), (160, 205, 255), "TOGGLE_FS", font_size=20)
    btn_lang = Button(btn_fs.rect.left - 8 - 56, 12, 56, 34, get_lang(),
                      (190, 225, 255), (220, 240, 255), "TOGGLE_LANG", font_size=20)
    btn_mute = Button(btn_lang.rect.left - 8 - 110, 12, 110, 34,
                      t("sound_off") if sound_manager.is_muted else t("sound_on"),
                      (255, 180, 180) if sound_manager.is_muted else (210, 240, 210),
                      (255, 205, 205) if sound_manager.is_muted else (230, 250, 230),
                      "TOGGLE_MUTE", font_size=20)

    btn1 = Button(card1_rect.x + 22, card1_rect.bottom - 65, card_w - 44, 48, 
                  t("card_btn_giraffe"), (100, 230, 100), (160, 255, 160), "giraffe", font_size=24)
    btn2 = Button(card2_rect.x + 22, card2_rect.bottom - 65, card_w - 44, 48, 
                  t("card_btn_cheetah"), (255, 170, 50), (255, 210, 110), "cheetah", font_size=24)
    btn3 = Button(card3_rect.x + 22, card3_rect.bottom - 65, card_w - 44, 48, 
                  t("card_btn_otter"), (70, 190, 245), (125, 215, 255), "otter", font_size=24)
    preview_giraffe = pygame.transform.scale(assets["giraffe"], (96, 96)) if assets.get("giraffe") else None
    preview_tree = pygame.transform.scale(assets["tree"], (80, 80)) if assets.get("tree") else None
    preview_cheetah = pygame.transform.scale(assets["cheetah"], (96, 96)) if assets.get("cheetah") else None
    preview_gazelle = pygame.transform.scale(assets["gazelle"], (80, 80)) if assets.get("gazelle") else None
    preview_otter = pygame.transform.scale(assets["otter"], (96, 96)) if assets.get("otter") else None
    preview_fish = pygame.transform.scale(assets["fish"], (80, 80)) if assets.get("fish") else None
    e1_img = pygame.transform.scale(assets["emoji_giraffe"], (30, 30)) if assets.get("emoji_giraffe") else None
    e2_img = pygame.transform.scale(assets["emoji_cheetah"], (30, 30)) if assets.get("emoji_cheetah") else None
    e3_img = pygame.transform.scale(assets["emoji_otter"], (30, 30)) if assets.get("emoji_otter") else None
    menu_overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    menu_overlay.fill((255, 255, 255, 140))

    def render_fitted_desc(text, color, max_w):
        sz = 22
        f = get_cached_font(sz)
        while f.size(text)[0] > max_w and sz > 13:
            sz -= 1
            f = get_cached_font(sz)
        return f.render(text, True, color)

    def reposition_char_elements():
        scr_w = screen.get_width()
        if is_android():
            btn_lang.rect.x = scr_w - 15 - 56
        else:
            btn_fs.rect.x = scr_w - 110
            btn_lang.rect.x = btn_fs.rect.left - 8 - 56
        btn_mute.rect.x = btn_lang.rect.left - 8 - 110
        s_x = (scr_w - tot_cards_w) // 2
        card1_rect.x = s_x
        card2_rect.x = s_x + card_w + gap
        card3_rect.x = s_x + 2 * (card_w + gap)
        btn1.rect.x = card1_rect.x + 22
        btn2.rect.x = card2_rect.x + 22
        btn3.rect.x = card3_rect.x + 22

    reposition_char_elements()

    def refresh_char_texts():
        btn_fs.text = t("windowed") if IS_FULLSCREEN else t("fullscreen")
        btn_lang.text = get_lang()
        btn_mute.text = t("sound_off") if sound_manager.is_muted else t("sound_on")
        btn_mute.color = (255, 180, 180) if sound_manager.is_muted else (210, 240, 210)
        btn_mute.hover_color = (255, 205, 205) if sound_manager.is_muted else (230, 250, 230)
        btn1.text = t("card_btn_giraffe")
        btn2.text = t("card_btn_cheetah")
        btn3.text = t("card_btn_otter")

    while True:
        mouse_pos = pygame.mouse.get_pos()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11:
                    IS_FULLSCREEN = not IS_FULLSCREEN
                    screen = get_screen()
                    menu_overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
                    menu_overlay.fill((255, 255, 255, 140))
                    if assets.get("menu_bg_raw"):
                        bg_image = pygame.transform.scale(assets["menu_bg_raw"], screen.get_size())
                    reposition_char_elements()
                    refresh_char_texts()
                elif event.key == pygame.K_l:
                    toggle_lang()
                    refresh_char_texts()
                    sound_manager.play_click()
                elif event.key == pygame.K_m:
                    sound_manager.toggle_mute()
                    refresh_char_texts()
                elif event.key in (pygame.K_ESCAPE, getattr(pygame, "K_AC_BACK", -999)):
                    pygame.quit()
                    sys.exit()

            if not is_android():
                fs_act = btn_fs.handle_event(event)
                if fs_act:
                    IS_FULLSCREEN = not IS_FULLSCREEN
                    screen = get_screen()
                    menu_overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
                    menu_overlay.fill((255, 255, 255, 140))
                    if assets.get("menu_bg_raw"):
                        bg_image = pygame.transform.scale(assets["menu_bg_raw"], screen.get_size())
                    reposition_char_elements()
                    refresh_char_texts()

            lang_act = btn_lang.handle_event(event)
            if lang_act:
                toggle_lang()
                refresh_char_texts()
                sound_manager.play_click()

            mute_act = btn_mute.handle_event(event)
            if mute_act:
                sound_manager.toggle_mute()
                refresh_char_texts()

            action1 = btn1.handle_event(event)
            if action1:
                sound_manager.play_click()
                return action1
            action2 = btn2.handle_event(event)
            if action2:
                sound_manager.play_click()
                return action2
            action3 = btn3.handle_event(event)
            if action3:
                sound_manager.play_click()
                return action3

            # Allow clicking anywhere on the cards
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if card1_rect.collidepoint(event.pos):
                    sound_manager.play_click()
                    return "giraffe"
                elif card2_rect.collidepoint(event.pos):
                    sound_manager.play_click()
                    return "cheetah"
                elif card3_rect.collidepoint(event.pos):
                    sound_manager.play_click()
                    return "otter"

        # Background
        if bg_image:
            screen.blit(bg_image, (0, 0))
            screen.blit(menu_overlay, (0, 0))
        else:
            screen.fill((135, 206, 235))

        # Header
        title = font_title.render(t("choose_hero_title"), True, (0, 90, 0))
        title_rect = title.get_rect(center=(screen.get_width() // 2, 78))
        pygame.draw.rect(screen, (255, 255, 255), title_rect.inflate(36, 16), border_radius=12)
        pygame.draw.rect(screen, (0, 110, 0), title_rect.inflate(36, 16), 4, border_radius=12)
        screen.blit(title, title_rect)
        subtitle = font_sub.render(t("choose_hero_sub"), True, (40, 40, 40))
        sub_rect = subtitle.get_rect(center=(screen.get_width() // 2, 126))
        screen.blit(subtitle, sub_rect)

        # Header buttons
        btn_mute.draw(screen, mouse_pos)
        btn_lang.draw(screen, mouse_pos)
        if not is_android():
            btn_fs.draw(screen, mouse_pos)

        # Draw Card 1: Giraffe
        hover1 = card1_rect.collidepoint(mouse_pos)
        c1_bg = (240, 255, 240) if hover1 else (255, 255, 255)
        c1_border = (40, 160, 40) if hover1 else (180, 210, 180)
        pygame.draw.rect(screen, c1_bg, card1_rect, border_radius=16)
        pygame.draw.rect(screen, c1_border, card1_rect, 4 if hover1 else 2, border_radius=16)
        t1 = font_card_title.render(t("hero_giraffe"), True, (0, 120, 0))
        if e1_img:
            tot_w = t1.get_width() + e1_img.get_width() + 8
            sx = card1_rect.centerx - tot_w // 2
            screen.blit(e1_img, (sx, card1_rect.y + 20))
            screen.blit(t1, (sx + e1_img.get_width() + 8, card1_rect.y + 22))
        else:
            screen.blit(t1, (card1_rect.centerx - t1.get_width() // 2, card1_rect.y + 20))
        if preview_giraffe and preview_tree:
            screen.blit(preview_giraffe, (card1_rect.x + 26, card1_rect.y + 88))
            arr_x = card1_rect.centerx
            arr_y = card1_rect.y + 138
            pygame.draw.polygon(screen, (0, 160, 0), [(arr_x - 8, arr_y - 10), (arr_x + 8, arr_y), (arr_x - 8, arr_y + 10)])
            screen.blit(preview_tree, (card1_rect.right - 26 - 80, card1_rect.y + 96))
        desc1_a = render_fitted_desc(t("card_goal_giraffe"), (40, 80, 40), card_w - 20)
        desc1_b = render_fitted_desc(t("card_desc_giraffe"), (80, 80, 80), card_w - 20)
        screen.blit(desc1_a, (card1_rect.centerx - desc1_a.get_width() // 2, card1_rect.y + 245))
        screen.blit(desc1_b, (card1_rect.centerx - desc1_b.get_width() // 2, card1_rect.y + 278))
        btn1.draw(screen, mouse_pos)

        # Draw Card 2: Cheetah
        hover2 = card2_rect.collidepoint(mouse_pos)
        c2_bg = (255, 248, 235) if hover2 else (255, 255, 255)
        c2_border = (230, 120, 0) if hover2 else (230, 200, 170)
        pygame.draw.rect(screen, c2_bg, card2_rect, border_radius=16)
        pygame.draw.rect(screen, c2_border, card2_rect, 4 if hover2 else 2, border_radius=16)
        t2 = font_card_title.render(t("hero_cheetah"), True, (200, 80, 0))
        if e2_img:
            tot_w = t2.get_width() + e2_img.get_width() + 8
            sx = card2_rect.centerx - tot_w // 2
            screen.blit(e2_img, (sx, card2_rect.y + 20))
            screen.blit(t2, (sx + e2_img.get_width() + 8, card2_rect.y + 22))
        else:
            screen.blit(t2, (card2_rect.centerx - t2.get_width() // 2, card2_rect.y + 20))
        if preview_cheetah and preview_gazelle:
            screen.blit(preview_cheetah, (card2_rect.x + 26, card2_rect.y + 88))
            arr_x = card2_rect.centerx
            arr_y = card2_rect.y + 138
            pygame.draw.polygon(screen, (220, 100, 0), [(arr_x - 8, arr_y - 10), (arr_x + 8, arr_y), (arr_x - 8, arr_y + 10)])
            screen.blit(preview_gazelle, (card2_rect.right - 26 - 80, card2_rect.y + 96))
        desc2_a = render_fitted_desc(t("card_goal_cheetah"), (120, 50, 0), card_w - 20)
        desc2_b = render_fitted_desc(t("card_desc_cheetah"), (80, 80, 80), card_w - 20)
        screen.blit(desc2_a, (card2_rect.centerx - desc2_a.get_width() // 2, card2_rect.y + 245))
        screen.blit(desc2_b, (card2_rect.centerx - desc2_b.get_width() // 2, card2_rect.y + 278))
        btn2.draw(screen, mouse_pos)

        # Draw Card 3: Otter
        hover3 = card3_rect.collidepoint(mouse_pos)
        c3_bg = (235, 250, 255) if hover3 else (255, 255, 255)
        c3_border = (0, 140, 210) if hover3 else (170, 215, 235)
        pygame.draw.rect(screen, c3_bg, card3_rect, border_radius=16)
        pygame.draw.rect(screen, c3_border, card3_rect, 4 if hover3 else 2, border_radius=16)
        t3 = font_card_title.render(t("hero_otter"), True, (0, 115, 175))
        if e3_img:
            tot_w = t3.get_width() + e3_img.get_width() + 8
            sx = card3_rect.centerx - tot_w // 2
            screen.blit(e3_img, (sx, card3_rect.y + 20))
            screen.blit(t3, (sx + e3_img.get_width() + 8, card3_rect.y + 22))
        else:
            screen.blit(t3, (card3_rect.centerx - t3.get_width() // 2, card3_rect.y + 20))
        if preview_otter and preview_fish:
            screen.blit(preview_otter, (card3_rect.x + 26, card3_rect.y + 88))
            arr_x = card3_rect.centerx
            arr_y = card3_rect.y + 138
            pygame.draw.polygon(screen, (0, 140, 210), [(arr_x - 8, arr_y - 10), (arr_x + 8, arr_y), (arr_x - 8, arr_y + 10)])
            screen.blit(preview_fish, (card3_rect.right - 26 - 80, card3_rect.y + 96))
        desc3_a = render_fitted_desc(t("card_goal_otter"), (0, 95, 150), card_w - 20)
        desc3_b = render_fitted_desc(t("card_desc_otter"), (80, 80, 80), card_w - 20)
        screen.blit(desc3_a, (card3_rect.centerx - desc3_a.get_width() // 2, card3_rect.y + 245))
        screen.blit(desc3_b, (card3_rect.centerx - desc3_b.get_width() // 2, card3_rect.y + 278))
        btn3.draw(screen, mouse_pos)
        pygame.display.flip()
        clock.tick(60)
def main_menu(screen, selected_char, assets, completed_levels, initial_chapter=None):
    global IS_FULLSCREEN
    
    active_levels = get_levels_for_char(selected_char)
    char_info = CHARACTERS.get(selected_char, CHARACTERS["giraffe"])
    font_title = pygame.font.Font(None, 52)
    font_sub = pygame.font.Font(None, 24)
    font_chap_title = pygame.font.Font(None, 28)
    font_card_num = pygame.font.Font(None, 24)
    font_card_name = pygame.font.Font(None, 20)
    font_hint = pygame.font.Font(None, 22)
    bg_image = None
    try:
        raw_bg = assets.get("menu_bg_raw")
        if raw_bg:
            bg_image = pygame.transform.scale(raw_bg, screen.get_size())
    except Exception:
        pass

    star_icon = pygame.transform.scale(assets["emoji_star"], (22, 22)) if assets.get("emoji_star") else None
    icon_switch = pygame.transform.scale(assets["emoji_switch"], (16, 16)) if assets.get("emoji_switch") else None
    icon_custom = pygame.transform.scale(assets["emoji_custom"], (16, 16)) if assets.get("emoji_custom") else None
    icon_editor = pygame.transform.scale(assets["emoji_editor"], (16, 16)) if assets.get("emoji_editor") else None
    hero_emoji_img = assets.get(f"emoji_{selected_char}")
    mini_hero = pygame.transform.scale(hero_emoji_img, (22, 22)) if hero_emoji_img else None
    if selected_char == "otter":
        target_emoji_key = "emoji_fish"
    elif selected_char == "giraffe":
        target_emoji_key = "emoji_leaf"
    else:
        target_emoji_key = "emoji_gazelle"
    target_emoji_img = assets.get(target_emoji_key)
    mini_target = pygame.transform.scale(target_emoji_img, (22, 22)) if target_emoji_img else None

    # Header action buttons
    fs_w = 100
    lang_w = 52
    mute_w = 115
    hero_w = 145
    cust_w = 130
    ed_w = 125
    gap = 8
    top_y = 16
    btn_h = 36

    btn_fs = Button(0, top_y, fs_w, btn_h, t("windowed") if IS_FULLSCREEN else t("fullscreen"), (110, 160, 255), (160, 205, 255), "TOGGLE_FS", font_size=20)
    btn_lang = Button(0, top_y, lang_w, btn_h, get_lang(), (190, 225, 255), (220, 240, 255), "TOGGLE_LANG", font_size=20)
    btn_mute = Button(0, top_y, mute_w, btn_h, t("sound_off") if sound_manager.is_muted else t("sound_on"), (255, 180, 180) if sound_manager.is_muted else (210, 240, 210), (255, 205, 205) if sound_manager.is_muted else (230, 250, 230), "TOGGLE_MUTE", font_size=20)
    btn_change_hero = Button(0, top_y, hero_w, btn_h, t("switch_hero"), (255, 235, 60), (255, 248, 170), "SWITCH_HERO", icon=icon_switch, icon_pos="right", font_size=20)
    btn_custom = Button(0, top_y, cust_w, btn_h, t("play_custom"), (120, 220, 130), (160, 245, 170), "PLAY_CUSTOM_MENU", icon=icon_custom, icon_pos="right", font_size=20)
    btn_editor = Button(0, top_y, ed_w, btn_h, t("level_editor"), (255, 185, 60), (255, 215, 110), "LEVEL_EDITOR", icon=icon_editor, icon_pos="right", font_size=20)

    def reposition_header_buttons(scr_w):
        if is_android():
            btn_lang.rect.width = lang_w
            btn_lang.rect.x = scr_w - 18 - lang_w
        else:
            btn_fs.rect.width = fs_w
            btn_fs.rect.x = scr_w - 18 - fs_w
            btn_lang.rect.width = lang_w
            btn_lang.rect.x = btn_fs.rect.left - gap - lang_w
        btn_mute.rect.width = mute_w
        btn_mute.rect.x = btn_lang.rect.left - gap - mute_w
        btn_change_hero.rect.width = hero_w
        btn_change_hero.rect.x = btn_mute.rect.left - gap - hero_w
        btn_custom.rect.width = cust_w
        btn_custom.rect.x = btn_change_hero.rect.left - gap - cust_w
        btn_editor.rect.width = ed_w
        btn_editor.rect.x = btn_custom.rect.left - gap - ed_w

    reposition_header_buttons(screen.get_width())

    # Start at remembered chapter or chapter of first uncompleted level
    if initial_chapter is not None:
        current_chapter = max(0, min(9, int(initial_chapter)))
    else:
        current_chapter = 0
        for i in range(len(active_levels)):
            if i not in completed_levels:
                current_chapter = i // 20
                break

    # Chapter nav buttons
    btn_prev = Button(50, 150, 100, 36, t("prev_chapter"), (200, 225, 255), (225, 240, 255), "PREV_CHAP", font_size=22)
    btn_next = Button(screen.get_width() - 150, 150, 100, 36, t("next_chapter"), (200, 225, 255), (225, 240, 255), "NEXT_CHAP", font_size=22)

    def refresh_menu_texts():
        nonlocal char_info
        char_info = CHARACTERS[selected_char]
        btn_fs.text = t("windowed") if IS_FULLSCREEN else t("fullscreen")
        btn_lang.text = get_lang()
        btn_mute.text = t("sound_off") if sound_manager.is_muted else t("sound_on")
        btn_mute.color = (255, 180, 180) if sound_manager.is_muted else (210, 240, 210)
        btn_mute.hover_color = (255, 205, 205) if sound_manager.is_muted else (230, 250, 230)
        btn_change_hero.text = t("switch_hero")
        btn_custom.text = t("play_custom")
        btn_editor.text = t("level_editor")
        btn_prev.text = t("prev_chapter")
        btn_next.text = t("next_chapter")

    clock = pygame.time.Clock()
    menu_overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    menu_overlay.fill((255, 255, 255, 140))

    while True:
        mouse_pos = pygame.mouse.get_pos()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                IS_FULLSCREEN = not IS_FULLSCREEN
                screen = get_screen()
                menu_overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
                menu_overlay.fill((255, 255, 255, 140))
                if assets.get("menu_bg_raw"):
                    bg_image = pygame.transform.scale(assets["menu_bg_raw"], screen.get_size())
                reposition_header_buttons(screen.get_width())
                btn_next.rect.x = screen.get_width() - 150
                refresh_menu_texts()
            elif event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, getattr(pygame, "K_AC_BACK", -999)):
                    pygame.quit()
                    sys.exit()
                elif event.key in (pygame.K_LEFT, pygame.K_PAGEUP):
                    current_chapter = (current_chapter - 1) % 10
                    sound_manager.play_click()
                elif event.key in (pygame.K_RIGHT, pygame.K_PAGEDOWN):
                    current_chapter = (current_chapter + 1) % 10
                    sound_manager.play_click()
                elif event.key == pygame.K_m:
                    sound_manager.toggle_mute()
                    refresh_menu_texts()
                elif event.key == pygame.K_l:
                    toggle_lang()
                    refresh_menu_texts()
                    sound_manager.play_click()

            # Handle header buttons
            hero_act = btn_change_hero.handle_event(event)
            if hero_act:
                sound_manager.play_click()
                return hero_act
            ed_act = btn_editor.handle_event(event)
            if ed_act:
                sound_manager.play_click()
                return ed_act
            cust_act = btn_custom.handle_event(event)
            if cust_act:
                sound_manager.play_click()
                saved_levels = load_custom_levels()
                if saved_levels:
                    custom_lvl = custom_dict_to_level(saved_levels[0])
                    custom_lvl.custom_idx = 0
                    custom_lvl.from_editor = False
                    return ("PLAY_CUSTOM", custom_lvl)
                else:
                    return "LEVEL_EDITOR"
            if not is_android():
                fs_act = btn_fs.handle_event(event)
                if fs_act:
                    IS_FULLSCREEN = not IS_FULLSCREEN
                    screen = get_screen()
                    menu_overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
                    menu_overlay.fill((255, 255, 255, 140))
                    if assets.get("menu_bg_raw"):
                        bg_image = pygame.transform.scale(assets["menu_bg_raw"], screen.get_size())
                    reposition_header_buttons(screen.get_width())
                    btn_next.rect.x = screen.get_width() - 150
                    refresh_menu_texts()
            lang_act = btn_lang.handle_event(event)
            if lang_act:
                toggle_lang()
                refresh_menu_texts()
                sound_manager.play_click()
            mute_act = btn_mute.handle_event(event)
            if mute_act:
                sound_manager.toggle_mute()
                refresh_menu_texts()

            # Chapter navigation
            if btn_prev.handle_event(event):
                current_chapter = (current_chapter - 1) % 10
                sound_manager.play_click()
            if btn_next.handle_event(event):
                current_chapter = (current_chapter + 1) % 10
                sound_manager.play_click()

            # Chapter pill clicks and Level grid clicks
            pill_start_x = (screen.get_width() - (10 * 44 + 9 * 8)) // 2
            pill_y = 612
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                # Check chapter pills
                for ch in range(10):
                    p_rect = pygame.Rect(pill_start_x + ch * 52, pill_y, 44, 30)
                    if p_rect.collidepoint(event.pos):
                        current_chapter = ch
                        sound_manager.play_click()
                        break

                # Check level grid clicks
                grid_start_x = (screen.get_width() - (5 * 172 + 4 * 16)) // 2
                grid_start_y = 200
                for r in range(4):
                    for c in range(5):
                        card_rect = pygame.Rect(grid_start_x + c * 188, grid_start_y + r * 102, 172, 90)
                        if card_rect.collidepoint(event.pos):
                            slot_idx = r * 5 + c
                            lvl_idx = current_chapter * 20 + slot_idx
                            if lvl_idx < len(active_levels):
                                sound_manager.play_click()
                                return lvl_idx

        # Background
        if bg_image:
            screen.blit(bg_image, (0, 0))
            screen.blit(menu_overlay, (0, 0))
        else:
            screen.fill((135, 206, 235))

        # Sticky Top Header Bar
        pygame.draw.rect(screen, (255, 255, 255), (0, 0, screen.get_width(), 138))
        pygame.draw.line(screen, (180, 180, 180), (0, 137), (screen.get_width(), 137), 2)

        # Title
        title = font_title.render("SavannaCode!", True, (0, 100, 0))
        screen.blit(title, (25, 18))

        # Hero status line
        badge_y = 86
        cx = 28
        s1 = font_sub.render(t("playing_as"), True, (70, 70, 70))
        screen.blit(s1, (cx, badge_y))
        cx += s1.get_width() + 4

        if mini_hero:
            screen.blit(mini_hero, (cx, badge_y - 2))
            cx += mini_hero.get_width() + 6

        s2 = font_sub.render(f"{char_info['name']}   |   {t('goal')}", True, char_info["theme_color"])
        screen.blit(s2, (cx, badge_y))
        cx += s2.get_width() + 4

        if mini_target:
            screen.blit(mini_target, (cx, badge_y - 2))
            cx += mini_target.get_width() + 6

        s3 = font_sub.render(f"{char_info['target_name']}   |   {t('completed')}{len(completed_levels)}/{len(active_levels)} ", True, (70, 70, 70))
        screen.blit(s3, (cx, badge_y))
        cx += s3.get_width() + 4

        if star_icon:
            screen.blit(star_icon, (cx, badge_y - 2))

        # Header action buttons
        btn_editor.draw(screen, mouse_pos)
        btn_custom.draw(screen, mouse_pos)
        btn_change_hero.draw(screen, mouse_pos)
        btn_mute.draw(screen, mouse_pos)
        btn_lang.draw(screen, mouse_pos)
        if not is_android():
            btn_fs.draw(screen, mouse_pos)

        # Chapter Navigation Bar
        btn_prev.draw(screen, mouse_pos)
        btn_next.draw(screen, mouse_pos)

        chap_key = f"otter_world_{current_chapter + 1}" if selected_char == "otter" else f"world_{current_chapter + 1}"
        chap_name = t(chap_key)
        clean_chap_name = chap_name.split('. ', 1)[-1] if '. ' in chap_name else chap_name
        chap_start = current_chapter * 20
        chap_done = sum(1 for lvl_i in range(chap_start, min(chap_start + 20, len(active_levels))) if lvl_i in completed_levels)
        chap_title_str = f"{t('chapter')} {current_chapter + 1}: {clean_chap_name}   ({chap_done}/20"
        chap_col = (0, 85, 140) if selected_char == "otter" else (0, 80, 0)
        title_surf = font_chap_title.render(chap_title_str, True, chap_col)
        star_w = star_icon.get_width() + 6 if star_icon else 10
        tot_w = title_surf.get_width() + star_w + 16
        chap_rect = pygame.Rect(screen.get_width() // 2 - tot_w // 2, 148, tot_w, 38)
        pygame.draw.rect(screen, (255, 255, 255), chap_rect, border_radius=8)
        pygame.draw.rect(screen, (80, 155, 205) if selected_char == "otter" else (100, 160, 100), chap_rect, 2, border_radius=8)
        screen.blit(title_surf, (chap_rect.x + 10, chap_rect.y + 9))
        if star_icon:
            screen.blit(star_icon, (chap_rect.x + 10 + title_surf.get_width() + 4, chap_rect.y + 7))
            close_x = chap_rect.x + 10 + title_surf.get_width() + 4 + star_icon.get_width()
        else:
            close_x = chap_rect.x + 10 + title_surf.get_width() + 2
        close_paren = font_chap_title.render(")", True, chap_col)
        screen.blit(close_paren, (close_x, chap_rect.y + 9))

        # Level Grid (5 columns x 4 rows)
        grid_start_x = (screen.get_width() - (5 * 172 + 4 * 16)) // 2
        grid_start_y = 200
        for r in range(4):
            for c in range(5):
                slot_idx = r * 5 + c
                lvl_idx = current_chapter * 20 + slot_idx
                if lvl_idx >= len(active_levels):
                    continue
                lvl = active_levels[lvl_idx]
                lvl_name = lvl.get_title(lvl_idx, selected_char, get_lang(), include_prefix=False) if hasattr(lvl, "get_title") else (lvl.name_giraffe if selected_char == "giraffe" else lvl.name_cheetah)
                is_done = lvl_idx in completed_levels

                card_rect = pygame.Rect(grid_start_x + c * 188, grid_start_y + r * 102, 172, 90)
                hover = card_rect.collidepoint(mouse_pos)

                if is_done:
                    c_bg = (255, 246, 175) if hover else (255, 238, 140)
                    c_border = (230, 160, 0) if hover else (210, 160, 20)
                else:
                    if hover:
                        if selected_char == "otter":
                            c_bg = (235, 250, 255)
                        elif selected_char == "giraffe":
                            c_bg = (240, 255, 240)
                        else:
                            c_bg = (255, 246, 235)
                        c_border = char_info["theme_color"]
                    else:
                        c_bg = (255, 255, 255)
                        c_border = (175, 205, 225) if selected_char == "otter" else (190, 210, 190)

                pygame.draw.rect(screen, c_bg, card_rect, border_radius=10)
                pygame.draw.rect(screen, c_border, card_rect, 3 if hover else 2, border_radius=10)

                # Number badge
                num_text = f"{t('level_title')} {lvl_idx + 1}"
                if selected_char == "otter":
                    num_col = (0, 110, 175)
                elif selected_char == "giraffe":
                    num_col = (0, 110, 0)
                else:
                    num_col = (190, 80, 0)
                num_surf = font_card_num.render(num_text, True, num_col)
                screen.blit(num_surf, (card_rect.x + 12, card_rect.y + 12))

                if is_done and star_icon:
                    screen.blit(star_icon, (card_rect.right - 30, card_rect.y + 10))

                # Level Name
                name_surf = font_card_name.render(lvl_name, True, (40, 40, 40))
                if name_surf.get_width() > 154:
                    short_name = lvl_name
                    while short_name and font_card_name.render(short_name + "...", True, (40, 40, 40)).get_width() > 154:
                        short_name = short_name[:-1]
                    name_surf = font_card_name.render(short_name + "...", True, (40, 40, 40))
                name_rect = name_surf.get_rect(center=(card_rect.centerx, card_rect.y + 58))
                screen.blit(name_surf, name_rect)

        # Chapter Jump Pills
        pill_start_x = (screen.get_width() - (10 * 44 + 9 * 8)) // 2
        pill_y = 612
        for ch in range(10):
            p_rect = pygame.Rect(pill_start_x + ch * 52, pill_y, 44, 30)
            is_cur = (ch == current_chapter)
            p_hover = p_rect.collidepoint(mouse_pos)
            if is_cur:
                p_bg = char_info["theme_color"]
                if selected_char == "otter":
                    p_bd = (0, 65, 110)
                elif selected_char == "giraffe":
                    p_bd = (0, 60, 0)
                else:
                    p_bd = (150, 50, 0)
                txt_col = (255, 255, 255)
            else:
                p_bg = (240, 245, 240) if p_hover else (255, 255, 255)
                p_bd = char_info["theme_color"] if p_hover else (180, 190, 180)
                txt_col = (40, 40, 40)
            pygame.draw.rect(screen, p_bg, p_rect, border_radius=6)
            pygame.draw.rect(screen, p_bd, p_rect, 2, border_radius=6)
            p_txt = font_card_num.render(str(ch + 1), True, txt_col)
            screen.blit(p_txt, p_txt.get_rect(center=p_rect.center))

        # Bottom Navigation Hint
        hint_surf = font_hint.render(t("menu_nav_hint"), True, (80, 80, 80))
        screen.blit(hint_surf, hint_surf.get_rect(center=(screen.get_width() // 2, 660)))

        pygame.display.flip()
        clock.tick(60)
def main():
    global IS_FULLSCREEN
    
    pygame.init()
    # Initialize display FIRST so we can use .convert() on images
    
    screen = get_screen()
    pygame.display.set_caption("SavannaCode: Giraffe, Cheetah & Otter")
    try:
        icon_path = get_resource_path(os.path.join("assets", "icon.png"))
        app_icon = pygame.image.load(icon_path)
        pygame.display.set_icon(app_icon)
    except Exception as e:
        print(f"Failed to load app icon: {e}")
    # Load game assets
    assets = {}
    def load_image(filename, size=None):
        try:
            path = get_resource_path(os.path.join("assets", filename))
            if filename.endswith(".png"):
                img = pygame.image.load(path).convert_alpha()
            else:
                img = pygame.image.load(path).convert()
            if size:
                return pygame.transform.scale(img, size)
            return img
        except Exception as e:
            print(f"Failed to load {filename}: {e}")
            return None
    assets["giraffe"] = load_image("giraffe.png")
    assets["giraffe_walk"] = [
        load_image("giraffe_walk1.png") or assets["giraffe"],
        load_image("giraffe_walk2.png") or assets["giraffe"]
    ]
    assets["cheetah"] = load_image("cheetah.png")
    assets["cheetah_walk"] = [
        load_image("cheetah_walk1.png") or assets["cheetah"],
        load_image("cheetah_walk2.png") or assets["cheetah"]
    ]
    assets["tree"] = load_image("tree.png")
    assets["gazelle"] = load_image("gazelle.png")
    assets["rock"] = load_image("rock.png")
    assets["grass"] = load_image("grass.jpg")
    assets["grass_dry"] = load_image("grass_dry.jpg")
    assets["grass_dirt"] = load_image("grass_dirt.jpg")
    assets["water"] = load_image("water.jpg")
    assets["menu_bg_raw"] = load_image("menu_bg.jpg")
    assets["emoji_giraffe"] = load_image("emoji_giraffe.png")
    assets["emoji_cheetah"] = load_image("emoji_cheetah.png")
    assets["emoji_star"] = load_image("emoji_star.png")
    assets["emoji_switch"] = load_image("emoji_switch.png")
    assets["emoji_leaf"] = load_image("emoji_leaf.png")
    assets["emoji_gazelle"] = load_image("emoji_gazelle.png")
    assets["emoji_editor"] = load_image("emoji_editor.png")
    assets["emoji_custom"] = load_image("emoji_custom.png")
    assets["emoji_save"] = load_image("emoji_save.png")
    assets["emoji_play"] = load_image("emoji_play.png")
    assets.update(load_or_generate_otter_assets(get_resource_path("assets"), load_image))

    assets_cache = {}
    def get_scaled_assets(tile_size):
        if tile_size not in assets_cache:
            scaled = {}
            for k, v in assets.items():
                if k.startswith("emoji_") or k.endswith("_raw") or v is None:
                    scaled[k] = v
                elif isinstance(v, list):
                    scaled[k] = [pygame.transform.scale(f, (tile_size, tile_size)) if f else None for f in v]
                elif isinstance(v, pygame.Surface):
                    scaled[k] = pygame.transform.scale(v, (tile_size, tile_size))
                else:
                    scaled[k] = v
            assets_cache[tile_size] = scaled
        return assets_cache[tile_size]

    state = "CHAR_SELECT"
    selected_character = "giraffe"
    current_level_idx = 0

    playing_custom = False
    custom_level_obj = None
    current_custom_idx = 0
    custom_from_editor = False
    custom_total_count = 0
    level = None

    # In-game top header action buttons
    btn_ingame_fs = Button(LOGICAL_WIDTH - 65, 8, 50, 32, t("btn_fs_windowed") if IS_FULLSCREEN else t("btn_fs_fullscreen"), (110, 160, 255), (160, 205, 255), "TOGGLE_FS", font_size=18)
    btn_ingame_lang = Button(LOGICAL_WIDTH - 120, 8, 48, 32, get_lang(), (190, 225, 255), (220, 240, 255), "TOGGLE_LANG", font_size=18)
    btn_ingame_speed = Button(LOGICAL_WIDTH - 215, 8, 88, 32, "1x Normal", (255, 230, 140), (255, 245, 175), "SPEED", font_size=18)
    btn_ingame_mute = Button(LOGICAL_WIDTH - 325, 8, 102, 32, t("sound_off") if sound_manager.is_muted else t("sound_on"), (255, 180, 180) if sound_manager.is_muted else (210, 240, 210), (255, 205, 205) if sound_manager.is_muted else (230, 250, 230), "MUTE", font_size=18)
    btn_ingame_back = Button(MARGIN, 8, 120, 32, f"ESC: {t('menu')}", (235, 240, 245), (255, 225, 175), "BACK_MENU", font_size=18)
    if is_android():
        btn_ingame_lang.rect.x = LOGICAL_WIDTH - 63
        btn_ingame_speed.rect.x = btn_ingame_lang.rect.left - 7 - 88
        btn_ingame_mute.rect.x = btn_ingame_speed.rect.left - 7 - 102

    def refresh_ingame_headers():
        btn_ingame_fs.text = t("btn_fs_windowed") if IS_FULLSCREEN else t("btn_fs_fullscreen")
        btn_ingame_lang.text = get_lang()
        btn_ingame_speed.text = f"1x {t('speed_normal')}" if (executor and executor.speed_mode == "NORMAL") else f"2x {t('speed_fast')}"
        btn_ingame_mute.text = t("sound_off") if sound_manager.is_muted else t("sound_on")
        btn_ingame_mute.color = (255, 180, 180) if sound_manager.is_muted else (210, 240, 210)
        btn_ingame_mute.hover_color = (255, 205, 205) if sound_manager.is_muted else (230, 250, 230)
        esc_target = t("level_editor") if (playing_custom and custom_from_editor) else t("menu")
        btn_ingame_back.text = f"ESC: {esc_target}"
        c_info = CHARACTERS[selected_character]
        hx = MARGIN + (22 + 8 if assets.get(f"emoji_{selected_character}") else 0) + header_sub_font.size(c_info["name"])[0] + 14
        btn_ingame_back.rect.x = hx
        if level:
            lvl_title = level.get_title(current_level_idx, selected_character, get_lang(), include_prefix=True) if hasattr(level, 'get_title') else getattr(level, 'name', '')
            pygame.display.set_caption(f"SavannaCode - {c_info['name']} - {lvl_title}")

    def load_level(idx_or_level):
        nonlocal current_level_idx, playing_custom, custom_level_obj, level, current_custom_idx, custom_from_editor, custom_total_count, executor
        if isinstance(idx_or_level, Level):
            level = idx_or_level
            custom_level_obj = level
            playing_custom = True
            current_custom_idx = getattr(level, "custom_idx", 0)
            custom_from_editor = getattr(level, "from_editor", True)
            custom_total_count = len(load_custom_levels()) if not custom_from_editor else 0
            idx = 0
        else:
            idx = idx_or_level
            active_levels = get_levels_for_char(selected_character)
            level = active_levels[idx]
            playing_custom = False
            custom_level_obj = None
            custom_total_count = 0

        screen_w = LOGICAL_WIDTH
        screen_h = LOGICAL_HEIGHT
        scr = screen  # Reuse existing screen
        char_info = CHARACTERS[selected_character]
        lvl_title = level.get_title(idx, selected_character, get_lang(), include_prefix=True) if hasattr(level, 'get_title') else getattr(level, 'name', '')
        pygame.display.set_caption(f"SavannaCode - {char_info['name']} - {lvl_title}")
        prev_speed = executor.speed_mode if executor else "NORMAL"
        game_state = GameState(level)
        ui = UI(screen_w, screen_h)
        executor = Executor(game_state, ui)
        executor.set_speed(prev_speed)

        # Dynamic layout: ensure bottom row and all borders are 100% visible above UI
        header_height = 76
        ui_top = LOGICAL_HEIGHT - UI_HEIGHT  # 618
        pad_top = 10
        pad_bottom = 12
        pad_x = 24

        board_top = header_height + pad_top  # 86
        board_bottom = ui_top - pad_bottom   # 606
        avail_h = board_bottom - board_top   # 520
        avail_w = LOGICAL_WIDTH - 2 * pad_x  # 976

        max_w_tile = avail_w // level.width
        max_h_tile = avail_h // level.height
        tile_size = max(1, min(80, max_w_tile, max_h_tile))

        grid_w = level.width * tile_size
        grid_h = level.height * tile_size

        offset_x = (LOGICAL_WIDTH - grid_w) // 2
        offset_y = board_top + (avail_h - grid_h) // 2

        is_aquatic = (selected_character == "otter")
        if playing_custom:
            obstacle_types = {}
            if getattr(level, 'obstacle_types', None):
                for k, v in level.obstacle_types.items():
                    if isinstance(k, str) and "," in k:
                        parts = k.split(",")
                        pos_k = (int(parts[0]), int(parts[1]))
                    elif isinstance(k, tuple):
                        pos_k = k
                    else:
                        continue
                    if is_aquatic and v == "water":
                        obstacle_types[pos_k] = "land"
                    elif not is_aquatic and v == "land":
                        obstacle_types[pos_k] = "water"
                    else:
                        obstacle_types[pos_k] = v
            default_obs = "land" if is_aquatic else "rock"
            for o in level.obstacles:
                if tuple(o) not in obstacle_types:
                    obstacle_types[tuple(o)] = default_obs
            if is_aquatic:
                ground_types = {(x, y): "water" for y in range(level.height) for x in range(level.width) if (x, y) not in obstacle_types}
            else:
                ground_types = {}
        else:
            obstacle_types, ground_types = generate_terrain(level, idx, is_aquatic=is_aquatic)

        level_assets = get_scaled_assets(tile_size)
        particles.clear()
        last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
        return scr, level, game_state, ui, executor, offset_x, offset_y, tile_size, level_assets, obstacle_types, ground_types, last_player_pos

    clock = pygame.time.Clock()
    font = pygame.font.Font(None, 40)
    header_title_font = pygame.font.Font(None, 34)
    header_sub_font = pygame.font.Font(None, 24)
    font_sub_prompt = pygame.font.Font(None, 28)
    success_overlay = pygame.Surface((LOGICAL_WIDTH, LOGICAL_HEIGHT), pygame.SRCALPHA)
    success_overlay.fill((0, 255, 0, 50))
    crash_overlay = pygame.Surface((LOGICAL_WIDTH, LOGICAL_HEIGHT), pygame.SRCALPHA)
    crash_overlay.fill((255, 0, 0, 50))
    completed_levels = load_progress(selected_character)
    last_chapter_by_char = {}
    scaled_hero_emojis = {
        ch: pygame.transform.scale(assets[f"emoji_{ch}"], (22, 22))
        for ch in ("giraffe", "cheetah", "otter")
        if assets.get(f"emoji_{ch}")
    }
    star_surf = pygame.transform.scale(assets["emoji_star"], (32, 32)) if assets.get("emoji_star") else None
    # Level variables
    level = game_state = ui = executor = offset_x = offset_y = tile_size = level_assets = obstacle_types = ground_types = last_player_pos = None
    last_game_state = "IDLE"
    while True:
        screen = pygame.display.get_surface()
        if state == "CHAR_SELECT":
            selected_character = character_select_menu(screen, assets)
            completed_levels = load_progress(selected_character)
            state = "MENU"
            continue
        elif state == "MENU":
            menu_action = main_menu(
                screen, selected_character, assets, completed_levels,
                initial_chapter=last_chapter_by_char.get(selected_character)
            )
            if menu_action == "SWITCH_HERO":
                state = "CHAR_SELECT"
                continue
            elif menu_action == "LEVEL_EDITOR":
                current_custom_idx = 0
                state = "EDITOR"
                continue
            elif isinstance(menu_action, tuple) and menu_action[0] == "PLAY_CUSTOM":
                state = "PLAYING"
                screen, level, game_state, ui, executor, offset_x, offset_y, tile_size, level_assets, obstacle_types, ground_types, last_player_pos = load_level(menu_action[1])
                refresh_ingame_headers()
                last_game_state = "IDLE"
                continue
            else:
                current_level_idx = menu_action
                last_chapter_by_char[selected_character] = current_level_idx // 20
                state = "PLAYING"
                screen, level, game_state, ui, executor, offset_x, offset_y, tile_size, level_assets, obstacle_types, ground_types, last_player_pos = load_level(current_level_idx)
                refresh_ingame_headers()
                last_game_state = "IDLE"
                continue
        elif state == "EDITOR":
            editor_action, custom_lvl = level_editor_screen(
                screen, assets, selected_character,
                get_screen_fn=get_screen,
                is_fullscreen_getter=lambda: IS_FULLSCREEN,
                is_fullscreen_setter=set_fullscreen,
                initial_level_idx=current_custom_idx
            )
            if editor_action == "PLAY_CUSTOM" and custom_lvl:
                state = "PLAYING"
                screen, level, game_state, ui, executor, offset_x, offset_y, tile_size, level_assets, obstacle_types, ground_types, last_player_pos = load_level(custom_lvl)
                refresh_ingame_headers()
                last_game_state = "IDLE"
                continue
            else:
                state = "MENU"
                continue
        elif state == "PLAYING":
            mouse_pos = pygame.mouse.get_pos()
            char_info = CHARACTERS[selected_character]
            transitioned = False
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                    IS_FULLSCREEN = not IS_FULLSCREEN
                    screen = get_screen()
                    refresh_ingame_headers()

                # In-game top header buttons
                if not is_android() and btn_ingame_fs.handle_event(event):
                    IS_FULLSCREEN = not IS_FULLSCREEN
                    screen = get_screen()
                    refresh_ingame_headers()
                    continue
                if btn_ingame_lang.handle_event(event):
                    toggle_lang()
                    ui.refresh_labels()
                    refresh_ingame_headers()
                    sound_manager.play_click()
                    continue
                if btn_ingame_speed.handle_event(event):
                    executor.toggle_speed()
                    refresh_ingame_headers()
                    sound_manager.play_click()
                    continue
                if btn_ingame_mute.handle_event(event):
                    sound_manager.toggle_mute()
                    refresh_ingame_headers()
                    continue
                if btn_ingame_back.handle_event(event):
                    particles.clear()
                    state = "EDITOR" if (playing_custom and custom_from_editor) else "MENU"
                    last_game_state = "IDLE"
                    transitioned = True
                    break

                # Mouse click on victory / crash overlay acts like SPACE (restricted to board area below header)
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and event.pos[1] > 76:
                    if game_state.state == "SUCCESS":
                        particles.clear()
                        if playing_custom:
                            if custom_from_editor:
                                state = "EDITOR"
                            else:
                                saved_custom = load_custom_levels()
                                if current_custom_idx + 1 < len(saved_custom):
                                    next_c_idx = current_custom_idx + 1
                                    next_c_lvl = custom_dict_to_level(saved_custom[next_c_idx])
                                    next_c_lvl.custom_idx = next_c_idx
                                    next_c_lvl.from_editor = False
                                    screen, level, game_state, ui, executor, offset_x, offset_y, tile_size, level_assets, obstacle_types, ground_types, last_player_pos = load_level(next_c_lvl)
                                    refresh_ingame_headers()
                                else:
                                    state = "MENU"
                        elif current_level_idx < len(get_levels_for_char(selected_character)) - 1:
                            current_level_idx += 1
                            last_chapter_by_char[selected_character] = current_level_idx // 20
                            screen, level, game_state, ui, executor, offset_x, offset_y, tile_size, level_assets, obstacle_types, ground_types, last_player_pos = load_level(current_level_idx)
                            refresh_ingame_headers()
                        else:
                            state = "MENU"
                        last_game_state = "IDLE"
                        transitioned = True
                        break
                    elif game_state.state == "CRASH":
                        particles.clear()
                        executor.reset_state()
                        last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
                        last_game_state = "IDLE"
                        continue

                # UI bottom bar button actions (disabled while victory/crash modal is active)
                if game_state.state not in ("SUCCESS", "CRASH"):
                    def _needs_edit_reset():
                        g = game_state.giraffe
                        return (
                            game_state.state != "IDLE"
                            or g.grid_x != level.start_x
                            or g.grid_y != level.start_y
                            or g.direction != level.start_dir
                        )

                    action = ui.handle_event(event)
                    if action in ["FORWARD", "LEFT", "RIGHT", "REPEAT"]:
                        if _needs_edit_reset():
                            executor.reset_state()
                            last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
                            particles.clear()
                            last_game_state = "IDLE"
                        ui.add_command(action)
                    elif action == "UNDO":
                        if _needs_edit_reset():
                            executor.reset_state()
                            last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
                            particles.clear()
                            last_game_state = "IDLE"
                        ui.undo_command()
                    elif action == "STEP":
                        executor.step_once()
                        last_game_state = "IDLE"
                    elif action == "RUN":
                        executor.start()
                        last_game_state = "RUNNING"
                    elif action == "STOP":
                        executor.stop()
                        particles.clear()
                        last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
                        last_game_state = "IDLE"
                    elif action == "CLEAR":
                        ui.clear_commands()
                        executor.reset_state()
                        last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
                        particles.clear()
                        last_game_state = "IDLE"

                # Keyboard shortcuts for coding & controls
                if event.type == pygame.KEYDOWN:
                    if game_state.state not in ("SUCCESS", "CRASH"):
                        if not executor.is_running:
                            g = game_state.giraffe
                            needs_kb_reset = (
                                game_state.state != "IDLE"
                                or g.grid_x != level.start_x
                                or g.grid_y != level.start_y
                                or g.direction != level.start_dir
                            )
                            if event.key in (pygame.K_w, pygame.K_UP):
                                if needs_kb_reset:
                                    executor.reset_state()
                                    last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
                                    particles.clear()
                                    last_game_state = "IDLE"
                                ui.add_command("FORWARD")
                            elif event.key in (pygame.K_a, pygame.K_LEFT):
                                if needs_kb_reset:
                                    executor.reset_state()
                                    last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
                                    particles.clear()
                                    last_game_state = "IDLE"
                                ui.add_command("LEFT")
                            elif event.key in (pygame.K_d, pygame.K_RIGHT):
                                if needs_kb_reset:
                                    executor.reset_state()
                                    last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
                                    particles.clear()
                                    last_game_state = "IDLE"
                                ui.add_command("RIGHT")
                            elif event.key == pygame.K_r:
                                if needs_kb_reset:
                                    executor.reset_state()
                                    last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
                                    particles.clear()
                                    last_game_state = "IDLE"
                                ui.add_command("REPEAT")
                            elif event.key == pygame.K_BACKSPACE:
                                if needs_kb_reset:
                                    executor.reset_state()
                                    last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
                                    particles.clear()
                                    last_game_state = "IDLE"
                                ui.undo_command()
                            elif event.key == pygame.K_c:
                                ui.clear_commands()
                                executor.reset_state()
                                last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
                                particles.clear()
                                last_game_state = "IDLE"
                            elif event.key == pygame.K_s:
                                executor.step_once()
                                last_game_state = "IDLE"
                            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                                executor.start()
                                last_game_state = "RUNNING"
                        else:
                            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                                executor.stop()
                                particles.clear()
                                last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
                                last_game_state = "IDLE"
                            elif event.key == pygame.K_s:
                                executor.step_once()
                                last_game_state = "IDLE"

                    if event.key == pygame.K_t:
                        executor.toggle_speed()
                        refresh_ingame_headers()
                        sound_manager.play_click()
                    elif event.key == pygame.K_m:
                        sound_manager.toggle_mute()
                        refresh_ingame_headers()
                    elif event.key == pygame.K_l:
                        toggle_lang()
                        ui.refresh_labels()
                        refresh_ingame_headers()
                        sound_manager.play_click()

                    if event.key == pygame.K_SPACE and game_state.state == "SUCCESS":
                        particles.clear()
                        if playing_custom:
                            if custom_from_editor:
                                state = "EDITOR"
                            else:
                                saved_custom = load_custom_levels()
                                if current_custom_idx + 1 < len(saved_custom):
                                    next_c_idx = current_custom_idx + 1
                                    next_c_lvl = custom_dict_to_level(saved_custom[next_c_idx])
                                    next_c_lvl.custom_idx = next_c_idx
                                    next_c_lvl.from_editor = False
                                    screen, level, game_state, ui, executor, offset_x, offset_y, tile_size, level_assets, obstacle_types, ground_types, last_player_pos = load_level(next_c_lvl)
                                    refresh_ingame_headers()
                                else:
                                    state = "MENU"
                        elif current_level_idx < len(get_levels_for_char(selected_character)) - 1:
                            current_level_idx += 1
                            last_chapter_by_char[selected_character] = current_level_idx // 20
                            screen, level, game_state, ui, executor, offset_x, offset_y, tile_size, level_assets, obstacle_types, ground_types, last_player_pos = load_level(current_level_idx)
                            refresh_ingame_headers()
                        else:
                            state = "MENU"
                        last_game_state = "IDLE"
                        transitioned = True
                        break
                    elif event.key == pygame.K_SPACE and game_state.state == "CRASH":
                        particles.clear()
                        executor.reset_state()
                        last_player_pos = (game_state.giraffe.grid_x, game_state.giraffe.grid_y)
                        last_game_state = "IDLE"
                    elif event.key in (pygame.K_ESCAPE, getattr(pygame, "K_AC_BACK", -999)):
                        particles.clear()
                        state = "EDITOR" if (playing_custom and custom_from_editor) else "MENU"
                        last_game_state = "IDLE"
                        transitioned = True
                        break
            if transitioned:
                continue

            # Update executor
            executor.update()
            is_aquatic = (selected_character == "otter")

            # Dust or water ripple particles when player moves to a new tile
            gx, gy = game_state.giraffe.grid_x, game_state.giraffe.grid_y
            if last_player_pos is not None and (gx, gy) != last_player_pos:
                px = offset_x + gx * tile_size + tile_size // 2
                py = offset_y + gy * tile_size + tile_size // 2
                if is_aquatic:
                    particles.add_water_ripple(px, py, game_state.giraffe.direction)
                else:
                    particles.add_dust_puff(px, py, game_state.giraffe.direction)
                last_player_pos = (gx, gy)

            # State change triggers: sound & celebration / crash particles
            if game_state.state != last_game_state:
                if game_state.state == "SUCCESS":
                    sound_manager.play_win()
                    t_px = offset_x + level.goal_x * tile_size + tile_size // 2
                    t_py = offset_y + level.goal_y * tile_size + tile_size // 2
                    if selected_character == "giraffe":
                        particles.add_leaf_burst(t_px, t_py, 28)
                    elif selected_character == "otter":
                        particles.add_otter_catch(t_px, t_py, 28)
                    else:
                        particles.add_cheetah_catch(t_px, t_py, 28)
                    particles.add_win_confetti(LOGICAL_WIDTH, LOGICAL_HEIGHT, 50)
                elif game_state.state == "CRASH":
                    sound_manager.play_crash()
                    cx, cy = getattr(game_state, "crash_pos", (gx, gy))
                    cx = max(0, min(level.width - 1, cx))
                    cy = max(0, min(level.height - 1, cy))
                    c_px = offset_x + cx * tile_size + tile_size // 2
                    c_py = offset_y + cy * tile_size + tile_size // 2
                    obs_t = obstacle_types.get((cx, cy), "rock")
                    if obs_t == "water":
                        particles.add_water_splash(c_px, c_py, 24)
                    else:
                        particles.add_rock_bump(c_px, c_py, 20)
                last_game_state = game_state.state

            # Save progress when player successfully reaches the goal in campaign
            if game_state.state == "SUCCESS" and not playing_custom and current_level_idx not in completed_levels:
                completed_levels.add(current_level_idx)
                save_progress(completed_levels, selected_character)

            # Draw background
            screen.fill((135, 206, 235))
            # Header Row 1: Hero icon, Character name, and Back button (top left)
            hx = MARGIN
            h_icon = scaled_hero_emojis.get(selected_character)
            if h_icon:
                screen.blit(h_icon, (hx, 13))
                hx += h_icon.get_width() + 8
            c_info = CHARACTERS[selected_character]
            char_surf = header_sub_font.render(c_info['name'], True, (40, 50, 60))
            screen.blit(char_surf, (hx, 16))
            hx += char_surf.get_width() + 14

            # Interactive Back / ESC button for mouse and touch users
            btn_ingame_back.rect.x = hx
            btn_ingame_back.draw(screen, mouse_pos)

            # Header Row 1: In-game control action buttons (top right)
            btn_ingame_mute.draw(screen, mouse_pos)
            btn_ingame_speed.draw(screen, mouse_pos)
            btn_ingame_lang.draw(screen, mouse_pos)
            if not is_android():
                btn_ingame_fs.draw(screen, mouse_pos)

            # Header Row 2: Level Title prominently displayed on its own row below
            lvl_name = level.get_title(current_level_idx, selected_character, get_lang(), include_prefix=True) if hasattr(level, "get_title") else getattr(level, "name", "")
            avail_title_w = LOGICAL_WIDTH - 2 * MARGIN
            if header_title_font.size(lvl_name)[0] > avail_title_w:
                sz = 34
                fit_f = header_title_font
                while fit_f.size(lvl_name)[0] > avail_title_w and sz > 16:
                    sz -= 1
                    fit_f = get_cached_font(sz)
                title_surf = fit_f.render(lvl_name, True, (15, 25, 35))
            else:
                title_surf = header_title_font.render(lvl_name, True, (15, 25, 35))
            screen.blit(title_surf, (MARGIN, 45))

            # Grid with target sprite
            draw_grid(screen, level, offset_x, offset_y, tile_size, level_assets, obstacle_types, ground_types, target_sprite=char_info["target_sprite"], is_aquatic=is_aquatic)
            # Player sprite
            walk_key = char_info["character_sprite"] + "_walk"
            player_sprites = level_assets.get(walk_key) or level_assets.get(char_info["character_sprite"])
            if player_sprites:
                game_state.giraffe.draw(screen, offset_x + gx * tile_size, offset_y + gy * tile_size, tile_size, player_sprites)

            # Particles (bursts, dust, splashes, confetti)
            particles.update()
            particles.draw(screen)

            # Command buttons & code queue with active execution highlight
            active_cmd = executor.command_index if (executor.is_running or executor.command_index >= 0) else None
            tut_idx = None if playing_custom else current_level_idx
            ui.draw(screen, active_cmd_idx=active_cmd, tutorial_level=tut_idx)

            # Success Overlay (2 centered rows so Spanish never overflows screen)
            if game_state.state == "SUCCESS":
                screen.blit(success_overlay, (0, 0))
                if playing_custom:
                    if custom_from_editor:
                        prompt = t("press_space_editor")
                    elif current_custom_idx + 1 < custom_total_count:
                        prompt = t("press_space_next")
                    else:
                        prompt = t("press_space_menu")
                else:
                    prompt = t("press_space_next") if current_level_idx < len(get_levels_for_char(selected_character)) - 1 else t("press_space_menu")
                
                win_text = char_info['win_text']
                surf1 = font.render(win_text, True, (255, 255, 255))
                surf2 = font_sub_prompt.render(prompt.strip(), True, (240, 255, 240))
                star_w = star_surf.get_width() + 8 if star_surf else 0

                row1_w = surf1.get_width() + star_w
                row2_w = surf2.get_width()
                card_w = max(row1_w, row2_w) + 48
                card_h = surf1.get_height() + surf2.get_height() + 26
                card_rect = pygame.Rect(screen.get_width() // 2 - card_w // 2, (screen.get_height() - UI_HEIGHT) // 2 - card_h // 2, card_w, card_h)

                pygame.draw.rect(screen, (0, 140, 0), card_rect, border_radius=12)
                pygame.draw.rect(screen, (255, 255, 255), card_rect, 2, border_radius=12)

                # Draw row 1 centered
                r1_x = card_rect.centerx - row1_w // 2
                screen.blit(surf1, (r1_x, card_rect.y + 12))
                if star_surf:
                    screen.blit(star_surf, (r1_x + surf1.get_width() + 8, card_rect.y + 12 + (surf1.get_height() - star_surf.get_height()) // 2))

                # Draw row 2 centered
                r2_x = card_rect.centerx - row2_w // 2
                screen.blit(surf2, (r2_x, card_rect.y + 16 + surf1.get_height()))

            # Crash Overlay
            elif game_state.state == "CRASH":
                screen.blit(crash_overlay, (0, 0))
                crash_key = "crash_text_otter" if is_aquatic else "crash_text"
                crash_msg = t(crash_key).format(name=char_info['name'])
                surf1 = font.render(crash_msg, True, (255, 255, 255))
                surf2 = font_sub_prompt.render(t("press_space_retry"), True, (255, 230, 230))
                card_w = max(surf1.get_width(), surf2.get_width()) + 48
                card_h = surf1.get_height() + surf2.get_height() + 26
                card_rect = pygame.Rect(screen.get_width() // 2 - card_w // 2, (screen.get_height() - UI_HEIGHT) // 2 - card_h // 2, card_w, card_h)

                pygame.draw.rect(screen, (170, 20, 20), card_rect, border_radius=12)
                pygame.draw.rect(screen, (255, 255, 255), card_rect, 2, border_radius=12)

                r1_x = card_rect.centerx - surf1.get_width() // 2
                screen.blit(surf1, (r1_x, card_rect.y + 12))
                r2_x = card_rect.centerx - surf2.get_width() // 2
                screen.blit(surf2, (r2_x, card_rect.y + 16 + surf1.get_height()))
            pygame.display.flip()
            clock.tick(60)
def main_wrapper():
    try:
        main()
    except Exception as e:
        import traceback
        try:
            crash_path = os.path.join(get_base_data_dir(), "crash.log")
            with open(crash_path, "w") as f:
                traceback.print_exc(file=f)
        except Exception:
            traceback.print_exc()
        raise
if __name__ == "__main__":
    main_wrapper()
