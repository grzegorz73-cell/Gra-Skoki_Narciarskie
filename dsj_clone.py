import math
import random
import sys
import pygame

WIN_WIDTH, WIN_HEIGHT = 1150, 720
VIRT_WIDTH, VIRT_HEIGHT = 320, 200
FPS = 60

# Kolory w klimacie DSJ 2.1 (320x200)
SKY_TOP = (56, 124, 208)
SKY_MID = (128, 188, 240)
SKY_LOW = (206, 232, 250)

CLOUD_COLOR = (242, 248, 255)
FAR_MTN_1 = (128, 158, 198)
FAR_MTN_2 = (96, 130, 172)
NEAR_MTN = (68, 104, 144)
TREE_DARK = (32, 72, 58)
TREE_LIGHT = (48, 96, 74)

SNOW_BRIGHT = (248, 251, 255)
SNOW_TRACK_GROOM = (224, 236, 248)
SNOW_BAND_1 = (204, 220, 238)
SNOW_BAND_2 = (182, 202, 224)
SNOW_DEEP = (156, 178, 204)
OUTLINE_DARK = (46, 58, 76)

K_COLOR = (220, 36, 36)
HS_COLOR = (24, 98, 196)
UI_BG = (238, 244, 250)
UI_BORDER = (48, 64, 88)
TEXT_INK = (18, 26, 38)

SUIT_BLUE = (24, 72, 184)
SUIT_RED = (228, 56, 44)
SKI_GOLD = (242, 154, 18)
FACE_TONE = (236, 186, 144)


class SkiJumpHill:
    """Profil skoczni: rozbieg -> próg -> zeskok -> wybieg -> łagodny spadek poza kadr."""

    def __init__(
        self,
        name: str,
        k_point: float,
        hs_point: float,
        inrun_drop: float,
        takeoff_deg: float,
        slope_a: float,
        slope_b: float,
        slope_c: float,
        scale: float,
        pts_per_m: float,
    ):
        self.name = name
        self.k_point = k_point
        self.hs_point = hs_point
        self.scale = scale
        self.pts_per_m = pts_per_m

        self.inrun_start_x = -(k_point * 0.72)
        self.inrun_start_y = -inrun_drop
        self.takeoff_x = 0.0
        self.takeoff_y = 0.0
        self.takeoff_angle = math.radians(takeoff_deg)

        self.slope_a = slope_a
        self.slope_b = slope_b
        self.slope_c = slope_c

        self.max_landing_dx = hs_point * 1.45
        self.flat_y = self._landing_raw(self.max_landing_dx)
        self.out_end_x = self.max_landing_dx + 55.0
        self.tail_extend_x = max(140.0, hs_point * 1.1)
        self.tail_slope = math.tan(math.radians(7.0))  # łagodny kąt ok. 7 stopni w dół

    def _landing_raw(self, dx: float) -> float:
        return self.slope_a * dx - self.slope_b * (dx**2) + self.slope_c * (dx**3)

    def get_ground_y(self, x: float) -> float:
        if x <= self.takeoff_x:
            span = self.takeoff_x - self.inrun_start_x
            t = max(0.0, min(1.0, (x - self.inrun_start_x) / span))
            h00 = 2 * t**3 - 3 * t**2 + 1
            h10 = t**3 - 2 * t**2 + t
            h01 = -2 * t**3 + 3 * t**2
            h11 = t**3 - t**2
            m0 = 0.22 * (span / 85.0)
            m1 = math.tan(self.takeoff_angle) * span
            return (
                h00 * self.inrun_start_y
                + h10 * m0
                + h01 * self.takeoff_y
                + h11 * m1
            )

        dx = max(0.0, x - self.takeoff_x)
        if dx < self.max_landing_dx:
            return self._landing_raw(dx)
        return self.flat_y

    def get_slope_angle(self, x: float) -> float:
        eps = 0.25
        y1 = self.get_ground_y(x - eps)
        y2 = self.get_ground_y(x + eps)
        return math.atan2(y2 - y1, 2 * eps)

    def x_for_distance(self, target_m: float) -> float:
        lo, hi = 1.0, self.max_landing_dx
        for _ in range(28):
            mid = 0.5 * (lo + hi)
            dist = math.hypot(mid, self.get_ground_y(mid)) * 1.05
            if dist < target_m:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)


