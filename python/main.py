"""Additive-blended 3D Particle Christmas Tree matching a luminous emerald & gold aesthetic."""

from __future__ import annotations

import argparse
import math
import struct
import time
import tkinter as tk
import zlib
from typing import List, Optional, Tuple

from particles import (
    KIND_CONE_DOT,
    KIND_CONE_GLOW,
    KIND_FLOOR_RING,
    KIND_RIBBON_BEAD,
    KIND_RIBBON_DUST,
    KIND_SPARKLE,
    FireworkSystem,
    Particle,
    Starfield,
    build_tree_particles,
)
from themes import RGB, THEMES, Theme

FB_W = 760
FB_H = 820
FOV = 640.0
CAMERA_DIST = 515.0
TREE_CENTER_Y = 202.0


def build_gaussian_kernel(radius: int, sigma: float, gain: float) -> List[Tuple[int, float]]:
    """Precomputes (pixel_offset, weight) pairs for fast additive splatting."""
    kernel: List[Tuple[int, float]] = []
    two_s2 = 2.0 * sigma * sigma
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            d2 = dx * dx + dy * dy
            w = math.exp(-d2 / two_s2) * gain
            if w > 0.012:
                kernel.append((dy * FB_W + dx, w))
    return kernel


def build_star_bloom(theme: Theme, radius: int = 86) -> List[Tuple[int, int, int, int, int]]:
    """Precomputes radial Gaussian bloom + subtle diffraction cross for the apex star."""
    stamps: List[Tuple[int, int, int, int, int]] = []
    cr, cg, cb = theme.star_core
    mr, mg, mb = theme.star_mid
    orr, org, orb = theme.star_outer

    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            d = math.hypot(dx, dy)
            if d >= radius:
                continue
            # Smooth edge taper guarantees zero visible circular cutoff
            t_edge = 1.0 - (d / radius)
            window = t_edge * t_edge

            w_core = math.exp(-(d * d) / (2.0 * 14.0 * 14.0))
            w_mid = math.exp(-(d * d) / (2.0 * 28.0 * 28.0)) * 0.65 * window
            w_outer = math.exp(-d / 22.0) * 0.28 * window

            # Subtle horizontal & vertical optical lens flare lines
            flare = 0.0
            if abs(dy) <= 1 and abs(dx) < radius:
                flare = max(flare, math.exp(-abs(dx) / 28.0) * (0.34 if dy == 0 else 0.12) * window)
            if abs(dx) <= 1 and abs(dy) < radius * 0.8:
                flare = max(flare, math.exp(-abs(dy) / 20.0) * (0.24 if dx == 0 else 0.09) * window)

            ar = int(cr * (w_core + flare) + mr * w_mid + orr * w_outer)
            ag = int(cg * (w_core + flare) + mg * w_mid + org * w_outer)
            ab = int(cb * (w_core + flare) + mb * w_mid + orb * w_outer)
            if ar > 0 or ag > 0 or ab > 0:
                stamps.append((dx, dy, min(255, ar), min(255, ag), min(255, ab)))
    return stamps


def save_rgb_png(path: str, width: int, height: int, rgb_bytes: bytes) -> None:
    """Writes a raw RGB bytearray to PNG using only Python stdlib (zlib + struct)."""

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    stride = width * 3
    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)
        start = y * stride
        raw_rows.extend(rgb_bytes[start : start + stride])

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw_rows), 6)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def rgb_hex(c: RGB) -> str:
    return f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}"


