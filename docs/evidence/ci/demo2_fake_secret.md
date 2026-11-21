# CI Gate Evidence: Blocked PR on Hardcoded Secret Detection (Demo 2)

## Summary
- **Pull Request**: [PR #16](https://github.com/Abdulrehman1978/sentinel/pull/16)
- **Branch**: `demo/fake-secret` -> `feat/phase-3-ci`
- **GitHub Actions Run ID**: `44905014567`
- **Trigger**: `pull_request`
- **Overall Run Conclusion**: `failure` (Blocked)
- **Downstream Actions**: `Container Build, Scan, SBOM & Push` skipped.

## Job Results Table
| Job Name | Status | Conclusion |
|---|---|---|
| PostgreSQL Integration Tests | completed | **success** |
| Secret & IaC Security Scan | completed | **failure** |
| Unit & Skew Tests | completed | **success** |
| Lint & Type Analysis | completed | **failure** |
| Container Build, Scan, SBOM & Push | completed | **skipped** |

## Root Cause & Security Violation
The PR introduced high-entropy credentials into `tests/unit/test_hardcoded_secret_leak.py`:
- Rule `aws-access-token` (AWS Access Key ID)
- Rule `github-pat` (GitHub Personal Access Token)

### Raw Job Log Snippet (Job ID: 136848686834)
```text
﻿2026-11-21T12:40:03.4990278Z Current runner version: '2.338.2'
2026-11-21T12:40:03.5029564Z ##[group]Runner Image Provisioner
2026-11-21T12:40:03.5031001Z Hosted Compute Agent
2026-11-21T12:40:03.5032330Z Version: 20261111.635
2026-11-21T12:40:03.5033398Z Commit: b8a594ea514ff44cadb5342986c68b1eac6e22ed
2026-11-21T12:40:03.5034887Z Build Date: 2026-11-11T01:49:01Z
2026-11-21T12:40:03.5036047Z Worker ID: {2973165c-c2d1-439c-84cb-ac0d4fadd542}
2026-11-21T12:40:03.5037357Z Region: eastus2
2026-11-21T12:40:03.5038347Z Cloud: Azure
2026-11-21T12:40:03.5039235Z ##[endgroup]
2026-11-21T12:40:03.5042116Z ##[group]Operating System
2026-11-21T12:40:03.5043199Z Ubuntu
2026-11-21T12:40:03.5044163Z 24.04.5
2026-11-21T12:40:03.5045120Z LTS
2026-11-21T12:40:03.5046001Z ##[endgroup]
2026-11-21T12:40:03.5047123Z ##[group]Runner Image
2026-11-21T12:40:03.5048183Z Image: ubuntu-24.04
2026-11-21T12:40:03.5049255Z Version: 20261116.376.1
2026-11-21T12:40:03.5051670Z Included Software: https://github.com/actions/runner-images/blob/ubuntu24/20261116.376/images/ubuntu/Ubuntu2404-Readme.md
2026-11-21T12:40:03.5054665Z Image Release: https://github.com/actions/runner-images/releases/tag/ubuntu24%2F20261116.376
2026-11-21T12:40:03.5056384Z ##[endgroup]
2026-11-21T12:40:03.5058306Z ##[group]GITHUB_TOKEN Permissions
2026-11-21T12:40:03.5061013Z Contents: read
2026-11-21T12:40:03.5062479Z Metadata: read
2026-11-21T12:40:03.5063416Z ##[endgroup]
2026-11-21T12:40:03.5066354Z Secret source: Actions
2026-11-21T12:40:03.5067893Z Cache mode: write
2026-11-21T12:40:03.5069272Z Prepare workflow directory
2026-11-21T12:40:03.5589754Z Prepare all required actions
2026-11-21T12:40:03.5660417Z Getting action download info
2026-11-21T12:40:03.7688032Z Download action repository 'actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1' (SHA:3d3c42e5aac5ba805825da76410c181273ba90b1)
2026-11-21T12:40:03.9297079Z Download action repository 'astral-sh/setup-uv@1db35dd8eee11c5894872e0b383ae6c406cf738d' (SHA:1db35dd8eee11c5894872e0b383ae6c406cf738d)
2026-11-21T12:40:04.2854374Z Complete job name: Secret & IaC Security Scan
2026-11-21T12:40:04.3793927Z ##[group]Run actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
2026-11-21T12:40:04.3795031Z with:
2026-11-21T12:40:04.3795489Z   fetch-depth: 0
2026-11-21T12:40:04.3795991Z   repository: Abdulrehman1978/sentinel
2026-11-21T12:40:04.3799999Z   token: ***
2026-11-21T12:40:04.3800452Z   ssh-strict: true
2026-11-21T12:40:04.3800907Z   ssh-user: git
2026-11-21T12:40:04.3801581Z   persist-credentials: true
2026-11-21T12:40:04.3802121Z   clean: true
2026-11-21T12:40:04.3802581Z   sparse-checkout-cone-mode: true
2026-11-21T12:40:04.3803125Z   fetch-tags: false
2026-11-21T12:40:04.3803577Z   show-progress: true
2026-11-21T12:40:04.3804034Z   lfs: false
2026-11-21T12:40:04.3804460Z   submodules: false
2026-11-21T12:40:04.3804929Z   set-safe-directory: true
2026-11-21T12:40:04.3805480Z   allow-unsafe-pr-checkout: false
2026-11-21T12:40:04.3806272Z ##[endgroup]
2026-11-21T12:40:04.7099745Z Syncing repository: Abdulrehman1978/sentinel
2026-11-21T12:40:04.7103234Z ##[group]Getting Git version info
2026-11-21T12:40:04.7104518Z Working directory is '/home/runner/work/sentinel/sentinel'
2026-11-21T12:40:04.7116894Z [command]/usr/bin/git version
2026-11-21T12:40:04.7304750Z git version 2.56.1
2026-11-21T12:40:04.7328760Z ##[endgroup]
2026-11-21T12:40:04.7337179Z Temporarily overriding HOME='/home/runner/work/_temp/e436e645-504c-4f85-a7f2-92ba1703dd89' before making global git config changes
2026-11-21T12:40:04.7339968Z Adding repository directory to the temporary git global config as a safe directory
2026-11-21T12:40:04.7343279Z [command]/usr/bin/git config --global --add safe.directory /home/runner/work/sentinel/sentinel
2026-11-21T12:40:04.7436288Z Deleting the contents of '/home/runner/work/sentinel/sentinel'
2026-11-21T12:40:04.7443272Z ##[group]Determining repository object format
2026-11-21T12:40:04.7464611Z ##[endgroup]
2026-11-21T12:40:04.7475981Z ##[group]Initializing the repository
2026-11-21T12:40:04.7477543Z [command]/usr/bin/git init /home/runner/work/sentinel/sentinel
2026-11-21T12:40:04.7594776Z hint: Using 'master' as the name for the initial branch. This default branch name
2026-11-21T12:40:04.7596188Z hint: will change to "main" in Git 3.0. To configure the initial branch name
2026-11-21T12:40:04.7598299Z hint: to use in all of your new repositories, which will suppress this warning,
2026-11-21T12:40:04.7599786Z hint: call:
2026-11-21T12:40:04.7600749Z hint:
2026-11-21T12:40:04.7613403Z hint: 	git config --global init.defaultBranch <name>
2026-11-21T12:40:04.7614881Z hint:
2026-11-21T12:40:04.7616100Z hint: Names commonly chosen instead of 'master' are 'main', 'trunk' and
2026-11-21T12:40:04.7618011Z hint: 'development'. The just-created branch can be renamed via this command:
2026-11-21T12:40:04.7619430Z hint:
2026-11-21T12:40:04.7620344Z hint: 	git branch -m <name>
2026-11-21T12:40:04.7632488Z hint:
2026-11-21T12:40:04.7633916Z hint: Disable this message with "git config set advice.defaultBranchName false"
2026-11-21T12:40:04.7636341Z Initialized empty Git repository in /home/runner/work/sentinel/sentinel/.git/
2026-11-21T12:40:04.7654665Z [command]/usr/bin/git remote add origin https://github.com/Abdulrehman1978/sentinel
2026-11-21T12:40:04.7689073Z ##[endgroup]
2026-11-21T12:40:04.7699756Z ##[group]Disabling automatic garbage collection
2026-11-21T12:40:04.7702169Z [command]/usr/bin/git config --local gc.auto 0
2026-11-21T12:40:04.7875163Z ##[endgroup]
2026-11-21T12:40:04.7876928Z ##[group]Setting up auth
2026-11-21T12:40:04.7882723Z Removing SSH command configuration
2026-11-21T12:40:04.7900711Z [command]/usr/bin/git config --local --name-only --get-regexp core\.sshCommand
2026-11-21T12:40:04.7976370Z [command]/usr/bin/git submodule foreach --recursive sh -c "git config --local --name-only --get-regexp 'core\.sshCommand' && git config --local --unset-all 'core.sshCommand' || :"
2026-11-21T12:40:04.8437258Z Removing HTTP extra header
2026-11-21T12:40:04.8443985Z [command]/usr/bin/git config --local --name-only --get-regexp http\.https\:\/\/github\.com\/\.extraheader
2026-11-21T12:40:04.8494357Z [command]/usr/bin/git submodule foreach --recursive sh -c "git config --local --name-only --get-regexp 'http\.https\:\/\/github\.com\/\.extraheader' && git config --local --unset-all 'http.https://github.com/.extraheader' || :"
2026-11-21T12:40:04.8764400Z Removing includeIf entries pointing to credentials config files
2026-11-21T12:40:04.8781235Z [command]/usr/bin/git config --local --name-only --get-regexp ^includeIf\.gitdir:
2026-11-21T12:40:04.8818456Z [command]/usr/bin/git submodule foreach --recursive git config --local --show-origin --name-only --get-regexp remote.origin.url
2026-11-21T12:40:04.9080624Z [command]/usr/bin/git config --file /home/runner/work/_temp/git-credentials-903c91bb-ad25-4e85-a7a8-f2960577763d.config http.https://github.com/.extraheader AUTHORIZATION: basic ***
2026-11-21T12:40:04.9232436Z [command]/usr/bin/git config --local includeIf.gitdir:/home/runner/work/sentinel/sentinel/.git.path /home/runner/work/_temp/git-credentials-903c91bb-ad25-4e85-a7a8-f2960577763d.config
2026-11-21T12:40:04.9395329Z [command]/usr/bin/git config --local includeIf.gitdir:/home/runner/work/sentinel/sentinel/.git/worktrees/*.path /home/runner/work/_temp/git-credentials-903c91bb-ad25-4e85-a7a8-f2960577763d.config
2026-11-21T12:40:04.9403539Z [command]/usr/bin/git config --local includeIf.gitdir:/github/workspace/.git.path /github/runner_temp/git-credentials-903c91bb-ad25-4e85-a7a8-f2960577763d.config
2026-11-21T12:40:04.9412066Z [command]/usr/bin/git config --local includeIf.gitdir:/github/workspace/.git/worktrees/*.path /github/runner_temp/git-credentials-903c91bb-ad25-4e85-a7a8-f2960577763d.config
2026-11-21T12:40:04.9418305Z ##[endgroup]
2026-11-21T12:40:04.9420775Z ##[group]Fetching the repository
2026-11-21T12:40:04.9426165Z [command]/usr/bin/git -c protocol.version=2 fetch --no-tags --prune --no-recurse-submodules origin +refs/heads/*:refs/remotes/origin/* +refs/tags/*:refs/tags/* +6561c838793ab6eded487d57fee20246d9779399:refs/remotes/pull/16/merge
2026-11-21T12:40:05.3453386Z From https://github.com/Abdulrehman1978/sentinel
2026-11-21T12:40:05.3455929Z  * [new branch]      demo/fake-secret                         -> origin/demo/fake-secret
2026-11-21T12:40:05.3460145Z  * [new branch]      dependabot/github_actions/actions/checkout-7 -> origin/dependabot/github_actions/actions/checkout-7
2026-11-21T12:40:05.3464604Z  * [new branch]      dependabot/github_actions/astral-sh/setup-uv-7 -> origin/dependabot/github_actions/astral-sh/setup-uv-7
2026-11-21T12:40:05.3468806Z  * [new branch]      dependabot/github_actions/gitleaks/gitleaks-action-3 -> origin/dependabot/github_actions/gitleaks/gitleaks-action-3
2026-11-21T12:40:05.3472990Z  * [new branch]      dependabot/pip/dvc-gte-3.67.1            -> origin/dependabot/pip/dvc-gte-3.67.1
2026-11-21T12:40:05.3476049Z  * [new branch]      dependabot/pip/dvc-s3-gte-3.3.0          -> origin/dependabot/pip/dvc-s3-gte-3.3.0
2026-11-21T12:40:05.3479550Z  * [new branch]      dependabot/pip/mypy-gte-2.4.1            -> origin/dependabot/pip/mypy-gte-2.4.1
2026-11-21T12:40:05.3483449Z  * [new branch]      dependabot/pip/numpy-gte-2.4.6-and-lt-3.0.0 -> origin/dependabot/pip/numpy-gte-2.4.6-and-lt-3.0.0
2026-11-21T12:40:05.3487761Z  * [new branch]      dependabot/pip/pydantic-gte-2.14.3       -> origin/dependabot/pip/pydantic-gte-2.14.3
2026-11-21T12:40:05.3491237Z  * [new branch]      dependabot/pip/pytest-cov-gte-7.1.0      -> origin/dependabot/pip/pytest-cov-gte-7.1.0
2026-11-21T12:40:05.3494958Z  * [new branch]      dependabot/pip/pytest-gte-9.2.0          -> origin/dependabot/pip/pytest-gte-9.2.0
2026-11-21T12:40:05.3497963Z  * [new branch]      dependabot/pip/ruff-gte-0.17.5           -> origin/dependabot/pip/ruff-gte-0.17.5
2026-11-21T12:40:05.3501605Z  * [new branch]      dependabot/pip/scikit-learn-gte-1.9.1    -> origin/dependabot/pip/scikit-learn-gte-1.9.1
2026-11-21T12:40:05.3504905Z  * [new branch]      feat/phase-3-ci                          -> origin/feat/phase-3-ci
2026-11-21T12:40:05.3508052Z  * [new branch]      main                                     -> origin/main
2026-11-21T12:40:05.3510514Z  * [new ref]         6561c838793ab6eded487d57fee20246d9779399 -> pull/16/merge
2026-11-21T12:40:05.3517797Z ##[endgroup]
2026-11-21T12:40:05.3520192Z ##[group]Determining the checkout info
2026-11-21T12:40:05.3524360Z ##[endgroup]
2026-11-21T12:40:05.3526830Z [command]/usr/bin/git sparse-checkout disable
2026-11-21T12:40:05.3533383Z [command]/usr/bin/git config --local --unset-all extensions.worktreeConfig
2026-11-21T12:40:05.3556940Z ##[group]Checking out the ref
2026-11-21T12:40:05.3559434Z [command]/usr/bin/git checkout --progress --force refs/remotes/pull/16/merge
2026-11-21T12:40:05.3698423Z Note: switching to 'refs/remotes/pull/16/merge'.
2026-11-21T12:40:05.3699750Z
2026-11-21T12:40:05.3701246Z You are in 'detached HEAD' state. You can look around, make experimental
2026-11-21T12:40:05.3704628Z changes and commit them, and you can discard any commits you make in this
2026-11-21T12:40:05.3707375Z state without impacting any branches by switching back to a branch.
2026-11-21T12:40:05.3712173Z
2026-11-21T12:40:05.3713799Z If you want to create a new branch to retain commits you create, you may
2026-11-21T12:40:05.3716763Z do so (now or later) by using -c with the switch command. Example:
2026-11-21T12:40:05.3718849Z
2026-11-21T12:40:05.3720111Z   git switch -c <new-branch-name>
2026-11-21T12:40:05.3722169Z
2026-11-21T12:40:05.3723331Z Or undo this operation with:
2026-11-21T12:40:05.3724670Z
2026-11-21T12:40:05.3725581Z   git switch -
2026-11-21T12:40:05.3726571Z
2026-11-21T12:40:05.3727900Z Turn off this advice by setting config variable advice.detachedHead to false
2026-11-21T12:40:05.3729501Z
2026-11-21T12:40:05.3731153Z HEAD is now at 6561c83 Merge af7750adb6364a1eeeb54b405e916f9a670413a3 into d2088d449d31a6c2fb71aef7a62d3cdf606bc37e
2026-11-21T12:40:05.3737311Z ##[endgroup]
2026-11-21T12:40:05.3788558Z [command]/usr/bin/git log -1 --format=%H
2026-11-21T12:40:05.3826793Z 6561c838793ab6eded487d57fee20246d9779399
2026-11-21T12:40:05.4303088Z ##[group]Run astral-sh/setup-uv@1db35dd8eee11c5894872e0b383ae6c406cf738d
2026-11-21T12:40:05.4304190Z with:
2026-11-21T12:40:05.4304906Z   version: 0.13.9
2026-11-21T12:40:05.4305660Z   activate-environment: false
2026-11-21T12:40:05.4306464Z   no-project: false
2026-11-21T12:40:05.4307325Z   working-directory: /home/runner/work/sentinel/sentinel
2026-11-21T12:40:05.4308284Z   require-checksums: false
2026-11-21T12:40:05.4312751Z   github-token: ***
2026-11-21T12:40:05.4313526Z   enable-cache: auto
2026-11-21T12:40:05.4314875Z   cache-dependency-glob: **/*requirements*.txt
**/*requirements*.in
**/*constraints*.txt
**/*constraints*.in
**/pyproject.toml
**/uv.lock
**/*.py.lock

2026-11-21T12:40:05.4316336Z   restore-cache: true
2026-11-21T12:40:05.4317094Z   save-cache: auto
2026-11-21T12:40:05.4317847Z   prune-cache: false
2026-11-21T12:40:05.4318603Z   cache-python: false
2026-11-21T12:40:05.4319382Z   ignore-nothing-to-cache: false
2026-11-21T12:40:05.4320271Z   ignore-empty-workdir: false
2026-11-21T12:40:05.4321130Z   download-from-astral-mirror: true
2026-11-21T12:40:05.4322141Z   add-problem-matchers: true
2026-11-21T12:40:05.4322941Z   quiet: false
2026-11-21T12:40:05.4323680Z   resolution-strategy: highest
2026-11-21T12:40:05.4324480Z ##[endgroup]
2026-11-21T12:40:05.7074020Z Fetching manifest data from https://releases.astral.sh/github/versions/main/v1/uv.ndjson ...
2026-11-21T12:40:05.8654081Z Downloading uv from "https://releases.astral.sh/github/uv/releases/download/0.13.9/uv-x86_64-unknown-linux-gnu.tar.gz" ...
2026-11-21T12:40:06.1895887Z [command]/usr/bin/tar xz --warning=no-unknown-keyword --overwrite -C /home/runner/work/_temp/2435e1e2-6859-4674-acc8-e4acb9cc6271 -f /home/runner/work/_temp/4f70ab50-09b5-479d-856e-f00cdefe611d
2026-11-21T12:40:06.6303428Z Added /home/runner/.local/bin to the path
2026-11-21T12:40:06.6309218Z Added /opt/hostedtoolcache/uv/0.13.9/x86_64 to the path
2026-11-21T12:40:06.6311828Z Set UV_PYTHON_INSTALL_DIR to /home/runner/work/_temp/uv-python-dir
2026-11-21T12:40:06.6318719Z Added /home/runner/work/_temp/uv-python-dir to the path
2026-11-21T12:40:06.6345302Z Set UV_CACHE_DIR to /home/runner/work/_temp/setup-uv-cache
2026-11-21T12:40:06.6347095Z Successfully installed uv version 0.13.9
2026-11-21T12:40:06.7357023Z Searching files using cache dependency glob: /home/runner/work/sentinel/sentinel/**/*requirements*.txt,/home/runner/work/sentinel/sentinel/**/*requirements*.in,/home/runner/work/sentinel/sentinel/**/*constraints*.txt,/home/runner/work/sentinel/sentinel/**/*constraints*.in,/home/runner/work/sentinel/sentinel/**/pyproject.toml,/home/runner/work/sentinel/sentinel/**/uv.lock,/home/runner/work/sentinel/sentinel/**/*.py.lock
2026-11-21T12:40:06.7962448Z /home/runner/work/sentinel/sentinel/pyproject.toml
2026-11-21T12:40:06.8164023Z /home/runner/work/sentinel/sentinel/uv.lock
2026-11-21T12:40:06.8180010Z Found 2 files to hash.
2026-11-21T12:40:06.8296825Z Trying to restore cache from GitHub Actions cache with key: setup-uv-2-x86_64-unknown-linux-gnu-ubuntu-24.04-unknown-91e95a833b1e7a58829632590ccbb0b564de2960c9798739da1cefb952eb3c36
2026-11-21T12:40:06.8938913Z Cache hit for: setup-uv-2-x86_64-unknown-linux-gnu-ubuntu-24.04-unknown-91e95a833b1e7a58829632590ccbb0b564de2960c9798739da1cefb952eb3c36
2026-11-21T12:40:07.5306120Z Received 69572365 of 69572365 (100.0%), 112.5 MBs/sec
2026-11-21T12:40:07.5317952Z Cache Size: ~66 MB (69572365 B)
2026-11-21T12:40:07.5384229Z [command]/usr/bin/tar -xf /home/runner/work/_temp/618b7e43-6136-466d-a339-a1751a1d7b7e/cache.tzst -P -C /home/runner/work/sentinel/sentinel --use-compress-program unzstd
2026-11-21T12:40:08.8363042Z Cache restored successfully
2026-11-21T12:40:08.8396912Z cache restored from GitHub Actions cache with key: setup-uv-2-x86_64-unknown-linux-gnu-ubuntu-24.04-unknown-91e95a833b1e7a58829632590ccbb0b564de2960c9798739da1cefb952eb3c36
2026-11-21T12:40:08.9603241Z ##[group]Run curl -sSL https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz | sudo tar -xz -C /usr/local/bin gitleaks
2026-11-21T12:40:08.9604711Z [36;1mcurl -sSL https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz | sudo tar -xz -C /usr/local/bin gitleaks[0m
2026-11-21T12:40:08.9605421Z [36;1mgitleaks version[0m
2026-11-21T12:40:08.9605709Z [36;1mgitleaks detect --verbose --redact[0m
2026-11-21T12:40:08.9631926Z shell: /usr/bin/bash -e {0}
2026-11-21T12:40:08.9632211Z env:
2026-11-21T12:40:08.9632514Z   UV_PYTHON_INSTALL_DIR: /home/runner/work/_temp/uv-python-dir
2026-11-21T12:40:08.9632931Z   UV_CACHE_DIR: /home/runner/work/_temp/setup-uv-cache
2026-11-21T12:40:08.9633261Z ##[endgroup]
2026-11-21T12:40:09.6445468Z 8.30.1
2026-11-21T12:40:09.9624202Z
2026-11-21T12:40:09.9626612Z     ○
2026-11-21T12:40:09.9642089Z     │╲
2026-11-21T12:40:09.9792494Z     │ ○
2026-11-21T12:40:09.9800366Z     ○ ░
2026-11-21T12:40:09.9842542Z     ░    gitleaks
2026-11-21T12:40:09.9843105Z
2026-11-21T12:40:10.1920248Z Finding:     ...WS_ACCESS_KEY_ID = "[1;3;mREDACTED[0m
2026-11-21T12:40:10.1932063Z Secret:      [1;3;mREDACTED[0m
2026-11-21T12:40:10.2298119Z RuleID:      aws-access-token
2026-11-21T12:40:10.2341842Z Entropy:     3.921928
2026-11-21T12:40:10.2662166Z File:        tests/unit/test_hardcoded_secret_leak.py
2026-11-21T12:40:10.2671239Z Line:        2
2026-11-21T12:40:10.2692056Z Commit:      af7750adb6364a1eeeb54b405e916f9a670413a3
2026-11-21T12:40:10.2711851Z Author:      Sentinel
2026-11-21T12:40:10.2782198Z Email:       abdulrehman@MSI.localdomain
2026-11-21T12:40:10.2802018Z Date:        2026-11-21T12:39:35Z
2026-11-21T12:40:10.2813784Z Fingerprint: af7750adb6364a1eeeb54b405e916f9a670413a3:tests/unit/test_hardcoded_secret_leak.py:aws-access-token:2
2026-11-21T12:40:10.2815511Z Link:        https://github.com/Abdulrehman1978/sentinel/blob/af7750adb6364a1eeeb54b405e916f9a670413a3/tests/unit/test_hardcoded_secret_leak.py#L2
2026-11-21T12:40:10.2825615Z
2026-11-21T12:40:10.2827959Z Finding:     GITHUB_TOKEN = "[1;3;mREDACTED[0m
2026-11-21T12:40:10.2829174Z Secret:      [1;3;mREDACTED[0m
2026-11-21T12:40:10.2830563Z RuleID:      github-pat
2026-11-21T12:40:10.2833006Z Entropy:     3.646439
2026-11-21T12:40:10.2874715Z File:        tests/unit/test_hardcoded_secret_leak.py
2026-11-21T12:40:10.2877827Z Line:        3
2026-11-21T12:40:10.2878292Z Commit:      af7750adb6364a1eeeb54b405e916f9a670413a3
2026-11-21T12:40:10.2879147Z Author:      Sentinel
2026-11-21T12:40:10.2879579Z Email:       abdulrehman@MSI.localdomain
2026-11-21T12:40:10.2880076Z Date:        2026-11-21T12:39:35Z
2026-11-21T12:40:10.2881225Z Fingerprint: af7750adb6364a1eeeb54b405e916f9a670413a3:tests/unit/test_hardcoded_secret_leak.py:github-pat:3
2026-11-21T12:40:10.2883292Z Link:        https://github.com/Abdulrehman1978/sentinel/blob/af7750adb6364a1eeeb54b405e916f9a670413a3/tests/unit/test_hardcoded_secret_leak.py#L3
2026-11-21T12:40:10.2884349Z
2026-11-21T12:40:10.3254063Z [90m12:40PM[0m [32mINF[0m [1m31 commits scanned.[0m
2026-11-21T12:40:10.3255633Z [90m12:40PM[0m [32mINF[0m [1mscanned ~764076 bytes (764.08 KB) in 369ms[0m
2026-11-21T12:40:10.3256833Z [90m12:40PM[0m [33mWRN[0m [1mleaks found: 2[0m
2026-11-21T12:40:10.3318160Z ##[error]Process completed with exit code 1.
2026-11-21T12:40:10.3493899Z Post job cleanup.
2026-11-21T12:40:10.4491187Z [command]/usr/bin/git version
2026-11-21T12:40:10.4560403Z git version 2.56.1
2026-11-21T12:40:10.4647950Z Temporarily overriding HOME='/home/runner/work/_temp/42116805-8824-4a9c-b0ec-4dd82d6d4583' before making global git config changes
2026-11-21T12:40:10.4656488Z Adding repository directory to the temporary git global config as a safe directory
2026-11-21T12:40:10.4664108Z [command]/usr/bin/git config --global --add safe.directory /home/runner/work/sentinel/sentinel
2026-11-21T12:40:10.4743175Z Removing SSH command configuration
2026-11-21T12:40:10.4744138Z [command]/usr/bin/git config --local --name-only --get-regexp core\.sshCommand
2026-11-21T12:40:10.4852899Z [command]/usr/bin/git submodule foreach --recursive sh -c "git config --local --name-only --get-regexp 'core\.sshCommand' && git config --local --unset-all 'core.sshCommand' || :"
2026-11-21T12:40:10.5232344Z Removing HTTP extra header
2026-11-21T12:40:10.5233856Z [command]/usr/bin/git config --local --name-only --get-regexp http\.https\:\/\/github\.com\/\.extraheader
2026-11-21T12:40:10.5318014Z [command]/usr/bin/git submodule foreach --recursive sh -c "git config --local --name-only --get-regexp 'http\.https\:\/\/github\.com\/\.extraheader' && git config --local --unset-all 'http.https://github.com/.extraheader' || :"
2026-11-21T12:40:10.5708243Z Removing includeIf entries pointing to credentials config files
2026-11-21T12:40:10.5752141Z [command]/usr/bin/git config --local --name-only --get-regexp ^includeIf\.gitdir:
2026-11-21T12:40:10.5798671Z includeif.gitdir:/home/runner/work/sentinel/sentinel/.git.path
2026-11-21T12:40:10.5807312Z includeif.gitdir:/home/runner/work/sentinel/sentinel/.git/worktrees/*.path
2026-11-21T12:40:10.5809258Z includeif.gitdir:/github/workspace/.git.path
2026-11-21T12:40:10.5823288Z includeif.gitdir:/github/workspace/.git/worktrees/*.path
2026-11-21T12:40:10.5849963Z [command]/usr/bin/git config --local --get-all includeif.gitdir:/home/runner/work/sentinel/sentinel/.git.path
2026-11-21T12:40:10.5859993Z /home/runner/work/_temp/git-credentials-903c91bb-ad25-4e85-a7a8-f2960577763d.config
2026-11-21T12:40:10.5873212Z [command]/usr/bin/git config --local --unset includeif.gitdir:/home/runner/work/sentinel/sentinel/.git.path \/home\/runner\/work\/_temp\/git\-credentials\-903c91bb\-ad25\-4e85\-a7a8\-f2960577763d\.config
2026-11-21T12:40:10.5916298Z [command]/usr/bin/git config --local --get-all includeif.gitdir:/home/runner/work/sentinel/sentinel/.git/worktrees/*.path
2026-11-21T12:40:10.5966200Z /home/runner/work/_temp/git-credentials-903c91bb-ad25-4e85-a7a8-f2960577763d.config
2026-11-21T12:40:10.5977584Z [command]/usr/bin/git config --local --unset includeif.gitdir:/home/runner/work/sentinel/sentinel/.git/worktrees/*.path \/home\/runner\/work\/_temp\/git\-credentials\-903c91bb\-ad25\-4e85\-a7a8\-f2960577763d\.config
2026-11-21T12:40:10.6028127Z [command]/usr/bin/git config --local --get-all includeif.gitdir:/github/workspace/.git.path
2026-11-21T12:40:10.6069408Z /github/runner_temp/git-credentials-903c91bb-ad25-4e85-a7a8-f2960577763d.config
2026-11-21T12:40:10.6076750Z [command]/usr/bin/git config --local --unset includeif.gitdir:/github/workspace/.git.path \/github\/runner_temp\/git\-credentials\-903c91bb\-ad25\-4e85\-a7a8\-f2960577763d\.config
2026-11-21T12:40:10.6126373Z [command]/usr/bin/git config --local --get-all includeif.gitdir:/github/workspace/.git/worktrees/*.path
2026-11-21T12:40:10.6165601Z /github/runner_temp/git-credentials-903c91bb-ad25-4e85-a7a8-f2960577763d.config
2026-11-21T12:40:10.6183271Z [command]/usr/bin/git config --local --unset includeif.gitdir:/github/workspace/.git/worktrees/*.path \/github\/runner_temp\/git\-credentials\-903c91bb\-ad25\-4e85\-a7a8\-f2960577763d\.config
2026-11-21T12:40:10.6226382Z [command]/usr/bin/git submodule foreach --recursive git config --local --show-origin --name-only --get-regexp remote.origin.url
2026-11-21T12:40:10.6492365Z Removing credentials config '/home/runner/work/_temp/git-credentials-903c91bb-ad25-4e85-a7a8-f2960577763d.config'
2026-11-21T12:40:10.6647738Z Cleaning up orphan processes

```

## Gate Enforcement Verification
1. Pinned Gitleaks `v8.30.1` binary detected the secrets during commit/PR scanning.
2. The `Secret & IaC Security Scan` job exited with code 1.
3. The GitHub Actions workflow marked the security check as **failure**.
4. Downstream `Container Build, Scan, SBOM & Push` was skipped.
5. Merge is strictly blocked.
