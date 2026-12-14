#!/usr/bin/env python3
"""Point openEHR RM type links in the built IG at the openEHR base FHIR IG.

The StructureDefinitions in the openehr.base package carry a ``web-source``
extension that points to specifications.openehr.org, and the IG Publisher uses
it as the link target of every RM type (DV_TEXT, CLUSTER, ...). Canonicals
the publisher cannot resolve (e.g. .../DV_TEXT instead of .../DV-TEXT) come out
as broken ``?sd-src?#...`` links.

This script runs after the IG Publisher and rewrites both kinds of links in
output/**/*.html to the type's page in the openEHR base IG, e.g.
https://build.fhir.org/ig/FHIR/openehr-base-ig/en/StructureDefinition-DV-TEXT.html

Only links whose text is an RM type name (``DV_TEXT``) or an openehr.base
canonical (``http://openehr.org/fhir/StructureDefinition/DV-TEXT``) are
changed, and only for types defined in the openehr.base package. Hand-written
links to the openEHR specifications in the narrative pages stay as they are.

Standard library only. Usage: python scripts/LinkTypesToBaseIG.py [--help]
"""

import argparse
import glob
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

DEFAULT_BASE_URL = "https://build.fhir.org/ig/FHIR/openehr-base-ig/en/"
SD_PREFIX = "http://openehr.org/fhir/StructureDefinition/"
FHIR_NS = {"f": "http://hl7.org/fhir"}

# An <a> element whose href points to the openEHR specifications or is an
# unresolved openehr.base canonical, and whose content is plain text.
ANCHOR_RE = re.compile(
    r'(<a\b[^>]*?\bhref=")'
    r'(https://specifications\.openehr\.org/[^"]*|\?sd-src\?#' + re.escape(SD_PREFIX) + r'[^"]*)'
    r'("[^>]*>)([^<]*)(</a>)'
)
TYPE_TEXT_RE = re.compile(r"\s*(?:" + re.escape(SD_PREFIX) + r")?([A-Za-z][A-Za-z0-9_-]*)\s*")


def base_package_version(repo):
    """Version of openehr.base in the ImplementationGuide's dependsOn."""
    for ig in glob.glob(os.path.join(repo, "input", "*.xml")):
        try:
            root = ET.parse(ig).getroot()
        except ET.ParseError:
            continue
        if root.tag != "{http://hl7.org/fhir}ImplementationGuide":
            continue
        for dep in root.findall("f:dependsOn", FHIR_NS):
            pkg = dep.find("f:packageId", FHIR_NS)
            ver = dep.find("f:version", FHIR_NS)
            if pkg is not None and pkg.get("value") == "openehr.base" and ver is not None:
                return ver.get("value")
    return None


def load_type_pages(package_dir):
    """Map RM type name (DV_TEXT) to its page in the base IG (StructureDefinition-DV-TEXT.html)."""
    pages = {}
    for path in glob.glob(os.path.join(package_dir, "StructureDefinition-*.json")):
        with open(path, encoding="utf-8") as f:
            sd = json.load(f)
        if sd.get("kind") != "logical":
            continue
        page = "StructureDefinition-%s.html" % sd["id"]
        pages[sd["name"]] = page
        pages[sd["id"]] = page  # canonicals use the id form (DV-TEXT)
    return pages


def rewrite(html, pages, base_url):
    count = 0

    def repl(m):
        nonlocal count
        href, text = m.group(2), m.group(4)
        name = None
        if href.startswith("?sd-src?#"):
            name = href[len("?sd-src?#" + SD_PREFIX):]
        else:
            t = TYPE_TEXT_RE.fullmatch(text)
            if t:
                name = t.group(1)
        page = pages.get(name) if name else None
        if page is None:
            return m.group(0)
        count += 1
        return m.group(1) + base_url + page + m.group(3) + text + m.group(5)

    return ANCHOR_RE.sub(repl, html), count


def main():
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--output", default=os.path.join(repo, "output"), help="IG Publisher output folder (default: output/)")
    ap.add_argument("--base-url", default=DEFAULT_BASE_URL, help="base IG web location (default: %(default)s)")
    ap.add_argument("--package", help="openehr.base package folder (default: from ~/.fhir/packages, version from the IG's dependsOn)")
    args = ap.parse_args()

    package_dir = args.package
    if not package_dir:
        version = base_package_version(repo)
        if not version:
            sys.exit("openehr.base dependency not found in input/*.xml; pass --package")
        package_dir = os.path.join(os.path.expanduser("~"), ".fhir", "packages", "openehr.base#" + version, "package")
    if not os.path.isdir(package_dir):
        sys.exit("openehr.base package not found at %s (build the IG first, or pass --package)" % package_dir)

    pages = load_type_pages(package_dir)
    if not pages:
        sys.exit("no logical models found in %s" % package_dir)
    base_url = args.base_url if args.base_url.endswith("/") else args.base_url + "/"

    files = links = 0
    for path in glob.glob(os.path.join(args.output, "**", "*.html"), recursive=True):
        with open(path, encoding="utf-8") as f:
            html = f.read()
        new, n = rewrite(html, pages, base_url)
        if n:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
            files += 1
            links += n
    print("LinkTypesToBaseIG: %d links in %d files now point to %s" % (links, files, base_url))


if __name__ == "__main__":
    main()
