#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""tools/review-round against a stand-in for gh: nothing reaches GitHub. What
counts as new, that nothing is written without --go, and that post, merge and
ci stop when a PR moved, was commented on, isn't approved or isn't green."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "review-round"
OLD, FUTURE = "2020-01-01T00:00:00Z", "2999-01-01T00:00:00Z"
A, B = "a" * 40, "b" * 40

GH = r'''#!/usr/bin/env python3
import json, os, sys
db = os.environ["FAKE_GH"]
d = json.load(open(db))
args, body, method, path, fields = sys.argv[2:], None, None, None, {}
while args:
    a = args.pop(0)
    if a == "-X": method = args.pop(0)
    elif a == "-f": k, v = args.pop(0).split("=", 1); fields[k] = v
    elif a == "--input": args.pop(0); body = json.load(sys.stdin)
    else: path = a
method = method or ("POST" if body is not None else "GET")
if path == "graphql":
    nodes = d["graphql"].get(fields["r"], [])
    out = {"data": {"repository": {"pullRequests": {"pageInfo": {"hasNextPage": False}, "nodes": nodes}}}}
elif method != "GET":
    d["writes"].append([method, path, body])
    json.dump(d, open(db, "w"))
    if path in d["lost"]:
        for k, v in d["lost"][path].items(): d["get"][k] = v
        json.dump(d, open(db, "w"))
        sys.exit("EOF")
    out = {}
else:
    key = path.split("?")[0]
    if key not in d["get"]: sys.exit("no such path " + key)
    out = d["get"][key]
print(json.dumps(out))
'''


def ok(what, cond, extra=""):
    if not cond:
        sys.exit(f"not ok - {what}\n{extra}")
    print(f"ok - {what}")


def node(num, author="ann", head=A, created=OLD, reviews=(), events=()):
    return {"number": num, "title": f"pr {num}", "createdAt": created, "isDraft": False, "mergeable": "MERGEABLE",
            "additions": 1, "changedFiles": 1, "headRefOid": head, "author": {"login": author},
            "commits": {"nodes": [{"commit": {"statusCheckRollup": None}}]},
            "reviews": {"nodes": [{"author": {"login": w}, "submittedAt": t, "commit": {"oid": c}} for w, t, c in reviews]},
            "timelineItems": {"nodes": list(events)}}


def comment(who, when):
    return {"author": {"login": who}, "createdAt": when}


