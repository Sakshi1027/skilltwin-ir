"""
tests/test_coding.py  —  Phase 13 Coding Environment Test Suite

Covers all 24 required test scenarios:
  - Question listing, active visibility, hidden test protection
  - Sample Run vs Full Submit
  - All execution outcomes (ACCEPTED, WRONG_ANSWER, COMPILATION_ERROR, RUNTIME_ERROR, TLE, MLE)
  - Output-size limits, source-code size limits, unsupported language, malformed source
  - Sandbox unavailable -> 503 with NO host fallback
  - Submission persistence, history, ownership enforcement
  - Skill Twin eligibility, idempotency, Sample Run non-update, infra/compile non-penalty
  - Live Docker sandbox integration tests (Python, C++, Java, network/TLE isolation)
"""

import uuid
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import get_db
from app.models.base import Base
from app.models.user import User
from app.models.skill import Skill
from app.models.skill_state import SkillState
from app.models.coding import (
    CodingQuestion,
    CodingQuestionSkill,
    CodingSubmission,
    STATUS_ACCEPTED,
    STATUS_WRONG_ANSWER,
    STATUS_COMPILATION_ERROR,
    STATUS_RUNTIME_ERROR,
    STATUS_TIME_LIMIT_EXCEEDED,
    STATUS_MEMORY_LIMIT_EXCEEDED,
    STATUS_INTERNAL_ERROR,
)
from app.services import coding_service
from app.services.code_execution_adapter import (
    CodeExecutionProvider,
    DockerSandboxExecutionProvider,
    ExecutionBatchResult,
    TestCaseOutcome,
    TestCaseSpec,
    SandboxUnavailableError,
    MAX_OUTPUT_BYTES,
    _truncate_output,
)


# ---------------------------------------------------------------------------
# In-Memory SQLite Test Setup
# ---------------------------------------------------------------------------

SQLALCHEMY_DATABASE_URL = "sqlite://"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db():
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db):
    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        orig_request = c.request

        def request_with_dev_id(method, url, **kwargs):
            headers = dict(kwargs.pop("headers", None) or {})
            if "X-User-ID" not in headers:
                uid = (kwargs.get("params") or {}).get("user_id")
                if uid is None and "user_id=" in str(url):
                    from urllib.parse import parse_qs, urlparse
                    uid = (parse_qs(urlparse(str(url)).query).get("user_id") or [None])[0]
                if uid is not None:
                    headers["X-User-ID"] = str(uid)
            kwargs["headers"] = headers
            return orig_request(method, url, **kwargs)

        c.request = request_with_dev_id
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Helpers & Mock Execution Provider
# ---------------------------------------------------------------------------

def _create_user(db, name="Coder"):
    u = User(name=name, email=f"{uuid.uuid4().hex[:8]}@test.com")
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _create_skill(db, name=None):
    s = Skill(name=name or f"Skill_{uuid.uuid4().hex[:6]}", category="DSA")
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


def _create_coding_question(db, skill_id: int, difficulty="easy", is_active=True):
    q = CodingQuestion(
        title="Add Two Numbers",
        slug=f"add-two-{uuid.uuid4().hex[:8]}",
        description="Read two integers and print their sum.",
        difficulty=difficulty,
        constraints="1 <= a, b <= 1000",
        input_format="Two integers a and b",
        output_format="Single integer a + b",
        sample_test_cases=[
            {"input": "2 3\n", "expected_output": "5", "explanation": "2+3=5"},
        ],
        hidden_test_cases=[
            {"input": "10 20\n", "expected_output": "30"},
            {"input": "0 0\n", "expected_output": "0"},
        ],
        supported_languages=["python", "cpp", "java"],
        starter_code={"python": "print(0)", "cpp": "int main(){}", "java": "class Main{}"},
        time_limit_seconds=2.0,
        memory_limit_mb=256,
        is_active=is_active,
    )
    db.add(q)
    db.flush()
    db.add(CodingQuestionSkill(coding_question_id=q.id, skill_id=skill_id, weight=1.0))
    db.commit()
    db.refresh(q)
    return q


