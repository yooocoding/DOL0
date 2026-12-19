"""
DOL0 - ambient sound generator.

One file, two modes:
  * device mode  - on the Raspberry Pi, slider read from MCP3008 channel 0,
                   keys / encoder come from the Adafruit MacroPad as keystrokes.
  * sim mode     - anywhere else (or `python3 hello.py --sim`), the GUI mirrors
                   the physical device so it can be rehearsed with mouse/keyboard.

Physical layout that the GUI mirrors:
  OLED (top-left)   encoder (top-right)
  3x4 keys          slider (right, rows 1-2)
                    reset button (right, rows 3-4)

Controls (both modes accept the keyboard, sim adds the mouse):
  a-l            press key 1-12 of the current bank (select + start looping)
  o / p          previous / next bank (no wrap)           == encoder left / right
  z              reset all volumes to 0                   == encoder press
  up / down      nudge slider (sim only)
  v              toggle "device view" (hide names/volumes, like the real caps)
  esc            quit

  mouse: click a key, drag the slider, click encoder left/right half or scroll
         to change bank, click encoder centre or the copper button to reset.

Editing banks from the GUI (sim only):
  drop an audio file (mp3/wav/ogg) from Finder onto a key, or right-click a
  key to pick a file. The file is copied next to this script, the title is
  asked for, and the layout is saved to banks.json. Backspace while hovering
  a key clears it. banks.json is read on every start, on the Pi as well, so
  the device always plays what you laid out here.

Sounds are decoded on first press (lazy), so unused banks cost no memory.
"""
import sys
import os
import math
import json
import time
import shutil
import queue
import threading
import subprocess
import pygame

os.chdir(os.path.dirname(os.path.abspath(__file__)))   # sound files live next to this script

# ---------------------------------------------------------------- hardware --
SIM = "--sim" in sys.argv
pot = None
if not SIM:
    try:
        from gpiozero import MCP3008
        pot = MCP3008(channel=0)
    except Exception as e:  # not on a Pi, or SPI not wired
        print(f"[DOL0] hardware not available ({e.__class__.__name__}), running in sim mode")
        SIM = True

# ------------------------------------------------------------------ audio ---
pygame.init()
pygame.mixer.init()

KEYS = [pygame.K_a, pygame.K_b, pygame.K_c,
        pygame.K_d, pygame.K_e, pygame.K_f,
        pygame.K_g, pygame.K_h, pygame.K_i,
        pygame.K_j, pygame.K_k, pygame.K_l]

# Built-in layout, used when banks.json does not exist yet.
BANKS = {
    'O': {
        'name': "Natural Sounds",
        'files': ["light-rain.mp3", "waves.mp3", "underwater.mp3",
                  "fire.mp3", "thunder.mp3", "wind.mp3",
                  "seals_fishermans_wharf.mp3", "cricket.mp3", "parrot.mp3",
                  "cat.mp3", "foghorn_goldengatebridge.mp3", "muyu.mp3"],
        'titles': ["Rain", "Waves", "Underwater",
                   "Fire", "Thunder", "Wind",
                   "Seal", "Cricket", "Parrots",
                   "Cat", "Foghorn", "Wooden Fish"],
    },
    'P': {
        'name': "Artificial Sounds",
        'files': ["bart_announcement.mp3", "street.mp3", "barbershop.mp3",
                  "typewriter.mp3", "ferry_announcement.mp3", "train.mp3",
                  "muni_bus.mp3", "bart_short.mp3", "cablecar.mp3",
                  "bells.mp3", "landing_in_sf.mp3", "muyu.mp3"],
        'titles': ["Cafe", "Street", "Barbershop",
                   "Typewriter", "Ferry", "Train",
                   "Muni", "Bart", "Cablecar",
                   "Chimes", "Landing", "Wooden Fish"],
    },
    'Q': {
        'name': "Bank 3",
        'files': [None] * 12,          # fill in: 12 filenames, None = empty key
        'titles': [""] * 12,
    },
}
BANK_ORDER = ['O', 'P', 'Q']
CONFIG = "banks.json"
AUDIO_EXT = (".mp3", ".wav", ".ogg")


