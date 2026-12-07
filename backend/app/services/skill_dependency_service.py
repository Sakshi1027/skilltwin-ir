"""
app/services/skill_dependency_service.py

Phase 8 — Directed Skill Dependency Graph Service.

Graph G = (V, E) where:
  V = technical skills
  E = directed prerequisite edges (A -> B means "Skill A is a prerequisite for Skill B")

Relationship Types:
  - STRICT_PREREQUISITE: Knowledge genuinely required before learning or effectively applying the dependent skill.
  - RECOMMENDED_FOUNDATION: Helpful prior pedagogical or conceptual foundation, but not strictly mandatory.
  - RELATED_SKILL: Conceptually related or complementary technical skill without a strict prerequisite dependency.

Responsibilities:
  - Query direct prerequisites and dependents (with optional strict / relationship filtering)
  - Compute transitive ancestors (upstream prerequisites) and descendants (downstream dependents)
  - Detect cycles via depth-first search (3-color marking)
  - Compute deterministic topological order (Kahn's algorithm)
  - Comprehensive graph validation (DAG check, self-loop rejection, invalid edge detection, relationship breakdown)
"""

from typing import List, Dict, Set, Optional, Tuple, Any
from collections import defaultdict, deque
from sqlalchemy.orm import Session

from app.models.skill import Skill
from app.models.skill_dependency import SkillDependency


RELATIONSHIP_STRICT_PREREQUISITE = "STRICT_PREREQUISITE"
RELATIONSHIP_RECOMMENDED_FOUNDATION = "RECOMMENDED_FOUNDATION"
RELATIONSHIP_RELATED_SKILL = "RELATED_SKILL"

VALID_RELATIONSHIP_TYPES = {
    RELATIONSHIP_STRICT_PREREQUISITE,
    RELATIONSHIP_RECOMMENDED_FOUNDATION,
    RELATIONSHIP_RELATED_SKILL,
}


def _filter_edges(query, relationship_type: Optional[str] = None, strict_only: bool = False):
    """Helper to apply relationship type filtering to SkillDependency query."""
    if strict_only:
        return query.filter(SkillDependency.relationship_type == RELATIONSHIP_STRICT_PREREQUISITE)
    if relationship_type:
        return query.filter(SkillDependency.relationship_type == relationship_type)
    return query


# ---------------------------------------------------------------------------
# Basic Edge Queries
# ---------------------------------------------------------------------------

def get_all_dependencies(
    db: Session,
    relationship_type: Optional[str] = None,
    strict_only: bool = False,
) -> List[SkillDependency]:
    """Retrieve all dependency edges ordered by prerequisite and dependent IDs."""
    query = db.query(SkillDependency)
    query = _filter_edges(query, relationship_type, strict_only)
    return (
        query
        .order_by(SkillDependency.prerequisite_skill_id.asc(), SkillDependency.dependent_skill_id.asc())
        .all()
    )


def get_prerequisites(
    db: Session,
    skill_id: int,
    relationship_type: Optional[str] = None,
    strict_only: bool = False,
) -> List[Skill]:
    """Retrieve direct prerequisite skills for a given skill (A where A -> skill_id)."""
    query = db.query(SkillDependency).filter(SkillDependency.dependent_skill_id == skill_id)
    edges = _filter_edges(query, relationship_type, strict_only).all()
    prereq_ids = [e.prerequisite_skill_id for e in edges]
    if not prereq_ids:
        return []
    return (
        db.query(Skill)
        .filter(Skill.id.in_(prereq_ids))
        .order_by(Skill.name.asc())
        .all()
    )


def get_dependents(
    db: Session,
    skill_id: int,
    relationship_type: Optional[str] = None,
    strict_only: bool = False,
) -> List[Skill]:
    """Retrieve direct dependent skills for a given skill (B where skill_id -> B)."""
    query = db.query(SkillDependency).filter(SkillDependency.prerequisite_skill_id == skill_id)
    edges = _filter_edges(query, relationship_type, strict_only).all()
    dep_ids = [e.dependent_skill_id for e in edges]
    if not dep_ids:
        return []
    return (
        db.query(Skill)
        .filter(Skill.id.in_(dep_ids))
        .order_by(Skill.name.asc())
        .all()
    )


# ---------------------------------------------------------------------------
# Transitive Closure: Ancestors and Descendants
# ---------------------------------------------------------------------------

def get_ancestors(
    db: Session,
    skill_id: int,
    relationship_type: Optional[str] = None,
    strict_only: bool = False,
) -> List[Skill]:
    """
    Retrieve all prerequisite ancestors (transitive upstream) for skill_id.
    If A -> B -> C, ancestors of C are [A, B].
    Traverses backwards along prerequisite edges (from dependent to prerequisite).
    """
    query = db.query(SkillDependency)
    edges = _filter_edges(query, relationship_type, strict_only).all()
    backward_adj: Dict[int, List[int]] = defaultdict(list)
    for e in edges:
        backward_adj[e.dependent_skill_id].append(e.prerequisite_skill_id)

    visited: Set[int] = set()
    queue = deque(backward_adj.get(skill_id, []))

    while queue:
        curr = queue.popleft()
        if curr not in visited and curr != skill_id:
            visited.add(curr)
            for parent in backward_adj.get(curr, []):
                if parent not in visited:
                    queue.append(parent)

    if not visited:
        return []

    return (
        db.query(Skill)
        .filter(Skill.id.in_(visited))
        .order_by(Skill.name.asc())
        .all()
    )


