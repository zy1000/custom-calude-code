import pygame
import random
import sys

# 初始化 pygame
pygame.init()

# 游戏常量
SCREEN_WIDTH = 800
SCREEN_HEIGHT = 600
TILE_SIZE = 40
FPS = 60

# 颜色定义
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GREEN = (0, 255, 0)
DARK_GREEN = (0, 128, 0)
RED = (255, 0, 0)
BLUE = (0, 100, 255)
GRAY = (128, 128, 128)
BROWN = (139, 69, 19)
YELLOW = (255, 255, 0)

# 方向常量
UP = 0
DOWN = 1
LEFT = 2
RIGHT = 3


class Bullet(pygame.sprite.Sprite):
    """子弹类"""
    def __init__(self, x, y, direction, owner="player"):
        super().__init__()
        self.image = pygame.Surface((8, 8))
        self.image.fill(YELLOW if owner == "player" else RED)
        self.rect = self.image.get_rect()
        self.rect.centerx = x
        self.rect.centery = y
        self.direction = direction
        self.speed = 8
        self.owner = owner

    def update(self):
        if self.direction == UP:
            self.rect.y -= self.speed
        elif self.direction == DOWN:
            self.rect.y += self.speed
        elif self.direction == LEFT:
            self.rect.x -= self.speed
        elif self.direction == RIGHT:
            self.rect.x += self.speed

        # 超出屏幕删除
        if (self.rect.right < 0 or self.rect.left > SCREEN_WIDTH or
            self.rect.bottom < 0 or self.rect.top > SCREEN_HEIGHT):
            self.kill()


