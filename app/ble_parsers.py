"""BLE data parsers for fitness device characteristics."""

import struct
from typing import Dict, Any, Optional

# State for calculating cadence/speed from cumulative values
_csc_state = {
    "last_crank_revs": None,
    "last_crank_time": None,
    "last_wheel_revs": None,
    "last_wheel_time": None,
}


def reset_csc_state() -> None:
    """Reset the cadence/speed calculation state."""
    _csc_state["last_crank_revs"] = None
    _csc_state["last_crank_time"] = None
    _csc_state["last_wheel_revs"] = None
    _csc_state["last_wheel_time"] = None


def parse_heart_rate(data: bytearray) -> Dict[str, Any]:
    """
    Parse Heart Rate Measurement characteristic (0x2A37).
    
    Args:
        data: Raw BLE characteristic data
        
    Returns:
        Dict with 'heart_rate' in bpm
    """
    flags = data[0]
    hr_format_16bit = flags & 0x01
    
    if hr_format_16bit:
        heart_rate = struct.unpack_from("<H", data, 1)[0]
    else:
        heart_rate = data[1]
    
    return {"heart_rate": heart_rate}


def parse_cycling_power(data: bytearray) -> Dict[str, Any]:
    """
    Parse Cycling Power Measurement characteristic (0x2A63).
    
    Args:
        data: Raw BLE characteristic data
        
    Returns:
        Dict with 'power' in watts, optionally 'cadence' in rpm
    """
    flags = struct.unpack_from("<H", data, 0)[0]
    power = struct.unpack_from("<h", data, 2)[0]
    
    result: Dict[str, Any] = {"power": power}
    offset = 4
    
    # Skip optional fields based on flags
    if flags & 0x01:  # Pedal power balance
        offset += 1
    if flags & 0x04:  # Accumulated torque
        offset += 2
    if flags & 0x10:  # Wheel revolution data
        offset += 6
    
    # Crank revolution data
    if flags & 0x20:
        crank_revs = struct.unpack_from("<H", data, offset)[0]
        crank_time = struct.unpack_from("<H", data, offset + 2)[0]
        
        if _csc_state["last_crank_revs"] is not None:
            rev_diff = crank_revs - _csc_state["last_crank_revs"]
            time_diff = crank_time - _csc_state["last_crank_time"]
            
            # Handle rollover
            if rev_diff < 0:
                rev_diff += 65536
            if time_diff < 0:
                time_diff += 65536
            
            if time_diff > 0:
                cadence = (rev_diff / (time_diff / 1024)) * 60
                result["cadence"] = int(cadence)
        
        _csc_state["last_crank_revs"] = crank_revs
        _csc_state["last_crank_time"] = crank_time
    
    return result


def parse_csc_measurement(data: bytearray) -> Dict[str, Any]:
    """
    Parse Cycling Speed and Cadence Measurement characteristic (0x2A5B).
    
    Args:
        data: Raw BLE characteristic data
        
    Returns:
        Dict with optional 'speed' in km/h and 'cadence' in rpm
    """
    flags = data[0]
    result: Dict[str, Any] = {}
    offset = 1
    
    # Wheel revolution data
    if flags & 0x01:
        wheel_revs = struct.unpack_from("<I", data, offset)[0]
        wheel_time = struct.unpack_from("<H", data, offset + 4)[0]
        
        if _csc_state["last_wheel_revs"] is not None:
            rev_diff = wheel_revs - _csc_state["last_wheel_revs"]
            time_diff = wheel_time - _csc_state["last_wheel_time"]
            
            if time_diff < 0:
                time_diff += 65536
            
            if time_diff > 0 and rev_diff >= 0:
                # Assuming 2.1m wheel circumference (700x25c)
                wheel_circumference = 2.1
                speed_mps = (rev_diff * wheel_circumference) / (time_diff / 1024)
                result["speed"] = round(speed_mps * 3.6, 1)
        
        _csc_state["last_wheel_revs"] = wheel_revs
        _csc_state["last_wheel_time"] = wheel_time
        offset += 6
    
    # Crank revolution data
    if flags & 0x02:
        crank_revs = struct.unpack_from("<H", data, offset)[0]
        crank_time = struct.unpack_from("<H", data, offset + 2)[0]
        
        if _csc_state["last_crank_revs"] is not None:
            rev_diff = crank_revs - _csc_state["last_crank_revs"]
            time_diff = crank_time - _csc_state["last_crank_time"]
            
            if rev_diff < 0:
                rev_diff += 65536
            if time_diff < 0:
                time_diff += 65536
            
            if time_diff > 0:
                cadence = (rev_diff / (time_diff / 1024)) * 60
                result["cadence"] = int(cadence)
        
        _csc_state["last_crank_revs"] = crank_revs
        _csc_state["last_crank_time"] = crank_time
    
    return result


def parse_indoor_bike_data(data: bytearray) -> Dict[str, Any]:
    """
    Parse FTMS Indoor Bike Data characteristic (0x2AD2).
    
    Args:
        data: Raw BLE characteristic data
        
    Returns:
        Dict with available metrics: power, cadence, speed, heart_rate, resistance
    """
    flags = struct.unpack_from("<H", data, 0)[0]
    result: Dict[str, Any] = {}
    offset = 2
    
    # Instantaneous Speed (inverted flag logic - 0 means present)
    if not (flags & 0x01):
        speed_raw = struct.unpack_from("<H", data, offset)[0]
        result["speed"] = round(speed_raw * 0.01, 1)
        offset += 2
    
    # Average Speed
    if flags & 0x02:
        offset += 2
    
    # Instantaneous Cadence
    if flags & 0x04:
        cadence_raw = struct.unpack_from("<H", data, offset)[0]
        result["cadence"] = int(cadence_raw * 0.5)
        offset += 2
    
    # Average Cadence
    if flags & 0x08:
        offset += 2
    
    # Total Distance
    if flags & 0x10:
        offset += 3
    
    # Resistance Level
    if flags & 0x20:
        resistance = struct.unpack_from("<h", data, offset)[0]
        result["resistance"] = resistance
        offset += 2
    
    # Instantaneous Power
    if flags & 0x40:
        power = struct.unpack_from("<h", data, offset)[0]
        result["power"] = power
        offset += 2
    
    # Average Power
    if flags & 0x80:
        offset += 2
    
    # Heart Rate (in extended flags)
    if flags & 0x200:
        result["heart_rate"] = data[offset]
    
    return result
