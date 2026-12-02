from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip():
    hashed = hash_password("s3cret-password")
    assert hashed != "s3cret-password"
    assert verify_password("s3cret-password", hashed)
    assert not verify_password("wrong", hashed)


def test_jwt_roundtrip():
    token = create_access_token("user-123", extra={"role": "admin"})
    payload = decode_access_token(token)
    assert payload["sub"] == "user-123"
    assert payload["role"] == "admin"


def test_existing_passlib_hashes_still_verify():
    # passlib's bcrypt scheme stored plain $2b$ hashes, which zollo_platform reads as is.
    hashed = "$2b$12$W4oNzbLn9nmjWtHx7ZyoqO8snlRkQPO9dle3xjOHFhsLFeaUF.hnu"
    assert verify_password("legacy-password", hashed)
    assert not verify_password("wrong", hashed)


def test_long_passwords_hash():
    # bcrypt >= 5 raises past 72 bytes; zollo_platform truncates.
    assert verify_password("x" * 100, hash_password("x" * 100))
