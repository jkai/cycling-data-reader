#!/usr/bin/env python3
"""
Cycling Data Reader - Real-time BLE data from stationary bikes/trainers
Reads Heart Rate, Power, Cadence, and Speed from Bluetooth fitness devices
"""

import asyncio
import struct
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from bleak import BleakScanner, BleakClient

# Config file to remember last connected devices
CONFIG_FILE = Path(__file__).parent / ".cycling_reader_config.json"

# Standard Bluetooth GATT Service UUIDs for fitness devices
HEART_RATE_SERVICE = "0000180d-0000-1000-8000-00805f9b34fb"
CYCLING_POWER_SERVICE = "00001818-0000-1000-8000-00805f9b34fb"
CYCLING_SPEED_CADENCE_SERVICE = "00001816-0000-1000-8000-00805f9b34fb"
FITNESS_MACHINE_SERVICE = "00001826-0000-1000-8000-00805f9b34fb"

# Characteristic UUIDs
HEART_RATE_MEASUREMENT = "00002a37-0000-1000-8000-00805f9b34fb"
CYCLING_POWER_MEASUREMENT = "00002a63-0000-1000-8000-00805f9b34fb"
CSC_MEASUREMENT = "00002a5b-0000-1000-8000-00805f9b34fb"
INDOOR_BIKE_DATA = "00002ad2-0000-1000-8000-00805f9b34fb"

# Global state for calculated values
csc_state = {
    "last_crank_revs": None,
    "last_crank_time": None,
    "last_wheel_revs": None,
    "last_wheel_time": None,
}


def parse_heart_rate(data: bytearray) -> dict:
    """Parse Heart Rate Measurement characteristic data."""
    flags = data[0]
    hr_format_16bit = flags & 0x01
    
    if hr_format_16bit:
        heart_rate = struct.unpack_from("<H", data, 1)[0]
    else:
        heart_rate = data[1]
    
    return {"heart_rate": heart_rate}


def parse_cycling_power(data: bytearray) -> dict:
    """Parse Cycling Power Measurement characteristic data."""
    flags = struct.unpack_from("<H", data, 0)[0]
    power = struct.unpack_from("<h", data, 2)[0]  # Signed 16-bit, in watts
    
    result = {"power": power}
    
    offset = 4
    
    # Check for pedal power balance
    if flags & 0x01:
        offset += 1
    
    # Check for accumulated torque
    if flags & 0x04:
        offset += 2
    
    # Check for wheel revolution data
    if flags & 0x10:
        offset += 6
    
    # Check for crank revolution data
    if flags & 0x20:
        crank_revs = struct.unpack_from("<H", data, offset)[0]
        crank_time = struct.unpack_from("<H", data, offset + 2)[0]  # 1/1024 seconds
        
        if csc_state["last_crank_revs"] is not None:
            rev_diff = crank_revs - csc_state["last_crank_revs"]
            time_diff = crank_time - csc_state["last_crank_time"]
            
            # Handle rollover
            if rev_diff < 0:
                rev_diff += 65536
            if time_diff < 0:
                time_diff += 65536
            
            if time_diff > 0:
                # Convert to RPM: (revolutions / (time in 1/1024 sec)) * 1024 * 60
                cadence = (rev_diff / (time_diff / 1024)) * 60
                result["cadence"] = int(cadence)
        
        csc_state["last_crank_revs"] = crank_revs
        csc_state["last_crank_time"] = crank_time
    
    return result


