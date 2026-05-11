"""
ISS Tracker — Raspberry Pi Zero 2 W + Waveshare 2.9" e-ink display

Hardware: Waveshare 2.9" e-ink HAT (epd2in9), 296x128px, SPI
APIs: Open Notify (free, no key)

- ISS position:  http://api.open-notify.org/iss-now.json
- ISS passes:    http://api.open-notify.org/iss-pass.json?lat=LAT&lon=LON&n=1
- Crew:          http://api.open-notify.org/astros.json

Run with:  python3 iss_tracker.py
"""

import time
import requests
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont

# Waveshare library — installed via their GitHub repo
from waveshare_epd import epd2in9

# ─────────────────────────────────────────────
# CONFIG — edit these
# ─────────────────────────────────────────────

LATITUDE  = 30.27   # Austin, TX
LONGITUDE = -97.74

REFRESH_INTERVAL_SECONDS = 300  # How often to update the display (5 min)

# Font paths on Raspberry Pi OS
FONT_LARGE  = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_MEDIUM = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_SMALL  = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# ─────────────────────────────────────────────
# DATA FETCHING
# ─────────────────────────────────────────────

def get_iss_position():
    """
    Fetch current ISS latitude and longitude.
    Returns: dict with keys 'latitude', 'longitude', 'timestamp'
    """
    try:
        resp = requests.get("http://api.open-notify.org/iss-now.json", timeout=10)
        resp.raise_for_status()
        data = resp.json()
        pos = data["iss_position"]
        return {
            "latitude":  float(pos["latitude"]),
            "longitude": float(pos["longitude"]),
            "timestamp": data["timestamp"],
        }
    except Exception as e:
        print(f"get_iss_position error: {e}")
        return None


