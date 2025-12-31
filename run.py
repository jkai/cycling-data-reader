#!/usr/bin/env python3
"""
Cycling Data Reader - Main Entry Point

A real-time BLE cycling data reader with web GUI.
Connect to your stationary bike/trainer and view power, cadence, speed, and heart rate.

Usage:
    python run.py [--host HOST] [--port PORT] [--debug] [--no-browser]

Environment Variables:
    CYCLING_HOST        - Host to bind to (default: 0.0.0.0)
    CYCLING_PORT        - Port to listen on (default: 5050)
    CYCLING_DEBUG       - Enable debug mode (default: false)
    CYCLING_SCAN_TIMEOUT - BLE scan timeout in seconds (default: 10)
"""

import argparse
import logging
import signal
import sys
import webbrowser
from typing import NoReturn

from app import __version__
from app.config import config
from app.web import app


def setup_logging(debug: bool = False) -> None:
    """Configure application logging."""
    level = logging.DEBUG if debug else logging.INFO
    format_str = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    
    if debug:
        logging.basicConfig(level=level, format=format_str)
    else:
        # Simpler format for production
        logging.basicConfig(
            level=level,
            format='%(asctime)s - %(levelname)s - %(message)s',
            datefmt='%H:%M:%S'
        )
    
    # Reduce noise from libraries
    logging.getLogger('bleak').setLevel(logging.WARNING)
    logging.getLogger('werkzeug').setLevel(logging.WARNING)


def signal_handler(signum, frame) -> NoReturn:
    """Handle shutdown signals gracefully."""
    print("\n\n🛑 Shutting down...")
    sys.exit(0)


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='Cycling Data Reader - Real-time BLE fitness data',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    
    parser.add_argument(
        '--host',
        default=config.HOST,
        help=f'Host to bind to (default: {config.HOST})'
    )
    parser.add_argument(
        '--port', '-p',
        type=int,
        default=config.PORT,
        help=f'Port to listen on (default: {config.PORT})'
    )
    parser.add_argument(
        '--debug', '-d',
        action='store_true',
        default=config.DEBUG,
        help='Enable debug mode'
    )
    parser.add_argument(
        '--no-browser',
        action='store_true',
        help='Do not open browser automatically'
    )
    parser.add_argument(
        '--version', '-v',
        action='version',
        version=f'Cycling Data Reader {__version__}'
    )
    
    return parser.parse_args()


def main() -> None:
    """Main entry point."""
    args = parse_args()
    
    # Setup
    setup_logging(args.debug)
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    logger = logging.getLogger(__name__)
    
    # Print banner
    print()
    print("=" * 50)
    print(f"🚴 Cycling Data Reader v{__version__}")
    print("=" * 50)
    print(f"   Web UI: http://localhost:{args.port}")
    print(f"   Debug:  {args.debug}")
    print("=" * 50)
    print()
    
    # Open browser
    if not args.no_browser:
        webbrowser.open(f'http://localhost:{args.port}')
        logger.info("Opened browser")
    
    # Run server
    logger.info(f"Starting server on {args.host}:{args.port}")
    
    try:
        app.run(
            host=args.host,
            port=args.port,
            debug=args.debug,
            threaded=True,
            use_reloader=False  # Disable reloader to avoid BLE issues
        )
    except Exception as e:
        logger.error(f"Server error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
