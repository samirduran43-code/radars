import time
import math
import threading
import tkinter as tk
import win32gui
import win32con
import keyboard
import mss
import numpy as np
import cv2

TRANS_COLOR = "#010101"

# (Mode Name, Primary HUD, Secondary Accent, Tint Bg, Alpha)
MODES = [
    ("OPTIC: CLEAR", "#FF3D00", "#FF9E80", TRANS_COLOR, 0.85),
    ("SOLAR // RADIANT", "#FF6D00", "#FFD180", "#260E00", 0.28),
    ("VOID // DEVOUR", "#AA00FF", "#EA80FC", "#140024", 0.32),
    ("ARC // AMPLIFIED", "#00E5FF", "#84FFFF", "#001C24", 0.28),
    ("STASIS // SHATTER", "#2979FF", "#82B1FF", "#051329", 0.32),
    ("STRAND // WOVEN", "#00E676", "#B9F6CA", "#002110", 0.28),
]

RETICLES = [
    "MICRO APEX",
    "NANO TRI-LOCK",
    "VECTOR PINPOINT",
    "ORBITAL RING",
]

# (Color Name, Primary Reticle Color, Accent/Center Highlight Color)
RETICLE_COLORS = [
    ("MATCH VISOR", None, None),
    ("NEON LIME", "#39FF14", "#CCFF90"),
    ("ELECTRIC CYAN", "#00FFFF", "#E0FFFF"),
    ("HOT MAGENTA", "#FF00FF", "#FF80AB"),
    ("LASER CRIMSON", "#FF1744", "#FF8A80"),
    ("SOLAR GOLD", "#FFD600", "#FFFF8D"),
    ("PURE WHITE", "#FFFFFF", "#B2EBF2"),
]


