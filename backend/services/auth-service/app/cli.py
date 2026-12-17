"""Admin commands, run inside the container:
   docker compose exec auth-service python -m app.cli create-admin <email>
The password is read from ADMIN_PASSWORD if set, otherwise prompted for. It is never a command-line argument."""

import getpass
import os
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from app.main import create_app
from app.models import User
from app.security import hash_password

MIN_PASSWORD = 12


def create_admin(email: str, password: str, session_factory) -> str:
    with session_factory() as session:
        if session.scalar(select(User.id).where(User.email == email)):
            return "exists"
        session.add(User(email=email, password_hash=hash_password(password), role="admin"))
        session.commit()
    return "created"


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] != "create-admin":
        print("usage: python -m app.cli create-admin <email>", file=sys.stderr)
        return 2
    try:
        email = TypeAdapter(EmailStr).validate_python(argv[1])
    except ValidationError:
        print("not a valid email address", file=sys.stderr)
        return 2
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
    if len(password) < MIN_PASSWORD:
        print(f"password must be at least {MIN_PASSWORD} characters", file=sys.stderr)
        return 2
    app = create_app()
    result = create_admin(email, password, app.state.session_factory)
    if result == "exists":
        print("an account with that email already exists", file=sys.stderr)
        return 1
    print(f"admin {email} created")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
