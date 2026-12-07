"""
app/seed_dependencies.py

Phase 8 — Deterministic Seeding for Directed Skill Dependency Graph.

Relationship Types:
  - STRICT_PREREQUISITE: Knowledge genuinely required before learning or effectively applying the dependent skill.
  - RECOMMENDED_FOUNDATION: Helpful prior pedagogical or conceptual foundation, but not strictly mandatory.
  - RELATED_SKILL: Conceptually related or complementary technical skill without a strict prerequisite dependency.

Requirements:
  - Resolves canonical skill names to existing database IDs (never assumes IDs).
  - Idempotent: safe to run multiple times without duplicating edges; updates existing records safely.
  - Validates DAG integrity (no cycles, no self-loops) before finalizing.
  - Safe skipping if a referenced skill does not exist.
  - Detailed logging of created, updated, skipped, and missing relationships.
"""

from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.skill import Skill
from app.models.skill_dependency import SkillDependency
from app.services.skill_dependency_service import (
    validate_dependency_graph,
    RELATIONSHIP_STRICT_PREREQUISITE,
    RELATIONSHIP_RECOMMENDED_FOUNDATION,
    RELATIONSHIP_RELATED_SKILL,
)


CURATED_DEPENDENCIES = [
    # --- Version Control ---
    {
        "prerequisite": "Git",
        "dependent": "GitHub",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "Git local version control primitives (commits, branches, remotes) are strictly required before pushing, collaborating, or creating pull requests on GitHub."
    },

    # --- Web Development: Core & UI ---
    {
        "prerequisite": "HTML",
        "dependent": "CSS",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "CSS selectors, box models, and layout rules operate strictly on structural HTML DOM elements and document hierarchies."
    },
    {
        "prerequisite": "HTML",
        "dependent": "React",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "React JSX templates compile to virtual DOM elements resembling HTML markup; HTML provides helpful structural context, but React is fundamentally a JavaScript component library."
    },
    {
        "prerequisite": "JavaScript",
        "dependent": "TypeScript",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "TypeScript is a statically typed superset of JavaScript; mastering JavaScript runtime semantics, prototypes, closures, and syntax is strictly mandatory."
    },
    {
        "prerequisite": "JavaScript",
        "dependent": "React",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "React functional components, hooks, lifecycle, state immutability, and event handling rely strictly on modern JavaScript (ES6+) closures and function mechanics."
    },
    {
        "prerequisite": "JavaScript",
        "dependent": "Node.js",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "Node.js is an asynchronous event-driven JavaScript server runtime; writing backend services strictly requires JavaScript core language mastery."
    },
    {
        "prerequisite": "React",
        "dependent": "Next.js",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "Next.js is a production React framework; building Next.js pages and layouts strictly requires deep React component and hook foundations."
    },

    # --- Backend & Python Web ---
    {
        "prerequisite": "Python",
        "dependent": "FastAPI",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "FastAPI routes, dependency injection, and Pydantic schemas are written directly in Python, requiring Python 3.10+ type hints and async/await syntax."
    },
    {
        "prerequisite": "Python",
        "dependent": "Django",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "Django models, views, templates, and management commands are authored in idiomatic object-oriented Python."
    },

    # --- Systems Programming & OOP ---
    {
        "prerequisite": "C",
        "dependent": "C++",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.7,
        "description": "C++ evolved from C and shares procedural pointer and memory syntax; however, modern C++ is taught with RAII and STL abstractions, making C a helpful foundation rather than a strict prerequisite."
    },

    # --- Data Structures & Algorithms ---
    {
        "prerequisite": "Arrays",
        "dependent": "Stacks",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "Stack is an abstract data type (ADT). Contiguous array buffers provide a primary concrete implementation, but stacks can be fully realized via linked nodes."
    },
    {
        "prerequisite": "Arrays",
        "dependent": "Queues",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "Queue is an abstract data type (ADT). Array-backed circular buffers are one implementation pattern, though queues can be implemented independently via linked lists."
    },
    {
        "prerequisite": "Arrays",
        "dependent": "Hashing",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "Hash tables use an underlying bucket array for constant-time index resolution; while indexing is foundational, the mathematical concepts of hashing and collision resolution can be understood conceptually."
    },
    {
        "prerequisite": "Arrays",
        "dependent": "Dynamic Programming",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.9,
        "description": "Dynamic programming optimal substructure and state recurrences frequently memoize into 1D/2D array tables; arrays are a strongly recommended vehicle for state storage."
    },
    {
        "prerequisite": "Linked Lists",
        "dependent": "Stacks",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.7,
        "description": "Singly linked lists provide an alternative node-based implementation for LIFO stack operations with O(1) push/pop, serving as a recommended implementation foundation."
    },
    {
        "prerequisite": "Linked Lists",
        "dependent": "Queues",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.7,
        "description": "Linked lists with head and tail pointers enable O(1) enqueue and dequeue operations, serving as a recommended implementation option for FIFO queues."
    },
    {
        "prerequisite": "Linked Lists",
        "dependent": "Trees",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "Tree nodes use pointer links similar to linked list node structures; linear pointer manipulation is an intuitive stepping stone to branching tree pointers."
    },
    {
        "prerequisite": "Trees",
        "dependent": "Graphs",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "Trees are a minimally connected, acyclic subclass of graphs. Learning tree traversals offers helpful intuitive preparation for general graph search algorithms (BFS/DFS)."
    },

    # --- Databases ---
    {
        "prerequisite": "DBMS",
        "dependent": "SQL",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "Database management concepts (tables, relations, primary/foreign keys, transactions) provide helpful grounding for writing declarative SQL queries."
    },
    {
        "prerequisite": "SQL",
        "dependent": "PostgreSQL",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "PostgreSQL is an enterprise relational database driven by SQL; writing queries, joins, transactions, and triggers strictly requires SQL proficiency."
    },
    {
        "prerequisite": "SQL",
        "dependent": "MySQL",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "MySQL is an open-source relational DBMS queried strictly through SQL syntax, index creation, and schema declarations."
    },
    {
        "prerequisite": "DBMS",
        "dependent": "MongoDB",
        "relationship_type": RELATIONSHIP_RELATED_SKILL,
        "importance": 0.5,
        "description": "MongoDB is a document-oriented NoSQL database. While high-level storage concepts (indexes, collections) are related, relational DBMS normalization and SQL patterns do not apply."
    },

    # --- Operating Systems & Cloud ---
    {
        "prerequisite": "Operating Systems",
        "dependent": "Linux",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.7,
        "description": "Theoretical OS concepts (virtual memory, CPU scheduling, system calls) provide insight into the Linux kernel, but everyday Linux CLI, scripting, and administration can be learned independently."
    },
    {
        "prerequisite": "Linux",
        "dependent": "Docker",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "Docker containerization isolates processes directly using Linux kernel namespaces, cgroups, and filesystem layering; Linux usage and commands are strictly required."
    },

    # --- Computer Networks ---
    {
        "prerequisite": "Computer Networks",
        "dependent": "TCP/IP",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "General network architectures and OSI layering provide valuable context, but TCP/IP protocols can be taught directly as the primary concrete networking stack."
    },
    {
        "prerequisite": "TCP/IP",
        "dependent": "HTTP",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "HTTP relies on underlying TCP stream socket reliability; understanding transport fundamentals is helpful foundation for network diagnostics."
    },
    {
        "prerequisite": "HTTP",
        "dependent": "FastAPI",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "FastAPI is a RESTful API framework; routing requests, returning HTTP status codes, processing headers, and designing API endpoints strictly requires HTTP protocol knowledge."
    },

    # --- AI & Machine Learning ---
    {
        "prerequisite": "Python",
        "dependent": "Machine Learning",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "The technical practice and evaluation curriculum for Machine Learning in this system is Python-based; Python data handling and syntax are strictly required."
    },
    {
        "prerequisite": "Python",
        "dependent": "Scikit-learn",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "Scikit-learn is a Python library; constructing estimators, pipelines, and transformer steps strictly requires Python programming proficiency."
    },
    {
        "prerequisite": "Machine Learning",
        "dependent": "Scikit-learn",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "Machine learning theory explains the principles behind Scikit-learn algorithms, but in practical education, Scikit-learn is often the hands-on environment used to learn ML concepts."
    },
    {
        "prerequisite": "Machine Learning",
        "dependent": "Deep Learning",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "Deep learning is a specialized branch of machine learning; foundational ML concepts (loss functions, optimization, overfitting, training/validation splits) are strictly necessary before studying deep neural network architectures."
    },
    {
        "prerequisite": "Deep Learning",
        "dependent": "Natural Language Processing",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "NLP encompasses rule-based, statistical, and classical linguistic techniques that exist independently of deep learning; deep learning is an advanced methodology rather than a strict prerequisite."
    },
    {
        "prerequisite": "Deep Learning",
        "dependent": "Computer Vision",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "Computer vision includes classical image filtering, edge detection, and geometric feature representations; deep learning is a modern approach within vision rather than an absolute prerequisite."
    },
    {
        "prerequisite": "Deep Learning",
        "dependent": "PyTorch",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "PyTorch's primary application is neural network development, but its core library is a general GPU tensor arithmetic engine; deep learning concepts provide a recommended foundation."
    },
    {
        "prerequisite": "Deep Learning",
        "dependent": "TensorFlow",
        "relationship_type": RELATIONSHIP_RECOMMENDED_FOUNDATION,
        "importance": 0.8,
        "description": "TensorFlow is an execution graph and tensor computation engine; deep learning models are its primary use case, making DL concepts a recommended foundation."
    },
    {
        "prerequisite": "Python",
        "dependent": "PyTorch",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "PyTorch tensors, custom autograd modules, dataloaders, and training loops are programmed strictly in Python."
    },
    {
        "prerequisite": "Python",
        "dependent": "TensorFlow",
        "relationship_type": RELATIONSHIP_STRICT_PREREQUISITE,
        "importance": 1.0,
        "description": "TensorFlow 2.x and Keras model architectures, datasets, and execution pipelines are programmed strictly in Python."
    },
]


