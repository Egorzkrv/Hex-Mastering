"""
Спрайты врагов из листа 12x8 кадров (3 кадра ходьбы x 4 направления).

КАК ПОДКЛЮЧИТЬ
1) Переименуй картинку в enemies.png и положи рядом с игрой.
2) В игре:
       from enemy_sprites import EnemySheet
       self.sheet = EnemySheet(str(BASE_DIR / "enemies.png"))  # один раз, ПОСЛЕ set_mode
       anim = self.sheet.make("wolf")        # для каждого врага свой объект
       anim.update(velocity, dt)             # каждый кадр; velocity: pygame.Vector2
       anim.draw(screen, (x, y))             # (x, y) - точка под ногами
3) Проверить, что строки и направления выбраны верно (окно-предпросмотр):
       python enemy_sprites.py               # стрелки влево/вправо - смена существа
Если поменяешь картинку, правь только блок НАСТРОЙКИ ниже.
"""
import random
import sys
from pathlib import Path

import pygame

# ---------------------------------------------------------------
# НАСТРОЙКИ
# ---------------------------------------------------------------
SHEET_COLS = 12              # кадров по горизонтали на всём листе
SHEET_ROWS = 8               # кадров по вертикали
SCALE = 0.5                  # во сколько раз уменьшать кадры (1024 px лист -> ~0.5)

BG_COLOR = (65, 68, 75)      # цвет фона листа (станет прозрачным)
BG_TOL = 18                  # допуск для фона, связанного с краем листа
POCKET_TOL = 3               # допуск для замкнутых "карманов" фона (строгий!)
MIN_POCKET = 200             # карман меньше N пикселей не трогаем; 0 = выключить
# Почему так: у тёмных существ мех и броня близки по цвету к фону. Мягкий
# допуск для карманов вырезал бы дыры внутри спрайтов.

WALK_ORDER = [0, 1, 2, 1]    # порядок кадров цикла ходьбы
ANIM_FPS = 8                 # смен кадров в секунду

DIRS = ("down", "left", "right", "up")
# Смещение строки для каждого направления относительно row существа.
STD_ROWS = {"down": 0, "left": 1, "right": 2, "up": 3}
SAME_ROW = {"down": 0, "left": 0, "right": 0, "up": 0}   # для существ без поворотов

# col/row - левый верхний кадр существа на листе (счёт с 0).
# anchor: "feet" - точка под ногами; "center" - центр (для снарядов).
# Если в предпросмотре left и right перепутаны, поменяй их местами в rows.
CREATURES = {
    "wolf":     dict(col=6, row=0, rows=STD_ROWS),
    "minotaur": dict(col=9, row=0, rows=STD_ROWS),
    "bat":      dict(col=9, row=4, rows=STD_ROWS),
    "slime":    dict(col=0, row=1, rows=SAME_ROW),
    "flame":    dict(col=0, row=2, rows=SAME_ROW, anchor="center"),
    "bee":      dict(col=3, row=0, rows=STD_ROWS),    # не проверено, смотри в предпросмотре
}