def build_hills() -> list[SkiJumpHill]:
    return [
        SkiJumpHill(
            "K-90 (Normalna)",
            90.0,
            100.0,
            35.0,
            -10.0,
            0.56,
            0.0017,
            0.0000024,
            2.6,
            2.0,
        ),
        SkiJumpHill(
            "K-120 (Duża)",
            120.0,
            134.0,
            45.0,
            -10.5,
            0.59,
            0.00135,
            0.0000015,
            2.15,
            1.8,
        ),
        SkiJumpHill(
            "K-200 (Mamut)",
            200.0,
            225.0,
            72.0,
            -11.2,
            0.66,
            0.00088,
            0.00000055,
            1.45,
            1.2,
        ),
    ]


class Jumper:
    def __init__(self, hill: SkiJumpHill):
        self.hill = hill
        self.reset()

    def set_hill(self, hill: SkiJumpHill):
        self.hill = hill
        self.reset()

    def reset(self):
        self.x = self.hill.inrun_start_x + 4.0
        self.y = self.hill.get_ground_y(self.x)
        self.vx = 0.0
        self.vy = 0.0
        self.speed = 4.0
        self.state = "inrun"  # 'inrun', 'flight', 'outrun', 'summary'
        self.pitch = self.hill.get_slope_angle(self.x)
        self.distance = 0.0
        self.style = 0.0
        self.dist_pts = 0.0
        self.total_pts = 0.0
        self.takeoff_x = 0.0
        self.takeoff_y = 0.0
        self.outrun_t = 0.0
        self.landed_clean = False

    def _score(self):
        self.dist_pts = max(0.0, 60.0 + (self.distance - self.hill.k_point) * self.hill.pts_per_m)
        self.total_pts = round(self.dist_pts + self.style, 1)

    def update(
        self,
        dt: float,
        wind_x: float,
        mouse_norm_y: float,
        action_held: bool,
        skip_outrun: bool,
    ):
        if self.state == "inrun":
            slope = self.hill.get_slope_angle(self.x)
            accel = 9.81 * math.sin(slope) - 0.013 * (self.speed**1.6) + wind_x * 0.12
            self.speed = max(0.0, self.speed + accel * dt)
            self.x += self.speed * math.cos(slope) * dt
            self.y = self.hill.get_ground_y(self.x)
            self.pitch = slope

            if action_held and -4.5 <= self.x <= 0.5:
                self.state = "flight"
                self.takeoff_x = self.x
                self.takeoff_y = self.y
                self.vx = self.speed * math.cos(slope)
                self.vy = self.speed * math.sin(slope) - 2.5
                self.pitch = slope - 0.15
            elif self.x > 0.2:
                self.state = "flight"
                self.takeoff_x = self.x
                self.takeoff_y = self.y
                self.vx = self.speed * math.cos(slope)
                self.vy = self.speed * math.sin(slope)

        elif self.state == "flight":
            target_pitch = (mouse_norm_y - 0.5) * 1.35 + 0.15
            self.pitch += (target_pitch - self.pitch) * min(1.0, dt * 9.0)

            rel_vx = self.vx - wind_x
            rel_vy = self.vy
            air_spd = math.hypot(rel_vx, rel_vy)
            flight_ang = math.atan2(rel_vy, rel_vx)
            aoa = flight_ang - self.pitch

            lift_c = 0.028 * math.sin(2.0 * max(-0.5, min(1.1, aoa + 0.25)))
            drag_c = 0.0022 + 0.0085 * (aoa**2)

            lift_f = lift_c * (air_spd**2)
            drag_f = drag_c * (air_spd**2)

            if air_spd > 0.01:
                ux, uy = rel_vx / air_spd, rel_vy / air_spd
            else:
                ux, uy = 1.0, 0.0

            lx, ly = uy, -ux
            ax = -drag_f * ux + lift_f * lx
            ay = 9.81 - drag_f * uy + lift_f * ly

            self.vx += ax * dt
            self.vy += ay * dt
            self.x += self.vx * dt
            self.y += self.vy * dt

            gy = self.hill.get_ground_y(self.x)
            if self.y >= gy:
                self.y = gy
                slope = self.hill.get_slope_angle(self.x)
                ang_diff = abs(self.pitch - slope)
                v_down = self.vy

                raw_d = math.hypot(self.x - self.takeoff_x, self.y - self.takeoff_y)
                self.distance = max(0.0, raw_d * 1.05)

                if action_held and ang_diff < 0.36 and v_down < 25.0:
                    self.landed_clean = True
                    pen = ang_diff * 18.0 + max(0.0, (v_down - 16.0) * 0.4)
                    self.style = round(max(5.0, min(20.0, 20.0 - pen)), 1)
                    self.speed = max(4.0, math.hypot(self.vx, self.vy) * 0.55)
                else:
                    self.landed_clean = False
                    self.style = round(max(2.0, 8.0 - ang_diff * 10.0), 1)
                    self.speed = max(2.0, math.hypot(self.vx, self.vy) * 0.28)

                self._score()
                self.pitch = slope
                self.state = "outrun"
                self.outrun_t = 0.0

        elif self.state == "outrun":
            self.outrun_t += dt
            slope = self.hill.get_slope_angle(self.x)
            friction = 4.2 if self.landed_clean else 9.5
            accel = 9.81 * math.sin(slope) - friction
            self.speed = max(0.0, self.speed + accel * dt)

            max_x = self.hill.out_end_x - 3.0
            if self.x < max_x and self.speed > 0.15:
                self.x = min(max_x, self.x + self.speed * math.cos(slope) * dt)
                self.y = self.hill.get_ground_y(self.x)
                self.pitch = slope
            else:
                self.speed = 0.0
                self.y = self.hill.get_ground_y(self.x)
                self.pitch = slope

            if skip_outrun or (self.speed == 0.0 and self.outrun_t > 0.55) or self.outrun_t > 3.2:
                self.speed = 0.0
                self.state = "summary"


