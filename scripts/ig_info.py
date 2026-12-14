"""Facts about this IG that the build scripts share: the ImplementationGuide resource,
its canonical, and the openehr.base package it depends on. Standard library only."""

import glob
import os
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FHIR_NS = {"f": "http://hl7.org/fhir"}
BASE_PACKAGE = "openehr.base"


def ig_root(repo=ROOT):
    """The parsed ImplementationGuide resource in input/*.xml."""
    for path in sorted(glob.glob(os.path.join(repo, "input", "*.xml"))):
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        if root.tag == "{http://hl7.org/fhir}ImplementationGuide":
            return root
    raise SystemExit("no ImplementationGuide resource found in %s" % os.path.join(repo, "input", "*.xml"))


def canonical(repo=ROOT):
    """Canonical base of the IG's resources (the IG url without /ImplementationGuide/...)."""
    url = ig_root(repo).find("f:url", FHIR_NS).get("value")
    return url.split("/ImplementationGuide/")[0]


def base_package_version(repo=ROOT):
    """Version of openehr.base in the ImplementationGuide's dependsOn, or None."""
    for dep in ig_root(repo).findall("f:dependsOn", FHIR_NS):
        pkg = dep.find("f:packageId", FHIR_NS)
        ver = dep.find("f:version", FHIR_NS)
        if pkg is not None and pkg.get("value") == BASE_PACKAGE and ver is not None:
            return ver.get("value")
    return None


def package_cache():
    """The FHIR package cache folder the IG Publisher uses."""
    return os.path.join(os.path.expanduser("~"), ".fhir", "packages")


def base_package_dir(repo=ROOT):
    """The package/ folder of the openehr.base version the IG depends on, in the package cache."""
    version = base_package_version(repo)
    if not version:
        raise SystemExit("%s dependency not found in input/*.xml" % BASE_PACKAGE)
    return os.path.join(package_cache(), "%s#%s" % (BASE_PACKAGE, version), "package")
