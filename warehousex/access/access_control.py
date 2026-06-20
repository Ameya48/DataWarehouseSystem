"""
access_control.py
-----------------
Role-Based Access Control (RBAC) for WarehouseX.
Handles user creation, authentication (SHA-256 passwords),
session management with 30-minute timeout, role assignment,
permission checks, and audit logging.
"""

import hashlib
import json
import logging
import os
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from warehousex.config import USERS_FILE, AUDIT_LOG, SESSION_TIMEOUT_MINUTES
from warehousex.models import User, Role

logger = logging.getLogger("warehousex.access")


class AccessControlManager:
    """RBAC manager — users, roles, sessions, and audit log."""

    # Built-in roles
    _DEFAULT_ROLES: Dict[str, Dict] = {
        "admin": {
            "permissions": {"*": ["SELECT", "INSERT", "CREATE", "DROP", "ADMIN"]}
        },
        "analyst": {
            "permissions": {"*": ["SELECT"]}
        },
        "engineer": {
            "permissions": {"*": ["SELECT", "INSERT", "CREATE"]}
        },
    }

    def __init__(self, users_file: str = USERS_FILE, audit_log: str = AUDIT_LOG):
        self.users_file = users_file
        self.audit_log = audit_log
        os.makedirs(os.path.dirname(users_file), exist_ok=True)
        os.makedirs(os.path.dirname(audit_log), exist_ok=True)

        # In-memory stores
        self._users: Dict[str, User] = {}
        self._roles: Dict[str, Role] = {}
        self._sessions: Dict[str, dict] = {}  # token -> {username, created_at}

        self._load_defaults()
        self._load_users()
        logger.info("AccessControlManager ready.")

    # ── Bootstrap ─────────────────────────────────────────────────────────────

    def _load_defaults(self):
        """Populate built-in roles."""
        for rname, rdata in self._DEFAULT_ROLES.items():
            self._roles[rname] = Role(
                role_id=str(uuid.uuid4()),
                name=rname,
                permissions=rdata["permissions"],
            )

    def _load_users(self):
        """Load persisted users from JSON file."""
        if os.path.exists(self.users_file):
            try:
                with open(self.users_file, "r") as fh:
                    data = json.load(fh)
                for udata in data:
                    u = User(**udata)
                    self._users[u.username] = u
            except Exception as exc:
                logger.warning("Could not load users file: %s", exc)

    def _save_users(self):
        """Persist current users to JSON file."""
        data = [
            {
                "user_id": u.user_id,
                "username": u.username,
                "password_hash": u.password_hash,
                "roles": u.roles,
                "session_token": None,   # don't persist tokens
                "last_active": u.last_active,
            }
            for u in self._users.values()
        ]
        with open(self.users_file, "w") as fh:
            json.dump(data, fh, indent=2)

    # ── Users ─────────────────────────────────────────────────────────────────

    @staticmethod
    def _hash_password(password: str) -> str:
        return hashlib.sha256(password.encode()).hexdigest()

    def create_user(self, username: str, password: str,
                    initial_roles: Optional[List[str]] = None) -> User:
        """Create and persist a new user."""
        if username in self._users:
            raise ValueError(f"User '{username}' already exists.")
        user = User(
            user_id=str(uuid.uuid4()),
            username=username,
            password_hash=self._hash_password(password),
            roles=initial_roles or [],
        )
        self._users[username] = user
        self._save_users()
        logger.info("User '%s' created.", username)
        return user

    def authenticate(self, username: str, password: str) -> Optional[str]:
        """
        Verify credentials.  Returns a session token on success, None on failure.
        """
        user = self._users.get(username)
        if user is None or user.password_hash != self._hash_password(password):
            self._write_audit(username, "LOGIN", "*", "DENIED")
            logger.warning("Authentication failed for user '%s'.", username)
            return None

        token = str(uuid.uuid4())
        self._sessions[token] = {
            "username": username,
            "created_at": datetime.utcnow(),
        }
        user.session_token = token
        user.last_active = datetime.utcnow().isoformat()
        self._write_audit(username, "LOGIN", "*", "GRANTED")
        logger.info("User '%s' authenticated.", username)
        return token

    def invalidate_session(self, token: str):
        """Log out a session."""
        session = self._sessions.pop(token, None)
        if session:
            self._write_audit(session["username"], "LOGOUT", "*", "GRANTED")

    def check_session(self, token: str) -> Optional[str]:
        """
        Return the username for a valid, non-expired session.
        Returns None if the token is invalid or expired.
        """
        session = self._sessions.get(token)
        if session is None:
            return None
        age = datetime.utcnow() - session["created_at"]
        if age > timedelta(minutes=SESSION_TIMEOUT_MINUTES):
            del self._sessions[token]
            logger.info("Session expired for token %s...", token[:8])
            return None
        return session["username"]

    # ── Roles ─────────────────────────────────────────────────────────────────

    def create_role(self, role_name: str, permissions: Dict[str, List[str]]) -> Role:
        """Create a custom role."""
        role = Role(
            role_id=str(uuid.uuid4()),
            name=role_name,
            permissions=permissions,
        )
        self._roles[role_name] = role
        logger.info("Role '%s' created.", role_name)
        return role

    def assign_role(self, username: str, role_name: str):
        """Assign a role to a user."""
        user = self._users.get(username)
        if user is None:
            raise ValueError(f"User '{username}' not found.")
        if role_name not in self._roles:
            raise ValueError(f"Role '{role_name}' not found.")
        if role_name not in user.roles:
            user.roles.append(role_name)
            self._save_users()
        logger.info("Role '%s' assigned to '%s'.", role_name, username)

    def revoke_role(self, username: str, role_name: str):
        """Remove a role from a user."""
        user = self._users.get(username)
        if user and role_name in user.roles:
            user.roles.remove(role_name)
            self._save_users()
        logger.info("Role '%s' revoked from '%s'.", role_name, username)

    # ── Authorization ─────────────────────────────────────────────────────────

    def authorize(self, token: str, action: str, resource: str = "*") -> bool:
        """
        Return True if the session has the required action on the resource.
        """
        username = self.check_session(token)
        if username is None:
            self._write_audit("unknown", action, resource, "DENIED (invalid session)")
            return False

        user = self._users.get(username)
        if user is None:
            return False

        for role_name in user.roles:
            role = self._roles.get(role_name)
            if role is None:
                continue
            # Check wildcard resource or specific resource
            for res, actions in role.permissions.items():
                if res in ("*", resource) and action.upper() in actions:
                    self._write_audit(username, action, resource, "GRANTED")
                    return True

        self._write_audit(username, action, resource, "DENIED")
        logger.warning("Authorization DENIED: user='%s' action='%s' resource='%s'",
                       username, action, resource)
        return False

    # ── Audit log ─────────────────────────────────────────────────────────────

    def _write_audit(self, username: str, action: str,
                     resource: str, decision: str):
        entry = (
            f"{datetime.utcnow().isoformat()} | {username} | "
            f"{action} | {resource} | {decision}\n"
        )
        try:
            with open(self.audit_log, "a") as fh:
                fh.write(entry)
        except Exception as exc:
            logger.error("Audit log write failed: %s", exc)

    def log_audit(self, user: str, action: str, resource: str, decision: str):
        """Public wrapper for writing audit entries."""
        self._write_audit(user, action, resource, decision)

    # ── Introspection ─────────────────────────────────────────────────────────

    def list_users(self) -> List[dict]:
        return [
            {"username": u.username, "roles": u.roles, "last_active": u.last_active}
            for u in self._users.values()
        ]

    def list_roles(self) -> List[dict]:
        return [
            {"name": r.name, "permissions": r.permissions}
            for r in self._roles.values()
        ]