class ChristmasTreeApp:
    """Real-time additive 3D particle Christmas tree renderer."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.theme_index = 0
        self.theme: Theme = THEMES[self.theme_index]

        self.win_w = 820
        self.win_h = 860
        self.root.title("✨ 3D 粒子圣诞树 · Particle Christmas Tree")
        self.root.configure(bg=rgb_hex(self.theme.bg_color))
        self._center_window(self.win_w, self.win_h)
        self.root.minsize(640, 680)

        self.canvas = tk.Canvas(
            self.root,
            width=self.win_w,
            height=self.win_h,
            bg=rgb_hex(self.theme.bg_color),
            highlightthickness=0,
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # Camera & interaction state
        self.yaw = 0.0
        self.pitch = 0.175  # gentle downward angle revealing the glowing base ellipse
        self.yaw_vel = 0.34
        self.zoom = 1.0
        self.auto_rotate = True
        self.show_hud = True
        self.fullscreen = False

        self._drag_active = False
        self._drag_moved = False
        self._last_mx = 0
        self._last_my = 0

        # Framebuffer & precomputed kernels
        self.ppm_header = f"P6\n{FB_W} {FB_H}\n255\n".encode("ascii")
        self.base_buf = bytearray(FB_W * FB_H * 3)
        self.buf = bytearray(FB_W * FB_H * 3)

        self.k3 = build_gaussian_kernel(radius=1, sigma=0.95, gain=1.05)
        self.k5 = build_gaussian_kernel(radius=2, sigma=1.30, gain=0.72)
        self.k11 = build_gaussian_kernel(radius=5, sigma=3.1, gain=0.095)
        self.star_bloom = build_star_bloom(self.theme)

        # Scene entities
        self.starfield = Starfield(FB_W, FB_H)
        self.tree_particles: List[Particle] = build_tree_particles(self.theme)
        self.fireworks = FireworkSystem()

        self._rebuild_base_buffer()

        # Canvas image + plump vector 5-pointed star + subtle hint
        self.photo = tk.PhotoImage(data=self.ppm_header + bytes(self.base_buf), format="PPM")
        self.image_id = self.canvas.create_image(self.win_w * 0.5, self.win_h * 0.5, image=self.photo)

        self.star_poly_id = self.canvas.create_polygon(
            [0, 0, 0, 0, 0, 0], fill=rgb_hex(self.theme.star_core), outline=""
        )
        self.hud_id = self.canvas.create_text(
            self.win_w * 0.5,
            self.win_h - 18,
            anchor="center",
            text="拖拽旋转 · 滚轮缩放 · 点击/空格 烟花 · 1-4 主题 · H 隐藏提示 · F 全屏",
            fill="#475c54",
            font=("Microsoft YaHei UI", 9),
        )

        self._bind_events()
        self._start_time = time.perf_counter()
        self._last_frame = self._start_time
        self._after_id: Optional[str] = None
        self._running = True

    def _center_window(self, w: int, h: int) -> None:
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 20)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _rebuild_base_buffer(self) -> None:
        br, bg_g, bb = self.theme.bg_color
        self.base_buf[:] = bytes((br, bg_g, bb)) * (FB_W * FB_H)

        # Bake subtle static deep-space stardust into base_buf
        sr, sg, sb = self.theme.space_star_tint
        buf = self.base_buf
        for sx, sy, bright in self.starfield.static:
            idx = (sy * FB_W + sx) * 3
            buf[idx] = min(255, br + int(sr * bright))
            buf[idx + 1] = min(255, bg_g + int(sg * bright))
            buf[idx + 2] = min(255, bb + int(sb * bright))

    def _bind_events(self) -> None:
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<ButtonPress-1>", self._on_mouse_down)
        self.canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.canvas.bind("<MouseWheel>", self._on_mouse_wheel)

        self.root.bind("<space>", lambda _e: self.fireworks.spawn(0.0, 320.0, 0.0, self.theme))
        self.root.bind("1", lambda _e: self.set_theme(0))
        self.root.bind("2", lambda _e: self.set_theme(1))
        self.root.bind("3", lambda _e: self.set_theme(2))
        self.root.bind("4", lambda _e: self.set_theme(3))
        self.root.bind("<KeyPress-p>", lambda _e: self.toggle_pause())
        self.root.bind("<KeyPress-P>", lambda _e: self.toggle_pause())
        self.root.bind("<KeyPress-r>", lambda _e: self.reset_camera())
        self.root.bind("<KeyPress-R>", lambda _e: self.reset_camera())
        self.root.bind("<KeyPress-h>", lambda _e: self.toggle_hud())
        self.root.bind("<KeyPress-H>", lambda _e: self.toggle_hud())
        self.root.bind("<KeyPress-f>", lambda _e: self.toggle_fullscreen())
        self.root.bind("<KeyPress-F>", lambda _e: self.toggle_fullscreen())
        self.root.bind("<F11>", lambda _e: self.toggle_fullscreen())
        self.root.bind("<Escape>", self._on_escape)
        self.root.protocol("WM_DELETE_WINDOW", self.stop)

    def _on_resize(self, event: tk.Event) -> None:
        if event.width < 100 or event.height < 100:
            return
        self.win_w = event.width
        self.win_h = event.height
        self.canvas.coords(self.image_id, self.win_w * 0.5, self.win_h * 0.5)
        self.canvas.coords(self.hud_id, self.win_w * 0.5, self.win_h - 18)

    def _on_mouse_down(self, event: tk.Event) -> None:
        self._drag_active = True
        self._drag_moved = False
        self._last_mx = event.x
        self._last_my = event.y

    def _on_mouse_drag(self, event: tk.Event) -> None:
        if not self._drag_active:
            return
        dx = event.x - self._last_mx
        dy = event.y - self._last_my
        if abs(dx) + abs(dy) > 2:
            self._drag_moved = True
        self.yaw += dx * 0.008
        self.pitch = max(-0.20, min(0.55, self.pitch + dy * 0.0055))
        self.yaw_vel = dx * 0.14
        self._last_mx = event.x
        self._last_my = event.y

    def _on_mouse_up(self, event: tk.Event) -> None:
        was_click = self._drag_active and not self._drag_moved
        self._drag_active = False
        if was_click:
            self._launch_firework_at_screen(event.x, event.y)

    def _on_mouse_wheel(self, event: tk.Event) -> None:
        delta = event.delta / 120.0
        self.zoom = max(0.65, min(1.65, self.zoom * (1.0 + delta * 0.08)))

    def _on_escape(self, _event: tk.Event) -> None:
        if self.fullscreen:
            self.toggle_fullscreen()
        else:
            self.stop()

    def set_theme(self, index: int) -> None:
        if 0 <= index < len(THEMES) and index != self.theme_index:
            self.theme_index = index
            self.theme = THEMES[index]
            bg_hex = rgb_hex(self.theme.bg_color)
            self.root.configure(bg=bg_hex)
            self.canvas.configure(bg=bg_hex)
            self.tree_particles = build_tree_particles(self.theme)
            self.star_bloom = build_star_bloom(self.theme)
            self._rebuild_base_buffer()
            self.canvas.itemconfigure(self.star_poly_id, fill=rgb_hex(self.theme.star_core))
            self.fireworks.spawn(0.0, 290.0, 0.0, self.theme, count=50)

    def toggle_pause(self) -> None:
        self.auto_rotate = not self.auto_rotate

    def reset_camera(self) -> None:
        self.pitch = 0.175
        self.zoom = 1.0
        self.yaw_vel = 0.34
        self.auto_rotate = True

    def toggle_hud(self) -> None:
        self.show_hud = not self.show_hud
        self.canvas.itemconfigure(self.hud_id, state="normal" if self.show_hud else "hidden")

    def toggle_fullscreen(self) -> None:
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)

    def _launch_firework_at_screen(self, sx_win: float, sy_win: float) -> None:
        fb_x = sx_win - (self.win_w - FB_W) * 0.5
        fb_y = sy_win - (self.win_h - FB_H) * 0.5
        denom = max(0.2, FOV * self.zoom)
        vx = (fb_x - FB_W * 0.5) * CAMERA_DIST / denom
        vy = TREE_CENTER_Y - (fb_y - FB_H * 0.51) * CAMERA_DIST / denom

        cos_p = math.cos(-self.pitch)
        sin_p = math.sin(-self.pitch)
        y1 = vy - TREE_CENTER_Y
        y2 = y1 * cos_p + TREE_CENTER_Y
        z1 = -y1 * sin_p

        cos_y = math.cos(-self.yaw)
        sin_y = math.sin(-self.yaw)
        wx = vx * cos_y + z1 * sin_y
        wz = -vx * sin_y + z1 * cos_y
        self.fireworks.spawn(wx, y2, wz, self.theme, count=56)

    def step_frame(self, dt: float, elapsed: float, update_canvas: bool = True) -> int:
        """Renders one additive frame into self.buf and updates the Canvas photo."""
        if not self._drag_active:
            target_vel = 0.34 if self.auto_rotate else 0.0
            self.yaw_vel += (target_vel - self.yaw_vel) * min(1.0, dt * 3.0)
            self.yaw += self.yaw_vel * dt

        self.fireworks.update(dt)

        buf = self.buf
        buf[:] = self.base_buf

        # 1. Twinkling background stars
        sr, sg, sb = self.theme.space_star_tint
        for sx, sy, base_b, phase, freq in self.starfield.twinkling:
            tw = base_b * (0.50 + 0.50 * math.sin(elapsed * freq + phase))
            idx = (sy * FB_W + sx) * 3
            v = buf[idx] + int(sr * tw)
            buf[idx] = 255 if v > 255 else v
            v = buf[idx + 1] + int(sg * tw)
            buf[idx + 1] = 255 if v > 255 else v
            v = buf[idx + 2] + int(sb * tw)
            buf[idx + 2] = 255 if v > 255 else v

        cos_y = math.cos(self.yaw)
        sin_y = math.sin(self.yaw)
        cos_p = math.cos(self.pitch)
        sin_p = math.sin(self.pitch)

        cx = FB_W * 0.5
        cy = FB_H * 0.51
        fov_scaled = FOV * self.zoom

        k3 = self.k3
        k5 = self.k5
        k11 = self.k11
        w_max = FB_W - 8
        h_max = FB_H - 8

        rendered = 0
        sin_fn = math.sin

        # 2. Tree particles, golden spiral, sparkles, and misty floor ring
        for p in self.tree_particles:
            rx = p.x * cos_y - p.z * sin_y
            rz = p.x * sin_y + p.z * cos_y
            dy = p.y - TREE_CENTER_Y
            ry = dy * cos_p - rz * sin_p
            depth = dy * sin_p + rz * cos_p + CAMERA_DIST
            if depth <= 40.0:
                continue

            persp = fov_scaled / depth
            ix = int(cx + rx * persp)
            iy = int(cy - ry * persp)
            if ix < 7 or ix > w_max or iy < 7 or iy > h_max:
                continue

            rendered += 1
            kind = p.kind
            # Front particles are crisper & brighter; back particles are softer
            depth_gain = 1.08 - (depth - CAMERA_DIST) * 0.0018
            if depth_gain < 0.36:
                depth_gain = 0.36
            elif depth_gain > 1.25:
                depth_gain = 1.25

            if kind == KIND_CONE_DOT:
                tw = (0.76 + 0.28 * sin_fn(elapsed * p.freq + p.phase)) * depth_gain
                idx = (iy * FB_W + ix) * 3
                v = buf[idx] + int(p.r * tw)
                buf[idx] = 255 if v > 255 else v
                v = buf[idx + 1] + int(p.g * tw)
                buf[idx + 1] = 255 if v > 255 else v
                v = buf[idx + 2] + int(p.b * tw)
                buf[idx + 2] = 255 if v > 255 else v

            elif kind == KIND_CONE_GLOW:
                gain = (0.75 + 0.25 * sin_fn(elapsed * p.freq + p.phase)) * depth_gain
                base_p = iy * FB_W + ix
                pr = p.r * gain
                pg = p.g * gain
                pb = p.b * gain
                for off, wt in k3:
                    idx = (base_p + off) * 3
                    v = buf[idx] + int(pr * wt)
                    buf[idx] = 255 if v > 255 else v
                    v = buf[idx + 1] + int(pg * wt)
                    buf[idx + 1] = 255 if v > 255 else v
                    v = buf[idx + 2] + int(pb * wt)
                    buf[idx + 2] = 255 if v > 255 else v

            elif kind == KIND_RIBBON_BEAD:
                wave = 0.65 + 0.35 * sin_fn(elapsed * p.freq - p.phase)
                gain = wave * depth_gain
                base_p = iy * FB_W + ix
                pr = p.r * gain
                pg = p.g * gain
                pb = p.b * gain
                for off, wt in k5:
                    idx = (base_p + off) * 3
                    v = buf[idx] + int(pr * wt)
                    buf[idx] = 255 if v > 255 else v
                    v = buf[idx + 1] + int(pg * wt)
                    buf[idx + 1] = 255 if v > 255 else v
                    v = buf[idx + 2] + int(pb * wt)
                    buf[idx + 2] = 255 if v > 255 else v
                # Crisp hot cream-white bead center
                c_idx = base_p * 3
                v = buf[c_idx] + int(190 * gain)
                buf[c_idx] = 255 if v > 255 else v
                v = buf[c_idx + 1] + int(182 * gain)
                buf[c_idx + 1] = 255 if v > 255 else v
                v = buf[c_idx + 2] + int(145 * gain)
                buf[c_idx + 2] = 255 if v > 255 else v

            elif kind == KIND_RIBBON_DUST:
                tw = (0.58 + 0.42 * sin_fn(elapsed * p.freq + p.phase)) * depth_gain
                idx = (iy * FB_W + ix) * 3
                v = buf[idx] + int(p.r * tw)
                buf[idx] = 255 if v > 255 else v
                v = buf[idx + 1] + int(p.g * tw)
                buf[idx + 1] = 255 if v > 255 else v
                v = buf[idx + 2] + int(p.b * tw)
                buf[idx + 2] = 255 if v > 255 else v

            elif kind == KIND_SPARKLE:
                tw = (0.52 + 0.48 * sin_fn(elapsed * p.freq + p.phase)) * depth_gain
                base_p = iy * FB_W + ix
                pr = p.r * tw
                pg = p.g * tw
                pb = p.b * tw
                for off, wt in k5:
                    idx = (base_p + off) * 3
                    v = buf[idx] + int(pr * wt)
                    buf[idx] = 255 if v > 255 else v
                    v = buf[idx + 1] + int(pg * wt)
                    buf[idx + 1] = 255 if v > 255 else v
                    v = buf[idx + 2] + int(pb * wt)
                    buf[idx + 2] = 255 if v > 255 else v
                c_idx = base_p * 3
                v = buf[c_idx] + int(160 * tw)
                buf[c_idx] = 255 if v > 255 else v
                v = buf[c_idx + 1] + int(160 * tw)
                buf[c_idx + 1] = 255 if v > 255 else v
                v = buf[c_idx + 2] + int(160 * tw)
                buf[c_idx + 2] = 255 if v > 255 else v

            elif kind == KIND_FLOOR_RING:
                pulse = (0.82 + 0.18 * sin_fn(elapsed * p.freq + p.phase)) * (0.55 + 0.45 * depth_gain)
                base_p = iy * FB_W + ix
                pr = p.r * pulse
                pg = p.g * pulse
                pb = p.b * pulse
                for off, wt in k11:
                    idx = (base_p + off) * 3
                    v = buf[idx] + int(pr * wt)
                    buf[idx] = 255 if v > 255 else v
                    v = buf[idx + 1] + int(pg * wt)
                    buf[idx + 1] = 255 if v > 255 else v
                    v = buf[idx + 2] + int(pb * wt)
                    buf[idx + 2] = 255 if v > 255 else v

        # 3. Interactive 3D Fireworks
        for s in self.fireworks.sparks:
            rx = s[0] * cos_y - s[2] * sin_y
            rz = s[0] * sin_y + s[2] * cos_y
            dy = s[1] - TREE_CENTER_Y
            ry = dy * cos_p - rz * sin_p
            depth = dy * sin_p + rz * cos_p + CAMERA_DIST
            if depth <= 40.0:
                continue
            persp = fov_scaled / depth
            ix = int(cx + rx * persp)
            iy = int(cy - ry * persp)
            if ix < 4 or ix > w_max or iy < 4 or iy > h_max:
                continue
            fade = max(0.0, min(1.0, s[6] / s[7]))
            base_p = iy * FB_W + ix
            pr, pg, pb = s[8] * fade * 1.15, s[9] * fade * 1.15, s[10] * fade * 1.15
            for off, wt in k5:
                idx = (base_p + off) * 3
                v = buf[idx] + int(pr * wt)
                buf[idx] = 255 if v > 255 else v
                v = buf[idx + 1] + int(pg * wt)
                buf[idx + 1] = 255 if v > 255 else v
                v = buf[idx + 2] + int(pb * wt)
                buf[idx + 2] = 255 if v > 255 else v

        # 4. Radiant Star Topper Bloom + Plump 5-Point Star
        star_y = 424.0
        dy_s = star_y - TREE_CENTER_Y
        ry_s = dy_s * cos_p
        depth_s = dy_s * sin_p + CAMERA_DIST
        if depth_s > 40.0:
            persp_s = fov_scaled / depth_s
            star_ix = int(cx)
            star_iy = int(cy - ry_s * persp_s)

            # Stamp radial Gaussian bloom into framebuffer
            for dx, dy_b, ar, ag, ab in self.star_bloom:
                px = star_ix + dx
                py = star_iy + dy_b
                if 0 <= px < FB_W and 0 <= py < FB_H:
                    idx = (py * FB_W + px) * 3
                    v = buf[idx] + ar
                    buf[idx] = 255 if v > 255 else v
                    v = buf[idx + 1] + ag
                    buf[idx + 1] = 255 if v > 255 else v
                    v = buf[idx + 2] + ab
                    buf[idx + 2] = 255 if v > 255 else v

            if update_canvas:
                # Plump warm-white 5-point star polygon aligned with the framebuffer center
                off_x = (self.win_w - FB_W) * 0.5
                off_y = (self.win_h - FB_H) * 0.5
                sx_win = off_x + star_ix
                sy_win = off_y + star_iy
                pulse = 0.96 + 0.05 * sin_fn(elapsed * 3.0)
                r_out = 27.5 * persp_s * pulse
                r_in = 14.5 * persp_s * pulse
                pts: List[float] = []
                for i in range(10):
                    ang = -math.pi / 2.0 + i * (math.pi / 5.0)
                    rad = r_out if i % 2 == 0 else r_in
                    pts.append(sx_win + math.cos(ang) * rad)
                    pts.append(sy_win + math.sin(ang) * rad)
                self.canvas.coords(self.star_poly_id, *pts)

        if update_canvas:
            self.photo = tk.PhotoImage(data=self.ppm_header + bytes(buf), format="PPM")
            self.canvas.itemconfigure(self.image_id, image=self.photo)

        return rendered

    def _animate(self) -> None:
        if not self._running:
            return
        now = time.perf_counter()
        dt = min(0.05, max(0.001, now - self._last_frame))
        self._last_frame = now
        self.step_frame(dt, now - self._start_time, update_canvas=True)
        self._after_id = self.root.after(16, self._animate)

    def run(self) -> None:
        self._animate()
        self.root.mainloop()

    def stop(self) -> None:
        self._running = False
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except tk.TclError:
                pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Additive 3D Particle Christmas Tree")
    parser.add_argument("--test-frames", type=int, default=0, help="Run N frames offscreen and exit.")
    parser.add_argument("--save-preview", type=str, default="", help="Render one frame to a PNG file and exit.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    root = tk.Tk()
    if args.save_preview:
        root.withdraw()
        app = ChristmasTreeApp(root)
        app.step_frame(0.016, 1.2, update_canvas=False)
        # Also draw the crisp plump star polygon into a temporary RGB raster for preview accuracy
        # (in the live GUI, Canvas draws the crisp polygon cleanly on top)
        star_y = 424.0
        dy_s = star_y - TREE_CENTER_Y
        ry_s = dy_s * math.cos(app.pitch)
        depth_s = dy_s * math.sin(app.pitch) + CAMERA_DIST
        persp_s = (FOV * app.zoom) / depth_s
        star_cx = FB_W * 0.5
        star_cy = FB_H * 0.51 - ry_s * persp_s
        r_out = 27.5 * persp_s
        r_in = 14.5 * persp_s
        poly = []
        for i in range(10):
            ang = -math.pi / 2.0 + i * (math.pi / 5.0)
            rad = r_out if i % 2 == 0 else r_in
            poly.append((star_cx + math.cos(ang) * rad, star_cy + math.sin(ang) * rad))
        cr, cg, cb = app.theme.star_core
        min_y = max(0, int(star_cy - r_out - 2))
        max_y = min(FB_H - 1, int(star_cy + r_out + 2))
        min_x = max(0, int(star_cx - r_out - 2))
        max_x = min(FB_W - 1, int(star_cx + r_out + 2))
        for py in range(min_y, max_y + 1):
            for px in range(min_x, max_x + 1):
                inside = False
                j = len(poly) - 1
                for i in range(len(poly)):
                    xi, yi = poly[i]
                    xj, yj = poly[j]
                    if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi):
                        inside = not inside
                    j = i
                if inside:
                    idx = (py * FB_W + px) * 3
                    app.buf[idx] = cr
                    app.buf[idx + 1] = cg
                    app.buf[idx + 2] = cb
        save_rgb_png(args.save_preview, FB_W, FB_H, bytes(app.buf))
        app.stop()
        return

    if args.test_frames > 0:
        root.withdraw()
        app = ChristmasTreeApp(root)
        t0 = time.perf_counter()
        n = 0
        for i in range(args.test_frames):
            n = app.step_frame(0.016, i * 0.016, update_canvas=True)
            root.update_idletasks()
        elapsed = time.perf_counter() - t0
        avg_ms = (elapsed / args.test_frames) * 1000.0
        print(
            f"Smoke test OK: {args.test_frames} frames, {n} additive particles/frame, "
            f"avg {avg_ms:.2f} ms/frame ({1000.0 / max(0.1, avg_ms):.1f} FPS)"
        )
        app.stop()
        return

    app = ChristmasTreeApp(root)
    app.run()


if __name__ == "__main__":
    main()
