import math
from pathlib import Path
import random
import pygame
from sprites import PlayerSprite
from enemy_sprites import EnemySheet

BASE_DIR = Path(__file__).resolve().parent
W, H = 960, 640
FPS = 60
PAGES_TOTAL = 3
FOOT = 15                      # на сколько "ноги" ниже центра персонажа
GROUND_COLOR = (52, 62, 54)    # светлее прежнего, чтобы тёмные враги не сливались

# Игровые параметры врагов. Ключ = имя существа из CREATURES в enemy_sprites.py.
# Чтобы добавить врага: допиши строку сюда (и убедись, что он есть в CREATURES).
ENEMY_TYPES = {
    "wolf":  dict(speed=110, hp=2, damage=18, radius=22, weight=3),
    "bat":   dict(speed=150, hp=1, damage=10, radius=18, weight=2),
    "slime": dict(speed=55,  hp=3, damage=15, radius=20, weight=2),
}

# ---------------------------------------------------------------
# РАСПОЗНАВАНИЕ РУН
# ---------------------------------------------------------------

def path_length(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def point_line_dist(p, a, b):
    """Расстояние от точки p до отрезка a-b."""
    if a == b:
        return math.dist(p, a)
    ax, ay = a
    bx, by = b
    px, py = p
    t = ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)
    t = max(0, min(1, t))
    return math.dist(p, (ax + t * (bx - ax), ay + t * (by - ay)))


def rdp(pts, eps):
    """Алгоритм Рамера-Дугласа-Пекера: упрощает линию до ключевых точек."""
    if len(pts) < 3:
        return pts
    far_i, far_d = 0, 0
    for i in range(1, len(pts) - 1):
        d = point_line_dist(pts[i], pts[0], pts[-1])
        if d > far_d:
            far_i, far_d = i, d
    if far_d > eps:
        left = rdp(pts[: far_i + 1], eps)
        right = rdp(pts[far_i:], eps)
        return left[:-1] + right
    return [pts[0], pts[-1]]


def turn_angle(prev, cur, nxt):
    """Угол поворота (в градусах) в вершине cur."""
    a1 = math.atan2(cur[1] - prev[1], cur[0] - prev[0])
    a2 = math.atan2(nxt[1] - cur[1], nxt[0] - cur[0])
    d = abs(math.degrees(a2 - a1)) % 360
    return 360 - d if d > 180 else d


def recognize(stroke):
    """Возвращает 'triangle', 'square', 'circle' или None."""
    if len(stroke) < 15:
        return None
    length = path_length(stroke)
    if length < 100:
        return None

    # фигура должна быть замкнутой: начало и конец рядом
    if math.dist(stroke[0], stroke[-1]) > 0.25 * length:
        return None

    xs = [p[0] for p in stroke]
    ys = [p[1] for p in stroke]
    diag = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
    if diag < 40:
        return None

    # 1) круг: расстояния до центра почти одинаковые
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    radii = [math.dist(p, (cx, cy)) for p in stroke]
    mean_r = sum(radii) / len(radii)
    std_r = math.sqrt(sum((r - mean_r) ** 2 for r in radii) / len(radii))
    if std_r / mean_r < 0.10:  # порог можно подкрутить
        return "circle"

    # 2) многоугольник: считаем углы после упрощения
    pts = rdp(stroke, 0.08 * diag)
    if math.dist(pts[0], pts[-1]) < 0.25 * diag:
        pts = pts[:-1]  # убираем дубль начальной точки
    if len(pts) < 3:
        return None
    corners = 0
    for i in range(len(pts)):
        if turn_angle(pts[i - 1], pts[i], pts[(i + 1) % len(pts)]) > 50:
            corners += 1
    if corners == 3:
        return "triangle"
    if corners == 4:
        return "square"
    return None


# ---------------------------------------------------------------
# ИГРА
# ---------------------------------------------------------------

RUNES = {
    "triangle": ("Огонь", 20),
    "square": ("Щит", 30),
    "circle": ("Лечение", 25),
}