T1, T2 = "2024-01-01T00:00:00Z", "2024-02-01T00:00:00Z"
PRS = [
    node(1),                                                                      # never reviewed
    node(2, reviews=[("mia", T1, A)]),                                            # reviewed, quiet
    node(3, reviews=[("mia", T1, A)], events=[comment("ann", T2)]),               # answered
    node(4, reviews=[("mia", T1, A)], head=B),                                    # pushed with old commit dates
    node(5, author="max", events=[comment("max", T2)], reviews=[("max", T2, A)]), # a maintainer's own PR
    node(6, author="max", reviews=[("mia", T2, A)]),                              # ... reviewed by the other
    node(7, reviews=[("mia", T1, A)], events=[comment("max", T2)]),               # a maintainer's comment is no news
    node(8, reviews=[("ann", T2, A)]),                                            # a contributor's review is
    node(9, author="mia"),                                                        # the runner's own
]

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "bin").mkdir()
    fake = tmp / "bin" / "gh"
    fake.write_text(GH)
    fake.chmod(0o755)
    db = tmp / "db.json"
    rounds = tmp / "rounds"
    env = dict(os.environ, PATH=f"{tmp / 'bin'}:{os.environ['PATH']}", FAKE_GH=str(db),
               OMAMOBILE_REVIEW_DIR=str(rounds), REVIEW_ROUND_WAIT="0", PYTHONDONTWRITEBYTECODE="1")
    env.pop("OMAMOBILE_REVIEW_MAINTAINERS", None)
    repo = "repos/omamobile/omamobile"

    def pull(num, author="ann", head=A, base=repo, **over):
        p = {"state": "open", "draft": False, "mergeable": True, "merged": False,
             "head": {"sha": head}, "user": {"login": author}}
        p.update(over)
        return {f"{base}/pulls/{num}": p, f"{base}/issues/{num}/comments": [], f"{base}/pulls/{num}/comments": [],
                f"{base}/pulls/{num}/reviews": [], f"{base}/pulls/{num}/files": [{"filename": "README.md"}]}

    get = {"user": {"login": "mia"}, "orgs/omamobile/teams/maintainers/members": [{"login": "mia"}, {"login": "max"}]}
    for n in PRS:
        get.update(pull(n["number"], n["author"]["login"], n["headRefOid"]))
    get.update(pull(1, base="repos/omamobile/omacam"))
    get.update(pull(1, base="repos/omamobile/linux-omamobile"))

    def load():
        return json.loads(db.read_text())

    def put(**changes):
        """Change what GitHub answers: gh paths to values."""
        d = load()
        d["get"].update(changes.pop("get", {}))
        d.update(changes)
        db.write_text(json.dumps(d))

    db.write_text(json.dumps({"graphql": {"omamobile": PRS, "omacam": [node(1)], "linux-omamobile": [node(1)]},
                              "get": get, "writes": [], "lost": {}}))

    def run(*args, rc=0):
        r = subprocess.run([sys.executable, str(TOOL), *args], env=env, capture_output=True, text=True)
        if r.returncode != rc:
            sys.exit(f"not ok - review-round {' '.join(args)}: exit {r.returncode}, want {rc}\n{r.stdout}{r.stderr}")
        return r.stdout + r.stderr

    # --- what is new
    run("list", rc=1)
    run("new")
    names = [line.split("\t")[0] for line in run("list").splitlines()]
    ok("new: never reviewed, answered, pushed, a contributor's review, a maintainer's own PR; not the quiet ones",
       names == ["k-1", "cam-1", "om-1", "om-3", "om-4", "om-5", "om-8", "om-9"], names)
    ok("list --all shows the rest", len(run("list", "--all").splitlines()) == len(PRS) + 2)
    ok("list --since leaves out the older ones",
       [line.split("\t")[0] for line in run("list", "--since", "2024-01-15").splitlines()] == ["om-3", "om-5", "om-8"])
    d = rounds / "r1"

    # --- groups
    run("group", "a", "om-1", "om-3", "om-9", "cam-1", "k-1")
    ok("group writes the reviewer's list", len((d / "a" / "list.tsv").read_text().splitlines()) == 5)
    ok("a PR is in one group only", "already in group a" in run("group", "b", "om-1", rc=1))
    run("group", "b", "om-99", rc=1)
    run("group", "b", "nonsense", rc=1)

    # --- drafts
    def review(name, kind="approve", ci="safe", draft="Thank you.", squash="area: do it\nBody:\nWhy it is so.\n"):
        (d / "a" / f"{name}.md").write_text(
            f"# {name}\n\n## Verdict\nmerge\nOwned paths: none\nCI approval: {ci}\nReview: {kind}\n\n"
            f"## Draft comment\n\n{draft}\n\n## Squash subject and body\n{squash}\n## Candidate lessons\nnone\n")

    for n in ("om-1", "om-3", "om-9", "cam-1", "k-1"):
        review(n)
    run("drafts")
    ok("drafts takes the comment alone", (d / "post" / "om-1.md").read_text() == "Thank you.\n")
    (d / "post" / "om-1.md").write_text("Thank you, Ann.\n")
    run("drafts")
    ok("an edited draft is kept", (d / "post" / "om-1.md").read_text() == "Thank you, Ann.\n")
    post3, sq3 = d / "post" / "om-3.md", d / "sq" / "om-3.txt"
    review("om-3", draft="Better.", squash="area: better\nBody:\nSo.\n")
    ok("a review that changed after drafts stops the post",
       "changed since it was taken" in run("post", "om-3", "--go", rc=1) and not load()["writes"])
    run("drafts")
    ok("drafts again takes the new text", post3.read_text() == "Better.\n" and sq3.read_text() == "area: better\nBody:\nSo.\n")
    post3.write_text("My own words.\n")
    review("om-3", draft="Best.")
    out = run("drafts", rc=1)
    ok("your edit and a changed review: neither is dropped silently",
       "both post/om-3.md and the review changed" in out and post3.read_text() == "My own words.\n", out)
    ok("and that text isn't posted", "changed since it was taken" in run("post", "om-3", "--go", rc=1) and not load()["writes"])
    ok("the squash text is still updated", sq3.read_text().startswith("area: do it"))
    run("drafts", "om-3", "--force")
    ok("--force on one name takes the review's and leaves other edits",
       post3.read_text() == "Best.\n" and (d / "post" / "om-1.md").read_text() == "Thank you, Ann.\n")
    ok("a name without a review is an error", "no review file for om-4" in run("drafts", "om-4", rc=1))
    review("om-3", kind="maybe")
    ok("a review without a usable Review: line is reported", "no usable Review" in run("drafts", rc=1))
    run("post", "om-3", "--go", rc=1)
    review("om-3", kind="request changes")
    run("drafts")

    # --- post
    ok("post without --go only says", "would post: approve" in run("post", "om-1") and not load()["writes"])
    run("post", "om-1", "--go")
    w = load()["writes"]
    ok("post --go posts the draft on the head that was read",
       w == [["POST", f"{repo}/pulls/1/reviews", {"commit_id": A, "event": "APPROVE", "body": "Thank you, Ann."}]], w)
    ok("nothing is posted twice", "already posted" in run("post", "om-1", "--go") and len(load()["writes"]) == 1)
    run("post", "om-9", "--go")
    ok("your own PR takes a comment", load()["writes"][-1][2]["event"] == "COMMENT")

    put(get={f"{repo}/issues/3/comments": [{"user": {"login": "ann"}, "created_at": FUTURE}]})
    ok("a new comment stops the post", "ann commented" in run("post", "om-3", "--go", rc=1))
    put(get={f"{repo}/issues/3/comments": [], f"{repo}/pulls/3/comments": [{"user": {"login": "ann"}, "created_at": FUTURE}]})
    ok("so does one on the code", "commented on the code" in run("check", "om-3", rc=1))
    put(get={f"{repo}/pulls/3/comments": [], f"{repo}/pulls/3/reviews": [
        {"user": {"login": "max"}, "submitted_at": FUTURE, "state": "COMMENTED", "commit_id": A}]})
    ok("and another maintainer's review", "max reviewed it" in run("post", "om-3", "--go", rc=1))
    put(get={f"{repo}/issues/3/comments": [{"user": {"login": "mia"}, "created_at": FUTURE}], f"{repo}/pulls/3/reviews": []})
    ok("your own comment doesn't", "as reviewed" in run("check", "om-3"))
    put(get=pull(3, head=B))
    ok("new commits stop the post", "new commits" in run("post", "om-3", "--go", rc=1))
    run("seen", "om-3")
    for bad in ("at 02:aa:bb:cc:dd:ee", "IMEI " + "1" * 15, "see /home/me/x", "in .worktrees/r1"):
        (d / "post" / "om-3.md").write_text(f"Thanks {bad}\n")
        ok(f"a draft with '{bad}' is refused", "the draft holds" in run("post", "om-3", "--go", rc=1))
    ok("none of those stops wrote anything", len(load()["writes"]) == 2)
    (d / "post" / "om-3.md").write_text("Thanks.\n")
    run("post", "om-3", "--go")
    ok("after seen it posts, on the new head", load()["writes"][-1][2]["commit_id"] == B)

    # --- merge
    def rev(who, st, sha=A):
        return {"user": {"login": who}, "submitted_at": T2, "state": st, "commit_id": sha}

    def checks(*results):
        return {"check_runs": [{"name": f"job{i}", "status": "completed" if c else "in_progress", "conclusion": c}
                               for i, c in enumerate(results)]}

    green = {f"{repo}/commits/{A}/check-runs": checks("success", "skipped")}
    approved = {f"{repo}/pulls/1/reviews": [rev("mia", "APPROVED")]}
    put(get=green, writes=[])

    def refused(what, why, get_, name="om-1", *extra):
        before = load()["get"]
        put(get=get_)
        out = run("merge", name, "--go", *extra, rc=1)
        ok(f"no merge: {what}", why in out and not load()["writes"], out)
        put(get={k: before[k] for k in get_ if k in before})

    refused("nobody approved", "no maintainer has approved", {})
    refused("a contributor's approval", "no maintainer has approved", {f"{repo}/pulls/1/reviews": [rev("ann", "APPROVED")]})
    refused("the author's own approval", "no maintainer has approved",
            {**pull(1, "mia"), f"{repo}/pulls/1/reviews": [rev("mia", "APPROVED")]})
    refused("an approval of an older head", "no maintainer has approved", {f"{repo}/pulls/1/reviews": [rev("mia", "APPROVED", B)]})
    refused("a dismissed approval", "no maintainer has approved", {f"{repo}/pulls/1/reviews": [rev("mia", "DISMISSED")]})
    refused("another maintainer wants changes", "still requests changes",
            {f"{repo}/pulls/1/reviews": [rev("max", "CHANGES_REQUESTED"), rev("mia", "APPROVED"), rev("max", "COMMENTED")]})
    put(get=approved)
    refused("a failed check", "CI failed: job1", {f"{repo}/commits/{A}/check-runs": checks("success", "failure")})
    refused("a cancelled check", "CI failed", {f"{repo}/commits/{A}/check-runs": checks("cancelled")})
    refused("a running check", "still running", {f"{repo}/commits/{A}/check-runs": checks("success", None)})
    refused("no CI at all, whatever you say", "no CI result", {f"{repo}/commits/{A}/check-runs": checks()}, "om-1", "--tests-passed")
    refused("a draft", "draft", {f"{repo}/pulls/1": pull(1, draft=True)[f"{repo}/pulls/1"]})
    refused("a conflict", "conflicts", {f"{repo}/pulls/1": pull(1, mergeable=False)[f"{repo}/pulls/1"]})
    refused("GitHub hasn't decided", "try again", {f"{repo}/pulls/1": pull(1, mergeable=None)[f"{repo}/pulls/1"]})

    review("om-1", squash="area: another\nBody:\nWhy.\n")
    refused("the squash text changed after drafts", "changed since it was taken", {})
    review("om-1")
    ok("merge without --go only says", "would squash as: area: do it (#1)" in run("merge", "om-1") and not load()["writes"])
    run("merge", "om-1", "--go")
    ok("a squash has the subject, the number and the body", load()["writes"] == [["PUT", f"{repo}/pulls/1/merge", {
        "merge_method": "squash", "sha": A, "commit_title": "area: do it (#1)", "commit_message": "Why it is so."}]], load()["writes"])

    kern, cam = "repos/omamobile/linux-omamobile", "repos/omamobile/omacam"
    put(writes=[], get={f"{kern}/pulls/1/reviews": [rev("mia", "APPROVED")], f"{kern}/commits/{A}/check-runs": checks("success"),
                        f"{cam}/pulls/1/reviews": [rev("mia", "APPROVED")], f"{cam}/commits/{A}/check-runs": checks()})
    run("merge", "k-1", "--go")
    ok("a kernel PR is rebased", load()["writes"][-1][2] == {"merge_method": "rebase", "sha": A})
    ok("an app without CI waits for its own checks", "--tests-passed" in run("merge", "cam-1", "--go", rc=1))
    put(get={f"{cam}/commits/{A}/check-runs": checks("failure")})
    ok("--tests-passed doesn't hide a failed check", "CI failed" in run("merge", "cam-1", "--go", "--tests-passed", rc=1))
    put(get={f"{cam}/commits/{A}/check-runs": checks()})
    run("merge", "cam-1", "--go", "--tests-passed")
    ok("and then merges", load()["writes"][-1][1] == f"{cam}/pulls/1/merge")

    path = f"{repo}/pulls/1/merge"
    put(writes=[], lost={path: {f"{repo}/pulls/1": pull(1, merged=True, state="closed")[f"{repo}/pulls/1"]}})
    ok("an answer lost after the merge isn't a failure", "merged (squash" in run("merge", "om-1", "--go"))
    ok("and it isn't sent twice", len(load()["writes"]) == 1)
    ok("a merged PR is left alone", "already merged" in run("merge", "om-1", "--go") and len(load()["writes"]) == 1)
    put(writes=[], get=pull(1), lost={path: {}})
    put(get=approved)
    ok("a merge GitHub refused is a failure, sent once",
       "not merged" in run("merge", "om-1", "--go", rc=1) and len(load()["writes"]) == 1)

    # --- held CI
    runs = {f"{repo}/actions/runs": {"workflow_runs": [{"id": 7, "conclusion": "action_required"}, {"id": 8, "conclusion": "success"}]}}
    put(writes=[], lost={}, get=runs)
    ok("ci without --go only says", "would approve 1 run" in run("ci", "om-1") and not load()["writes"])
    put(get={f"{repo}/pulls/1/files": [{"filename": ".github/workflows/checks.yml"}]})
    ok("ci never approves a workflow change", "by hand" in run("ci", "om-1", "--go", rc=1))
    put(get=pull(1, head=B))
    ok("nor commits nobody read", "moved" in run("ci", "om-1", "--go", rc=1))
    put(get=pull(1))
    review("om-1", ci="hold")
    ok("nor against the review", "does not say" in run("ci", "om-1", "--go", rc=1) and not load()["writes"])
    review("om-1")
    run("ci", "om-1", "--go")
    ok("ci --go approves the held run only", [w[1] for w in load()["writes"]] == [f"{repo}/actions/runs/7/approve"])

    # --- the rest
    run("slot", "sh", "-c", "exit 3", rc=3)
    ok("slot passes on the command's result", True)
    run("new")
    ok("the next round is r2", (rounds / "r2" / "round.json").exists())
    ok("--round reaches an older one", "already posted" in run("--round", "1", "post", "om-3"))
    ok("--help names every command", all(c in run("--help") for c in ("new", "group", "drafts", "seen", "post", "merge", "ci", "slot")))
