"""
app/seed_role_skills.py  —  Phase 15 (Audited)

Idempotently ensures required domain skills exist (without duplicating existing skills),
seeds RoleSkill requirements for Software Engineer, Data Analyst, and ML Engineer,
and adds pedagogically justified STRICT_PREREQUISITE edges.
Does NOT create artificial SkillState evidence.
"""

from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.role import Role
from app.models.skill import Skill
from app.models.role_skill import RoleSkill
from app.models.skill_dependency import SkillDependency


ADDITIONAL_SKILLS = [
    {
        "name": "Statistics and Probability",
        "category": "Data & Analytics",
        "description": "Descriptive statistics, probability distributions, hypothesis testing, and inferential reasoning.",
    },
    {
        "name": "Data Analysis",
        "category": "Data & Analytics",
        "description": "Exploratory data analysis, aggregation, trend identification, and quantitative reporting.",
    },
    {
        "name": "Data Preprocessing",
        "category": "AI/ML",
        "description": "Feature engineering, missing value imputation, scaling, encoding, and data cleaning for ML pipelines.",
    },
    {
        "name": "Model Evaluation",
        "category": "AI/ML",
        "description": "Cross-validation, precision/recall, ROC-AUC, regression metrics, and bias-variance diagnostics.",
    },
]


ROLE_SKILL_SPECS = {
    "Software Engineer": [
        ("Python", 0.90, 0.65),
        ("Arrays", 0.90, 0.65),
        ("Hashing", 0.85, 0.65),
        ("Trees", 0.80, 0.60),
        ("Graphs", 0.75, 0.60),
        ("Object Oriented Programming", 0.85, 0.65),
        ("DBMS", 0.75, 0.60),
        ("Operating Systems", 0.70, 0.60),
        ("Computer Networks", 0.70, 0.60),
    ],
    "Data Analyst": [
        ("SQL", 0.95, 0.70),
        ("Python", 0.85, 0.65),
        ("Statistics and Probability", 0.90, 0.65),
        ("Data Analysis", 0.85, 0.65),
        ("DBMS", 0.80, 0.60),
        ("PostgreSQL", 0.75, 0.60),
    ],
    "ML Engineer": [
        ("Python", 0.95, 0.70),
        ("Machine Learning", 0.95, 0.70),
        ("Statistics and Probability", 0.90, 0.65),
        ("Deep Learning", 0.85, 0.65),
        ("Data Preprocessing", 0.80, 0.65),
        ("Model Evaluation", 0.85, 0.65),
        ("Arrays", 0.75, 0.60),
        ("Dynamic Programming", 0.70, 0.60),
        ("SQL", 0.75, 0.60),
    ],
}


JUSTIFIED_PREREQUISITES = [
    ("Python", "Data Preprocessing"),
    ("Statistics and Probability", "Machine Learning"),
    ("Machine Learning", "Deep Learning"),
    ("Machine Learning", "Model Evaluation"),
]


def seed_role_skills(db: Session) -> int:
    # 1. Idempotently ensure missing domain skills exist
    for sdata in ADDITIONAL_SKILLS:
        existing_skill = db.query(Skill).filter(Skill.name == sdata["name"]).first()
        if not existing_skill:
            db.add(Skill(**sdata))
    db.flush()

    roles_by_name = {r.name: r for r in db.query(Role).all()}
    skills_by_name = {s.name: s for s in db.query(Skill).all()}
    inserted = 0

    # 2. Idempotently add RoleSkill mappings (without deleting existing valid ones)
    for role_name, specs in ROLE_SKILL_SPECS.items():
        role = roles_by_name.get(role_name)
        if not role:
            continue
        for skill_name, importance, req_level in specs:
            skill = skills_by_name.get(skill_name)
            if not skill:
                continue
            existing = (
                db.query(RoleSkill)
                .filter(RoleSkill.role_id == role.id, RoleSkill.skill_id == skill.id)
                .first()
            )
            if not existing:
                db.add(
                    RoleSkill(
                        role_id=role.id,
                        skill_id=skill.id,
                        importance=importance,
                        required_level=req_level,
                    )
                )
                inserted += 1

    # 3. Idempotently add justified STRICT_PREREQUISITE edges
    for prereq_name, dep_name in JUSTIFIED_PREREQUISITES:
        p_skill = skills_by_name.get(prereq_name)
        d_skill = skills_by_name.get(dep_name)
        if p_skill and d_skill:
            existing_edge = (
                db.query(SkillDependency)
                .filter(
                    SkillDependency.prerequisite_skill_id == p_skill.id,
                    SkillDependency.dependent_skill_id == d_skill.id,
                )
                .first()
            )
            if not existing_edge:
                db.add(
                    SkillDependency(
                        prerequisite_skill_id=p_skill.id,
                        dependent_skill_id=d_skill.id,
                        relationship_type="STRICT_PREREQUISITE",
                    )
                )

    db.commit()
    return inserted


if __name__ == "__main__":
    db = SessionLocal()
    try:
        cnt = seed_role_skills(db)
        print(f"Seeded {cnt} role_skills mappings.")
    finally:
        db.close()
