# Workflow

All needed information about the [Git](https://git-scm.com) workflow.

## Creating a new branch

In the best case, the branch should have a short summary. This avoids conflicts with other branches that may contain
similar changes.

- `git checkout -b add-ingestion-worker main` - create a new branch from the **main** branch

## Commit messages for pull requests

These commit messages are based on [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0).

- build: changes that affect the build system or external dependencies
- ci: changes to CI configuration files and scripts
- docs: documentation-only changes
- feat: a new feature
- fix: a bug fix
- perf: a code change that improves performance
- refactor: a code change that neither fixes a bug nor adds a feature
- revert: changes that have been reverted
- test: adding missing tests or correcting existing tests
- BREAKING CHANGE/BREAKING CHANGES: commits that contain **BREAKING CHANGE** or **BREAKING CHANGES** in the body will
  be considered breaking changes

## Creating a pull request

After pushing your branch, create a pull request for review and CI. Select the branch you created from as the target
branch. At the moment the default target branch is **main**.