class MockExecutionProvider(CodeExecutionProvider):
    def __init__(self, batch_result: ExecutionBatchResult = None, raise_err: Exception = None):
        self.batch_result = batch_result
        self.raise_err = raise_err
        self.last_test_cases = None

    def get_available_languages(self):
        return {"python": True, "cpp": True, "java": True}

    def execute(self, language, source_code, test_cases, time_limit_seconds=2.0, memory_limit_mb=256):
        self.last_test_cases = test_cases
        if self.raise_err:
            raise self.raise_err
        if self.batch_result:
            return self.batch_result
        outcomes = [
            TestCaseOutcome(
                case_index=tc.case_index,
                passed=True,
                status=STATUS_ACCEPTED,
                actual_output=tc.expected_output,
                stderr="",
                execution_time_ms=15,
            )
            for tc in test_cases
        ]
        return ExecutionBatchResult(
            status=STATUS_ACCEPTED,
            passed_tests=len(test_cases),
            failed_tests=0,
            total_tests=len(test_cases),
            execution_time_ms=15,
            outcomes=outcomes,
        )


# ---------------------------------------------------------------------------
# Unit & API Tests (1 - 23)
# ---------------------------------------------------------------------------

def test_01_coding_question_listing_and_filters(client, db):
    s = _create_skill(db, "Arrays")
    _create_coding_question(db, s.id, difficulty="easy")
    _create_coding_question(db, s.id, difficulty="hard")

    res_all = client.get("/api/coding/questions")
    assert res_all.status_code == 200
    assert len(res_all.json()) == 2

    res_easy = client.get("/api/coding/questions", params={"difficulty": "easy"})
    assert res_easy.status_code == 200
    assert len(res_easy.json()) == 1
    assert res_easy.json()[0]["difficulty"] == "easy"


def test_02_inactive_question_visibility(client, db):
    s = _create_skill(db)
    q_inactive = _create_coding_question(db, s.id, is_active=False)

    res_list = client.get("/api/coding/questions")
    assert res_list.status_code == 200
    assert len(res_list.json()) == 0

    res_detail = client.get(f"/api/coding/questions/{q_inactive.id}")
    assert res_detail.status_code == 404


def test_03_hidden_test_protection(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    # Question detail must not expose hidden_test_cases
    res_q = client.get(f"/api/coding/questions/{q.id}")
    assert res_q.status_code == 200
    body_text = res_q.text
    assert "hidden_test_cases" not in body_text
    assert "10 20" not in body_text

    # Submit response must not expose hidden test inputs/outputs
    mock_provider = MockExecutionProvider()
    with patch("app.services.coding_service.get_default_execution_provider", return_value=mock_provider):
        res_sub = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(5)", "idempotency_key": uuid.uuid4().hex},
        )
    assert res_sub.status_code == 201
    assert "10 20" not in res_sub.text
    assert "hidden_test_cases" not in res_sub.text


def test_04_sample_execution_only_uses_sample_tests(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    mock_provider = MockExecutionProvider()
    with patch("app.services.coding_service.get_default_execution_provider", return_value=mock_provider):
        res = client.post(
            "/api/coding/run",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(5)"},
        )
    assert res.status_code == 200
    data = res.json()
    assert data["total_tests"] == 1  # Only 1 sample test, NOT 2 hidden tests
    assert len(mock_provider.last_test_cases) == 1


def test_05_accepted_solution(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    mock_provider = MockExecutionProvider()
    with patch("app.services.coding_service.get_default_execution_provider", return_value=mock_provider):
        res = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(sum(map(int, input().split())))", "idempotency_key": uuid.uuid4().hex},
        )
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == STATUS_ACCEPTED
    assert data["passed_tests"] == 3
    assert data["failed_tests"] == 0
    assert data["total_tests"] == 3


def test_06_wrong_answer(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    batch = ExecutionBatchResult(
        status=STATUS_WRONG_ANSWER, passed_tests=1, failed_tests=2, total_tests=3, execution_time_ms=20
    )
    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider(batch)):
        res = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(0)", "idempotency_key": uuid.uuid4().hex},
        )
    assert res.status_code == 201
    assert res.json()["status"] == STATUS_WRONG_ANSWER
    assert res.json()["passed_tests"] == 1


