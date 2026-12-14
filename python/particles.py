"""3D particle geometry and atmospheric/firework systems matching the luminous reference."""

from __future__ import annotations

import math
import random
from typing import List, Tuple

from themes import RGB, Theme

TAU = math.tau

# Particle kind constants (integers for tight inner-loop speed)
KIND_CONE_DOT = 0       # 1x1 crisp emerald micro-particle
KIND_CONE_GLOW = 1      # 3x3 soft emerald glow particle
KIND_SPARKLE = 2        # 5x5 jewel-colored micro-star inside cone
KIND_RIBBON_BEAD = 3    # 5x5 golden-white spiral ribbon bead
KIND_RIBBON_DUST = 4    # 1x1 trailing stardust along spiral
KIND_FLOOR_RING = 5     # 11x11 soft misty emerald ring stamp


def lerp_rgb(a: RGB, b: RGB, t: float) -> RGB:
    if t <= 0.0:
        return a
    if t >= 1.0:
        return b
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


def scale_rgb(c: RGB, factor: float) -> RGB:
    return (
        min(255, max(0, int(c[0] * factor))),
        min(255, max(0, int(c[1] * factor))),
        min(255, max(0, int(c[2] * factor))),
    )


class Particle:
    """Lightweight 3D particle slot."""

    __slots__ = ("x", "y", "z", "r", "g", "b", "kind", "phase", "freq")

    def __init__(
        self,
        x: float,
        y: float,
        z: float,
        color: RGB,
        kind: int,
        phase: float = 0.0,
        freq: float = 2.0,
    ) -> None:
        self.x = x
        self.y = y
        self.z = z
        self.r = color[0]
        self.g = color[1]
        self.b = color[2]
        self.kind = kind
        self.phase = phase
        self.freq = freq


def build_tree_particles(theme: Theme, seed: int = 2026) -> List[Particle]:
    """Generates an airy glowing emerald cone, golden-white spiral, sparkles, and misty floor ring."""
    rng = random.Random(seed)
    particles: List[Particle] = []

    tree_height = 402.0
    base_y = 8.0
    base_radius = 152.0
    floor_y = -6.0

    # 1. Translucent emerald-jade particle cone (~3,100 micro-particles)
    for i in range(3100):
        # Slightly higher density toward mid/upper cone so spire glows naturally
        h_norm = 1.0 - (rng.random() ** 1.42)
        h_norm = max(0.0, min(0.995, h_norm))
        r_cone = base_radius * ((1.0 - h_norm) ** 0.94)

        theta = rng.uniform(0.0, TAU)
        # Keep bottom core hollowed out above the floor ring, fuller luminous core higher up
        if h_norm < 0.18 and rng.random() < 0.78:
            r_frac = rng.uniform(0.56, 1.02)
        elif rng.random() < 0.58:
            r_frac = rng.uniform(0.68, 1.02)
        else:
            r_frac = rng.uniform(0.06, 0.72)

        # Subtle organic branch-like radial ripple
        ripple = 1.0 + 0.055 * math.sin(6.0 * theta + h_norm * 18.0)
        rad = r_cone * r_frac * ripple
        y = base_y + h_norm * tree_height + rng.uniform(-2.5, 2.5)

        x = math.cos(theta) * rad
        z = math.sin(theta) * rad

        # Brighter near top/outer silhouette, lush emerald glow throughout
        t_col = min(1.0, max(0.0, 0.36 * h_norm + 0.52 * r_frac + rng.uniform(-0.12, 0.22)))
        if t_col < 0.42:
            col = lerp_rgb(theme.cone_deep, theme.cone_mid, t_col / 0.42)
        else:
            col = lerp_rgb(theme.cone_mid, theme.cone_bright, (t_col - 0.42) / 0.58)

        # Every 4th particle gets a soft 3x3 glow to build volumetric emerald mist
        kind = KIND_CONE_GLOW if (i % 4 == 0) else KIND_CONE_DOT
        if kind == KIND_CONE_GLOW:
            col = scale_rgb(col, 0.52)
        else:
            col = scale_rgb(col, rng.uniform(0.75, 1.35))

        particles.append(
            Particle(
                x=x,
                y=y,
                z=z,
                color=col,
                kind=kind,
                phase=rng.uniform(0.0, TAU),
                freq=rng.uniform(1.6, 3.8),
            )
        )

    # 2. Tiny jewel-colored micro-sparkles scattered through the cone (~110 lights)
    for i in range(110):
        h_norm = rng.uniform(0.06, 0.90)
        r_cone = base_radius * ((1.0 - h_norm) ** 0.94)
        theta = i * 2.399963 + rng.uniform(-0.25, 0.25)
        rad = r_cone * rng.uniform(0.65, 1.01)
        y = base_y + h_norm * tree_height
        col = theme.sparkle_palette[i % len(theme.sparkle_palette)]
        particles.append(
            Particle(
                x=math.cos(theta) * rad,
                y=y,
                z=math.sin(theta) * rad,
                color=col,
                kind=KIND_SPARKLE,
                phase=rng.uniform(0.0, TAU),
                freq=rng.uniform(2.5, 5.2),
            )
        )

    # 3. Iconic continuous golden-white spiral ribbon (arc-length sampled so lower turns stay continuous!)
    turns = 6.5
    spiral_start_angle = 0.72  # sweeps gracefully across front at base
    # Sample dense curve and pick points at constant ~3.0-unit 3D arc-length spacing
    raw_pts: List[Tuple[float, float, float, float]] = []
    steps = 2600
    for i in range(steps):
        h_norm = (i / (steps - 1)) * 0.992
        r_cone = base_radius * ((1.0 - h_norm) ** 0.94)
        r_spiral = r_cone * 1.11 + 28.0 * math.exp(-h_norm * 5.2)
        theta = spiral_start_angle + h_norm * turns * TAU
        y = base_y - 2.0 + h_norm * (tree_height + 4.0)
        raw_pts.append((math.cos(theta) * r_spiral, y, math.sin(theta) * r_spiral, h_norm))

    arc_acc = 0.0
    spacing = 4.2
    next_emit = 0.0
    prev = raw_pts[0]
    for pt in raw_pts:
        arc_acc += math.dist(prev[:3], pt[:3])
        prev = pt
        if arc_acc >= next_emit:
            next_emit += spacing
            h_norm = pt[3]
            col = lerp_rgb(theme.ribbon_halo, theme.ribbon_core, 0.45 + 0.48 * (h_norm ** 0.7))
            particles.append(
                Particle(
                    x=pt[0],
                    y=pt[1],
                    z=pt[2],
                    color=col,
                    kind=KIND_RIBBON_BEAD,
                    phase=h_norm * 18.0,
                    freq=3.8,
                )
            )

    # Fine stardust trailing along the golden spiral ribbon (extra rich at bottom flare)
    for i in range(280):
        h_norm = (rng.random() ** 1.35) * 0.985
        r_cone = base_radius * ((1.0 - h_norm) ** 0.94)
        r_spiral = r_cone * 1.11 + 28.0 * math.exp(-h_norm * 5.2)
        theta = spiral_start_angle + h_norm * turns * TAU + rng.gauss(0.0, 0.05)
        r_jitter = r_spiral + rng.gauss(0.0, 4.0)
        y = base_y - 2.0 + h_norm * (tree_height + 4.0) + rng.gauss(0.0, 3.2)

        col = lerp_rgb(theme.ribbon_halo, theme.ribbon_core, rng.uniform(0.3, 0.98))
        col = scale_rgb(col, rng.uniform(0.75, 1.25))
        particles.append(
            Particle(
                x=math.cos(theta) * r_jitter,
                y=y,
                z=math.sin(theta) * r_jitter,
                color=col,
                kind=KIND_RIBBON_DUST,
                phase=rng.uniform(0.0, TAU),
                freq=rng.uniform(2.5, 5.5),
            )
        )

    # 4. Smooth misty emerald floor halo ring beneath the base (~160 evenly spaced stamps)
    ring_count = 160
    for i in range(ring_count):
        theta = (i / ring_count) * TAU
        rad = 172.0 + rng.uniform(-1.2, 1.2)
        y = floor_y
        particles.append(
            Particle(
                x=math.cos(theta) * rad,
                y=y,
                z=math.sin(theta) * rad,
                color=theme.ring_color,
                kind=KIND_FLOOR_RING,
                phase=theta * 2.0,
                freq=1.6,
            )
        )

    return particles


