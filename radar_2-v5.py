import colorsys
import ctypes
import math
import random
import threading
import time
import tkinter as tk
from dataclasses import dataclass

import cv2
import keyboard
import mss
import numpy as np
import win32con
import win32gui

TRANS_COLOR = "#010101"


def enable_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-monitor DPI aware
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


@dataclass(frozen=True)
class VisorMode:
    name: str
    primary: str
    accent: str
    tint_bg: str
    alpha: float


@dataclass(frozen=True)
class ScanConfig:
    roi_x: float = 0.16
    roi_y: float = 0.15
    roi_w: float = 0.68
    roi_h: float = 0.60
    target_interval_s: float = 0.025
    min_aspect: float = 4.2
    min_fill: float = 0.45
    max_tracks: int = 24
    max_missed: int = 5
    deadzone_px: float = 3.5


@dataclass
class FlickerConfig:
    enabled: bool = False
    mode: str = "PULSE"          # OFF, PULSE, STROBE, CRT JITTER, GLITCH
    intensity: float = 0.45      # 0.0 - 1.0 (how dark/strong the flicker dim is)
    speed: float = 4.0           # 0.5 - 20.0 Hz / rate
    spacing: int = 12            # 4 - 24 px vertical scanline spacing
    line_width: int = 1          # 1 - 4 px scanline thickness
    glitch_chance: float = 0.18  # 0.0 - 1.0 chance of horizontal jitter / dropout


MODES = [
    VisorMode("OPTIC: CLEAR", "#FF3D00", "#FF9E80", TRANS_COLOR, 0.92),
    VisorMode("SOLAR // RADIANT", "#FF6D00", "#FFD180", "#260E00", 0.34),
    VisorMode("VOID // DEVOUR", "#AA00FF", "#EA80FC", "#140024", 0.38),
    VisorMode("ARC // AMPLIFIED", "#00E5FF", "#84FFFF", "#001C24", 0.34),
    VisorMode("STASIS // SHATTER", "#2979FF", "#82B1FF", "#051329", 0.38),
    VisorMode("STRAND // WOVEN", "#00E676", "#B9F6CA", "#002110", 0.34),
]

RETICLES = [
    "MICRO APEX",
    "NANO TRI-LOCK",
    "VECTOR PINPOINT",
    "ORBITAL RING",
]

RETICLE_COLORS = [
    ("MATCH VISOR", None, None),
    ("NEON LIME", "#39FF14", "#CCFF90"),
    ("ELECTRIC CYAN", "#00FFFF", "#E0FFFF"),
    ("HOT MAGENTA", "#FF00FF", "#FF80AB"),
    ("LASER CRIMSON", "#FF1744", "#FF8A80"),
    ("SOLAR GOLD", "#FFD600", "#FFFF8D"),
    ("PURE WHITE", "#FFFFFF", "#B2EBF2"),
]

FLICKER_MODES = ["PULSE", "STROBE", "CRT JITTER", "GLITCH"]

TETRA_VERTS = (
    (0.0, 1.0, 0.0),
    (2.0 * math.sqrt(2) / 3.0, -1.0 / 3.0, 0.0),
    (-math.sqrt(2) / 3.0, -1.0 / 3.0, math.sqrt(6) / 3.0),
    (-math.sqrt(2) / 3.0, -1.0 / 3.0, -math.sqrt(6) / 3.0),
)
TETRA_FACES = ((0, 1, 2), (0, 2, 3), (0, 3, 1), (1, 3, 2))


