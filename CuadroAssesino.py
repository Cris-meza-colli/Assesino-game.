import pygame
import math
import random
import sys
import json
import os

# --- CONFIG ---
RES = (400, 300)
WIN_SIZE = (800, 600)
MAP_SIZE = (1500, 1200)
FPS = 60
SAVE_FILE = "save_data.json" 

# Colors
C_BG = (5, 5, 10)
C_WALL = (30, 30, 50)
C_WALL_INNER = (45, 45, 70) # NEW 8: Wall detail
C_PLAYER = (0, 255, 200)
C_SEEKER = (255, 0, 100)
C_SCOUT = (255, 255, 0)
C_GUARD = (255, 128, 0)
C_STUNNED = (100, 100, 255)
C_BUSH = (10, 35, 10)
C_KEY = (255, 215, 0)
C_EXIT = (0, 255, 100)
C_SMOKE = (150, 150, 150, 120)
C_DECOY = (200, 100, 0) 
C_ENERGY = (50, 255, 50) 
C_PORTAL = (150, 0, 255) 

# --- JUICE SYSTEM ---
class Particle:
    def __init__(self, x, y, color, speed=None, life=None):
        self.pos = [float(x), float(y)]
        angle = random.uniform(0, math.pi * 2)
        s = speed if speed else random.uniform(1, 4)
        self.vel = [math.cos(angle) * s, math.sin(angle) * s]
        self.life = life if life else random.randint(20, 40)
        self.color = color
        self.size = random.randint(2, 4)

    def update(self):
        self.pos[0] += self.vel[0]
        self.pos[1] += self.vel[1]
        self.vel[0] *= 0.95
        self.vel[1] *= 0.95
        self.life -= 1
        return self.life > 0

class Seeker:
    def __init__(self, x, y, level=1, role="STANDARD"): # IMPROVED 10: Added level scaling
        self.pos = [float(x), float(y)]
        self.role = role
        self.angle = random.uniform(0, 6)
        self.stun_timer = 0
        self.msg = ""
        self.msg_timer = 0
        self.state = "IDLE"
        
        # Difficulty Scaling
        speed_mult = 1.0 + (level * 0.05)
        
        size = 16
        if role == "SCOUT":
            self.base_speed = 2.2 * speed_mult
            self.vis_dist = 140
            self.vis_width = 0.3
            self.color = C_SCOUT
        elif role == "GUARD":
            self.base_speed = 0
            self.vis_dist = 200 + (level * 5)
            self.vis_width = 0.7
            self.color = C_GUARD
        elif role == "BOSS": # NUEVO: BOSS añadido
            self.base_speed = 1.6 * speed_mult
            self.vis_dist = 230
            self.vis_width = 0.8
            self.color = (255, 0, 0)
            size = 24
        else:
            self.base_speed = 1.4 * speed_mult
            self.vis_dist = 180
            self.vis_width = 0.5
            self.color = C_SEEKER
            
        self.rect = pygame.Rect(x, y, size, size)
        self.speed = self.base_speed

    def say(self, text):
        self.msg = text
        self.msg_timer = 90 

    def update(self, player_pos, player_hidden, decoy_pos=None): 
        if self.stun_timer > 0:
            if self.stun_timer == 419: self.say("AAAA!!")
            elif self.stun_timer == 299: self.say(random.choice(["AHH MIS OJOS-!", "WAAA WAAA!", "HACKER!"]))
            self.stun_timer -= 1
            return

        target_pos = player_pos
        dist = math.hypot(target_pos[0] - self.pos[0], target_pos[1] - self.pos[1])
        
        in_cone = False
        angle_to_player = math.atan2(target_pos[1] - self.pos[1], target_pos[0] - self.pos[0])
        diff = (angle_to_player - self.angle + math.pi) % (math.pi * 2) - math.pi
        
        if dist < self.vis_dist:
            in_cone = True

        if decoy_pos and self.state != "HUNT":
            d_dist = math.hypot(decoy_pos[0] - self.pos[0], decoy_pos[1] - self.pos[1])
            if d_dist < 200:
                target_pos = decoy_pos
                angle_to_player = math.atan2(target_pos[1] - self.pos[1], target_pos[0] - self.pos[0])
                diff = (angle_to_player - self.angle + math.pi) % (math.pi * 2) - math.pi
                if self.state != "DISTRACTED": self.say("Que fue eso?")
                self.state = "DISTRACTED"

        if in_cone and not player_hidden:
            if self.state != "HUNT": self.say(random.choice(["VEN AQUI!", "PARA DE CORRER!", "HEY!"]))
            self.state = "HUNT"
            self.angle += diff * 0.08
            self.speed = self.base_speed * 2 if self.role != "GUARD" else 0
            if self.role == "GUARD": self.angle += diff * 0.15 
        else:
            if self.state == "HUNT": 
                self.say("Tuvo que ser el viento..")
                self.state = "IDLE"
            
            if self.state == "DISTRACTED":
                self.angle += diff * 0.05
                self.speed = self.base_speed * 0.8
            else:
                self.state = "IDLE"
                # IMPROVED 3: Smarter idle pivoting
                if random.random() < 0.01: self.angle += random.uniform(-1, 1)
                self.angle += 0.02 if self.role != "GUARD" else 0.04
                self.speed = self.base_speed

        self.pos[0] += math.cos(self.angle) * self.speed
        self.pos[1] += math.sin(self.angle) * self.speed
        self.rect.center = (self.pos[0], self.pos[1])
        if self.msg_timer > 0: self.msg_timer -= 1

