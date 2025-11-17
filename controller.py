"""
Controller module for remote desktop control.

This module implements the controller protocol - the computer that controls
another computer remotely. It provides a GUI for displaying the remote screen
and sending mouse/keyboard inputs.
"""

import json
import logging
import time
import tkinter
from io import BytesIO
from typing import Tuple, Optional, Any

from PIL import ImageTk, Image
from mss import mss
from twisted.internet import tksupport, reactor
from twisted.python.failure import Failure

from constants import (
    VAR_MONITOR, VAR_MONITOR_DEFAULT, VAR_SCALE, VAR_SCALE_DEFAULT,
    VAR_SHOULD_UPDATE_COMMANDS, VAR_SHOULD_UPDATE_COMMANDS_DEFAULT,
    COMMAND_SET_VAR, COMMAND_NEW_COMMAND, COMMAND_SEND_SCREENSHOT,
    MAX_MESSAGE_SIZE, ALLOWED_VARIABLES, ALLOWED_COMMANDS, MAX_MONITORS
)
from protocol_base import ProtocolBase
from security import InputValidator

# Configure logging
logger = logging.getLogger(__name__)


class FactoryControllerBase:
    """
    Base factory class for creating controller protocols.

    This class sets up the Tkinter GUI infrastructure that will be shared
    by all controller protocol instances.

    Attributes:
        tk: Root Tkinter window
    """

    def __init__(self) -> None:
        """Initialize the factory with a Tkinter root window."""
        self.tk: tkinter.Tk = tkinter.Tk()
        tksupport.install(self.tk)
        logger.debug("Controller factory initialized")

    def buildProtocol(self, addr: Any) -> 'ControllerProtocol':
        """
        Build a controller protocol instance.

        Args:
            addr: Address information from Twisted

        Returns:
            New ControllerProtocol instance
        """
        logger.info("Building controller protocol for address: %s", addr)
        return ControllerProtocol(self.tk)