def mix_rgb(c1, c2, t: float):
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def to_virt(wx: float, wy: float, cam_x: float, cam_y: float, scale: float):
    sx = int((wx - cam_x) * scale + VIRT_WIDTH * 0.34)
    sy = int((wy - cam_y) * scale + VIRT_HEIGHT * 0.44)
    return sx, sy


def draw_parallax_bg(surf: pygame.Surface, cam_x: float, wind: float, t_sec: float):
    for y in range(VIRT_HEIGHT):
        ratio = y / VIRT_HEIGHT
        if ratio < 0.5:
            col = mix_rgb(SKY_TOP, SKY_MID, ratio / 0.5)
        else:
            col = mix_rgb(SKY_MID, SKY_LOW, (ratio - 0.5) / 0.5)
        pygame.draw.line(surf, col, (0, y), (VIRT_WIDTH, y))

    cloud_drift = t_sec * (4.0 + wind * 2.5) - cam_x * 0.12
    for i in range(5):
        cx = int(((i * 85 + cloud_drift) % (VIRT_WIDTH + 90)) - 45)
        cy = 18 + (i % 3) * 11
        pygame.draw.ellipse(surf, CLOUD_COLOR, (cx, cy, 38, 8))
        pygame.draw.ellipse(surf, CLOUD_COLOR, (cx + 10, cy - 4, 22, 8))

    pts_far1 = [(0, VIRT_HEIGHT)]
    for sx in range(0, VIRT_WIDTH + 16, 16):
        wx = sx + cam_x * 0.22
        h = 74 + 14 * math.sin(wx * 0.014) + 7 * math.cos(wx * 0.031)
        pts_far1.append((sx, int(h)))
    pts_far1.append((VIRT_WIDTH, VIRT_HEIGHT))
    pygame.draw.polygon(surf, FAR_MTN_1, pts_far1)

    pts_far2 = [(0, VIRT_HEIGHT)]
    for sx in range(0, VIRT_WIDTH + 14, 14):
        wx = sx + cam_x * 0.42
        h = 90 + 12 * math.sin(wx * 0.022 + 1.5) + 6 * math.cos(wx * 0.047)
        pts_far2.append((sx, int(h)))
    pts_far2.append((VIRT_WIDTH, VIRT_HEIGHT))
    pygame.draw.polygon(surf, FAR_MTN_2, pts_far2)

    pts_near = [(0, VIRT_HEIGHT)]
    pts_trees = [(0, VIRT_HEIGHT)]
    for sx in range(0, VIRT_WIDTH + 10, 10):
        wx = sx + cam_x * 0.72
        h = 106 + 10 * math.sin(wx * 0.032 + 0.7) + 5 * math.cos(wx * 0.075)
        pts_near.append((sx, int(h)))
        pts_trees.append((sx, int(h + 9 + 3 * math.sin(wx * 0.24))))
    pts_near.append((VIRT_WIDTH, VIRT_HEIGHT))
    pts_trees.append((VIRT_WIDTH, VIRT_HEIGHT))
    pygame.draw.polygon(surf, NEAR_MTN, pts_near)
    pygame.draw.polygon(surf, TREE_DARK, pts_trees)

    for sx in range(4, VIRT_WIDTH, 12):
        wx = sx + cam_x * 0.72
        ty = int(115 + 10 * math.sin(wx * 0.032 + 0.7) + 3 * math.sin(wx * 0.24))
        pygame.draw.rect(surf, TREE_LIGHT, (sx, ty, 5, 3))