class GameEngine:
    def __init__(self):
        self.player_name = "Ricardo Rivera" 
        self.level = 1
        self.total_score = 0
        self.notebook_text = ""
        self.load_game()      
        
        self.achievements = []
        self.ach_msg = ""
        self.ach_timer = 0
        self.particles = []
        self.flash_timer = 0 
        self.flashlight = True 
        
        self.lives = 3
        self.dash_cooldown = 0
        self.decoy_pos = None
        self.decoy_timer = 0
        self.noise_radius = 0
        
        self.reset_level()

    def save_game(self):
        data = {
            "name": self.player_name,
            "level": self.level,
            "score": self.total_score,
            "notes": self.notebook_text
        }
        with open(SAVE_FILE, "w") as f:
            json.dump(data, f)

    def load_game(self):
        if os.path.exists(SAVE_FILE):
            try:
                with open(SAVE_FILE, "r") as f:
                    data = json.load(f)
                    self.player_name = data.get("name", "Ricardo Rivera")
                    self.level = data.get("level", 1)
                    self.total_score = data.get("score", 0)
                    self.notebook_text = data.get("notes", "")
            except: pass

    def spawn_particles(self, x, y, color, count=5, speed=None):
        for _ in range(count):
            self.particles.append(Particle(x, y, color, speed))

    def unlock(self, name):
        if name not in self.achievements:
            self.achievements.append(name)
            self.ach_msg = f"🏆 CONSEGUIDO: {name}"
            self.ach_timer = 180

    def reset_level(self):
        self.player = pygame.Rect(100, 100, 16, 16)
        self.vel = [0.0, 0.0] 
        
        self.seekers = []
        for _ in range(3 + self.level):
            role = random.choice(["STANDARD", "SCOUT", "GUARD"])
            self.seekers.append(Seeker(random.randint(500, 1400), random.randint(500, 1100), self.level, role))
            
        # NUEVO: ¡El Boss se añade al nivel!
        self.seekers.append(Seeker(random.randint(500, 1400), random.randint(500, 1100), self.level, "BOSS"))
            
        self.stamina = 100.0
        self.is_caught = False
        self.shattered = False
        self.shake_amt = 0
        
        self.sword_cooldown = 0
        self.sword_active = 0
        self.player_angle = 0 
        self.sneak_timer = 0
        self.sneak_cooldown = 0
        self.smoke_timer = 0
        self.smoke_cooldown = 0
        self.smoke_pos = (0, 0)
        
        self.decoy_timer = 0 
        self.mines = [] 
        self.mine_cooldown = 0 

        self.energy_drinks = [pygame.Rect(random.randint(200, 1300), random.randint(200, 1000), 12, 12) for _ in range(3)]
        self.energy_timer = 0 
        
        self.portal_1 = pygame.Rect(100, MAP_SIZE[1]-150, 40, 40)
        self.portal_2 = pygame.Rect(MAP_SIZE[0]-150, 100, 40, 40)
        self.portal_cooldown = 0
        
        self.walls = [pygame.Rect(random.randint(100, 1300), random.randint(100, 1000), 60, 60) for _ in range(15 + self.level)]
        self.walls.extend([pygame.Rect(0,0,MAP_SIZE[0],20), pygame.Rect(0,MAP_SIZE[1]-20,MAP_SIZE[0],20),
                            pygame.Rect(0,0,20,MAP_SIZE[1]), pygame.Rect(MAP_SIZE[0]-20,0,20,MAP_SIZE[1])])
        
        self.bushes = [pygame.Rect(random.randint(50, 1400), random.randint(50, 1100), 80, 80) for _ in range(10)]
        
        self.coins = []
        for _ in range(10):
            while True:
                c_rect = pygame.Rect(random.randint(50, 1400), random.randint(50, 1100), 8, 8)
                if not any(c_rect.colliderect(w) for w in self.walls):
                    self.coins.append(c_rect)
                    break

        while True:
            self.key_rect = pygame.Rect(random.randint(200, 1300), random.randint(200, 1000), 12, 12)
            if not any(self.key_rect.colliderect(w) for w in self.walls):
                break

        self.has_key = False
        self.exit_open = False
        self.exit_rect = pygame.Rect(MAP_SIZE[0]-100, MAP_SIZE[1]-100, 40, 40)
        self.cam_pos = [0, 0]
        self.coin_streak = 0
        self.streak_timer = 0
        self.was_spotted = False
        self.particles = []

    def update(self):
        self.particles = [p for p in self.particles if p.update()]
        
        if self.is_caught: return
        keys = pygame.key.get_pressed()
        
        if self.sneak_cooldown > 0: self.sneak_cooldown -= 1
        if self.sword_cooldown > 0: self.sword_cooldown -= 1
        if self.smoke_cooldown > 0: self.smoke_cooldown -= 1
        if self.dash_cooldown > 0: self.dash_cooldown -= 1 
        if self.mine_cooldown > 0: self.mine_cooldown -= 1 
        if self.smoke_timer > 0: self.smoke_timer -= 1
        if self.decoy_timer > 0: self.decoy_timer -= 1 
        if self.sneak_timer > 0: self.sneak_timer -= 1
        if self.sword_active > 0: self.sword_active -= 1
        if self.ach_timer > 0: self.ach_timer -= 1
        if self.energy_timer > 0: self.energy_timer -= 1 
        if self.portal_cooldown > 0: self.portal_cooldown -= 1 
        if self.streak_timer > 0: self.streak_timer -= 1
        else: self.coin_streak = 0
        if self.flash_timer > 0: self.flash_timer -= 1

        if keys[pygame.K_v] and self.dash_cooldown == 0 and self.stamina > 30:
            self.dash_cooldown = 120
            self.stamina -= 30
            self.vel[0] *= 8
            self.vel[1] *= 8
            self.spawn_particles(*self.player.center, C_PLAYER, 15)
            self.shake_amt = 8 # NEW 4: Dash Screen Shake

        if keys[pygame.K_q] and self.decoy_timer <= 0:
            self.decoy_pos = (self.player.centerx + math.cos(self.player_angle)*150, self.player.centery + math.sin(self.player_angle)*150)
            self.decoy_timer = 300
            self.spawn_particles(*self.decoy_pos, C_DECOY, 10)

        if keys[pygame.K_t] and self.mine_cooldown == 0 and len(self.mines) < 3:
            self.mine_cooldown = 60
            self.mines.append([self.player.centerx, self.player.centery])
            self.spawn_particles(self.player.centerx, self.player.centery, (150, 150, 150), 5)

        if keys[pygame.K_x] and self.smoke_cooldown == 0:
            self.smoke_timer, self.smoke_cooldown, self.smoke_pos = 300, 900, self.player.center
            self.spawn_particles(*self.smoke_pos, (200, 200, 200), 30, speed=2) 
            if any(s.state == "HUNT" for s in self.seekers): self.unlock("NINJA")

        if keys[pygame.K_c] and self.sneak_cooldown == 0 and self.sneak_timer == 0 and not self.has_key:
            self.sneak_timer, self.sneak_cooldown = 600, 1200

        mx, my = 0, 0
        if keys[pygame.K_a]: mx = -1
        if keys[pygame.K_d]: mx = 1
        if keys[pygame.K_w]: my = -1
        if keys[pygame.K_s]: my = 1

        if mx != 0 or my != 0: self.player_angle = math.atan2(my, mx)

        is_sneaking = (self.sneak_timer > 0)
        base_speed = 2.8
        self.noise_radius = 0 

        is_slowed = False
        for s in self.seekers:
            if s.role == "GUARD" and s.stun_timer <= 0:
                dist = math.hypot(self.player.centerx - s.pos[0], self.player.centery - s.pos[1])
                if dist < 60:
                    is_slowed = True
                    self.stamina = max(0, self.stamina - 1.5) 
                    self.spawn_particles(self.player.centerx, self.player.centery, (200, 0, 200), 1, speed=0.5)
                    break 
        
        if is_sneaking: 
            base_speed *= 0.5
        elif keys[pygame.K_SPACE] and self.stamina > 5:
            base_speed = 5.5
            self.stamina -= 1.0
            self.noise_radius = 100 
        else:
            self.stamina = min(100, self.stamina + 0.4)

        if is_slowed:
            base_speed *= 0.4

        if self.energy_timer > 0:
            base_speed *= 1.8
            self.stamina = 100.0
            self.spawn_particles(self.player.centerx, self.player.centery, C_ENERGY, 1, speed=0.5)

        if mx != 0 or my != 0:
            norm = math.hypot(mx, my)
            self.vel[0] += (mx/norm) * base_speed * 0.2
            self.vel[1] += (my/norm) * base_speed * 0.2
            
            if not is_sneaking and random.random() < 0.2:
                self.spawn_particles(self.player.centerx, self.player.centery, (80, 80, 90), 1, speed=0)
        
        self.player.x += self.vel[0]
        for w in self.walls:
            if self.player.colliderect(w):
                if abs(self.vel[0]) > 4: 
                    self.unlock("PINBALL!")
                    self.spawn_particles(self.player.centerx, self.player.centery, (100, 100, 120), 5) 
                self.player.x -= self.vel[0]
                self.vel[0] *= -0.7 
                self.shake_amt = 5

        self.player.y += self.vel[1]
        for w in self.walls:
            if self.player.colliderect(w):
                if abs(self.vel[1]) > 4: 
                    self.unlock("PING PONG")
                    self.spawn_particles(self.player.centerx, self.player.centery, (100, 100, 120), 5) 
                self.player.y -= self.vel[1]
                self.vel[1] *= -0.7 
                self.shake_amt = 5

        self.vel[0] *= 0.85 
        self.vel[1] *= 0.85

        if (pygame.mouse.get_pressed()[0] or keys[pygame.K_k]) and self.sword_cooldown == 0:
            if self.sneak_timer > 0: self.unlock("ASSESINO")
            self.sword_active, self.sword_cooldown, self.sneak_timer = 18, 600, 0
            for s in self.seekers:
                dist = math.hypot(self.player.centerx - s.pos[0], self.player.centery - s.pos[1])
                if dist < 55:
                    angle_to_player = math.atan2(self.player.centery - s.pos[1], self.player.centerx - s.pos[0])
                    angle_diff = (angle_to_player - s.angle + math.pi) % (math.pi * 2) - math.pi
                    
                    if abs(angle_diff) > 2.0 or is_sneaking:
                        s.stun_timer = 420 
                        self.spawn_particles(s.pos[0], s.pos[1], (255, 255, 255), 15) 
                        self.spawn_particles(s.pos[0], s.pos[1], (255, 0, 50), 10) 
                        self.flash_timer = 3 
                    else:
                        s.stun_timer = 300 
                        self.spawn_particles(s.pos[0], s.pos[1], (255, 255, 255), 8) 
                    self.shake_amt = 12

        in_bush = any(b.collidepoint(self.player.center) for b in self.bushes)
        in_smoke = self.smoke_timer > 0 and math.hypot(self.player.centerx - self.smoke_pos[0], self.player.centery - self.smoke_pos[1]) < 70
        
        for s in self.seekers:
            for m in self.mines[:]:
                if math.hypot(s.pos[0] - m[0], s.pos[1] - m[1]) < 18:
                    s.stun_timer = 500
                    self.spawn_particles(m[0], m[1], (255, 150, 0), 25, speed=5)
                    self.mines.remove(m)
                    self.shake_amt = 15
                    self.flash_timer = 3
            
            s_blind = (self.smoke_timer > 0 and math.hypot(s.pos[0] - self.smoke_pos[0], s.pos[1] - self.smoke_pos[1]) < 75)
            
            dist_to_player = math.hypot(s.pos[0]-self.player.centerx, s.pos[1]-self.player.centery)
            force_detect = self.noise_radius > 0 and dist_to_player < self.noise_radius
            
            s.update(self.player.center, (in_bush or is_sneaking or in_smoke or s_blind) and not force_detect, self.decoy_pos if self.decoy_timer > 0 else None)
            
            if s.state == "HUNT": self.was_spotted = True
            
            if s.stun_timer <= 0 and not (is_sneaking or in_bush or in_smoke):
                if self.player.colliderect(s.rect):
                    self.shake_amt = 30
                    self.flash_timer = 10 
                    if not self.shattered:
                        self.spawn_particles(self.player.centerx, self.player.centery, C_PLAYER, 50, speed=6)
                        self.lives -= 1
                        if self.lives <= 0:
                            self.shattered = True
                            self.is_caught = True
                        else:
                            self.player.topleft = (100, 100)
                            self.vel = [0, 0]
                            self.unlock("SOBREVIVIENTE")

        for c in self.coins[:]:
            if self.player.colliderect(c):
                self.spawn_particles(c.centerx, c.centery, (255, 215, 0), 10) 
                self.coins.remove(c)
                self.coin_streak += 1
                self.total_score += 50 * self.coin_streak
                self.streak_timer = 120 
                if self.coin_streak >= 5: self.unlock("GREEDY BOX")
                
        for e in self.energy_drinks[:]:
            if self.player.colliderect(e):
                self.spawn_particles(e.centerx, e.centery, C_ENERGY, 20, speed=4)
                self.energy_drinks.remove(e)
                self.energy_timer = 300
                self.unlock("CAFFEINE RUSH")

        if self.portal_cooldown == 0:
            if self.player.colliderect(self.portal_1):
                self.player.center = self.portal_2.center
                self.portal_cooldown = 180
                self.spawn_particles(self.portal_2.centerx, self.portal_2.centery, C_PORTAL, 30, speed=5)
                self.shake_amt = 10
            elif self.player.colliderect(self.portal_2):
                self.player.center = self.portal_1.center
                self.portal_cooldown = 180
                self.spawn_particles(self.portal_1.centerx, self.portal_1.centery, C_PORTAL, 30, speed=5)
                self.shake_amt = 10
        
        if len(self.coins) == 0 and not self.has_key: self.exit_open = True
        if self.exit_open and self.player.colliderect(self.key_rect): self.has_key, self.key_rect.x = True, -100
        if self.has_key and self.player.colliderect(self.exit_rect):
            if not self.was_spotted: self.unlock("GHOST IN THE SHELL")
            self.level += 1
            self.save_game() 
            self.reset_level()