def parse_csc_measurement(data: bytearray) -> dict:
    """Parse Cycling Speed and Cadence Measurement characteristic data."""
    flags = data[0]
    result = {}
    offset = 1
    
    # Wheel Revolution Data Present
    if flags & 0x01:
        wheel_revs = struct.unpack_from("<I", data, offset)[0]
        wheel_time = struct.unpack_from("<H", data, offset + 4)[0]  # 1/1024 seconds
        
        if csc_state["last_wheel_revs"] is not None:
            rev_diff = wheel_revs - csc_state["last_wheel_revs"]
            time_diff = wheel_time - csc_state["last_wheel_time"]
            
            if time_diff < 0:
                time_diff += 65536
            
            if time_diff > 0 and rev_diff >= 0:
                # Assuming 2.1m wheel circumference (700x25c)
                wheel_circumference = 2.1
                speed_mps = (rev_diff * wheel_circumference) / (time_diff / 1024)
                speed_kph = speed_mps * 3.6
                result["speed"] = round(speed_kph, 1)
        
        csc_state["last_wheel_revs"] = wheel_revs
        csc_state["last_wheel_time"] = wheel_time
        offset += 6
    
    # Crank Revolution Data Present
    if flags & 0x02:
        crank_revs = struct.unpack_from("<H", data, offset)[0]
        crank_time = struct.unpack_from("<H", data, offset + 2)[0]
        
        if csc_state["last_crank_revs"] is not None:
            rev_diff = crank_revs - csc_state["last_crank_revs"]
            time_diff = crank_time - csc_state["last_crank_time"]
            
            if rev_diff < 0:
                rev_diff += 65536
            if time_diff < 0:
                time_diff += 65536
            
            if time_diff > 0:
                cadence = (rev_diff / (time_diff / 1024)) * 60
                result["cadence"] = int(cadence)
        
        csc_state["last_crank_revs"] = crank_revs
        csc_state["last_crank_time"] = crank_time
    
    return result


def parse_indoor_bike_data(data: bytearray) -> dict:
    """Parse FTMS Indoor Bike Data characteristic."""
    flags = struct.unpack_from("<H", data, 0)[0]
    result = {}
    offset = 2
    
    # More Data (inverted logic - 0 means speed is present)
    if not (flags & 0x01):
        speed_raw = struct.unpack_from("<H", data, offset)[0]
        result["speed"] = round(speed_raw * 0.01, 1)  # Resolution 0.01 km/h
        offset += 2
    
    # Average Speed Present
    if flags & 0x02:
        offset += 2
    
    # Instantaneous Cadence Present
    if flags & 0x04:
        cadence_raw = struct.unpack_from("<H", data, offset)[0]
        result["cadence"] = int(cadence_raw * 0.5)  # Resolution 0.5 rpm
        offset += 2
    
    # Average Cadence Present
    if flags & 0x08:
        offset += 2
    
    # Total Distance Present
    if flags & 0x10:
        offset += 3
    
    # Resistance Level Present
    if flags & 0x20:
        resistance = struct.unpack_from("<h", data, offset)[0]
        result["resistance"] = resistance
        offset += 2
    
    # Instantaneous Power Present
    if flags & 0x40:
        power = struct.unpack_from("<h", data, offset)[0]
        result["power"] = power
        offset += 2
    
    # Average Power Present
    if flags & 0x80:
        offset += 2
    
    # Heart Rate Present (in extended flags)
    if flags & 0x200:
        heart_rate = data[offset]
        result["heart_rate"] = heart_rate
    
    return result


