#!/bin/sh
# Build json-c the way a platform without uselocale() does (HAVE_USELOCALE
# unset), with json-c's own warnings-as-errors. The gate only builds on Linux
# with uselocale, so code a rewrite puts inside #ifdef HAVE_USELOCALE, or a
# helper it defines only there, is never compiled by the gate.
#
# Usage: ci/build_without_uselocale.sh [json-c source dir] [build dir]
# Exit codes: 0 it builds, 1 it does not, 2 the build could not be set up.
set -u
src=${1:-json-c}
out=${2:-.build/no-uselocale}
mkdir -p "$out" || exit 2
if ! cmake -S "$src" -B "$out" -DHAVE_USELOCALE= -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTING=OFF >"$out/cmake.log" 2>&1; then
    echo "cmake could not configure $src:"; tail -20 "$out/cmake.log"; exit 2
fi
if ! grep -q '^/\* #undef HAVE_USELOCALE \*/' "$out/config.h"; then
    echo "HAVE_USELOCALE is still defined in $out/config.h: this build would prove nothing"; exit 2
fi
if cmake --build "$out" --target json-c -j 2 >"$out/build.log" 2>&1; then
    echo "BUILDS WITHOUT USELOCALE"
    exit 0
fi
echo "DOES NOT BUILD WITHOUT USELOCALE:"
grep -E 'error' "$out/build.log" | head -20
exit 1
