"""BLE client for connecting to fitness devices."""

import asyncio
import json
import logging
import threading
from typing import Dict, Any, List, Optional, Callable

from bleak import BleakScanner, BleakClient
from bleak.backends.device import BLEDevice

from .config import config
from .ble_parsers import (
    parse_heart_rate,
    parse_cycling_power,
    parse_csc_measurement,
    parse_indoor_bike_data,
    reset_csc_state,
)

logger = logging.getLogger(__name__)


class CyclingDataManager:
    """Manages BLE connections and cycling data state."""
    
    def __init__(self):
        self._data: Dict[str, Any] = {
            "heart_rate": None,
            "power": None,
            "cadence": None,
            "speed": None,
            "resistance": None,
            "connected": False,
            "device_name": None,
            "status": "Disconnected",
        }
        self._client: Optional[BleakClient] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._change_callback: Optional[Callable[[], None]] = None
        self._lock = threading.Lock()
    
    @property
    def data(self) -> Dict[str, Any]:
        """Get current data snapshot (thread-safe)."""
        with self._lock:
            return self._data.copy()
    
    def set_change_callback(self, callback: Callable[[], None]) -> None:
        """Set callback to be called when data changes."""
        self._change_callback = callback
    
    def _update_data(self, **kwargs) -> None:
        """Update data and notify listeners (thread-safe)."""
        with self._lock:
            self._data.update(kwargs)
        if self._change_callback:
            self._change_callback()
    
    def _update_status(self, status: str, connected: bool = None) -> None:
        """Update connection status."""
        updates = {"status": status}
        if connected is not None:
            updates["connected"] = connected
        self._update_data(**updates)
        logger.info(f"Status: {status}")
    
    def load_saved_devices(self) -> List[Dict[str, str]]:
        """Load previously connected devices from config file."""
        try:
            if config.CONFIG_FILE.exists():
                with open(config.CONFIG_FILE, 'r') as f:
                    data = json.load(f)
                    return data.get("devices", [])
        except Exception as e:
            logger.warning(f"Could not load saved devices: {e}")
        return []
    
    def save_devices(self, devices: List[BLEDevice]) -> None:
        """Save connected devices to config file."""
        try:
            data = {
                "devices": [
                    {"name": d.name, "address": d.address}
                    for d in devices
                ]
            }
            with open(config.CONFIG_FILE, 'w') as f:
                json.dump(data, f, indent=2)
            logger.info(f"Saved device preferences")
        except Exception as e:
            logger.warning(f"Could not save devices: {e}")
    
    def forget_devices(self) -> None:
        """Clear saved device preferences."""
        try:
            if config.CONFIG_FILE.exists():
                config.CONFIG_FILE.unlink()
                logger.info("Cleared saved device preferences")
        except Exception as e:
            logger.warning(f"Could not clear devices: {e}")
    
    def _create_notification_handler(self, char_uuid: str) -> Callable:
        """Create a BLE notification handler for a characteristic."""
        def handler(sender, data: bytearray):
            try:
                parsed = {}
                
                if char_uuid == config.HEART_RATE_MEASUREMENT:
                    parsed = parse_heart_rate(data)
                elif char_uuid == config.CYCLING_POWER_MEASUREMENT:
                    parsed = parse_cycling_power(data)
                elif char_uuid == config.CSC_MEASUREMENT:
                    parsed = parse_csc_measurement(data)
                elif char_uuid == config.INDOOR_BIKE_DATA:
                    parsed = parse_indoor_bike_data(data)
                
                if parsed:
                    self._update_data(**parsed)
                    
            except Exception as e:
                logger.error(f"Error parsing BLE data: {e}")
        
        return handler
    
    async def _scan_for_devices(self) -> List[BLEDevice]:
        """Scan for BLE fitness devices."""
        logger.info(f"Scanning for devices ({config.SCAN_TIMEOUT}s)...")
        
        devices = await BleakScanner.discover(timeout=config.SCAN_TIMEOUT)
        
        fitness_devices = []
        for device in devices:
            name = (device.name or "").lower()
            if any(kw in name for kw in config.FITNESS_KEYWORDS):
                fitness_devices.append(device)
                logger.debug(f"Found fitness device: {device.name}")
        
        logger.info(f"Found {len(fitness_devices)} fitness device(s)")
        return fitness_devices
    
    async def _connect_to_device(self, device: BLEDevice) -> bool:
        """Connect to a BLE device and subscribe to characteristics."""
        logger.info(f"Connecting to {device.name}...")
        self._update_status(f"Connecting to {device.name}...")
        
        self._client = BleakClient(device.address)
        await self._client.connect()
        
        if not self._client.is_connected:
            logger.error(f"Failed to connect to {device.name}")
            return False
        
        logger.info(f"Connected to {device.name}")
        
        # Subscribe to available characteristics
        services = self._client.services
        char_map = {
            config.HEART_RATE_MEASUREMENT: "Heart Rate",
            config.CYCLING_POWER_MEASUREMENT: "Cycling Power",
            config.CSC_MEASUREMENT: "Speed/Cadence",
            config.INDOOR_BIKE_DATA: "Indoor Bike (FTMS)",
        }
        
        subscribed = []
        for char_uuid, char_name in char_map.items():
            try:
                char = services.get_characteristic(char_uuid)
                if char:
                    await self._client.start_notify(
                        char_uuid,
                        self._create_notification_handler(char_uuid)
                    )
                    subscribed.append(char_name)
                    logger.info(f"Subscribed to {char_name}")
            except Exception:
                pass
        
        return len(subscribed) > 0
    
    async def _run_connection(self) -> None:
        """Main connection routine."""
        reset_csc_state()
        
        self._update_status("Scanning...", connected=False)
        
        # Load saved devices
        saved_devices = self.load_saved_devices()
        
        # Scan for devices
        devices = await self._scan_for_devices()
        
        if not devices:
            self._update_status("No devices found", connected=False)
            return
        
        # Find saved device or use first found
        selected_device = None
        if saved_devices:
            saved_addresses = {d["address"] for d in saved_devices}
            for device in devices:
                if device.address in saved_addresses:
                    selected_device = device
                    break
        
        if not selected_device:
            selected_device = devices[0]
            self.save_devices([selected_device])
        
        # Connect
        if not await self._connect_to_device(selected_device):
            self._update_status("Connection failed", connected=False)
            return
        
        self._update_data(
            connected=True,
            device_name=selected_device.name,
            status=f"Connected: {selected_device.name}"
        )
        
        # Keep connection alive
        try:
            while self._data["connected"] and self._client.is_connected:
                await asyncio.sleep(0.5)
        finally:
            if self._client and self._client.is_connected:
                await self._client.disconnect()
            
            self._update_status("Disconnected", connected=False)
    
    def _run_ble_thread(self) -> None:
        """BLE thread entry point."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        
        try:
            self._loop.run_until_complete(self._run_connection())
        except Exception as e:
            logger.error(f"BLE error: {e}")
            self._update_status(f"Error: {str(e)}", connected=False)
        finally:
            self._loop.close()
            self._loop = None
    
    def connect(self) -> None:
        """Start BLE connection in background thread."""
        if not self._data["connected"] and (self._thread is None or not self._thread.is_alive()):
            self._thread = threading.Thread(target=self._run_ble_thread, daemon=True)
            self._thread.start()
    
    def disconnect(self) -> None:
        """Disconnect from BLE device."""
        with self._lock:
            self._data["connected"] = False
        if self._change_callback:
            self._change_callback()


# Global instance
data_manager = CyclingDataManager()
