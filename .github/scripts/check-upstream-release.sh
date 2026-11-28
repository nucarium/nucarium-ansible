#!/bin/sh
# Checks a release of another repository before a workflow pins it. Needs gh,
# signed in through GH_TOKEN with read access to that repository.
#
#   check-upstream-release.sh on-main <owner/repo> <tag>
#       Refuses a tag whose commit is not on that repository's main, so a
#       release made from any other commit is never pinned.
#
#   check-upstream-release.sh has-attestation <owner/repo> <sha256>
#       Prints yes if GitHub holds an attestation for that digest, no if not.
#
#   check-upstream-release.sh attested <owner/repo> <workflow> <tag> <required> <file>...
#       Checks the tag is on main as on-main does, then verifies each file's
#       build attestation: made by exactly <workflow> in that repository
#       (.github/workflows/<name>.yml) run for <tag>, from the commit the tag
#       names now, on a GitHub-hosted runner. A file built while the tag named
#       another commit is refused. A file with no attestation is refused when
#       <required> is yes, and let through with a notice when it is no.
set -eu

fail() {
  echo "::error::$1" >&2
  exit 1
}

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d' ' -f1
  else
    shasum -a 256 "$1" | cut -d' ' -f1
  fi
}

# Prints the commit a tag or branch of $repo names, following annotated tags.
commit_of() {
  ref=$(gh api "repos/$repo/git/ref/$1" --jq '.object.type + " " + .object.sha') ||
    fail "$repo has no $1."
  while :; do
    case $ref in
      "commit "*) printf '%s\n' "${ref#commit }"; return ;;
      "tag "*) ref=$(gh api "repos/$repo/git/tags/${ref#tag }" --jq '.object.type + " " + .object.sha') ;;
      *) fail "$1 in $repo names \"$ref\", not a commit." ;;
    esac
  done
}

# Prints the commit $tag names, after checking it is on main.
commit_on_main() {
  tagged=$(commit_of "tags/$tag") || exit 1
  main=$(commit_of heads/main) || exit 1
  status=$(gh api "repos/$repo/compare/$tagged...$main" --jq .status) ||
    fail "Could not compare $tag with main in $repo."
  case $status in
    ahead | identical) printf '%s\n' "$tagged" ;;
    *) fail "$repo $tag is $tagged, which is not on main ($status). Only a release made from main is pinned." ;;
  esac
}

# Prints yes or no; fails on any answer other than found or not found.
has_attestation() {
  if out=$(gh api "repos/$repo/attestations/sha256:$1" --jq '.attestations | length' 2>&1); then
    if [ "$out" -gt 0 ] 2>/dev/null; then echo yes; else echo no; fi
  else
    case $out in
      *"HTTP 404"*) echo no ;;
      *) fail "Could not ask $repo for attestations: $out" ;;
    esac
  fi
}

command=${1:-}
repo=${2:-}
case $repo in
  */*) ;;
  *) fail "usage: check-upstream-release.sh on-main|has-attestation|attested <owner/repo> ..." ;;
esac

case $command in
  on-main)
    tag=${3:?tag}
    tagged=$(commit_on_main) || exit 1
    echo "$repo $tag is $tagged, on main."
    ;;
  has-attestation)
    has_attestation "${3:?sha256}"
    ;;
  attested)
    workflow=${3:?workflow} tag=${4:?tag} required=${5:?required}
    shift 5
    [ $# -gt 0 ] || fail "No files to check."
    tagged=$(commit_on_main) || exit 1
    for file in "$@"; do
      name=$(basename -- "$file")
      digest=$(sha256 "$file")
      found=$(has_attestation "$digest")
      if [ "$found" = yes ]; then
        gh attestation verify "$file" --repo "$repo" \
          --cert-identity "https://github.com/$repo/$workflow@refs/tags/$tag" \
          --source-ref "refs/tags/$tag" \
          --source-digest "$tagged" \
          --deny-self-hosted-runners >/dev/null ||
          fail "$name has an attestation that does not show it was built by $workflow from $tag ($tagged) in $repo."
        echo "$name was built by $workflow from $tag ($tagged) in $repo."
      elif [ "$required" = yes ]; then
        fail "$name has no attestation, and the release pinned now has one."
      else
        echo "::notice::$name has no attestation."
      fi
    done
    ;;
  *)
    fail "usage: check-upstream-release.sh on-main|has-attestation|attested <owner/repo> ..."
    ;;
esac
