"""
Commands module for remote desktop control.

This module provides command classes for handling mouse and keyboard input,
as well as a command queue manager for processing commands sequentially.
"""

import logging
import math
import threading
import time
from typing import List, Tuple, Optional, Dict, Any

from pynput import mouse, keyboard
from mss import mss

from constants import (
    VAR_MONITOR, COMMAND_UPDATE_INTERVAL, MOUSE_MOVEMENT_SPEED,
    VAR_SHOULD_UPDATE_COMMANDS
)

# Configure logging
logger = logging.getLogger(__name__)


def vector_subtract(a: Tuple[float, float], b: Tuple[float, float]) -> Tuple[float, float]:
    """
    Subtract vector b from vector a.

    Args:
        a: First vector as (x, y) tuple
        b: Second vector as (x, y) tuple

    Returns:
        Resulting vector as (x, y) tuple
    """
    return (a[0] - b[0], a[1] - b[1])


def vector_length(vec: Tuple[float, float]) -> float:
    """
    Calculate the length of a vector.

    Args:
        vec: Vector as (x, y) tuple

    Returns:
        Length of the vector
    """
    return math.sqrt(vec[0] * vec[0] + vec[1] * vec[1])


def vector_normalize(vec: Tuple[float, float], l: Optional[float] = None) -> Tuple[float, float]:
    """
    Normalize a vector to unit length.

    Args:
        vec: Vector as (x, y) tuple
        l: Pre-calculated length (optional, will be calculated if not provided)

    Returns:
        Normalized vector as (x, y) tuple, or (0, 0) if length is 0
    """
    if l is None:
        l = vector_length(vec)
    if l > 0:
        return (vec[0] / l, vec[1] / l)
    else:
        return (0, 0)


def vector_multiply(vec: Tuple[float, float], m: float) -> Tuple[float, float]:
    """
    Multiply a vector by a scalar.

    Args:
        vec: Vector as (x, y) tuple
        m: Scalar multiplier

    Returns:
        Multiplied vector as (x, y) tuple
    """
    return (vec[0] * m, vec[1] * m)


def vector_round(vec: Tuple[float, float]) -> Tuple[int, int]:
    """
    Round vector components to nearest integers.

    Args:
        vec: Vector as (x, y) tuple

    Returns:
        Rounded vector as (x, y) tuple of integers
    """
    return (round(vec[0]), round(vec[1]))


