"""워크플로 구조 규칙.

1. 조용한 성공 환류 (LEARNING): claude-code-action은 '성공'으로 끝나도 결과물(PR·댓글)이 없을 수 있다
   (HARNESS Phase 4 실패 5·10). 에이전트를 돌리는 모든 job은 결과 확인 단계와 실패 알림 단계를 가진다.
2. 공급망: 외부 action은 태그가 아니라 커밋 SHA로 고정한다 (태그는 옮겨질 수 있고, 이 job들은 쓰기 토큰·OAuth 토큰을 쥔다).
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).parent.parent / "workflows"
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")


def _workflow_files() -> list[Path]:
    return sorted([*WORKFLOWS.glob("*.yml"), *WORKFLOWS.glob("*.yaml")])


def _external_uses() -> list:
    found = []
    for path in _workflow_files():
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        for name, job in doc.get("jobs", {}).items():
            # job 수준 uses(재사용 워크플로)와 step 수준 uses 모두. ./ 로 시작하면 이 저장소 파일
            for uses in [
                job.get("uses"),
                *(s.get("uses") for s in job.get("steps", [])),
            ]:
                if uses and not str(uses).startswith("./"):
                    found.append(
                        pytest.param(str(uses), id=f"{path.name}:{name}:{uses}")
                    )
    return found


def test_external_actions_exist() -> None:
    assert _external_uses()  # 0이면 아래 검사가 아무것도 안 봄


@pytest.mark.parametrize("uses", _external_uses())
def test_external_action_is_pinned_to_commit_sha(uses: str) -> None:
    assert PINNED.match(uses), f"{uses}: 커밋 SHA(40자리)로 고정하고 태그는 주석으로"


def _agent_jobs() -> list:
    jobs = []
    for path in _workflow_files():
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        for name, job in doc.get("jobs", {}).items():
            steps = job.get("steps", [])
            if any(
                str(s.get("uses", "")).startswith("anthropics/claude-code-action")
                for s in steps
            ):
                job_id = f"{path.name}:{name}"
                jobs.append(pytest.param(job_id, steps, id=job_id))
    return jobs


def test_agent_jobs_exist() -> None:
    # spec·build·fix·review — 0이면 아래 검사가 아무것도 안 봄
    assert len(_agent_jobs()) >= 4


@pytest.mark.parametrize(("job", "steps"), _agent_jobs())
def test_agent_job_checks_outcome_then_notifies_on_failure(
    job: str, steps: list[dict]
) -> None:
    agent = max(
        i
        for i, s in enumerate(steps)
        if str(s.get("uses", "")).startswith("anthropics/claude-code-action")
    )
    after = steps[agent + 1 :]
    check = next(
        (
            i
            for i, s in enumerate(after)
            if str(s.get("name", "")).startswith("결과 확인")
        ),
        None,
    )
    assert check is not None, f"{job}: claude 단계 뒤에 '결과 확인' 단계가 없다"
    notifies = [str(s.get("if", "")) for s in after[check + 1 :]]
    assert any("failure()" in c and "!failure()" not in c for c in notifies), (
        f"{job}: '결과 확인' 뒤에 failure()로 사람에게 알리는 단계가 없다"
    )


@pytest.mark.parametrize(("job", "steps"), _agent_jobs())
def test_agent_job_diagnoses_why_it_stopped(job: str, steps: list[dict]) -> None:
    # 결과가 없을 때 "왜"가 로그에 없으면 원인을 못 찾는다 (P4 실패 10 build, 후속 fix 실전 — 2회)
    agent = max(
        i
        for i, s in enumerate(steps)
        if str(s.get("uses", "")).startswith("anthropics/claude-code-action")
    )
    assert steps[agent].get("id") == "claude", f"{job}: claude 단계에 id: claude가 없다"
    diag = [
        i
        for i, s in enumerate(steps)
        if "agent_diagnose.py" in str(s.get("run", ""))
        and "steps.claude.outputs.execution_file" in str(s.get("env", {}))
    ]
    assert diag and diag[0] > agent, f"{job}: claude 단계 뒤에 진단 단계가 없다"
    step = steps[diag[0]]
    cond, run = str(step.get("if", "")), str(step.get("run", ""))
    assert "failure()" in cond or "always()" in cond, f"{job}: 실패할 때 돌지 않는다"
    # 모델 출력이 워크플로 명령(::error:: 등)으로 해석되지 않게
    assert "::stop-commands::" in run, f"{job}: stop-commands 감싸기가 없다"
    # 샌드박스 밖 run 단계다. 에이전트가 고칠 수 있는 작업 트리 파일을 실행하지 않는다 (리뷰 🔴)
    assert '"$RUNNER_TEMP/agent_diagnose.py"' in run, (
        f"{job}: 실행 전 사본을 쓰지 않는다"
    )


@pytest.mark.parametrize(("job", "steps"), _agent_jobs())
def test_agent_job_judges_with_copy_made_before_agent(
    job: str, steps: list[dict]
) -> None:
    # 판정·진단 스크립트는 에이전트 실행 전에 $RUNNER_TEMP로 떠 둔 사본을 쓴다
    agent = max(
        i
        for i, s in enumerate(steps)
        if str(s.get("uses", "")).startswith("anthropics/claude-code-action")
    )
    before = " ".join(str(s.get("run", "")) for s in steps[:agent])
    after = " ".join(str(s.get("run", "")) for s in steps[agent + 1 :])
    for script in re.findall(r"\.github/scripts/(\w+\.py)", after):
        pytest.fail(f"{job}: 에이전트 뒤에 작업 트리의 {script}를 실행한다")
    for script in re.findall(r'"\$RUNNER_TEMP/(\w+\.py)"', after):
        assert script in before and "RUNNER_TEMP" in before, (
            f"{job}: {script} 사본을 에이전트 실행 전에 만들지 않는다"
        )
    # PR 브랜치를 체크아웃한 job(review·fix)은 작업 트리가 이전 라운드 에이전트의 코드다
    # → 사본도 기본 브랜치 판에서 떠야 한다 (리뷰 2차 🔴)
    if any(
        s.get("with", {}).get("ref")
        for s in steps
        if "checkout" in str(s.get("uses", ""))
    ):
        assert 'git show "origin/' in before and "cp .github/scripts" not in before, (
            f"{job}: PR 브랜치 job인데 사본을 기본 브랜치 판에서 뜨지 않는다"
        )


def test_build_requires_owner_thumbs_up_before_agent() -> None:
    # 봇 SPEC 승인은 모델이 아니라 에이전트 실행 전 단계가 판단한다 (LEARNING: 안전 조건을 모델 순종에 맡기지 않음)
    doc = yaml.safe_load((WORKFLOWS / "agent-build.yml").read_text(encoding="utf-8"))
    steps = doc["jobs"]["build"]["steps"]
    agent = next(
        i
        for i, s in enumerate(steps)
        if str(s.get("uses", "")).startswith("anthropics/claude-code-action")
    )
    assert any("spec_approval.py" in str(s.get("run", "")) for s in steps[:agent])


def test_review_agent_runs_with_base_branch_harness_config() -> None:
    # PR head의 .claude/(훅·설정·스킬)와 CLAUDE.md는 검사 대상 자신 → 리뷰어가 그 규칙으로 돌면 안 된다 (이슈 #4)
    doc = yaml.safe_load((WORKFLOWS / "claude-review.yml").read_text(encoding="utf-8"))
    steps = doc["jobs"]["review"]["steps"]
    agent = next(
        i
        for i, s in enumerate(steps)
        if str(s.get("uses", "")).startswith("anthropics/claude-code-action")
    )
    checkout = next(
        i for i, s in enumerate(steps) if "checkout" in str(s.get("uses", ""))
    )
    restore = next(
        (
            i
            for i, s in enumerate(steps)
            if 'rm -rf "${paths[@]}"' in str(s.get("run", ""))
        ),
        None,
    )
    # checkout 뒤·에이전트 앞이어야 덮어쓰기가 유효하다
    assert restore is not None and checkout < restore < agent
    run = str(steps[restore]["run"])
    # head에만 있는 파일이 남지 않게 지운 뒤 기본 브랜치 판으로 되돌린다
    # bash 배열: 따옴표 없는 $paths는 shellcheck SC2086으로 actionlint가 실패한다 (PR #13 CI)
    paths = set(run.split("paths=(")[1].split(")")[0].split())
    assert {".claude", ".mcp.json", "CLAUDE.md"} <= paths
    assert 'git checkout "origin/$BASE"' in run
    # skip-worktree를 걸면 action의 자체 복원(git checkout origin/<base> -- .claude)이 거부되고
    # 에러가 삼켜져 리뷰어가 하네스 없이 돈다 (리뷰 3차 🔴, 로컬 재현)
    assert "--skip-worktree" not in run
    # 복원 실패(BASE 비어 있음 등)를 조용히 넘기지 않는 검사가 주석에 묻히지 않고 실제 줄로 있어야 한다
    assert any(line.strip().startswith("test -d .claude") for line in run.splitlines())


def _restore_step_run() -> str:
    doc = yaml.safe_load((WORKFLOWS / "claude-review.yml").read_text(encoding="utf-8"))
    return next(
        str(s["run"])
        for s in doc["jobs"]["review"]["steps"]
        if 'rm -rf "${paths[@]}"' in str(s.get("run", ""))
    )


# shortcut: Windows의 bash는 WSL일 수 있어 CI(ubuntu)에서만 실행한다
@pytest.mark.skipif(sys.platform == "win32", reason="CI(ubuntu) bash에서 실행")
def test_review_restore_step_replaces_nested_instruction_files(tmp_path: Path) -> None:
    # 하위 폴더의 CLAUDE.md·AGENTS.md·.claude/도 리뷰어가 읽는다 → head 판이 남으면 안 된다 (이슈 #14)
    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    def put(files: dict[str, str]) -> None:
        for name, text in files.items():
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name).write_text(text, encoding="utf-8")

    git("init", "-q")
    put(
        {
            ".claude/settings.json": "base",
            "CLAUDE.md": "base",
            "backend/Claude.md": "base",
            "backend/app.py": "base",
        }
    )
    git("add", "-A")
    git("commit", "-qm", "base")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    put(
        {
            ".claude/settings.json": "head",
            "backend/Claude.md": "head",
            "docs/AGENTS.md": "head",
            "backend/CLAUDE.md": "head",  # base의 Claude.md와 대소문자만 다른 head 전용 파일
            "docs/agents.md": "head",
            "backend/.claude/skills/x/SKILL.md": "head",
            "backend/app.py": "head",
        }
    )
    git("add", "-A")
    git("commit", "-qm", "head")

    subprocess.run(
        ["bash", "-eo", "pipefail", "-c", _restore_step_run()],
        cwd=tmp_path,
        env={**os.environ, "BASE": "main"},
        check=True,
    )

    assert (tmp_path / ".claude/settings.json").read_text() == "base"
    assert (tmp_path / "backend/Claude.md").read_text() == "base"
    assert not (tmp_path / "docs/AGENTS.md").exists()
    assert not (tmp_path / "docs/agents.md").exists()
    # Linux는 대소문자를 구분하므로 Claude.md(base)만 남고 CLAUDE.md(head)는 없어야 한다
    assert "CLAUDE.md" not in os.listdir(tmp_path / "backend")
    assert not (tmp_path / "backend/.claude").exists()
    assert (
        tmp_path / "backend/app.py"
    ).read_text() == "head"  # 리뷰 대상 코드는 그대로
    staged = subprocess.run(
        ["git", "diff", "--cached", "--name-only"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert staged.stdout == ""  # 복원이 stage에 남지 않는다


def test_no_workflow_requests_oidc_token() -> None:
    # claude-code-action에 github_token을 직접 넘기므로 OIDC(id-token: write)는 쓰지 않는다 (이슈 #4)
    for path in _workflow_files():
        assert "id-token" not in path.read_text(encoding="utf-8"), path.name


def test_codeowners_covers_harness_files() -> None:
    # 하네스 파일 변경은 소유자 리뷰를 거친다 (Ruleset의 Code Owners 리뷰 요구와 함께 동작)
    text = (WORKFLOWS.parent / "CODEOWNERS").read_text(encoding="utf-8")
    owned = {
        line.split()[0]
        for line in text.splitlines()
        if line.strip() and not line.startswith("#")
    }
    assert {"/.claude/", "/.github/", "/pyproject.toml", "/CLAUDE.md"} <= owned


def test_spec_outcome_check_runs_format_check_copy() -> None:
    # 질문마다 제안 — 스킬 문장이 아니라 결과 확인 단계가 검사한다 (LEARNING: SPEC 답 전달 2회째)
    doc = yaml.safe_load((WORKFLOWS / "agent-spec.yml").read_text(encoding="utf-8"))
    steps = doc["jobs"]["spec"]["steps"]
    check = next(s for s in steps if str(s.get("name", "")).startswith("결과 확인"))
    assert '"$RUNNER_TEMP/spec_format.py"' in str(check.get("run", ""))