def main():
    pygame.init()
    screen = pygame.display.set_mode(WIN_SIZE)
    canvas = pygame.Surface(RES)
    light_mask = pygame.Surface(RES)
    clock = pygame.time.Clock()
    g = GameEngine()
    
    font = pygame.font.SysFont("Courier", 10, bold=True)
    big_font = pygame.font.SysFont("Courier", 20, bold=True)
    huge_font = pygame.font.SysFont("Courier", 40, bold=True)

    state = "NAME_ENTRY" if not os.path.exists(SAVE_FILE) else "MENU"
    input_text = "Ricardo Rivera" 

    while True:
        ticks = pygame.time.get_ticks() 
        
        if state == "NAME_ENTRY":
            screen.fill(C_BG)
            msg = huge_font.render("ENTER YOUR NAME:", True, (255, 255, 255))
            name_surf = huge_font.render(input_text + "_", True, C_PLAYER)
            screen.blit(msg, (WIN_SIZE[0]//2 - msg.get_width()//2, 200))
            screen.blit(name_surf, (WIN_SIZE[0]//2 - name_surf.get_width()//2, 300))
            for event in pygame.event.get():
                if event.type == pygame.QUIT: pygame.quit(); sys.exit()
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_RETURN and len(input_text) > 0:
                        g.player_name = input_text
                        g.save_game() 
                        state = "MENU"
                    elif event.key == pygame.K_BACKSPACE: input_text = input_text[:-1]
                    else: 
                        if len(input_text) < 15 and event.unicode.isprintable(): input_text += event.unicode
            pygame.display.flip()
            clock.tick(FPS)
            continue 

        if state == "MENU":
            screen.fill(C_BG)
            # FIXED 2: Redundant Name UI
            title = huge_font.render(f" Bienvenido, Ricardo Rivera {g.player_name}", True, C_PLAYER)
            stats = big_font.render(f"Nivel: {g.level} | Puntos: {g.total_score}", True, (200, 200, 200))
            prompt = big_font.render("presiona espacio para empezar", True, (255, 255, 255))
            screen.blit(title, (WIN_SIZE[0]//2 - title.get_width()//2, 150))
            screen.blit(stats, (WIN_SIZE[0]//2 - stats.get_width()//2, 250))
            screen.blit(prompt, (WIN_SIZE[0]//2 - prompt.get_width()//2, 400))
            for event in pygame.event.get():
                if event.type == pygame.QUIT: pygame.quit(); sys.exit()
                if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE: 
                    state = "NOTEBOOK" 
            pygame.display.flip()
            clock.tick(FPS)
            continue 

        if state == "NOTEBOOK":
            screen.fill((40, 40, 45))
            pygame.draw.rect(screen, (240, 240, 220), (100, 50, 600, 500)) 
            header = big_font.render("--- MI NOTEBOOK ---", True, (50, 50, 50))
            screen.blit(header, (WIN_SIZE[0]//2 - header.get_width()//2, 70))
            
            y_off = 120
            lines = g.notebook_text.split('\n')
            for line in lines:
                txt_surf = big_font.render(line, True, (20, 20, 80))
                screen.blit(txt_surf, (120, y_off))
                y_off += 35
            
            if ticks % 1000 < 500:
                pygame.draw.line(screen, (20, 20, 80), (120 + big_font.size(lines[-1])[0], y_off-35), (120 + big_font.size(lines[-1])[0], y_off-5), 2)

            footer = font.render("Presiona ESC para Guardar y Jugar | ENTER para nueva linea", True, (100, 100, 100))
            screen.blit(footer, (120, 520))

            for event in pygame.event.get():
                if event.type == pygame.QUIT: pygame.quit(); sys.exit()
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE: 
                        g.save_game()
                        state = "JUEGO"
                    elif event.key == pygame.K_BACKSPACE:
                        if len(g.notebook_text) > 0: g.notebook_text = g.notebook_text[:-1]
                    elif event.key == pygame.K_RETURN:
                        g.notebook_text += '\n'
                    else:
                        if event.unicode.isprintable() and len(g.notebook_text) < 300:
                            g.notebook_text += event.unicode
            pygame.display.flip()
            clock.tick(FPS)
            continue

        # NUEVO: Menú de confirmación al presionar "R"
        if state == "RESET_CONFIRM":
            screen.blit(pygame.transform.scale(canvas, WIN_SIZE), (0, 0))
            overlay = pygame.Surface(WIN_SIZE, pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 200))
            screen.blit(overlay, (0, 0))
            
            title = huge_font.render("¿Reiniciar Progreso?", True, (255, 50, 50))
            opt_yes = big_font.render("S - Seguro (Nivel 1, Score 0)", True, (255, 255, 255))
            opt_no = big_font.render("N - No seguro (Volver)", True, (200, 200, 200))
            
            screen.blit(title, (WIN_SIZE[0]//2 - title.get_width()//2, 200))
            screen.blit(opt_yes, (WIN_SIZE[0]//2 - opt_yes.get_width()//2, 300))
            screen.blit(opt_no, (WIN_SIZE[0]//2 - opt_no.get_width()//2, 340))
            
            for event in pygame.event.get():
                if event.type == pygame.QUIT: pygame.quit(); sys.exit()
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_s:
                        g.level = 1
                        g.total_score = 0
                        g.save_game()
                        g.reset_level()
                        state = "JUEGO"
                    elif event.key == pygame.K_n or event.key == pygame.K_ESCAPE:
                        state = "JUEGO"
                        
            pygame.display.flip()
            clock.tick(FPS)
            continue

        canvas.fill(C_BG)
        for event in pygame.event.get():
            if event.type == pygame.QUIT: pygame.quit(); sys.exit()
            if event.type == pygame.KEYDOWN:
                if g.is_caught:
                    g.lives = 3 
                    g.reset_level()
                    state = "MENU"
                else:
                    # NUEVO: Si presionas 'R' activas el menú de confirmación
                    if event.key == pygame.K_r:
                        state = "RESET_CONFIRM"
                        
                if event.key == pygame.K_f:
                    g.flashlight = not g.flashlight

        g.update()
        g.cam_pos[0] += (g.player.centerx - RES[0]//2 - g.cam_pos[0]) * 0.1
        g.cam_pos[1] += (g.player.centery - RES[1]//2 - g.cam_pos[1]) * 0.1
        cx, cy = g.cam_pos

        if g.smoke_timer > 0:
            s_surf = pygame.Surface(RES, pygame.SRCALPHA)
            pygame.draw.circle(s_surf, (150, 150, 150, 100), (int(g.smoke_pos[0]-cx), int(g.smoke_pos[1]-cy)), 75)
            canvas.blit(s_surf, (0,0))

        v_surf = pygame.Surface(RES, pygame.SRCALPHA)
        for s in g.seekers:
            if s.stun_timer <= 0:
                pulse = math.sin(ticks * 0.005) * 5
                alpha = 40 if s.state == "IDLE" else 70
                pygame.draw.circle(v_surf, (*s.color, alpha), (int(s.pos[0]-cx), int(s.pos[1]-cy)), s.vis_dist + pulse, 2)
                pygame.draw.circle(v_surf, (*s.color, alpha // 3), (int(s.pos[0]-cx), int(s.pos[1]-cy)), s.vis_dist + pulse)
        
        if g.noise_radius > 0:
            pygame.draw.circle(v_surf, (255, 255, 255, 30), (g.player.centerx-int(cx), g.player.centery-int(cy)), g.noise_radius, 1)
        
        canvas.blit(v_surf, (0,0))

        if g.decoy_timer > 0:
            pygame.draw.circle(canvas, C_DECOY, (int(g.decoy_pos[0]-cx), int(g.decoy_pos[1]-cy)), 5)

        # IMPROVED 5: Mine Pulse Visual
        for m in g.mines:
            m_pulse = 6 + math.sin(ticks * 0.01) * 2
            pygame.draw.circle(canvas, (100, 100, 100), (int(m[0]-cx), int(m[1]-cy)), 6)
            pygame.draw.circle(canvas, (255, 50, 50), (int(m[0]-cx), int(m[1]-cy)), m_pulse/2)

        for b in g.bushes: pygame.draw.rect(canvas, C_BUSH, b.move(-cx, -cy), border_radius=10)
        
        for w in g.walls: 
            pygame.draw.rect(canvas, C_WALL, w.move(-cx, -cy), border_radius=5)
            # IMPROVED 8: Wall Detail
            pygame.draw.rect(canvas, C_WALL_INNER, w.inflate(-8, -8).move(-cx, -cy), border_radius=3)
        
        pygame.draw.rect(canvas, C_PORTAL, g.portal_1.move(-cx, -cy), border_radius=20)
        pygame.draw.rect(canvas, C_PORTAL, g.portal_2.move(-cx, -cy), border_radius=20)
        
        for e in g.energy_drinks: pygame.draw.rect(canvas, C_ENERGY, e.move(-cx, -cy), border_radius=3)
        for c in g.coins: pygame.draw.circle(canvas, (255,255,0), (c.centerx-int(cx), c.centery-int(cy)), 3)
        for p in g.particles:
            pygame.draw.rect(canvas, p.color, (p.pos[0]-cx, p.pos[1]-cy, p.size, p.size))

        if g.exit_open and not g.has_key: pygame.draw.rect(canvas, C_KEY, g.key_rect.move(-cx, -cy))
        pygame.draw.rect(canvas, C_EXIT if g.has_key else (50,50,50), g.exit_rect.move(-cx, -cy), 2)
        
        # NEW 9: Exit Prompt
        if g.has_key:
            canvas.blit(font.render("CORRE HACIA LA SALIDA!", True, C_EXIT), (RES[0]//2 - 60, 50))

        if not g.shattered:
            p_rect = g.player.move(-cx, -cy)
            p_col = (0, 255, 200, 120) if g.sneak_timer > 0 else C_PLAYER
            pygame.draw.rect(canvas, p_col, p_rect)
            
            if g.sword_active > 0:
                swing_progress = (18 - g.sword_active) / 18.0
                sweep = (swing_progress * 3.0) - 1.5
                sword_ang = g.player_angle + sweep
                pygame.draw.line(canvas, (200, 255, 255), p_rect.center, (p_rect.centerx + math.cos(sword_ang)*40, p_rect.centery + math.sin(sword_ang)*40), 3)

            if g.stamina < 30: 
                for _ in range(2): pygame.draw.circle(canvas, (0,200,255), (p_rect.centerx+random.randint(-10,10), p_rect.top), 1)
            if g.has_key: pygame.draw.circle(canvas, C_KEY, p_rect.center, 12, 1)

        for s in g.seekers:
            col = C_STUNNED if s.stun_timer > 0 else s.color
            
            # NUEVO: Hacemos que el boss se dibuje ligeramente más grande en base a su rol
            rad = 15 if s.role == "BOSS" else 10
            back = 12 if s.role == "BOSS" else 8
            
            p1 = (s.pos[0] - cx + math.cos(s.angle) * rad, s.pos[1] - cy + math.sin(s.angle) * rad)
            p2 = (s.pos[0] - cx + math.cos(s.angle + 2.5) * back, s.pos[1] - cy + math.sin(s.angle + 2.5) * back)
            p3 = (s.pos[0] - cx + math.cos(s.angle - 2.5) * back, s.pos[1] - cy + math.sin(s.angle - 2.5) * back)
            
            pygame.draw.polygon(canvas, col, [p1, p2, p3])
            pygame.draw.circle(canvas, (255,255,255), (int(p1[0]), int(p1[1])), 2)

            if s.msg_timer > 0:
                msg_surf = font.render(s.msg, True, (255,255,255))
                canvas.blit(msg_surf, (s.pos[0]-cx-10, s.pos[1]-cy-25))

        light_mask.fill((25, 25, 40)) 
        if not g.shattered and g.flashlight: 
            pygame.draw.circle(light_mask, (255, 255, 255), (g.player.centerx-cx, g.player.centery-cy), 120) 
        canvas.blit(light_mask, (0, 0), special_flags=pygame.BLEND_MULT)

        if g.flash_timer > 0: canvas.fill((255, 255, 255), special_flags=pygame.BLEND_RGB_ADD)

        # HUD
        pygame.draw.rect(canvas, (20,20,20), (RES[0]-65, 5, 60, 50))
        mx_sc, my_sc = 60/MAP_SIZE[0], 50/MAP_SIZE[1]
        if not g.shattered: pygame.draw.rect(canvas, C_PLAYER, (RES[0]-65 + g.player.x*mx_sc, 5 + g.player.y*my_sc, 3, 3))
        for s in g.seekers: pygame.draw.rect(canvas, s.color, (RES[0]-65 + s.pos[0]*mx_sc, 5 + s.pos[1]*my_sc, 2, 2))
        
        # IMPROVED 6/7: HUD Stamina Flash and Labels
        stamina_col = (0, 200, 255) if g.stamina > 30 or ticks % 200 < 100 else (255, 50, 50)
        pygame.draw.rect(canvas, stamina_col, (10, 10, g.stamina*0.5, 4))
        canvas.blit(font.render("V", True, (255,255,255)), (2, 8))
        
        pygame.draw.rect(canvas, (255, 255, 255), (10, 16, (60 - (g.sword_cooldown/600 * 60)), 4))
        canvas.blit(font.render("K", True, (255,255,255)), (2, 14))
        
        pygame.draw.rect(canvas, (160, 100, 255), (10, 22, (60 - (g.smoke_cooldown/900 * 60)), 4))
        canvas.blit(font.render("X", True, (255,255,255)), (2, 20))

        pygame.draw.rect(canvas, (100, 100, 100), (10, 28, (60 - (g.mine_cooldown/60 * 60)), 4))
        canvas.blit(font.render("T", True, (255,255,255)), (2, 26))
        
        for i in range(g.lives):
            pygame.draw.circle(canvas, (255, 50, 50), (15 + i*12, 40), 4)

        if g.ach_timer > 0:
            pygame.draw.rect(canvas, (255,200,0), (RES[0]//2 - 75, 5, 150, 20))
            canvas.blit(font.render(g.ach_msg, True, (0,0,0)), (RES[0]//2 - 70, 10))

        txt = f"{g.player_name} | LVL {g.level} | PUNTOS {g.total_score}"
        canvas.blit(font.render(txt, True, (255,255,255)), (10, 285))
        
        # NEW 10: Multiplier Pop-up
        if g.coin_streak > 1:
            m_txt = f"COMBO X{g.coin_streak}!"
            canvas.blit(font.render(m_txt, True, (255, 255, 0)), (g.player.x-cx, g.player.y-cy-20))

        if g.is_caught: 
            caught_txt = huge_font.render("GAME OVER", True, (255,0,0))
            canvas.blit(caught_txt, (RES[0]//2 - caught_txt.get_width()//2, 120))
            retry_txt = font.render("PULSA CUALQUIER TECLA PARA REINTENTAR", True, (255,255,255))
            canvas.blit(retry_txt, (RES[0]//2 - retry_txt.get_width()//2, 160))

        shake = (random.randint(-g.shake_amt, g.shake_amt), random.randint(-g.shake_amt, g.shake_amt)) if g.shake_amt > 0 else (0,0)
        if g.shake_amt > 0: g.shake_amt -= 1
        screen.blit(pygame.transform.scale(canvas, WIN_SIZE), shake)
        pygame.display.flip()
        clock.tick(FPS)

if __name__ == "__main__":
    main()