def seed_skill_dependencies(db: Session) -> Dict[str, Any]:
    """
    Seed curated skill prerequisite relationships into skill_dependencies.
    Safely updates existing relationships without duplicating records.
    Returns summary statistics: inserted, updated, skipped, missing_skills.
    """
    skills = db.query(Skill).all()
    skill_name_map = {s.name.lower(): s for s in skills}

    inserted = 0
    updated = 0
    skipped = 0
    missing_skills: List[str] = []

    for item in CURATED_DEPENDENCIES:
        prereq_name = item["prerequisite"].lower()
        dep_name = item["dependent"].lower()

        prereq_skill = skill_name_map.get(prereq_name)
        dep_skill = skill_name_map.get(dep_name)

        if not prereq_skill:
            print(f"  [!] Missing prerequisite skill in DB: '{item['prerequisite']}' (skipping edge)")
            missing_skills.append(item["prerequisite"])
            continue

        if not dep_skill:
            print(f"  [!] Missing dependent skill in DB: '{item['dependent']}' (skipping edge)")
            missing_skills.append(item["dependent"])
            continue

        # Prevent self-loops
        if prereq_skill.id == dep_skill.id:
            print(f"  [!] Self-dependency detected for '{item['prerequisite']}' (skipping)")
            continue

        # Check existing edge
        existing = (
            db.query(SkillDependency)
            .filter(
                SkillDependency.prerequisite_skill_id == prereq_skill.id,
                SkillDependency.dependent_skill_id == dep_skill.id,
            )
            .first()
        )

        target_rel_type = item.get("relationship_type", RELATIONSHIP_STRICT_PREREQUISITE)
        target_importance = float(item.get("importance", 1.0))
        target_description = item.get("description")

        if existing:
            # Update attributes safely if they differ
            needs_update = False
            if existing.relationship_type != target_rel_type:
                existing.relationship_type = target_rel_type
                needs_update = True
            if abs(float(existing.importance) - target_importance) > 1e-4:
                existing.importance = target_importance
                needs_update = True
            if existing.description != target_description:
                existing.description = target_description
                needs_update = True

            if needs_update:
                updated += 1
            else:
                skipped += 1
        else:
            dep = SkillDependency(
                prerequisite_skill_id=prereq_skill.id,
                dependent_skill_id=dep_skill.id,
                relationship_type=target_rel_type,
                importance=target_importance,
                description=target_description,
            )
            db.add(dep)
            inserted += 1

    # Validate before commit
    db.flush()
    val = validate_dependency_graph(db)
    if not val["is_valid"]:
        db.rollback()
        raise ValueError(f"Graph validation failed after seeding: {val['validation_errors']}")

    db.commit()
    return {
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "missing_skills": list(set(missing_skills)),
        "total_edges": val["edge_count"],
        "is_valid_dag": val["is_dag"],
    }


def run():
    db = SessionLocal()
    try:
        print("Seeding Phase 8 Skill Dependency Graph...")
        stats = seed_skill_dependencies(db)
        print(f"Done. Inserted: {stats['inserted']}, Updated: {stats['updated']}, Skipped: {stats['skipped']}, Total Edges: {stats['total_edges']}, Valid DAG: {stats['is_valid_dag']}")
    finally:
        db.close()


if __name__ == "__main__":
    run()
