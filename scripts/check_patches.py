#!/usr/bin/env python3
"""Check whether the pinned build patches (patches/patch.env) need attention, and print a Markdown report.

Checks:
1. Is there a newer IG Publisher release, and does the renderer patch still compile into it?
2. Has the ehrfixian renderer branch, or the base-spec fix branch, moved past the pinned commit?
3. Has upstream org.hl7.fhir.core changed WebTemplateRenderer.java since the fork's merge base?
   (The vendored copy then needs a rebase, or the change landed upstream and the patch can shrink.)
4. Does upstream base-spec now have the WebTemplateItem fix, and is there a newer openehr.base release?

Exit status: 0 when nothing needs attention, 10 when something does, 1 on errors.
Set GITHUB_TOKEN to avoid GitHub API rate limits. --no-compile skips downloading the publisher.

Standard library only. Usage: python3 scripts/check_patches.py [--no-compile] [--report FILE]
"""

import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile
import urllib.request

from ig_info import BASE_PACKAGE, ROOT, base_package_version

UPSTREAM_CORE = "hapifhir/org.hl7.fhir.core"
UPSTREAM_BASE = "openehr-fhir/base-spec"
BASE_SD_PATH = "input/WebTemplate/StructureDefinition-WebTemplateItem.json"
PUBLISHER_REPO = "HL7/fhir-ig-publisher"
ATTENTION = 10


def read_env():
    env = {}
    with open(os.path.join(ROOT, "patches", "patch.env"), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def get(url, accept="application/vnd.github+json"):
    headers = {"User-Agent": "openehr-ig-build", "Accept": accept}
    if url.startswith("https://api.github.com/") and os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=300) as r:
        return r.read()


def gh(path):
    return json.loads(get("https://api.github.com/" + path))


def file_at(repo, path, ref):
    data = gh("repos/%s/contents/%s?ref=%s" % (repo, path, ref))
    return base64.b64decode(data["content"])


class Report:
    def __init__(self):
        self.lines = []
        self.attention = False

    def ok(self, text):
        self.lines.append("- :white_check_mark: " + text)

    def act(self, text):
        self.attention = True
        self.lines.append("- :warning: " + text)

    def info(self, text):
        self.lines.append("- " + text)


def check_publisher(env, report, compile_patch):
    pinned = env["PUBLISHER_VERSION"]
    latest = gh("repos/%s/releases/latest" % PUBLISHER_REPO)["tag_name"]
    if latest == pinned:
        report.ok("IG Publisher: pinned %s is the latest release" % pinned)
        return
    if not compile_patch:
        report.act("IG Publisher: %s is out, pinned is %s (compile check skipped)" % (latest, pinned))
        return
    with tempfile.TemporaryDirectory() as tmp:
        jar = os.path.join(tmp, "publisher.jar")
        with open(jar, "wb") as f:
            f.write(get("https://github.com/%s/releases/download/%s/publisher.jar" % (PUBLISHER_REPO, latest),
                        accept="application/octet-stream"))
        run = subprocess.run([os.path.join(ROOT, "scripts", "patch_publisher.sh"), jar],
                             env=dict(os.environ, PATCH_RENDERER="1"), capture_output=True, text=True)
    if run.returncode == 0:
        report.act("IG Publisher: %s is out, pinned is %s. The renderer patch **compiles** against it: "
                   "set `PUBLISHER_VERSION=%s` in `patches/patch.env` and check the build." % (latest, pinned, latest))
    else:
        tail = "\n".join((run.stdout + run.stderr).strip().splitlines()[-15:])
        report.act("IG Publisher: %s is out, pinned is %s. The renderer patch **does not compile** against it; "
                   "rebase `patches/WebTemplateRenderer.java`:\n\n  ```\n%s\n  ```" % (latest, pinned, tail))


