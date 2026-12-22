# radars
Useful HTML and python radars off ai


<img width="2597" height="1200" alt="androidwallpaper" src="https://github.com/user-attachments/assets/f7c824a0-d042-4254-bf5d-278f00e432c1" />




<img width="1845" height="728" alt="ezgif-643d1cfdbd7c603c" src="https://github.com/user-attachments/assets/79d36ab4-19c0-49d0-afc5-3b011a19c6ed" />



gif has colors messed up cuz i had to compress it and crop and resize since github stupidly wont allow more than 10 megabytes lol


update (tactical visor - nameplate tuned for destiny with screenshot on personal user machine, will probably not work on anyone elses)

# Destiny Tactical Visor (v7)

scanlines:
<img width="1920" height="1080" alt="image" src="https://github.com/user-attachments/assets/8dab31f6-5e39-450b-a926-dced1f2008dc" />

new! jitter config (numpad 4)

<img width="1920" height="1080" alt="image" src="https://github.com/user-attachments/assets/973d0cad-3147-4ed3-b7b4-ca9b42f16b49" />



A custom, click-through tactical Heads-Up Display (HUD) overlay built in Python for **Destiny 2**. This tool combines transparent window rendering, real-time screen capture, and computer vision to add customizable crosshairs, elemental visor tints, and automated enemy health-bar tracking on top of your gameplay.
now with color picker on key: numpad "+"
<img width="3440" height="1440" alt="image" src="https://github.com/user-attachments/assets/a77bde97-f3f3-413f-8402-701eb356dcea" />



---

## 🎯 Purpose & Features

This script acts as an external visual enhancement tool designed to improve target clarity and customize your on-screen aesthetic:

* **Custom Sci-Fi Crosshairs:** Supplement or replace your in-game aiming point with 4 distinct geometric reticle shapes and 7 color presets.
* **Elemental Visor Filters:** Apply full-screen color tints and subtle scanline effects inspired by *Destiny 2* subclasses (**Solar**, **Void**, **Arc**, **Stasis**, and **Strand**).
* **Automated Target Highlighting:** Uses real-time computer vision to detect enemy health bars on screen and render high-contrast chevron markers above them during chaotic combat.
* **3D HUD Telemetry:** Features a real-time, rotating 3D tetrahedron rendered in the bottom-left corner with directional lighting and backface culling.

---

## ⚙️ How It Works: Core Mechanics

### 1. Click-Through Overlay Engine
The visual layer is built using Python's built-in `tkinter` library. The script initializes a borderless window (`overrideredirect(True)`) that spans the entire primary monitor and stays locked above all other applications (`-topmost`). To prevent the overlay from intercepting mouse clicks during gameplay, it leverages the Windows API via `win32gui` to apply `WS_EX_LAYERED` and `WS_EX_TRANSPARENT` flags, making the window completely click-through.

### 2. Computer Vision Target Scanner
Rather than reading game memory or modifying files, the program performs non-intrusive visual detection in a dedicated background thread (`passive_scan_worker`):
* **High-Speed Screen Capture:** Using `mss`, it captures a central region of the screen (68% width × 60% height) at roughly 45 FPS.
* **HSV Color Filtering:** OpenCV (`cv2`) converts captured frames into HSV color space to isolate specific red hues (standard enemies) and yellow/orange hues (major/elite enemies).
* **Morphological Shape Validation:** It applies morphological closing to bridge UI scanline gaps, then filters contours by width, height, aspect ratio (at least 4.2× wider than tall), and pixel density to confirm valid horizontal health bars.

### 3. Motion Smoothing & Rendering
To eliminate frame-to-frame jitter from raw computer vision detections, the `update_smoothed_targets` pipeline tracks health bars across consecutive frames:
* Applies a **3.5-pixel deadzone** to ignore minor visual noise.
* Uses **distance-based interpolation** so markers glide smoothly toward moving targets.
* Retains active targets for up to **5 missed frames** to prevent flickering during rapid camera turns.

---

## 🎮 Controls & Hotkeys

Global keyboard hooks (`keyboard` library) allow you to toggle features on the fly while in-game:

| Key | Action |
| :--- | :--- |
| `.` *(Period)* | Cycle through the 6 elemental visor tints & scanline modes |
| `Num 1` | Cycle crosshair colors |
| `Num 3` | Cycle crosshair geometric shapes |
| `Num 2` | Toggle the enemy health-bar scanner ON / OFF |
| `Num 4` | glitch/jitter options |
| `Num +` | scanline rgb color wheel |
| `-` *(Minus)* | Safely close the overlay and unhook keyboard listeners |

---

## 🛠️ Prerequisites & Setup

> **OS Requirement:** Windows only (relies on `pywin32` for click-through window transparency).

1. **Install required dependencies:**
   ```bash
   pip install opencv-python numpy mss keyboard pywin32
   ```

2. **Run the overlay:**
   ```bash
   python Destiny_Tactical_Visor-v7_ukVEIk.py
   ```
   *(Note: Run your terminal or IDE as Administrator if global hotkeys do not register while the game is focused.)*

---

## ⚠️ Disclaimer

While this script only reads screen pixels externally and does not inject code or modify game memory, online multiplayer games like *Destiny 2* enforce strict Terms of Service and anti-cheat policies. Use automated visual overlays at your own discretion.



