"""
GUI launcher for remote desktop control.

This module provides a simple Tkinter GUI for launching either a controller
or controllee instance, with options for client/server mode.
"""

import logging
import sys
import tkinter as tk
from tkinter import simpledialog, messagebox
from typing import Optional

from twisted.internet import tksupport, reactor

from transport import get_transport

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('remote_desktop_gui.log')
    ]
)

logger = logging.getLogger(__name__)

# Default port for remote desktop connections
DEFAULT_PORT = 5005


class RemoteDesktopLauncher:
    """
    GUI launcher for remote desktop application.

    Provides a simple interface for choosing between controller/controllee
    modes and client/server network configurations.

    Attributes:
        root: Main Tkinter window
        is_server: BooleanVar for server/client mode selection
        port: Port number for connections
    """

    def __init__(self) -> None:
        """Initialize the launcher GUI."""
        logger.info("Initializing remote desktop launcher")

        self.root: tk.Tk = tk.Tk()
        self.root.title("Remote Desktop Launcher")
        self.root.geometry("300x250")
        self.root.resizable(False, False)

        self.is_server: tk.BooleanVar = tk.BooleanVar(self.root, value=True)
        self.port: int = DEFAULT_PORT

        self._create_widgets()
        self._setup_window()

    def _create_widgets(self) -> None:
        """Create and layout GUI widgets."""
        # Header
        header = tk.Label(
            self.root,
            text="Remote Desktop Control",
            font=("Arial", 14, "bold"),
            pady=10
        )
        header.pack(fill=tk.X)

        # Mode selection frame
        mode_frame = tk.LabelFrame(
            self.root,
            text="Mode",
            padx=10,
            pady=10
        )
        mode_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # Controller button
        controller_button = tk.Button(
            mode_frame,
            text="Control Another Computer",
            command=self.start_controller,
            bg="#4CAF50",
            fg="white",
            font=("Arial", 10, "bold"),
            pady=10
        )
        controller_button.pack(fill=tk.X, pady=2)

        # Controllee button
        controllee_button = tk.Button(
            mode_frame,
            text="Be Controlled",
            command=self.start_controllee,
            bg="#2196F3",
            fg="white",
            font=("Arial", 10, "bold"),
            pady=10
        )
        controllee_button.pack(fill=tk.X, pady=2)

        # Network options frame
        network_frame = tk.LabelFrame(
            self.root,
            text="Network Options",
            padx=10,
            pady=10
        )
        network_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # Server radio button
        server_radio = tk.Radiobutton(
            network_frame,
            text="Server (Wait for Connection)",
            variable=self.is_server,
            value=True,
            font=("Arial", 9)
        )
        server_radio.pack(fill=tk.X)

        # Client radio button
        client_radio = tk.Radiobutton(
            network_frame,
            text="Client (Connect to Host)",
            variable=self.is_server,
            value=False,
            font=("Arial", 9)
        )
        client_radio.pack(fill=tk.X)

        # Port configuration button
        port_button = tk.Button(
            self.root,
            text=f"Port: {self.port}",
            command=self._configure_port,
            font=("Arial", 8)
        )
        port_button.pack(pady=5)

    def _setup_window(self) -> None:
        """Set up window properties and event handlers."""
        tksupport.install(self.root)
        self.root.protocol("WM_DELETE_WINDOW", self.window_closed)

    def _configure_port(self) -> None:
        """Open dialog to configure port number."""
        try:
            port_str = simpledialog.askstring(
                "Port Configuration",
                f"Enter port number (1-65535):",
                initialvalue=str(self.port),
                parent=self.root
            )

            if port_str:
                port = int(port_str)
                if 1 <= port <= 65535:
                    self.port = port
                    logger.info("Port changed to: %d", port)
                else:
                    messagebox.showerror(
                        "Invalid Port",
                        "Port must be between 1 and 65535"
                    )
        except ValueError:
            messagebox.showerror(
                "Invalid Input",
                "Please enter a valid port number"
            )
        except Exception as e:
            logger.error("Error configuring port: %s", e)
            messagebox.showerror(
                "Error",
                f"Failed to configure port: {e}"
            )

    def base_start(self, is_controller: bool) -> None:
        """
        Start a remote desktop session.

        Args:
            is_controller: True for controller mode, False for controllee mode
        """
        try:
            client_ip: Optional[str] = None

            # Get IP address if in client mode
            if not self.is_server.get():
                client_ip = simpledialog.askstring(
                    "Client Configuration",
                    "Enter host IP address or hostname:",
                    parent=self.root
                )

                if not client_ip:
                    logger.info("Connection cancelled by user")
                    return

            # Determine mode strings for logging
            mode_str = "controller" if is_controller else "controllee"
            network_mode = "server" if client_ip is None else "client"

            logger.info("=" * 70)
            logger.info("Starting %s in %s mode", mode_str, network_mode)

            if client_ip:
                logger.info("Connecting to: %s:%d", client_ip, self.port)
            else:
                logger.info("Listening on port: %d", self.port)

            logger.info("=" * 70)

            # Create transport (with SSL enabled by default)
            factory = get_transport(client_ip, is_controller, self.port, use_ssl=True)
            logger.info("Transport created: %s", factory.__class__.__name__)

        except Exception as e:
            logger.error("Error starting remote desktop: %s", e, exc_info=True)
            messagebox.showerror(
                "Connection Error",
                f"Failed to start remote desktop:\n{e}"
            )

    def start_controller(self) -> None:
        """Start in controller mode."""
        logger.info("Starting controller mode")
        self.base_start(True)

    def start_controllee(self) -> None:
        """Start in controllee mode."""
        logger.info("Starting controllee mode")
        self.base_start(False)

    def window_closed(self) -> None:
        """Handle window close event."""
        try:
            logger.info("Window closed, stopping reactor")
            reactor.stop()
        except Exception as e:
            logger.error("Error stopping reactor: %s", e)
        finally:
            self.root.destroy()

    def run(self) -> None:
        """Run the application main loop."""
        try:
            logger.info("Starting GUI application")
            reactor.run()
        except KeyboardInterrupt:
            logger.info("Received keyboard interrupt")
            self.window_closed()
        except Exception as e:
            logger.error("Fatal error in main loop: %s", e, exc_info=True)
            messagebox.showerror(
                "Fatal Error",
                f"An unexpected error occurred:\n{e}"
            )


def main() -> None:
    """
    Main entry point for the GUI application.

    Creates and runs the RemoteDesktopLauncher.
    """
    try:
        launcher = RemoteDesktopLauncher()
        launcher.run()
    except Exception as e:
        logger.error("Failed to start application: %s", e, exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