def test_07_compilation_error(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    batch = ExecutionBatchResult(
        status=STATUS_COMPILATION_ERROR,
        passed_tests=0,
        failed_tests=0,
        total_tests=0,
        execution_time_ms=0,
        compile_output="error: expected ';'",
    )
    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider(batch)):
        res = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "cpp", "source_code": "int main() { return 0 }", "idempotency_key": uuid.uuid4().hex},
        )
    assert res.status_code == 201
    assert res.json()["status"] == STATUS_COMPILATION_ERROR
    assert "expected ';'" in res.json()["compile_output"]


def test_08_runtime_error(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    batch = ExecutionBatchResult(
        status=STATUS_RUNTIME_ERROR,
        passed_tests=0,
        failed_tests=3,
        total_tests=3,
        execution_time_ms=10,
        runtime_output="ZeroDivisionError: division by zero",
    )
    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider(batch)):
        res = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(1/0)", "idempotency_key": uuid.uuid4().hex},
        )
    assert res.status_code == 201
    assert res.json()["status"] == STATUS_RUNTIME_ERROR


def test_09_time_limit_exceeded(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    batch = ExecutionBatchResult(
        status=STATUS_TIME_LIMIT_EXCEEDED,
        passed_tests=0,
        failed_tests=3,
        total_tests=3,
        execution_time_ms=2000,
        runtime_output="Time limit exceeded.",
    )
    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider(batch)):
        res = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "while True: pass", "idempotency_key": uuid.uuid4().hex},
        )
    assert res.status_code == 201
    assert res.json()["status"] == STATUS_TIME_LIMIT_EXCEEDED


def test_10_memory_limit_exceeded(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    batch = ExecutionBatchResult(
        status=STATUS_MEMORY_LIMIT_EXCEEDED,
        passed_tests=0,
        failed_tests=3,
        total_tests=3,
        execution_time_ms=50,
        runtime_output="Memory limit exceeded.",
    )
    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider(batch)):
        res = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "a = [0]*(10**9)", "idempotency_key": uuid.uuid4().hex},
        )
    assert res.status_code == 201
    assert res.json()["status"] == STATUS_MEMORY_LIMIT_EXCEEDED


def test_11_output_size_limit_truncation():
    oversized = "A" * (MAX_OUTPUT_BYTES + 5000)
    truncated = _truncate_output(oversized)
    assert len(truncated.encode("utf-8")) < len(oversized.encode("utf-8"))
    assert "truncated" in truncated


