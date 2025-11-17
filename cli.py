"""
Command-line interface for remote desktop control.

This module provides a command-line interface for starting either a controller
or controllee instance, with options for client/server mode and port selection.
"""

import argparse
import logging
import sys
from typing import Optional

from twisted.internet import reactor

from transport import get_transport

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('remote_desktop.log')
    ]
)

logger = logging.getLogger(__name__)

# Default port for remote desktop connections
DEFAULT_PORT = 5005


def parse_arguments() -> argparse.Namespace:
    """
    Parse command-line arguments.

    Returns:
        Parsed arguments namespace

    Raises:
        SystemExit: If arguments are invalid
    """
    parser = argparse.ArgumentParser(
        description='Remote desktop control application. '
                    'Choose to be a controller (controls another computer) '
                    'or controllee (computer being controlled).',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  Start as controller server (wait for controllee to connect):
    python cli.py controller

  Start as controller client (connect to controllee):
    python cli.py controller --host 192.168.1.100

  Start as controllee server (wait for controller to connect):
    python cli.py controllee

  Start as controllee client (connect to controller):
    python cli.py controllee --host 192.168.1.100

  Use custom port:
    python cli.py controller --port 8080
        """
    )

    parser.add_argument(
        'mode',
        choices=['controller', 'controllee'],
        help='Controller: Control another computer. '
             'Controllee: Be controlled by another computer.'
    )

    parser.add_argument(
        '--host',
        type=str,
        default=None,
        help='IP address or hostname to connect to (client mode). '
             'If not specified, starts in server mode (listens for connections).'
    )

    parser.add_argument(
        '--port',
        type=int,
        default=DEFAULT_PORT,
        help=f'Port number for connection (default: {DEFAULT_PORT})'
    )

    parser.add_argument(
        '--no-ssl',
        action='store_true',
        help='Disable SSL/TLS encryption (NOT recommended for production)'
    )

    parser.add_argument(
        '--log-level',
        type=str,
        default='INFO',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'],
        help='Set logging level (default: INFO)'
    )

    return parser.parse_args()


def validate_arguments(args: argparse.Namespace) -> bool:
    """
    Validate parsed arguments.

    Args:
        args: Parsed arguments namespace

    Returns:
        True if arguments are valid, False otherwise
    """
    # Validate port number
    if not (1 <= args.port <= 65535):
        logger.error("Invalid port number: %d (must be between 1 and 65535)", args.port)
        return False

    # Warn about security risks
    if args.no_ssl:
        logger.warning("=" * 70)
        logger.warning("SSL/TLS encryption is DISABLED!")
        logger.warning("Your connection will NOT be encrypted.")
        logger.warning("This is NOT recommended for production use.")
        logger.warning("=" * 70)

    return True


def main() -> None:
    """
    Main entry point for the CLI application.

    Parses arguments, sets up logging, creates transport, and starts the reactor.
    """
    try:
        # Parse and validate arguments
        args = parse_arguments()

        # Configure logging level
        logging.getLogger().setLevel(getattr(logging, args.log_level))

        if not validate_arguments(args):
            sys.exit(1)

        # Determine mode
        is_controller = args.mode == 'controller'
        use_ssl = not args.no_ssl

        # Log startup information
        mode_str = "controller" if is_controller else "controllee"
        network_mode = "client" if args.host else "server"

        logger.info("=" * 70)
        logger.info("Starting remote desktop %s in %s mode", mode_str, network_mode)

        if args.host:
            logger.info("Connecting to: %s:%d", args.host, args.port)
        else:
            logger.info("Listening on port: %d", args.port)

        logger.info("SSL/TLS encryption: %s", "enabled" if use_ssl else "DISABLED")
        logger.info("=" * 70)

        # Create transport
        factory = get_transport(args.host, is_controller, args.port, use_ssl)
        logger.info("Transport created: %s", factory.__class__.__name__)

        # Start reactor
        logger.info("Starting reactor...")
        reactor.run()

    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt, shutting down...")
        try:
            reactor.stop()
        except Exception as e:
            logger.error("Error stopping reactor: %s", e)
        sys.exit(0)

    except Exception as e:
        logger.error("Fatal error: %s", e, exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
