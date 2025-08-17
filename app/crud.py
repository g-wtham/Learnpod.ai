from sqlalchemy.orm import Session
from . import models, auth

def get_user(db: Session, user_id: int):
    return db.query(models.User).filter(models.User.id == user_id).first()

def get_user_by_username(db: Session, username: str):
    return db.query(models.User).filter(models.User.username == username).first()

def create_user(db: Session, username: str, password: str):
    hashed_password = auth.get_password_hash(password)
    db_user = models.User(username=username, hashed_password=hashed_password)
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user

def create_roadmap(db: Session, title: str, content: str, user_id: int):
    db_roadmap = models.Roadmap(title=title, content=content, user_id=user_id)
    db.add(db_roadmap)
    db.commit()
    db.refresh(db_roadmap)
    return db_roadmap

def get_user_roadmaps(db: Session, user_id: int):
    return db.query(models.Roadmap).filter(models.Roadmap.user_id == user_id).order_by(models.Roadmap.id.desc()).all()

def get_roadmap_by_id(db: Session, roadmap_id: int):
    return db.query(models.Roadmap).filter(models.Roadmap.id == roadmap_id).first()