def test_12_unsupported_language_rejected(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    res = client.post(
        "/api/coding/run",
        params={"user_id": u.id},
        json={"question_id": q.id, "language": "ruby", "source_code": "puts 1"},
    )
    assert res.status_code == 400
    assert "Unsupported" in res.json()["detail"]


def test_13_malformed_empty_source_code_rejected(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    res = client.post(
        "/api/coding/run",
        params={"user_id": u.id},
        json={"question_id": q.id, "language": "python", "source_code": "   \n  "},
    )
    assert res.status_code == 400


def test_14_source_code_size_limit(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    huge_code = "x = 1\n" * 15000  # > 64 KB
    res = client.post(
        "/api/coding/submit",
        params={"user_id": u.id},
        json={"question_id": q.id, "language": "python", "source_code": huge_code, "idempotency_key": uuid.uuid4().hex},
    )
    assert res.status_code == 422


def test_15_sandbox_unavailable_returns_503(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    mock_provider = MockExecutionProvider(raise_err=SandboxUnavailableError("Docker daemon offline"))
    with patch("app.services.coding_service.get_default_execution_provider", return_value=mock_provider):
        res = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(5)", "idempotency_key": uuid.uuid4().hex},
        )
    assert res.status_code == 503
    assert "Docker daemon offline" in res.json()["detail"]


def test_16_no_host_execution_fallback():
    provider = DockerSandboxExecutionProvider()
    with patch("subprocess.run", side_effect=FileNotFoundError("docker not found")):
        with pytest.raises(SandboxUnavailableError):
            provider.execute("python", "print(1)", [TestCaseSpec(0, "", "1")])


def test_17_submission_persistence_and_18_history(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider()):
        r1 = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(1)", "idempotency_key": uuid.uuid4().hex},
        )
    assert r1.status_code == 201

    hist = client.get("/api/coding/submissions/history", params={"user_id": u.id})
    assert hist.status_code == 200
    items = hist.json()
    assert len(items) == 1
    assert items[0]["coding_question_id"] == q.id
    assert items[0]["status"] == STATUS_ACCEPTED


def test_19_submission_ownership_validation(client, db):
    u1 = _create_user(db, "Owner")
    u2 = _create_user(db, "Other")
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider()):
        r1 = client.post(
            "/api/coding/submit",
            params={"user_id": u1.id},
            json={"question_id": q.id, "language": "python", "source_code": "secret_code = 42", "idempotency_key": uuid.uuid4().hex},
        )
    sub_id = r1.json()["id"]

    # Owner can view
    assert client.get(f"/api/coding/submissions/{sub_id}", params={"user_id": u1.id}).status_code == 200
    # Other user receives 403 Forbidden
    assert client.get(f"/api/coding/submissions/{sub_id}", params={"user_id": u2.id}).status_code == 403


def test_20_duplicate_evidence_processing_prevention(db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider()):
        sub = coding_service.submit_coding_solution(db, u.id, q.id, "python", "print(1)", idempotency_key=uuid.uuid4().hex)

    state = db.query(SkillState).filter(SkillState.user_id == u.id, SkillState.skill_id == s.id).first()
    alpha_after_first = float(state.alpha)
    assert alpha_after_first == 3.0  # prior 2.0 + 1.0

    # Calling apply_coding_submission_to_skill_twin again must be a no-op
    coding_service.apply_coding_submission_to_skill_twin(db, sub)
    db.commit()
    db.refresh(state)
    assert float(state.alpha) == 3.0


def test_21_skill_twin_update_eligibility_correct_and_incorrect(db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    # 1 ACCEPTED -> alpha += 1 (2 -> 3)
    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider()):
        coding_service.submit_coding_solution(db, u.id, q.id, "python", "print(1)", idempotency_key=uuid.uuid4().hex)

    state = db.query(SkillState).filter(SkillState.user_id == u.id, SkillState.skill_id == s.id).first()
    assert float(state.alpha) == 3.0
    assert float(state.beta) == 2.0

    # 1 WRONG_ANSWER -> beta += 1 (2 -> 3)
    wa_batch = ExecutionBatchResult(status=STATUS_WRONG_ANSWER, passed_tests=0, failed_tests=3, total_tests=3, execution_time_ms=10)
    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider(wa_batch)):
        coding_service.submit_coding_solution(db, u.id, q.id, "python", "print(0)", idempotency_key=uuid.uuid4().hex)

    db.refresh(state)
    assert float(state.alpha) == 3.0
    assert float(state.beta) == 3.0


def test_22_sample_run_does_not_update_skill_twin(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider()):
        res = client.post(
            "/api/coding/run",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(5)"},
        )
    assert res.status_code == 200
    state = db.query(SkillState).filter(SkillState.user_id == u.id, SkillState.skill_id == s.id).first()
    assert state is None  # No SkillState created or updated from sample Run


def test_23_infra_and_compilation_errors_do_not_penalize_student(db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    comp_batch = ExecutionBatchResult(status=STATUS_COMPILATION_ERROR, passed_tests=0, failed_tests=0, total_tests=0, execution_time_ms=0, compile_output="err")
    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider(comp_batch)):
        sub_comp = coding_service.submit_coding_solution(db, u.id, q.id, "cpp", "bad code", idempotency_key=uuid.uuid4().hex)
    assert sub_comp.skill_twin_eligible is False

    infra_batch = ExecutionBatchResult(status=STATUS_INTERNAL_ERROR, passed_tests=0, failed_tests=0, total_tests=0, execution_time_ms=0)
    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider(infra_batch)):
        sub_infra = coding_service.submit_coding_solution(db, u.id, q.id, "python", "print(1)", idempotency_key=uuid.uuid4().hex)
    assert sub_infra.skill_twin_eligible is False

    state = db.query(SkillState).filter(SkillState.user_id == u.id, SkillState.skill_id == s.id).first()
    assert state is None


