#!/bin/bash
# Download the HL7 FHIR IG Publisher into input-cache/ and patch its WebTemplate renderer.
# Usage: ./_updatePublisher.sh [version]
#   version: a release tag of https://github.com/HL7/fhir-ig-publisher, or "latest".
#            Default: PUBLISHER_VERSION from the environment, else the version pinned in patches/patch.env.
# PATCH_RENDERER (1, optional or 0) is passed on to scripts/patch_publisher.sh.
set -euo pipefail

cd "$(dirname "$0")"
# shellcheck disable=SC1091
pinned="$(. patches/patch.env && echo "$PUBLISHER_VERSION")"
version="${1:-${PUBLISHER_VERSION:-$pinned}}"
input_cache_path=./input-cache
publisher_jar=publisher.jar

if [ "$version" = "latest" ]; then
  url="https://github.com/HL7/fhir-ig-publisher/releases/latest/download/$publisher_jar"
else
  url="https://github.com/HL7/fhir-ig-publisher/releases/download/$version/$publisher_jar"
fi
if [ "$version" != "$pinned" ]; then
  echo "Note: $version is not the publisher version pinned in patches/patch.env ($pinned)"
fi

mkdir -p "$input_cache_path"
echo "Downloading IG Publisher ($version) from $url"
curl -fsSL --retry 5 --speed-limit 50000 --speed-time 60 -o "$input_cache_path/$publisher_jar.download" "$url"
mv "$input_cache_path/$publisher_jar.download" "$input_cache_path/$publisher_jar"
echo "Saved to $input_cache_path/$publisher_jar"

scripts/patch_publisher.sh "$input_cache_path/$publisher_jar"