def hex_to_rgb(hex_str: str):
    hex_str = hex_str.lstrip("#")
    return tuple(int(hex_str[i : i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#{:02X}{:02X}{:02X}".format(
        max(0, min(255, int(rgb[0]))),
        max(0, min(255, int(rgb[1]))),
        max(0, min(255, int(rgb[2]))),
    )


def blend_colors(c1: str, c2: str, t: float) -> str:
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    t = max(0.0, min(1.0, t))
    return "#{:02x}{:02x}{:02x}".format(
        int(r1 + (r2 - r1) * t),
        int(g1 + (g2 - g1) * t),
        int(b1 + (b2 - b1) * t),
    )


class ScanlineColorWheelPopup:
    """Floating interactive RGB wheel popup for selecting scanline color."""

    def __init__(self, parent, current_hex: str, on_select, on_reset, on_close):
        self.parent = parent
        self.on_select = on_select
        self.on_reset = on_reset
        self.on_close = on_close

        self.wheel_size = 240
        self.radius = self.wheel_size // 2 - 4
        self.center = self.wheel_size // 2

        self.win = tk.Toplevel(parent)
        self.win.title("SCANLINE RGB")
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg="#111318", highlightbackground="#3A4252", highlightthickness=1)

        sw = parent.winfo_screenwidth()
        sh = parent.winfo_screenheight()
        pw, ph = 280, 380
        px = max(20, (sw - pw) // 2 + 220)
        py = max(20, (sh - ph) // 2)
        self.win.geometry(f"{pw}x{ph}+{px}+{py}")

        header = tk.Frame(self.win, bg="#111318")
        header.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(
            header,
            text="// SCANLINE RGB WHEEL",
            font=("Consolas", 10, "bold"),
            fg="#E6EDF3",
            bg="#111318",
        ).pack(side="left")
        tk.Button(
            header,
            text="X",
            command=self.close,
            font=("Consolas", 9, "bold"),
            fg="#FF6B6B",
            bg="#1B1F27",
            activebackground="#2D333B",
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            padx=6,
            cursor="hand2",
        ).pack(side="right")

        r, g, b = hex_to_rgb(current_hex)
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        self.hue = h
        self.sat = s
        self.val = max(0.2, v)
        self.selected_hex = current_hex.upper()

        self.canvas = tk.Canvas(
            self.win,
            width=self.wheel_size,
            height=self.wheel_size,
            bg="#111318",
            highlightthickness=0,
            cursor="crosshair",
        )
        self.canvas.pack(padx=12, pady=4)

        self._wheel_photo = None
        self._render_wheel_image()
        self._draw_marker()

        self.canvas.bind("<Button-1>", self._on_wheel_event)
        self.canvas.bind("<B1-Motion>", self._on_wheel_event)

        b_frame = tk.Frame(self.win, bg="#111318")
        b_frame.pack(fill="x", padx=16, pady=(2, 6))
        tk.Label(
            b_frame,
            text="BRIGHTNESS",
            font=("Consolas", 8),
            fg="#9BA3B4",
            bg="#111318",
        ).pack(anchor="w")
        self.val_scale = tk.Scale(
            b_frame,
            from_=15,
            to=100,
            orient="horizontal",
            showvalue=False,
            bg="#111318",
            troughcolor="#262C38",
            activebackground="#58A6FF",
            highlightthickness=0,
            bd=0,
            command=self._on_brightness_change,
        )
        self.val_scale.set(int(round(self.val * 100)))
        self.val_scale.pack(fill="x")

        preview_frame = tk.Frame(self.win, bg="#111318")
        preview_frame.pack(fill="x", padx=16, pady=(2, 8))
        self.swatch = tk.Label(
            preview_frame,
            width=4,
            bg=self.selected_hex,
            relief="solid",
            bd=1,
        )
        self.swatch.pack(side="left", padx=(0, 8), ipady=2)
        self.hex_label = tk.Label(
            preview_frame,
            text=self.selected_hex,
            font=("Consolas", 11, "bold"),
            fg="#E6EDF3",
            bg="#111318",
        )
        self.hex_label.pack(side="left")

        btn_frame = tk.Frame(self.win, bg="#111318")
        btn_frame.pack(fill="x", padx=16, pady=(0, 10))
        tk.Button(
            btn_frame,
            text="MATCH VISOR",
            command=self._reset_to_visor,
            font=("Consolas", 9),
            fg="#C9D1D9",
            bg="#21262D",
            activebackground="#30363D",
            activeforeground="#FFFFFF",
            relief="flat",
            padx=8,
            pady=4,
            cursor="hand2",
        ).pack(side="left")
        tk.Button(
            btn_frame,
            text="DONE",
            command=self.close,
            font=("Consolas", 9, "bold"),
            fg="#0D1117",
            bg="#58A6FF",
            activebackground="#79C0FF",
            activeforeground="#0D1117",
            relief="flat",
            padx=12,
            pady=4,
            cursor="hand2",
        ).pack(side="right")

        self.win.bind("<Escape>", lambda e: self.close())
        self.win.focus_force()

    def _render_wheel_image(self):
        size = self.wheel_size
        cx = cy = self.center
        r_max = float(self.radius)

        yy, xx = np.mgrid[0:size, 0:size]
        dx = xx - cx
        dy = yy - cy
        dist = np.sqrt(dx * dx + dy * dy)
        sat = np.clip(dist / r_max, 0.0, 1.0)
        angle = (np.arctan2(dy, dx) + math.pi) / (2.0 * math.pi)
        hue_u8 = np.clip(angle * 179.0, 0, 179).astype(np.uint8)
        sat_u8 = np.clip(sat * 255.0, 0, 255).astype(np.uint8)
        val_u8 = np.full((size, size), int(round(self.val * 255)), dtype=np.uint8)

        hsv = np.stack([hue_u8, sat_u8, val_u8], axis=-1)
        rgb = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)

        bg_rgb = np.array([17, 19, 24], dtype=np.uint8)
        mask = dist <= r_max
        rgb[~mask] = bg_rgb

        ppm = f"P6 {size} {size} 255\n".encode("ascii") + rgb.tobytes()
        self._wheel_photo = tk.PhotoImage(data=ppm, format="PPM")
        self.canvas.delete("wheel_img")
        self.canvas.create_image(0, 0, anchor="nw", image=self._wheel_photo, tags="wheel_img")
        self.canvas.tag_lower("wheel_img")

    def _draw_marker(self):
        self.canvas.delete("marker")
        angle = self.hue * 2.0 * math.pi - math.pi
        mx = self.center + math.cos(angle) * self.sat * self.radius
        my = self.center + math.sin(angle) * self.sat * self.radius
        self.canvas.create_oval(
            mx - 6, my - 6, mx + 6, my + 6,
            outline="#FFFFFF", width=2, tags="marker",
        )
        self.canvas.create_oval(
            mx - 4, my - 4, mx + 4, my + 4,
            outline="#000000", width=1, tags="marker",
        )

    def _apply_hsv(self):
        r, g, b = colorsys.hsv_to_rgb(self.hue, self.sat, self.val)
        self.selected_hex = rgb_to_hex((round(r * 255), round(g * 255), round(b * 255)))
        self.swatch.configure(bg=self.selected_hex)
        self.hex_label.configure(text=self.selected_hex)
        self._draw_marker()
        self.on_select(self.selected_hex)

    def _on_wheel_event(self, event):
        dx = event.x - self.center
        dy = event.y - self.center
        dist = math.hypot(dx, dy)
        self.sat = min(1.0, dist / float(self.radius))
        self.hue = (math.atan2(dy, dx) + math.pi) / (2.0 * math.pi)
        self._apply_hsv()

    def _on_brightness_change(self, val_str):
        self.val = max(0.15, min(1.0, float(val_str) / 100.0))
        self._render_wheel_image()
        self._apply_hsv()

    def _reset_to_visor(self):
        self.on_reset()
        self.close()

    def close(self):
        if self.win.winfo_exists():
            self.win.destroy()
        self.on_close()


class ScanlineFlickerPopup:
    """Floating configurator for scanline-only flicker, intensity, speed, and geometry."""

    def __init__(self, parent, cfg: FlickerConfig, on_change, on_close):
        self.parent = parent
        self.cfg = cfg
        self.on_change = on_change
        self.on_close = on_close

        self.win = tk.Toplevel(parent)
        self.win.title("SCANLINE FLICKER")
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg="#111318", highlightbackground="#3A4252", highlightthickness=1)

        sw = parent.winfo_screenwidth()
        sh = parent.winfo_screenheight()
        pw, ph = 300, 420
        px = max(20, (sw - pw) // 2 - 220)
        py = max(20, (sh - ph) // 2)
        self.win.geometry(f"{pw}x{ph}+{px}+{py}")

        # Header
        header = tk.Frame(self.win, bg="#111318")
        header.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(
            header,
            text="// SCANLINE FLICKER CONFIG",
            font=("Consolas", 10, "bold"),
            fg="#E6EDF3",
            bg="#111318",
        ).pack(side="left")
        tk.Button(
            header,
            text="X",
            command=self.close,
            font=("Consolas", 9, "bold"),
            fg="#FF6B6B",
            bg="#1B1F27",
            activebackground="#2D333B",
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            padx=6,
            cursor="hand2",
        ).pack(side="right")

        # Enable toggle
        toggle_frame = tk.Frame(self.win, bg="#111318")
        toggle_frame.pack(fill="x", padx=16, pady=(0, 8))
        self.enabled_var = tk.BooleanVar(value=cfg.enabled)
        self.toggle_btn = tk.Button(
            toggle_frame,
            text="FLICKER: ON" if cfg.enabled else "FLICKER: OFF",
            command=self._toggle_enabled,
            font=("Consolas", 9, "bold"),
            fg="#0D1117" if cfg.enabled else "#C9D1D9",
            bg="#39FF14" if cfg.enabled else "#21262D",
            activebackground="#58A6FF",
            relief="flat",
            pady=5,
            cursor="hand2",
        )
        self.toggle_btn.pack(fill="x")

        # Mode selector buttons
        mode_frame = tk.Frame(self.win, bg="#111318")
        mode_frame.pack(fill="x", padx=16, pady=(0, 10))
        tk.Label(
            mode_frame,
            text="FLICKER MODE",
            font=("Consolas", 8),
            fg="#9BA3B4",
            bg="#111318",
        ).pack(anchor="w", pady=(0, 4))
        grid = tk.Frame(mode_frame, bg="#111318")
        grid.pack(fill="x")
        self._mode_buttons = {}
        for idx, m in enumerate(FLICKER_MODES):
            btn = tk.Button(
                grid,
                text=m,
                command=lambda name=m: self._set_mode(name),
                font=("Consolas", 8, "bold"),
                relief="flat",
                pady=4,
                cursor="hand2",
            )
            btn.grid(row=idx // 2, column=idx % 2, sticky="ew", padx=2, pady=2)
            grid.columnconfigure(idx % 2, weight=1)
            self._mode_buttons[m] = btn
        self._refresh_mode_buttons()

        # Sliders helper
        self._value_labels = {}
        self.intensity_scale = self._add_slider(
            "INTENSITY", 5, 100, int(round(cfg.intensity * 100)),
            "%", self._on_intensity,
        )
        self.speed_scale = self._add_slider(
            "SPEED / RATE", 5, 200, int(round(cfg.speed * 10)),
            "x", self._on_speed, divisor=10.0,
        )
        self.glitch_scale = self._add_slider(
            "GLITCH / JITTER CHANCE", 0, 100, int(round(cfg.glitch_chance * 100)),
            "%", self._on_glitch,
        )
        self.spacing_scale = self._add_slider(
            "LINE SPACING", 4, 24, int(cfg.spacing),
            "px", self._on_spacing, rebuild=True,
        )
        self.width_scale = self._add_slider(
            "LINE THICKNESS", 1, 4, int(cfg.line_width),
            "px", self._on_width,
        )

        # Footer buttons
        btn_frame = tk.Frame(self.win, bg="#111318")
        btn_frame.pack(fill="x", padx=16, pady=(6, 12))
        tk.Button(
            btn_frame,
            text="RESET",
            command=self._reset_defaults,
            font=("Consolas", 9),
            fg="#C9D1D9",
            bg="#21262D",
            activebackground="#30363D",
            activeforeground="#FFFFFF",
            relief="flat",
            padx=10,
            pady=4,
            cursor="hand2",
        ).pack(side="left")
        tk.Button(
            btn_frame,
            text="DONE",
            command=self.close,
            font=("Consolas", 9, "bold"),
            fg="#0D1117",
            bg="#58A6FF",
            activebackground="#79C0FF",
            activeforeground="#0D1117",
            relief="flat",
            padx=14,
            pady=4,
            cursor="hand2",
        ).pack(side="right")

        self.win.bind("<Escape>", lambda e: self.close())
        self.win.focus_force()

    def _add_slider(self, title, lo, hi, init_val, unit, callback, divisor=1.0, rebuild=False):
        frame = tk.Frame(self.win, bg="#111318")
        frame.pack(fill="x", padx=16, pady=(0, 6))
        top = tk.Frame(frame, bg="#111318")
        top.pack(fill="x")
        tk.Label(top, text=title, font=("Consolas", 8), fg="#9BA3B4", bg="#111318").pack(side="left")
        display = f"{init_val / divisor:.1f}{unit}" if divisor != 1.0 else f"{init_val}{unit}"
        val_lbl = tk.Label(top, text=display, font=("Consolas", 8, "bold"), fg="#E6EDF3", bg="#111318")
        val_lbl.pack(side="right")
        self._value_labels[title] = (val_lbl, unit, divisor)

        def on_move(v):
            num = float(v)
            val_lbl.configure(text=f"{num / divisor:.1f}{unit}" if divisor != 1.0 else f"{int(num)}{unit}")
            callback(num)
            self.on_change(rebuild=rebuild)

        scale = tk.Scale(
            frame,
            from_=lo,
            to=hi,
            orient="horizontal",
            showvalue=False,
            bg="#111318",
            troughcolor="#262C38",
            activebackground="#58A6FF",
            highlightthickness=0,
            bd=0,
            command=on_move,
        )
        scale.set(init_val)
        scale.pack(fill="x")
        return scale

    def _refresh_mode_buttons(self):
        for name, btn in self._mode_buttons.items():
            if name == self.cfg.mode:
                btn.configure(bg="#58A6FF", fg="#0D1117")
            else:
                btn.configure(bg="#21262D", fg="#C9D1D9")

    def _toggle_enabled(self):
        self.cfg.enabled = not self.cfg.enabled
        self.toggle_btn.configure(
            text="FLICKER: ON" if self.cfg.enabled else "FLICKER: OFF",
            fg="#0D1117" if self.cfg.enabled else "#C9D1D9",
            bg="#39FF14" if self.cfg.enabled else "#21262D",
        )
        self.on_change(rebuild=False)

    def _set_mode(self, mode_name: str):
        self.cfg.mode = mode_name
        self._refresh_mode_buttons()
        self.on_change(rebuild=False)

    def _on_intensity(self, v):
        self.cfg.intensity = v / 100.0

    def _on_speed(self, v):
        self.cfg.speed = v / 10.0

    def _on_glitch(self, v):
        self.cfg.glitch_chance = v / 100.0

    def _on_spacing(self, v):
        self.cfg.spacing = max(4, int(v))

    def _on_width(self, v):
        self.cfg.line_width = max(1, int(v))

    def _reset_defaults(self):
        self.cfg.enabled = False
        self.cfg.mode = "PULSE"
        self.cfg.intensity = 0.45
        self.cfg.speed = 4.0
        self.cfg.spacing = 12
        self.cfg.line_width = 1
        self.cfg.glitch_chance = 0.18

        self.toggle_btn.configure(text="FLICKER: OFF", fg="#C9D1D9", bg="#21262D")
        self._refresh_mode_buttons()
        self.intensity_scale.set(45)
        self.speed_scale.set(40)
        self.glitch_scale.set(18)
        self.spacing_scale.set(12)
        self.width_scale.set(1)
        self.on_change(rebuild=True)

    def close(self):
        if self.win.winfo_exists():
            self.win.destroy()
        self.on_close()


class DestinyVisor:
    def __init__(self, scan_cfg: ScanConfig = ScanConfig()):
        enable_dpi_awareness()
        self.cfg = scan_cfg
        self.flicker = FlickerConfig()

        self.mode_index = 0
        self.reticle_index = 0
        self.reticle_color_index = 0
        self.custom_scanline_color = None
        self.color_popup = None
        self.flicker_popup = None
        self.scanner_active = True
        self.running = True

        self._targets_lock = threading.Lock()
        self._raw_targets = []
        self.tracked_targets = []
        self._last_press = {}
        self._hooks = []

        self._scanline_y_offset = 0.0
        self._flicker_phase = 0.0
        self._last_flicker_tick = time.perf_counter()

        self.tetra_angle = 0.0
        self._last_tetra_tick = time.perf_counter()

        self.root = tk.Tk()
        self.width = self.root.winfo_screenwidth()
        self.height = self.root.winfo_screenheight()

        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.geometry(f"{self.width}x{self.height}+0+0")
        self.root.configure(bg=TRANS_COLOR)
        self.root.attributes("-transparentcolor", TRANS_COLOR)

        self.canvas = tk.Canvas(
            self.root,
            width=self.width,
            height=self.height,
            bg=TRANS_COLOR,
            highlightthickness=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self.redraw_hud_layers()
        self.root.update_idletasks()
        self.make_click_through()

        self._register_hotkeys()

        self.scan_thread = threading.Thread(target=self.passive_scan_worker, daemon=True)
        self.scan_thread.start()

        self.root.after(30, self.update_tetrahedron_loop)
        self.root.after(16, self.render_targets_loop)
        self.root.after(28, self.update_flicker_loop)
        print(
            "Destiny 2 Visor v10 active. "
            "[.] Visor | [Num 1] Color | [Num 2] Scan | [Num 3] Shape | "
            "[Num 4] Flicker | [Num +] Scanline RGB | [-] Exit"
        )

    def _register_hotkeys(self):
        bindings = [
            (".", False, self.cycle_mode),
            ("num 1", True, self.cycle_reticle_color),
            ("num 2", True, self.toggle_scanner),
            ("num 3", True, self.cycle_reticle),
            ("num 4", True, self.toggle_flicker_popup),
            ("+", True, self.toggle_scanline_color_popup),
            ("-", False, self.quit_app),
        ]
        for key, keypad_only, action in bindings:
            def handler(event, kp=keypad_only, fn=action, name=key):
                if kp and not getattr(event, "is_keypad", False):
                    return
                now = time.monotonic()
                if now - self._last_press.get(name, 0.0) < 0.25:
                    return
                self._last_press[name] = now
                if self.running:
                    self.root.after(0, fn)

            self._hooks.append(keyboard.on_press_key(key, handler))

    def _get_scanline_color(self) -> str:
        return self.custom_scanline_color or MODES[self.mode_index].primary

    def _get_scanline_bg(self) -> str:
        return TRANS_COLOR if self.mode_index == 0 else MODES[self.mode_index].tint_bg

    def _draw_scanlines(self, color: str):
        self.canvas.delete("scanlines")
        spacing = max(4, int(self.flicker.spacing))
        lw = max(1, int(self.flicker.line_width))
        for y in range(0, self.height, spacing):
            self.canvas.create_line(
                0, y, self.width, y,
                fill=color, width=lw, tags=("scanlines",),
            )
        self.canvas.tag_lower("scanlines")

    def toggle_scanline_color_popup(self):
        if self.color_popup is not None:
            self.color_popup.close()
            return
        self.color_popup = ScanlineColorWheelPopup(
            self.root,
            current_hex=self._get_scanline_color(),
            on_select=self._on_scanline_color_picked,
            on_reset=self._on_scanline_color_reset,
            on_close=self._on_scanline_popup_closed,
        )

    def toggle_flicker_popup(self):
        if self.flicker_popup is not None:
            self.flicker_popup.close()
            return
        self.flicker_popup = ScanlineFlickerPopup(
            self.root,
            cfg=self.flicker,
            on_change=self._on_flicker_config_changed,
            on_close=self._on_flicker_popup_closed,
        )

    def _on_flicker_config_changed(self, rebuild: bool = False):
        if rebuild:
            self._draw_scanlines(self._get_scanline_color())
        else:
            self.canvas.itemconfig("scanlines", width=max(1, int(self.flicker.line_width)))
        if not self.flicker.enabled:
            self._scanline_y_offset = 0.0
            self.canvas.itemconfig("scanlines", fill=self._get_scanline_color(), state="normal")
            self._reset_scanline_positions()

    def _reset_scanline_positions(self):
        spacing = max(4, int(self.flicker.spacing))
        items = self.canvas.find_withtag("scanlines")
        for idx, item in enumerate(items):
            y = idx * spacing
            self.canvas.coords(item, 0, y, self.width, y)

    def _on_flicker_popup_closed(self):
        self.flicker_popup = None

    def _on_scanline_color_picked(self, hex_color: str):
        self.custom_scanline_color = hex_color
        self.canvas.itemconfig("scanlines", fill=hex_color)

    def _on_scanline_color_reset(self):
        self.custom_scanline_color = None
        self.canvas.itemconfig("scanlines", fill=MODES[self.mode_index].primary)

    def _on_scanline_popup_closed(self):
        self.color_popup = None

    def update_flicker_loop(self):
        if not self.running:
            return

        now = time.perf_counter()
        dt = min(0.1, now - self._last_flicker_tick)
        self._last_flicker_tick = now

        if self.flicker.enabled:
            base_col = self._get_scanline_color()
            bg_col = self._get_scanline_bg()
            intensity = max(0.0, min(1.0, self.flicker.intensity))
            speed = max(0.5, self.flicker.speed)
            self._flicker_phase += dt * speed * 2.0 * math.pi

            mode = self.flicker.mode
            if mode == "PULSE":
                wave = 0.5 + 0.5 * math.sin(self._flicker_phase)
                dim_t = wave * intensity
                col = blend_colors(base_col, bg_col, dim_t)
                self.canvas.itemconfig("scanlines", fill=col, state="normal")

            elif mode == "STROBE":
                on = math.sin(self._flicker_phase) >= 0.0
                if on:
                    self.canvas.itemconfig("scanlines", fill=base_col, state="normal")
                else:
                    if intensity >= 0.85:
                        self.canvas.itemconfig("scanlines", state="hidden")
                    else:
                        col = blend_colors(base_col, bg_col, intensity)
                        self.canvas.itemconfig("scanlines", fill=col, state="normal")

            elif mode == "CRT JITTER":
                # Subtle luminance dip + optional 1-2px vertical roll jitter
                dip = random.uniform(0.0, intensity)
                col = blend_colors(base_col, bg_col, dip)
                self.canvas.itemconfig("scanlines", fill=col, state="normal")
                if random.random() < self.flicker.glitch_chance:
                    jitter_y = random.choice((-2, -1, 1, 2))
                    spacing = max(4, int(self.flicker.spacing))
                    for idx, item in enumerate(self.canvas.find_withtag("scanlines")):
                        y = idx * spacing + jitter_y
                        self.canvas.coords(item, 0, y, self.width, y)
                else:
                    self._reset_scanline_positions()

            elif mode == "GLITCH":
                if random.random() < self.flicker.glitch_chance:
                    spacing = max(4, int(self.flicker.spacing))
                    for idx, item in enumerate(self.canvas.find_withtag("scanlines")):
                        if random.random() < intensity * 0.65:
                            self.canvas.itemconfig(item, state="hidden")
                        else:
                            dx = random.randint(-12, 12)
                            y = idx * spacing
                            dim = random.uniform(0.0, intensity * 0.8)
                            self.canvas.itemconfig(
                                item,
                                fill=blend_colors(base_col, bg_col, dim),
                                state="normal",
                            )
                            self.canvas.coords(item, dx, y, self.width + dx, y)
                else:
                    self.canvas.itemconfig("scanlines", fill=base_col, state="normal")
                    self._reset_scanline_positions()

        self.root.after(28, self.update_flicker_loop)

    def passive_scan_worker(self):
        offset_x = int(self.width * self.cfg.roi_x)
        offset_y = int(self.height * self.cfg.roi_y)
        scan_w = int(self.width * self.cfg.roi_w)
        scan_h = int(self.height * self.cfg.roi_h)
        monitor = {"top": offset_y, "left": offset_x, "width": scan_w, "height": scan_h}

        lower_red1 = np.array([0, 80, 95], dtype=np.uint8)
        upper_red1 = np.array([14, 255, 255], dtype=np.uint8)
        lower_red2 = np.array([165, 80, 95], dtype=np.uint8)
        upper_red2 = np.array([180, 255, 255], dtype=np.uint8)
        lower_major = np.array([14, 110, 120], dtype=np.uint8)
        upper_major = np.array([32, 255, 255], dtype=np.uint8)

        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (11, 3))

        min_bar_w = int(self.width * 0.025)
        max_bar_w = int(self.width * 0.24)
        min_bar_h = max(3, int(self.height * 0.003))
        max_bar_h = max(14, int(self.height * 0.020))

        with mss.mss() as sct:
            while self.running:
                t0 = time.perf_counter()
                if not self.scanner_active:
                    with self._targets_lock:
                        self._raw_targets = []
                    time.sleep(0.08)
                    continue

                frame = np.asarray(sct.grab(monitor))
                hsv = cv2.cvtColor(frame[:, :, :3], cv2.COLOR_BGR2HSV)

                mask_red = cv2.bitwise_or(
                    cv2.inRange(hsv, lower_red1, upper_red1),
                    cv2.inRange(hsv, lower_red2, upper_red2),
                )
                mask_maj = cv2.inRange(hsv, lower_major, upper_major)

                mask_red = cv2.morphologyEx(mask_red, cv2.MORPH_CLOSE, kernel)
                mask_maj = cv2.morphologyEx(mask_maj, cv2.MORPH_CLOSE, kernel)

                found = []
                for mask, tier in ((mask_red, "STANDARD"), (mask_maj, "MAJOR")):
                    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    for cnt in contours:
                        x, y, w, h = cv2.boundingRect(cnt)
                        if not (min_bar_w <= w <= max_bar_w and min_bar_h <= h <= max_bar_h):
                            continue
                        if (w / float(h)) < self.cfg.min_aspect:
                            continue
                        if (cv2.contourArea(cnt) / float(w * h)) < self.cfg.min_fill:
                            continue
                        found.append((offset_x + x + (w // 2), offset_y + y, w, tier))

                with self._targets_lock:
                    self._raw_targets = found

                elapsed = time.perf_counter() - t0
                sleep_for = max(0.004, self.cfg.target_interval_s - elapsed)
                time.sleep(sleep_for)

    def update_smoothed_targets(self, dt: float):
        with self._targets_lock:
            detections = list(self._raw_targets)

        matched = set()
        updated = []
        max_match_dist = max(110.0, self.width * 0.085)

        for track in self.tracked_targets:
            pred_x = track["x"] + track["vx"] * dt
            pred_y = track["y"] + track["vy"] * dt

            best_idx = -1
            best_dist = max_match_dist
            for idx, (dx, dy, dw, dtier) in enumerate(detections):
                if idx in matched or dtier != track["tier"]:
                    continue
                dist = math.hypot(dx - pred_x, dy - pred_y)
                if dist < best_dist:
                    best_dist = dist
                    best_idx = idx

            if best_idx != -1:
                matched.add(best_idx)
                dx, dy, dw, _ = detections[best_idx]
                inst_vx = (dx - track["x"]) / max(dt, 1e-3)
                inst_vy = (dy - track["y"]) / max(dt, 1e-3)
                track["vx"] = track["vx"] * 0.5 + inst_vx * 0.5
                track["vy"] = track["vy"] * 0.5 + inst_vy * 0.5
                track["missed"] = 0

                move_dist = math.hypot(dx - track["x"], dy - track["y"])
                if move_dist > self.cfg.deadzone_px:
                    alpha = min(0.72, max(0.24, move_dist / 130.0))
                    track["x"] += (dx - track["x"]) * alpha
                    track["y"] += (dy - track["y"]) * alpha
                    track["w"] += (dw - track["w"]) * 0.25
                updated.append(track)
            else:
                track["missed"] += 1
                if track["missed"] <= self.cfg.max_missed:
                    track["x"] = pred_x
                    track["y"] = pred_y
                    track["vx"] *= 0.75
                    track["vy"] *= 0.75
                    updated.append(track)

        for idx, (dx, dy, dw, dtier) in enumerate(detections):
            if idx not in matched and len(updated) < self.cfg.max_tracks:
                updated.append({
                    "x": float(dx),
                    "y": float(dy),
                    "w": float(dw),
                    "vx": 0.0,
                    "vy": 0.0,
                    "tier": dtier,
                    "missed": 0,
                })

        self.tracked_targets = updated

    def render_targets_loop(self):
        if not self.running:
            return
        self.canvas.delete("target_marker")

        if self.scanner_active:
            self.update_smoothed_targets(0.016)
            for track in self.tracked_targets:
                tx = int(round(track["x"]))
                ty = int(round(track["y"]))
                bar_w = int(round(track["w"]))
                tier = track["tier"]

                fill_col = "#39FF14" if tier == "STANDARD" else "#00FFFF"
                tri_half_w = 20
                tip_y = ty - 20
                top_y = ty - 46

                self.canvas.create_polygon(
                    [tx - tri_half_w, top_y, tx + tri_half_w, top_y, tx, tip_y],
                    outline="#FFFFFF",
                    fill=fill_col,
                    width=2,
                    tags="target_marker",
                )
                self.canvas.create_polygon(
                    [tx - 9, top_y + 6, tx + 9, top_y + 6, tx, tip_y - 6],
                    outline="",
                    fill="#050505",
                    tags="target_marker",
                )
                half_w = max(26, min(140, bar_w // 2 + 8))
                for sx in (-half_w, half_w):
                    self.canvas.create_line(
                        tx + sx, ty - 6, tx + sx, ty + 14,
                        fill=fill_col, width=3, tags="target_marker",
                    )
        else:
            self.tracked_targets = []

        self.root.after(16, self.render_targets_loop)

    def update_tetrahedron_loop(self):
        if not self.running:
            return
        now = time.perf_counter()
        dt = min(0.1, now - self._last_tetra_tick)
        self._last_tetra_tick = now
        self.tetra_angle += 1.5 * dt
        self.draw_tetrahedron()
        self.root.after(30, self.update_tetrahedron_loop)

    def draw_tetrahedron(self):
        self.canvas.delete("tetra")
        mode = MODES[self.mode_index]

        pad, b_len, scale = 32, 85, 32
        cx = pad + b_len + 46
        cy = self.height - pad - 42

        ay, ax, az = self.tetra_angle, 0.42, self.tetra_angle * 0.35
        cy_a, sy_a = math.cos(ay), math.sin(ay)
        cx_a, sx_a = math.cos(ax), math.sin(ax)
        cz_a, sz_a = math.cos(az), math.sin(az)

        rotated, projected = [], []
        for x, y, z in TETRA_VERTS:
            x1, z1 = x * cy_a + z * sy_a, -x * sy_a + z * cy_a
            x2, y2, z2 = x1, y * cx_a - z1 * sx_a, y * sx_a + z1 * cx_a
            x3, y3 = x2 * cz_a - y2 * sz_a, x2 * sz_a + y2 * cz_a
            rotated.append((x3, y3, z2))
            persp = 1.0 / (1.0 - z2 * 0.18)
            projected.append((cx + x3 * scale * persp, cy - y3 * scale * persp))

        lx, ly, lz = -0.45, 0.70, 0.55
        inv_l = 1.0 / math.sqrt(lx * lx + ly * ly + lz * lz)
        lx, ly, lz = lx * inv_l, ly * inv_l, lz * inv_l

        faces = []
        for i, j, k in TETRA_FACES:
            v0, v1, v2 = rotated[i], rotated[j], rotated[k]
            ux, uy, uz = v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2]
            vx, vy, vz = v2[0] - v0[0], v2[1] - v0[1], v2[2] - v0[2]
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            n_len = math.hypot(nx, ny, nz) or 1.0
            nx, ny, nz = nx / n_len, ny / n_len, nz / n_len
            if nz <= 0:
                continue
            dot = max(0.0, min(1.0, nx * lx + ny * ly + nz * lz))
            fill_col = blend_colors(mode.primary, mode.accent, 0.15 + 0.85 * dot)
            pts = [c for idx in (i, j, k) for c in projected[idx]]
            faces.append(((v0[2] + v1[2] + v2[2]) / 3.0, pts, fill_col))

        faces.sort(key=lambda item: item[0])
        for _, pts, fill_col in faces:
            self.canvas.create_polygon(pts, fill=fill_col, outline="", tags="tetra")

    def make_click_through(self):
        hwnd = win32gui.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        styles = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        styles |= win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT
        win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, styles)

    def draw_crosshair(self, cx: int, cy: int, hud_primary: str, hud_accent: str):
        self.canvas.delete("crosshair")
        reticle = RETICLES[self.reticle_index]
        _, r_prim, r_acc = RETICLE_COLORS[self.reticle_color_index]
        primary = r_prim or hud_primary
        accent = r_acc or hud_accent
        tag = "crosshair"

        if reticle == "MICRO APEX":
            for start in (32, 122, 212, 302):
                self.canvas.create_arc(cx - 24, cy - 24, cx + 24, cy + 24, start=start, extent=26, style="arc", outline=primary, width=2, tags=tag)
            self.canvas.create_oval(cx - 11, cy - 11, cx + 11, cy + 11, outline=accent, width=1, tags=tag)
            self.canvas.create_line(cx - 34, cy, cx - 16, cy, fill=primary, width=2, tags=tag)
            self.canvas.create_line(cx + 16, cy, cx + 34, cy, fill=primary, width=2, tags=tag)
            self.canvas.create_oval(cx - 2, cy - 2, cx + 2, cy + 2, fill=accent, outline="", tags=tag)
        elif reticle == "NANO TRI-LOCK":
            r = 28
            pts = [(cx - int(r * 0.86), cy - 11), (cx + int(r * 0.86), cy - 11), (cx, cy + r)]
            self.canvas.create_polygon(pts, outline=primary, fill="", width=1, tags=tag)
            for lx, ly in pts:
                self.canvas.create_oval(lx - 3, ly - 3, lx + 3, ly + 3, outline=primary, width=1, tags=tag)
                self.canvas.create_oval(lx - 1, ly - 1, lx + 1, ly + 1, fill=accent, outline="", tags=tag)
            self.canvas.create_oval(cx - 2, cy - 2, cx + 2, cy + 2, fill=accent, outline="", tags=tag)
        elif reticle == "VECTOR PINPOINT":
            self.canvas.create_line(cx - 8, cy + 7, cx, cy - 2, cx + 8, cy + 7, fill=accent, width=2, tags=tag)
            self.canvas.create_line(cx - 36, cy, cx - 12, cy, fill=primary, width=2, tags=tag)
            self.canvas.create_line(cx + 12, cy, cx + 36, cy, fill=primary, width=2, tags=tag)
            self.canvas.create_line(cx, cy + 12, cx, cy + 32, fill=primary, width=1, tags=tag)
            for idx, drop in enumerate((18, 26)):
                tw = 6 - idx * 2
                self.canvas.create_line(cx - tw, cy + drop, cx + tw, cy + drop, fill=accent, width=1, tags=tag)
        else:
            r = 22
            self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, outline=primary, width=1, dash=(4, 4), tags=tag)
            for sx in (-1, 1):
                for sy in (-1, 1):
                    bx, by = cx + sx * (r + 5), cy + sy * (r + 5)
                    self.canvas.create_line(bx - sx * 7, by, bx, by, bx, by - sy * 7, fill=accent, width=2, tags=tag)
            self.canvas.create_oval(cx - 2, cy - 2, cx + 2, cy + 2, fill=accent, outline="", tags=tag)

    def redraw_hud_layers(self):
        self.canvas.delete("hud_static")
        mode = MODES[self.mode_index]
        reticle_name = RETICLES[self.reticle_index]
        rcolor_name, _, _ = RETICLE_COLORS[self.reticle_color_index]
        scan_status = "ON" if self.scanner_active else "OFF"
        scanline_color = self._get_scanline_color()

        if self.mode_index == 0:
            self.root.configure(bg=TRANS_COLOR)
            self.canvas.configure(bg=TRANS_COLOR)
            self.root.attributes("-transparentcolor", TRANS_COLOR)
        else:
            self.root.attributes("-transparentcolor", "")
            self.root.configure(bg=mode.tint_bg)
            self.canvas.configure(bg=mode.tint_bg)
        self.root.attributes("-alpha", mode.alpha)

        w, h = self.width, self.height
        pad, b_len = 32, 85

        self._draw_scanlines(scanline_color)

        corners = [
            [(pad, pad + b_len), (pad, pad), (pad + b_len, pad)],
            [(w - pad - b_len, pad), (w - pad, pad), (w - pad, pad + b_len)],
            [(pad, h - pad - b_len), (pad, h - pad), (pad + b_len, h - pad)],
            [(w - pad - b_len, h - pad), (w - pad, h - pad), (w - pad, h - pad - b_len)],
        ]
        for pts in corners:
            self.canvas.create_line(pts, fill=mode.primary, width=2, tags="hud_static")

        self.draw_crosshair(w // 2, h // 2, mode.primary, mode.accent)
        self.draw_tetrahedron()

        self.canvas.create_text(
            pad + 18, pad + 14,
            text=f"// {mode.name}   [TARGET SCAN: {scan_status}]",
            anchor="w", font=("Consolas", 12, "bold"), fill=mode.accent, tags="hud_static",
        )
        self.canvas.create_text(
            pad + 18, pad + 34,
            text=f"RETICLE: {reticle_name} [{rcolor_name}]",
            anchor="w", font=("Consolas", 10), fill=mode.primary, tags="hud_static",
        )
        self.canvas.create_text(
            w - pad - 18, pad + 14,
            text="[.] VISOR  [NUM 1] COLOR  [NUM 2] SCAN  [NUM 3] SHAPE  [NUM 4] FLICKER  [NUM +] SCANLINE RGB  [-] EXIT",
            anchor="e", font=("Consolas", 10), fill=mode.primary, tags="hud_static",
        )

        self.canvas.tag_raise("hud_static")
        self.canvas.tag_raise("tetra")
        self.canvas.tag_raise("crosshair")
        self.canvas.tag_raise("target_marker")

    def cycle_mode(self):
        self.mode_index = (self.mode_index + 1) % len(MODES)
        self.redraw_hud_layers()

    def cycle_reticle_color(self):
        self.reticle_color_index = (self.reticle_color_index + 1) % len(RETICLE_COLORS)
        self.redraw_hud_layers()

    def toggle_scanner(self):
        self.scanner_active = not self.scanner_active
        self.redraw_hud_layers()

    def cycle_reticle(self):
        self.reticle_index = (self.reticle_index + 1) % len(RETICLES)
        mode = MODES[self.mode_index]
        self.draw_crosshair(self.width // 2, self.height // 2, mode.primary, mode.accent)
        self.redraw_hud_layers()

    def quit_app(self):
        self.running = False
        if self.color_popup is not None:
            self.color_popup.close()
        if self.flicker_popup is not None:
            self.flicker_popup.close()
        for hook in self._hooks:
            try:
                keyboard.unhook(hook)
            except Exception:
                pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    DestinyVisor().run()
