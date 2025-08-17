import json
from datetime import datetime
from sqlalchemy import (Boolean, Column, ForeignKey, Integer, String, Text,
                        DateTime, UniqueConstraint)
from sqlalchemy.orm import relationship
from .database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    roadmaps = relationship("Roadmap", back_populates="author", cascade="all, delete-orphan")

class Roadmap(Base):
    __tablename__ = "roadmaps"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    author = relationship("User", back_populates="roadmaps")
    todos = relationship("Todo", back_populates="roadmap", cascade="all, delete-orphan")
    checklists = relationship("Checklist", back_populates="roadmap", cascade="all, delete-orphan")

    @property
    def content_as_json(self):
        return json.loads(self.content)

class Todo(Base):
    __tablename__ = "todos"
    id = Column(Integer, primary_key=True, index=True)
    roadmap_id = Column(Integer, ForeignKey("roadmaps.id"), nullable=False)
    subtopic_name = Column(String, nullable=False)
    task_index = Column(Integer, nullable=False)
    is_completed = Column(Boolean, default=False, nullable=False)
    roadmap = relationship("Roadmap", back_populates="todos")
    __table_args__ = (UniqueConstraint('roadmap_id', 'subtopic_name', 'task_index', name='_roadmap_subtopic_task_uc'),)

class Checklist(Base):
    __tablename__ = "checklists"
    id = Column(Integer, primary_key=True, index=True)
    subtopic_name = Column(String, nullable=False)
    video_url = Column(String, nullable=False)
    checklist_items = Column(Text, nullable=False)
    roadmap_id = Column(Integer, ForeignKey("roadmaps.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    roadmap = relationship("Roadmap", back_populates="checklists")

    @property
    def items_as_json(self):
        return json.loads(self.checklist_items)