class Tank(pygame.sprite.Sprite):
    """坦克基类"""
    def __init__(self, x, y, color):
        super().__init__()
        self.image = pygame.Surface((TILE_SIZE - 4, TILE_SIZE - 4))
        self.color = color
        self.direction = UP
        self.speed = 3
        self.reload_time = 0
        self.health = 3
        self.update_image()
        self.rect = self.image.get_rect()
        self.rect.x = x
        self.rect.y = y

    def update_image(self):
        """根据方向更新坦克图像"""
        self.image.fill(self.color)
        # 绘制炮管
        gun_size = 6
        gun_length = 15
        if self.direction == UP:
            pygame.draw.rect(self.image, GRAY,
                           (self.image.get_width()//2 - gun_size//2, 0, gun_size, gun_length))
        elif self.direction == DOWN:
            pygame.draw.rect(self.image, GRAY,
                           (self.image.get_width()//2 - gun_size//2,
                            self.image.get_height() - gun_length, gun_size, gun_length))
        elif self.direction == LEFT:
            pygame.draw.rect(self.image, GRAY,
                           (0, self.image.get_height()//2 - gun_size//2,
                            gun_length, gun_size))
        elif self.direction == RIGHT:
            pygame.draw.rect(self.image, GRAY,
                           (self.image.get_width() - gun_length,
                            self.image.get_height()//2 - gun_size//2, gun_length, gun_size))
        # 绘制履带
        pygame.draw.rect(self.image, BLACK, (0, 0, 6, self.image.get_height()))
        pygame.draw.rect(self.image, BLACK,
                        (self.image.get_width() - 6, 0, 6, self.image.get_height()))

    def move(self, dx, dy, walls):
        """移动坦克，检测碰撞"""
        old_x, old_y = self.rect.x, self.rect.y
        self.rect.x += dx
        self.rect.y += dy

        # 边界检测
        if self.rect.left < 0:
            self.rect.left = 0
        if self.rect.right > SCREEN_WIDTH:
            self.rect.right = SCREEN_WIDTH
        if self.rect.top < 0:
            self.rect.top = 0
        if self.rect.bottom > SCREEN_HEIGHT:
            self.rect.bottom = SCREEN_HEIGHT

        # 墙壁碰撞检测
        if pygame.sprite.spritecollide(self, walls, False):
            self.rect.x = old_x
            self.rect.y = old_y
            return False
        return True

    def shoot(self, all_sprites, bullets, owner):
        """发射子弹"""
        current_time = pygame.time.get_ticks()
        if current_time - self.reload_time > 500:  # 500ms 冷却时间
            self.reload_time = current_time

            # 计算子弹起始位置
            if self.direction == UP:
                bx, by = self.rect.centerx, self.rect.top
            elif self.direction == DOWN:
                bx, by = self.rect.centerx, self.rect.bottom
            elif self.direction == LEFT:
                bx, by = self.rect.left, self.rect.centery
            elif self.direction == RIGHT:
                bx, by = self.rect.right, self.rect.centery

            bullet = Bullet(bx, by, self.direction, owner)
            all_sprites.add(bullet)
            bullets.add(bullet)
            return bullet
        return None


class PlayerTank(Tank):
    """玩家坦克"""
    def __init__(self, x, y):
        super().__init__(x, y, GREEN)
        self.speed = 4
        self.keys = None
        self.walls = None

    def update(self):
        if self.keys is None or self.walls is None:
            return
        dx, dy = 0, 0
        if self.keys[pygame.K_w] or self.keys[pygame.K_UP]:
            self.direction = UP
            dy = -self.speed
        elif self.keys[pygame.K_s] or self.keys[pygame.K_DOWN]:
            self.direction = DOWN
            dy = self.speed
        elif self.keys[pygame.K_a] or self.keys[pygame.K_LEFT]:
            self.direction = LEFT
            dx = -self.speed
        elif self.keys[pygame.K_d] or self.keys[pygame.K_RIGHT]:
            self.direction = RIGHT
            dx = self.speed

        if dx != 0 or dy != 0:
            self.move(dx, dy, self.walls)
            self.update_image()


class EnemyTank(Tank):
    """敌方坦克"""
    def __init__(self, x, y):
        super().__init__(x, y, RED)
        self.speed = 1.5  # 降低速度
        self.move_timer = 0
        self.move_duration = random.randint(60, 180)
        self.health = 2
        self.walls = None
        self.all_sprites = None
        self.bullets = None

    def update(self):
        if self.walls is None or self.all_sprites is None or self.bullets is None:
            return
        # 随机移动 - 只在计时器到达时改变方向
        self.move_timer += 1
        if self.move_timer >= self.move_duration:
            self.move_timer = 0
            self.move_duration = random.randint(60, 180)
            self.direction = random.choice([UP, DOWN, LEFT, RIGHT])
            self.update_image()

        dx, dy = 0, 0
        if self.direction == UP:
            dy = -self.speed
        elif self.direction == DOWN:
            dy = self.speed
        elif self.direction == LEFT:
            dx = -self.speed
        elif self.direction == RIGHT:
            dx = self.speed

        if not self.move(dx, dy, self.walls):
            # 撞到东西就改变方向
            self.move_timer = self.move_duration  # 立即改变方向
            self.direction = random.choice([UP, DOWN, LEFT, RIGHT])
            self.update_image()

        # 随机射击
        if random.random() < 0.02:
            self.shoot(self.all_sprites, self.bullets, "enemy")


class Wall(pygame.sprite.Sprite):
    """墙壁类"""
    def __init__(self, x, y, destructible=True):
        super().__init__()
        self.destructible = destructible
        self.image = pygame.Surface((TILE_SIZE, TILE_SIZE))
        if destructible:
            self.image.fill(BROWN)
            # 绘制砖块纹理
            for i in range(0, TILE_SIZE, 10):
                pygame.draw.line(self.image, BLACK, (0, i), (TILE_SIZE, i))
            for i in range(0, TILE_SIZE, 20):
                pygame.draw.line(self.image, BLACK, (i, 0), (i, TILE_SIZE))
        else:
            self.image.fill(GRAY)
            pygame.draw.rect(self.image, WHITE, (2, 2, TILE_SIZE-4, TILE_SIZE-4), 2)
        self.rect = self.image.get_rect()
        self.rect.x = x
        self.rect.y = y


class Base(pygame.sprite.Sprite):
    """基地（老鹰）"""
    def __init__(self, x, y):
        super().__init__()
        self.image = pygame.Surface((TILE_SIZE, TILE_SIZE))
        self.image.fill(BLUE)
        # 绘制老鹰标志
        pygame.draw.circle(self.image, YELLOW, (TILE_SIZE//2, TILE_SIZE//2), 15)
        pygame.draw.polygon(self.image, RED,
                          [(TILE_SIZE//2, TILE_SIZE//2 - 10),
                           (TILE_SIZE//2 - 10, TILE_SIZE//2 + 10),
                           (TILE_SIZE//2 + 10, TILE_SIZE//2 + 10)])
        self.rect = self.image.get_rect()
        self.rect.x = x
        self.rect.y = y
        self.alive = True


class Game:
    """游戏主类"""
    def __init__(self):
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption("坦克大战")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 36)
        self.big_font = pygame.font.Font(None, 72)
        self.r_key_released = True  # 防止 R 键连触
        self.reset_game()

    def reset_game(self):
        """重置游戏"""
        self.all_sprites = pygame.sprite.Group()
        self.walls = pygame.sprite.Group()
        self.enemy_bullets = pygame.sprite.Group()
        self.player_bullets = pygame.sprite.Group()
        self.enemies = pygame.sprite.Group()
        self.bases = pygame.sprite.Group()

        # 创建地图
        self.create_map()

        # 创建玩家坦克
        self.player = PlayerTank(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 80)
        self.all_sprites.add(self.player)

        # 创建敌方坦克
        self.spawn_enemies(5)

        self.game_over = False
        self.victory = False
        self.score = 0
        self.lives = 3
        self.level = 1

    def create_map(self):
        """创建游戏地图"""
        # 边界墙
        for x in range(0, SCREEN_WIDTH, TILE_SIZE):
            self.add_wall(x, 0, False)
            self.add_wall(x, SCREEN_HEIGHT - TILE_SIZE, False)
        for y in range(TILE_SIZE, SCREEN_HEIGHT - TILE_SIZE, TILE_SIZE):
            self.add_wall(0, y, False)
            self.add_wall(SCREEN_WIDTH - TILE_SIZE, y, False)

        # 基地保护墙
        base_x = SCREEN_WIDTH // 2 - TILE_SIZE // 2
        base_y = SCREEN_HEIGHT - TILE_SIZE * 3
        self.add_wall(base_x - TILE_SIZE, base_y, True)
        self.add_wall(base_x + TILE_SIZE, base_y, True)
        self.add_wall(base_x - TILE_SIZE * 2, base_y, True)
        self.add_wall(base_x + TILE_SIZE * 2, base_y, True)
        self.add_wall(base_x, base_y - TILE_SIZE, True)
        self.add_wall(base_x - TILE_SIZE, base_y - TILE_SIZE, True)
        self.add_wall(base_x + TILE_SIZE, base_y - TILE_SIZE, True)

        # 创建基地
        self.base = Base(base_x, base_y + TILE_SIZE)
        self.all_sprites.add(self.base)
        self.bases.add(self.base)

        # 随机障碍物
        for _ in range(30):
            x = random.randint(2, SCREEN_WIDTH // TILE_SIZE - 3) * TILE_SIZE
            y = random.randint(2, SCREEN_HEIGHT // TILE_SIZE - 5) * TILE_SIZE
            # 检查是否与基地或其他物体重叠
            if abs(x - base_x) > TILE_SIZE * 2 or abs(y - base_y) > TILE_SIZE * 2:
                self.add_wall(x, y, True)

    def add_wall(self, x, y, destructible):
        """添加墙壁"""
        wall = Wall(x, y, destructible)
        self.all_sprites.add(wall)
        self.walls.add(wall)

    def spawn_enemies(self, count):
        """生成敌方坦克"""
        spawn_positions = [
            (TILE_SIZE * 2, TILE_SIZE * 2),
            (SCREEN_WIDTH // 2, TILE_SIZE * 2),
            (SCREEN_WIDTH - TILE_SIZE * 3, TILE_SIZE * 2),
        ]
        for i in range(min(count, len(spawn_positions))):
            x, y = spawn_positions[i]
            # 创建临时矩形用于碰撞检测
            temp_rect = pygame.Rect(x, y, TILE_SIZE, TILE_SIZE)
            collision = False
            for enemy in self.enemies:
                if temp_rect.colliderect(enemy.rect):
                    collision = True
                    break
            if not collision:
                enemy = EnemyTank(x, y)
                self.all_sprites.add(enemy)
                self.enemies.add(enemy)

    def handle_events(self):
        """处理事件"""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE and not self.game_over:
                    self.player.shoot(self.all_sprites, self.player_bullets, "player")
                elif event.key == pygame.K_r and self.game_over and self.r_key_released:
                    self.r_key_released = False
                    self.reset_game()
                elif event.key == pygame.K_ESCAPE and self.game_over:
                    return False
            elif event.type == pygame.KEYUP:
                if event.key == pygame.K_r:
                    self.r_key_released = True
        return True

    def update(self):
        """更新游戏状态"""
        if self.game_over:
            return

        keys = pygame.key.get_pressed()
        # 设置玩家坦克的引用
        self.player.keys = keys
        self.player.walls = self.walls
        self.player.update()

        # 设置敌方坦克的引用
        for enemy in self.enemies:
            enemy.walls = self.walls
            enemy.all_sprites = self.all_sprites
            enemy.bullets = self.enemy_bullets
            enemy.update()

        # 更新子弹
        self.all_sprites.update()

        # 子弹碰撞检测
        self.check_collisions()

        # 检查胜利条件
        if len(self.enemies) == 0:
            self.victory = True
            self.game_over = True

        # 检查失败条件
        if not self.base.alive or self.lives <= 0:
            self.game_over = True

    def check_collisions(self):
        """检查碰撞"""
        # 玩家子弹击中敌人
        for bullet in self.player_bullets:
            hit_enemies = pygame.sprite.spritecollide(bullet, self.enemies, False)
            hit_walls = pygame.sprite.spritecollide(bullet, self.walls, False)

            for enemy in hit_enemies:
                bullet.kill()
                enemy.health -= 1
                if enemy.health <= 0:
                    enemy.kill()
                    self.score += 100

            for wall in hit_walls:
                bullet.kill()
                if wall.destructible:
                    wall.kill()

        # 敌方子弹击中玩家
        for bullet in self.enemy_bullets:
            if pygame.sprite.collide_rect(bullet, self.player):
                bullet.kill()
                self.lives -= 1
                if self.lives <= 0:
                    self.game_over = True

            # 敌方子弹击中基地
            if pygame.sprite.collide_rect(bullet, self.base):
                bullet.kill()
                self.base.alive = False
                self.game_over = True

            # 敌方子弹击中墙壁
            hit_walls = pygame.sprite.spritecollide(bullet, self.walls, False)
            for wall in hit_walls:
                bullet.kill()
                if wall.destructible:
                    wall.kill()

        # 清理子弹组
        for bullet in self.player_bullets:
            bullets = pygame.sprite.Group(self.enemy_bullets)
            if pygame.sprite.spritecollide(bullet, bullets, True):
                bullet.kill()

    def draw(self):
        """绘制游戏画面"""
        self.screen.fill(BLACK)
        self.all_sprites.draw(self.screen)

        # 绘制 UI
        score_text = self.font.render(f"Score: {self.score}", True, WHITE)
        lives_text = self.font.render(f"Lives: {self.lives}", True, WHITE)
        level_text = self.font.render(f"Level: {self.level}", True, WHITE)
        self.screen.blit(score_text, (10, SCREEN_HEIGHT - 30))
        self.screen.blit(lives_text, (10, SCREEN_HEIGHT - 60))
        self.screen.blit(level_text, (SCREEN_WIDTH - 120, SCREEN_HEIGHT - 30))

        # 游戏结束画面
        if self.game_over:
            overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
            overlay.set_alpha(128)
            overlay.fill(BLACK)
            self.screen.blit(overlay, (0, 0))

            if self.victory:
                text = self.big_font.render("VICTORY!", True, GREEN)
            else:
                text = self.big_font.render("GAME OVER", True, RED)

            text_rect = text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2))
            self.screen.blit(text, text_rect)

            restart_text = self.font.render("Press R to Restart or ESC to Quit", True, WHITE)
            restart_rect = restart_text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 50))
            self.screen.blit(restart_text, restart_rect)

        pygame.display.flip()

    def run(self):
        """运行游戏主循环"""
        running = True
        while running:
            running = self.handle_events()
            self.update()
            self.draw()
            self.clock.tick(FPS)

        pygame.quit()
        sys.exit()


def main():
    """主函数"""
    print("=" * 50)
    print("           坦克大战 (Tank Battle)")
    print("=" * 50)
    print("\n操作说明:")
    print("  W/↑  - 向上移动")
    print("  S/↓  - 向下移动")
    print("  A/←  - 向左移动")
    print("  D/→  - 向右移动")
    print("  SPACE - 发射子弹")
    print("  R     - 重新开始 (游戏结束后)")
    print("  ESC   - 退出游戏")
    print("\n目标:")
    print("  - 消灭所有红色敌方坦克")
    print("  - 保护蓝色基地（老鹰）")
    print("  - 棕色墙壁可破坏，灰色墙壁不可破坏")
    print("\n" + "=" * 50)
    print("按任意键开始游戏...")

    # 简单的启动提示
    game = Game()
    game.run()


if __name__ == "__main__":
    main()
