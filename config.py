"""
Configuration management for Python Remote Desktop and Control (PRDAC)

This module provides centralized configuration for the application.
Settings can be overridden by creating a config_override.py file.
"""

import logging
from typing import Dict, Any

# ============================================================================
# Network Settings
# ============================================================================

# Default host for server mode (0.0.0.0 = all interfaces)
DEFAULT_HOST = '0.0.0.0'

# Default port for connections
DEFAULT_PORT = 5005

# Connection timeout in seconds
CONNECTION_TIMEOUT = 30

# Maximum message size in bytes (10MB)
MAX_MESSAGE_SIZE = 10 * 1024 * 1024


# ============================================================================
# Display Settings
# ============================================================================

# Default JPEG quality for screenshots (1-100)
# Lower values = smaller file size, lower quality
# Higher values = larger file size, higher quality
JPEG_QUALITY = 60

# Default scaling factor for screenshots (0.1-1.0)
# 1.0 = full resolution, 0.5 = half resolution
DEFAULT_SCALE = 0.5

# Default monitor to capture (0 = primary monitor)
DEFAULT_MONITOR = 0

# Maximum monitors supported
MAX_MONITORS = 10


# ============================================================================
# Performance Settings
# ============================================================================

# Default FPS target (frames per second)
TARGET_FPS = 30

# Command update interval in seconds
COMMAND_UPDATE_INTERVAL = 0.01

# Mouse movement speed (pixels per update)
MOUSE_MOVE_SPEED = 10

# Whether to update commands by default
DEFAULT_UPDATE_COMMANDS = True


# ============================================================================
# Security Settings
# ============================================================================

# Enable authentication (requires username/password)
AUTH_ENABLED = False

# Enable SSL/TLS encryption
SSL_ENABLED = False

# Path to SSL certificate file
SSL_CERT_PATH = './certs/server.crt'

# Path to SSL private key file
SSL_KEY_PATH = './certs/server.key'

# Allowed IP addresses (empty list = allow all)
# Example: ALLOWED_IPS = ['192.168.1.100', '10.0.0.50']
ALLOWED_IPS = []

# Enable connection logging
LOG_CONNECTIONS = True


# ============================================================================
# Logging Configuration
# ============================================================================

# Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
LOG_LEVEL = logging.INFO

# Log file path (None = no file logging)
LOG_FILE = None

# Log format string
LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'

# Date format for logs
LOG_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'


# ============================================================================
# Application Settings
# ============================================================================

# Application name
APP_NAME = 'Python Remote Desktop and Control'

# Application version
APP_VERSION = '1.0.0'

# Enable debug mode
DEBUG_MODE = False


# ============================================================================
# Configuration Override
# ============================================================================

def get_config() -> Dict[str, Any]:
    """
    Get the current configuration as a dictionary.

    Returns:
        Dictionary containing all configuration values
    """
    config = {
        # Network
        'DEFAULT_HOST': DEFAULT_HOST,
        'DEFAULT_PORT': DEFAULT_PORT,
        'CONNECTION_TIMEOUT': CONNECTION_TIMEOUT,
        'MAX_MESSAGE_SIZE': MAX_MESSAGE_SIZE,

        # Display
        'JPEG_QUALITY': JPEG_QUALITY,
        'DEFAULT_SCALE': DEFAULT_SCALE,
        'DEFAULT_MONITOR': DEFAULT_MONITOR,
        'MAX_MONITORS': MAX_MONITORS,

        # Performance
        'TARGET_FPS': TARGET_FPS,
        'COMMAND_UPDATE_INTERVAL': COMMAND_UPDATE_INTERVAL,
        'MOUSE_MOVE_SPEED': MOUSE_MOVE_SPEED,
        'DEFAULT_UPDATE_COMMANDS': DEFAULT_UPDATE_COMMANDS,

        # Security
        'AUTH_ENABLED': AUTH_ENABLED,
        'SSL_ENABLED': SSL_ENABLED,
        'SSL_CERT_PATH': SSL_CERT_PATH,
        'SSL_KEY_PATH': SSL_KEY_PATH,
        'ALLOWED_IPS': ALLOWED_IPS,
        'LOG_CONNECTIONS': LOG_CONNECTIONS,

        # Logging
        'LOG_LEVEL': LOG_LEVEL,
        'LOG_FILE': LOG_FILE,
        'LOG_FORMAT': LOG_FORMAT,
        'LOG_DATE_FORMAT': LOG_DATE_FORMAT,

        # Application
        'APP_NAME': APP_NAME,
        'APP_VERSION': APP_VERSION,
        'DEBUG_MODE': DEBUG_MODE,
    }

    # Try to import overrides
    try:
        import config_override
        overrides = {k: v for k, v in vars(config_override).items()
                    if not k.startswith('_')}
        config.update(overrides)
    except ImportError:
        pass

    return config


def setup_logging():
    """
    Configure logging based on settings.
    """
    logging.basicConfig(
        level=LOG_LEVEL,
        format=LOG_FORMAT,
        datefmt=LOG_DATE_FORMAT,
        filename=LOG_FILE
    )


# Initialize logging when module is imported
if __name__ != '__main__':
    setup_logging()
