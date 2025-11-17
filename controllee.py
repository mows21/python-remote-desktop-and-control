"""
Controllee module for remote desktop control.

This module implements the controllee protocol - the computer being controlled.
It handles incoming commands, captures screenshots, and sends them to the controller.
"""

import io
import json
import logging
from typing import Dict, Any, Optional

import PIL.Image
from mss import mss
from twisted.internet import reactor
from twisted.python.failure import Failure

import commands
from constants import (
    VAR_SCALE, VAR_SCALE_DEFAULT, VAR_MONITOR, VAR_MONITOR_DEFAULT,
    VAR_SHOULD_UPDATE_COMMANDS, VAR_SHOULD_UPDATE_COMMANDS_DEFAULT,
    COMMAND_SEND_SCREENSHOT, COMMAND_SET_VAR, COMMAND_NEW_COMMAND,
    MAX_JSON_SIZE, ALLOWED_VARIABLES, ALLOWED_COMMANDS, MAX_MONITORS,
    JPEG_QUALITY
)
from protocol_base import ProtocolBase
from security import InputValidator

# Configure logging
logger = logging.getLogger(__name__)


class ControlleeProtocol(ProtocolBase):
    """
    Protocol for the controlled computer (controllee).

    This class handles receiving control commands from a controller,
    capturing and sending screenshots, and managing the command queue.

    Attributes:
        config: Configuration dictionary with settings like monitor, scale, etc.
        commands: Command queue manager for executing control commands
    """

    def __init__(self) -> None:
        """Initialize the controllee protocol with default configuration."""
        super().__init__()
        logger.info("Controllee initialized")

        self.config: Dict[str, Any] = {}

        # Initialize configuration with default values
        self.set_variable(VAR_SCALE, VAR_SCALE_DEFAULT, False)
        self.set_variable(VAR_MONITOR, VAR_MONITOR_DEFAULT, False)
        self.set_variable(VAR_SHOULD_UPDATE_COMMANDS, VAR_SHOULD_UPDATE_COMMANDS_DEFAULT, False)
        self.print_config()

        # Schedule initial screenshot
        try:
            reactor.callLater(1, self.send_screenshot)
        except Exception as e:
            logger.error("Failed to schedule initial screenshot: %s", e)

        # Start command processor thread
        self.commands: commands.Commands = commands.Commands(self.config)
        self.commands.start()

    def message_received(self, data: bytes) -> None:
        """
        Handle received messages with input validation.

        This method processes incoming commands from the controller, including
        screenshot requests, configuration changes, and control commands.

        Args:
            data: Message data bytes
        """
        try:
            decoded = data.decode('utf-8')
        except UnicodeDecodeError as e:
            logger.error("Invalid UTF-8 encoding: %s", e)
            return

        # Handle screenshot request
        if decoded == COMMAND_SEND_SCREENSHOT:
            self.send_screenshot()
            return

        # Handle variable setting
        if decoded.startswith(COMMAND_SET_VAR):
            self._handle_set_variable(decoded)
            return

        # Handle new command
        if decoded.startswith(COMMAND_NEW_COMMAND):
            self._handle_new_command(decoded)
            return

    def _handle_set_variable(self, decoded: str) -> None:
        """
        Handle SET_VAR command with validation.

        Args:
            decoded: Decoded message string
        """
        json_data = decoded[len(COMMAND_SET_VAR):]

        # Validate JSON
        is_valid, parsed, error = InputValidator.validate_json(
            json_data.encode('utf-8'),
            MAX_JSON_SIZE
        )
        if not is_valid:
            logger.error("Invalid JSON in SET_VAR command: %s", error)
            return

        # Validate variable name
        variable = parsed.get('variable', '')
        is_valid, error = InputValidator.validate_variable_name(variable, ALLOWED_VARIABLES)
        if not is_valid:
            logger.error("Invalid variable name: %s", error)
            return

        # Validate value based on variable type
        value = parsed.get('value')
        if variable == VAR_SCALE:
            is_valid, error = InputValidator.validate_scale(value)
            if not is_valid:
                logger.error("Invalid scale value: %s", error)
                return
        elif variable == VAR_MONITOR:
            is_valid, error = InputValidator.validate_monitor_number(value, MAX_MONITORS)
            if not is_valid:
                logger.error("Invalid monitor number: %s", error)
                return

        self.set_variable(variable, value)

    def _handle_new_command(self, decoded: str) -> None:
        """
        Handle NEW_COMMAND with validation.

        Args:
            decoded: Decoded message string
        """
        json_data = decoded[len(COMMAND_NEW_COMMAND):]

        # Validate JSON
        is_valid, parsed, error = InputValidator.validate_json(
            json_data.encode('utf-8'),
            MAX_JSON_SIZE
        )
        if not is_valid:
            logger.error("Invalid JSON in NEW_COMMAND: %s", error)
            return

        # Validate command structure
        if not isinstance(parsed, list) or len(parsed) < 1:
            logger.error("Command must be a list with at least one element")
            return

        command_name = parsed[0]

        # Validate command name
        is_valid, error = InputValidator.validate_command_name(command_name, ALLOWED_COMMANDS)
        if not is_valid:
            logger.error("Invalid command name: %s", error)
            return

        # Additional validation based on command type
        if command_name == 'MoveMouse' and len(parsed) >= 3:
            x, y = parsed[1], parsed[2]
            is_valid, error = InputValidator.validate_coordinates(x, y)
            if not is_valid:
                logger.error("Invalid mouse coordinates: %s", error)
                return

        # Execute validated command
        try:
            self.commands.add_command(*parsed)
        except Exception as e:
            logger.error("Failed to execute command: %s", e)

    def set_variable(self, variable: str, value: Any, should_print: bool = True) -> None:
        """
        Set a configuration variable.

        Args:
            variable: Variable name
            value: Variable value
            should_print: Whether to print the updated configuration
        """
        self.config[variable] = value
        if should_print:
            self.print_config()

    def print_config(self) -> None:
        """Print the current configuration."""
        logger.info("Configuration: %s", self.config)

    def is_server_side(self) -> bool:
        """
        Determine if this is the server side of the connection.

        Returns:
            True if server side, False if client side
        """
        # This will be determined by the transport layer
        return hasattr(self, '_is_server') and self._is_server

    def send_screenshot(self) -> None:
        """
        Capture and send a screenshot to the controller.

        The screenshot is captured from the configured monitor, scaled according
        to the configured scale factor, and compressed as JPEG before transmission.
        """
        try:
            with io.BytesIO() as output:
                with mss() as sct:
                    monitor_request = self.config[VAR_MONITOR]
                    monitor_request = min(len(sct.monitors) - 1, monitor_request)

                    # Capture screenshot
                    ss = sct.grab(sct.monitors[monitor_request])
                    ss = PIL.Image.frombytes('RGB', ss.size, ss.bgra, 'raw', 'BGRX')

                    # Scale if necessary
                    if self.config[VAR_SCALE] < 1:
                        new_width = int(ss.size[0] * self.config[VAR_SCALE])
                        new_height = int(ss.size[1] * self.config[VAR_SCALE])
                        ss = ss.resize((new_width, new_height))

                    # Compress and send
                    ss.save(output, format="JPEG", quality=JPEG_QUALITY)
                    self.write_message(output.getvalue())
                    logger.debug("Screenshot sent")
        except Exception as e:
            logger.error("Failed to send screenshot: %s", e)

    def connectionLost(self, reason: Failure = None) -> None:
        """
        Handle connection loss and cleanup resources.

        Args:
            reason: Reason for connection loss (Twisted Failure object)
        """
        logger.info("Connection lost, cleaning up resources...")

        # Signal the command thread to stop
        self.commands.should_run = False

        # Wait for the thread to finish (with timeout to prevent hanging)
        if self.commands.is_alive():
            self.commands.join(timeout=2.0)
            if self.commands.is_alive():
                logger.warning("Command thread did not terminate within timeout")

        logger.info("Cleanup complete")

        # Call parent implementation
        super().connectionLost(reason)
