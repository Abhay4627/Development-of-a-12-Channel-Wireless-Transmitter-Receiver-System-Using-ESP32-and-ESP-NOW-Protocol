import time
import network
import espnow
from machine import Pin, ADC


RECEIVER_MAC = b'\x08\xa6\xf7\x5a\xa9\xf7'


ADC_PINS = {
    'lx': 32,
    'ly': 33,
    'rx': 34,
    'ry': 35
}


SWITCH_PINS = [15, 16, 17, 18, 19, 21, 22, 23]


adcs = {}
for k, p in ADC_PINS.items():
    adc = ADC(Pin(p))
    
    try:
        adc.atten(ADC.ATTN_11DB)
    except Exception:
        pass
    adcs[k] = adc


switches = [Pin(p, Pin.IN, Pin.PULL_UP) for p in SWITCH_PINS]


w0 = network.WLAN(network.STA_IF)
w0.active(True)

e = espnow.ESPNow()
e.init()

try:
    e.add_peer(RECEIVER_MAC)
except Exception:
    
    pass

def read_adc_raw(adc):
    """
    Try to read ADC as 0-4095. Some ports have read_u16 (0-65535) so normalize.
    """
    try:
        
        val = adc.read()
    except AttributeError:
        
        val = adc.read_u16() >> 4
    
    if val is None:
        return 0
    return min(max(int(val), 0), 4095)

def map_value(x, in_min, in_max, out_min, out_max):
    return int((x - in_min) * (out_max - out_min) / (in_max - in_min) + out_min)

def map_and_adjust_deadband(value, reverse=False):
    """
    Implements same deadband & map logic from Arduino sketch.
    Input 'value' expected 0..4095
    returns 0..254 with 127 as center.
    deadband: 1800..2200 -> maps to center 127
    """
    if value >= 2200:
        v = map_value(value, 2200, 4095, 127, 254)
    elif value <= 1800:
        v = 0 if value == 0 else map_value(value, 1800, 0, 127, 0)
    else:
        v = 127
    if reverse:
        v = 254 - v
    
    v = max(0, min(254, int(v)))
    return v

def read_packet():
    lx = map_and_adjust_deadband(read_adc_raw(adcs['lx']), reverse=False)
    ly = map_and_adjust_deadband(read_adc_raw(adcs['ly']), reverse=False)
    rx = map_and_adjust_deadband(read_adc_raw(adcs['rx']), reverse=False)
    ry = map_and_adjust_deadband(read_adc_raw(adcs['ry']), reverse=False)

    sw_vals = []
    for s in switches:
        
        val = 0 if s.value() else 1
        sw_vals.append(val)

    
    pkt = bytes([
        lx & 0xFF,
        ly & 0xFF,
        rx & 0xFF,
        ry & 0xFF,
        sw_vals[0] & 0xFF,
        sw_vals[1] & 0xFF,
        sw_vals[2] & 0xFF,
        sw_vals[3] & 0xFF,
        sw_vals[4] & 0xFF,
        sw_vals[5] & 0xFF,
        sw_vals[6] & 0xFF,
        sw_vals[7] & 0xFF
    ])
    return pkt

print("Transmitter: starting ESP-NOW sender")
while True:
    pkt = read_packet()
    try:
        e.send(RECEIVER_MAC, pkt, False)  
        
        
    except Exception as ex:
        print("Send error:", ex)
    time.sleep_ms(50)
