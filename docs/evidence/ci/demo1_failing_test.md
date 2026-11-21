# CI Gate Evidence: Blocked PR on Test Failure (Demo 1)

## Summary
- **Pull Request**: [PR #15](https://github.com/Abdulrehman1978/sentinel/pull/15)
- **Branch**: `demo/failing-test` -> `feat/phase-3-ci`
- **GitHub Actions Run ID**: `44904666103`
- **Trigger**: `pull_request`
- **Overall Run Conclusion**: `failure` (Blocked)
- **Downstream Actions**: `Container Build, Scan, SBOM & Push` skipped.

## Job Results Table
| Job Name | Status | Conclusion |
|---|---|---|
| Unit & Skew Tests | completed | **failure** |
| Lint & Type Analysis | completed | **failure** |
| PostgreSQL Integration Tests | completed | **success** |
| Secret & IaC Security Scan | completed | **success** |
| Container Build, Scan, SBOM & Push | completed | **skipped** |

## Root Cause & Failure Traceback
The PR introduced a deliberate regression in `tests/unit/test_metrics.py`:
```python
def test_deliberate_ci_failure_for_demo() -> None:
    assert False, "DELIBERATE CI GATE FAILURE: Regression detected by test suite"
```

### Raw Job Log Snippet (Job ID: 136847560087)
```text
2026-11-21T12:36:01.7145620Z TOTAL                                           886     96    89%
2026-11-21T12:36:01.7146358Z Required test coverage of 80% reached. Total coverage: 89.16%
2026-11-21T12:36:01.7147140Z =========================== short test summary info ============================
2026-11-21T12:36:01.7148883Z FAILED tests/unit/test_metrics.py::test_deliberate_ci_failure_for_demo - AssertionError: DELIBERATE CI GATE FAILURE: Regression detected by test suite
2026-11-21T12:36:01.7150170Z assert False
2026-11-21T12:36:01.7150785Z 1 failed, 59 passed, 9 warnings in 13.66s
2026-11-21T12:36:02.3594944Z ##[error]Process completed with exit code 1.
2026-11-21T12:36:02.3745952Z Post job cleanup.
2026-11-21T12:36:02.4810326Z [command]/usr/bin/git version
2026-11-21T12:36:02.4880185Z git version 2.56.1
2026-11-21T12:36:02.4974468Z Temporarily overriding HOME='/home/runner/work/_temp/98285d61-a219-4338-a664-e382001f3f41' before making global git config changes
2026-11-21T12:36:02.4993653Z Adding repository directory to the temporary git global config as a safe directory
2026-11-21T12:36:02.5049272Z [command]/usr/bin/git config --global --add safe.directory /home/runner/work/sentinel/sentinel
2026-11-21T12:36:02.5108928Z Removing SSH command configuration
2026-11-21T12:36:02.5109753Z [command]/usr/bin/git config --local --name-only --get-regexp core\.sshCommand
2026-11-21T12:36:02.5112593Z [command]/usr/bin/git submodule foreach --recursive sh -c "git config --local --name-only --get-regexp 'core\.sshCommand' && git config --local --unset-all 'core.sshCommand' || :"
2026-11-21T12:36:02.5520692Z Removing HTTP extra header
2026-11-21T12:36:02.5533338Z [command]/usr/bin/git config --local --name-only --get-regexp http\.https\:\/\/github\.com\/\.extraheader
2026-11-21T12:36:02.5622365Z [command]/usr/bin/git submodule foreach --recursive sh -c "git config --local --name-only --get-regexp 'http\.https\:\/\/github\.com\/\.extraheader' && git config --local --unset-all 'http.https://github.com/.extraheader' || :"
2026-11-21T12:36:02.6389891Z Removing includeIf entries pointing to credentials config files
2026-11-21T12:36:02.6391050Z [command]/usr/bin/git config --local --name-only --get-regexp ^includeIf\.gitdir:
2026-11-21T12:36:02.6471072Z includeif.gitdir:/home/runner/work/sentinel/sentinel/.git.path
2026-11-21T12:36:02.6475163Z includeif.gitdir:/home/runner/work/sentinel/sentinel/.git/worktrees/*.path
2026-11-21T12:36:02.6488555Z includeif.gitdir:/github/workspace/.git.path
2026-11-21T12:36:02.6506805Z includeif.gitdir:/github/workspace/.git/worktrees/*.path
2026-11-21T12:36:02.6509678Z [command]/usr/bin/git config --local --get-all includeif.gitdir:/home/runner/work/sentinel/sentinel/.git.path
2026-11-21T12:36:02.6553201Z /home/runner/work/_temp/git-credentials-673d3703-5882-471f-b36f-52b69c657dd5.config
2026-11-21T12:36:02.6588926Z [command]/usr/bin/git config --local --unset includeif.gitdir:/home/runner/work/sentinel/sentinel/.git.path \/home\/runner\/work\/_temp\/git\-credentials\-673d3703\-5882\-471f\-b36f\-52b69c657dd5\.config
2026-11-21T12:36:02.6682448Z [command]/usr/bin/git config --local --get-all includeif.gitdir:/home/runner/work/sentinel/sentinel/.git/worktrees/*.path
2026-11-21T12:36:02.6740991Z /home/runner/work/_temp/git-credentials-673d3703-5882-471f-b36f-52b69c657dd5.config
2026-11-21T12:36:02.6779608Z [command]/usr/bin/git config --local --unset includeif.gitdir:/home/runner/work/sentinel/sentinel/.git/worktrees/*.path \/home\/runner\/work\/_temp\/git\-credentials\-673d3703\-5882\-471f\-b36f\-52b69c657dd5\.config
2026-11-21T12:36:02.6849437Z [command]/usr/bin/git config --local --get-all includeif.gitdir:/github/workspace/.git.path
2026-11-21T12:36:02.6880718Z /github/runner_temp/git-credentials-673d3703-5882-471f-b36f-52b69c657dd5.config
2026-11-21T12:36:02.6905404Z [command]/usr/bin/git config --local --unset includeif.gitdir:/github/workspace/.git.path \/github\/runner_temp\/git\-credentials\-673d3703\-5882\-471f\-b36f\-52b69c657dd5\.config
2026-11-21T12:36:02.6997753Z [command]/usr/bin/git config --local --get-all includeif.gitdir:/github/workspace/.git/worktrees/*.path
2026-11-21T12:36:02.7033929Z /github/runner_temp/git-credentials-673d3703-5882-471f-b36f-52b69c657dd5.config
2026-11-21T12:36:02.7079649Z [command]/usr/bin/git config --local --unset includeif.gitdir:/github/workspace/.git/worktrees/*.path \/github\/runner_temp\/git\-credentials\-673d3703\-5882\-471f\-b36f\-52b69c657dd5\.config
2026-11-21T12:36:02.7139145Z [command]/usr/bin/git submodule foreach --recursive git config --local --show-origin --name-only --get-regexp remote.origin.url
2026-11-21T12:36:02.7441346Z Removing credentials config '/home/runner/work/_temp/git-credentials-673d3703-5882-471f-b36f-52b69c657dd5.config'
2026-11-21T12:36:02.7604234Z Cleaning up orphan processes
```

## Gate Enforcement Verification
1. The `Unit & Skew Tests` job detected the regression and exited with code 1.
2. The GitHub Actions workflow marked the check as **failure**.
3. Dependent jobs (`Container Build, Scan, SBOM & Push`) were skipped automatically via `needs: [lint-and-type, unit-and-skew-tests, ...]`.
4. Merge is strictly blocked.
