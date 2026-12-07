"""
app/services/code_execution_adapter.py  —  Phase 13

Isolated Code Execution Adapter.

SECURITY GUARANTEES:
  1. Never executes user code in the FastAPI process.
  2. Never uses Python eval() or exec().
  3. Never falls back to unrestricted host subprocess execution.
  4. Executes every submission in ephemeral Docker containers with:
       - --network=none (no network access)
       - --user=65534:65534 (non-root nobody user)
       - --cap-drop=ALL & --security-opt=no-new-privileges:true
       - --read-only root filesystem + bounded tmpfs
       - --memory & --memory-swap hard limits
       - --cpus=1.0 CPU limit
       - --pids-limit=64 (fork-bomb protection)
       - Wall-clock timeout + forced `docker rm -f` cleanup
       - Output-size truncation (64 KB max)
       - Hidden test inputs piped via stdin only; expected outputs NEVER enter the container.
"""

from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional


MAX_OUTPUT_BYTES = 65536  # 64 KB cap per stream
COMPILE_TIMEOUT_SECONDS = 15.0

DOCKER_IMAGES: Dict[str, str] = {
    "python": "python:3.12-alpine",
    "cpp": "frolvlad/alpine-gxx:latest",
    "java": "eclipse-temurin:21-jdk-alpine",
}


class SandboxUnavailableError(RuntimeError):
    """Raised when the isolated execution sandbox (Docker) is unavailable."""


class UnsupportedLanguageError(ValueError):
    """Raised when the requested programming language is not supported or unavailable."""


@dataclass
class TestCaseSpec:
    case_index: int
    input_data: str
    expected_output: str


@dataclass
class TestCaseOutcome:
    case_index: int
    passed: bool
    status: str  # ACCEPTED | WRONG_ANSWER | RUNTIME_ERROR | TIME_LIMIT_EXCEEDED | MEMORY_LIMIT_EXCEEDED
    actual_output: str
    stderr: str
    execution_time_ms: int


@dataclass
class ExecutionBatchResult:
    status: str  # ACCEPTED | WRONG_ANSWER | COMPILATION_ERROR | RUNTIME_ERROR | TIME_LIMIT_EXCEEDED | MEMORY_LIMIT_EXCEEDED | INTERNAL_ERROR
    passed_tests: int
    failed_tests: int
    total_tests: int
    execution_time_ms: int
    memory_used_kb: Optional[int] = None
    compile_output: Optional[str] = None
    runtime_output: Optional[str] = None
    outcomes: List[TestCaseOutcome] = field(default_factory=list)


def normalize_output(text: str) -> str:
    """
    Documented output normalization policy:
      1. Convert CRLF (\\r\\n) to LF (\\n).
      2. Strip trailing whitespace from each line.
      3. Strip trailing newlines at the end of the full output.
    """
    if not text:
        return ""
    lines = text.replace("\r\n", "\n").split("\n")
    stripped_lines = [line.rstrip() for line in lines]
    return "\n".join(stripped_lines).rstrip("\n")


def _truncate_output(raw: str, limit: int = MAX_OUTPUT_BYTES) -> str:
    if not raw:
        return ""
    encoded = raw.encode("utf-8", errors="replace")
    if len(encoded) <= limit:
        return raw
    truncated = encoded[:limit].decode("utf-8", errors="replace")
    return truncated + "\n... [output truncated: exceeded 64 KB limit]"


def _sanitize_stderr(stderr: str) -> str:
    """Strip internal container mount paths so internals aren't leaked."""
    if not stderr:
        return ""
    cleaned = stderr.replace("/src/", "").replace("/work/", "")
    return _truncate_output(cleaned, MAX_OUTPUT_BYTES)


class CodeExecutionProvider(ABC):
    """Abstract execution provider interface so sandbox backend is swappable."""

    @abstractmethod
    def get_available_languages(self) -> Dict[str, bool]:
        """Return mapping of language -> whether it is currently executable."""

    @abstractmethod
    def execute(
        self,
        language: str,
        source_code: str,
        test_cases: List[TestCaseSpec],
        time_limit_seconds: float = 2.0,
        memory_limit_mb: int = 256,
    ) -> ExecutionBatchResult:
        """Execute source_code against test_cases in an isolated environment."""