def hex_to_rgb(hex_str):
    hex_str = hex_str.lstrip("#")
    return tuple(int(hex_str[i:i+2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#{:02x}{:02x}{:02x}".format(
        max(0, min(255, int(rgb[0]))),
        max(0, min(255, int(rgb[1]))),
        max(0, min(255, int(rgb[2]))),
    )


def blend_colors(c1, c2, t):
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    return rgb_to_hex((
        r1 + (r2 - r1) * t,
        g1 + (g2 - g1) * t,
        b1 + (b2 - b1) * t,
    ))


class DestinyVisor:
    def __init__(self):
        self.mode_index = 0
        self.reticle_index = 0
        self.reticle_color_index = 0
        self.scanner_active = True
        self.raw_targets = []
        self.tracked_targets = []
        self.running = True

        self.last_mode_press = 0
        self.last_reticle_press = 0
        self.last_rcolor_press = 0
        self.last_scan_press = 0

        self.tetra_angle = 0.0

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
            highlightthickness=0
        )
        self.canvas.pack(fill="both", expand=True)

        self.draw_hud()
        self.root.update_idletasks()
        self.make_click_through()

        # Hotkeys: [.] Visor | [Num 1] Color | [Num 2] Target Highlighter | [Num 3] Crosshair | [-] Exit
        keyboard.on_press_key(".", self.on_cycle_mode)
        keyboard.on_press_key("num 1", self.on_cycle_reticle_color)
        keyboard.on_press_key("num 2", self.on_toggle_scanner)
        keyboard.on_press_key("num 3", self.on_cycle_reticle)
        keyboard.on_press_key("-", self.on_quit_key)

        self.scan_thread = threading.Thread(target=self.passive_scan_worker, daemon=True)
        self.scan_thread.start()

        self.update_tetrahedron_loop()
        self.render_targets_loop()
        print("Destiny 2 Visor v7 active. [.] Visor | [Num 1] Color | [Num 2] Scan | [Num 3] Shape | [-] Exit")

    def passive_scan_worker(self):
        """Calibrated for Destiny 2 combatant health bars across tinted visor modes."""
        offset_x = int(self.width * 0.16)
        offset_y = int(self.height * 0.15)
        scan_w = int(self.width * 0.68)
        scan_h = int(self.height * 0.60)

        monitor = {"top": offset_y, "left": offset_x, "width": scan_w, "height": scan_h}

        # Slightly wider HSV thresholds so tinted visor overlays don't block bar detection
        lower_red1 = np.array([0, 80, 95])
        upper_red1 = np.array([14, 255, 255])
        lower_red2 = np.array([165, 80, 95])
        upper_red2 = np.array([180, 255, 255])

        lower_major = np.array([14, 110, 120])
        upper_major = np.array([32, 255, 255])

        min_bar_w = int(self.width * 0.025)
        max_bar_w = int(self.width * 0.24)
        min_bar_h = max(3, int(self.height * 0.003))
        max_bar_h = max(14, int(self.height * 0.020))

        with mss.mss() as sct:
            while self.running:
                if not self.scanner_active:
                    self.raw_targets = []
                    time.sleep(0.08)
                    continue

                img = np.array(sct.grab(monitor))
                bgr = img[:, :, :3]
                hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)

                mask_r1 = cv2.inRange(hsv, lower_red1, upper_red1)
                mask_r2 = cv2.inRange(hsv, lower_red2, upper_red2)
                mask_red = cv2.bitwise_or(mask_r1, mask_r2)
                mask_maj = cv2.inRange(hsv, lower_major, upper_major)

                # Bridge 1px scanline interruptions horizontally and vertically
                kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (11, 3))
                mask_red = cv2.morphologyEx(mask_red, cv2.MORPH_CLOSE, kernel)
                mask_maj = cv2.morphologyEx(mask_maj, cv2.MORPH_CLOSE, kernel)

                found = []
                for mask, tier in ((mask_red, "STANDARD"), (mask_maj, "MAJOR")):
                    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    for cnt in contours:
                        x, y, w, h = cv2.boundingRect(cnt)
                        if min_bar_w <= w <= max_bar_w and min_bar_h <= h <= max_bar_h:
                            aspect = w / float(h)
                            if aspect >= 4.2:
                                area = cv2.contourArea(cnt)
                                fill_ratio = area / float(w * h)
                                if fill_ratio >= 0.45:
                                    screen_x = offset_x + x + (w // 2)
                                    screen_y = offset_y + y
                                    found.append((screen_x, screen_y, w, tier))

                self.raw_targets = found
                time.sleep(0.022)

    def update_smoothed_targets(self):
        """Matches detections across frames with deadzone damping and turn-blur retention."""
        detections = list(self.raw_targets)
        matched_det_indices = set()
        updated_tracks = []

        max_match_dist = max(110, int(self.width * 0.085))
        deadzone_px = 3.5

        for track in self.tracked_targets:
            best_idx = -1
            best_dist = max_match_dist

            for idx, (dx, dy, dw, dtier) in enumerate(detections):
                if idx in matched_det_indices:
                    continue
                if dtier != track["tier"]:
                    continue
                dist = math.hypot(dx - track["tx"], dy - track["ty"])
                if dist < best_dist:
                    best_dist = dist
                    best_idx = idx

            if best_idx != -1:
                matched_det_indices.add(best_idx)
                dx, dy, dw, dtier = detections[best_idx]
                track["tx"] = dx
                track["ty"] = dy
                track["tw"] = dw
                track["missed"] = 0

                move_dist = math.hypot(dx - track["x"], dy - track["y"])
                if move_dist > deadzone_px:
                    alpha = min(0.68, max(0.22, move_dist / 140.0))
                    track["x"] += (dx - track["x"]) * alpha
                    track["y"] += (dy - track["y"]) * alpha
                    track["w"] += (dw - track["w"]) * 0.25

                updated_tracks.append(track)
            else:
                track["missed"] += 1
                if track["missed"] <= 5:
                    updated_tracks.append(track)

        for idx, (dx, dy, dw, dtier) in enumerate(detections):
            if idx not in matched_det_indices:
                updated_tracks.append({
                    "x": float(dx),
                    "y": float(dy),
                    "w": float(dw),
                    "tx": float(dx),
                    "ty": float(dy),
                    "tw": float(dw),
                    "tier": dtier,
                    "missed": 0,
                })

        self.tracked_targets = updated_tracks

    def render_targets_loop(self):
        """Draws stabilized high-contrast triangulating markers above tracked targets."""
        self.canvas.delete("target_marker")

        if self.scanner_active:
            self.update_smoothed_targets()
            for track in self.tracked_targets:
                tx = int(round(track["x"]))
                ty = int(round(track["y"]))
                bar_w = int(round(track["w"]))
                tier = track["tier"]

                fill_col = "#39FF14" if tier == "STANDARD" else "#00FFFF"
                outline_col = "#FFFFFF"

                tri_half_w = 22
                tip_y = ty - 22
                top_y = ty - 48

                pts = [
                    tx - tri_half_w, top_y,
                    tx + tri_half_w, top_y,
                    tx, tip_y
                ]
                self.canvas.create_polygon(
                    pts,
                    outline=outline_col,
                    fill=fill_col,
                    width=2,
                    tags="target_marker"
                )

                inner_pts = [
                    tx - 10, top_y + 6,
                    tx + 10, top_y + 6,
                    tx, tip_y - 7
                ]
                self.canvas.create_polygon(
                    inner_pts,
                    outline="",
                    fill="#050505",
                    tags="target_marker"
                )

                half_w = max(28, bar_w // 2 + 8)
                self.canvas.create_line(
                    tx - half_w, ty - 6, tx - half_w, ty + 14,
                    fill=fill_col, width=3, tags="target_marker"
                )
                self.canvas.create_line(
                    tx + half_w, ty - 6, tx + half_w, ty + 14,
                    fill=fill_col, width=3, tags="target_marker"
                )
        else:
            self.tracked_targets = []

        self.root.after(16, self.render_targets_loop)

    def update_tetrahedron_loop(self):
        self.tetra_angle += 0.045
        self.draw_tetrahedron()
        self.root.after(30, self.update_tetrahedron_loop)

    def draw_tetrahedron(self):
        self.canvas.delete("tetra")
        _, primary, accent, _, _ = MODES[self.mode_index]

        pad = 32
        b_len = 85
        cx = pad + b_len + 46
        cy = self.height - pad - 42
        scale = 32

        s2 = math.sqrt(2)
        s6 = math.sqrt(6)
        verts = [
            (0.0, 1.0, 0.0),
            (2.0 * s2 / 3.0, -1.0 / 3.0, 0.0),
            (-s2 / 3.0, -1.0 / 3.0, s6 / 3.0),
            (-s2 / 3.0, -1.0 / 3.0, -s6 / 3.0),
        ]

        faces = [
            (0, 1, 2),
            (0, 2, 3),
            (0, 3, 1),
            (1, 3, 2),
        ]

        ay = self.tetra_angle
        ax = 0.42
        az = self.tetra_angle * 0.35

        cos_y, sin_y = math.cos(ay), math.sin(ay)
        cos_x, sin_x = math.cos(ax), math.sin(ax)
        cos_z, sin_z = math.cos(az), math.sin(az)

        rotated = []
        projected = []
        for x, y, z in verts:
            x1 = x * cos_y + z * sin_y
            z1 = -x * sin_y + z * cos_y
            y1 = y

            y2 = y1 * cos_x - z1 * sin_x
            z2 = y1 * sin_x + z1 * cos_x
            x2 = x1

            x3 = x2 * cos_z - y2 * sin_z
            y3 = x2 * sin_z + y2 * cos_z
            z3 = z2

            rotated.append((x3, y3, z3))
            persp = 1.0 / (1.0 - z3 * 0.18)
            px = cx + x3 * scale * persp
            py = cy - y3 * scale * persp
            projected.append((px, py))

        lx, ly, lz = -0.45, 0.70, 0.55
        l_len = math.sqrt(lx*lx + ly*ly + lz*lz)
        lx, ly, lz = lx / l_len, ly / l_len, lz / l_len

        face_render_list = []
        for i, j, k in faces:
            v0 = rotated[i]
            v1 = rotated[j]
            v2 = rotated[k]

            ux, uy, uz = v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2]
            vx, vy, vz = v2[0] - v0[0], v2[1] - v0[1], v2[2] - v0[2]

            nx = uy * vz - uz * vy
            ny = uz * vx - ux * vz
            nz = ux * vy - uy * vx
            n_len = math.sqrt(nx*nx + ny*ny + nz*nz) or 1.0
            nx, ny, nz = nx / n_len, ny / n_len, nz / n_len

            if nz <= 0:
                continue

            avg_z = (v0[2] + v1[2] + v2[2]) / 3.0
            dot = max(0.0, min(1.0, nx * lx + ny * ly + nz * lz))
            shade_t = 0.15 + 0.85 * dot
            fill_col = blend_colors(primary, accent, shade_t)

            pts = [projected[i], projected[j], projected[k]]
            face_render_list.append((avg_z, pts, fill_col))

        face_render_list.sort(key=lambda item: item[0])

        for _, pts, fill_col in face_render_list:
            flat_pts = [coord for pt in pts for coord in pt]
            self.canvas.create_polygon(
                flat_pts,
                fill=fill_col,
                outline="",
                tags="tetra"
            )

    def make_click_through(self):
        hwnd = win32gui.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        styles = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        styles |= win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT
        win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, styles)

    def on_cycle_mode(self, event):
        now = time.time()
        if now - self.last_mode_press > 0.25:
            self.last_mode_press = now
            self.root.after(0, self.cycle_mode)

    def on_cycle_reticle_color(self, event):
        if getattr(event, "is_keypad", False):
            now = time.time()
            if now - self.last_rcolor_press > 0.25:
                self.last_rcolor_press = now
                self.root.after(0, self.cycle_reticle_color)

    def on_toggle_scanner(self, event):
        if getattr(event, "is_keypad", False):
            now = time.time()
            if now - self.last_scan_press > 0.25:
                self.last_scan_press = now
                self.root.after(0, self.toggle_scanner)

    def on_cycle_reticle(self, event):
        if getattr(event, "is_keypad", False):
            now = time.time()
            if now - self.last_reticle_press > 0.25:
                self.last_reticle_press = now
                self.root.after(0, self.cycle_reticle)

    def on_quit_key(self, event):
        self.root.after(0, self.quit_app)

    def draw_crosshair(self, cx, cy, hud_primary, hud_accent):
        reticle = RETICLES[self.reticle_index]
        _, r_prim, r_acc = RETICLE_COLORS[self.reticle_color_index]

        primary = r_prim if r_prim else hud_primary
        accent = r_acc if r_acc else hud_accent

        if reticle == "MICRO APEX":
            r_outer = 24
            r_inner = 11
            for start_angle in (32, 122, 212, 302):
                self.canvas.create_arc(
                    cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer,
                    start=start_angle, extent=26, style="arc",
                    outline=primary, width=2
                )
            self.canvas.create_oval(
                cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner,
                outline=accent, width=1
            )
            self.canvas.create_line(cx - 34, cy, cx - 16, cy, fill=primary, width=2)
            self.canvas.create_line(cx + 16, cy, cx + 34, cy, fill=primary, width=2)
            self.canvas.create_oval(cx - 2, cy - 2, cx + 2, cy + 2, fill=accent, outline="")

        elif reticle == "NANO TRI-LOCK":
            r = 28
            pts = [
                (cx - int(r * 0.86), cy - 11),
                (cx + int(r * 0.86), cy - 11),
                (cx, cy + r),
            ]
            self.canvas.create_polygon(pts, outline=primary, fill="", width=1)
            for lx, ly in pts:
                self.canvas.create_oval(lx - 3, ly - 3, lx + 3, ly + 3, outline=primary, width=1)
                self.canvas.create_oval(lx - 1, ly - 1, lx + 1, ly + 1, fill=accent, outline="")
            self.canvas.create_oval(cx - 2, cy - 2, cx + 2, cy + 2, fill=accent, outline="")

        elif reticle == "VECTOR PINPOINT":
            self.canvas.create_line(cx - 8, cy + 7, cx, cy - 2, cx + 8, cy + 7, fill=accent, width=2)
            self.canvas.create_line(cx - 36, cy, cx - 12, cy, fill=primary, width=2)
            self.canvas.create_line(cx + 12, cy, cx + 36, cy, fill=primary, width=2)
            self.canvas.create_line(cx, cy + 12, cx, cy + 32, fill=primary, width=1)
            for idx, drop in enumerate((18, 26)):
                tick_w = 6 - (idx * 2)
                self.canvas.create_line(cx - tick_w, cy + drop, cx + tick_w, cy + drop, fill=accent, width=1)

        elif reticle == "ORBITAL RING":
            r = 22
            self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, outline=primary, width=1, dash=(4, 4))
            b_off = r + 5
            b_arm = 7
            for sx in (-1, 1):
                for sy in (-1, 1):
                    bx = cx + sx * b_off
                    by = cy + sy * b_off
                    self.canvas.create_line(bx - sx * b_arm, by, bx, by, bx, by - sy * b_arm, fill=accent, width=2)
            self.canvas.create_oval(cx - 2, cy - 2, cx + 2, cy + 2, fill=accent, outline="")

    def draw_hud(self):
        self.canvas.delete("all")
        name, primary, accent, tint_bg, alpha = MODES[self.mode_index]
        reticle_name = RETICLES[self.reticle_index]
        rcolor_name, _, _ = RETICLE_COLORS[self.reticle_color_index]
        scan_status = "ON" if self.scanner_active else "OFF"

        if self.mode_index == 0:
            self.root.configure(bg=TRANS_COLOR)
            self.canvas.configure(bg=TRANS_COLOR)
            self.root.attributes("-transparentcolor", TRANS_COLOR)
            self.root.attributes("-alpha", alpha)
        else:
            self.root.attributes("-transparentcolor", "")
            self.root.configure(bg=tint_bg)
            self.canvas.configure(bg=tint_bg)
            self.root.attributes("-alpha", alpha)

        w, h = self.width, self.height
        cx, cy = w // 2, h // 2
        pad = 32
        b_len = 85

        # Draw scanlines in all visor modes EXCEPT OPTIC: CLEAR (mode_index == 0)
        if self.mode_index != 0:
            for y in range(0, h, 6):
                self.canvas.create_line(0, y, w, y, fill=primary, width=1)

        # Outer Visor Corner Brackets
        corners = [
            [(pad, pad + b_len), (pad, pad), (pad + b_len, pad)],
            [(w - pad - b_len, pad), (w - pad, pad), (w - pad, pad + b_len)],
            [(pad, h - pad - b_len), (pad, h - pad), (pad + b_len, h - pad)],
            [(w - pad - b_len, h - pad), (w - pad, h - pad), (w - pad, h - pad - b_len)],
        ]
        for pts in corners:
            self.canvas.create_line(pts, fill=primary, width=2)

        self.draw_crosshair(cx, cy, primary, accent)
        self.draw_tetrahedron()

        # Top-Left Mode & Reticle Telemetry
        self.canvas.create_text(
            pad + 18, pad + 14,
            text=f"// {name}   [TARGET SCAN: {scan_status}]",
            anchor="w",
            font=("Consolas", 12, "bold"),
            fill=accent
        )
        self.canvas.create_text(
            pad + 18, pad + 34,
            text=f"RETICLE: {reticle_name} [{rcolor_name}]",
            anchor="w",
            font=("Consolas", 10),
            fill=primary
        )

        # Top-Right Controls
        self.canvas.create_text(
            w - pad - 18, pad + 14,
            text="[.] VISOR  [NUM 1] COLOR  [NUM 2] SCAN  [NUM 3] SHAPE  [-] EXIT",
            anchor="e",
            font=("Consolas", 10),
            fill=primary
        )

    def cycle_mode(self):
        self.mode_index = (self.mode_index + 1) % len(MODES)
        self.draw_hud()

    def cycle_reticle_color(self):
        self.reticle_color_index = (self.reticle_color_index + 1) % len(RETICLE_COLORS)
        self.draw_hud()

    def toggle_scanner(self):
        self.scanner_active = not self.scanner_active
        self.draw_hud()

    def cycle_reticle(self):
        self.reticle_index = (self.reticle_index + 1) % len(RETICLES)
        self.draw_hud()

    def quit_app(self):
        self.running = False
        keyboard.unhook_all()
        self.root.quit()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = DestinyVisor()
    app.run()