def get_descendants(
    db: Session,
    skill_id: int,
    relationship_type: Optional[str] = None,
    strict_only: bool = False,
) -> List[Skill]:
    """
    Retrieve all downstream dependent skills (transitive downstream) for skill_id.
    If A -> B -> C, descendants of A are [B, C].
    Traverses forwards along dependency edges (from prerequisite to dependent).
    """
    query = db.query(SkillDependency)
    edges = _filter_edges(query, relationship_type, strict_only).all()
    forward_adj: Dict[int, List[int]] = defaultdict(list)
    for e in edges:
        forward_adj[e.prerequisite_skill_id].append(e.dependent_skill_id)

    visited: Set[int] = set()
    queue = deque(forward_adj.get(skill_id, []))

    while queue:
        curr = queue.popleft()
        if curr not in visited and curr != skill_id:
            visited.add(curr)
            for child in forward_adj.get(curr, []):
                if child not in visited:
                    queue.append(child)

    if not visited:
        return []

    return (
        db.query(Skill)
        .filter(Skill.id.in_(visited))
        .order_by(Skill.name.asc())
        .all()
    )


# ---------------------------------------------------------------------------
# Cycle Detection (3-Color DFS)
# ---------------------------------------------------------------------------

WHITE = 0  # Unvisited
GRAY = 1   # Currently visiting (in current DFS recursion stack)
BLACK = 2  # Fully processed

def detect_cycles(
    db: Session,
    relationship_type: Optional[str] = None,
    strict_only: bool = False,
) -> List[List[int]]:
    """
    Detect all cycles in the dependency graph using 3-color Depth First Search.
    Returns a list of cycles, where each cycle is represented as a list of node IDs.
    Returns [] if graph is a strict DAG.
    """
    query = db.query(SkillDependency)
    edges = _filter_edges(query, relationship_type, strict_only).all()
    all_skills = db.query(Skill.id).all()
    all_node_ids = {s[0] for s in all_skills}

    adj: Dict[int, List[int]] = defaultdict(list)
    for e in edges:
        adj[e.prerequisite_skill_id].append(e.dependent_skill_id)
        all_node_ids.add(e.prerequisite_skill_id)
        all_node_ids.add(e.dependent_skill_id)

    color: Dict[int, int] = {node: WHITE for node in all_node_ids}
    parent_map: Dict[int, Optional[int]] = {node: None for node in all_node_ids}
    path: List[int] = []
    cycles: List[List[int]] = []

    def dfs(u: int):
        color[u] = GRAY
        path.append(u)

        for v in adj.get(u, []):
            if color[v] == GRAY:
                # Cycle detected: trace back from u to v in path
                try:
                    idx = path.index(v)
                    cycle = path[idx:] + [v]
                    cycles.append(cycle)
                except ValueError:
                    cycles.append([u, v, u])
            elif color[v] == WHITE:
                parent_map[v] = u
                dfs(v)

        path.pop()
        color[u] = BLACK

    for node in sorted(all_node_ids):
        if color[node] == WHITE:
            dfs(node)

    return cycles


# ---------------------------------------------------------------------------
# Deterministic Topological Sorting (Kahn's Algorithm)
# ---------------------------------------------------------------------------

def get_topological_order(
    db: Session,
    relationship_type: Optional[str] = None,
    strict_only: bool = False,
) -> List[Dict[str, Any]]:
    """
    Return all skills in a deterministic topological order using Kahn's algorithm.
    Nodes with in-degree 0 (no prerequisites) come first.
    Tie-breaking is deterministic: sorted alphabetically by skill name.
    
    If a cycle exists, raises ValueError with cycle details.
    """
    skills = db.query(Skill).order_by(Skill.name.asc()).all()
    query = db.query(SkillDependency)
    edges = _filter_edges(query, relationship_type, strict_only).all()

    skill_map = {s.id: s for s in skills}
    in_degree: Dict[int, int] = {s.id: 0 for s in skills}
    adj: Dict[int, List[int]] = defaultdict(list)

    for e in edges:
        adj[e.prerequisite_skill_id].append(e.dependent_skill_id)
        in_degree[e.dependent_skill_id] = in_degree.get(e.dependent_skill_id, 0) + 1

    # Deterministic queue: sort by skill name for consistent tie-breaking
    zero_in_degree = [s_id for s_id, deg in in_degree.items() if deg == 0]
    zero_in_degree.sort(key=lambda s_id: skill_map[s_id].name)

    topological_order = []
    queue = deque(zero_in_degree)

    while queue:
        curr_id = queue.popleft()
        s = skill_map[curr_id]
        topological_order.append({
            "id": s.id,
            "name": s.name,
            "category": s.category,
        })

        newly_ready = []
        for dep_id in sorted(adj.get(curr_id, []), key=lambda x: skill_map[x].name if x in skill_map else x):
            in_degree[dep_id] -= 1
            if in_degree[dep_id] == 0:
                newly_ready.append(dep_id)

        newly_ready.sort(key=lambda s_id: skill_map[s_id].name)
        for r_id in newly_ready:
            queue.append(r_id)

    if len(topological_order) < len(skills):
        cycles = detect_cycles(db, relationship_type, strict_only)
        raise ValueError(f"Graph contains circular dependencies: {cycles}")

    return topological_order


