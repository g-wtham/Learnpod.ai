from pydantic import BaseModel
from typing import List, Optional

# --- User Schemas ---
class UserBase(BaseModel):
    username: str

class UserCreate(UserBase):
    password: str

class User(UserBase):
    id: int
    class Config:
        orm_mode = True

# --- Token Schemas ---
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: Optional[str] = None

# --- Roadmap/Checklist Schemas ---
class TodoUpdate(BaseModel):
    roadmap_id: int
    subtopic_name: str
    task_index: int
    is_completed: bool

class ChecklistGenerate(BaseModel):
    video_url: str
    subtopic_name: str
    roadmap_id: int