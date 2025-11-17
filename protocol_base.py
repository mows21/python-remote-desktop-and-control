"""
Protocol base module for network communication.

This module provides the base protocol class for handling network communication
using Twisted, including message framing, buffering, authentication, and asynchronous processing.
"""

import json
import logging
import struct
import time
from typing import Optional, Tuple

from twisted.internet import reactor
from twisted.internet.protocol import Protocol
from twisted.python.failure import Failure

from constants import (
    BUFFER_SIZE, FLUSH_INTERVAL, MAX_MESSAGE_SIZE, AUTH_TIMEOUT,
    MAX_AUTH_ATTEMPTS, COMMAND_AUTH_REQUEST, COMMAND_AUTH_RESPONSE,
    COMMAND_AUTH_SUCCESS, COMMAND_AUTH_FAILED
)
from security import get_security_config

# Configure logging
logger = logging.getLogger(__name__)

# Message format: 64-bit unsigned integer for message length
NUM_FORMAT = '<Q'


class ProtocolBase(Protocol):
    """
    Base protocol class for network communication with authentication.

    This class handles message framing, buffering, authentication, and asynchronous
    data transmission using Twisted. Messages are prefixed with their length and
    sent/received in chunks.

    Attributes:
        buffer: Outgoing message buffer
        receive_buffer: Incoming data buffer
        receive_message_length: Expected length of current incoming message (-1 if unknown)
        is_authenticated: Whether the connection is authenticated
        session_token: Authentication session token
        auth_start_time: Timestamp when authentication started
        auth_attempts: Number of failed authentication attempts
        security_config: Security configuration object
    """

    def __init__(self) -> None:
        """Initialize the protocol with empty buffers and authentication state."""
        self.buffer: bytes = bytes([])
        self.receive_buffer: bytes = bytes([])
        self.receive_message_length: int = -1
        self.is_authenticated: bool = False
        self.session_token: Optional[str] = None
        self.auth_start_time: Optional[float] = None
        self.auth_attempts: int = 0
        self.security_config = get_security_config()

        # Schedule periodic buffer flushing
        try:
            reactor.callLater(FLUSH_INTERVAL, self.flush)
        except Exception as e:
            logger.error("Failed to schedule buffer flush: %s", e)

    def write_message(self, new_bytes: bytes) -> None:
        """
        Queue a message for transmission.

        Messages are prefixed with their length and added to the outgoing buffer.
        The actual transmission happens during periodic flush operations.

        Args:
            new_bytes: Message data to send
        """
        try:
            self.buffer += struct.pack(NUM_FORMAT, len(new_bytes))
            self.buffer += new_bytes
        except struct.error as e:
            logger.error("Failed to pack message length: %s", e)
        except Exception as e:
            logger.error("Error queueing message: %s", e)

    def flush(self) -> None:
        """
        Flush the outgoing buffer to the network.

        Sends up to BUFFER_SIZE bytes from the buffer and schedules the next flush.
        This method is called periodically to batch multiple messages together.
        """
        try:
            if len(self.buffer) > 0 and self.transport is not None:
                self.transport.write(self.buffer[:BUFFER_SIZE])
                self.buffer = self.buffer[BUFFER_SIZE:]
        except AttributeError as e:
            logger.error("Transport not available during flush: %s", e)
        except Exception as e:
            logger.error("Error during buffer flush: %s", e)
        finally:
            # Schedule next flush
            try:
                reactor.callLater(FLUSH_INTERVAL, self.flush)
            except Exception as e:
                logger.error("Failed to schedule next flush: %s", e)

    def dataReceived(self, data: bytes) -> None:
        """
        Handle incoming data from the network.

        This method is called by Twisted when data arrives. Data is added to the
        receive buffer and processed to extract complete messages.

        Args:
            data: Incoming data bytes
        """
        try:
            self.receive_buffer += data
            self.process_message()
        except Exception as e:
            logger.error("Error processing received data: %s", e)

    def process_message(self) -> None:
        """
        Process the receive buffer to extract complete messages.

        This method handles message framing by:
        1. Reading the message length header (if not yet read)
        2. Validating the message size against security limits
        3. Extracting the message body once enough data is available
        4. Recursively processing additional messages in the buffer

        The method calls message_received_secure() for each complete message.
        """
        try:
            if self.receive_message_length == -1:
                # Need to read message length header
                size = struct.calcsize(NUM_FORMAT)
                if len(self.receive_buffer) < size:
                    return

                self.receive_message_length = struct.unpack(
                    NUM_FORMAT,
                    self.receive_buffer[:size]
                )[0]

                # Security: Check message size limit
                if self.receive_message_length > MAX_MESSAGE_SIZE:
                    logger.error(
                        "Message size %d exceeds maximum %d",
                        self.receive_message_length,
                        MAX_MESSAGE_SIZE
                    )
                    self.transport.loseConnection()
                    return

                self.receive_buffer = self.receive_buffer[size:]
                self.process_message()
            else:
                # Have message length, check if full message is available
                if self.receive_message_length <= len(self.receive_buffer):
                    buffer_copy = self.receive_buffer[:self.receive_message_length]
                    self.receive_buffer = self.receive_buffer[self.receive_message_length:]
                    self.receive_message_length = -1
                    self.message_received_secure(buffer_copy)
                    self.process_message()
        except struct.error as e:
            logger.error("Error unpacking message length: %s", e)
            self.receive_message_length = -1
            self.receive_buffer = bytes([])
        except Exception as e:
            logger.error("Error during message processing: %s", e)
            self.receive_message_length = -1

    def connectionMade(self) -> None:
        """
        Called when connection is established.

        Initializes authentication state and requests authentication if this
        is the client side of the connection.
        """
        try:
            Protocol.connectionMade(self)
            self.auth_start_time = time.time()
            logger.info("Connection established, awaiting authentication...")

            # Send authentication request to server if this is client side
            if not self.is_server_side():
                self.request_authentication()
        except Exception as e:
            logger.error("Error during connection setup: %s", e)

    def is_server_side(self) -> bool:
        """
        Determine if this is the server side of the connection.

        Override in subclasses to indicate if this is server or client.

        Returns:
            True if server side, False if client side
        """
        return True

    def request_authentication(self) -> None:
        """Request authentication from peer."""
        try:
            auth_request = COMMAND_AUTH_REQUEST.encode('ascii')
            self.write_message(auth_request)
            logger.debug("Authentication request sent")
        except Exception as e:
            logger.error("Error sending authentication request: %s", e)

    def handle_auth_request(self) -> None:
        """
        Handle authentication request.

        Override in client implementations to provide credentials.
        """
        logger.debug("Received authentication request")

    def validate_credentials(self, username: str, password: str) -> bool:
        """
        Validate username and password.

        Args:
            username: Username to validate
            password: Password to validate

        Returns:
            True if authentication successful, False otherwise
        """
        try:
            success, token = self.security_config.authenticate(username, password)
            if success:
                self.is_authenticated = True
                self.session_token = token
                logger.info("Authentication successful for user: %s", username)
                return True
            else:
                self.auth_attempts += 1
                logger.warning(
                    "Authentication failed for user: %s (attempt %d/%d)",
                    username,
                    self.auth_attempts,
                    MAX_AUTH_ATTEMPTS
                )

                if self.auth_attempts >= MAX_AUTH_ATTEMPTS:
                    logger.error("Maximum authentication attempts reached, disconnecting...")
                    reactor.callLater(1, self.transport.loseConnection)

                return False
        except Exception as e:
            logger.error("Error validating credentials: %s", e)
            return False

    def send_auth_response(self, username: str, password: str) -> None:
        """
        Send authentication credentials to server.

        Args:
            username: Username for authentication
            password: Password for authentication
        """
        try:
            auth_data = {
                'username': username,
                'password': password
            }
            message = COMMAND_AUTH_RESPONSE.encode('ascii') + json.dumps(auth_data).encode('utf-8')
            self.write_message(message)
            logger.debug("Authentication response sent for user: %s", username)
        except Exception as e:
            logger.error("Error sending authentication response: %s", e)

    def handle_auth_response(self, data: bytes) -> None:
        """
        Handle authentication response from client.

        Args:
            data: Message data containing authentication credentials
        """
        try:
            json_data = data[len(COMMAND_AUTH_RESPONSE):].decode('utf-8')
            auth_data = json.loads(json_data)
            username = auth_data.get('username', '')
            password = auth_data.get('password', '')

            if self.validate_credentials(username, password):
                # Send success message
                self.write_message(COMMAND_AUTH_SUCCESS.encode('ascii'))
            else:
                # Send failure message
                self.write_message(COMMAND_AUTH_FAILED.encode('ascii'))
        except json.JSONDecodeError as e:
            logger.error("Invalid JSON in authentication response: %s", e)
            self.write_message(COMMAND_AUTH_FAILED.encode('ascii'))
        except Exception as e:
            logger.error("Error processing authentication: %s", e)
            self.write_message(COMMAND_AUTH_FAILED.encode('ascii'))

    def check_auth_timeout(self) -> bool:
        """
        Check if authentication has timed out.

        Returns:
            True if authentication timed out, False otherwise
        """
        if not self.is_authenticated and self.auth_start_time:
            elapsed = time.time() - self.auth_start_time
            if elapsed > AUTH_TIMEOUT:
                logger.error("Authentication timeout after %.1f seconds", elapsed)
                try:
                    self.transport.loseConnection()
                except Exception as e:
                    logger.error("Error closing connection: %s", e)
                return True
        return False

    def message_received_secure(self, message: bytes) -> None:
        """
        Secure message handler with authentication check.

        This wraps the original message_received() method and handles
        authentication messages before passing authenticated messages
        to the subclass implementation.

        Args:
            message: Complete message data
        """
        # Check authentication timeout
        if self.check_auth_timeout():
            return

        # Decode message to check if it's an auth command
        try:
            decoded = message.decode('ascii', errors='ignore')
        except Exception as e:
            logger.error("Error decoding message: %s", e)
            decoded = ''

        # Handle authentication messages
        if decoded.startswith(COMMAND_AUTH_REQUEST):
            self.handle_auth_request()
            return
        elif decoded.startswith(COMMAND_AUTH_RESPONSE):
            self.handle_auth_response(message)
            return
        elif decoded.startswith(COMMAND_AUTH_SUCCESS):
            self.is_authenticated = True
            logger.info("Authentication successful!")
            return
        elif decoded.startswith(COMMAND_AUTH_FAILED):
            logger.warning("Authentication failed!")
            self.auth_attempts += 1
            if self.auth_attempts >= MAX_AUTH_ATTEMPTS:
                logger.error("Maximum authentication attempts reached")
                try:
                    self.transport.loseConnection()
                except Exception as e:
                    logger.error("Error closing connection: %s", e)
            return

        # Require authentication for all other messages
        if self.security_config.require_auth and not self.is_authenticated:
            logger.warning("Received message before authentication, ignoring")
            return

        # Pass to subclass implementation
        try:
            self.message_received(message)
        except Exception as e:
            logger.error("Error in message handler: %s", e)

    def message_received(self, message: bytes) -> None:
        """
        Handle a complete authenticated message.

        Override this in subclasses to handle authenticated messages.

        Args:
            message: Complete message data
        """
        pass

    def connectionLost(self, reason: Failure = None) -> None:
        """
        Called when the connection is closed.

        Args:
            reason: Reason for connection loss (Twisted Failure object)
        """
        if reason:
            logger.info("Connection lost: %s", reason.getErrorMessage())
        else:
            logger.info("Connection closed")
