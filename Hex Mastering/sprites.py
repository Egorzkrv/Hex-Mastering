import math
import pygame

# Положение направлений в сетке 3x3: (строка, столбец)
GRID = {
    "nw": (0, 0), "n": (0, 1), "ne": (0, 2),
    "w": (1, 0), "idle": (1, 1), "e": (1, 2),
    "sw": (2, 0), "s": (2, 1), "se": (2, 2),
}

# Индекс 0..7 по углу движения (ось Y в Pygame направлена вниз)
ANGLE_TO_DIR = ["e", "se", "s", "sw", "w", "nw", "n", "ne"]


def remove_white_background(surf, tol=25):
    """Делает прозрачным белый фон, связанный с краем картинки."""
    surf = surf.convert_alpha()
    w, h = surf.get_size()
    mask = pygame.mask.from_threshold(surf, (255, 255, 255, 255),
                                      (tol, tol, tol, 255))
    bg = pygame.mask.Mask((w, h))
    # крупные "карманы" фона внутри силуэта (между посохом и телом)
    # тоже считаем фоном; мелкие светлые пятна (блики) оставляем
    min_pocket = max(50, int(w * h * 2e-5))
    for comp in mask.connected_components():
        r = comp.get_bounding_rects()[0]
        touches_edge = r.left <= 0 or r.top <= 0 or r.right >= w or r.bottom >= h
        if touches_edge or comp.count() >= min_pocket:
            bg.draw(comp, (0, 0))
    keep = bg.copy()
    keep.invert()
    keep_surf = keep.to_surface(setcolor=(255, 255, 255, 255),
                                unsetcolor=(0, 0, 0, 0))
    out = surf.copy()
    out.blit(keep_surf, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return out


def load_grid(path, size, remove_bg=True):
    """Загружает картинку 3x3 и возвращает словарь {направление: Surface}."""
    img = pygame.image.load(path)
    img = remove_white_background(img) if remove_bg else img.convert_alpha()
    cw, ch = img.get_width() // 3, img.get_height() // 3
    frames = {}
    for name, (row, col) in GRID.items():
        cell = img.subsurface((col * cw, row * ch, cw, ch))
        # Исходник большой (ячейка ~680 px), а на экране спрайт маленький,
        # поэтому smoothscale: обычный scale даёт рваные "шумные" пиксели.
        # Если будешь увеличивать маленький спрайт (<= ~100 px), используй scale.
        frames[name] = pygame.transform.smoothscale(cell, (size, size))
    return frames


class PlayerSprite:
    def __init__(self, path, size=72, remove_bg=True):
        self.frames = load_grid(path, size, remove_bg)
        self.facing = "s"
        self.moving = False
        self.t = 0.0

    def update(self, move, dt):
        """move: pygame.Vector2 направления движения."""
        self.moving = move.length() > 0
        if self.moving:
            angle = math.atan2(move.y, move.x)
            idx = round(angle / (math.pi / 4)) % 8
            self.facing = ANGLE_TO_DIR[idx]
            self.t += dt

    def draw(self, screen, pos):
        """pos - точка под ногами персонажа."""
        img = self.frames[self.facing]
        bob = 0
        if self.moving:
            bob = -abs(math.sin(self.t * 10)) * 4  # "шаги" как подпрыгивание
        rect = img.get_rect(midbottom=(pos[0], pos[1] + bob))
        # тень под ногами
        pygame.draw.ellipse(screen, (15, 20, 15),
                            (pos[0] - 16, pos[1] - 5, 32, 10))
        screen.blit(img, rect)


# ---------------------------------------------------------------
# КАК ПОДКЛЮЧИТЬ В rune_survival.py
# ---------------------------------------------------------------
# 1) from sprites import PlayerSprite
# 2) в Game.__init__ (после создания окна):
#        self.sprite = PlayerSprite("mage.png", size=72)
# 3) в Game.update, сразу после вычисления move:
#        self.sprite.update(move, dt)
# 4) в Game.draw вместо двух строк с pygame.draw.circle для игрока:
#        self.sprite.draw(s, (self.player.x, self.player.y + 20))
