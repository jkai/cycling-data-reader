"""Flask web application for cycling data display."""

import json
import logging
import threading
from typing import Generator

from flask import Flask, Response, jsonify, render_template_string

from .ble_client import data_manager

logger = logging.getLogger(__name__)

app = Flask(__name__)

# Event for SSE data changes
_data_changed = threading.Event()


def _on_data_change() -> None:
    """Callback when BLE data changes."""
    _data_changed.set()


# Register callback with data manager
data_manager.set_change_callback(_on_data_change)


# HTML Template
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>🚴 Cycling Data Reader</title>
    <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🚴</text></svg>">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
            min-height: 100vh;
            color: #eee;
            padding: 20px;
        }
        
        .container { max-width: 600px; margin: 0 auto; }
        
        header { text-align: center; padding: 30px 0; }
        h1 { font-size: 2.5em; margin-bottom: 10px; }
        
        .status {
            font-size: 1.1em;
            color: #888;
            transition: color 0.3s;
        }
        .status.connected { color: #4CAF50; }
        .status.error { color: #e74c3c; }
        
        .metrics { display: grid; gap: 15px; margin: 30px 0; }
        
        .metric {
            background: rgba(22, 33, 62, 0.8);
            border-radius: 15px;
            padding: 20px 25px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255,255,255,0.1);
        }
        
        .metric-label { font-size: 1.1em; color: #aaa; }
        
        .metric-value {
            font-size: 2.5em;
            font-weight: bold;
            display: flex;
            align-items: baseline;
            gap: 8px;
        }
        
        .metric-unit { font-size: 0.4em; color: #666; font-weight: normal; }
        
        .power .metric-value { color: #ff6b6b; }
        .cadence .metric-value { color: #4ecdc4; }
        .speed .metric-value { color: #45b7d1; }
        .heart-rate .metric-value { color: #f39c12; }
        .resistance .metric-value { color: #9b59b6; }
        
        .buttons { display: flex; gap: 15px; justify-content: center; margin-top: 30px; }
        
        button {
            padding: 15px 40px;
            font-size: 1.1em;
            border: none;
            border-radius: 10px;
            cursor: pointer;
            transition: all 0.3s;
            font-weight: 600;
        }
        
        .connect-btn { background: #4CAF50; color: white; }
        .connect-btn:hover { background: #45a049; }
        .connect-btn.connected { background: #e74c3c; }
        .connect-btn.connected:hover { background: #c0392b; }
        .connect-btn:disabled { background: #f39c12; cursor: wait; }
        
        .forget-btn { background: #555; color: white; }
        .forget-btn:hover { background: #666; }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>🚴 Cycling Data</h1>
            <p class="status" id="status">Disconnected</p>
        </header>
        
        <div class="metrics">
            <div class="metric power">
                <span class="metric-label">⚡ Power</span>
                <span class="metric-value">
                    <span id="power">--</span>
                    <span class="metric-unit">W</span>
                </span>
            </div>
            
            <div class="metric cadence">
                <span class="metric-label">🔄 Cadence</span>
                <span class="metric-value">
                    <span id="cadence">--</span>
                    <span class="metric-unit">rpm</span>
                </span>
            </div>
            
            <div class="metric speed">
                <span class="metric-label">🚴 Speed</span>
                <span class="metric-value">
                    <span id="speed">--</span>
                    <span class="metric-unit">km/h</span>
                </span>
            </div>
            
            <div class="metric heart-rate">
                <span class="metric-label">❤️ Heart Rate</span>
                <span class="metric-value">
                    <span id="heart_rate">--</span>
                    <span class="metric-unit">bpm</span>
                </span>
            </div>
            
            <div class="metric resistance">
                <span class="metric-label">💪 Resistance</span>
                <span class="metric-value">
                    <span id="resistance">--</span>
                    <span class="metric-unit"></span>
                </span>
            </div>
        </div>
        
        <div class="buttons">
            <button class="connect-btn" id="connectBtn" onclick="toggleConnection()">Connect</button>
            <button class="forget-btn" onclick="forgetDevice()">Forget Device</button>
        </div>
    </div>
    
    <script>
        let isConnected = false;
        let eventSource = null;
        
        function updateUI(data) {
            document.getElementById('power').textContent = data.power ?? '--';
            document.getElementById('cadence').textContent = data.cadence ?? '--';
            document.getElementById('speed').textContent = data.speed?.toFixed(1) ?? '--';
            document.getElementById('heart_rate').textContent = data.heart_rate ?? '--';
            document.getElementById('resistance').textContent = data.resistance ?? '--';
            
            const statusEl = document.getElementById('status');
            const btn = document.getElementById('connectBtn');
            
            statusEl.textContent = data.status;
            statusEl.className = 'status' + (data.connected ? ' connected' : '');
            
            isConnected = data.connected;
            btn.textContent = isConnected ? 'Disconnect' : 'Connect';
            btn.className = 'connect-btn' + (isConnected ? ' connected' : '');
            btn.disabled = false;
            
            if (data.status.includes('Connecting') || data.status.includes('Scanning')) {
                btn.disabled = true;
                btn.textContent = data.status;
            }
        }
        
        function connectSSE() {
            if (eventSource) eventSource.close();
            
            eventSource = new EventSource('/api/stream');
            eventSource.onmessage = (event) => updateUI(JSON.parse(event.data));
            eventSource.onerror = () => setTimeout(connectSSE, 2000);
        }
        
        function toggleConnection() {
            document.getElementById('connectBtn').disabled = true;
            fetch(isConnected ? '/api/disconnect' : '/api/connect', { method: 'POST' });
        }
        
        function forgetDevice() {
            fetch('/api/forget', { method: 'POST' })
                .then(res => res.json())
                .then(data => alert(data.message));
        }
        
        connectSSE();
    </script>
</body>
</html>
"""


@app.route('/')
def index():
    """Serve the main page."""
    return render_template_string(HTML_TEMPLATE)


@app.route('/api/data')
def get_data():
    """Get current cycling data (for polling fallback)."""
    return jsonify(data_manager.data)


@app.route('/api/stream')
def stream():
    """Server-Sent Events endpoint for real-time updates."""
    def generate() -> Generator[str, None, None]:
        while True:
            _data_changed.wait(timeout=1.0)
            _data_changed.clear()
            yield f"data: {json.dumps(data_manager.data)}\n\n"
    
    return Response(
        generate(),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
            'X-Accel-Buffering': 'no',
        }
    )


@app.route('/api/connect', methods=['POST'])
def connect():
    """Start BLE connection."""
    data_manager.connect()
    return jsonify({"status": "connecting"})


@app.route('/api/disconnect', methods=['POST'])
def disconnect():
    """Disconnect from BLE device."""
    data_manager.disconnect()
    return jsonify({"status": "disconnecting"})


@app.route('/api/forget', methods=['POST'])
def forget():
    """Clear saved device preferences."""
    data_manager.forget_devices()
    return jsonify({"message": "Saved device preferences cleared"})
