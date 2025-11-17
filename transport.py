"""
Transport module for network connections.

This module provides factory classes for setting up client and server
connections using Twisted, with optional SSL/TLS encryption support.
"""

import datetime
import logging
import os
from typing import Optional, Tuple, Any

from OpenSSL import crypto, SSL
from twisted.internet import reactor, ssl
from twisted.internet._sslverify import ClientContextFactory
from twisted.internet.protocol import (
    Factory, ReconnectingClientFactory, Protocol
)

from controller import ControllerProtocol, FactoryControllerBase
from controllee import ControlleeProtocol

# Configure logging
logger = logging.getLogger(__name__)

# SSL certificate configuration
DEFAULT_CERT_FILE = "server.crt"
DEFAULT_KEY_FILE = "server.key"
SSL_KEY_SIZE = 2048
SSL_VALIDITY_DAYS = 365


class OurClientFactory(ReconnectingClientFactory):
    """
    Custom client factory with reconnection support.

    This factory automatically attempts to reconnect if the connection is lost,
    with a maximum delay between attempts.

    Attributes:
        maxDelay: Maximum delay between reconnection attempts in seconds
        factor: Exponential backoff factor (1 = constant delay)
    """

    maxDelay: int = 5
    factor: int = 1

    def buildProtocol(self, addr: Any) -> Optional[Protocol]:
        """
        Build a protocol instance for the connection.

        Args:
            addr: Address information from Twisted

        Returns:
            Protocol instance or None
        """
        logger.info("Building protocol for address: %s", addr)
        self.resetDelay()
        return ReconnectingClientFactory.buildProtocol(self, addr)


class ControllerFactoryServer(FactoryControllerBase, Factory):
    """
    Factory for controller in server mode.

    Creates controller protocol instances when clients connect.
    """
    pass


class ControllerFactoryClient(FactoryControllerBase, OurClientFactory):
    """
    Factory for controller in client mode.

    Creates controller protocol instances with automatic reconnection.
    """
    pass


class ControlleeFactoryServer(Factory):
    """
    Factory for controllee in server mode.

    Creates controllee protocol instances when clients connect.
    """
    protocol = ControlleeProtocol


class ControlleeFactoryClient(OurClientFactory):
    """
    Factory for controllee in client mode.

    Creates controllee protocol instances with automatic reconnection.
    """
    protocol = ControlleeProtocol


def generate_self_signed_cert(
    cert_file: str = DEFAULT_CERT_FILE,
    key_file: str = DEFAULT_KEY_FILE
) -> Tuple[str, str]:
    """
    Generate a self-signed SSL certificate for testing purposes.

    WARNING: This generates a self-signed certificate which provides encryption
    but NOT authentication. Use proper CA-signed certificates in production!

    Args:
        cert_file: Path where the certificate will be saved
        key_file: Path where the private key will be saved

    Returns:
        Tuple of (cert_file, key_file) paths

    Raises:
        Exception: If certificate generation fails
    """
    if os.path.exists(cert_file) and os.path.exists(key_file):
        logger.info("Using existing certificate: %s", cert_file)
        return cert_file, key_file

    logger.warning("=" * 70)
    logger.warning("Generating self-signed SSL certificate!")
    logger.warning("This provides encryption but NOT authentication.")
    logger.warning("Use proper CA-signed certificates in production!")
    logger.warning("=" * 70)

    try:
        # Create a key pair
        key = crypto.PKey()
        key.generate_key(crypto.TYPE_RSA, SSL_KEY_SIZE)
        logger.debug("Generated RSA key pair (%d bits)", SSL_KEY_SIZE)

        # Create a self-signed certificate
        cert = crypto.X509()
        cert.get_subject().C = "US"
        cert.get_subject().ST = "State"
        cert.get_subject().L = "City"
        cert.get_subject().O = "Python Remote Desktop"
        cert.get_subject().OU = "Development"
        cert.get_subject().CN = "localhost"

        cert.set_serial_number(1000)
        cert.gmtime_adj_notBefore(0)
        cert.gmtime_adj_notAfter(SSL_VALIDITY_DAYS * 24 * 60 * 60)
        cert.set_issuer(cert.get_subject())
        cert.set_pubkey(key)
        cert.sign(key, 'sha256')
        logger.debug("Created X.509 certificate (valid for %d days)", SSL_VALIDITY_DAYS)

        # Write certificate and key to files
        with open(cert_file, "wb") as f:
            f.write(crypto.dump_certificate(crypto.FILETYPE_PEM, cert))

        with open(key_file, "wb") as f:
            f.write(crypto.dump_privatekey(crypto.FILETYPE_PEM, key))

        logger.info("Generated self-signed certificate: %s", cert_file)
        logger.info("Generated private key: %s", key_file)

        return cert_file, key_file

    except Exception as e:
        logger.error("Failed to generate SSL certificate: %s", e)
        raise


