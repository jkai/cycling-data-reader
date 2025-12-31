# Cycling Data Reader 🚴

Real-time Bluetooth fitness data from stationary bikes and smart trainers. A lightweight alternative to apps like Zwift or MyWhoosh when you just want to see your metrics.

## Features

- ⚡ **Power** (watts) - from power meters or smart trainers
- 🔄 **Cadence** (rpm) - pedaling speed  
- 🚴 **Speed** (km/h) - calculated or from trainer
- ❤️ **Heart Rate** (bpm) - from HR monitors or bike's built-in sensor
- 💪 **Resistance** - trainer resistance level (if supported)
- 🌐 **Web UI** - Clean dashboard accessible from any browser
- 🔄 **Auto-connect** - Remembers your device for quick startup
- ⚡ **Efficient** - Uses Server-Sent Events instead of polling

## Supported Devices

Works with any Bluetooth Low Energy (BLE) fitness device supporting standard profiles:

- **FTMS** (Fitness Machine Service) - Most smart trainers, Peloton
- **Cycling Power** (0x1818) - Power meters
- **Heart Rate** (0x180D) - HR straps, watches
- **Speed/Cadence** (0x1816) - Cadence sensors

**Tested with**: Wahoo KICKR, Tacx Neo, Elite trainers, Saris H3, Peloton Bike, Polar/Garmin HR straps

## Quick Start

```bash
# Create virtual environment (recommended for isolation)
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run the web UI
python run.py
```

The web UI opens automatically at **http://localhost:5050**

## Usage

```bash
# Basic usage (opens web UI)
python run.py

# Custom port
python run.py --port 8080

# Without auto-opening browser
python run.py --no-browser

# Debug mode (verbose logging)
python run.py --debug

# Terminal-only mode (no web UI)
python cycling_reader.py
```

## Project Structure

```
cycling-info-reader/
├── app/
│   ├── __init__.py      # Package version
│   ├── config.py        # Configuration settings
│   ├── ble_parsers.py   # BLE data parsing
│   ├── ble_client.py    # BLE connection management
│   └── web.py           # Flask web application
├── run.py               # Main entry point (web UI)
├── cycling_reader.py    # Terminal-only version
├── requirements.txt
└── README.md
```

## Configuration

Settings via environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `CYCLING_HOST` | `0.0.0.0` | Server bind address |
| `CYCLING_PORT` | `5050` | Server port |
| `CYCLING_DEBUG` | `false` | Enable debug logging |
| `CYCLING_SCAN_TIMEOUT` | `10` | BLE scan timeout (seconds) |

## Troubleshooting

### No devices found
- Ensure your trainer/bike is powered on
- Check that no other app (Zwift, TrainerRoad) is connected
- Verify Bluetooth is enabled on your computer

### Permission errors on macOS
Grant Bluetooth permission to Terminal in:
**System Settings → Privacy & Security → Bluetooth**

### Connection drops
Some devices sleep after inactivity. Start pedaling to wake them up.

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Web UI |
| `/api/data` | GET | Current data (JSON) |
| `/api/stream` | GET | SSE real-time stream |
| `/api/connect` | POST | Start BLE connection |
| `/api/disconnect` | POST | Disconnect |
| `/api/forget` | POST | Clear saved device |

## License

MIT License - feel free to modify and use as needed.

To log data to a file:
```bash
python cycling_reader.py | tee cycling_log.txt
```

## License

MIT License - feel free to modify and use as needed.
