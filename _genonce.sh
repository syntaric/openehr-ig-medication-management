#!/bin/bash
# Build the IG once with the IG Publisher in input-cache/.
# Extra arguments are passed through to the publisher.
set -uo pipefail
cd "$(dirname "$0")"

publisher=./input-cache/publisher.jar

if [ ! -f "$publisher" ]; then
  echo "IG Publisher not found at $publisher. Run ./_updatePublisher.sh first." >&2
  exit 1
fi
if [ ! -f "$publisher.patch" ]; then
  echo "Note: $publisher has no WebTemplate renderer patch (see WEBTEMPLATE-RENDERING.md); run ./_updatePublisher.sh to add it"
fi

# openehr.base fix for WebTemplate node descriptions, then the ValueSets for the WebTemplate input lists
python3 scripts/patch_openehr_base.py || exit 1
python3 scripts/wt_valuesets.py || exit 1

txoption=""
if ! curl -sSf --max-time 10 https://tx.fhir.org > /dev/null 2>&1; then
  echo "Terminology server unreachable: building offline (-tx n/a)"
  txoption="-tx n/a"
fi

export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:-} -Dfile.encoding=UTF-8"
# shellcheck disable=SC2086
java -Xmx6g -jar "$publisher" -ig . $txoption "$@"
status=$?

# Link RM types (DV_TEXT, CLUSTER, ...) to the openEHR base FHIR IG instead of the openEHR specifications
if [ -d output ]; then
  python3 scripts/LinkTypesToBaseIG.py || status=1
fi
exit $status
