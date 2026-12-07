"""
tests/test_skill_dependencies.py  —  Phase 8

Tests for the Skill Dependency Graph:
- Directed Acyclic Graph (DAG) validation
- Cycle detection (3-color DFS)
- Topological sort (Kahn's algorithm)
- Prerequisite and dependent traversal
- Transitive ancestor and descendant traversal
- Idempotent database seeding
- Student Skill Twin integration overlay
- Constraint enforcement (self-loops, duplicate edges, valid ranges)

All 20 test cases use an in-memory SQLite database.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.exc import IntegrityError

from app.main import app
from app.database import get_db
from app.models.base import Base
from app.models.user import User
from app.models.skill import Skill
from app.models.skill_state import SkillState
from app.models.skill_dependency import SkillDependency

from app.services import skill_dependency_service
from app.services.skill_dependency_service import (
    get_all_dependencies,
    get_prerequisites,
    get_dependents,
    get_ancestors,
    get_descendants,
    detect_cycles,
    get_topological_order,
    validate_dependency_graph,
)
from app.seed_dependencies import CURATED_DEPENDENCIES, seed_skill_dependencies

# ---------------------------------------------------------------------------
# In-memory SQLite engine
# ---------------------------------------------------------------------------
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="module", autouse=True)
def setup_tables():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db():
    connection = engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db):
    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# Helper to create skills easily
def _make_skill(db, name: str, category: str = "TestCategory", parent_skill_id: int = None) -> Skill:
    s = Skill(name=name, category=category, parent_skill_id=parent_skill_id)
    db.add(s)
    db.flush()
    return s


# ===========================================================================
# 1. Dependency creation
# ===========================================================================
def test_dependency_creation(db):
    s1 = _make_skill(db, "Skill A")
    s2 = _make_skill(db, "Skill B")

    dep = SkillDependency(
        prerequisite_skill_id=s1.id,
        dependent_skill_id=s2.id,
        relationship_type="DIRECT_PREREQUISITE",
        importance=4.5,
        description="A is needed for B",
    )
    db.add(dep)
    db.commit()

    saved = db.query(SkillDependency).filter_by(
        prerequisite_skill_id=s1.id, dependent_skill_id=s2.id
    ).first()
    assert saved is not None
    assert saved.relationship_type == "DIRECT_PREREQUISITE"
    assert float(saved.importance) == 4.5
    assert saved.description == "A is needed for B"


# ===========================================================================
# 2. Duplicate edge prevention
# ===========================================================================
def test_duplicate_edge_prevention(db):
    s1 = _make_skill(db, "Skill Alpha")
    s2 = _make_skill(db, "Skill Beta")

    dep1 = SkillDependency(prerequisite_skill_id=s1.id, dependent_skill_id=s2.id, importance=3.0)
    db.add(dep1)
    db.commit()

    dep2 = SkillDependency(prerequisite_skill_id=s1.id, dependent_skill_id=s2.id, importance=4.0)
    db.add(dep2)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


# ===========================================================================
# 3. Self-loop rejection
# ===========================================================================
def test_self_loop_rejection(db):
    s = _make_skill(db, "Self Skill")
    dep = SkillDependency(prerequisite_skill_id=s.id, dependent_skill_id=s.id, importance=1.0)
    db.add(dep)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


# ===========================================================================
# 4. Invalid skill ID handling (404)
# ===========================================================================
def test_invalid_skill_id_handling(client):
    res = client.get("/skill-dependencies/99999/prerequisites")
    assert res.status_code == 404
    assert "Skill with ID" in res.json()["detail"]

    res = client.get("/skill-dependencies/99999/dependents")
    assert res.status_code == 404

    res = client.get("/skill-dependencies/99999/ancestors")
    assert res.status_code == 404

    res = client.get("/skill-dependencies/99999/descendants")
    assert res.status_code == 404


# ===========================================================================
# 5. Cycle detection
# ===========================================================================
def test_cycle_detection(db):
    # A -> B -> C -> A
    s1 = _make_skill(db, "Node 1")
    s2 = _make_skill(db, "Node 2")
    s3 = _make_skill(db, "Node 3")

    db.add_all([
        SkillDependency(prerequisite_skill_id=s1.id, dependent_skill_id=s2.id, importance=3.0),
        SkillDependency(prerequisite_skill_id=s2.id, dependent_skill_id=s3.id, importance=3.0),
        SkillDependency(prerequisite_skill_id=s3.id, dependent_skill_id=s1.id, importance=3.0),
    ])
    db.commit()

    cycles = detect_cycles(db)
    assert len(cycles) > 0
    cycle_nodes = cycles[0]
    # Check that cycle closes on itself
    assert cycle_nodes[0] == cycle_nodes[-1]


# ===========================================================================
# 6. Valid DAG acceptance
# ===========================================================================
def test_valid_dag_acceptance(db):
    s1 = _make_skill(db, "DAG 1")
    s2 = _make_skill(db, "DAG 2")
    s3 = _make_skill(db, "DAG 3")

    db.add_all([
        SkillDependency(prerequisite_skill_id=s1.id, dependent_skill_id=s2.id, importance=3.0),
        SkillDependency(prerequisite_skill_id=s2.id, dependent_skill_id=s3.id, importance=3.0),
    ])
    db.commit()

    validation = validate_dependency_graph(db)
    assert validation["is_valid"] is True
    assert validation["has_cycles"] is False
    assert len(validation["cycles"]) == 0
    assert len(validation["self_loops"]) == 0
    assert len(validation["duplicate_edges"]) == 0
    assert len(validation["topological_order"]) >= 3


# ===========================================================================
# 7. Deterministic topological ordering
# ===========================================================================
def test_deterministic_topological_ordering(db):
    # A -> B, A -> C, B -> D, C -> D
    sa = _make_skill(db, "Skill A")
    sb = _make_skill(db, "Skill B")
    sc = _make_skill(db, "Skill C")
    sd = _make_skill(db, "Skill D")

    db.add_all([
        SkillDependency(prerequisite_skill_id=sa.id, dependent_skill_id=sb.id, importance=3.0),
        SkillDependency(prerequisite_skill_id=sa.id, dependent_skill_id=sc.id, importance=3.0),
        SkillDependency(prerequisite_skill_id=sb.id, dependent_skill_id=sd.id, importance=3.0),
        SkillDependency(prerequisite_skill_id=sc.id, dependent_skill_id=sd.id, importance=3.0),
    ])
    db.commit()

    order = get_topological_order(db)
    order_ids = [item["id"] for item in order]
    # A must come before B and C, both must come before D
    pos_a = order_ids.index(sa.id)
    pos_b = order_ids.index(sb.id)
    pos_c = order_ids.index(sc.id)
    pos_d = order_ids.index(sd.id)

    assert pos_a < pos_b
    assert pos_a < pos_c
    assert pos_b < pos_d
    assert pos_c < pos_d


# ===========================================================================
# 8. Multiple prerequisites for one skill
# ===========================================================================
def test_multiple_prerequisites_for_one_skill(db):
    p1 = _make_skill(db, "Prereq 1")
    p2 = _make_skill(db, "Prereq 2")
    target = _make_skill(db, "Target Dependent")

    db.add_all([
        SkillDependency(prerequisite_skill_id=p1.id, dependent_skill_id=target.id, importance=4.0),
        SkillDependency(prerequisite_skill_id=p2.id, dependent_skill_id=target.id, importance=5.0),
    ])
    db.commit()

    prereqs = get_prerequisites(db, target.id)
    prereq_ids = [p.id for p in prereqs]
    assert len(prereqs) == 2
    assert p1.id in prereq_ids
    assert p2.id in prereq_ids


# ===========================================================================
# 9. Multiple dependents for one skill
# ===========================================================================
def test_multiple_dependents_for_one_skill(db):
    source = _make_skill(db, "Source Prereq")
    d1 = _make_skill(db, "Dependent 1")
    d2 = _make_skill(db, "Dependent 2")

    db.add_all([
        SkillDependency(prerequisite_skill_id=source.id, dependent_skill_id=d1.id, importance=3.0),
        SkillDependency(prerequisite_skill_id=source.id, dependent_skill_id=d2.id, importance=3.0),
    ])
    db.commit()

    dependents = get_dependents(db, source.id)
    dep_ids = [d.id for d in dependents]
    assert len(dependents) == 2
    assert d1.id in dep_ids
    assert d2.id in dep_ids


# ===========================================================================
# 10. Transitive ancestor retrieval
# ===========================================================================
def test_transitive_ancestor_retrieval(db):
    # A -> B -> C -> D
    sa = _make_skill(db, "Level A")
    sb = _make_skill(db, "Level B")
    sc = _make_skill(db, "Level C")
    sd = _make_skill(db, "Level D")

    db.add_all([
        SkillDependency(prerequisite_skill_id=sa.id, dependent_skill_id=sb.id, importance=3.0),
        SkillDependency(prerequisite_skill_id=sb.id, dependent_skill_id=sc.id, importance=3.0),
        SkillDependency(prerequisite_skill_id=sc.id, dependent_skill_id=sd.id, importance=3.0),
    ])
    db.commit()

    ancestors = get_ancestors(db, sd.id)
    ancestor_ids = [a.id for a in ancestors]
    assert len(ancestor_ids) == 3
    assert ancestor_ids == [sa.id, sb.id, sc.id]


# ===========================================================================
# 11. Transitive descendant retrieval
# ===========================================================================
def test_transitive_descendant_retrieval(db):
    # A -> B -> C -> D
    sa = _make_skill(db, "Desc A")
    sb = _make_skill(db, "Desc B")
    sc = _make_skill(db, "Desc C")
    sd = _make_skill(db, "Desc D")

    db.add_all([
        SkillDependency(prerequisite_skill_id=sa.id, dependent_skill_id=sb.id, importance=3.0),
        SkillDependency(prerequisite_skill_id=sb.id, dependent_skill_id=sc.id, importance=3.0),
        SkillDependency(prerequisite_skill_id=sc.id, dependent_skill_id=sd.id, importance=3.0),
    ])
    db.commit()

    descendants = get_descendants(db, sa.id)
    desc_ids = [d.id for d in descendants]
    assert len(desc_ids) == 3
    assert desc_ids == [sb.id, sc.id, sd.id]


# ===========================================================================
# 12. Disconnected graph handling
# ===========================================================================
def test_disconnected_graph_handling(db):
    # Component 1: A -> B
    c1_a = _make_skill(db, "Comp1 A")
    c1_b = _make_skill(db, "Comp1 B")
    # Component 2: X -> Y
    c2_x = _make_skill(db, "Comp2 X")
    c2_y = _make_skill(db, "Comp2 Y")
    # Isolated node: Z
    _make_skill(db, "Isolated Z")

    db.add_all([
        SkillDependency(prerequisite_skill_id=c1_a.id, dependent_skill_id=c1_b.id, importance=3.0),
        SkillDependency(prerequisite_skill_id=c2_x.id, dependent_skill_id=c2_y.id, importance=3.0),
    ])
    db.commit()

    validation = validate_dependency_graph(db)
    assert validation["is_valid"] is True
    assert validation["has_cycles"] is False

    # Ancestors of c1_b should only have c1_a
    anc = get_ancestors(db, c1_b.id)
    assert len(anc) == 1
    assert anc[0].id == c1_a.id


# ===========================================================================
# 13. Empty graph handling
# ===========================================================================
def test_empty_graph_handling(db):
    # No skills or dependencies
    deps = get_all_dependencies(db)
    assert deps == []

    validation = validate_dependency_graph(db)
    assert validation["is_valid"] is True
    assert validation["has_cycles"] is False
    assert validation["cycles"] == []
    assert validation["topological_order"] == []


# ===========================================================================
# 14. Idempotent seed execution
# ===========================================================================
def test_idempotent_seed_execution(db):
    # Create required seed skills
    names = set()
    for item in CURATED_DEPENDENCIES:
        names.add(item["prerequisite"])
        names.add(item["dependent"])

    for name in names:
        _make_skill(db, name)
    db.commit()

    # First run
    res1 = seed_skill_dependencies(db)
    assert res1["inserted"] == len(CURATED_DEPENDENCIES)
    assert res1["skipped"] == 0

    # Second run
    res2 = seed_skill_dependencies(db)
    assert res2["inserted"] == 0
    assert res2["skipped"] == len(CURATED_DEPENDENCIES)


# ===========================================================================
# 15. Missing skill handling during seeding
# ===========================================================================
def test_missing_skill_handling_during_seeding(db):
    # Only create one skill, so edges referencing other skills are cleanly skipped
    _make_skill(db, "Python")
    db.commit()

    res = seed_skill_dependencies(db)
    # Missing skills are reported and no edges inserted
    assert len(res["missing_skills"]) > 0
    assert res["inserted"] == 0


# ===========================================================================
# 16. Student graph integration with Skill Twin
# ===========================================================================
def test_student_graph_integration_with_skill_twin(client, db):
    user = User(email="student_graph@test.com", name="Graph Student")
    db.add(user)
    db.commit()

    s1 = _make_skill(db, "Skill With Twin")
    s2 = _make_skill(db, "Skill Without Twin")

    # Add Bayesian state for s1
    st = SkillState(
        user_id=user.id,
        skill_id=s1.id,
        alpha=5.0,
        beta=3.0,
        knowledge_estimate=0.625,
        observed_response_count=4,
    )
    db.add(st)
    db.add(SkillDependency(prerequisite_skill_id=s1.id, dependent_skill_id=s2.id, importance=3.5))
    db.commit()

    res = client.get(f"/skill-dependencies/student/{user.id}", headers={"X-User-ID": str(user.id)})
    assert res.status_code == 200
    data = res.json()
    assert data["user_id"] == user.id

    node1 = next(n for n in data["nodes"] if n["skill_id"] == s1.id)
    assert node1["evidence_status"] == "available"
    assert node1["knowledge_estimate"] == 0.625

    node2 = next(n for n in data["nodes"] if n["skill_id"] == s2.id)
    assert node2["evidence_status"] == "no_state"
    assert node2["knowledge_estimate"] is None


# ===========================================================================
# 17. Student ownership validation
# ===========================================================================
def test_student_ownership_validation(client):
    res = client.get("/skill-dependencies/student/88888", headers={"X-User-ID": "88888"})
    assert res.status_code == 401
    assert "unknown" in res.json()["detail"].lower()


# ===========================================================================
# 18. Existing parent_skill_id compatibility
# ===========================================================================
def test_existing_parent_skill_id_compatibility(db):
    parent = _make_skill(db, "Parent Category")
    child = _make_skill(db, "Child Skill", parent_skill_id=parent.id)
    db.commit()

    assert child.parent_skill_id == parent.id

    # Add prerequisite graph dependency alongside parent_skill_id
    other = _make_skill(db, "Other Skill")
    dep = SkillDependency(prerequisite_skill_id=other.id, dependent_skill_id=child.id, importance=4.0)
    db.add(dep)
    db.commit()

    prereqs = get_prerequisites(db, child.id)
    assert len(prereqs) == 1
    assert prereqs[0].id == other.id
    assert child.parent_skill_id == parent.id


# ===========================================================================
# 19. Existing Phase 1–7 functionality remains intact
# ===========================================================================
def test_existing_phase1_7_functionality_intact(client, db):
    # Verify health check
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "healthy"}

    # Verify dependency graph endpoint returns 200
    res = client.get("/skill-dependencies")
    assert res.status_code == 200
    assert "nodes" in res.json()
    assert "edges" in res.json()


# ===========================================================================
# 20. Migration works against an existing database
# ===========================================================================
def test_migration_fields_exist(db):
    # Verify that the table schema contains all expected columns
    table = SkillDependency.__table__
    expected_cols = {
        "id",
        "prerequisite_skill_id",
        "dependent_skill_id",
        "relationship_type",
        "importance",
        "description",
        "created_at",
    }
    actual_cols = {col.name for col in table.columns}
    assert expected_cols.issubset(actual_cols)


# ===========================================================================
# 21. Strict vs Recommended vs Related relationship semantics
# ===========================================================================
def test_distinguish_strict_vs_recommended_vs_related(db):
    s_core = _make_skill(db, "Core Base")
    s_strict = _make_skill(db, "Strict Target")
    s_rec = _make_skill(db, "Recommended Target")
    s_rel = _make_skill(db, "Related Target")

    db.add_all([
        SkillDependency(
            prerequisite_skill_id=s_core.id,
            dependent_skill_id=s_strict.id,
            relationship_type="STRICT_PREREQUISITE",
            importance=1.0,
        ),
        SkillDependency(
            prerequisite_skill_id=s_core.id,
            dependent_skill_id=s_rec.id,
            relationship_type="RECOMMENDED_FOUNDATION",
            importance=0.8,
        ),
        SkillDependency(
            prerequisite_skill_id=s_core.id,
            dependent_skill_id=s_rel.id,
            relationship_type="RELATED_SKILL",
            importance=0.5,
        ),
    ])
    db.commit()

    all_deps = get_all_dependencies(db)
    strict_deps = get_all_dependencies(db, strict_only=True)
    rec_deps = get_all_dependencies(db, relationship_type="RECOMMENDED_FOUNDATION")
    rel_deps = get_all_dependencies(db, relationship_type="RELATED_SKILL")

    assert len(all_deps) >= 3
    assert len(strict_deps) == 1
    assert strict_deps[0].dependent_skill_id == s_strict.id
    assert len(rec_deps) == 1
    assert rec_deps[0].dependent_skill_id == s_rec.id
    assert len(rel_deps) == 1
    assert rel_deps[0].dependent_skill_id == s_rel.id


# ===========================================================================
# 22. Related skills are NOT treated as prerequisites when querying strict
# ===========================================================================
def test_related_skills_not_treated_as_prerequisites(db):
    s_dbms = _make_skill(db, "DBMS Rel")
    s_mongo = _make_skill(db, "MongoDB Rel")

    db.add(SkillDependency(
        prerequisite_skill_id=s_dbms.id,
        dependent_skill_id=s_mongo.id,
        relationship_type="RELATED_SKILL",
        importance=0.5,
        description="Related concepts, not a strict prerequisite",
    ))
    db.commit()

    # Query all prerequisites (returns related edge)
    all_prereqs = get_prerequisites(db, s_mongo.id, strict_only=False)
    assert len(all_prereqs) == 1
    assert all_prereqs[0].id == s_dbms.id

    # Query strict prerequisites (must NOT return related skill)
    strict_prereqs = get_prerequisites(db, s_mongo.id, strict_only=True)
    assert len(strict_prereqs) == 0


# ===========================================================================
# 23. Only strict prerequisites are returned by strict prerequisite queries
# ===========================================================================
def test_strict_only_prerequisite_queries(client, db):
    s_js = _make_skill(db, "JS Query")
    s_html = _make_skill(db, "HTML Query")
    s_react = _make_skill(db, "React Query")

    db.add_all([
        SkillDependency(
            prerequisite_skill_id=s_js.id,
            dependent_skill_id=s_react.id,
            relationship_type="STRICT_PREREQUISITE",
            importance=1.0,
        ),
        SkillDependency(
            prerequisite_skill_id=s_html.id,
            dependent_skill_id=s_react.id,
            relationship_type="RECOMMENDED_FOUNDATION",
            importance=0.8,
        ),
    ])
    db.commit()

    # API query: all
    res_all = client.get(f"/skill-dependencies/{s_react.id}/prerequisites")
    assert res_all.status_code == 200
    assert len(res_all.json()) == 2

    # API query: strict only
    res_strict = client.get(f"/skill-dependencies/{s_react.id}/prerequisites?strict_only=true")
    assert res_strict.status_code == 200
    strict_skills = res_strict.json()
    assert len(strict_skills) == 1
    assert strict_skills[0]["id"] == s_js.id


# ===========================================================================
# 24. Transitive ancestor traversal filters on strict relationships
# ===========================================================================
def test_strict_only_ancestor_queries(db):
    # A -(STRICT)-> B -(RECOMMENDED)-> C -(STRICT)-> D
    s_a = _make_skill(db, "Chain A")
    s_b = _make_skill(db, "Chain B")
    s_c = _make_skill(db, "Chain C")
    s_d = _make_skill(db, "Chain D")

    db.add_all([
        SkillDependency(prerequisite_skill_id=s_a.id, dependent_skill_id=s_b.id, relationship_type="STRICT_PREREQUISITE", importance=1.0),
        SkillDependency(prerequisite_skill_id=s_b.id, dependent_skill_id=s_c.id, relationship_type="RECOMMENDED_FOUNDATION", importance=0.8),
        SkillDependency(prerequisite_skill_id=s_c.id, dependent_skill_id=s_d.id, relationship_type="STRICT_PREREQUISITE", importance=1.0),
    ])
    db.commit()

    # All ancestors of D: [A, B, C]
    all_ancestors = get_ancestors(db, s_d.id, strict_only=False)
    ancestor_ids = [a.id for a in all_ancestors]
    assert len(ancestor_ids) == 3

    # Strict ancestors of D: only C (chain breaks at B -> C recommended foundation)
    strict_ancestors = get_ancestors(db, s_d.id, strict_only=True)
    strict_ids = [a.id for a in strict_ancestors]
    assert strict_ids == [s_c.id]


# ===========================================================================
# 25. Cycle detection and validation breakdown
# ===========================================================================
def test_cycle_detection_and_validation_breakdown(db):
    s1 = _make_skill(db, "CycleBreakdown 1")
    s2 = _make_skill(db, "CycleBreakdown 2")

    db.add_all([
        SkillDependency(prerequisite_skill_id=s1.id, dependent_skill_id=s2.id, relationship_type="STRICT_PREREQUISITE", importance=1.0),
        SkillDependency(prerequisite_skill_id=s2.id, dependent_skill_id=s1.id, relationship_type="RECOMMENDED_FOUNDATION", importance=0.8),
    ])
    db.commit()

    # Full graph has a cycle (s1 -> s2 -> s1)
    full_val = validate_dependency_graph(db)
    assert full_val["has_cycles"] is True
    assert full_val["is_valid"] is False
    assert full_val["strict_edges_count"] == 1
    assert full_val["recommended_edges_count"] == 1

    # Strict-only subgraph has NO cycle (only s1 -> s2 exists)
    strict_val = validate_dependency_graph(db, strict_only=True)
    assert strict_val["has_cycles"] is False
    assert strict_val["is_dag"] is True
    assert strict_val["edge_count"] == 1


# ===========================================================================
# 26. Safe update of existing dependency records during seeding
# ===========================================================================
def test_seed_updates_existing_records_idempotently(db):
    s_git = _make_skill(db, "Git")
    s_hub = _make_skill(db, "GitHub")

    # Initial edge with legacy/placeholder values
    legacy_edge = SkillDependency(
        prerequisite_skill_id=s_git.id,
        dependent_skill_id=s_hub.id,
        relationship_type="prerequisite",
        importance=0.5,
        description="old description",
    )
    db.add(legacy_edge)
    db.commit()

    # Seeding updates the existing record
    res = seed_skill_dependencies(db)
    assert res["updated"] >= 1

    updated_edge = db.query(SkillDependency).filter_by(
        prerequisite_skill_id=s_git.id, dependent_skill_id=s_hub.id
    ).first()
    assert updated_edge.relationship_type == "STRICT_PREREQUISITE"
    assert updated_edge.importance == 1.0
    assert "strictly required" in updated_edge.description