def draw_hill_retro(
    surf: pygame.Surface,
    hill: SkiJumpHill,
    cam_x: float,
    cam_y: float,
    font: pygame.font.Font,
):
    top_pts = []
    groom_pts = []
    body_pts = []

    step = max(1.5, hill.hs_point / 80.0)
    start_x = hill.inrun_start_x - 8.0
    end_x = hill.out_end_x

    x = start_x
    while x <= end_x:
        y = hill.get_ground_y(x)
        sx, sy = to_virt(x, y, cam_x, cam_y, hill.scale)
        top_pts.append((sx, sy))
        groom_pts.append((sx, sy + 3))
        body_pts.append((sx, sy))
        x += step

    # Łagodne zejście bryły śniegu pod lekkim kątem dalej za wybieg aż poza okienko
    end_y = hill.get_ground_y(end_x)
    tail_pts = []
    tail_steps = 12
    for i in range(1, tail_steps + 1):
        frac = i / tail_steps
        wx = end_x + hill.tail_extend_x * frac
        # Płynne przejście od poziomu (0) do łagodnego spadku tail_slope
        smooth_frac = frac * frac * (3.0 - 2.0 * frac)
        wy = end_y + (wx - end_x) * hill.tail_slope * smooth_frac
        tail_pts.append((wx, wy))
        sx, sy = to_virt(wx, wy, cam_x, cam_y, hill.scale)
        body_pts.append((sx, sy))

    first_sx, _ = to_virt(start_x, 0, cam_x, cam_y, hill.scale)
    last_wx, last_wy = tail_pts[-1]
    last_sx, last_sy = to_virt(last_wx, last_wy, cam_x, cam_y, hill.scale)
    right_x = max(VIRT_WIDTH + 80, last_sx + 60)
    bottom_y = max(VIRT_HEIGHT + 120, last_sy + 140)

    body_pts.append((right_x, last_sy))
    body_pts.append((right_x, bottom_y))
    body_pts.append((first_sx, bottom_y))

    if len(body_pts) >= 3:
        pygame.draw.polygon(surf, SNOW_BRIGHT, body_pts)

    # Pasma cieniowania śniegu schodzące razem z łagodnym spadkiem
    band_specs = [(4, SNOW_BAND_1), (9, SNOW_BAND_2), (16, SNOW_DEEP)]
    for offset_px, col in band_specs:
        b_poly = [(px, py + offset_px) for px, py in top_pts]
        for wx, wy in tail_pts:
            sx, sy = to_virt(wx, wy, cam_x, cam_y, hill.scale)
            b_poly.append((sx, sy + offset_px))
        b_poly.append((right_x, last_sy + offset_px))
        b_poly.append((right_x, bottom_y))
        b_poly.append((first_sx, bottom_y))
        if len(b_poly) >= 3:
            pygame.draw.polygon(surf, col, b_poly)

    if len(groom_pts) >= 2:
        pygame.draw.lines(surf, SNOW_TRACK_GROOM, False, groom_pts, 3)

    if len(top_pts) >= 2:
        pygame.draw.lines(surf, OUTLINE_DARK, False, top_pts, 2)

    tail_screen = [to_virt(wx, wy, cam_x, cam_y, hill.scale) for wx, wy in tail_pts]
    if len(top_pts) >= 1 and len(tail_screen) >= 1:
        pygame.draw.lines(surf, OUTLINE_DARK, False, [top_pts[-1]] + tail_screen, 2)

    # Belka startowa
    bx, by = to_virt(
        hill.inrun_start_x + 2.0,
        hill.get_ground_y(hill.inrun_start_x + 2.0),
        cam_x,
        cam_y,
        hill.scale,
    )
    pygame.draw.line(surf, OUTLINE_DARK, (bx, by - 9), (bx, by), 2)
    pygame.draw.line(surf, SUIT_RED, (bx - 3, by - 9), (bx + 4, by - 9), 2)

    # Punkt K i HS
    kx = hill.x_for_distance(hill.k_point)
    ky = hill.get_ground_y(kx)
    ksx, ksy = to_virt(kx, ky, cam_x, cam_y, hill.scale)
    pygame.draw.line(surf, K_COLOR, (ksx, ksy - 12), (ksx, ksy + 3), 2)
    pygame.draw.polygon(surf, K_COLOR, [(ksx, ksy - 12), (ksx + 6, ksy - 10), (ksx, ksy - 8)])
    surf.blit(font.render(f"K{int(hill.k_point)}", True, K_COLOR), (ksx - 8, ksy - 21))

    hsx_w = hill.x_for_distance(hill.hs_point)
    hsy_w = hill.get_ground_y(hsx_w)
    hsx, hsy = to_virt(hsx_w, hsy_w, cam_x, cam_y, hill.scale)
    pygame.draw.line(surf, HS_COLOR, (hsx, hsy - 9), (hsx, hsy + 2), 1)
    surf.blit(font.render(f"HS{int(hill.hs_point)}", True, HS_COLOR), (hsx - 10, hsy - 18))