class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((W, H))
        pygame.display.set_caption("Руны и дневник")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("arial,dejavusans", 22)
        self.big = pygame.font.SysFont("arial,dejavusans", 48)
        self.sprite = PlayerSprite(str(BASE_DIR / "mage.png"), size=72)
        # лист врагов грузим один раз (после set_mode)
        self.sheet = EnemySheet(str(BASE_DIR / "enemies.png"))
        self.reset()

    def reset(self):
        self.player = pygame.Vector2(W / 2, H / 2)
        self.hp = 100.0
        self.mana = 100.0
        self.shield_t = 0.0
        self.fireballs = []  # [pos, vel, life, anim]
        self.enemies = []    # [pos, hp, anim, kind]
        self.pages = [pygame.Vector2(random.randint(50, W - 50),
                                     random.randint(50, H - 50))
                      for _ in range(PAGES_TOTAL)]
        self.collected = 0
        self.spawn_t = 2.0
        self.drawing = False
        self.stroke = []
        self.msg = "Рисуй руны левой кнопкой мыши"
        self.msg_t = 4.0
        self.game_over = False

    def say(self, text, t=2.0):
        self.msg, self.msg_t = text, t

    # --- заклинания ---
    def cast(self, rune, target):
        name, cost = RUNES[rune]
        if self.mana < cost:
            self.say("Не хватает маны!")
            return
        self.mana -= cost
        if rune == "triangle":
            origin = self.player + pygame.Vector2(0, -25)   # из района груди/посоха
            direction = pygame.Vector2(target) - origin
            if direction.length() == 0:
                direction = pygame.Vector2(1, 0)
            self.fireballs.append([origin, direction.normalize() * 500, 1.5,
                                   self.sheet.make("flame")])
        elif rune == "square":
            self.shield_t = 4.0
        elif rune == "circle":
            self.hp = min(100, self.hp + 30)
        self.say(f"Руна: {name}")

    # --- обновление ---
    def update(self, dt):
        if self.game_over:
            return

        keys = pygame.key.get_pressed()
        move = pygame.Vector2(keys[pygame.K_d] - keys[pygame.K_a],
                              keys[pygame.K_s] - keys[pygame.K_w])
        if move.length() > 0:
            self.player += move.normalize() * 220 * dt
        self.player.x = max(15, min(W - 15, self.player.x))
        self.player.y = max(60, min(H - 15, self.player.y))
        self.sprite.update(move, dt)

        self.mana = min(100, self.mana + 8 * dt)
        self.shield_t = max(0, self.shield_t - dt)
        self.msg_t = max(0, self.msg_t - dt)

        # спавн врагов
        self.spawn_t -= dt
        if self.spawn_t <= 0:
            self.spawn_t = random.uniform(2.0, 4.0)
            side = random.choice(["l", "r", "t", "b"])
            pos = {"l": (0, random.randint(0, H)), "r": (W, random.randint(0, H)),
                   "t": (random.randint(0, W), 0), "b": (random.randint(0, W), H)}[side]
            kind = random.choices(list(ENEMY_TYPES),
                                  weights=[t["weight"] for t in ENEMY_TYPES.values()])[0]
            self.enemies.append([pygame.Vector2(pos), ENEMY_TYPES[kind]["hp"],
                                 self.sheet.make(kind), kind])

        # враги идут к игроку
        for e in self.enemies:
            st = ENEMY_TYPES[e[3]]
            d = self.player - e[0]
            vel = pygame.Vector2()
            if d.length() > 0:
                vel = d.normalize() * st["speed"]
                e[0] += vel * dt
            e[2].update(vel, dt)
            if d.length() < st["radius"] + 10 and self.shield_t <= 0:
                self.hp -= st["damage"] * dt

        # огненные шары
        for f in self.fireballs:
            f[0] += f[1] * dt
            f[2] -= dt
            f[3].update(f[1], dt)
            for e in self.enemies:
                if f[0].distance_to(e[0]) < ENEMY_TYPES[e[3]]["radius"] + 8:
                    e[1] -= 1
                    f[2] = 0
                    break
        self.fireballs = [f for f in self.fireballs if f[2] > 0]
        self.enemies = [e for e in self.enemies if e[1] > 0]

        # страницы дневника
        for p in self.pages[:]:
            if self.player.distance_to(p) < 25:
                self.pages.remove(p)
                self.collected += 1
                if self.collected == PAGES_TOTAL:
                    self.say("Дневник собран! Открыта руна «Прорицание»", 6)
                else:
                    self.say(f"Найдена страница {self.collected}/{PAGES_TOTAL}", 3)

        if self.hp <= 0:
            self.game_over = True

    # --- отрисовка ---
    def draw(self):
        s = self.screen
        s.fill(GROUND_COLOR)

        for p in self.pages:
            pygame.draw.rect(s, (230, 210, 120), (p.x - 10, p.y - 12, 20, 24))

        # игрок и враги рисуются по порядку Y: кто ниже, тот "ближе" и поверх
        drawables = [(e[0].y, e[2], (e[0].x, e[0].y + FOOT)) for e in self.enemies]
        drawables.append((self.player.y, self.sprite,
                          (self.player.x, self.player.y + FOOT)))
        for _, spr, pos in sorted(drawables, key=lambda d: d[0]):
            spr.draw(s, pos)

        if self.shield_t > 0:
            pygame.draw.circle(s, (120, 220, 255),
                               (self.player.x, self.player.y - 20), 38, 3)

        for f in self.fireballs:
            f[3].draw(s, f[0])

        if len(self.stroke) > 1:
            pygame.draw.lines(s, (200, 120, 255), False, self.stroke, 3)

        # интерфейс
        pygame.draw.rect(s, (90, 30, 30), (10, 10, 200, 14))
        pygame.draw.rect(s, (220, 60, 60), (10, 10, 2 * max(0, self.hp), 14))
        pygame.draw.rect(s, (30, 40, 90), (10, 30, 200, 14))
        pygame.draw.rect(s, (70, 110, 240), (10, 30, 2 * self.mana, 14))
        s.blit(self.font.render(f"Страницы: {self.collected}/{PAGES_TOTAL}",
                                True, (230, 230, 230)), (10, 52))
        if self.msg_t > 0:
            t = self.font.render(self.msg, True, (255, 255, 255))
            s.blit(t, (W // 2 - t.get_width() // 2, H - 40))
        if self.game_over:
            t = self.big.render("Ты погиб. Нажми R", True, (255, 80, 80))
            s.blit(t, (W // 2 - t.get_width() // 2, H // 2 - 30))

        pygame.display.flip()

    # --- главный цикл ---
    def run(self):
        running = True
        while running:
            dt = self.clock.tick(FPS) / 1000
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_r:
                    self.reset()
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    self.drawing = True
                    self.stroke = [ev.pos]
                elif ev.type == pygame.MOUSEMOTION and self.drawing:
                    self.stroke.append(ev.pos)
                elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                    self.drawing = False
                    rune = recognize(self.stroke)
                    if rune and not self.game_over:
                        # огонь летит в центр нарисованной руны
                        cx = sum(p[0] for p in self.stroke) / len(self.stroke)
                        cy = sum(p[1] for p in self.stroke) / len(self.stroke)
                        self.cast(rune, (cx, cy))
                    elif not self.game_over:
                        self.say("Руна не распознана")
                    self.stroke = []
            self.update(dt)
            self.draw()
        pygame.quit()


if __name__ == "__main__":
    Game().run()