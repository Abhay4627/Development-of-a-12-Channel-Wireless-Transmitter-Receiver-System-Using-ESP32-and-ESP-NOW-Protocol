
import time
import network
import espnow
from machine import Pin, PWM

# SIGNAL timeout in milliseconds
SIGNAL_TIMEOUT = 1000

# Pins for servos (match your wiring from original Arduino receiver)
SERVO_PINS = [27, 26, 25, 33]  # servo1..servo4

# LED/output pins for 8 switches
LED_PINS = [15, 16, 17, 18, 19, 21, 22, 23]

# Setup WiFi + ESPNow
w0 = network.WLAN(network.STA_IF)
w0.active(True)

e = espnow.ESPNow()
e.init()
# no need to add peer for RX to receive, but you can add if needed

# Setup servos using PWM @ 50Hz
servos = []
for p in SERVO_PINS:
    pwm = PWM(Pin(p), freq=50)
    servos.append(pwm)

# Setup LEDs
leds = []
for p in LED_PINS:
    pin = Pin(p, Pin.OUT)
    pin.value(0)
    leds.append(pin)

# default data structure
receiver_data = {
    'lx': 127, 'ly': 127, 'rx': 127, 'ry': 127,
    'sw': [0]*8
}

last_recv = time.ticks_ms()

def angle_to_duty(angle):
    """
    Convert 0-180 angle to duty for servo on ESP32 PWM.
    Use duty_u16 (0-65535) if available; many MicroPython builds allow duty()
    We'll try duty_u16 if present (preferred), else use duty on 10-bit scale.
    Typical servo pulses 0.5ms..2.5ms at 50Hz -> duty fraction approx 2.5%..12.5%
    """
    # angle 0..180 -> pulse width 0.5ms..2.5ms
    pulse_ms = 0.5 + (angle / 180.0) * 2.0  # in ms
    period_ms = 20.0  # 50Hz
    duty_fraction = pulse_ms / period_ms  # 0..1
    # convert to 16-bit duty (0..65535)
    duty_u16 = int(duty_fraction * 65535)
    # clamp
    if duty_u16 < 0:
        duty_u16 = 0
    if duty_u16 > 65535:
        duty_u16 = 65535
    return duty_u16

def set_servos_from_values(lx, ly, rx, ry):
    # map 0..254 -> 0..180 degrees
    def map_to_angle(v):
        return int((v / 254.0) * 180.0)
    angles = [map_to_angle(lx), map_to_angle(ly), map_to_angle(rx), map_to_angle(ry)]
    for pwm, ang in zip(servos, angles):
        try:
            pwm.duty_u16(angle_to_duty(ang))
        except AttributeError:
            # older API: convert to 10-bit (0-1023) duty
            duty_10 = int((angle_to_duty(ang) / 65535.0) * 1023)
            pwm.duty(duty_10)

def apply_outputs(sw_list):
    for out_pin, val in zip(leds, sw_list):
        out_pin.value(1 if val else 0)

def set_input_default_values():
    receiver_data['lx'] = 127
    receiver_data['ly'] = 127
    receiver_data['rx'] = 127
    receiver_data['ry'] = 127
    receiver_data['sw'] = [0]*8

# initialize
set_input_default_values()
set_servos_from_values(127,127,127,127)
apply_outputs([0]*8)

print("Receiver: waiting for packets...")

while True:
    host, msg = e.recv()  # blocking until packet arrives
    if msg:
        # Expect exactly 12 bytes: 4 axis + 8 switches
        try:
            if len(msg) >= 12:
                lx = msg[0]
                ly = msg[1]
                rx = msg[2]
                ry = msg[3]
                sw = [int(msg[i]) for i in range(4, 12)]
                receiver_data['lx'] = lx
                receiver_data['ly'] = ly
                receiver_data['rx'] = rx
                receiver_data['ry'] = ry
                receiver_data['sw'] = sw

                # apply to hardware
                set_servos_from_values(lx, ly, rx, ry)
                apply_outputs(sw)

                last_recv = time.ticks_ms()
                # optional debug print
                # print("Recv:", lx, ly, rx, ry, sw)
        except Exception as ex:
            print("Recv error:", ex)

    # Check timeout: if no signal recently, reset to default
    if time.ticks_diff(time.ticks_ms(), last_recv) > SIGNAL_TIMEOUT:
        # reset once and keep default until new packet
        set_input_default_values()
        set_servos_from_values(127,127,127,127)
        apply_outputs([0]*8)
        # small sleep to not busy-loop
        time.sleep_ms(100)
