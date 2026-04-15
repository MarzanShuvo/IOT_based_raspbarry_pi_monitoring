import network
import time
import urandom
import ntptime
from machine import ADC, Pin, RTC
from umqtt_simple import MQTTClient

# ----------------------------
# WiFi settings
# ----------------------------
SSID = "Mashrafe Alam"
PASSWORD = "Bangladesh1971"

# ----------------------------
# MQTT settings
# ----------------------------
MQTT_BROKER = "192.168.0.103"
MQTT_PORT = 1883
CLIENT_ID = b"pico2w"

TOPIC_TOGGLE = b"pico/toggle"
TOPIC_TOGGLE_STATE = b"pico/toggle_state"
TOPIC_TEMP = b"pico/temperature"
TOPIC_RANDOM = b"pico/random"

# ----------------------------
# Timezone
# ----------------------------
DHAKA_OFFSET_HOURS = 6

# ----------------------------
# Hardware
# ----------------------------
led = Pin("LED", Pin.OUT)
sensor_temp = ADC(4)
conversion_factor = 3.3 / 65535

toggle_state = False
client = None


def read_temperature():
    reading = sensor_temp.read_u16() * conversion_factor
    temp = 27 - (reading - 0.706) / 0.001721
    return temp


def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)

    if not wlan.isconnected():
        print("Connecting to WiFi...")
        wlan.connect(SSID, PASSWORD)

        timeout = 15
        start = time.time()

        while not wlan.isconnected():
            if time.time() - start > timeout:
                raise RuntimeError("WiFi connection failed")
            time.sleep(1)

    print("WiFi connected")
    print("IP:", wlan.ifconfig()[0])
    return wlan


def sync_time():
    try:
        time.sleep(3)
        ntptime.host = "time.google.com"
        ntptime.settime()  # sets RTC to UTC
        print("Time synced (UTC)")
        print("RTC raw:", RTC().datetime())
    except Exception as e:
        print("NTP sync failed:", e)


def is_leap_year(year):
    return (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)


def days_in_month(year, month):
    if month == 2:
        return 29 if is_leap_year(year) else 28
    if month in (1, 3, 5, 7, 8, 10, 12):
        return 31
    return 30


def get_timestamp():
    # RTC datetime:
    # (year, month, day, weekday, hour, minute, second, subseconds)
    t = RTC().datetime()

    year = t[0]
    month = t[1]
    day = t[2]
    hour = t[4] + DHAKA_OFFSET_HOURS
    minute = t[5]
    second = t[6]

    if hour >= 24:
        hour -= 24
        day += 1
        if day > days_in_month(year, month):
            day = 1
            month += 1
            if month > 12:
                month = 1
                year += 1

    date_str = "{:04d}-{:02d}-{:02d}".format(year, month, day)
    time_str = "{:02d}:{:02d}:{:02d}".format(hour, minute, second)

    return date_str, time_str


def mqtt_callback(topic, msg):
    global toggle_state

    msg = msg.decode().strip()

    if msg == "1":
        toggle_state = True
    elif msg == "0":
        toggle_state = False
    else:
        return

    led.value(1 if toggle_state else 0)
    print("LED:", "ON" if toggle_state else "OFF")


def connect_mqtt():
    global client
    client = MQTTClient(CLIENT_ID, MQTT_BROKER, port=MQTT_PORT)
    client.set_callback(mqtt_callback)
    client.connect()
    client.subscribe(TOPIC_TOGGLE)
    print("MQTT connected")
    return client


def reconnect():
    global client
    while True:
        try:
            print("Reconnecting MQTT...")
            client = connect_mqtt()
            return
        except Exception as e:
            print("Reconnect failed:", e)
            time.sleep(2)


# ----------------------------
# Main
# ----------------------------
connect_wifi()
sync_time()
connect_mqtt()

while True:
    try:
        client.check_msg()

        temp = read_temperature()
        rnd = urandom.getrandbits(16) % 100 + 1
        date_str, time_str = get_timestamp()

        temp_payload = '{{"date":"{}","time":"{}","value":{:.2f}}}'.format(
            date_str, time_str, temp
        )
        random_payload = '{{"date":"{}","time":"{}","value":{}}}'.format(
            date_str, time_str, rnd
        )
        toggle_payload = '{{"date":"{}","time":"{}","value":{}}}'.format(
            date_str, time_str, 1 if toggle_state else 0
        )

        client.publish(TOPIC_TEMP, temp_payload.encode())
        client.publish(TOPIC_RANDOM, random_payload.encode())
        client.publish(TOPIC_TOGGLE_STATE, toggle_payload.encode())

        print("Temperature:", temp_payload)
        print("Random:", random_payload)
        print("Toggle:", toggle_payload)

        for _ in range(50):
            client.check_msg()
            time.sleep_ms(100)

    except Exception as e:
        print("Error:", e)
        reconnect()
