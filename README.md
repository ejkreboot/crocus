# Crocus Raspberry Pi Setup

This project runs `scripts/timelapse_capture.py` on a Raspberry Pi, captures a JPEG every 15 minutes during daylight hours, stores a local backup, and uploads each frame to Supabase Storage.

The viewer defaults to the `crocus` bucket, but you can open a bucket-specific view with a query parameter such as `?bucket=snowdrops`. This is the supported override format for GitHub Pages.

## Requirements

- Raspberry Pi OS with a supported camera attached
- Python 3
- Internet access for Supabase uploads
- A Supabase bucket named `crocus`

## 1. Deploy to PI

Create folder in /opt (or anywhere else you want, but the instructions below assume /opt):

```bash
sudo mkdir -p /opt/timelapse/frames
sudo chmod 777 /opt/timelapse        # owner can write, everyone else can read/execute
sudo chmod 777 /opt/timelapse/frames # script needs to write images here

```

Then (substituting your raspberry pi username):

```bash
scp scripts/timelapse_capture.py username@raspberrypi.local/opt/timelapse/
```


## 2. Install OS packages

Install Python, virtual environment support, and the Raspberry Pi camera package:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip
cd /opt/timelapse
python3 -m venv --system-site-packages venv
source venv/bin/activate
pip install supabase

```

## 3. Configure the script

Edit `scripts/timelapse_capture.py` and verify these values:

- `SUPABASE_URL`
- `SUPABASE_KEY`
- `BUCKET_NAME`
- `DAYLIGHT_START`
- `DAYLIGHT_END`
- `LOCAL_BACKUP_DIR`


## 4. Test the script manually

Before creating a service, confirm that the camera and Supabase upload both work:

```bash
cd /opt/timelapse
source venv/bin/activate
python3 timelapse_capture.py
```

To upload to a different bucket for this run:

```bash
python3 timelapse_capture.py --bucket snowdrops
```

Let it run long enough to capture at least one frame, then stop it with `Ctrl+C`.

If the camera does not start, verify the camera is enabled and connected correctly on the Pi.

## 6. Run in the backgroun

In order to be able to log out and leave the capture script running, the simple way is:

```bash
nohup python3 timelapse_capture.py &
```

Alternatively, you can create a service file so the capture process starts automatically at boot.

Create `/etc/systemd/system/crocus-timelapse.service` with this content:

```ini
[Unit]
Description=Crocus timelapse capture
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/pi/crocus
ExecStart=/home/pi/crocus/.venv/bin/python /home/pi/crocus/scripts/timelapse_capture.py
Restart=always
RestartSec=15
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

Write the file with:

```bash
sudo nano /etc/systemd/system/crocus-timelapse.service
```

Then enable and start it:

```bash
sudo systemctl daemon-reload
sudo systemctl enable crocus-timelapse.service
sudo systemctl start crocus-timelapse.service
```

## 7. Verify the service

Check the current status:

```bash
sudo systemctl status crocus-timelapse.service
```

Follow the logs live:

```bash
journalctl -u crocus-timelapse.service -f
```

Reboot once to confirm it starts automatically:

```bash
sudo reboot
```

After reboot:

```bash
sudo systemctl status crocus-timelapse.service
```

## Service management

Useful commands:

```bash
sudo systemctl restart crocus-timelapse.service
sudo systemctl stop crocus-timelapse.service
sudo systemctl disable crocus-timelapse.service
```

## Notes

- The script is designed to stay running continuously and sleep until the next aligned capture time.
- `systemd` is preferred over `cron @reboot` because it handles restarts and centralizes logs.
- If you use a username other than `pi`, update `User=`, `WorkingDirectory=`, and `ExecStart=` in the service file.