class ControllerProtocol(ProtocolBase):
    """
    Protocol for the controlling computer (controller).

    This class provides a GUI for viewing the remote screen and sending
    mouse/keyboard inputs to control the remote computer.

    Attributes:
        root: Tkinter toplevel window
        last_received_time: Timestamp of last received screenshot
        update_var: Tkinter variable for command update checkbox
        fps_label: Label displaying current FPS
        label: Label displaying the remote screen
        current_image: Current ImageTk.PhotoImage being displayed
    """

    def __init__(self, tk: tkinter.Tk) -> None:
        """
        Initialize the controller protocol with GUI.

        Args:
            tk: Parent Tkinter window
        """
        super().__init__()

        logger.info("Controller initialized")
        self.root: tkinter.Toplevel = tkinter.Toplevel(tk)
        self.root.state('zoomed')
        self.root.protocol("WM_DELETE_WINDOW", self.on_close_clicked)
        self.last_received_time: float = time.time()

        # Create control panel
        frame = tkinter.Frame(self.root)
        frame.pack()

        # Dynamically detect number of monitors
        num_monitors = self._detect_monitors()

        # Monitor selector
        tkinter.Label(frame, text='Monitor:').pack(side=tkinter.LEFT)
        mon_scale = tkinter.Scale(
            frame,
            from_=0,
            to=max(0, num_monitors - 1),
            orient=tkinter.HORIZONTAL,
            command=self.change_monitor
        )
        mon_scale.pack(side=tkinter.LEFT)
        mon_scale.set(VAR_MONITOR_DEFAULT)

        # Scale selector
        tkinter.Label(frame, text='Scale:').pack(side=tkinter.LEFT)
        scale_scale = tkinter.Scale(
            frame,
            from_=0.1,
            to=1,
            orient=tkinter.HORIZONTAL,
            resolution=0.1,
            command=self.change_scale
        )
        scale_scale.pack(side=tkinter.LEFT)
        scale_scale.set(VAR_SCALE_DEFAULT)

        # Update commands checkbox
        self.update_var: tkinter.BooleanVar = tkinter.BooleanVar(
            self.root,
            VAR_SHOULD_UPDATE_COMMANDS_DEFAULT
        )
        update_check = tkinter.Checkbutton(
            frame,
            text='Update commands',
            command=self.change_update_commands,
            variable=self.update_var
        )
        update_check.pack(side=tkinter.LEFT)

        # FPS display
        tkinter.Label(frame, text='FPS:').pack(side=tkinter.LEFT)
        self.fps_label: tkinter.Label = tkinter.Label(frame, text='?')
        self.fps_label.pack(side=tkinter.LEFT)

        # Screenshot display
        self.label: tkinter.Label = tkinter.Label(self.root)
        self.label.pack(fill=tkinter.BOTH, expand=True)
        self.current_image: Optional[ImageTk.PhotoImage] = None

        # Bind input events
        self.root.bind('<Key>', self.on_key_down)
        self.root.bind('<KeyRelease>', self.on_key_up)
        self.label.bind('<Button>', self.on_mouse_down)
        self.label.bind('<ButtonRelease>', self.on_mouse_up)

    def _detect_monitors(self) -> int:
        """
        Detect the number of available monitors.

        Returns:
            Number of monitors detected
        """
        try:
            with mss() as sct:
                # mss.monitors includes the "All in One" monitor at index 0
                # Actual monitors start at index 1
                num_monitors = len(sct.monitors) - 1
                logger.debug("Detected %d monitors", num_monitors)
                return num_monitors
        except Exception as e:
            logger.error("Failed to detect monitors: %s", e)
            return 1  # Default to 1 monitor

    def change_scale(self, new_scale: str) -> None:
        """
        Handle scale change with validation.

        Args:
            new_scale: New scale value as string
        """
        try:
            scale_value = float(new_scale)
            is_valid, error = InputValidator.validate_scale(scale_value)
            if not is_valid:
                logger.error("Invalid scale value: %s", error)
                return
            self.set_value(VAR_SCALE, scale_value)
        except ValueError as e:
            logger.error("Invalid scale value format: %s", e)

    def change_monitor(self, new_monitor: str) -> None:
        """
        Handle monitor change with validation.

        Args:
            new_monitor: New monitor number as string
        """
        try:
            monitor_value = int(new_monitor)
            is_valid, error = InputValidator.validate_monitor_number(monitor_value, MAX_MONITORS)
            if not is_valid:
                logger.error("Invalid monitor number: %s", error)
                return
            self.set_value(VAR_MONITOR, monitor_value)
        except ValueError as e:
            logger.error("Invalid monitor value format: %s", e)

    def change_update_commands(self) -> None:
        """Handle update commands checkbox change."""
        self.set_value(VAR_SHOULD_UPDATE_COMMANDS, self.update_var.get())

    def set_value(self, variable: str, value: Any) -> None:
        """
        Set a variable value with validation.

        Args:
            variable: Variable name
            value: Variable value
        """
        # Validate variable name
        is_valid, error = InputValidator.validate_variable_name(variable, ALLOWED_VARIABLES)
        if not is_valid:
            logger.error("Invalid variable name: %s", error)
            return

        # Create and send message
        try:
            to_send = COMMAND_SET_VAR.encode('ascii')
            to_send += json.dumps({
                'variable': variable,
                'value': value
            }).encode('utf-8')
            self.write_message(to_send)
            logger.debug("Set %s = %s", variable, value)
        except Exception as e:
            logger.error("Failed to send setValue command: %s", e)

    def send_command(self, command_name: str, *args: Any) -> None:
        """
        Send a command with validation.

        Args:
            command_name: Name of the command
            *args: Command arguments
        """
        # Validate command name
        is_valid, error = InputValidator.validate_command_name(command_name, ALLOWED_COMMANDS)
        if not is_valid:
            logger.error("Invalid command name: %s", error)
            return

        # Additional validation for specific commands
        if command_name == 'MoveMouse' and len(args) >= 2:
            x, y = args[0], args[1]
            is_valid, error = InputValidator.validate_coordinates(x, y)
            if not is_valid:
                logger.error("Invalid mouse coordinates: %s", error)
                return

        # Create and send message
        try:
            to_send = COMMAND_NEW_COMMAND.encode('ascii')
            to_send += json.dumps([command_name, *args]).encode('utf-8')
            self.write_message(to_send)
            logger.debug("Sent command: %s %s", command_name, args)
        except Exception as e:
            logger.error("Failed to send command: %s", e)

    def get_local_position(self, x: int, y: int) -> Tuple[float, float]:
        """
        Convert local window coordinates to normalized coordinates (0-1).

        Args:
            x: X coordinate in window
            y: Y coordinate in window

        Returns:
            Tuple of normalized (x, y) coordinates
        """
        label_size = self.get_label_size()
        return (x / label_size[0], y / label_size[1])

    def send_mouse_event(self, event: tkinter.Event, is_down: bool) -> None:
        """
        Send a mouse event to the remote computer.

        Args:
            event: Tkinter mouse event
            is_down: True if button pressed, False if released
        """
        location = self.get_local_position(event.x, event.y)
        self.send_command('MoveMouse', location[0], location[1])
        self.send_command('MouseInput', event.num == 1, is_down)

    def on_mouse_down(self, event: tkinter.Event) -> None:
        """
        Handle mouse button press.

        Args:
            event: Tkinter mouse event
        """
        self.send_mouse_event(event, True)

    def on_mouse_up(self, event: tkinter.Event) -> None:
        """
        Handle mouse button release.

        Args:
            event: Tkinter mouse event
        """
        self.send_mouse_event(event, False)

    def send_key_event(self, event: tkinter.Event, is_down: bool) -> None:
        """
        Send a keyboard event to the remote computer.

        Args:
            event: Tkinter keyboard event
            is_down: True if key pressed, False if released
        """
        self.send_command('KeyboardInput', event.keycode, is_down)

    def on_key_down(self, event: tkinter.Event) -> None:
        """
        Handle key press.

        Args:
            event: Tkinter keyboard event
        """
        self.send_key_event(event, True)

    def on_key_up(self, event: Optional[tkinter.Event] = None) -> None:
        """
        Handle key release.

        Args:
            event: Tkinter keyboard event (optional)
        """
        if event:
            self.send_key_event(event, False)

    def on_close_clicked(self) -> None:
        """Handle window close button click."""
        try:
            self.transport.abortConnection()
            reactor.stop()
            logger.info("Controller window closed")
        except Exception as e:
            logger.error("Error closing connection: %s", e)

    def get_label_size(self) -> Tuple[int, int]:
        """
        Get the current size of the screenshot display label.

        Returns:
            Tuple of (width, height) in pixels
        """
        return (self.label.winfo_width(), self.label.winfo_height())

    def is_server_side(self) -> bool:
        """
        Determine if this is the server side of the connection.

        Returns:
            True if server side, False if client side
        """
        return hasattr(self, '_is_server') and self._is_server

    def message_received(self, data: bytes) -> None:
        """
        Handle received screenshot data with validation.

        Args:
            data: Screenshot image data
        """
        try:
            # Validate data size
            if len(data) > MAX_MESSAGE_SIZE:
                logger.error("Received data exceeds maximum size: %d > %d", len(data), MAX_MESSAGE_SIZE)
                return

            new_size = self.get_label_size()

            # Validate and load image data
            try:
                img = Image.open(BytesIO(data))
            except Exception as e:
                logger.error("Invalid image data received: %s", e)
                return

            # Resize and display
            img = img.resize(new_size)
            self.current_image = ImageTk.PhotoImage(img)
            self.label.configure(image=self.current_image)

            # Update FPS
            elapsed = time.time() - self.last_received_time
            if elapsed > 0:
                fps = 1.0 / elapsed
                self.fps_label['text'] = f'{fps:.1f}'

            self.last_received_time = time.time()

            # Request next screenshot
            self.write_message(COMMAND_SEND_SCREENSHOT.encode('ascii'))
        except Exception as e:
            logger.error("Failed to process screenshot: %s", e)

    def connectionLost(self, reason: Failure = None) -> None:
        """
        Handle connection loss.

        Args:
            reason: Reason for connection loss (Twisted Failure object)
        """
        logger.info("Connection lost: %s", reason)
        super().connectionLost(reason)

        if self.root is not None:
            try:
                self.root.destroy()
                self.root = None
            except Exception as e:
                logger.error("Error destroying window: %s", e)
