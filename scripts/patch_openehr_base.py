#!/usr/bin/env python3
"""Install the openehr.base package the IG depends on, and apply the WebTemplateItem fix to it.

In WebTemplate JSON, WebTemplateItem.localizedNames and .localizedDescriptions are objects keyed by
language ({"en": "...", "de": "..."}). The openehr.base logical model declares them as arrays of
TranslatedString without a json-property-key extension, so the IG Publisher's JSON parser drops them,
and the WebTemplate page has no node descriptions. The fix adds json-property-key = language to both
elements, as openehr.base already does for termBindings. It is the commit BASE_SPEC_SHA of
BASE_SPEC_REPO (branch BASE_SPEC_BRANCH) in patches/patch.env, not yet in a released package.

What this does, for the openehr.base version in the IG's dependsOn:
1. If the package is not in the FHIR package cache (~/.fhir/packages), download it from the package
   registry and unpack it there, as the IG Publisher would.
2. Add the extension to both elements, in the differential and in the snapshot of
   StructureDefinition-WebTemplateItem.json. The original is kept as *.orig.

It is safe to run any number of times. When the package already has the fix (e.g. a later release),
it changes nothing. Run it before scripts/wt_valuesets.py and the IG Publisher.

Standard library only. Usage: python3 scripts/patch_openehr_base.py [--check]
"""

import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.request

from ig_info import BASE_PACKAGE, ROOT, base_package_dir, base_package_version

SD_FILE = "StructureDefinition-WebTemplateItem.json"
ELEMENTS = ("WebTemplateItem.localizedNames", "WebTemplateItem.localizedDescriptions")
EXTENSION = {"url": "http://hl7.org/fhir/tools/StructureDefinition/json-property-key", "valueCode": "language"}
REGISTRIES = ("https://packages2.fhir.org/packages", "https://packages.fhir.org")
USER_AGENT = "openehr-ig-build"


def read_env():
    env = {}
    with open(os.path.join(ROOT, "patches", "patch.env"), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json, */*"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def download(package, version):
    """The package tarball from the first registry that has this version, checked against its shasum."""
    errors = []
    for registry in REGISTRIES:
        try:
            meta = json.loads(fetch("%s/%s" % (registry, package)))
            info = meta.get("versions", {}).get(version)
            if not info:
                errors.append("%s: no version %s" % (registry, version))
                continue
            url = info.get("dist", {}).get("tarball") or info.get("url")
            data = fetch(url)
            shasum = info.get("dist", {}).get("shasum")
            if shasum and hashlib.sha1(data).hexdigest() != shasum:
                errors.append("%s: checksum mismatch for %s" % (registry, url))
                continue
            print("Downloaded %s#%s from %s" % (package, version, url))
            return data
        except Exception as e:  # try the next registry
            errors.append("%s: %s" % (registry, e))
    sys.exit("could not download %s#%s:\n  %s" % (package, version, "\n  ".join(errors)))


def install(package_dir, package, version):
    """Unpack the package into the cache layout the IG Publisher uses: <cache>/<id>#<version>/package/..."""
    target = os.path.dirname(package_dir)
    data = download(package, version)
    tmp = tempfile.mkdtemp(prefix=".install-", dir=os.path.dirname(target))
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tgz:
            tgz.extractall(tmp, filter="data")  # refuses absolute paths and paths outside tmp
        if not os.path.isfile(os.path.join(tmp, "package", "package.json")):
            sys.exit("downloaded %s#%s has no package/package.json" % (package, version))
        if os.path.exists(target):
            shutil.rmtree(target)
        os.rename(tmp, target)
    finally:
        if os.path.exists(tmp):
            shutil.rmtree(tmp)
    print("Installed %s#%s in %s" % (package, version, target))


def missing_elements(sd):
    """(section, path) of the elements that do not have the extension yet. Fails if any is absent."""
    missing = []
    for section in ("differential", "snapshot"):
        elements = {e.get("path"): e for e in sd.get(section, {}).get("element", [])}
        for path in ELEMENTS:
            if path not in elements:
                sys.exit("%s: %s has no element %s; the package layout changed, check the patch"
                         % (SD_FILE, section, path))
            if EXTENSION not in elements[path].get("extension", []):
                missing.append((section, path))
    return missing


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true",
                    help="only report whether the installed package needs the fix (exit 1 if it does)")
    args = ap.parse_args()

    env = read_env()
    version = base_package_version()
    package_dir = base_package_dir()
    if not os.path.isfile(os.path.join(package_dir, "package.json")):
        if args.check:
            sys.exit("%s#%s is not installed" % (BASE_PACKAGE, version))
        install(package_dir, BASE_PACKAGE, version)

    path = os.path.join(package_dir, SD_FILE)
    with open(path, encoding="utf-8") as f:
        sd = json.load(f)
    missing = missing_elements(sd)
    source = "%s@%s" % (env.get("BASE_SPEC_REPO"), env.get("BASE_SPEC_SHA", "")[:8])
    if not missing:
        print("%s#%s already has the WebTemplateItem fix (%s): nothing to do" % (BASE_PACKAGE, version, source))
        return
    if args.check:
        print("%s#%s needs the WebTemplateItem fix (%s)" % (BASE_PACKAGE, version, source))
        sys.exit(1)

    if not os.path.exists(path + ".orig"):
        shutil.copy2(path, path + ".orig")
    for section in ("differential", "snapshot"):
        for e in sd[section]["element"]:
            if (section, e.get("path")) in missing:
                # json-property-key first, like the fix in base-spec
                e["extension"] = [EXTENSION] + e.get("extension", [])
    if missing_elements(sd):
        sys.exit("patch did not apply to %s" % path)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sd, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)
    print("Patched %s#%s: json-property-key on %d elements (%s)" % (BASE_PACKAGE, version, len(missing), source))


if __name__ == "__main__":
    main()