def check_fork_branch(report, label, repo, branch, pinned):
    head = gh("repos/%s/commits/%s" % (repo, branch))["sha"]
    if head == pinned:
        report.ok("%s: `%s@%s` is still the head of `%s`" % (label, repo, pinned[:8], branch))
        return
    cmp = gh("repos/%s/compare/%s...%s" % (repo, pinned, head))
    msgs = "; ".join(c["commit"]["message"].splitlines()[0] for c in cmp.get("commits", []))
    report.act("%s: `%s` moved from %s to %s (%d commits: %s)"
               % (label, branch, pinned[:8], head[:8], cmp.get("ahead_by", 0), msgs or "n/a"))


def check_upstream_renderer(env, report):
    owner = env["RENDERER_REPO"].split("/")[0]
    default = gh("repos/%s" % UPSTREAM_CORE)["default_branch"]
    cmp = gh("repos/%s/compare/%s...%s:%s:%s" % (UPSTREAM_CORE, default, owner,
                                                  env["RENDERER_REPO"].split("/")[1], env["RENDERER_SHA"]))
    base = cmp["merge_base_commit"]
    since = base["commit"]["committer"]["date"]
    commits = gh("repos/%s/commits?sha=%s&path=%s&since=%s" % (UPSTREAM_CORE, default, env["RENDERER_PATH"], since))
    commits = [c for c in commits if c["sha"] != base["sha"]]
    if not commits:
        report.ok("Upstream core: `WebTemplateRenderer.java` unchanged since the fork's merge base (%s)" % base["sha"][:8])
        return
    report.act("Upstream core changed `WebTemplateRenderer.java` since the fork's merge base %s. Rebase the fork "
               "branch, or drop the parts that landed upstream:\n%s" % (base["sha"][:8], "\n".join(
                   "  - %s %s %s" % (c["sha"][:8], c["commit"]["committer"]["date"][:10],
                                     c["commit"]["message"].splitlines()[0]) for c in commits)))


def has_base_fix(sd):
    for e in sd.get("differential", {}).get("element", []):
        if e.get("path") in ("WebTemplateItem.localizedNames", "WebTemplateItem.localizedDescriptions"):
            if not any(x.get("url", "").endswith("/json-property-key") for x in e.get("extension", [])):
                return False
    return True


def check_upstream_base(report):
    default = gh("repos/%s" % UPSTREAM_BASE)["default_branch"]
    if has_base_fix(json.loads(file_at(UPSTREAM_BASE, BASE_SD_PATH, default))):
        report.act("Upstream base-spec `%s` has the WebTemplateItem fix. Once it is in a released %s, "
                   "depend on that release and remove `scripts/patch_openehr_base.py`." % (default, BASE_PACKAGE))
    else:
        report.ok("Upstream base-spec: WebTemplateItem fix not merged yet (the patch is still needed)")
    used = base_package_version()
    versions = json.loads(get("https://packages2.fhir.org/packages/%s" % BASE_PACKAGE, accept="application/json"))
    others = sorted(v for v in versions.get("versions", {}) if v != used)
    if others:
        report.act("%s releases besides %s in the registry: %s" % (BASE_PACKAGE, used, ", ".join(others)))
    else:
        report.ok("%s: %s is still the only release in the registry" % (BASE_PACKAGE, used))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--no-compile", action="store_true", help="do not download a newer publisher to compile against")
    ap.add_argument("--report", help="also write the Markdown report to this file")
    args = ap.parse_args()

    env = read_env()
    report = Report()
    checks = [
        lambda: check_publisher(env, report, not args.no_compile),
        lambda: check_fork_branch(report, "Renderer fork", env["RENDERER_REPO"], env["RENDERER_BRANCH"], env["RENDERER_SHA"]),
        lambda: check_fork_branch(report, "base-spec fork", env["BASE_SPEC_REPO"], env["BASE_SPEC_BRANCH"], env["BASE_SPEC_SHA"]),
        lambda: check_upstream_renderer(env, report),
        lambda: check_upstream_base(report),
    ]
    errors = 0
    for check in checks:
        try:
            check()
        except Exception as e:
            errors += 1
            report.lines.append("- :x: check failed: %s" % e)

    text = "## Build patch check\n\n" + "\n".join(report.lines) + "\n"
    print(text)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            f.write(text)
    sys.exit(1 if errors else ATTENTION if report.attention else 0)


if __name__ == "__main__":
    main()