def save_config():
    data = [{"id": b, "name": BANKS[b]['name'],
             "keys": [{"file": f, "title": t}
                      for f, t in zip(BANKS[b]['files'], BANKS[b]['titles'])]}
            for b in BANK_ORDER]
    with open(CONFIG, "w") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    try:
        export_names_to_macropad()
    except Exception as e:
        print(f"[DOL0] could not update MacroPad names: {e}")


def export_names_to_macropad(force=False):
    """Write bank names onto the MacroPad's CIRCUITPY drive, if it is mounted.

    The board reloads itself when the file changes, so its OLED always shows
    the same names as banks.json. Nothing happens if the drive is not found.
    """
    import glob
    candidates = ["/Volumes/CIRCUITPY", "/media/CIRCUITPY", "/mnt/CIRCUITPY"]
    candidates += glob.glob("/media/*/CIRCUITPY") + glob.glob("/run/media/*/CIRCUITPY")
    drives = [d for d in candidates if os.path.isdir(d)]
    if not drives:
        return None
    payload = json.dumps([{"name": BANKS[b]['name'], "titles": BANKS[b]['titles']}
                          for b in BANK_ORDER])
    target = os.path.join(drives[0], "dol0_names.json")
    if not force:
        try:
            with open(target) as fh:
                if fh.read() == payload:
                    return target                   # unchanged: don't trigger a reload
        except OSError:
            pass
    with open(target, "w") as fh:
        fh.write(payload)
    return target


def load_config():
    global BANKS, BANK_ORDER
    with open(CONFIG) as fh:
        data = json.load(fh)
    BANKS = {}
    BANK_ORDER = []
    for b in data:
        keys = (b['keys'] + [{"file": None, "title": ""}] * 12)[:12]
        BANKS[b['id']] = {'name': b['name'],
                          'files': [k.get('file') or None for k in keys],
                          'titles': [k.get('title') or "" for k in keys]}
        BANK_ORDER.append(b['id'])


if os.path.exists(CONFIG):
    try:
        load_config()
    except Exception as e:
        print(f"[DOL0] could not read {CONFIG} ({e}), using built-in banks")
else:
    save_config()          # first run: write the built-in layout so it can be edited

# Startup report, so a mismatch between Mac and Pi is obvious in the terminal.
print(f"[DOL0] {os.getcwd()}  config={CONFIG}  banks={len(BANK_ORDER)}")
for b in BANK_ORDER:
    used = [f for f in BANKS[b]['files'] if f]
    missing = [f for f in used if not os.path.exists(f)]
    print(f"[DOL0]   {BANKS[b]['name']}: {len(used)} sounds"
          + (f"  MISSING FILES: {missing}" if missing else ""))
try:
    _t = export_names_to_macropad(force=True)   # always reload the board at start so both sit on bank 1
    print(f"[DOL0] MacroPad names -> {_t}" if _t else "[DOL0] MacroPad drive not mounted, OLED names not updated")
except Exception as e:
    print(f"[DOL0] could not update MacroPad names: {e}")

# Every (bank, key) pair gets its own Channel and remembered volume, so
# switching banks never interrupts what is already playing. The Sound itself
# is decoded the first time the key is pressed.
pygame.mixer.set_num_channels(12 * len(BANK_ORDER))   # one channel per sound
sounds = {}
channels = {}
volumes = {}
for b_index, bank in enumerate(BANK_ORDER):
    for k_index, key in enumerate(KEYS):
        slot = (bank, key)
        sounds[slot] = None
        channels[slot] = pygame.mixer.Channel(b_index * 12 + k_index)
        volumes[slot] = 0.0


def slot_file(slot):
    bank, key = slot
    return BANKS[bank]['files'][KEYS.index(key)]


def get_sound(slot):
    if sounds[slot] is None and slot_file(slot):
        try:
            sounds[slot] = pygame.mixer.Sound(slot_file(slot))
        except Exception as e:                       # file missing on this machine
            say(f"cannot load {slot_file(slot)}: {e}")
    return sounds[slot]