def get_next_pass(lat, lon):
    """
    Fetch the next ISS pass over a given lat/lon.
    Returns: dict with keys 'risetime' (unix timestamp), 'duration' (seconds)
    """
    try:
        resp = requests.get(
            "http://api.open-notify.org/iss-pass.json",
            params={"lat": lat, "lon": lon, "n": 1},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        first = data["response"][0]
        return {
            "risetime": first["risetime"],
            "duration": first["duration"],
        }
    except Exception as e:
        print(f"get_next_pass error: {e}")
        return None


def get_crew():
    """
    Fetch the current crew aboard the ISS.
    Returns: list of name strings for ISS crew only.
    """
    try:
        resp = requests.get("http://api.open-notify.org/astros.json", timeout=10)
        resp.raise_for_status()
        data = resp.json()
        return [p["name"] for p in data["people"] if p["craft"] == "ISS"]
    except Exception as e:
        print(f"get_crew error: {e}")
        return []


# ─────────────────────────────────────────────
# DISPLAY RENDERING
# ─────────────────────────────────────────────

def format_pass_time(unix_timestamp):
    """
    Convert a Unix timestamp to a readable string.
    Returns: e.g. "Tonight 9:42 PM" or "Mon 6:15 AM"
    """
    now = datetime.now()
    pass_dt = datetime.fromtimestamp(unix_timestamp)
    time_str = pass_dt.strftime("%-I:%M %p")

    if pass_dt.date() == now.date():
        if pass_dt.hour >= 18 or pass_dt.hour < 6:
            return f"Tonight {time_str}"
        return f"Today {time_str}"

    return f"{pass_dt.strftime('%a')} {time_str}"


def format_duration(seconds):
    """
    Convert seconds into a readable duration string.
    Returns: e.g. "6 min 32 sec"
    """
    mins = seconds // 60
    secs = seconds % 60
    if mins > 0:
        return f"{mins} min {secs} sec"
    return f"{secs} sec"


def format_position(lat, lon):
    """
    Format lat/lon as a compass string.
    Returns: e.g. "30.2°N  97.7°W"
    """
    lat_dir = "N" if lat >= 0 else "S"
    lon_dir = "E" if lon >= 0 else "W"
    return f"{abs(lat):.1f}°{lat_dir}  {abs(lon):.1f}°{lon_dir}"


def build_image(position, next_pass, crew):
    """
    Render all data onto a 296x128 PIL Image for the e-ink display.
    Returns a PIL Image in mode '1' (1-bit black/white).

    Layout:
    ┌─────────────────────────────────────────┐
    │ ISS TRACKER             HH:MM:SS        │  <- header
    ├─────────────────────────────────────────┤
    │ POSITION: 30.2°N  97.7°W               │
    │ NEXT PASS: Tonight 9:42 PM (6m 32s)    │
    │ CREW (7): Name1, Name2, Name3...        │
    └─────────────────────────────────────────┘
    """
    WIDTH, HEIGHT = 296, 128
    image = Image.new("1", (WIDTH, HEIGHT), 255)
    draw = ImageDraw.Draw(image)

    font_large  = ImageFont.truetype(FONT_LARGE,  14)
    font_medium = ImageFont.truetype(FONT_MEDIUM, 12)
    font_small  = ImageFont.truetype(FONT_SMALL,  11)

    MARGIN = 4
    ROW1_Y = 4    # header row top
    DIVIDER_Y = 24
    ROW2_Y = 28
    ROW3_Y = 56
    ROW4_Y = 84

    # Header
    timestamp_str = datetime.now().strftime("%H:%M:%S")
    draw.text((MARGIN, ROW1_Y), "ISS TRACKER", font=font_large, fill=0)
    ts_w = draw.textlength(timestamp_str, font=font_medium)
    draw.text((WIDTH - MARGIN - ts_w, ROW1_Y + 2), timestamp_str, font=font_medium, fill=0)

    # Divider
    draw.line([(0, DIVIDER_Y), (WIDTH, DIVIDER_Y)], fill=0, width=1)

    # Position
    pos_str = format_position(position["latitude"], position["longitude"])
    draw.text((MARGIN, ROW2_Y), "POSITION:", font=font_medium, fill=0)
    label_w = draw.textlength("POSITION: ", font=font_medium)
    draw.text((MARGIN + label_w, ROW2_Y), pos_str, font=font_medium, fill=0)

    # Next pass
    pass_time = format_pass_time(next_pass["risetime"])
    pass_dur  = format_duration(next_pass["duration"])
    pass_str  = f"{pass_time} ({pass_dur})"
    draw.text((MARGIN, ROW3_Y), "NEXT PASS:", font=font_medium, fill=0)
    np_label_w = draw.textlength("NEXT PASS: ", font=font_medium)
    draw.text((MARGIN + np_label_w, ROW3_Y), pass_str, font=font_medium, fill=0)

    # Crew
    crew_count = len(crew)
    crew_label = f"CREW ({crew_count}): "
    crew_label_w = draw.textlength(crew_label, font=font_small)
    available_w = WIDTH - MARGIN * 2 - crew_label_w

    crew_names = ", ".join(crew)
    while crew_names and draw.textlength(crew_names, font=font_small) > available_w:
        # Trim last name entry and add ellipsis
        crew_names = crew_names.rsplit(", ", 1)[0] + "..."

    draw.text((MARGIN, ROW4_Y), crew_label, font=font_small, fill=0)
    draw.text((MARGIN + crew_label_w, ROW4_Y), crew_names if crew else "N/A", font=font_small, fill=0)

    return image


# ─────────────────────────────────────────────
# DISPLAY DRIVER
# ─────────────────────────────────────────────

def init_display():
    """Initialize the Waveshare 2.9" e-ink display and return the epd object."""
    epd = epd2in9.EPD()
    epd.init()
    epd.Clear(0xFF)
    return epd


def update_display(epd, image):
    """Push a PIL image to the e-ink display."""
    epd.init()
    epd.display(epd.getbuffer(image))
    epd.sleep()


# ─────────────────────────────────────────────
# ERROR / FALLBACK IMAGE
# ─────────────────────────────────────────────

def build_error_image(message):
    """Build a simple error screen to display if API calls fail."""
    WIDTH, HEIGHT = 296, 128
    image = Image.new("1", (WIDTH, HEIGHT), 255)
    draw = ImageDraw.Draw(image)

    try:
        font = ImageFont.truetype(FONT_MEDIUM, 14)
    except Exception:
        font = ImageFont.load_default()

    # Center the message
    text_w = draw.textlength(message, font=font)
    x = max(0, (WIDTH - text_w) // 2)
    y = (HEIGHT - 14) // 2
    draw.text((x, y), message, font=font, fill=0)

    return image


# ─────────────────────────────────────────────
# MAIN LOOP
# ─────────────────────────────────────────────

def main():
    print("ISS Tracker starting up...")

    epd = init_display()

    while True:
        try:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Fetching data...")

            position  = get_iss_position()
            next_pass = get_next_pass(LATITUDE, LONGITUDE)
            crew      = get_crew()

            if position and next_pass:
                image = build_image(position, next_pass, crew)
                update_display(epd, image)
                print("Display updated.")
            else:
                print("Data fetch failed — showing error screen.")
                update_display(epd, build_error_image("API unavailable"))

        except KeyboardInterrupt:
            print("Shutting down...")
            epd.init()
            epd.Clear(0xFF)
            epd.sleep()
            break

        except Exception as e:
            print(f"Unexpected error: {e}")
            time.sleep(60)
            continue

        print(f"Sleeping {REFRESH_INTERVAL_SECONDS}s until next update...")
        time.sleep(REFRESH_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
