from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings


db_url = settings.resolved_database_url
connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}

engine = create_engine(db_url, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    settings.data_path.mkdir(parents=True, exist_ok=True)
    from app.db import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _seed_default_users()


def _seed_default_users():
    from app.core.security import hash_password
    from app.db.models import User

    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            db.add_all([
                User(
                    email="admin@snusha.local",
                    name="SNUSHA Admin",
                    role="admin",
                    password_hash=hash_password("admin123"),
                ),
                User(
                    email="manager@snusha.local",
                    name="Store Manager",
                    role="manager",
                    password_hash=hash_password("manager123"),
                ),
                User(
                    email="shopper@snusha.local",
                    name="Shopper Guest",
                    role="shopper",
                    password_hash=hash_password("shopper123"),
                ),
            ])
            db.commit()
    finally:
        db.close()
