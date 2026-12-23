"""Offline binary replay. The same script doubles as curl in a private PATH."""
import fcntl
import json
import shlex
import subprocess
import sys
import time
from pathlib import Path

REPOS = ["org/a", "org/b", "org/c", "org/d", "org/e", "ORG/E", "org/error", "org/f"]
LOG = Path("events")


def curl():
    config = sys.stdin.read().splitlines()
    assert sys.argv[1:] == ["-q", "--config", "-"]
    assert 'header = "Authorization: Bearer dummy-parallel"' in config
    url, method = [json.loads(line.split(" = ")[1]) for line in config[:2]]
    assert url.startswith("https://api.github.com/")
    parts = url.split("/")[3:]
    repo = "/".join(parts[1:3]) or "user"
    step = method + "".join(parts[3:])
    width, barrier = Path("mode").read_text().split()
    status, body = 200, "{}"
    if repo == "user":
        body = '{"login":"fixture"}'
    elif repo == "org/error":
        status = 403
    elif step == "GETvulnerability-alerts":
        status = 404
    elif step == "GETautomated-security-fixes":
        body = '{"enabled":false}'
    elif repo == "org/c" and width != "1" and step == "PUTvulnerability-alerts":
        status = 403
    elif method == "PUT":
        status, body = 204, ""

    def record(sign):
        with LOG.open("a") as log:
            fcntl.flock(log, fcntl.LOCK_EX)
            log.write(f"{sign} {repo} {step}\n")
            log.flush()

    record("+")
    # Block inside real curl subprocesses until the requested number have
    # arrived. Hold A until B's final response to force out-of-order results.
    if repo != "user" and width != "1" and step == barrier:
        deadline = time.monotonic() + 8
        last = "PUTautomated-security-fixes" if barrier == "PATCH" else "GETautomated-security-fixes"
        wait_for = {"org/a": f"- org/b {last}"}
        if width == "2" and barrier == "PATCH":
            wait_for["org/d"] = "- org/c PUTvulnerability-alerts"
        while True:
            events = LOG.read_text().splitlines()[4:]
            count = sum(e.startswith("+ ") and e.endswith(" " + barrier) for e in events)
            if count >= int(width) and (repo not in wait_for or wait_for[repo] in events):
                break
            if time.monotonic() >= deadline:
                Path("timeout").touch()
            assert not Path("timeout").exists()
            time.sleep(0.01)
    sys.stdout.write(f"{body}\n{status}")
    sys.stdout.flush()
    # The barrier observes emitted replies, not internal worker joins.
    record("-")


def run(binary, args, width):
    apply = args == ["apply"]
    plan = args == ["plan"]
    LOG.write_text("")
    Path("mode").write_text(f"{width} {'PATCH' if apply else 'GET'}")
    flags = [] if width == 4 else ["--concurrency", str(width)]
    result = subprocess.run(
        [binary, *args, "--no-color", *flags], capture_output=True, timeout=15,
        env={"PATH": str(Path.cwd()), "GITHUB_TOKEN": "dummy-parallel", "BLOOD_THREADS": "8"})
    events = LOG.read_text().splitlines()
    if width == 0:
        expected = (b"error: --concurrency must be between 1 and 64\n\n"
                    b"Usage: github-janitor apply [OPTIONS]\n\n"
                    b"For more information, try '--help'.\n")
        assert (result.returncode, result.stdout, result.stderr, events) == (2, b"", expected, []), (result, events)
        return
    assert (result.returncode, result.stderr) == (0, b""), (args, result, events)
    assert events[:4] == ["+ user GET", "- user GET"] * 2, events
    steps = ["GET"] + (["PATCH"] if apply else [])
    steps += ["GETvulnerability-alerts", "GETautomated-security-fixes"]
    if apply:
        steps += ["PUTvulnerability-alerts", "PUTautomated-security-fixes"]
    sequences = {repo: steps for repo in REPOS}
    sequences["org/error"] = ["GET"]
    if apply and width > 1:
        sequences["org/c"] = steps[:-1]
    active, peak = set(), 0
    for event in events[4:]:
        sign, repo, step = event.split()
        assert repo in REPOS, event
        if sign == "+" and step == "GET":
            assert repo.lower() not in active, events
            active.add(repo.lower())
            peak = max(peak, len(active))
        if sign == "-" and step == sequences[repo][-1]:
            active.remove(repo.lower())
    assert peak == width and not active, events
    assert events.index("- org/e " + steps[-1]) < events.index("+ ORG/E GET"), events
    if apply and width == 2:
        failed = events.index("- org/c PUTvulnerability-alerts")
        completed = events.index("- org/d PUTautomated-security-fixes")
        assert failed < events.index("- org/d PATCH") < completed < events.index("+ org/e GET"), events
    rule = "=" * 60 + "\n"
    mode = "APPLYING" if apply else "DRY-RUN (preview only)"
    title = "PLAN" if plan else "APPLY"
    expected = ("Authenticated as: fixture (token from: --token flag)\n\n"
                f"Mode: {mode}\nRepositories: {len(REPOS)}\n\n\n{rule}{title} RESULTS\n{rule}")
    serial = []
    for repo in REPOS:
        sequence = [f"{sign} {repo} {step}" for step in sequences[repo] for sign in "+-"]
        serial.extend(sequence)
        assert [e for e in events if e.split()[1] == repo] == sequence, events
        if repo == "org/error":
            expected += f"\n✗ {repo}\n   Error: failed to get repository {repo}: GitHub request failed: HTTP 403\n"
        elif repo == "org/c" and apply and width > 1:
            expected += (f"\n✗ {repo}\n   Error: failed to set dependabot alerts=true for {repo}: "
                         "GitHub request failed: HTTP 403\n")
        else:
            expected += f"\n✓ {repo}\n"
            for field in ("has_wiki", "security.dependabot_alerts", "security.dependabot_security_updates"):
                expected += f"   {field}: false → {' ' if plan else ''}true\n"
    if width == 1:
        assert events[4:] == serial, events
    assert result.stdout == (expected + "\n" + rule).encode(), result.stdout


if sys.argv[1] == "-q":
    curl()
else:
    if any(Path.cwd().iterdir()):
        sys.exit("parallel replay requires an empty temporary directory")
    wrapper = Path("curl")
    wrapper.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -I -S {shlex.quote(__file__)} "$@"\n')
    wrapper.chmod(0o700)
    rows = "".join(f"  - {{owner: {owner}, name: {name}}}\n"
                   for owner, name in (repo.split("/") for repo in REPOS))
    Path("github-janitor.yaml").write_text(
        "repositories:\n" + rows + "settings:\n  has_wiki: true\n"
        "  security: {dependabot_alerts: true, dependabot_security_updates: true}\n")
    run(sys.argv[1], ["apply"], 0)
    run(sys.argv[1], ["plan"], 4)
    run(sys.argv[1], ["apply"], 2)
    run(sys.argv[1], ["apply", "--dry-run"], 2)
    run(sys.argv[1], ["apply"], 1)
