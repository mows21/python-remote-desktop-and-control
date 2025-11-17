"""
Security module for Python Remote Desktop
Provides authentication, session management, and input validation
"""

import hashlib
import secrets
import json
import time
from typing import Dict, Any, Optional, Tuple


class PasswordAuth:
    """Password-based authentication system with salt and hashing"""

    def __init__(self):
        self.users = {}  # username -> (salt, hashed_password)
        self._load_default_credentials()

    def _load_default_credentials(self):
        """Load default credentials - CHANGE THESE IN PRODUCTION!"""
        # Default username: admin, password: changeme
        self.add_user("admin", "changeme")
        print("WARNING: Using default credentials! Change them immediately in production!")

    def _hash_password(self, password: str, salt: bytes) -> bytes:
        """Hash password with salt using SHA-256"""
        return hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100000)

    def add_user(self, username: str, password: str) -> bool:
        """Add a new user with hashed password"""
        if not username or not password:
            return False

        salt = secrets.token_bytes(32)
        hashed = self._hash_password(password, salt)
        self.users[username] = (salt, hashed)
        return True

    def verify_credentials(self, username: str, password: str) -> bool:
        """Verify username and password combination"""
        if username not in self.users:
            # Constant-time comparison to prevent timing attacks
            time.sleep(0.1)
            return False

        salt, stored_hash = self.users[username]
        computed_hash = self._hash_password(password, salt)

        # Constant-time comparison
        return secrets.compare_digest(computed_hash, stored_hash)


class SessionManager:
    """Session token generation and validation"""

    def __init__(self, timeout: int = 3600):
        self.sessions = {}  # token -> (username, expiry_time)
        self.timeout = timeout  # Session timeout in seconds

    def create_session(self, username: str) -> str:
        """Create a new session token for authenticated user"""
        token = secrets.token_urlsafe(32)
        expiry = time.time() + self.timeout
        self.sessions[token] = (username, expiry)
        return token

    def validate_session(self, token: str) -> Tuple[bool, Optional[str]]:
        """Validate session token and return (is_valid, username)"""
        if token not in self.sessions:
            return False, None

        username, expiry = self.sessions[token]

        # Check if session has expired
        if time.time() > expiry:
            del self.sessions[token]
            return False, None

        # Extend session on successful validation
        self.sessions[token] = (username, time.time() + self.timeout)
        return True, username

    def invalidate_session(self, token: str) -> bool:
        """Invalidate a session token"""
        if token in self.sessions:
            del self.sessions[token]
            return True
        return False

    def cleanup_expired_sessions(self):
        """Remove all expired sessions"""
        current_time = time.time()
        expired = [token for token, (_, expiry) in self.sessions.items()
                   if current_time > expiry]
        for token in expired:
            del self.sessions[token]
        return len(expired)


class InputValidator:
    """Input validation for JSON data and command parameters"""

    @staticmethod
    def validate_json(data: bytes, max_size: int = 1048576) -> Tuple[bool, Optional[Dict], str]:
        """
        Validate JSON data
        Returns: (is_valid, parsed_data, error_message)
        """
        if len(data) > max_size:
            return False, None, f"Data exceeds maximum size of {max_size} bytes"

        try:
            decoded = data.decode('utf-8')
        except UnicodeDecodeError as e:
            return False, None, f"Invalid UTF-8 encoding: {str(e)}"

        try:
            parsed = json.loads(decoded)
            return True, parsed, ""
        except json.JSONDecodeError as e:
            return False, None, f"Invalid JSON: {str(e)}"

    @staticmethod
    def validate_monitor_number(monitor: int, max_monitors: int = 10) -> Tuple[bool, str]:
        """Validate monitor number is within acceptable range"""
        if not isinstance(monitor, int):
            return False, "Monitor must be an integer"

        if monitor < 0:
            return False, "Monitor number cannot be negative"

        if monitor > max_monitors:
            return False, f"Monitor number exceeds maximum of {max_monitors}"

        return True, ""

    @staticmethod
    def validate_scale(scale: float) -> Tuple[bool, str]:
        """Validate scale value is within acceptable range"""
        if not isinstance(scale, (int, float)):
            return False, "Scale must be a number"

        if scale <= 0:
            return False, "Scale must be greater than 0"

        if scale > 1.0:
            return False, "Scale cannot exceed 1.0"

        return True, ""

    @staticmethod
    def validate_command_name(command_name: str, allowed_commands: set) -> Tuple[bool, str]:
        """Validate command name against whitelist"""
        if not isinstance(command_name, str):
            return False, "Command name must be a string"

        # Prevent command injection
        if any(char in command_name for char in [';', '&', '|', '\n', '\r', '$', '`']):
            return False, "Command name contains invalid characters"

        if command_name not in allowed_commands:
            return False, f"Command '{command_name}' is not in allowed list"

        return True, ""

    @staticmethod
    def validate_coordinates(x: float, y: float) -> Tuple[bool, str]:
        """Validate coordinate values are normalized between 0 and 1"""
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            return False, "Coordinates must be numbers"

        if x < 0 or x > 1:
            return False, "X coordinate must be between 0 and 1"

        if y < 0 or y > 1:
            return False, "Y coordinate must be between 0 and 1"

        return True, ""

    @staticmethod
    def validate_variable_name(var_name: str, allowed_vars: set) -> Tuple[bool, str]:
        """Validate variable name against whitelist"""
        if not isinstance(var_name, str):
            return False, "Variable name must be a string"

        if var_name not in allowed_vars:
            return False, f"Variable '{var_name}' is not in allowed list"

        return True, ""

    @staticmethod
    def sanitize_string(input_str: str, max_length: int = 256) -> str:
        """Sanitize string input by removing control characters and limiting length"""
        if not isinstance(input_str, str):
            return ""

        # Remove control characters except newline and tab
        sanitized = ''.join(char for char in input_str
                           if char.isprintable() or char in ['\n', '\t'])

        # Limit length
        return sanitized[:max_length]


class SecurityConfig:
    """Central security configuration"""

    def __init__(self):
        self.auth = PasswordAuth()
        self.session_manager = SessionManager(timeout=3600)  # 1 hour timeout
        self.validator = InputValidator()
        self.require_auth = True  # Set to False to disable authentication (NOT RECOMMENDED)

    def authenticate(self, username: str, password: str) -> Tuple[bool, Optional[str]]:
        """
        Authenticate user and create session
        Returns: (success, session_token)
        """
        if self.auth.verify_credentials(username, password):
            token = self.session_manager.create_session(username)
            return True, token
        return False, None

    def validate_session(self, token: str) -> bool:
        """Validate session token"""
        is_valid, _ = self.session_manager.validate_session(token)
        return is_valid

    def logout(self, token: str):
        """Invalidate session"""
        self.session_manager.invalidate_session(token)


# Global security instance
_security_config = None


def get_security_config() -> SecurityConfig:
    """Get or create global security configuration"""
    global _security_config
    if _security_config is None:
        _security_config = SecurityConfig()
    return _security_config