class Starfield:
    """Deep-space background stardust with static + gently twinkling pinprick stars."""

    def __init__(self, width: int, height: int, seed: int = 1234) -> None:
        rng = random.Random(seed)
        # Static faint stars: (x, y, brightness 0.08..0.55)
        self.static: List[Tuple[int, int, float]] = [
            (
                rng.randint(2, width - 3),
                rng.randint(2, height - 3),
                (rng.random() ** 2.1) * 0.55 + 0.06,
            )
            for _ in range(380)
        ]
        # Twinkling stars: (x, y, base_b, phase, freq)
        self.twinkling: List[Tuple[int, int, float, float, float]] = [
            (
                rng.randint(2, width - 3),
                rng.randint(2, height - 3),
                rng.uniform(0.25, 0.85),
                rng.uniform(0.0, TAU),
                rng.uniform(1.2, 3.6),
            )
            for _ in range(115)
        ]


class FireworkSystem:
    """Additive 3D firework bursts triggered on click or Spacebar."""

    def __init__(self) -> None:
        # [x, y, z, vx, vy, vz, life, max_life, r, g, b]
        self.sparks: List[List[float]] = []
        self._rng = random.Random()

    def spawn(self, x: float, y: float, z: float, theme: Theme, count: int = 60) -> None:
        if len(self.sparks) > 260:
            self.sparks = self.sparks[-180:]
        palette = theme.firework_palette
        for _ in range(count):
            theta = self._rng.uniform(0.0, TAU)
            cos_phi = self._rng.uniform(-1.0, 1.0)
            sin_phi = math.sqrt(max(0.0, 1.0 - cos_phi * cos_phi))
            speed = self._rng.uniform(70.0, 210.0)
            vx = sin_phi * math.cos(theta) * speed
            vy = cos_phi * speed + 35.0
            vz = sin_phi * math.sin(theta) * speed
            max_life = self._rng.uniform(1.0, 1.75)
            col = self._rng.choice(palette)
            self.sparks.append(
                [x, y, z, vx, vy, vz, max_life, max_life, float(col[0]), float(col[1]), float(col[2])]
            )

    def update(self, dt: float) -> None:
        if not self.sparks:
            return
        drag = math.exp(-1.7 * dt)
        alive: List[List[float]] = []
        for s in self.sparks:
            s[6] -= dt
            if s[6] <= 0.0:
                continue
            s[3] *= drag
            s[4] = s[4] * drag - 125.0 * dt
            s[5] *= drag
            s[0] += s[3] * dt
            s[1] += s[4] * dt
            s[2] += s[5] * dt
            alive.append(s)
        self.sparks = alive
