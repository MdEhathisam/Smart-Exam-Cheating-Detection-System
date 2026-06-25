import hashlib
import random
import secrets
from datetime import datetime, timezone

from flask import current_app
from werkzeug.security import generate_password_hash

from database_improved import DatabaseConnection


DEFAULT_ADMINS = [
    {
        "name": "Chief Admin",
        "email": "admin@secd.com",
        "password": "admin123",
        "role": "admin",
    },
    {
        "name": "Admin",
        "email": "admin@test.com",
        "password": "admin123",
        "role": "admin",
    },
    {
        "name": "Compliance Auditor",
        "email": "auditor@secd.com",
        "password": "audit123",
        "role": "auditor",
    },
]


def ensure_admin_setup():
    for admin in DEFAULT_ADMINS:
        existing = DatabaseConnection.execute_query(
            """
            SELECT u.id
            FROM users u
            INNER JOIN admin_users a ON a.user_id = u.id
            WHERE u.email=%s
            """,
            (admin["email"],),
            fetch_one=True,
        )
        if existing:
            continue

        user_id = DatabaseConnection.execute_insert(
            "INSERT INTO users(name, email, password_hash, status) VALUES(%s, %s, %s, %s)",
            (admin["name"], admin["email"], generate_password_hash(admin["password"]), "active"),
        )
        DatabaseConnection.execute_insert(
            "INSERT INTO admin_users(user_id, role, permissions, is_active) VALUES(%s, %s, %s, %s)",
            (user_id, admin["role"], '{"all": true}', True),
        )


def get_admin_by_email(email):
    return DatabaseConnection.execute_query(
        """
        SELECT
            a.id AS admin_id,
            a.role,
            a.permissions,
            a.is_active,
            u.id AS user_id,
            u.name,
            u.email,
            u.password_hash,
            u.status
        FROM users u
        INNER JOIN admin_users a ON a.user_id = u.id
        WHERE u.email=%s
        """,
        (email,),
        fetch_one=True,
    )


def get_admin_by_id(admin_id):
    return DatabaseConnection.execute_query(
        """
        SELECT
            a.id AS admin_id,
            a.role,
            a.permissions,
            a.is_active,
            u.id AS user_id,
            u.name,
            u.email,
            u.password_hash,
            u.status
        FROM admin_users a
        INNER JOIN users u ON u.id = a.user_id
        WHERE a.id=%s
        """,
        (admin_id,),
        fetch_one=True,
    )


def create_admin_mfa_challenge(admin_id):
    otp = f"{random.randint(100000, 999999):06d}"
    challenge_token = secrets.token_urlsafe(24)
    otp_hash = hashlib.sha256(otp.encode("utf-8")).hexdigest()
    expires_in_seconds = int(current_app.config.get("ADMIN_MFA_EXPIRATION_SECONDS", 300))

    DatabaseConnection.execute_update(
        "DELETE FROM admin_mfa_challenges WHERE admin_id=%s OR expires_at < UTC_TIMESTAMP()",
        (admin_id,),
    )
    DatabaseConnection.execute_insert(
        """
        INSERT INTO admin_mfa_challenges(admin_id, challenge_token, otp_hash, expires_at, attempts, verified_at)
        VALUES(%s, %s, %s, DATE_ADD(UTC_TIMESTAMP(), INTERVAL %s SECOND), %s, %s)
        """,
        (admin_id, challenge_token, otp_hash, expires_in_seconds, 0, None),
    )

    return {
        "challenge_token": challenge_token,
        "otp": otp,
        "expires_in_seconds": expires_in_seconds,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def verify_admin_mfa_challenge(challenge_token, otp):
    challenge = DatabaseConnection.execute_query(
        """
        SELECT id, admin_id, otp_hash, attempts, expires_at, verified_at
        FROM admin_mfa_challenges
        WHERE challenge_token=%s
        """,
        (challenge_token,),
        fetch_one=True,
    )
    if not challenge:
        raise ValueError("MFA challenge not found")
    if challenge.get("verified_at"):
        raise ValueError("MFA challenge already used")
    if challenge["expires_at"] and datetime.now(timezone.utc) > challenge["expires_at"].replace(tzinfo=timezone.utc):
        raise ValueError("MFA challenge expired")

    max_attempts = int(current_app.config.get("ADMIN_MFA_MAX_ATTEMPTS", 5))
    if int(challenge.get("attempts") or 0) >= max_attempts:
        raise ValueError("MFA challenge locked after too many attempts")

    incoming_hash = hashlib.sha256(str(otp or "").encode("utf-8")).hexdigest()
    if incoming_hash != challenge["otp_hash"]:
        DatabaseConnection.execute_update(
            "UPDATE admin_mfa_challenges SET attempts = attempts + 1 WHERE id=%s",
            (challenge["id"],),
        )
        raise ValueError("Invalid MFA code")

    DatabaseConnection.execute_update(
        "UPDATE admin_mfa_challenges SET verified_at=UTC_TIMESTAMP() WHERE id=%s",
        (challenge["id"],),
    )
    return challenge["admin_id"]