#!/usr/bin/env python3
"""
Crocus Time-Lapse Capture Script
Runs on Raspberry Pi, captures every 15 minutes during daylight hours,
uploads each frame to Supabase Storage.

Dependencies:
    pip install supabase picamera2

Setup:
    1. Copy this file to your Pi
    2. Fill in SUPABASE_URL and SUPABASE_KEY below
    3. Create a public bucket in your Supabase project
    4. Run: python3 timelapse_capture.py
       Optional: python3 timelapse_capture.py --bucket crocus
    Debug: python3 timelapse_capture.py --debug
    5. To run on boot: add to crontab with `crontab -e`
       @reboot sleep 30 && python3 /home/pi/timelapse_capture.py >> /home/pi/timelapse.log 2>&1
"""

import time
import datetime
import io
import logging
import sys
import argparse
from pathlib import Path

# ── Configuration ────────────────────────────────────────────────────────────

SUPABASE_URL  = "https://jxewfukwdmakubggytsw.supabase.co"   # ← fill in
SUPABASE_KEY  = "sb_publishable_P6hcTnVCT2RF8UCFKm1ckg_uP0ceD3U"           # ← fill in
BUCKET_NAME   = "crocus"
CAPTURE_EVERY = 15 * 60          # seconds between captures (15 min)
DEBUG_CAPTURE_EVERY = 5          # seconds between captures in debug mode
DAYLIGHT_START = datetime.time(6, 30)   # 6:30 AM  — adjust for your timezone
DAYLIGHT_END   = datetime.time(20, 30)  # 8:30 PM

# Image quality (1–100). 90 is excellent; lower to save storage.
JPEG_QUALITY = 90

# Local backup directory (optional — set to None to skip)
LOCAL_BACKUP_DIR = Path("/opt/timelapse/frames")

# ── Logging ──────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger(__name__)

# ── Imports (fail loudly if missing) ─────────────────────────────────────────

try:
    from picamera2 import Picamera2
except ImportError:
    log.error("picamera2 not found. Install with: pip install picamera2")
    sys.exit(1)

try:
    from supabase import create_client, Client
except ImportError:
    log.error("supabase not found. Install with: pip install supabase")
    sys.exit(1)

# ── Helpers ───────────────────────────────────────────────────────────────────

def is_daylight() -> bool:
    now = datetime.datetime.now().time()
    return DAYLIGHT_START <= now <= DAYLIGHT_END


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Capture time-lapse images and upload them to Supabase."
    )
    parser.add_argument(
        "--bucket",
        default=BUCKET_NAME,
        help=f"Supabase Storage bucket name (default: {BUCKET_NAME}).",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Capture every 5 seconds and ignore the daylight window.",
    )
    return parser.parse_args()


def next_capture_time(interval: int) -> datetime.datetime:
    """Return the next aligned capture time (e.g. :00, :15, :30, :45)."""
    now = datetime.datetime.now()
    seconds_since_epoch = now.timestamp()
    wait = interval - (seconds_since_epoch % interval)
    return now + datetime.timedelta(seconds=wait)


def capture_jpeg(camera: Picamera2) -> bytes:
    """Capture a JPEG image and return raw bytes."""
    buf = io.BytesIO()
    camera.capture_file(buf, format="jpeg")
    buf.seek(0)
    return buf.read()


def upload_to_supabase(
    client: Client, bucket_name: str, image_bytes: bytes, filename: str
) -> bool:
    """Upload image bytes to Supabase Storage. Returns True on success."""
    try:
        client.storage.from_(bucket_name).upload(
            path=filename,
            file=image_bytes,
            file_options={"content-type": "image/jpeg", "upsert": "false"},
        )
        log.info(f"Uploaded → {filename}  ({len(image_bytes):,} bytes)")
        return True
    except Exception as e:
        log.error(f"Upload failed for {filename}: {e}")
        return False


def save_local(image_bytes: bytes, filename: str) -> None:
    """Optionally save a local backup copy."""
    if LOCAL_BACKUP_DIR is None:
        return
    LOCAL_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dest = LOCAL_BACKUP_DIR / filename
    dest.write_bytes(image_bytes)
    log.debug(f"Local backup saved → {dest}")


# ── Main loop ─────────────────────────────────────────────────────────────────

def main() -> None:
    args = parse_args()
    bucket_name = args.bucket
    capture_interval = DEBUG_CAPTURE_EVERY if args.debug else CAPTURE_EVERY

    log.info("Initialising Supabase client…")
    supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
    log.info(f"Using Supabase bucket: {bucket_name}")

    log.info("Initialising camera…")
    camera = Picamera2()
    config = camera.create_still_configuration(
        main={"size": (2028, 1520)},       # full-sensor 4:3 for Pi Camera v2
        controls={"AwbEnable": True, "AeEnable": True},
    )
    camera.configure(config)
    camera.start()
    time.sleep(2)  # let AWB/AE settle
    log.info("Camera ready.")

    if args.debug:
        log.warning("Debug mode enabled: capturing every 5 seconds, ignoring daylight window.")
    else:
        log.info(
            f"Capturing every {CAPTURE_EVERY // 60} min "
            f"between {DAYLIGHT_START} – {DAYLIGHT_END}"
        )

    try:
        while True:
            target = next_capture_time(capture_interval)
            sleep_secs = (target - datetime.datetime.now()).total_seconds()
            if sleep_secs > 0:
                log.info(f"Next capture at {target.strftime('%H:%M:%S')} "
                         f"(sleeping {sleep_secs:.0f}s)")
                time.sleep(sleep_secs)

            if not args.debug and not is_daylight():
                log.info("Outside daylight window — skipping.")
                continue

            # Filename encodes the timestamp for easy chronological ordering
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{ts}.jpg"

            log.info(f"Capturing {filename}…")
            image_bytes = capture_jpeg(camera)
            save_local(image_bytes, filename)
            upload_to_supabase(supabase, bucket_name, image_bytes, filename)

    except KeyboardInterrupt:
        log.info("Interrupted — shutting down.")
    finally:
        camera.stop()
        log.info("Camera stopped.")


if __name__ == "__main__":
    main()