# ---------------------------------------------------------------------------
# Live Docker Sandbox Integration Tests (Run when Docker is available)
# ---------------------------------------------------------------------------

def _docker_ready(lang: str) -> bool:
    provider = DockerSandboxExecutionProvider()
    return provider.get_available_languages().get(lang, False)


@pytest.mark.skipif(not _docker_ready("python"), reason="Docker Python sandbox image not available")
def test_24_live_docker_sandbox_python_cpp_java_and_isolation():
    provider = DockerSandboxExecutionProvider()
    tcs = [TestCaseSpec(0, "4 5\n", "9")]

    # Python ACCEPTED
    py_res = provider.execute("python", "a,b=map(int,input().split());print(a+b)", tcs)
    assert py_res.status == STATUS_ACCEPTED
    assert py_res.passed_tests == 1

    # Python TLE
    tle_res = provider.execute("python", "while True: pass", tcs, time_limit_seconds=1.0)
    assert tle_res.status == STATUS_TIME_LIMIT_EXCEEDED

    # Python Network Isolation (--network=none)
    net_res = provider.execute(
        "python",
        "import socket\ns = socket.socket()\ns.settimeout(1)\ns.connect(('1.1.1.1', 80))",
        tcs,
        time_limit_seconds=2.0,
    )
    assert net_res.status == STATUS_RUNTIME_ERROR

    # C++ ACCEPTED (if image present)
    if _docker_ready("cpp"):
        cpp_res = provider.execute(
            "cpp",
            "#include <iostream>\nint main(){int a,b;std::cin>>a>>b;std::cout<<a+b;return 0;}",
            tcs,
        )
        assert cpp_res.status == STATUS_ACCEPTED

    # Java ACCEPTED (if image present)
    if _docker_ready("java"):
        java_res = provider.execute(
            "java",
            "import java.util.*;public class Main{public static void main(String[]a){Scanner s=new Scanner(System.in);System.out.println(s.nextInt()+s.nextInt());}}",
            tcs,
        )
        assert java_res.status == STATUS_ACCEPTED


def test_25_runtime_tle_mle_excluded_from_skill_twin(db):
    """Audit Test: RUNTIME_ERROR, TLE, and MLE are stored in coding history but do NOT penalize Bayesian alpha/beta."""
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    for status_code in (STATUS_RUNTIME_ERROR, STATUS_TIME_LIMIT_EXCEEDED, STATUS_MEMORY_LIMIT_EXCEEDED):
        batch = ExecutionBatchResult(
            status=status_code, passed_tests=0, failed_tests=3, total_tests=3, execution_time_ms=100
        )
        with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider(batch)):
            sub = coding_service.submit_coding_solution(db, u.id, q.id, "python", "print(1)", idempotency_key=uuid.uuid4().hex)
        assert sub.status == status_code
        assert sub.skill_twin_eligible is False
        assert sub.skill_twin_processed is True

    state = db.query(SkillState).filter(SkillState.user_id == u.id, SkillState.skill_id == s.id).first()
    assert state is None


def test_26_multi_skill_question_attributes_only_primary_skill(db):
    """Audit Test: A multi-skill problem attributes Bayesian evidence only to its primary (highest-weight) skill."""
    u = _create_user(db)
    s_primary = _create_skill(db, "PrimarySkill")
    s_secondary = _create_skill(db, "SecondarySkill")

    q = _create_coding_question(db, s_primary.id)
    db.add(CodingQuestionSkill(coding_question_id=q.id, skill_id=s_secondary.id, weight=0.5))
    db.commit()

    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider()):
        sub = coding_service.submit_coding_solution(db, u.id, q.id, "python", "print(1)", idempotency_key=uuid.uuid4().hex)

    assert sub.skill_twin_eligible is True
    assert sub.evaluation_metadata.get("skill_twin_attributed_skill_id") == s_primary.id

    st_primary = db.query(SkillState).filter(SkillState.user_id == u.id, SkillState.skill_id == s_primary.id).first()
    st_secondary = db.query(SkillState).filter(SkillState.user_id == u.id, SkillState.skill_id == s_secondary.id).first()
    assert st_primary is not None and float(st_primary.alpha) == 3.0
    assert st_secondary is None


