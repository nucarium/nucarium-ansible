#!/bin/sh
# Tests for check-upstream-release.sh, against a stand-in for gh that answers
# from files.
#
#   sh .github/scripts/test/check-upstream-release.test.sh
set -eu

script=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)/check-upstream-release.sh
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
failures=0

mkdir "$work/bin" "$work/gh"
# The stand-in answers each API path from a file named after it, with / as _.
# A file ending in .error is an HTTP error. `attestation verify` records its
# arguments, and passes when the file built-from exists and is asked for the
# commit it holds: the commit the attestation says the archive was built from.
cat >"$work/bin/gh" <<'STUB'
#!/bin/sh
state=$FAKE_GH
if [ "$1" = attestation ]; then
  echo "$*" >>"$state/verify-calls"
  [ -e "$state/built-from" ] || exit 1
  case " $* " in
    *" --source-digest $(cat "$state/built-from") "*) exit 0 ;;
    *) exit 1 ;;
  esac
fi
[ "$1" = api ] || exit 9
key=$(printf '%s' "$2" | tr '/:' '__')
if [ -e "$state/$key.error" ]; then
  cat "$state/$key.error" >&2
  exit 1
fi
if [ -e "$state/$key" ]; then
  cat "$state/$key"
  exit 0
fi
echo "gh: Not Found (HTTP 404)" >&2
exit 1
STUB
chmod +x "$work/bin/gh"
export FAKE_GH="$work/gh" PATH="$work/bin:$PATH"

answer() { printf '%s\n' "$2" >"$work/gh/$(printf '%s' "$1" | tr '/:' '__')"; }
reset() { rm -f "$work/gh"/*; }

# expect <pass|fail> <description> <args>...
expect() {
  want=$1 what=$2
  shift 2
  if out=$(sh "$script" "$@" 2>&1); then got=pass; else got=fail; fi
  if [ "$got" = "$want" ]; then
    echo "ok   $what"
  else
    echo "FAIL $what: wanted $want, got $got: $out"
    failures=$((failures + 1))
  fi
}

repo=owner/upstream
main=1111111111111111111111111111111111111111
tagged=2222222222222222222222222222222222222222

on_main() {
  reset
  answer "repos/$repo/git/ref/heads/main" "commit $main"
  answer "repos/$repo/git/ref/tags/v1.2.3" "commit $tagged"
  answer "repos/$repo/compare/$tagged...$main" "$1"
}

on_main ahead
expect pass "a tag behind main" on-main "$repo" v1.2.3
on_main identical
expect pass "a tag at main" on-main "$repo" v1.2.3
on_main diverged
expect fail "a tag on a branch that left main" on-main "$repo" v1.2.3
on_main behind
expect fail "a tag ahead of main" on-main "$repo" v1.2.3

on_main ahead
answer "repos/$repo/git/ref/tags/v1.2.3" "tag 3333333333333333333333333333333333333333"
answer "repos/$repo/git/tags/3333333333333333333333333333333333333333" "commit $tagged"
expect pass "an annotated tag is followed to its commit" on-main "$repo" v1.2.3

on_main ahead
rm "$work/gh/repos_${repo%%/*}_${repo#*/}_git_ref_tags_v1.2.3"
expect fail "a tag that does not exist" on-main "$repo" v1.2.3

# Attestations, for one file.
printf 'archive' >"$work/archive.tar.gz"
digest=$(if command -v sha256sum >/dev/null 2>&1; then sha256sum "$work/archive.tar.gz"; else shasum -a 256 "$work/archive.tar.gz"; fi | cut -d' ' -f1)
attest() { expect "$1" "$2" attested "$repo" .github/workflows/binaries.yml v1.2.3 "$3" "$work/archive.tar.gz"; }
attestation_key="repos_owner_upstream_attestations_sha256_$digest"

on_main ahead
attest pass "no attestation, none required" no
attest fail "no attestation, one required" yes

on_main ahead
answer "repos/$repo/attestations/sha256:$digest" 1
echo "$tagged" >"$work/gh/built-from"
attest pass "an attestation that verifies" yes
if grep -q -- "--cert-identity https://github.com/$repo/.github/workflows/binaries.yml@refs/tags/v1.2.3 --source-ref refs/tags/v1.2.3 --source-digest $tagged --deny-self-hosted-runners" "$work/gh/verify-calls"; then
  echo "ok   verifies the exact workflow, the tag, the tagged commit and the runner"
else
  echo "FAIL verify was called with: $(cat "$work/gh/verify-calls")"
  failures=$((failures + 1))
fi

rm "$work/gh/built-from"
attest fail "an attestation that does not verify" no

# Built and attested while the tag named another commit, then the tag moved
# onto main.
echo 4444444444444444444444444444444444444444 >"$work/gh/built-from"
attest fail "an archive built before the tag moved onto main" yes

on_main diverged
answer "repos/$repo/attestations/sha256:$digest" 1
echo "$tagged" >"$work/gh/built-from"
attest fail "an attested archive from a tag that is not on main" yes

on_main ahead
printf 'gh: Server Error (HTTP 500)\n' >"$work/gh/$attestation_key.error"
attest fail "an error asking for attestations is not taken as none" no

reset
answer "repos/$repo/attestations/sha256:$digest" 1
expect pass "has-attestation says yes" has-attestation "$repo" "$digest"
out=$(sh "$script" has-attestation "$repo" "$digest")
[ "$out" = yes ] || { echo "FAIL has-attestation printed $out"; failures=$((failures + 1)); }
reset
out=$(sh "$script" has-attestation "$repo" "$digest")
[ "$out" = no ] || { echo "FAIL has-attestation printed $out for none"; failures=$((failures + 1)); }

[ "$failures" -eq 0 ] || { echo "$failures failed"; exit 1; }
