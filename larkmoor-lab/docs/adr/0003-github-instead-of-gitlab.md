# ADR-0003: GitHub and GitHub Actions instead of GitLab

| | |
|---|---|
| Status | Accepted (2026-12-05, by the user) |
| Related | [ADR-0002](0002-source-data-delivery.md), [project plan task 1.3](../project-plan.md) |

## Context
The brief (sections 5, 7, 8 and 11) specifies a GitLab project `larkmoor-assistant-<id>` in the workshop GitLab group, with a GitLab CI/CD pipeline. The user decided to use the existing GitHub repository instead: `AlokSingh8489/participant-pack` (private, default branch `main`). Claude Code already has access to it through the `gh` CLI. The data pack (`data/`) is already committed there.

## Options
1. **GitLab, as the brief says.** Matches the brief, and reviewers expect GitLab pipeline history. It needs the workshop GitLab project and runner, which are not set up yet.
2. **The existing GitHub repo with GitHub Actions.** Available now and already holds the data. CI is GitHub Actions with repository secrets.

## Decision
**Option 2.** The engineering rules carry over unchanged:

| Brief rule | How it holds on GitHub |
|---|---|
| Tests run on every push | Workflow `ci.yml` runs on every push and pull request: lint, unit tests, `bundle validate` |
| Deploy only from `main`, never by hand | The `deploy` job runs only on pushes to `main`. Changes reach `main` through pull requests. |
| No secrets in Git | `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET` are GitHub Actions repository secrets. A fourth, `DATABRICKS_DEVELOPER_USER`, holds the developer's workspace user name, so it is not written in the repo either (added in PR #4 for the developer's own grants) |
| Declarative Automation Bundles, 1 target | Unchanged: `databricks bundle validate`, then `databricks bundle deploy -t workshop` |

## Consequences
- **Assessment risk:** reviewers are told to look for a GitLab project with Reporter access for `ai-native-reviewers`. The submission must explain the switch and give reviewers access to the GitHub repo instead (as collaborators, since the repo is private). Confirm with the organisers that GitHub is acceptable before submission.
- Repo layout: the bundle root is `larkmoor-lab/`, so `bundle deploy` syncs only project files, not the credentials PDF or other pack files at the repo root. The workflow lives at `.github/workflows/ci.yml` (GitHub requires this path). `data/` stays at the repo root and CI uploads it (ADR-0002).
- Pushing workflow files needs the `workflow` scope on the `gh` token.
- If GitLab becomes required later, the bundle and tests move unchanged; only the CI file needs rewriting as `.gitlab-ci.yml`.

## Status at 2026-12-14
- Every deploy since PR #1 has run through `ci.yml` on `main`; nothing has been deployed by hand.
- **Still open:** the organisers have not yet confirmed that GitHub is accepted, and reviewers are not yet collaborators on the repo (project plan task 4.7). Both are needed before submission.
