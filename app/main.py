import json
from datetime import timedelta
from typing import Optional
from PIL import Image

from fastapi import (FastAPI, Request, Depends, Form, HTTPException, UploadFile, File, status)
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from . import crud, models, schemas, services, auth
from .database import engine, get_db

# Create all database tables
models.Base.metadata.create_all(bind=engine)

app = FastAPI()

# Add session middleware for flash messages
app.add_middleware(SessionMiddleware, secret_key=auth.SECRET_KEY)

# Mount static files
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# Setup templates
templates = Jinja2Templates(directory="app/templates")

# Helper for flash messages
def flash(request: Request, message: str, category: str = "info"):
    if "_messages" not in request.session:
        request.session["_messages"] = []
    request.session["_messages"].append({"message": message, "category": category})

def get_flashed_messages(request: Request):
    return request.session.pop("_messages", [])

templates.env.globals["get_flashed_messages"] = get_flashed_messages

# --- HTML Page Routes ---

@app.get("/", response_class=HTMLResponse)
async def index(request: Request, current_user: Optional[models.User] = Depends(auth.get_current_user_optional)):
    return templates.TemplateResponse("index.html", {"request": request, "current_user": current_user})

@app.get("/my_roadmaps", response_class=HTMLResponse)
async def my_roadmaps(request: Request, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    user_roadmaps = crud.get_user_roadmaps(db, user_id=current_user.id)
    return templates.TemplateResponse("my_roadmaps.html", {"request": request, "roadmaps": user_roadmaps, "current_user": current_user})

@app.get("/roadmap/{roadmap_id}", response_class=HTMLResponse)
async def roadmap_view(request: Request, roadmap_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    roadmap = crud.get_roadmap_by_id(db, roadmap_id=roadmap_id)
    if not roadmap:
        raise HTTPException(status_code=404, detail="Roadmap not found")
    if roadmap.user_id != current_user.id:
        flash(request, "You do not have permission to view this roadmap.", "danger")
        return RedirectResponse(url="/my_roadmaps", status_code=status.HTTP_302_FOUND)
    
    return templates.TemplateResponse("roadmap_view.html", {"request": request, "roadmap": roadmap, "current_user": current_user})

@app.get("/signup", response_class=HTMLResponse)
async def signup_page(request: Request):
    return templates.TemplateResponse("signup.html", {"request": request})

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

# --- Authentication Form Endpoints ---

@app.post("/signup", response_class=RedirectResponse)
async def signup_form(request: Request, db: Session = Depends(get_db), username: str = Form(...), password: str = Form(...)):
    user = crud.get_user_by_username(db, username=username)
    if user:
        flash(request, "Username already exists.", "warning")
        return RedirectResponse(url="/signup", status_code=status.HTTP_302_FOUND)
    
    crud.create_user(db, username=username, password=password)
    flash(request, "Account created successfully! Please log in.", "success")
    return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

@app.post("/login", response_class=RedirectResponse)
async def login_form(request: Request, db: Session = Depends(get_db), username: str = Form(...), password: str = Form(...)):
    user = crud.get_user_by_username(db, username)
    if not user or not auth.verify_password(password, user.hashed_password):
        flash(request, "Please check your login details and try again.", "danger")
        return RedirectResponse(request.url_for("login_page"), status_code=status.HTTP_302_FOUND)
    
    access_token_expires = timedelta(minutes=auth.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = auth.create_access_token(data={"sub": user.username}, expires_delta=access_token_expires)
    
    response = RedirectResponse(url="/my_roadmaps", status_code=status.HTTP_302_FOUND)
    response.set_cookie(key="access_token", value=access_token, httponly=True, max_age=access_token_expires.total_seconds())
    return response

@app.get("/logout", response_class=RedirectResponse)
async def logout(request: Request):
    response = RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)
    response.delete_cookie("access_token")
    return response

# --- Core Feature Endpoints ---

@app.post("/generate_roadmap", response_class=RedirectResponse)
async def generate_roadmap(
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
    generation_type: str = Form(...),
    syllabus_image: Optional[UploadFile] = File(None),
    topic_name: Optional[str] = Form(None)
):
    roadmap_data = None
    title = "Generated Roadmap"

    try:
        if generation_type == "image":
            if not syllabus_image or not syllabus_image.filename:
                flash(request, "No image file selected for upload.", "danger")
                return RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)
            
            img = Image.open(syllabus_image.file)
            roadmap_data = services.get_roadmap_from_image(img)
        
        elif generation_type == "topic":
            if not topic_name:
                flash(request, "Please enter a topic name.", "danger")
                return RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)
            
            roadmap_data = services.get_roadmap_from_topic(topic_name)
        
        else:
            flash(request, "Invalid generation type specified.", "danger")
            return RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)

        if not roadmap_data or "error" in roadmap_data:
            flash(request, roadmap_data.get("error", "Failed to generate roadmap."), "danger")
            return RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)
        
        title = roadmap_data.get("title", "Generated Roadmap")
        new_roadmap = crud.create_roadmap(db, title=title, content=json.dumps(roadmap_data), user_id=current_user.id)
        
        flash(request, "Roadmap generated successfully!", "success")
        return RedirectResponse(url=f"/roadmap/{new_roadmap.id}", status_code=status.HTTP_302_FOUND)

    except Exception as e:
        print(f"Unexpected error in generate_roadmap: {e}")
        flash(request, "An internal server error occurred.", "danger")
        return RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)


