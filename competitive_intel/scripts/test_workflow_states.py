"""
Offline tests for the "Workflows enabled" health check.

Added 2026-12-11. The newsletter workflow was disabled by hand on 2026-11-02 and
the 1 December broadcast never ran. Nothing flagged it until the newsletter check
noticed the missing broadcast on the 4th, because the run-history check only
watches the daily poll. This check flags any non-active workflow the next day.

Run from the competitive_intel/ directory:
    python3 -m scripts.test_workflow_states
"""

import io
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import jobs.healthcheck as hc  # noqa: E402


def wf(name, state, path=None):
    return {"name": name, "state": state, "path": path or f".github/workflows/{name}.yml"}


def main() -> int:
    failures = []

    def check(label, got, want):
        ok = got == want
        print(f"  {'PASS' if ok else 'FAIL'}  {label}{'' if ok else f' — got {got!r}, want {want!r}'}")
        if not ok:
            failures.append(label)

    print("\nevaluate_workflow_states()")
    healthy = [wf("poll", "active"), wf("health", "active"), wf("news", "active")]
    r = hc.evaluate_workflow_states(healthy)
    check("all active -> healthy", r["ok"], True)
    check("  and counts them", "all 3" in r["detail"], True)

    r = hc.evaluate_workflow_states([wf("poll", "active"), wf("Newsletter", "disabled_manually")])
    check("manually disabled -> problem", r["ok"], False)
    check("  names the workflow and state", "Newsletter (disabled_manually)" in r["detail"], True)
    check("  explains the cause", any("Actions tab" in e for e in r["extra"]), True)

    r = hc.evaluate_workflow_states([wf("poll", "disabled_inactivity")])
    check("inactivity-disabled -> problem", r["ok"], False)
    check("  explains the 60-day rule", any("60 days" in e for e in r["extra"]), True)

    r = hc.evaluate_workflow_states([wf("a", "disabled_manually"), wf("b", "deleted")])
    check("two off -> both reported", r["detail"].startswith("2 workflow(s)"), True)

    check("empty list -> problem", hc.evaluate_workflow_states([])["ok"], False)
    check("missing state field -> problem", hc.evaluate_workflow_states([{"name": "x"}])["ok"], False)

    print("\ncheck_workflows_enabled()")
    for k in ("GITHUB_TOKEN", "GITHUB_REPOSITORY"):
        os.environ.pop(k, None)
    r = hc.check_workflows_enabled()
    check("no token -> skipped, not failed", (r["ok"], r.get("skipped")), (True, True))

    os.environ["GITHUB_TOKEN"] = "fake"
    os.environ["GITHUB_REPOSITORY"] = "owner/repo"
    real = hc.urllib.request.urlopen

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    seen = {}
    def fake_ok(req, timeout=None):
        seen["url"] = req.full_url
        return Resp(json.dumps({"workflows": [wf("news", "disabled_manually")]}).encode())
    hc.urllib.request.urlopen = fake_ok
    r = hc.check_workflows_enabled()
    check("reads the repo's workflow list", seen["url"].startswith(
        "https://api.github.com/repos/owner/repo/actions/workflows"), True)
    check("disabled workflow from API -> problem", r["ok"], False)

    def fake_err(req, timeout=None):
        raise OSError("network down")
    hc.urllib.request.urlopen = fake_err
    r = hc.check_workflows_enabled()
    check("API error -> problem, not a crash", (r["ok"], "network down" in r["detail"]), (False, True))
    hc.urllib.request.urlopen = real

    print("\nrun() wiring")
    import inspect
    check("check is in the run() loop", "check_workflows_enabled" in inspect.getsource(hc.run), True)

    print(f"\n{'ALL PASSED' if not failures else f'{len(failures)} FAILED'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
