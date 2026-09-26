import time
from adafruit_macropad import MacroPad

macropad = MacroPad()

last_key_pressed = None
last_encoder_delta = 0

current_state = 'O'  # Start with 'O'
last_encoder_value = macropad.encoder

# Function to send keyboard shortcut (CTRL+ALT+W)
def send_keyboard_shortcut():
    macropad.keyboard.press(macropad.Keycode.CONTROL, macropad.Keycode.ALT, macropad.Keycode.W)
    time.sleep(0.1)  # Adjust delay as needed
    macropad.keyboard.release_all()

while True:
    # Check if any key is pressed
    key_event = macropad.keys.events.get()
    if key_event and key_event.pressed:
        if key_event.key_number == 0:
            macropad.keyboard.send(macropad.Keycode.A)
            last_key_pressed = "A"
            print("Rain/Cafe")
        elif key_event.key_number == 1:
            macropad.keyboard.send(macropad.Keycode.B)
            last_key_pressed = "B"
            print("Waves/Train")
        elif key_event.key_number == 2:
            macropad.keyboard.send(macropad.Keycode.C)
            last_key_pressed = "C"
            print("Underwater/Bar")
        elif key_event.key_number == 3:
            macropad.keyboard.send(macropad.Keycode.D)
            last_key_pressed = "D"
            print("Fire/Typewriter")
        elif key_event.key_number == 4:
            macropad.keyboard.send(macropad.Keycode.E)
            last_key_pressed = "E"
            print("Thunder/Pen")
        elif key_event.key_number == 5:
            macropad.keyboard.send(macropad.Keycode.F)
            last_key_pressed = "F"
            print("Wind/Clock")
        elif key_event.key_number == 6:
            macropad.keyboard.send(macropad.Keycode.G)
            last_key_pressed = "G"
            print("Bird/Subway")
        elif key_event.key_number == 7:
            macropad.keyboard.send(macropad.Keycode.H)
            last_key_pressed = "H"
            print("Cricket/Arcade")
        elif key_event.key_number == 8:
            macropad.keyboard.send(macropad.Keycode.I)
            last_key_pressed = "I"
            print("Frog/711")
        elif key_event.key_number == 9:
            macropad.keyboard.send(macropad.Keycode.J)
            last_key_pressed = "J"
            print("Cat/Chimes")
        elif key_event.key_number == 10:
            macropad.keyboard.send(macropad.Keycode.K)
            last_key_pressed = "K"
            print("Temple/Footstep")
        elif key_event.key_number == 11:
            macropad.keyboard.send(macropad.Keycode.L)
            last_key_pressed = "L"
            print("Wooden Fish")


    current_encoder_value = macropad.encoder
    delta = current_encoder_value - last_encoder_value

    if current_state == 'O':
        if delta > 0:
            current_state = 'P'
            macropad.keyboard.send(macropad.Keycode.P)
            print("--Artificial Sound---")

    elif current_state == 'P':
        if delta < 0:
            current_state = 'O'
            macropad.keyboard.send(macropad.Keycode.O)
            print("---Natural Sound---")

    last_encoder_value = current_encoder_value

    # Check if the encoder switch is pressed
    if macropad.encoder_switch:
        print("Encoder switch pressed")
        # Send the keyboard shortcut
        macropad.keyboard.send(macropad.Keycode.Z)
        # Add a delay to ensure the shortcut is sent before repeating
        time.sleep(0.1)

    # Delay to prevent excessive printing
    time.sleep(0.1)