# --- API Routes for AJAX calls ---

@app.get("/api/roadmap/{roadmap_id}/checklists")
async def get_saved_checklists(roadmap_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    roadmap = crud.get_roadmap_by_id(db, roadmap_id)
    if not roadmap or roadmap.user_id != current_user.id:
        return JSONResponse(content={"error": "Unauthorized"}, status_code=403)
    
    checklists = {}
    for cl in roadmap.checklists:
        todos = db.query(models.Todo).filter_by(roadmap_id=roadmap_id, subtopic_name=cl.subtopic_name).all()
        todo_status = {f"{todo.subtopic_name}-{todo.task_index}": todo.is_completed for todo in todos}
        checklists[cl.subtopic_name] = {
            "items": cl.items_as_json,
            "todo_status": todo_status
        }
    return JSONResponse(content=checklists)

@app.post("/api/generate_checklist")
async def api_generate_checklist(
    payload: schemas.ChecklistGenerate, 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    roadmap = crud.get_roadmap_by_id(db, payload.roadmap_id)
    if not roadmap or roadmap.user_id != current_user.id:
        return JSONResponse(content={"error": "Unauthorized"}, status_code=403)
        
    existing_checklist = db.query(models.Checklist).filter_by(
        subtopic_name=payload.subtopic_name, roadmap_id=payload.roadmap_id
    ).first()
    
    if existing_checklist:
        return JSONResponse(content={"checklist": existing_checklist.items_as_json, "from_cache": True})

    checklist_items = services.generate_checklist_from_video(payload.video_url)
    if not checklist_items:
        return JSONResponse(content={"error": "Failed to generate checklist from video."}, status_code=500)

    new_checklist = models.Checklist(
        subtopic_name=payload.subtopic_name,
        video_url=payload.video_url,
        checklist_items=json.dumps(checklist_items),
        roadmap_id=payload.roadmap_id
    )
    db.add(new_checklist)
    db.commit()
    
    return JSONResponse(content={"checklist": checklist_items, "from_cache": False})

@app.post("/api/update_todo")
async def api_update_todo(
    payload: schemas.TodoUpdate, 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    roadmap = crud.get_roadmap_by_id(db, payload.roadmap_id)
    if not roadmap or roadmap.user_id != current_user.id:
        return JSONResponse(content={"error": "Unauthorized"}, status_code=403)

    todo = db.query(models.Todo).filter_by(
        roadmap_id=payload.roadmap_id,
        subtopic_name=payload.subtopic_name,
        task_index=payload.task_index
    ).first()
    
    if todo:
        todo.is_completed = payload.is_completed
    else:
        todo = models.Todo(
            roadmap_id=payload.roadmap_id,
            subtopic_name=payload.subtopic_name,
            task_index=payload.task_index,
            is_completed=payload.is_completed
        )
        db.add(todo)
    
    db.commit()
    return JSONResponse(content={"success": True, "message": "Status updated"})