current_bank = BANK_ORDER[0]
current_slot = None        # (bank, key) that the slider is controlling
slider_value = 0.0         # 0..1, absolute position of the fader
encoder_angle = 0.0        # cosmetic, degrees
RESET_SECONDS = 3.0       # reset fades everything to silence over this long
reset_from = {}           # slot -> volume it had when reset was pressed (while fading out)
reset_start = 0.0         # time of that reset
FADE_SECONDS = 1.5        # a newly pressed key glides to the slider level over this long
fade_from = 0.0           # volume the selected sound had when its key was pressed
fade_start = 0.0          # time of that key press
toast = ("", 0.0)          # (message, expiry time) shown in the help area


def say(msg, seconds=3.0):
    global toast
    toast = (msg, time.time() + seconds)
    print("[DOL0]", msg)


# -------------------------------------------------------------------- GUI ---
W, H = 640, 790
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("DOL0" + ("  [sim]" if SIM else ""))
clock = pygame.time.Clock()

CASE = (247, 246, 242)        # white 3D-printed case
PCB = (24, 24, 26)            # dark board showing behind OLED / encoder
HOUSING = (226, 225, 220)     # clear switch housings
HOUSING_EDGE = (205, 204, 198)
KEY = (222, 70, 42)           # red-orange caps
KEY_LIT = (255, 112, 74)
KEY_EDGE = (168, 44, 26)
KEY_TEXT = (255, 240, 232)
OLED_BG = (5, 8, 14)
OLED_FG = (130, 190, 255)
ENCODER = (20, 20, 20)
COPPER = (190, 120, 60)
METAL = (200, 200, 198)
METAL_EDGE = (150, 150, 148)
SLIDER_TRACK = (40, 40, 40)
INK = (60, 60, 60)            # labels on the white case
INK_SOFT = (165, 165, 160)
INK_RED = KEY
INK_CASE = (150, 150, 145)    # help text

f_oled_big = pygame.font.Font(None, 34)
f_oled_small = pygame.font.Font(None, 22)
f_key = pygame.font.Font(None, 22)
f_key_small = pygame.font.Font(None, 17)
f_vol = pygame.font.Font(None, 24)
f_help = pygame.font.Font(None, 20)