# ---------------------------------------------------------------
# ВЫРЕЗАНИЕ ФОНА
# ---------------------------------------------------------------
def _remove_background(surf):
    surf = surf.convert_alpha()
    w, h = surf.get_size()
    bg = pygame.mask.Mask((w, h))

    # 1) фон, связанный с краем листа
    near = pygame.mask.from_threshold(surf, BG_COLOR + (255,), (BG_TOL,) * 3 + (255,))
    for comp in near.connected_components():
        r = comp.get_bounding_rects()[0]
        if r.left <= 0 or r.top <= 0 or r.right >= w or r.bottom >= h:
            bg.draw(comp, (0, 0))

    # 2) замкнутые "карманы" фона (между крылом и телом и т.п.), только
    #    почти точного цвета фона и достаточно крупные
    if MIN_POCKET:
        exact = pygame.mask.from_threshold(surf, BG_COLOR + (255,),
                                           (POCKET_TOL,) * 3 + (255,))
        for comp in exact.connected_components(MIN_POCKET):
            bg.draw(comp, (0, 0))

    keep = bg.copy()
    keep.invert()
    keep_surf = keep.to_surface(setcolor=(255, 255, 255, 255),
                                unsetcolor=(0, 0, 0, 0))
    out = surf.copy()
    out.blit(keep_surf, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return out


# ---------------------------------------------------------------
# ЛИСТ И АНИМАЦИЯ
# ---------------------------------------------------------------
class _FrameSet:
    def __init__(self, frames, pivot):
        self.frames = frames   # {направление: [3 Surface]}
        self.pivot = pivot     # какая точка кадра встаёт в позицию (x, y)


class EnemySheet:
    """Загружает лист один раз. Создавать после pygame.display.set_mode()."""

    def __init__(self, path):
        img = _remove_background(pygame.image.load(str(path)))
        self.fw = img.get_width() / SHEET_COLS    # ширина может быть дробной
        self.fh = img.get_height() / SHEET_ROWS
        self.sets = {name: self._build(img, spec) for name, spec in CREATURES.items()}

    def _cell(self, img, col, row):
        x0, x1 = round(col * self.fw), round((col + 1) * self.fw)
        y0, y1 = round(row * self.fh), round((row + 1) * self.fh)
        return img.subsurface((x0, y0, x1 - x0, y1 - y0))

    def _build(self, img, spec):
        scale = spec.get("scale", SCALE)
        raw = {d: [self._cell(img, spec["col"] + c, spec["row"] + dr) for c in range(3)]
               for d, dr in spec["rows"].items()}

        # границы контента по всем кадрам существа: нужны для точки опоры
        top = bottom = None
        for frames in raw.values():
            for f in frames:
                rects = pygame.mask.from_surface(f).get_bounding_rects()
                if rects:
                    r = rects[0].unionall(rects[1:])
                    top = r.top if top is None else min(top, r.top)
                    bottom = r.bottom if bottom is None else max(bottom, r.bottom)
        if top is None:
            raise ValueError("В кадрах существа нет контента: проверь col/row и BG_COLOR")

        size = (max(1, round(self.fw * scale)), max(1, round(self.fh * scale)))
        frames = {d: [pygame.transform.smoothscale(f, size) for f in fl]
                  for d, fl in raw.items()}
        if spec.get("anchor", "feet") == "center":
            py = (top + bottom) / 2 * scale
        else:
            py = bottom * scale
        return _FrameSet(frames, (size[0] / 2, py))

    def make(self, kind):
        if kind not in self.sets:
            raise KeyError(f"Нет существа '{kind}' в CREATURES: {list(self.sets)}")
        return EnemyAnim(self.sets[kind])


class EnemyAnim:
    """Лёгкий объект на каждого врага: направление и фаза шага."""

    def __init__(self, frame_set):
        self.set = frame_set
        self.facing = "down"
        self.moving = True
        self.t = random.random()   # чтобы враги не шагали синхронно

    def update(self, vel, dt):
        self.t += dt
        self.moving = vel.length() > 1
        if self.moving:
            ax, ay = abs(vel.x), abs(vel.y)
            # небольшой гистерезис, чтобы враг не дёргался на диагоналях
            if ax > ay * 1.2:
                self.facing = "right" if vel.x > 0 else "left"
            elif ay > ax * 1.2:
                self.facing = "down" if vel.y > 0 else "up"

    def frame(self):
        frames = self.set.frames[self.facing]
        if not self.moving:
            return frames[1]
        return frames[WALK_ORDER[int(self.t * ANIM_FPS) % len(WALK_ORDER)]]

    def draw(self, screen, pos):
        px, py = self.set.pivot
        screen.blit(self.frame(), (pos[0] - px, pos[1] - py))


# ---------------------------------------------------------------
# ПРЕДПРОСМОТР: python enemy_sprites.py [путь_к_листу]
# ---------------------------------------------------------------
def preview(path):
    pygame.init()
    screen = pygame.display.set_mode((900, 420))
    pygame.display.set_caption("Предпросмотр: ← → смена существа, Esc выход")
    font = pygame.font.SysFont("arial,dejavusans", 20)
    sheet = EnemySheet(path)
    kinds = list(CREATURES)
    anims = {k: {d: EnemyAnim(sheet.sets[k]) for d in DIRS} for k in kinds}
    clock = pygame.time.Clock()
    i = 0
    running = True
    while running:
        dt = clock.tick(60) / 1000
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    running = False
                elif ev.key == pygame.K_RIGHT:
                    i = (i + 1) % len(kinds)
                elif ev.key == pygame.K_LEFT:
                    i = (i - 1) % len(kinds)
        kind = kinds[i]
        spec = CREATURES[kind]
        screen.fill((110, 115, 124))   # светлый фон, чтобы видеть тёмные силуэты
        screen.blit(font.render(f"{kind}  ({i + 1}/{len(kinds)})", True, (255, 255, 255)),
                    (20, 15))
        for n, d in enumerate(DIRS):
            a = anims[kind][d]
            a.facing, a.moving = d, True
            a.t += dt
            x = 120 + n * 220
            a.draw(screen, (x, 320))
            pygame.draw.line(screen, (255, 255, 255), (x - 35, 320), (x + 35, 320), 1)
            label = font.render(f"{d} (строка {spec['row'] + spec['rows'][d] + 1})",
                                True, (255, 255, 255))
            screen.blit(label, (x - label.get_width() // 2, 345))
        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    default = Path(__file__).resolve().parent / "enemies.png"
    preview(sys.argv[1] if len(sys.argv) > 1 else default)
