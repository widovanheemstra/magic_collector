# 31: Decide on removing card images from the git history

**What to build:** The 45 card images were pushed to the public GitHub repo (`origin/master`, `origin/feature/updates-and-features`). Ticket 05 removes them going forward. Removing them from the history needs `git filter-repo` and a force push, which changes all commit hashes and breaks existing clones and the fork link. Options: (a) rewrite history, (b) make the GitHub repo private for now, (c) only remove going forward.

**Blocked by:** 05

**Status:** needs-info

**Requirements:** C10; Q8

## Acceptance criteria

- [ ] Owner decides (a), (b) or (c) and records it here
- [ ] If (a): owner runs the rewrite and force push (an agent may prepare the exact commands); all branches cleaned; collaborators told to re-clone
- [ ] If (b): owner changes the repository visibility on GitHub

## Comments

