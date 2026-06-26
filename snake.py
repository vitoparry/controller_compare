"""
snake.py -- A good-looking Snake game playable with a game controller.
Usage:
    python snake.py

Controls:
    Left stick or D-pad  -- steer
    A button / Space     -- start or restart
    Esc / window close   -- quit

If more than one controller/receiver is plugged in, the game shows a
controller-selection screen.  Press A on the controller you want to use.
"""

import random
import sys
import time
import pygame


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

WINDOW_W, WINDOW_H = 800, 600
CELL = 20
COLS = WINDOW_W // CELL
ROWS = WINDOW_H // CELL
FPS = 60

BG_COLOR = (22, 26, 48)
GRID_COLOR = (30, 36, 68)
SNAKE_HEAD = (0, 230, 180)
SNAKE_TAIL = (0, 120, 160)
FOOD_COLOR = (255, 80, 100)
FOOD_GLOW = (255, 80, 100)
TEXT_COLOR = (220, 230, 255)
DEADZONE = 0.30

# Direction vectors: (dx, dy)
UP = (0, -1)
DOWN = (0, 1)
LEFT = (-1, 0)
RIGHT = (1, 0)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def grid_pos(col, row):
    return (col * CELL + CELL // 2, row * CELL + CELL // 2)


def random_food(snake):
    while True:
        pos = (random.randint(0, COLS - 1), random.randint(0, ROWS - 1))
        if pos not in snake:
            return pos


def lerp_color(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------------------------------------------------------------------------
# Game
# ---------------------------------------------------------------------------

class SnakeGame:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Snake — controller test")
        self.screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
        # Joystick events on Windows need a display surface first.
        pygame.joystick.init()

        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("consolas", 28, bold=True)
        self.small_font = pygame.font.SysFont("consolas", 18)
        self.big_font = pygame.font.SysFont("consolas", 52, bold=True)

        self.joys = {}
        self.joy = None
        self.joy_name = "No controller"

        self.select_controller()
        self.reset_game()
        self.particles = []

    def select_controller(self):
        """Open all joysticks.  If several are present, let the user pick one."""
        count = pygame.joystick.get_count()
        self.joys = {}
        for i in range(count):
            j = pygame.joystick.Joystick(i)
            self.joys[j.get_instance_id()] = j

        if len(self.joys) == 0:
            self.joy = None
            self.joy_name = "Keyboard"
            return

        if len(self.joys) == 1:
            self.joy = next(iter(self.joys.values()))
            self.joy_name = self.joy.get_name()
            return

        # Multiple controllers/receivers: wait for a button press.
        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        pygame.quit()
                        sys.exit()
                    if event.key == pygame.K_SPACE:
                        self.joy = None
                        self.joy_name = "Keyboard"
                        return
                if event.type == pygame.JOYBUTTONDOWN:
                    if event.joy in self.joys:
                        self.joy = self.joys[event.joy]
                        self.joy_name = self.joy.get_name()
                        return

            self.draw_select_screen()
            self.clock.tick(FPS)

    def draw_select_screen(self):
        self.screen.fill(BG_COLOR)
        title = self.big_font.render("Choose Controller", True, SNAKE_HEAD)
        self.screen.blit(title, (WINDOW_W // 2 - title.get_width() // 2, 80))

        y = 170
        for jid, j in sorted(self.joys.items()):
            line = f"  {j.get_name()}  (GUID: {j.get_guid()[:8]})"
            text = self.font.render(line, True, TEXT_COLOR)
            self.screen.blit(text, (WINDOW_W // 2 - text.get_width() // 2, y))
            y += 42

        hint = self.small_font.render(
            "Press A on the controller you want to use, or SPACE for keyboard",
            True, TEXT_COLOR,
        )
        self.screen.blit(hint, (WINDOW_W // 2 - hint.get_width() // 2, WINDOW_H - 90))
        pygame.display.flip()

    def reset_game(self):
        start_col = COLS // 2
        start_row = ROWS // 2
        self.snake = [
            (start_col, start_row),
            (start_col - 1, start_row),
            (start_col - 2, start_row),
        ]
        self.direction = RIGHT
        self.next_directions = [RIGHT]
        self.food = random_food(self.snake)
        self.score = 0
        self.game_over = False
        self.speed = 120  # milliseconds between moves
        self.last_move = time.monotonic()
        self.pulse = 0.0

    def is_active_joy(self, instance_id):
        return self.joy is not None and instance_id == self.joy.get_instance_id()

    def handle_input(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return False
                if event.key == pygame.K_SPACE:
                    if self.game_over:
                        self.reset_game()
                    elif not self.next_directions:
                        self.queue_direction(RIGHT)
                if event.key in (pygame.K_UP, pygame.K_w):
                    self.queue_direction(UP)
                if event.key in (pygame.K_DOWN, pygame.K_s):
                    self.queue_direction(DOWN)
                if event.key in (pygame.K_LEFT, pygame.K_a):
                    self.queue_direction(LEFT)
                if event.key in (pygame.K_RIGHT, pygame.K_d):
                    self.queue_direction(RIGHT)

            if event.type == pygame.JOYBUTTONDOWN:
                if self.is_active_joy(event.joy) and self.game_over:
                    self.reset_game()

            if event.type == pygame.JOYHATMOTION and self.is_active_joy(event.joy):
                hx, hy = event.value
                if hx < 0:
                    self.queue_direction(LEFT)
                elif hx > 0:
                    self.queue_direction(RIGHT)
                elif hy > 0:
                    self.queue_direction(UP)
                elif hy < 0:
                    self.queue_direction(DOWN)

        self.read_analog_stick()
        return True

    def read_analog_stick(self):
        if self.joy is None or self.game_over:
            return

        ax = self.joy.get_axis(0)
        ay = self.joy.get_axis(1)

        if abs(ax) < DEADZONE and abs(ay) < DEADZONE:
            return

        # Use the dominant axis to decide direction.
        if abs(ax) > abs(ay):
            if ax > DEADZONE:
                self.queue_direction(RIGHT)
            elif ax < -DEADZONE:
                self.queue_direction(LEFT)
        else:
            if ay > DEADZONE:
                self.queue_direction(DOWN)
            elif ay < -DEADZONE:
                self.queue_direction(UP)

    def queue_direction(self, new_dir):
        # Prevent reversing directly into yourself.
        current = self.next_directions[-1] if self.next_directions else self.direction
        if (new_dir[0] + current[0], new_dir[1] + current[1]) != (0, 0):
            # Limit queued inputs so the player cannot buffer too many.
            if len(self.next_directions) < 3:
                self.next_directions.append(new_dir)

    def update(self):
        if self.game_over:
            return

        now = time.monotonic()
        if (now - self.last_move) * 1000 < self.speed:
            return
        self.last_move = now

        if self.next_directions:
            self.direction = self.next_directions.pop(0)

        head = self.snake[0]
        new_head = (head[0] + self.direction[0], head[1] + self.direction[1])

        # Wall collision
        if not (0 <= new_head[0] < COLS and 0 <= new_head[1] < ROWS):
            self.game_over = True
            return

        # Self collision
        if new_head in self.snake:
            self.game_over = True
            return

        self.snake.insert(0, new_head)

        if new_head == self.food:
            self.score += 1
            self.speed = max(60, self.speed - 2)
            self.food = random_food(self.snake)
            self.spawn_particles(new_head)
        else:
            self.snake.pop()

    def spawn_particles(self, pos):
        px, py = grid_pos(*pos)
        for _ in range(12):
            self.particles.append({
                "x": px,
                "y": py,
                "vx": random.uniform(-4, 4),
                "vy": random.uniform(-4, 4),
                "life": 1.0,
                "color": FOOD_COLOR,
            })

    def update_particles(self):
        for p in self.particles:
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            p["life"] -= 0.03
        self.particles = [p for p in self.particles if p["life"] > 0]

    def draw(self):
        self.screen.fill(BG_COLOR)
        self.draw_grid()
        self.draw_food()
        self.draw_snake()
        self.draw_particles()
        self.draw_hud()

        if self.game_over:
            self.draw_game_over()

        pygame.display.flip()

    def draw_grid(self):
        for x in range(0, WINDOW_W, CELL):
            pygame.draw.line(self.screen, GRID_COLOR, (x, 0), (x, WINDOW_H))
        for y in range(0, WINDOW_H, CELL):
            pygame.draw.line(self.screen, GRID_COLOR, (0, y), (WINDOW_W, y))

    def draw_snake(self):
        n = len(self.snake)
        for i, seg in enumerate(self.snake):
            t = i / max(n - 1, 1)
            color = lerp_color(SNAKE_HEAD, SNAKE_TAIL, t)
            cx, cy = grid_pos(*seg)
            radius = CELL // 2 - 2
            # Slightly smaller for body so segments separate nicely.
            if i > 0:
                radius = CELL // 2 - 4
            pygame.draw.circle(self.screen, color, (cx, cy), radius)
            # Little eye on the head for cuteness.
            if i == 0:
                eye_offset = (
                    self.direction[0] * 4,
                    self.direction[1] * 4,
                )
                pygame.draw.circle(
                    self.screen, (255, 255, 255),
                    (cx + eye_offset[0], cy + eye_offset[1]), 4
                )

    def draw_food(self):
        self.pulse = (self.pulse + 0.08) % (2 * 3.14159)
        glow_size = CELL // 2 + 6 + int(4 * abs(random.random()))
        cx, cy = grid_pos(*self.food)

        # Glow
        glow = pygame.Surface((glow_size * 2, glow_size * 2), pygame.SRCALPHA)
        pygame.draw.circle(glow, (*FOOD_GLOW, 60), (glow_size, glow_size), glow_size)
        self.screen.blit(glow, (cx - glow_size, cy - glow_size))

        # Core
        pygame.draw.circle(self.screen, FOOD_COLOR, (cx, cy), CELL // 2 - 3)

    def draw_particles(self):
        for p in self.particles:
            alpha = int(255 * p["life"])
            size = int(4 * p["life"])
            surf = pygame.Surface((size * 2, size * 2), pygame.SRCALPHA)
            pygame.draw.circle(surf, (*p["color"], alpha), (size, size), size)
            self.screen.blit(surf, (p["x"] - size, p["y"] - size))

    def draw_hud(self):
        score_text = self.font.render(f"Score: {self.score}", True, TEXT_COLOR)
        self.screen.blit(score_text, (14, 10))

        ctrl_text = self.small_font.render(
            f"Controller: {self.joy_name}", True, TEXT_COLOR
        )
        self.screen.blit(ctrl_text, (14, WINDOW_H - 28))

        hint_text = self.small_font.render(
            "Left stick / D-pad to move   ·   A button / Space to restart",
            True, TEXT_COLOR,
        )
        self.screen.blit(hint_text, (WINDOW_W - hint_text.get_width() - 14, 16))

    def draw_game_over(self):
        overlay = pygame.Surface((WINDOW_W, WINDOW_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 160))
        self.screen.blit(overlay, (0, 0))

        over = self.big_font.render("GAME OVER", True, FOOD_COLOR)
        score = self.font.render(f"Final score: {self.score}", True, TEXT_COLOR)
        restart = self.small_font.render(
            "Press A on the controller or SPACE to restart", True, TEXT_COLOR
        )

        self.screen.blit(over, (WINDOW_W // 2 - over.get_width() // 2, WINDOW_H // 2 - 60))
        self.screen.blit(score, (WINDOW_W // 2 - score.get_width() // 2, WINDOW_H // 2 + 10))
        self.screen.blit(restart, (WINDOW_W // 2 - restart.get_width() // 2, WINDOW_H // 2 + 55))

    def run(self):
        while True:
            if not self.handle_input():
                break
            self.update()
            self.update_particles()
            self.draw()
            self.clock.tick(FPS)

        pygame.quit()
        sys.exit()


if __name__ == "__main__":
    game = SnakeGame()
    game.run()
