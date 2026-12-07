"""
seed.py — Seed initial reference data for SkillTwin-IR.

Idempotent: safe to run multiple times. Skips roles that already exist.

Usage:
    cd backend
    .\.venv\Scripts\Activate.ps1
    python -m app.seed
"""

from app.database import SessionLocal
from app.models.role import Role


SEED_ROLES = [
    {
        "name": "Software Engineer",
        "description": "Prepare for SWE technical interviews covering algorithms, data structures, and system design.",
    },
    {
        "name": "Data Analyst",
        "description": "Prepare for DA interviews covering SQL, data wrangling, statistics, and visualisation.",
    },
    {
        "name": "ML Engineer",
        "description": "Prepare for MLE interviews covering machine learning, deep learning, and MLOps.",
    },
]


def seed_roles(db):
    created = 0
    for role_data in SEED_ROLES:
        existing = db.query(Role).filter(Role.name == role_data["name"]).first()
        if not existing:
            role = Role(**role_data)
            db.add(role)
            created += 1
            print(f"  [+] Created role: {role_data['name']}")
        else:
            print(f"  [=] Role already exists: {role_data['name']}")
    db.commit()
    return created

SEED_SKILLS = [
    # Programming
    {"name": "Python", "category": "Programming"},
    {"name": "C", "category": "Programming"},
    {"name": "C++", "category": "Programming"},
    {"name": "Java", "category": "Programming"},
    {"name": "JavaScript", "category": "Programming"},
    {"name": "TypeScript", "category": "Programming"},
    {"name": "SQL", "category": "Programming"},
    # DSA
    {"name": "Arrays", "category": "DSA"},
    {"name": "Hashing", "category": "DSA"},
    {"name": "Linked Lists", "category": "DSA"},
    {"name": "Stacks", "category": "DSA"},
    {"name": "Queues", "category": "DSA"},
    {"name": "Trees", "category": "DSA"},
    {"name": "Graphs", "category": "DSA"},
    {"name": "Dynamic Programming", "category": "DSA"},
    # OOP
    {"name": "Object Oriented Programming", "category": "OOP"},
    # Databases
    {"name": "DBMS", "category": "Databases"},
    {"name": "PostgreSQL", "category": "Databases"},
    {"name": "MySQL", "category": "Databases"},
    {"name": "MongoDB", "category": "Databases"},
    # Web Development
    {"name": "HTML", "category": "Web Development"},
    {"name": "CSS", "category": "Web Development"},
    {"name": "React", "category": "Web Development"},
    {"name": "Next.js", "category": "Web Development"},
    {"name": "Node.js", "category": "Web Development"},
    {"name": "FastAPI", "category": "Web Development"},
    {"name": "Django", "category": "Web Development"},
    # Operating Systems
    {"name": "Operating Systems", "category": "Operating Systems"},
    {"name": "Linux", "category": "Operating Systems"},
    # Computer Networks
    {"name": "Computer Networks", "category": "Computer Networks"},
    {"name": "TCP/IP", "category": "Computer Networks"},
    {"name": "HTTP", "category": "Computer Networks"},
    # AI/ML
    {"name": "Machine Learning", "category": "AI/ML"},
    {"name": "Deep Learning", "category": "AI/ML"},
    {"name": "Data Preprocessing", "category": "AI/ML", "description": "Feature engineering, missing value imputation, scaling, encoding, and data cleaning for ML pipelines."},
    {"name": "Model Evaluation", "category": "AI/ML", "description": "Cross-validation, precision/recall, ROC-AUC, regression metrics, and bias-variance diagnostics."},
    {"name": "Natural Language Processing", "category": "AI/ML"},
    {"name": "Computer Vision", "category": "AI/ML"},
    {"name": "PyTorch", "category": "AI/ML"},
    {"name": "TensorFlow", "category": "AI/ML"},
    {"name": "Scikit-learn", "category": "AI/ML"},
    # Data & Analytics
    {"name": "Statistics and Probability", "category": "Data & Analytics", "description": "Descriptive statistics, probability distributions, hypothesis testing, and inferential reasoning."},
    {"name": "Data Analysis", "category": "Data & Analytics", "description": "Exploratory data analysis, aggregation, trend identification, and quantitative reporting."},
    # Cloud
    {"name": "Docker", "category": "Cloud"},
    {"name": "Azure", "category": "Cloud"},
    {"name": "AWS", "category": "Cloud"},
    {"name": "GCP", "category": "Cloud"},
    # Version Control
    {"name": "Git", "category": "Version Control"},
    {"name": "GitHub", "category": "Version Control"},
]

from app.models.skill import Skill

def seed_skills(db):
    created = 0
    for skill_data in SEED_SKILLS:
        existing = db.query(Skill).filter(Skill.name == skill_data["name"]).first()
        if not existing:
            skill = Skill(**skill_data)
            db.add(skill)
            created += 1
            print(f"  [+] Created skill: {skill_data['name']}")
        else:
            print(f"  [=] Skill already exists: {skill_data['name']}")
    db.commit()
    return created

def run():
    db = SessionLocal()
    try:
        print("Seeding SkillTwin-IR reference data...")
        count_roles = seed_roles(db)
        print(f"Done. {count_roles} new role(s) created.")
        
        count_skills = seed_skills(db)
        print(f"Done. {count_skills} new skill(s) created.")

        # Phase 8: seed skill dependency graph
        from app.seed_dependencies import seed_skill_dependencies
        print("\nSeeding skill dependency graph...")
        dep_stats = seed_skill_dependencies(db)
        print(f"  Dependencies created: {dep_stats['inserted']}")
        print(f"  Dependencies skipped: {dep_stats['skipped']} (already existed)")
        print(f"  Total edges:          {dep_stats['total_edges']}")
        print(f"  Valid DAG:            {dep_stats['is_valid_dag']}")
        print("Done.")
    finally:
        db.close()


if __name__ == "__main__":
    run()