class CommandBase:
    """
    Base class for all command types.

    This class provides common functionality for command lifecycle management,
    including initialization, starting, updating, and finishing.

    Attributes:
        is_done: Whether the command has finished executing
        config: Configuration dictionary
        frame: Current frame counter
        time_start: Timestamp when command started
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        """
        Initialize the command base.

        Args:
            config: Configuration dictionary containing command settings
        """
        self.is_done: bool = False
        self.config: Dict[str, Any] = config
        self.frame: int = -1
        self.time_start: float = 0.0
        logger.debug("Command created: %s", self)

    def start(self) -> None:
        """Start executing the command."""
        self.time_start = time.time()
        logger.debug("Command started: %s", self)

    def update(self) -> None:
        """Update the command state (called each frame)."""
        self.frame += 1

    def time(self) -> float:
        """
        Get elapsed time since command started.

        Returns:
            Elapsed time in seconds
        """
        return time.time() - self.time_start

    def finish(self) -> None:
        """Mark the command as finished."""
        self.is_done = True
        logger.debug("Command finished: %s", self)

    def __str__(self) -> str:
        """
        Get string representation of the command.

        Returns:
            Command class name
        """
        return self.__class__.__name__


class CommandMoveMouse(CommandBase):
    """
    Command for moving the mouse cursor to a target position.

    The mouse moves gradually towards the target at a constant speed,
    providing smooth movement rather than instant teleportation.

    Attributes:
        speed: Movement speed in pixels per frame
        target: Target position as (x, y) tuple
        controller: Mouse controller instance
    """

    speed: int = MOUSE_MOVEMENT_SPEED

    def __init__(self, config: Dict[str, Any], x: float, y: float) -> None:
        """
        Initialize mouse movement command.

        Args:
            config: Configuration dictionary
            x: Target x position (normalized 0-1)
            y: Target y position (normalized 0-1)
        """
        try:
            with mss() as sct:
                m = sct.monitors[config[VAR_MONITOR]]
                self.target: Tuple[int, int] = (
                    round(m['width'] * x + m['left']),
                    round(m['height'] * y + m['top'])
                )
        except (IndexError, KeyError) as e:
            logger.error("Failed to get monitor configuration: %s", e)
            # Default to screen origin if monitor config fails
            self.target = (round(x * 1920), round(y * 1080))

        super().__init__(config)

    def start(self) -> None:
        """Start the mouse movement command."""
        super().start()
        self.controller: mouse.Controller = mouse.Controller()

    def update(self) -> None:
        """
        Update mouse position towards target.

        Moves the mouse cursor incrementally towards the target position
        at the configured speed.
        """
        super().update()

        try:
            vec_to_target = vector_subtract(self.target, self.controller.position)
            l = vector_length(vec_to_target)
            if l < self.speed:
                self.controller.position = self.target
                self.finish()
            else:
                rel = vector_normalize(vec_to_target, l)
                rel = vector_multiply(rel, self.speed)
                rel = vector_round(rel)
                self.controller.move(rel[0], rel[1])
        except Exception as e:
            logger.error("Error during mouse movement: %s", e)
            self.finish()

    def __str__(self) -> str:
        """
        Get string representation of the command.

        Returns:
            Description of mouse movement
        """
        return f'Move mouse {self.target[0]}x{self.target[1]}'


class CommandMouseInput(CommandBase):
    """
    Command for pressing or releasing mouse buttons.

    Attributes:
        is_left: Whether the left button is affected (False for right button)
        is_down: Whether to press (True) or release (False) the button
    """

    def __init__(self, config: Dict[str, Any], is_left: bool, is_down: bool) -> None:
        """
        Initialize mouse input command.

        Args:
            config: Configuration dictionary
            is_left: True for left button, False for right button
            is_down: True to press, False to release
        """
        self.is_left: bool = is_left
        self.is_down: bool = is_down
        super().__init__(config)

    def update(self) -> None:
        """
        Execute the mouse button press or release.

        The action is performed on the first frame only.
        """
        super().update()
        if self.frame == 0:
            try:
                controller = mouse.Controller()
                btn = mouse.Button.left if self.is_left else mouse.Button.right
                if self.is_down:
                    controller.press(btn)
                else:
                    controller.release(btn)
            except Exception as e:
                logger.error("Error during mouse input: %s", e)
        self.finish()

    def __str__(self) -> str:
        """
        Get string representation of the command.

        Returns:
            Description of mouse button action
        """
        button = 'Left' if self.is_left else 'Right'
        action = 'Down' if self.is_down else 'Up'
        return f'{button} mouse {action}'


class CommandKeyboardInput(CommandBase):
    """
    Command for pressing or releasing keyboard keys.

    Attributes:
        keycode: Keycode of the key to press/release
        is_down: Whether to press (True) or release (False) the key
    """

    def __init__(self, config: Dict[str, Any], keycode: int, is_down: bool) -> None:
        """
        Initialize keyboard input command.

        Args:
            config: Configuration dictionary
            keycode: Integer keycode of the key
            is_down: True to press, False to release
        """
        self.keycode: int = keycode
        self.is_down: bool = is_down
        super().__init__(config)

    def update(self) -> None:
        """
        Execute the keyboard key press or release.

        The action is performed on the first frame only.
        """
        super().update()
        if self.frame == 0:
            try:
                controller = keyboard.Controller()
                kc = keyboard.KeyCode.from_vk(self.keycode)
                if self.is_down:
                    controller.press(kc)
                else:
                    controller.release(kc)
            except Exception as e:
                logger.error("Error during keyboard input: %s", e)
        self.finish()

    def __str__(self) -> str:
        """
        Get string representation of the command.

        Returns:
            Description of keyboard action
        """
        action = 'Press' if self.is_down else 'Release'
        return f'{action} {self.keycode}'


class Commands(threading.Thread):
    """
    Command queue manager for processing commands sequentially.

    This class manages a queue of commands and processes them one at a time
    in a separate thread.

    Attributes:
        command_mappings: Dictionary mapping command names to command classes
        current_commands: List of pending commands
        should_run: Flag to control thread execution
        config: Configuration dictionary
    """

    command_mappings: Dict[str, type] = {
        'MoveMouse': CommandMoveMouse,
        'MouseInput': CommandMouseInput,
        'KeyboardInput': CommandKeyboardInput
    }

    def __init__(self, config: Dict[str, Any], *args, **kwargs) -> None:
        """
        Initialize the command queue manager.

        Args:
            config: Configuration dictionary
            *args: Additional positional arguments for Thread
            **kwargs: Additional keyword arguments for Thread
        """
        super().__init__(*args, **kwargs)
        self.current_commands: List[CommandBase] = []
        self.should_run: bool = True
        self.config: Dict[str, Any] = config

    def add_command(self, command_name: str, *args: Any) -> None:
        """
        Add a new command to the queue by name.

        Args:
            command_name: Name of the command class
            *args: Arguments to pass to the command constructor

        Raises:
            KeyError: If command_name is not in command_mappings
        """
        try:
            instance = self.command_mappings[command_name](self.config, *args)
            self.add_command_instance(instance)
        except KeyError:
            logger.error("Unknown command type: %s", command_name)
        except Exception as e:
            logger.error("Error creating command %s: %s", command_name, e)

    def add_command_instance(self, command_instance: CommandBase) -> None:
        """
        Add a command instance to the queue.

        Args:
            command_instance: Command instance to add
        """
        self.current_commands.append(command_instance)
        if len(self.current_commands) == 1:
            self.current_commands[0].start()

    def finish_current_command(self) -> None:
        """
        Remove the current command and start the next one.

        This is called when a command finishes executing.
        """
        if len(self.current_commands) > 0:
            self.current_commands = self.current_commands[1:]
            if len(self.current_commands) > 0:
                self.current_commands[0].start()

    def update_command(self) -> None:
        """
        Update the current command.

        If the command is finished, it will be removed from the queue.
        """
        if len(self.current_commands) > 0:
            self.current_commands[0].update()
            if self.current_commands[0].is_done:
                self.finish_current_command()

    def run(self) -> None:
        """
        Main thread loop for processing commands.

        Continuously updates commands while should_run is True.
        """
        logger.info("Command processor thread started")
        while self.should_run:
            if self.config[VAR_SHOULD_UPDATE_COMMANDS]:
                try:
                    self.update_command()
                except Exception as e:
                    logger.error("Error processing command: %s", e)
            time.sleep(COMMAND_UPDATE_INTERVAL)
        logger.info("Command processor thread stopped")
