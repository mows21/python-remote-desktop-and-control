"""
Constants module for remote desktop and control application.

This module contains all configuration constants, command strings,
and magic numbers used throughout the application.
"""

# Variable names for configuration
VAR_SCALE = 'scale'
VAR_SCALE_DEFAULT = 0.5
VAR_MONITOR = 'monitor'
VAR_MONITOR_DEFAULT = 0
VAR_SHOULD_UPDATE_COMMANDS = 'update_commands'
VAR_SHOULD_UPDATE_COMMANDS_DEFAULT = True

# Command strings
COMMAND_SET_VAR = 'set_var'
COMMAND_SEND_SCREENSHOT = 'send_screenshot'
COMMAND_NEW_COMMAND = 'command'
COMMAND_AUTH_REQUEST = 'auth_request'
COMMAND_AUTH_RESPONSE = 'auth_response'
COMMAND_AUTH_SUCCESS = 'auth_success'
COMMAND_AUTH_FAILED = 'auth_failed'

# Network and buffer constants
BUFFER_SIZE = 65000  # Maximum buffer size for network transmission
FLUSH_INTERVAL = 0.05  # Interval in seconds for flushing network buffers
COMMAND_UPDATE_INTERVAL = 0.01  # Interval in seconds for command updates

# Image quality constants
JPEG_QUALITY = 60  # JPEG compression quality (0-100)

# Mouse movement constants
MOUSE_MOVEMENT_SPEED = 10  # Pixels per frame for mouse movement

# Security Constants
MAX_MESSAGE_SIZE = 10485760  # 10MB max message size
MAX_JSON_SIZE = 1048576  # 1MB max JSON size
AUTH_TIMEOUT = 30  # 30 seconds to complete authentication
SESSION_TIMEOUT = 3600  # 1 hour session timeout
MAX_MONITORS = 10  # Maximum number of monitors supported
MIN_SCALE = 0.1  # Minimum scale value
MAX_SCALE = 1.0  # Maximum scale value
MAX_AUTH_ATTEMPTS = 3  # Maximum authentication attempts before disconnect
AUTH_LOCKOUT_TIME = 60  # Lockout time in seconds after max attempts

# Allowed variable names for validation
ALLOWED_VARIABLES = {VAR_SCALE, VAR_MONITOR, VAR_SHOULD_UPDATE_COMMANDS}

# Allowed command names for validation
ALLOWED_COMMANDS = {'MoveMouse', 'MouseInput', 'KeyboardInput'}