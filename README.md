# Wi-Fi Chat App

A lightweight, zero-dependency real-time chat app with passwordless sign-in for 6 test users and local Wi-Fi hosting:

- `nishmal.yu.m`
- `shayaan.shan66472.gameing`
- `ik sangeesh`
- `i k rangeesh`
- `k. jeya lakshmi`
- `kanaga rasu rasu`

Includes both **# Everyone (Group Chat)** and **1-on-1 Direct Messages**.

## Run on Your Wi-Fi

```bash
cd /Users/nishitamalhotra/.gemini/antigravity/scratch/chat-app
python3 server.py
```

The server listens on `0.0.0.0:8000`, automatically registers `superusageona8wifi.local` on your Wi-Fi via macOS `dns-sd` (without changing your Mac's system name), and prints both `http://superusageona8wifi.local:8000` and your Mac's Wi-Fi IP link.
Open that URL in **Google Chrome** (or Safari) on any phone, tablet, laptop, or Chromebook connected to the same Wi-Fi network.

> On macOS, if a firewall popup asks *"Do you want the application Python to accept incoming network connections?"*, click **Allow**.

## Run Tests

```bash
python3 -m unittest discover -s /Users/nishitamalhotra/.gemini/antigravity/scratch/chat-app -p "test_*.py" -v
```
