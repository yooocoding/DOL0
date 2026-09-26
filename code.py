# DOL0 - Adafruit MacroPad firmware (CircuitPython)
#
# Keys 1-12 send a-l, encoder right/left send p/o (next/previous bank),
# encoder press sends z (reset). The OLED shows the current bank and the
# last pressed sound.
#
# Names come from /dol0_names.json, which hello.py writes onto this drive
# whenever the banks change (the board reloads itself when the file is
# saved). If the file is missing, the DEFAULT_BANKS below are used.
import json
import time
from adafruit_macropad import MacroPad

macropad = MacroPad()

KEYCODES = [
    macropad.Keycode.A, macropad.Keycode.B, macropad.Keycode.C,
    macropad.Keycode.D, macropad.Keycode.E, macropad.Keycode.F,
    macropad.Keycode.G, macropad.Keycode.H, macropad.Keycode.I,
    macropad.Keycode.J, macropad.Keycode.K, macropad.Keycode.L,
]

DEFAULT_BANKS = [
    {"name": "Natural Sounds",
     "titles": ["Rain", "Waves", "Underwater", "Fire", "Thunder", "Wind",
                "Seal", "Cricket", "Parrots", "Cat", "Foghorn", "Wooden Fish"]},
    {"name": "Artificial Sounds",
     "titles": ["Cafe", "Street", "Barbershop", "Typewriter", "Ferry", "Train",
                "Muni", "Bart", "Cablecar", "Chimes", "Landing", "Wooden Fish"]},
    {"name": "Bank 3",
     "titles": ["Deyoung Intro", "Sfsymphonyclap", "Sfpride", "Haightaccordion",
                "Goldengatebridge", "", "", "", "", "", "", "San Francisco Waltz"]},
]

try:
    with open("/dol0_names.json") as f:
        BANKS = json.load(f)
    source = "dol0_names.json"
except Exception:
    BANKS = DEFAULT_BANKS
    source = "built-in names"

bank = 0
last_title = ""
display = None


def redraw():
    """Rebuild the OLED: bank name as title, last sound below."""
    global display
    display = macropad.display_text(title="%d/%d  %s" % (bank + 1, len(BANKS), BANKS[bank]["name"]))
    display[1].text = last_title
    display.show()


redraw()
print("DOL0 macropad ready,", source)

last_encoder = macropad.encoder

while True:
    # --- keys -------------------------------------------------------------
    event = macropad.keys.events.get()
    if event and event.pressed and event.key_number < 12:
        k = event.key_number
        macropad.keyboard.send(KEYCODES[k])
        title = BANKS[bank]["titles"][k] if k < len(BANKS[bank]["titles"]) else ""
        last_title = title if title else "(empty key)"
        redraw()

    # --- encoder rotation: step banks, hello.py clamps the same way ---------
    position = macropad.encoder
    delta = position - last_encoder
    if delta > 0:
        macropad.keyboard.send(macropad.Keycode.P)
        bank = min(bank + 1, len(BANKS) - 1)
        redraw()
    elif delta < 0:
        macropad.keyboard.send(macropad.Keycode.O)
        bank = max(bank - 1, 0)
        redraw()
    last_encoder = position

    # --- encoder press: reset all volumes ----------------------------------
    macropad.encoder_switch_debounced.update()
    if macropad.encoder_switch_debounced.pressed:
        macropad.keyboard.send(macropad.Keycode.Z)
        last_title = "reset"
        redraw()

    time.sleep(0.02)
