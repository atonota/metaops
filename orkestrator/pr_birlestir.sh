#!/bin/bash
# Kullanim: pr_birlestir.sh <worktree> <pr>...  (uc PR'daki ucla ayniysa --no-ff birlestirir)
W=$1; shift; cd "$W" || exit 1
for pr in "$@"; do
  read -r hr ho title <<<"$(gh pr view $pr -R karacaismail/frappesetup --json headRefName,headRefOid,title -q '.headRefName+" "+.headRefOid+" "+.title')"
  git fetch -q origin "refs/heads/$hr" || { echo "PR $pr: dal alinamadi"; continue; }
  [ "$(git rev-parse FETCH_HEAD)" = "$ho" ] || { echo "PR $pr: uc farkli"; continue; }
  if env -u GIT_COMMITTER_NAME -u GIT_COMMITTER_EMAIL git merge --no-ff -m "Birleştir: $title (PR #$pr)" FETCH_HEAD >/dev/null 2>&1; then
    echo "PR $pr birlesti $(git rev-parse --short HEAD)"
  else git merge --abort 2>/dev/null; echo "PR $pr CAKISMA"; fi
done