def test_27_container_cleanup_on_unexpected_exception():
    """Audit Test: Container cleanup is guaranteed even when an unexpected exception occurs during execution."""
    provider = DockerSandboxExecutionProvider()
    with patch.object(provider, "_force_remove_container") as mock_rm:
        with patch("subprocess.run", side_effect=OSError("unexpected host error")):
            with pytest.raises(OSError):
                provider._run_single_test_case(
                    lang="python",
                    image="python:3.12-alpine",
                    src_dir="/tmp/src",
                    work_dir="/tmp/work",
                    tc=TestCaseSpec(0, "", "1"),
                    time_limit_seconds=2.0,
                    memory_limit_mb=256,
                )
        mock_rm.assert_called_once()


# ---------------------------------------------------------------------------
# Idempotency & Concurrency Tests (28 - 34)
# ---------------------------------------------------------------------------

def test_28_idempotency_first_submission_creates_one_record(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)
    key = uuid.uuid4().hex

    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider()):
        res = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(1)", "idempotency_key": key},
        )
    assert res.status_code == 201
    assert res.json()["idempotency_key"] == key
    assert db.query(CodingSubmission).filter(CodingSubmission.user_id == u.id).count() == 1


def test_29_idempotency_same_key_returns_same_submission_without_reexec_or_double_skill_twin(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)
    key = uuid.uuid4().hex

    exec_count = 0
    mock_provider = MockExecutionProvider()
    orig_exec = mock_provider.execute

    def counting_exec(*args, **kwargs):
        nonlocal exec_count
        exec_count += 1
        return orig_exec(*args, **kwargs)

    mock_provider.execute = counting_exec

    with patch("app.services.coding_service.get_default_execution_provider", return_value=mock_provider):
        r1 = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(1)", "idempotency_key": key},
        )
        r2 = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(1)", "idempotency_key": key},
        )

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]
    assert exec_count == 1  # Code executed ONLY once
    assert db.query(CodingSubmission).filter(CodingSubmission.user_id == u.id).count() == 1

    state = db.query(SkillState).filter(SkillState.user_id == u.id, SkillState.skill_id == s.id).first()
    assert float(state.alpha) == 3.0  # Incremented ONLY once


def test_30_different_idempotency_key_creates_new_attempt(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider()):
        r1 = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(1)", "idempotency_key": uuid.uuid4().hex},
        )
        r2 = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(1)", "idempotency_key": uuid.uuid4().hex},
        )

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] != r2.json()["id"]
    assert db.query(CodingSubmission).filter(CodingSubmission.user_id == u.id).count() == 2


def test_31_idempotency_key_scoped_per_user(client, db):
    u1 = _create_user(db, "Alice")
    u2 = _create_user(db, "Bob")
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)
    shared_key = uuid.uuid4().hex

    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider()):
        r1 = client.post(
            "/api/coding/submit",
            params={"user_id": u1.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(1)", "idempotency_key": shared_key},
        )
        r2 = client.post(
            "/api/coding/submit",
            params={"user_id": u2.id},
            json={"question_id": q.id, "language": "python", "source_code": "print(2)", "idempotency_key": shared_key},
        )

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] != r2.json()["id"]
    assert r1.json()["user_id"] == u1.id
    assert r2.json()["user_id"] == u2.id
    assert r2.json()["source_code"] == "print(2)"


def test_32_malformed_or_missing_idempotency_key_rejected(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)

    # Missing key
    r_missing = client.post(
        "/api/coding/submit",
        params={"user_id": u.id},
        json={"question_id": q.id, "language": "python", "source_code": "print(1)"},
    )
    assert r_missing.status_code == 422

    # Too short / invalid chars
    r_bad = client.post(
        "/api/coding/submit",
        params={"user_id": u.id},
        json={"question_id": q.id, "language": "python", "source_code": "print(1)", "idempotency_key": "bad key!"},
    )
    assert r_bad.status_code == 422