def draw_jumper_retro(surf: pygame.Surface, jumper: Jumper, cam_x: float, cam_y: float):
    sx, sy = to_virt(jumper.x, jumper.y, cam_x, cam_y, jumper.hill.scale)

    cos_p = math.cos(jumper.pitch)
    sin_p = math.sin(jumper.pitch)
    ski_len = 8.5

    p_tail = (sx - cos_p * ski_len, sy - sin_p * ski_len)
    p_tip = (sx + cos_p * ski_len, sy + sin_p * ski_len)
    p_tip_up = (
        p_tip[0] + math.cos(jumper.pitch - 0.25) * 2.0,
        p_tip[1] + math.sin(jumper.pitch - 0.25) * 2.0,
    )
    pygame.draw.line(surf, SKI_GOLD, p_tail, p_tip, 2)
    pygame.draw.line(surf, SKI_GOLD, p_tip, p_tip_up, 2)

    if jumper.state == "outrun" and not jumper.landed_clean:
        ang = jumper.pitch + 1.05
    elif jumper.state == "flight":
        ang = jumper.pitch - 0.30
    else:
        ang = jumper.pitch - 0.55

    hip = (sx - cos_p, sy - sin_p - 1.5)
    shoulder = (hip[0] + math.cos(ang) * 5.0, hip[1] + math.sin(ang) * 5.0)
    head = (shoulder[0] + math.cos(ang - 0.15) * 2.8, shoulder[1] + math.sin(ang - 0.15) * 2.8)

    pygame.draw.line(surf, SUIT_BLUE, hip, shoulder, 3)
    pygame.draw.line(
        surf,
        SUIT_RED,
        shoulder,
        (shoulder[0] + math.cos(ang + 0.2) * 3.0, shoulder[1] + math.sin(ang + 0.2) * 3.0),
        2,
    )
    pygame.draw.circle(surf, FACE_TONE, (int(head[0]), int(head[1])), 2)


