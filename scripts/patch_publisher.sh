#!/bin/bash
# Patch the IG Publisher jar with the WebTemplate renderer from patches/WebTemplateRenderer.java.
#
# The renderer is one class of org.hl7.fhir.core (org.hl7.fhir.services.renderers.WebTemplateRenderer).
# This compiles the vendored copy against the publisher jar itself and replaces the class inside it,
# so no Maven build of org.hl7.fhir.core is needed. See WEBTEMPLATE-RENDERING.md.
#
# Usage: scripts/patch_publisher.sh [publisher.jar]   (default: input-cache/publisher.jar)
#
# PATCH_RENDERER=1 (default)  patch, and fail if the patch does not compile
# PATCH_RENDERER=optional     patch, but on failure warn and leave the stock jar in place
# PATCH_RENDERER=0            do nothing (stock renderer)
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"
jar="${1:-$repo/input-cache/publisher.jar}"
src="$repo/patches/WebTemplateRenderer.java"
class_path="org/hl7/fhir/services/renderers"
stamp="$jar.patch"
mode="${PATCH_RENDERER:-1}"

# shellcheck disable=SC1091
. "$repo/patches/patch.env"

if [ "$mode" = "0" ]; then
  echo "PATCH_RENDERER=0: using the stock WebTemplate renderer"
  rm -f "$stamp"
  exit 0
fi
if [ ! -f "$jar" ]; then
  echo "IG Publisher not found at $jar. Run ./_updatePublisher.sh first." >&2
  exit 1
fi

# Skip when this exact jar was already patched with this exact source
src_sum="$(sha256sum "$src" | cut -d' ' -f1)"
if [ -f "$stamp" ] && grep -qx "source=$src_sum" "$stamp" \
   && grep -qx "jar=$(sha256sum "$jar" | cut -d' ' -f1)" "$stamp"; then
  echo "IG Publisher already patched ($(grep '^renderer=' "$stamp" | cut -d= -f2-))"
  exit 0
fi

fail() {
  if [ "$mode" = "optional" ]; then
    echo "::warning::WebTemplate renderer patch failed ($1): building with the stock renderer" >&2
    rm -f "$stamp"
    exit 0
  fi
  echo "WebTemplate renderer patch failed: $1" >&2
  echo "Set PATCH_RENDERER=0 to build with the stock renderer." >&2
  exit 1
}

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/src" "$work/classes"

# The vendored file is a byte-exact copy of upstream, which has CRLF line endings: normalise first.
tr -d '\r' < "$src" > "$work/WebTemplateRenderer.java.lf"
# Lombok is not run here (-proc:none): replace @Slf4j by the logger field it would generate.
# Fail if the source no longer looks as expected, rather than compile something else.
[ "$(grep -cx '@Slf4j' "$work/WebTemplateRenderer.java.lf")" = "1" ] || fail "expected exactly one '@Slf4j' line in $src"
sed -e '/^import lombok\.extern\.slf4j\.Slf4j;$/d' \
    -e '/^@Slf4j$/d' \
    -e 's/^\(public class WebTemplateRenderer extends ResourceRenderer {\)$/\1\n  private static final org.slf4j.Logger log = org.slf4j.LoggerFactory.getLogger(WebTemplateRenderer.class);/' \
    "$work/WebTemplateRenderer.java.lf" > "$work/src/WebTemplateRenderer.java"
grep -q 'LoggerFactory.getLogger(WebTemplateRenderer.class)' "$work/src/WebTemplateRenderer.java" \
  || fail "could not add the logger field (class declaration changed?)"

echo "Compiling WebTemplateRenderer ($RENDERER_REPO@${RENDERER_SHA:0:8}) against $(basename "$jar")"
javac --release 17 -nowarn -proc:none -encoding UTF-8 -cp "$jar" -d "$work/classes" \
      "$work/src/WebTemplateRenderer.java" 2>&1 | grep -v '^Note: ' || true
[ -f "$work/classes/$class_path/WebTemplateRenderer.class" ] || fail "compilation failed"

# Patch a copy, then swap it in, so a failure never leaves a half-patched jar
cp "$jar" "$work/publisher.jar"
(cd "$work/classes" && jar uf "$work/publisher.jar" "$class_path"/WebTemplateRenderer*.class) || fail "jar update failed"
unzip -p "$work/publisher.jar" "$class_path/WebTemplateRenderer.class" \
  | cmp -s - "$work/classes/$class_path/WebTemplateRenderer.class" || fail "patched class not found in the jar"
mv "$work/publisher.jar" "$jar"

cat > "$stamp" <<EOF
renderer=$RENDERER_REPO@$RENDERER_SHA
source=$src_sum
jar=$(sha256sum "$jar" | cut -d' ' -f1)
EOF
echo "Patched $jar with the WebTemplate renderer from $RENDERER_REPO@${RENDERER_SHA:0:8}"
