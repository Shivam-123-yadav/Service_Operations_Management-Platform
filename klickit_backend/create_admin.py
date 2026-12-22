from getpass import getpass

from sqlalchemy import select

from database import Base, SessionLocal, engine
from models import User
from security import hash_password


def main():
    Base.metadata.create_all(bind=engine)
    username = input("Admin username: ").strip()
    email = input("Admin email: ").strip()
    password = getpass("Password (minimum 8 characters): ")
    confirmation = getpass("Confirm password: ")

    if not username or not email:
        raise SystemExit("Username and email are required.")
    if len(password) < 8:
        raise SystemExit("Password must be at least 8 characters.")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.username == username)):
            raise SystemExit(f"Username {username!r} already exists.")
        admin = User(
            username=username,
            email=email,
            role="admin",
            is_staff=True,
            is_superuser=True,
            password=hash_password(password),
        )
        db.add(admin)
        db.commit()
    print(f"Admin user {username!r} created.")


if __name__ == "__main__":
    main()