def test_33_db_uniqueness_constraint_enforced(db):
    from sqlalchemy.exc import IntegrityError
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)
    key = uuid.uuid4().hex

    s1 = CodingSubmission(
        user_id=u.id, coding_question_id=q.id, idempotency_key=key,
        language="python", source_code="print(1)", status=STATUS_ACCEPTED,
    )
    s2 = CodingSubmission(
        user_id=u.id, coding_question_id=q.id, idempotency_key=key,
        language="python", source_code="print(1)", status=STATUS_ACCEPTED,
    )
    db.add(s1)
    db.commit()
    db.add(s2)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_34_concurrent_identical_submissions_against_postgres(pg_db, pg_session_factory):
    """
    Real concurrency test against isolated PostgreSQL test DB using ThreadPoolExecutor:
    4 simultaneous threads submit with the exact same (user_id, idempotency_key).
    Verifies:
      - Executor is invoked EXACTLY ONCE (not 4 times).
      - Only 1 submission record exists.
      - Only 1 Skill Twin update occurs.
      - Concurrent callers receive either PENDING or ACCEPTED and can poll the same final ACCEPTED result.
    """
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    s = _create_skill(pg_db, f"ConcurrencySkill_{uuid.uuid4().hex[:6]}")
    q = _create_coding_question(pg_db, s.id)
    u = User(name="ConcTestUser", email=f"conc_{uuid.uuid4().hex[:8]}@test.com")
    pg_db.add(u)
    pg_db.commit()
    pg_db.refresh(u)
    user_id = u.id

    primary_skill_id = s.id
    key = uuid.uuid4().hex

    exec_lock = threading.Lock()
    exec_count = 0

    class SlowCountingProvider(MockExecutionProvider):
        def execute(self, language, source_code, test_cases, time_limit_seconds=2.0, memory_limit_mb=256):
            nonlocal exec_count
            with exec_lock:
                exec_count += 1
            # Hold execution open for 250ms so concurrent threads genuinely overlap
            time.sleep(0.25)
            return super().execute(language, source_code, test_cases, time_limit_seconds, memory_limit_mb)

    barrier = threading.Barrier(4)

    def worker(_idx: int):
        t_db = pg_session_factory()
        try:
            barrier.wait(timeout=5)
            sub = coding_service.submit_coding_solution(
                db=t_db,
                user_id=user_id,
                question_id=q.id,
                language="python",
                source_code="print(1)",
                idempotency_key=key,
                provider=SlowCountingProvider(),
            )
            return sub.id, sub.status
        finally:
            t_db.close()

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(worker, range(4)))

    ids = [r[0] for r in results]
    statuses = [r[1] for r in results]

    assert len(set(ids)) == 1
    assert exec_count == 1  # Executor invoked EXACTLY ONCE across 4 concurrent requests
    assert "ACCEPTED" in statuses
    assert all(st in ("PENDING", "ACCEPTED") for st in statuses)
    assert pg_db.query(CodingSubmission).filter(CodingSubmission.user_id == user_id).count() == 1

    # All callers can retrieve the exact same final ACCEPTED result
    final_detail = coding_service.get_submission_detail(pg_db, ids[0], user_id)
    assert final_detail.status == STATUS_ACCEPTED

    st = (
        pg_db.query(SkillState)
        .filter(SkillState.user_id == user_id, SkillState.skill_id == primary_skill_id)
        .first()
    )
    assert st is not None
    assert float(st.alpha) == 3.0  # Incremented exactly once


def test_35_same_key_with_different_code_language_or_question_returns_409(client, db):
    u = _create_user(db)
    s = _create_skill(db)
    q1 = _create_coding_question(db, s.id)
    q2 = _create_coding_question(db, s.id)
    key = uuid.uuid4().hex

    with patch("app.services.coding_service.get_default_execution_provider", return_value=MockExecutionProvider()):
        r1 = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q1.id, "language": "python", "source_code": "print(1)", "idempotency_key": key},
        )
        assert r1.status_code == 201

        # Different source code -> 409 Conflict
        r_diff_code = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q1.id, "language": "python", "source_code": "print(2)", "idempotency_key": key},
        )
        assert r_diff_code.status_code == 409

        # Different language -> 409 Conflict
        r_diff_lang = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q1.id, "language": "cpp", "source_code": "print(1)", "idempotency_key": key},
        )
        assert r_diff_lang.status_code == 409

        # Different question -> 409 Conflict
        r_diff_q = client.post(
            "/api/coding/submit",
            params={"user_id": u.id},
            json={"question_id": q2.id, "language": "python", "source_code": "print(1)", "idempotency_key": key},
        )
        assert r_diff_q.status_code == 409