def get_ssl_context(
    is_server: bool = True,
    cert_file: str = DEFAULT_CERT_FILE,
    key_file: str = DEFAULT_KEY_FILE
) -> Any:
    """
    Create SSL context for secure connections.

    Args:
        is_server: True for server-side context, False for client-side
        cert_file: Path to certificate file
        key_file: Path to private key file

    Returns:
        SSL context factory for Twisted

    Raises:
        Exception: If SSL context creation fails
    """
    try:
        if is_server:
            # Generate certificate if it doesn't exist
            cert_file, key_file = generate_self_signed_cert(cert_file, key_file)

            # Create server-side SSL context
            context_factory = ssl.DefaultOpenSSLContextFactory(
                key_file,
                cert_file
            )
            logger.info("SSL/TLS enabled for server connections")
            return context_factory
        else:
            # Create client-side SSL context

            class InsecureClientContextFactory(ClientContextFactory):
                """
                Client SSL context that accepts self-signed certificates.

                WARNING: This is insecure! Use proper verification in production!
                """

                def getContext(self) -> Any:
                    """
                    Get the SSL context.

                    Returns:
                        OpenSSL context with verification disabled
                    """
                    ctx = ClientContextFactory.getContext(self)
                    # Don't verify server certificate (needed for self-signed certs)
                    # WARNING: This is insecure! Use proper verification in production!
                    ctx.set_verify(SSL.VERIFY_NONE, lambda *args: True)
                    return ctx

            context_factory = InsecureClientContextFactory()
            logger.warning("SSL/TLS enabled with certificate verification DISABLED")
            logger.warning("This is acceptable for testing but INSECURE for production!")
            return context_factory

    except Exception as e:
        logger.error("Failed to create SSL context: %s", e)
        raise


def get_transport(
    ip: Optional[str],
    is_controller: bool,
    port: int,
    use_ssl: bool = True
) -> Factory:
    """
    Create transport for remote desktop connection.

    This function sets up either a server (listening) or client (connecting)
    transport with optional SSL/TLS encryption.

    Args:
        ip: IP address to connect to (None for server mode)
        is_controller: True for controller, False for controllee
        port: Port number to use
        use_ssl: Enable SSL/TLS encryption (strongly recommended)

    Returns:
        Factory instance for the connection

    Raises:
        Exception: If transport setup fails
    """
    try:
        if ip is None:
            # Server mode
            factory = ControllerFactoryServer() if is_controller else ControlleeFactoryServer()

            if use_ssl:
                ssl_context = get_ssl_context(is_server=True)
                reactor.listenSSL(port, factory, ssl_context)
                logger.info("Listening on port %d with SSL/TLS encryption", port)
            else:
                reactor.listenTCP(port, factory)
                logger.warning("Listening on port %d WITHOUT encryption!", port)
                logger.warning("Consider enabling SSL/TLS for production use")

            return factory
        else:
            # Client mode
            factory = ControllerFactoryClient() if is_controller else ControlleeFactoryClient()

            if use_ssl:
                ssl_context = get_ssl_context(is_server=False)
                reactor.connectSSL(ip, port, factory, ssl_context)
                logger.info("Connecting to %s:%d with SSL/TLS encryption", ip, port)
            else:
                reactor.connectTCP(ip, port, factory)
                logger.warning("Connecting to %s:%d WITHOUT encryption!", ip, port)
                logger.warning("Consider enabling SSL/TLS for production use")

            return factory

    except Exception as e:
        logger.error("Failed to set up transport: %s", e)
        raise