# ---------------------------------------------------------------------------
# Comprehensive Graph Validation
# ---------------------------------------------------------------------------

def validate_dependency_graph(
    db: Session,
    relationship_type: Optional[str] = None,
    strict_only: bool = False,
) -> Dict[str, Any]:
    """
    Validate the dependency graph against all core constraints:
      1. All referenced skills must exist in the database.
      2. No self-loops (A -> A).
      3. No duplicate edges.
      4. Graph must be a Directed Acyclic Graph (DAG) with no cycles.
      5. Topological ordering must be solvable.
      6. Breakdown by relationship type (strict, recommended, related).
    """
    skills = db.query(Skill).all()
    skill_ids = {s.id for s in skills}
    query = db.query(SkillDependency)
    edges = _filter_edges(query, relationship_type, strict_only).all()

    validation_errors: List[str] = []
    self_loops: List[Dict[str, Any]] = []
    invalid_edges: List[Dict[str, Any]] = []
    seen_edges: Set[Tuple[int, int]] = set()
    duplicate_edges: List[Dict[str, Any]] = []

    strict_count = 0
    recommended_count = 0
    related_count = 0

    for e in edges:
        # Tally relationship types
        if e.relationship_type == RELATIONSHIP_STRICT_PREREQUISITE:
            strict_count += 1
        elif e.relationship_type == RELATIONSHIP_RECOMMENDED_FOUNDATION:
            recommended_count += 1
        elif e.relationship_type == RELATIONSHIP_RELATED_SKILL:
            related_count += 1

        # Check referenced skills exist
        prereq_exists = e.prerequisite_skill_id in skill_ids
        dep_exists = e.dependent_skill_id in skill_ids

        if not prereq_exists or not dep_exists:
            invalid_edges.append({
                "id": e.id,
                "prerequisite_skill_id": e.prerequisite_skill_id,
                "dependent_skill_id": e.dependent_skill_id,
                "missing": "prerequisite" if not prereq_exists else "dependent",
            })
            validation_errors.append(
                f"Edge {e.id} references non-existent skill ID "
                f"({e.prerequisite_skill_id} -> {e.dependent_skill_id})"
            )

        # Check self-loops
        if e.prerequisite_skill_id == e.dependent_skill_id:
            self_loops.append({
                "id": e.id,
                "skill_id": e.prerequisite_skill_id,
            })
            validation_errors.append(f"Self-loop detected: Skill {e.prerequisite_skill_id} depends on itself")

        # Check duplicates
        edge_pair = (e.prerequisite_skill_id, e.dependent_skill_id)
        if edge_pair in seen_edges:
            duplicate_edges.append({
                "id": e.id,
                "prerequisite_skill_id": e.prerequisite_skill_id,
                "dependent_skill_id": e.dependent_skill_id,
            })
            validation_errors.append(f"Duplicate edge detected: {edge_pair[0]} -> {edge_pair[1]}")
        seen_edges.add(edge_pair)

    # Check cycles
    cycles = detect_cycles(db, relationship_type, strict_only)
    has_cycles = len(cycles) > 0
    if has_cycles:
        for c in cycles:
            validation_errors.append(f"Cycle detected: {' -> '.join(map(str, c))}")

    # Topological order
    topological_order = []
    if not has_cycles and not invalid_edges and not self_loops:
        try:
            topological_order = get_topological_order(db, relationship_type, strict_only)
        except ValueError as err:
            validation_errors.append(str(err))

    is_valid = len(validation_errors) == 0

    return {
        "is_valid": is_valid,
        "is_dag": not has_cycles,
        "has_cycles": has_cycles,
        "cycles": cycles,
        "node_count": len(skills),
        "edge_count": len(edges),
        "strict_edges_count": strict_count,
        "recommended_edges_count": recommended_count,
        "related_edges_count": related_count,
        "self_loops": self_loops,
        "invalid_edges": invalid_edges,
        "duplicate_edges": duplicate_edges,
        "validation_errors": validation_errors,
        "topological_order": topological_order if is_valid else [],
    }
