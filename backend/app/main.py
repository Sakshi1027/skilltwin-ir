from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .database import engine
from .models import base
from .routers import users, profiles, roles, skills, questions, assessments, resumes, auth, skill_twin, skill_dependencies, root_cause, remediation, reassessment, timed_practice, coding, mock_interview, readiness, question_generation

# We won't use create_all as we are using alembic, but leaving base imported
# base.Base.metadata.create_all(bind=engine)

app = FastAPI(title="SkillTwin-IR API")

_cors_origins = [settings.FRONTEND_URL]
if settings.ALLOWED_ORIGINS:
    _cors_origins.extend(
        origin.strip() for origin in settings.ALLOWED_ORIGINS.split(",") if origin.strip()
    )
if settings.ENVIRONMENT != "production":
    _cors_origins.extend([
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ])
_cors_origins = list(dict.fromkeys(_cors_origins))

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(users.router, tags=["users"])
app.include_router(profiles.router, tags=["profiles"])
app.include_router(roles.router, tags=["roles"])
app.include_router(skills.router, tags=["skills"])
app.include_router(questions.router, tags=["questions"])
app.include_router(assessments.router, tags=["assessments"])
app.include_router(resumes.router, tags=["resumes"])
app.include_router(auth.router)
app.include_router(skill_twin.router)
app.include_router(skill_dependencies.router)
app.include_router(root_cause.router)
app.include_router(remediation.router)
app.include_router(reassessment.router)
app.include_router(timed_practice.router)
app.include_router(coding.router)
app.include_router(mock_interview.router)
app.include_router(readiness.router)
app.include_router(question_generation.router)

@app.get("/")
def read_root():
    return {"message": "SkillTwin-IR API"}

@app.get("/health")
def health_check():
    return {"status": "healthy"}
