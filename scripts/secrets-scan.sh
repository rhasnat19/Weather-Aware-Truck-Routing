#!/bin/sh
# Fails when a key-shaped string sits in a file git can see. Prints file names only, never the match.
# With TOMTOM_API_KEY set in the environment, also fails when that exact value is in any such file
# or in the built frontend. Usage: secrets-scan.sh [directory]
set -eu
cd "${1:-.}"

if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  scope="--untracked"
else
  scope="--no-index"
fi

# Text files only; lockfiles hold package hashes, which are key-shaped by nature.
list_files() {
  git grep $scope -lIz -e '' -- . ':!*.lock' ':!*package-lock.json' || true
}

# A folder git ignores has nothing to list, and that must not read as a clean scan.
if [ -z "$(list_files | tr '\0' '\n' | head -1)" ]; then
  echo "secrets-scan: nothing to scan here (is the folder ignored by git?)"
  exit 2
fi

# A token is a run of letters and digits holding both. It is key-shaped when it has 32 or more
# characters, or 20 or more on a line that names a credential, or 16 or more as a URL credential.
# Hyphenated values are the project's convention for fakes and never match; nor do checksums.
# LC_ALL=C: awk reads bytes, so invalid UTF-8 cannot stop the scan or make awk echo a line.
shaped=$(list_files | LC_ALL=C xargs -0 awk '
  # awk would take a file named a=b for a variable assignment, and one named - for stdin.
  BEGIN {
    for (i = 1; i < ARGC; i++)
      if (ARGV[i] == "-" || ARGV[i] ~ /^[A-Za-z_][A-Za-z0-9_]*=/) ARGV[i] = "./" ARGV[i]
  }
  function key_shaped(line,    lower, named, in_url, count, parts, i, part, size) {
    if (line ~ /-----BEGIN [A-Z ]*PRIVATE KEY/) return 1
    lower = tolower(line)
    named = lower ~ /key|token|secret|passw|auth|bearer|appid|credential|tomtom/
    in_url = lower ~ /[?&;]([a-z_-]*key|[a-z_-]*token|appid)(=|%3d)/
    count = split(line, parts, /[^A-Za-z0-9]+/)
    for (i = 1; i <= count; i++) {
      part = parts[i]
      size = length(part)
      if (size < 16 || part !~ /[0-9]/ || part !~ /[A-Za-z]/) continue
      # SHA-1 and SHA-256 checksums are not keys.
      if ((size == 40 || size == 64) && part ~ /^[0-9a-f]+$/) continue
      if (size >= 32 || (size >= 20 && named) || in_url) return 1
    }
    # Well-known credential prefixes count at their own lengths, with or without hyphens.
    count = split(line, parts, /[^A-Za-z0-9_-]+/)
    for (i = 1; i <= count; i++) {
      part = parts[i]
      size = length(part)
      if (size == 20 && part ~ /^(AKIA|ASIA)[0-9A-Z]+$/) return 1
      if (size >= 35 && part ~ /^AIza/) return 1
      if (size >= 24 && part ~ /^sk-/ && part ~ /[0-9]/) return 1
      if (size >= 20 && part ~ /^(sk|rk|pk)_(live|test)_/) return 1
      if (size >= 30 && part ~ /^(gh[pousr]_|github_pat_)/) return 1
      if (size >= 20 && part ~ /^xox[a-z]-/) return 1
    }
    return 0
  }
  FNR == 1 { flagged = 0 }
  flagged { next }
  /secrets-scan: allow/ { next }
  key_shaped($0) { print FILENAME; flagged = 1 }
') || {
  echo "secrets-scan: the scan could not finish" >&2
  exit 2
}

# git grep exits 1 for "no match"; any other failure must not read as "not found".
search_key() {
  printf '%s\n' "$key" | git grep "$1" -lF -f - -- "$2" || [ $? -eq 1 ]
}
key_search_failed() {
  echo "secrets-scan: the key search could not finish" >&2
  exit 2
}

key="${TOMTOM_API_KEY:-}"
exact=""
built=""
build_searched=""
key_skipped=""
if [ "${#key}" -ge 8 ]; then
  exact=$(search_key "$scope" .) || key_search_failed
  # The build output is ignored by git, so it is searched on its own.
  if [ -d frontend/dist ]; then
    built=$(search_key --no-index frontend/dist) || key_search_failed
    build_searched=yes
  fi
elif [ -n "${TOMTOM_API_KEY+set}" ]; then
  key_skipped=yes
fi

if [ -n "$shaped" ] || [ -n "$exact" ] || [ -n "$built" ]; then
  [ -n "$shaped" ] && { echo "Key-shaped string found in:"; echo "$shaped"; }
  [ -n "$exact" ] && { echo "The key in TOMTOM_API_KEY appears in:"; echo "$exact"; }
  [ -n "$built" ] && { echo "The key in TOMTOM_API_KEY appears in the built frontend:"; echo "$built"; }
  exit 1
fi
if [ -n "$build_searched" ]; then
  echo "secrets-scan: no key-shaped strings, and the key in TOMTOM_API_KEY is in no file git can see or in frontend/dist"
elif [ "${#key}" -ge 8 ]; then
  echo "secrets-scan: no key-shaped strings, and the key in TOMTOM_API_KEY is in no file git can see (no frontend/dist here to search)"
elif [ -n "$key_skipped" ]; then
  echo "secrets-scan: no key-shaped strings; the exact-key check was skipped: TOMTOM_API_KEY is empty or under 8 characters"
else
  echo "secrets-scan: no key-shaped strings in tracked or untracked files"
fi
