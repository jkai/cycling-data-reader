"""Application configuration."""

import os
from pathlib import Path
from dataclasses import dataclass


@dataclass
class Config:
    """Application configuration settings."""
    
    # Server settings
    HOST: str = os.getenv("CYCLING_HOST", "0.0.0.0")
    PORT: int = int(os.getenv("CYCLING_PORT", "5050"))
    DEBUG: bool = os.getenv("CYCLING_DEBUG", "false").lower() == "true"
    
    # BLE settings
    SCAN_TIMEOUT: float = float(os.getenv("CYCLING_SCAN_TIMEOUT", "10.0"))
    
    # File paths
    BASE_DIR: Path = Path(__file__).parent.parent
    CONFIG_FILE: Path = BASE_DIR / ".cycling_reader_config.json"
    
    # BLE Service UUIDs
    HEART_RATE_SERVICE: str = "0000180d-0000-1000-8000-00805f9b34fb"
    CYCLING_POWER_SERVICE: str = "00001818-0000-1000-8000-00805f9b34fb"
    CYCLING_SPEED_CADENCE_SERVICE: str = "00001816-0000-1000-8000-00805f9b34fb"
    FITNESS_MACHINE_SERVICE: str = "00001826-0000-1000-8000-00805f9b34fb"
    
    # BLE Characteristic UUIDs
    HEART_RATE_MEASUREMENT: str = "00002a37-0000-1000-8000-00805f9b34fb"
    CYCLING_POWER_MEASUREMENT: str = "00002a63-0000-1000-8000-00805f9b34fb"
    CSC_MEASUREMENT: str = "00002a5b-0000-1000-8000-00805f9b34fb"
    INDOOR_BIKE_DATA: str = "00002ad2-0000-1000-8000-00805f9b34fb"
    
    # Device detection keywords
    FITNESS_KEYWORDS: tuple = (
        'bike', 'trainer', 'wahoo', 'tacx', 'elite', 'kickr',
        'hrm', 'heart', 'power', 'cadence', 'speed', 'zwift',
        'peloton', 'stages', 'garmin', 'polar', 'saris', 'mksm',
        'neo', 'flux', 'direto', 'hammer', 'magnus'
    )


config = Config()