class DockerSandboxExecutionProvider(CodeExecutionProvider):
    """
    Executes user code inside ephemeral, unprivileged, network-disabled Docker containers.
    Never falls back to host execution.
    """

    def __init__(self, images: Optional[Dict[str, str]] = None):
        self.images = images or dict(DOCKER_IMAGES)

    def _check_docker_daemon(self) -> None:
        try:
            res = subprocess.run(
                ["docker", "info", "--format", "{{.ServerVersion}}"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if res.returncode != 0:
                raise SandboxUnavailableError(
                    "Docker sandbox daemon is not running or inaccessible."
                )
        except FileNotFoundError as exc:
            raise SandboxUnavailableError(
                "Docker CLI is not installed on the backend host."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise SandboxUnavailableError(
                "Docker sandbox daemon timed out during health check."
            ) from exc

    def _is_image_present(self, image: str) -> bool:
        try:
            res = subprocess.run(
                ["docker", "image", "inspect", image],
                capture_output=True,
                text=True,
                timeout=5,
            )
            return res.returncode == 0
        except Exception:
            return False

    def get_available_languages(self) -> Dict[str, bool]:
        try:
            self._check_docker_daemon()
        except SandboxUnavailableError:
            return {lang: False for lang in self.images}

        return {lang: self._is_image_present(img) for lang, img in self.images.items()}

    def _force_remove_container(self, container_name: str) -> None:
        try:
            subprocess.run(
                ["docker", "rm", "-f", container_name],
                capture_output=True,
                timeout=5,
            )
        except Exception:
            pass

    def _base_docker_args(
        self,
        container_name: str,
        memory_limit_mb: int,
        pids_limit: int = 64,
    ) -> List[str]:
        return [
            "docker", "run",
            "--rm",
            "-i",
            "--name", container_name,
            "--network=none",
            "--user=65534:65534",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            f"--pids-limit={pids_limit}",
            f"--memory={memory_limit_mb}m",
            f"--memory-swap={memory_limit_mb}m",
            "--cpus=1.0",
            "--read-only",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        ]

    def execute(
        self,
        language: str,
        source_code: str,
        test_cases: List[TestCaseSpec],
        time_limit_seconds: float = 2.0,
        memory_limit_mb: int = 256,
    ) -> ExecutionBatchResult:
        lang = language.lower().strip()
        if lang not in self.images:
            raise UnsupportedLanguageError(f"Unsupported language: {language}")

        self._check_docker_daemon()
        image = self.images[lang]
        if not self._is_image_present(image):
            raise SandboxUnavailableError(
                f"Sandbox image '{image}' for language '{lang}' is not available locally."
            )

        src_dir = tempfile.mkdtemp(prefix="skilltwin_src_")
        work_dir = tempfile.mkdtemp(prefix="skilltwin_work_")
        try:
            # Ensure work_dir is writable by non-root container user (65534)
            os.chmod(src_dir, 0o755)
            os.chmod(work_dir, 0o777)

            compile_output: Optional[str] = None
            if lang == "python":
                src_file = os.path.join(src_dir, "solution.py")
                with open(src_file, "w", encoding="utf-8") as f:
                    f.write(source_code)
            elif lang == "cpp":
                src_file = os.path.join(src_dir, "solution.cpp")
                with open(src_file, "w", encoding="utf-8") as f:
                    f.write(source_code)
                compile_res = self._compile_in_sandbox(
                    image=image,
                    src_dir=src_dir,
                    work_dir=work_dir,
                    compile_cmd=["g++", "-O2", "-std=c++17", "/src/solution.cpp", "-o", "/work/solution"],
                    memory_limit_mb=max(memory_limit_mb, 512),
                )
                if compile_res is not None:
                    return compile_res
            elif lang == "java":
                src_file = os.path.join(src_dir, "Main.java")
                with open(src_file, "w", encoding="utf-8") as f:
                    f.write(source_code)
                compile_res = self._compile_in_sandbox(
                    image=image,
                    src_dir=src_dir,
                    work_dir=work_dir,
                    compile_cmd=["javac", "-d", "/work", "/src/Main.java"],
                    memory_limit_mb=max(memory_limit_mb, 512),
                )
                if compile_res is not None:
                    return compile_res

            # Execute each test case with stdin piped from host
            outcomes: List[TestCaseOutcome] = []
            passed_count = 0
            max_time_ms = 0
            overall_status = "ACCEPTED"
            first_runtime_error: Optional[str] = None

            for tc in test_cases:
                outcome = self._run_single_test_case(
                    lang=lang,
                    image=image,
                    src_dir=src_dir,
                    work_dir=work_dir,
                    tc=tc,
                    time_limit_seconds=time_limit_seconds,
                    memory_limit_mb=memory_limit_mb,
                )
                outcomes.append(outcome)
                max_time_ms = max(max_time_ms, outcome.execution_time_ms)
                if outcome.passed:
                    passed_count += 1
                else:
                    if overall_status == "ACCEPTED":
                        overall_status = outcome.status
                    if outcome.stderr and first_runtime_error is None:
                        first_runtime_error = outcome.stderr

            failed_count = len(test_cases) - passed_count
            return ExecutionBatchResult(
                status=overall_status,
                passed_tests=passed_count,
                failed_tests=failed_count,
                total_tests=len(test_cases),
                execution_time_ms=max_time_ms,
                memory_used_kb=None,  # Not reliably exposed by ephemeral `docker run --rm`
                compile_output=compile_output,
                runtime_output=first_runtime_error,
                outcomes=outcomes,
            )
        finally:
            shutil.rmtree(src_dir, ignore_errors=True)
            shutil.rmtree(work_dir, ignore_errors=True)

    def _compile_in_sandbox(
        self,
        image: str,
        src_dir: str,
        work_dir: str,
        compile_cmd: List[str],
        memory_limit_mb: int,
    ) -> Optional[ExecutionBatchResult]:
        cid = f"st_compile_{uuid.uuid4().hex[:12]}"
        cmd = self._base_docker_args(cid, memory_limit_mb=memory_limit_mb, pids_limit=64)
        cmd += [
            "-v", f"{src_dir}:/src:ro",
            "-v", f"{work_dir}:/work:rw",
            image,
        ] + compile_cmd

        try:
            res = subprocess.run(
                cmd,
                input="",
                capture_output=True,
                text=True,
                timeout=COMPILE_TIMEOUT_SECONDS,
            )
            if res.returncode != 0:
                err_msg = _sanitize_stderr(res.stderr or res.stdout or "Compilation failed.")
                return ExecutionBatchResult(
                    status="COMPILATION_ERROR",
                    passed_tests=0,
                    failed_tests=0,
                    total_tests=0,
                    execution_time_ms=0,
                    compile_output=err_msg,
                )
            return None
        except subprocess.TimeoutExpired:
            self._force_remove_container(cid)
            return ExecutionBatchResult(
                status="COMPILATION_ERROR",
                passed_tests=0,
                failed_tests=0,
                total_tests=0,
                execution_time_ms=int(COMPILE_TIMEOUT_SECONDS * 1000),
                compile_output="Compilation timed out.",
            )
        except Exception:
            self._force_remove_container(cid)
            raise

    def _run_single_test_case(
        self,
        lang: str,
        image: str,
        src_dir: str,
        work_dir: str,
        tc: TestCaseSpec,
        time_limit_seconds: float,
        memory_limit_mb: int,
    ) -> TestCaseOutcome:
        cid = f"st_run_{uuid.uuid4().hex[:12]}"
        timeout_secs = max(1, int(math.ceil(time_limit_seconds)))
        outer_timeout = time_limit_seconds + 10.0

        # Use BusyBox `timeout` inside container so container boot time does not trigger false TLE
        if lang == "python":
            inner_cmd = ["timeout", "-s", "KILL", str(timeout_secs), "python3", "/src/solution.py"]
            mounts = ["-v", f"{src_dir}:/src:ro"]
        elif lang == "cpp":
            inner_cmd = ["timeout", "-s", "KILL", str(timeout_secs), "/work/solution"]
            mounts = ["-v", f"{work_dir}:/work:ro"]
        elif lang == "java":
            heap_mb = max(64, memory_limit_mb - 64)
            inner_cmd = [
                "timeout", "-s", "KILL", str(timeout_secs),
                "java", f"-Xmx{heap_mb}m", "-cp", "/work", "Main",
            ]
            mounts = ["-v", f"{work_dir}:/work:ro"]
        else:
            raise UnsupportedLanguageError(f"Unsupported language: {lang}")

        cmd = self._base_docker_args(cid, memory_limit_mb=memory_limit_mb, pids_limit=32) + mounts + [image] + inner_cmd

        t0 = time.monotonic()
        try:
            res = subprocess.run(
                cmd,
                input=tc.input_data,
                capture_output=True,
                text=True,
                timeout=outer_timeout,
            )
            elapsed_ms = int((time.monotonic() - t0) * 1000)

            stdout_clean = _truncate_output(res.stdout or "")
            stderr_clean = _sanitize_stderr(res.stderr or "")

            # Detect TLE / MLE / Runtime Error
            if res.returncode in (124, 143):
                return TestCaseOutcome(
                    case_index=tc.case_index,
                    passed=False,
                    status="TIME_LIMIT_EXCEEDED",
                    actual_output=stdout_clean,
                    stderr=stderr_clean or "Time limit exceeded.",
                    execution_time_ms=int(time_limit_seconds * 1000),
                )

            if res.returncode == 137:
                # 137 = SIGKILL: could be OOM killer OR `timeout -s KILL`
                if (
                    "OutOfMemoryError" in stderr_clean
                    or "bad_alloc" in stderr_clean
                    or elapsed_ms < int(time_limit_seconds * 1000 * 0.85)
                ):
                    return TestCaseOutcome(
                        case_index=tc.case_index,
                        passed=False,
                        status="MEMORY_LIMIT_EXCEEDED",
                        actual_output=stdout_clean,
                        stderr=stderr_clean or "Memory limit exceeded.",
                        execution_time_ms=elapsed_ms,
                    )
                return TestCaseOutcome(
                    case_index=tc.case_index,
                    passed=False,
                    status="TIME_LIMIT_EXCEEDED",
                    actual_output=stdout_clean,
                    stderr=stderr_clean or "Time limit exceeded.",
                    execution_time_ms=int(time_limit_seconds * 1000),
                )

            if res.returncode != 0:
                if "MemoryError" in stderr_clean or "OutOfMemoryError" in stderr_clean or "bad_alloc" in stderr_clean:
                    return TestCaseOutcome(
                        case_index=tc.case_index,
                        passed=False,
                        status="MEMORY_LIMIT_EXCEEDED",
                        actual_output=stdout_clean,
                        stderr=stderr_clean,
                        execution_time_ms=elapsed_ms,
                    )
                return TestCaseOutcome(
                    case_index=tc.case_index,
                    passed=False,
                    status="RUNTIME_ERROR",
                    actual_output=stdout_clean,
                    stderr=stderr_clean or f"Process exited with code {res.returncode}",
                    execution_time_ms=elapsed_ms,
                )

            # Exit code 0 -> compare normalized output against expected output
            norm_actual = normalize_output(stdout_clean)
            norm_expected = normalize_output(tc.expected_output)
            if norm_actual == norm_expected:
                return TestCaseOutcome(
                    case_index=tc.case_index,
                    passed=True,
                    status="ACCEPTED",
                    actual_output=stdout_clean,
                    stderr=stderr_clean,
                    execution_time_ms=elapsed_ms,
                )
            else:
                return TestCaseOutcome(
                    case_index=tc.case_index,
                    passed=False,
                    status="WRONG_ANSWER",
                    actual_output=stdout_clean,
                    stderr=stderr_clean,
                    execution_time_ms=elapsed_ms,
                )

        except subprocess.TimeoutExpired:
            self._force_remove_container(cid)
            return TestCaseOutcome(
                case_index=tc.case_index,
                passed=False,
                status="TIME_LIMIT_EXCEEDED",
                actual_output="",
                stderr="Execution wall-clock timeout exceeded.",
                execution_time_ms=int(time_limit_seconds * 1000),
            )
        except Exception:
            self._force_remove_container(cid)
            raise
