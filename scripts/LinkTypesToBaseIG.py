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

The patched WebTemplate renderer also links RM attributes (``category``,
``setting``...) to the class that declares them, e.g. ...ehr.html#_composition_class.
Those links, recognised by the renderer's ``wt-name`` wrapper, go to the
attribute's element on the class page, e.g.
StructureDefinition-COMPOSITION.html#COMPOSITION.category (or the class page,
if the package has no such element).

Standard library only. Usage: python scripts/LinkTypesToBaseIG.py [--help]
"""

import argparse
import glob
import json
import os
import re
import sys

from ig_info import base_package_dir

DEFAULT_BASE_URL = "https://build.fhir.org/ig/FHIR/openehr-base-ig/en/"
SD_PREFIX = "http://openehr.org/fhir/StructureDefinition/"

# An <a> element whose href points to the openEHR specifications or is an
# unresolved openehr.base canonical, and whose content is plain text.
ANCHOR_RE = re.compile(
    r'(<a\b[^>]*?\bhref=")'
    r'(https://specifications\.openehr\.org/[^"]*|\?sd-src\?#' + re.escape(SD_PREFIX) + r'[^"]*)'
    r'("[^>]*>)([^<]*)(</a>)'
)
TYPE_TEXT_RE = re.compile(r"\s*(?:" + re.escape(SD_PREFIX) + r")?([A-Za-z][A-Za-z0-9_-]*)\s*")
# An RM attribute link from the WebTemplate renderer: inside span.wt-name, to the declaring class
ATTRIBUTE_RE = re.compile(
    r'(class="wt-name"><a\b[^>]*?\bhref=")'
    r'https://specifications\.openehr\.org/[^"#]*#_([a-z0-9_]+)_class'
    r'("[^>]*>)([^<]*)(</a>)'
)


def load_type_pages(package_dir):
    """Map RM type name (DV_TEXT) to its page in the base IG (StructureDefinition-DV-TEXT.html),
    and each type's page to the element paths (COMPOSITION.category) it defines."""
    pages = {}
    elements = {}
    for path in glob.glob(os.path.join(package_dir, "StructureDefinition-*.json")):
        with open(path, encoding="utf-8") as f:
            sd = json.load(f)
        if sd.get("kind") != "logical":
            continue
        page = "StructureDefinition-%s.html" % sd["id"]
        pages[sd["name"]] = page
        pages[sd["id"]] = page  # canonicals use the id form (DV-TEXT)
        elements[page] = {e.get("path") for e in sd.get("snapshot", sd.get("differential", {})).get("element", [])}
    return pages, elements


def rewrite_attributes(html, pages, elements, base_url):
    count = 0

    def repl(m):
        nonlocal count
        cls, text = m.group(2).upper(), m.group(4)
        page = pages.get(cls)
        if page is None:
            return m.group(0)
        anchor = "%s.%s" % (cls, text.strip().lower())  # the name is shown capitalised (Language)
        target = page + ("#" + anchor if anchor in elements.get(page, ()) else "")
        count += 1
        return m.group(1) + base_url + target + m.group(3) + text + m.group(5)

    return ATTRIBUTE_RE.sub(repl, html), count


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

    package_dir = args.package or base_package_dir(repo)
    if not os.path.isdir(package_dir):
        sys.exit("openehr.base package not found at %s (build the IG first, or pass --package)" % package_dir)

    pages, elements = load_type_pages(package_dir)
    if not pages:
        sys.exit("no logical models found in %s" % package_dir)
    base_url = args.base_url if args.base_url.endswith("/") else args.base_url + "/"

    files = links = 0
    for path in glob.glob(os.path.join(args.output, "**", "*.html"), recursive=True):
        with open(path, encoding="utf-8") as f:
            html = f.read()
        new, n = rewrite(html, pages, base_url)
        new, m = rewrite_attributes(new, pages, elements, base_url)
        n += m
        if n:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
            files += 1
            links += n
    print("LinkTypesToBaseIG: %d links in %d files now point to %s" % (links, files, base_url))


if __name__ == "__main__":
    main()