def test_36_execution_exception_does_not_leave_permanently_pending(db):
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)
    key = uuid.uuid4().hex

    failing_provider = MockExecutionProvider(raise_err=RuntimeError("unexpected sandbox crash"))
    with pytest.raises(RuntimeError):
        coding_service.submit_coding_solution(
            db, u.id, q.id, "python", "print(1)", idempotency_key=key, provider=failing_provider
        )

    sub = (
        db.query(CodingSubmission)
        .filter(CodingSubmission.user_id == u.id, CodingSubmission.idempotency_key == key)
        .first()
    )
    assert sub is not None
    assert sub.status == STATUS_INTERNAL_ERROR
    assert sub.skill_twin_eligible is False
    assert db.query(SkillState).filter(SkillState.user_id == u.id, SkillState.skill_id == s.id).first() is None


def test_37_stale_pending_recovery_without_reexecution(db):
    from datetime import datetime, timezone, timedelta
    u = _create_user(db)
    s = _create_skill(db)
    q = _create_coding_question(db, s.id)
    key = uuid.uuid4().hex

    old_time = datetime.now(timezone.utc) - timedelta(seconds=coding_service.STALE_PENDING_TIMEOUT_SECONDS + 30)
    stale_sub = CodingSubmission(
        user_id=u.id,
        coding_question_id=q.id,
        idempotency_key=key,
        request_fingerprint=coding_service._compute_request_fingerprint(q.id, "python", "print(1)"),
        language="python",
        source_code="print(1)",
        status="PENDING",
        submitted_at=old_time,
    )
    db.add(stale_sub)
    db.commit()

    detail = coding_service.get_submission_detail(db, stale_sub.id, u.id)
    assert detail.status == STATUS_INTERNAL_ERROR
    assert detail.skill_twin_eligible is False


def test_38_postgres_list_coding_questions_with_json_columns_and_skill_filter(pg_client, pg_db):
    """Regression test: PostgreSQL listing must not fail with DISTINCT across JSON columns."""
    s1 = _create_skill(pg_db, "PG_Arrays")
    s2 = _create_skill(pg_db, "PG_Graphs")
    q1 = _create_coding_question(pg_db, s1.id, difficulty="easy")
    q2 = _create_coding_question(pg_db, s2.id, difficulty="medium")
    pg_db.add(CodingQuestionSkill(coding_question_id=q1.id, skill_id=s2.id, weight=0.5))
    pg_db.commit()

    # Unfiltered listing on PostgreSQL
    res_all = pg_client.get("/api/coding/questions")
    assert res_all.status_code == 200
    all_ids = [item["id"] for item in res_all.json()]
    assert all_ids == [q1.id, q2.id]

    # Skill-filtered listing on PostgreSQL (matches both q1 and q2 via s2, no duplicates)
    res_s2 = pg_client.get("/api/coding/questions", params={"skill_id": s2.id})
    assert res_s2.status_code == 200
    s2_ids = [item["id"] for item in res_s2.json()]
    assert s2_ids == [q1.id, q2.id]

    # Skill + difficulty filtered listing on PostgreSQL
    res_s1_easy = pg_client.get(
        "/api/coding/questions", params={"skill_id": s1.id, "difficulty": "easy"}
    )
    assert res_s1_easy.status_code == 200
    assert [item["id"] for item in res_s1_easy.json()] == [q1.id]

    # Detail endpoint on PostgreSQL
    res_detail = pg_client.get(f"/api/coding/questions/{q1.id}")
    assert res_detail.status_code == 200
    assert res_detail.json()["id"] == q1.id