def draw_wind_box(surf: pygame.Surface, wind: float, font: pygame.font.Font):
    box = pygame.Rect(VIRT_WIDTH - 86, 6, 80, 24)
    pygame.draw.rect(surf, UI_BG, box)
    pygame.draw.rect(surf, UI_BORDER, box, 1)

    surf.blit(font.render(f"W {abs(wind):.1f}m/s", True, TEXT_INK), (box.x + 6, box.y + 3))
    mid_x = box.centerx
    bar_y = box.y + 18
    pygame.draw.line(surf, (150, 165, 185), (box.x + 8, bar_y), (box.right - 8, bar_y), 1)

    if abs(wind) >= 0.1:
        d = -1 if wind < 0 else 1
        ln = int(min(26.0, abs(wind) * 10.0))
        ex = mid_x + d * ln
        col = (22, 130, 62) if wind < 0 else K_COLOR
        pygame.draw.line(surf, col, (mid_x, bar_y), (ex, bar_y), 2)
        pygame.draw.polygon(surf, col, [(ex, bar_y), (ex - d * 3, bar_y - 2), (ex - d * 3, bar_y + 2)])


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIN_WIDTH, WIN_HEIGHT))
    pygame.display.set_caption("DSJ 2.1 Retro (320x200) — Debian / Pygame")
    virt = pygame.Surface((VIRT_WIDTH, VIRT_HEIGHT))
    clock = pygame.time.Clock()

    font_sm = pygame.font.SysFont("dejavusans", 8, bold=True)
    font_md = pygame.font.SysFont("dejavusans", 9, bold=True)
    font_lg = pygame.font.SysFont("dejavusans", 11, bold=True)

    hills = build_hills()
    hill_idx = 0
    jumper = Jumper(hills[hill_idx])

    wind = round(random.uniform(-2.5, 2.5), 1)
    best_dist = {h.name: 0.0 for h in hills}
    elapsed = 0.0

    def select_hill(idx: int):
        nonlocal hill_idx, wind
        hill_idx = idx % len(hills)
        jumper.set_hill(hills[hill_idx])
        wind = round(random.uniform(-2.5, 2.5), 1)

    while True:
        dt = min(0.05, clock.tick(FPS) / 1000.0)
        elapsed += dt

        skip_outrun = False
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    pygame.quit()
                    sys.exit()
                elif ev.key in (pygame.K_SPACE, pygame.K_RETURN):
                    if jumper.state == "outrun":
                        skip_outrun = True
                    elif jumper.state == "summary":
                        jumper.reset()
                        wind = round(random.uniform(-2.5, 2.5), 1)
                elif ev.key == pygame.K_r:
                    jumper.reset()
                    wind = round(random.uniform(-2.5, 2.5), 1)
                elif ev.key == pygame.K_1:
                    select_hill(0)
                elif ev.key == pygame.K_2:
                    select_hill(1)
                elif ev.key == pygame.K_3:
                    select_hill(2)
                elif ev.key == pygame.K_h:
                    select_hill(hill_idx + 1)
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                if jumper.state == "outrun":
                    skip_outrun = True

        keys = pygame.key.get_pressed()
        m_btns = pygame.mouse.get_pressed()
        action_held = bool(keys[pygame.K_SPACE] or m_btns[0])

        _, my = pygame.mouse.get_pos()
        mouse_norm_y = max(0.0, min(1.0, my / WIN_HEIGHT))

        jumper.update(dt, wind, mouse_norm_y, action_held, skip_outrun)

        cur_hill = hills[hill_idx]
        if jumper.state in ("outrun", "summary") and jumper.distance > best_dist[cur_hill.name]:
            best_dist[cur_hill.name] = jumper.distance

        cam_x = jumper.x + 8.0
        cam_y = jumper.y - 4.0

        draw_parallax_bg(virt, cam_x, wind, elapsed)
        draw_hill_retro(virt, cur_hill, cam_x, cam_y, font_sm)
        draw_jumper_retro(virt, jumper, cam_x, cam_y)
        draw_wind_box(virt, wind, font_sm)

        spd_kmh = (
            jumper.speed * 3.6
            if jumper.state in ("inrun", "outrun", "summary")
            else math.hypot(jumper.vx, jumper.vy) * 3.6
        )

        hud = pygame.Rect(6, 6, 122, 39)
        pygame.draw.rect(virt, UI_BG, hud)
        pygame.draw.rect(virt, UI_BORDER, hud, 1)
        virt.blit(font_sm.render(cur_hill.name, True, TEXT_INK), (10, 9))
        virt.blit(font_sm.render(f"Predkosc: {spd_kmh:5.1f} km/h", True, TEXT_INK), (10, 20))
        virt.blit(font_sm.render(f"Rekord:   {best_dist[cur_hill.name]:5.1f} m", True, TEXT_INK), (10, 31))

        if jumper.state == "outrun":
            virt.blit(font_sm.render("Hamowanie... [SPACJA/ENTER]", True, TEXT_INK), (6, 50))

        pygame.draw.rect(virt, UI_BG, (0, VIRT_HEIGHT - 12, VIRT_WIDTH, 12))
        pygame.draw.line(virt, UI_BORDER, (0, VIRT_HEIGHT - 12), (VIRT_WIDTH, VIRT_HEIGHT - 12), 1)
        virt.blit(
            font_sm.render("[1-3/H] Skocznia  [SPACJA/LPM] Skok/Lad  [MYSZ] Lot  [R] Nowy", True, TEXT_INK),
            (4, VIRT_HEIGHT - 10),
        )

        if jumper.state == "summary":
            box = pygame.Rect(42, 34, 236, 98)
            pygame.draw.rect(virt, UI_BG, box)
            pygame.draw.rect(virt, UI_BORDER, box, 2)

            st_txt = "UDANY SKOK!" if jumper.landed_clean else "UPADEK!"
            st_col = (20, 125, 48) if jumper.landed_clean else K_COLOR
            virt.blit(font_lg.render(f"{st_txt} - {cur_hill.name}", True, st_col), (box.x + 8, box.y + 6))
            virt.blit(
                font_md.render(f"Odleglosc: {jumper.distance:.1f} m ({jumper.dist_pts:.1f} pkt)", True, TEXT_INK),
                (box.x + 8, box.y + 24),
            )
            virt.blit(
                font_md.render(f"Styl: {jumper.style:.1f} / 20.0 pkt", True, TEXT_INK),
                (box.x + 8, box.y + 40),
            )
            virt.blit(
                font_lg.render(f"Nota laczna: {jumper.total_pts:.1f} pkt", True, SUIT_BLUE),
                (box.x + 8, box.y + 58),
            )
            virt.blit(
                font_sm.render("[R] / [SPACJA] / [ENTER] - kolejny skok", True, (75, 90, 110)),
                (box.x + 8, box.y + 80),
            )

        pygame.transform.scale(virt, (WIN_WIDTH, WIN_HEIGHT), screen)
        pygame.display.flip()


if __name__ == "__main__":
    main()