# geometry (mirrors the photo: keys in 3 columns, controls in a 4th column)
KEY_R = 44
KEY_PITCH = 130
KEY_X0, KEY_Y0 = 125, 245
KEY_CENTERS = [(KEY_X0 + (i % 3) * KEY_PITCH, KEY_Y0 + (i // 3) * KEY_PITCH)
               for i in range(12)]
OLED_RECT = pygame.Rect(40, 40, 300, 120)
ENC_CENTER, ENC_R = (540, 100), 42
SLIDER_X, SLIDER_TOP, SLIDER_BOT = 540, 215, 545
SLIDER_CAP = (44, 22)
RESET_CENTER, RESET_R = (540, 635), 34
PCB_RECT = pygame.Rect(20, 20, W - 40, 160)

show_labels = True
dragging_slider = False


def key_at(pos):
    for i, (cx, cy) in enumerate(KEY_CENTERS):
        if math.hypot(pos[0] - cx, pos[1] - cy) <= KEY_R:
            return KEYS[i]
    return None


def slider_hit(pos):
    return abs(pos[0] - SLIDER_X) <= 30 and SLIDER_TOP - 15 <= pos[1] <= SLIDER_BOT + 15


def slider_from_mouse_y(y):
    return max(0.0, min(1.0, (SLIDER_BOT - y) / (SLIDER_BOT - SLIDER_TOP)))


# ---------------------------------------------------------------- actions ---
def press_key(key):
    """MacroPad key: select this sound and make sure it is looping."""
    global current_slot, fade_from, fade_start
    slot = (current_bank, key)
    if not slot_file(slot):
        return                                  # empty key
    snd = get_sound(slot)
    if snd is None:
        return                                  # could not load, message already shown
    reset_from.pop(slot, None)              # pressed again during a reset: it is back in play
    if slot != current_slot:                # newly selected: fade toward the slider
        fade_from = volumes[slot]
        fade_start = time.time()
    current_slot = slot
    ch = channels[slot]
    if not ch.get_busy():
        ch.set_volume(volumes[slot])
        ch.play(snd, loops=-1)


def step_bank(delta):
    """Encoder rotation: previous / next bank, stops at both ends."""
    global current_bank, encoder_angle
    i = BANK_ORDER.index(current_bank) + delta
    i = max(0, min(len(BANK_ORDER) - 1, i))
    if BANK_ORDER[i] != current_bank:
        encoder_angle += 30 * delta
        current_bank = BANK_ORDER[i]


def reset_all():
    """Encoder press on the device: silence everything, keep sounds looping."""
    global current_slot, reset_from, reset_start
    reset_from = {slot: v for slot, v in volumes.items() if v > 0}
    reset_start = time.time()               # the main loop fades them out
    current_slot = None
    print("Restart")


# ---------------------------------------------------------------- editing ---
def pretty_title(path):
    name = os.path.splitext(os.path.basename(path))[0]
    return name.replace("_", " ").replace("-", " ").strip().title()


def import_audio(path):
    """Copy an audio file next to the script; returns the local filename."""
    if not path.lower().endswith(AUDIO_EXT):
        raise ValueError("only mp3 / wav / ogg")
    name = os.path.basename(path)
    if os.path.abspath(path) == os.path.abspath(name):
        return name                                   # already in the project folder
    base, ext = os.path.splitext(name)
    n = 1
    while os.path.exists(name) and not (os.path.getsize(name) == os.path.getsize(path)):
        n += 1
        name = f"{base}_{n}{ext}"
    if not os.path.exists(name):
        shutil.copy2(path, name)
    return name


def assign_sound(slot, path, title=None):
    global current_slot
    try:
        local = import_audio(path)
        test = pygame.mixer.Sound(local)              # make sure pygame can decode it
    except Exception as e:
        say(f"cannot use {os.path.basename(path)}: {e}")
        return
    bank, key = slot
    i = KEYS.index(key)
    channels[slot].stop()
    sounds[slot] = test
    volumes[slot] = 0.0
    if current_slot == slot:
        current_slot = None
    BANKS[bank]['files'][i] = local
    BANKS[bank]['titles'][i] = title or pretty_title(local)
    save_config()
    say(f"{BANKS[bank]['titles'][i]}  ->  bank {BANK_ORDER.index(bank) + 1}, key {i + 1}")


def clear_sound(slot):
    global current_slot
    bank, key = slot
    i = KEYS.index(key)
    if not slot_file(slot):
        return
    channels[slot].stop()
    sounds[slot] = None
    volumes[slot] = 0.0
    if current_slot == slot:
        current_slot = None
    old = BANKS[bank]['titles'][i]
    BANKS[bank]['files'][i] = None
    BANKS[bank]['titles'][i] = ""
    save_config()
    say(f"cleared {old}")


# Native dialogs. Tk cannot be created inside a pygame process on macOS
# (SDL owns NSApplication and Tk aborts), so on macOS we use the system
# dialogs through osascript, and elsewhere run tkinter in a subprocess.
# Either way the dialog runs in a worker thread and the result is handed
# back to the main loop through `dialog_results`.
dialog_results = queue.Queue()
dialog_thread = None

TK_HELPER = r"""
import sys, json
import tkinter as tk
from tkinter import filedialog, simpledialog
kind, arg = sys.argv[1], sys.argv[2]
root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True); root.update()
if kind == "file":
    out = filedialog.askopenfilename(parent=root, title=arg,
                                     filetypes=[("audio", "*.mp3 *.wav *.ogg"), ("all files", "*.*")])
else:
    out = simpledialog.askstring("Title", "Name shown on the key / OLED:", initialvalue=arg, parent=root)
print(json.dumps(out or ""))
"""


def _osascript(script):
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""     # cancel -> non-zero


def _tk_subprocess(kind, arg):
    r = subprocess.run([sys.executable, "-c", TK_HELPER, kind, arg], capture_output=True, text=True)
    try:
        return json.loads(r.stdout.strip() or '""')
    except ValueError:
        return ""


def _as(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def native_choose_file(prompt):
    if sys.platform == "darwin":
        return _osascript(f'POSIX path of (choose file with prompt {_as(prompt)} '
                          f'of type {{"public.audio"}})')
    return _tk_subprocess("file", prompt)


def native_ask_text(default):
    if sys.platform == "darwin":
        return _osascript(f'text returned of (display dialog "Name shown on the key / OLED:" '
                          f'default answer {_as(default)} with title "Title")')
    return _tk_subprocess("title", default)


def ask_file_and_title(slot):
    """Open the file picker (and title prompt) in a worker thread."""
    global dialog_thread
    if dialog_thread is not None and dialog_thread.is_alive():
        say("a dialog is already open")
        return
    bank, key = slot
    prompt = f"Sound for bank {BANK_ORDER.index(bank) + 1}, key {KEYS.index(key) + 1}"

    def work():
        try:
            path = native_choose_file(prompt)
            title = native_ask_text(pretty_title(path)) if path else None
            dialog_results.put((slot, path, title))
        except Exception as e:
            dialog_results.put((slot, None, f"dialog failed: {e}"))

    dialog_thread = threading.Thread(target=work, daemon=True)
    dialog_thread.start()


def poll_dialogs():
    """Called from the main loop: apply any finished dialog."""
    while True:
        try:
            slot, path, title = dialog_results.get_nowait()
        except queue.Empty:
            return
        if path:
            assign_sound(slot, path, title or None)
        elif title:
            say(title)


# ---------------------------------------------------------------- drawing ---
def draw_oled():
    pygame.draw.rect(screen, OLED_BG, OLED_RECT, border_radius=4)
    pygame.draw.rect(screen, (70, 70, 70), OLED_RECT, 2, border_radius=4)
    bank = BANKS[current_bank]
    head = f_oled_small.render(bank['name'], True, OLED_FG)
    screen.blit(head, (OLED_RECT.x + 14, OLED_RECT.y + 12))
    if current_slot:
        b, key = current_slot
        title = BANKS[b]['titles'][KEYS.index(key)]
        if b != current_bank:
            title += f"  (bank {BANK_ORDER.index(b) + 1})"
        line = f_oled_big.render(title, True, OLED_FG)
        pct = f_oled_small.render(f"{int(volumes[current_slot] * 100)}%", True, OLED_FG)
        screen.blit(line, (OLED_RECT.x + 14, OLED_RECT.y + 44))
        screen.blit(pct, (OLED_RECT.x + 14, OLED_RECT.y + 84))
    else:
        line = f_oled_small.render("press a key", True, (70, 100, 140))
        screen.blit(line, (OLED_RECT.x + 14, OLED_RECT.y + 50))


def draw_keys():
    for i, (cx, cy) in enumerate(KEY_CENTERS):
        slot = (current_bank, KEYS[i])
        active = slot == current_slot
        playing = volumes[slot] > 0.001
        # clear switch housing
        pygame.draw.rect(screen, HOUSING, (cx - 50, cy - 50, 100, 100), border_radius=6)
        pygame.draw.rect(screen, HOUSING_EDGE, (cx - 50, cy - 50, 100, 100), 2, border_radius=6)
        if not slot_file(slot):                 # empty key: bare cap, no label
            pygame.draw.circle(screen, HOUSING_EDGE, (cx, cy), KEY_R, 2)
            continue
        # keycap
        pygame.draw.circle(screen, KEY_LIT if active else KEY, (cx, cy), KEY_R)
        pygame.draw.circle(screen, (255, 210, 190) if active else KEY_EDGE, (cx, cy), KEY_R, 3)
        if playing and not active:
            pygame.draw.circle(screen, KEY, (cx, cy), KEY_R + 5, 2)
        if show_labels:
            title = BANKS[current_bank]['titles'][i]
            t = f_key.render(title, True, KEY_TEXT)
            if t.get_width() > 2 * KEY_R - 10:           # long title: smaller font
                t = f_key_small.render(title, True, KEY_TEXT)
            screen.blit(t, (cx - t.get_width() // 2, cy - t.get_height() // 2))
            v = f_vol.render(f"{int(volumes[slot] * 100)}%", True,
                             INK_RED if playing else INK_SOFT)
            screen.blit(v, (cx - v.get_width() // 2, cy + KEY_R + 10))


def draw_encoder():
    cx, cy = ENC_CENTER
    pygame.draw.circle(screen, (70, 70, 70), (cx, cy), ENC_R + 6)
    pygame.draw.circle(screen, ENCODER, (cx, cy), ENC_R)
    a = math.radians(encoder_angle - 90)
    pygame.draw.line(screen, (230, 230, 230), (cx, cy),
                     (cx + math.cos(a) * (ENC_R - 8), cy + math.sin(a) * (ENC_R - 8)), 4)
    if show_labels:
        n = len(BANK_ORDER)
        for i, bank in enumerate(BANK_ORDER):
            t = f_help.render(str(i + 1), True, INK_RED if bank == current_bank else INK_SOFT)
            x = cx + (i - (n - 1) / 2) * 26
            screen.blit(t, (x - t.get_width() // 2, cy + ENC_R + 12))


def draw_slider():
    frame = pygame.Rect(SLIDER_X - 22, SLIDER_TOP - 22, 44, SLIDER_BOT - SLIDER_TOP + 44)
    pygame.draw.rect(screen, METAL, frame, border_radius=4)
    pygame.draw.rect(screen, METAL_EDGE, frame, 2, border_radius=4)
    pygame.draw.rect(screen, SLIDER_TRACK, (SLIDER_X - 4, SLIDER_TOP, 8, SLIDER_BOT - SLIDER_TOP), border_radius=3)
    y = SLIDER_BOT - slider_value * (SLIDER_BOT - SLIDER_TOP)
    cap = pygame.Rect(0, 0, *SLIDER_CAP)
    cap.center = (SLIDER_X, y)
    pygame.draw.rect(screen, KEY, cap, border_radius=5)
    pygame.draw.rect(screen, KEY_EDGE, cap, 2, border_radius=5)
    if show_labels:
        t = f_help.render(f"{int(slider_value * 100)}", True, INK)
        screen.blit(t, (SLIDER_X - t.get_width() // 2, SLIDER_BOT + 28))


def draw_reset():
    cx, cy = RESET_CENTER
    pygame.draw.rect(screen, PCB, (cx - 46, cy - 46, 92, 92), border_radius=8)
    pygame.draw.circle(screen, COPPER, (cx, cy), RESET_R)
    pygame.draw.circle(screen, (240, 190, 140), (cx - 10, cy - 12), 10)
    if show_labels:
        t = f_help.render("reset", True, INK)
        screen.blit(t, (cx - t.get_width() // 2, cy + RESET_R + 12))


def draw_help():
    if SIM:
        lines = ["SIM  -  click key / drag slider / scroll encoder     drop file or right-click key: assign sound     backspace over key: clear",
                 "keys a-l   o/p prev/next bank   z reset   up/down slider   v device view   esc quit"]
    else:
        lines = ["DEVICE  -  slider from MCP3008",
                 "keys a-l   o/p prev/next bank   z reset   v device view   esc quit"]
    msg, until = toast
    if time.time() < until:
        lines[0] = msg
    for i, line in enumerate(lines):
        t = f_help.render(line, True, INK_RED if (i == 0 and time.time() < until) else INK_CASE)
        screen.blit(t, (30, 735 + i * 20))


def draw():
    screen.fill(CASE)
    pygame.draw.rect(screen, PCB, PCB_RECT, border_radius=10)
    draw_oled()
    draw_encoder()
    draw_keys()
    draw_slider()
    draw_reset()
    draw_help()


# ------------------------------------------------------------------ loop ----
# Slider smoothing. The fader wiring is old, so the raw reading trembles.
# Median of the last readings drops single spikes; the hysteresis band keeps
# the volume perfectly still while the hand is not moving.
SLIDER_WINDOW = 7        # readings in the median (7 = about 0.1 s)
SLIDER_BAND = 0.02       # tremble smaller than 2 % of the travel is ignored
_slider_hist = []
_slider_pos = None


def read_slider():
    global _slider_pos
    try:
        raw = pot.value
    except Exception:
        raw = _slider_hist[-1] if _slider_hist else 0.0     # bad read: keep last
    _slider_hist.append(raw)
    if len(_slider_hist) > SLIDER_WINDOW:
        _slider_hist.pop(0)
    med = sorted(_slider_hist)[len(_slider_hist) // 2]
    if _slider_pos is None:
        _slider_pos = med
    elif med > _slider_pos + SLIDER_BAND:
        _slider_pos = med - SLIDER_BAND
    elif med < _slider_pos - SLIDER_BAND:
        _slider_pos = med + SLIDER_BAND
    # stretch so both ends still reach 0 and 1 despite the band
    return max(0.0, min(1.0, (_slider_pos - SLIDER_BAND) / (1 - 2 * SLIDER_BAND)))


running = True
while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                running = False
            elif event.key == pygame.K_z:
                reset_all()
            elif event.key == pygame.K_o:
                step_bank(-1)
            elif event.key == pygame.K_p:
                step_bank(+1)
            elif event.key == pygame.K_v:
                show_labels = not show_labels
            elif SIM and event.key == pygame.K_BACKSPACE:
                key = key_at(pygame.mouse.get_pos())
                if key is not None:
                    clear_sound((current_bank, key))
            elif event.key in KEYS:
                press_key(event.key)

        elif SIM and event.type == pygame.DROPFILE:
            key = key_at(pygame.mouse.get_pos())
            if key is not None:
                assign_sound((current_bank, key), event.file)
            else:
                say("drop the file onto a key")

        elif SIM and event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            key = key_at(event.pos)
            if key is not None:
                ask_file_and_title((current_bank, key))

        elif SIM and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            key = key_at(pos)
            if key is not None:
                press_key(key)
            elif slider_hit(pos):
                dragging_slider = True
                slider_value = slider_from_mouse_y(pos[1])
            elif math.hypot(pos[0] - ENC_CENTER[0], pos[1] - ENC_CENTER[1]) <= ENC_R:
                if abs(pos[0] - ENC_CENTER[0]) <= 14:
                    reset_all()                     # encoder press
                else:
                    step_bank(-1 if pos[0] < ENC_CENTER[0] else +1)
            elif math.hypot(pos[0] - RESET_CENTER[0], pos[1] - RESET_CENTER[1]) <= RESET_R:
                reset_all()

        elif SIM and event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            dragging_slider = False

        elif SIM and event.type == pygame.MOUSEMOTION and dragging_slider:
            slider_value = slider_from_mouse_y(event.pos[1])

        elif SIM and event.type == pygame.MOUSEWHEEL:
            step = event.x if event.x else event.y
            if step < 0:
                step_bank(-1)
            elif step > 0:
                step_bank(+1)

    if SIM:
        held = pygame.key.get_pressed()
        if held[pygame.K_UP]:
            slider_value = min(1.0, slider_value + 0.01)
        if held[pygame.K_DOWN]:
            slider_value = max(0.0, slider_value - 0.01)
    else:
        slider_value = read_slider()

    # reset in progress: everything it caught glides down to silence
    if reset_from:
        k = min(1.0, (time.time() - reset_start) / RESET_SECONDS)
        for slot, v0 in reset_from.items():
            volumes[slot] = v0 * (1.0 - k)
            channels[slot].set_volume(volumes[slot])
        if k >= 1.0:
            reset_from = {}

    # the fader is absolute: whatever sound is selected follows it every frame
    if current_slot is not None:
        k = min(1.0, (time.time() - fade_start) / FADE_SECONDS)
        v = fade_from + (slider_value - fade_from) * k
        volumes[current_slot] = v
        channels[current_slot].set_volume(v)

    if SIM:
        poll_dialogs()

    draw()
    pygame.display.flip()
    clock.tick(60)

pygame.quit()