class CyclingDataReader:
    def __init__(self):
        self.connected_devices = {}
        self.current_data = {
            "heart_rate": None,
            "power": None,
            "cadence": None,
            "speed": None,
            "resistance": None,
        }
        self.clients = []
        self.last_display_len = 0
    
    def load_saved_devices(self) -> list:
        """Load previously connected devices from config."""
        try:
            if CONFIG_FILE.exists():
                with open(CONFIG_FILE, 'r') as f:
                    config = json.load(f)
                    return config.get("devices", [])
        except Exception:
            pass
        return []
    
    def save_devices(self, devices: list):
        """Save connected devices to config."""
        try:
            config = {
                "devices": [
                    {"name": d.name, "address": d.address}
                    for d in devices
                ]
            }
            with open(CONFIG_FILE, 'w') as f:
                json.dump(config, f, indent=2)
        except Exception as e:
            print(f"⚠️  Could not save device config: {e}")
    
    def create_notification_handler(self, char_uuid: str):
        """Create a notification handler for a specific characteristic."""
        def handler(sender, data: bytearray):
            timestamp = datetime.now().strftime("%H:%M:%S")
            
            if char_uuid == HEART_RATE_MEASUREMENT:
                parsed = parse_heart_rate(data)
                self.current_data["heart_rate"] = parsed.get("heart_rate")
            
            elif char_uuid == CYCLING_POWER_MEASUREMENT:
                parsed = parse_cycling_power(data)
                self.current_data["power"] = parsed.get("power")
                if "cadence" in parsed:
                    self.current_data["cadence"] = parsed["cadence"]
            
            elif char_uuid == CSC_MEASUREMENT:
                parsed = parse_csc_measurement(data)
                if "cadence" in parsed:
                    self.current_data["cadence"] = parsed["cadence"]
                if "speed" in parsed:
                    self.current_data["speed"] = parsed["speed"]
            
            elif char_uuid == INDOOR_BIKE_DATA:
                parsed = parse_indoor_bike_data(data)
                for key in ["power", "cadence", "speed", "heart_rate", "resistance"]:
                    if key in parsed:
                        self.current_data[key] = parsed[key]
            
            self.display_data(timestamp)
        
        return handler
    
    def display_data(self, timestamp: str):
        """Display current data in terminal - single line, clean update."""
        hr = self.current_data["heart_rate"]
        power = self.current_data["power"]
        cadence = self.current_data["cadence"]
        speed = self.current_data["speed"]
        resistance = self.current_data["resistance"]
        
        parts = [f"[{timestamp}]"]
        
        if hr is not None:
            parts.append(f"HR: {hr:3d} bpm")
        if power is not None:
            parts.append(f"Power: {power:4d} W")
        if cadence is not None:
            parts.append(f"Cadence: {cadence:3d} rpm")
        if speed is not None:
            parts.append(f"Speed: {speed:5.1f} km/h")
        if resistance is not None:
            parts.append(f"Resistance: {resistance}")
        
        output = " | ".join(parts)
        
        # Clear previous line and write new one
        # Use \r to return to start, then pad with spaces to clear old content
        padding = " " * max(0, self.last_display_len - len(output))
        sys.stdout.write(f"\r{output}{padding}")
        sys.stdout.flush()
        self.last_display_len = len(output)
    
    async def scan_for_devices(self, scan_time: float = 10.0) -> list:
        """Scan for BLE fitness devices."""
        print(f"🔍 Scanning for Bluetooth devices for {scan_time} seconds...")
        print("   (Make sure your bike/trainer is on and broadcasting)\n")
        
        fitness_services = [
            HEART_RATE_SERVICE,
            CYCLING_POWER_SERVICE,
            CYCLING_SPEED_CADENCE_SERVICE,
            FITNESS_MACHINE_SERVICE,
        ]
        
        devices = await BleakScanner.discover(timeout=scan_time)
        
        fitness_devices = []
        for device in devices:
            # Check if device advertises fitness services or has relevant name
            name = device.name or "Unknown"
            is_fitness = False
            
            # Check advertised services if available
            if hasattr(device, 'metadata') and device.metadata:
                uuids = device.metadata.get('uuids', [])
                for uuid in uuids:
                    if uuid.lower() in [s.lower() for s in fitness_services]:
                        is_fitness = True
                        break
            
            # Also check by common fitness device name patterns
            name_lower = name.lower()
            fitness_keywords = ['bike', 'trainer', 'wahoo', 'tacx', 'elite', 'kickr', 
                              'hrm', 'heart', 'power', 'cadence', 'speed', 'zwift',
                              'peloton', 'stages', 'garmin', 'polar', 'saris', 'neo',
                              'flux', 'direto', 'hammer', 'magnus', 'snap', 'fluid']
            
            for keyword in fitness_keywords:
                if keyword in name_lower:
                    is_fitness = True
                    break
            
            if is_fitness or name != "Unknown":
                fitness_devices.append(device)
        
        return fitness_devices
    
    async def connect_to_device(self, device) -> BleakClient:
        """Connect to a BLE device and subscribe to fitness characteristics."""
        print(f"\n📡 Connecting to {device.name or device.address}...")
        
        client = BleakClient(device.address)
        await client.connect()
        
        if not client.is_connected:
            print(f"❌ Failed to connect to {device.name}")
            return None
        
        print(f"✅ Connected to {device.name or device.address}")
        
        # Get services
        services = client.services
        subscribed = []
        
        # Subscribe to available fitness characteristics
        char_map = {
            HEART_RATE_MEASUREMENT: "Heart Rate",
            CYCLING_POWER_MEASUREMENT: "Cycling Power",
            CSC_MEASUREMENT: "Speed/Cadence",
            INDOOR_BIKE_DATA: "Indoor Bike (FTMS)",
        }
        
        for char_uuid, char_name in char_map.items():
            try:
                char = services.get_characteristic(char_uuid)
                if char:
                    await client.start_notify(char_uuid, self.create_notification_handler(char_uuid))
                    subscribed.append(char_name)
                    print(f"   📊 Subscribed to {char_name}")
            except Exception as e:
                pass  # Characteristic not available on this device
        
        if not subscribed:
            print(f"   ⚠️  No fitness data characteristics found on this device")
        
        self.clients.append(client)
        return client
    
    async def run(self):
        """Main run loop."""
        print("=" * 60)
        print("🚴 Cycling Data Reader - Real-time BLE Fitness Data")
        print("=" * 60)
        print()
        
        # Load saved devices
        saved_devices = self.load_saved_devices()
        
        # Scan for devices
        devices = await self.scan_for_devices()
        
        if not devices:
            print("\n❌ No Bluetooth devices found.")
            print("   Make sure your fitness devices are:")
            print("   - Powered on")
            print("   - In pairing/broadcast mode")
            print("   - Within Bluetooth range")
            return
        
        # Check if saved devices are available
        selected_devices = []
        if saved_devices:
            saved_addresses = {d["address"] for d in saved_devices}
            saved_names = [d["name"] for d in saved_devices]
            
            for device in devices:
                if device.address in saved_addresses:
                    selected_devices.append(device)
            
            if selected_devices:
                print(f"✨ Found saved device(s): {', '.join(d.name or d.address for d in selected_devices)}")
                print("   Auto-connecting... (run with --forget to reset)\n")
        
        # If no saved devices found, show selection menu
        if not selected_devices:
            # Display found devices
            print(f"\n📱 Found {len(devices)} device(s):\n")
            for i, device in enumerate(devices):
                name = device.name or "Unknown Device"
                print(f"   [{i + 1}] {name} ({device.address})")
            
            print(f"\n   [0] Connect to ALL devices")
            print(f"   [q] Quit\n")
            
            # Get user selection
            while True:
                try:
                    choice = input("Select device(s) to connect (comma-separated, e.g., 1,2): ").strip()
                    
                    if choice.lower() == 'q':
                        return
                    
                    if choice == '0':
                        selected_devices = devices
                        break
                    
                    indices = [int(x.strip()) - 1 for x in choice.split(',')]
                    selected_devices = [devices[i] for i in indices if 0 <= i < len(devices)]
                    
                    if selected_devices:
                        break
                    print("Invalid selection. Try again.")
                except (ValueError, IndexError):
                    print("Invalid input. Enter numbers separated by commas, 0 for all, or q to quit.")
            
            # Save selected devices for next time
            self.save_devices(selected_devices)
            print(f"\n💾 Saved device selection for next time.")
        
        # Connect to selected devices
        print()
        for device in selected_devices:
            try:
                await self.connect_to_device(device)
            except Exception as e:
                print(f"❌ Error connecting to {device.name}: {e}")
        
        if not self.clients:
            print("\n❌ Could not connect to any devices.")
            return
        
        # Main data display loop
        print("\n" + "=" * 60)
        print("📊 Receiving data... (Press Ctrl+C to stop)")
        print("=" * 60 + "\n")
        
        try:
            # Keep running until interrupted
            while True:
                await asyncio.sleep(1)
                # Check if any client is still connected
                connected = any(c.is_connected for c in self.clients)
                if not connected:
                    print("\n\n⚠️  All devices disconnected.")
                    break
        except KeyboardInterrupt:
            print("\n\n🛑 Stopping...")
        finally:
            # Cleanup
            for client in self.clients:
                if client.is_connected:
                    await client.disconnect()
            print("👋 Disconnected. Goodbye!")


async def main():
    reader = CyclingDataReader()
    
    # Check for --forget flag to clear saved devices
    if "--forget" in sys.argv:
        if CONFIG_FILE.exists():
            CONFIG_FILE.unlink()
            print("🗑️  Cleared saved device preferences.\n")
    
    await reader.run()


if __name__ == "__main__":
    asyncio.run(main())
