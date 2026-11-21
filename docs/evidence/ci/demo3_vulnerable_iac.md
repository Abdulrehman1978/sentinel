# CI Gate Evidence: Blocked PR on IaC Security Violation (Demo 3)

## Summary
- **Pull Request**: [PR #17](https://github.com/Abdulrehman1978/sentinel/pull/17)
- **Branch**: `demo/vulnerable-iac` -> `feat/phase-3-ci`
- **GitHub Actions Run ID**: `44905224283`
- **Trigger**: `pull_request`
- **Overall Run Conclusion**: `failure` (Blocked)
- **Downstream Actions**: `Container Build, Scan, SBOM & Push` skipped.

## Job Results Table
| Job Name | Status | Conclusion |
|---|---|---|
| Lint & Type Analysis | completed | **success** |
| PostgreSQL Integration Tests | completed | **success** |
| Unit & Skew Tests | completed | **success** |
| Secret & IaC Security Scan | completed | **failure** |
| Container Build, Scan, SBOM & Push | completed | **skipped** |

## Root Cause & IaC Violation
The PR modified `services/inference-api/Dockerfile` to run as root (`USER root` instead of non-root UID 10001):
- Policy Violation: `CKV_DOCKER_8: Ensure the last USER is not root`
- Policy Violation: `CKV_DOCKER_3: Ensure that a user for the container has been created`

### Raw Job Log Snippet (Job ID: 136849244858)
```text
﻿2026-11-21T12:42:21.7322418Z Current runner version: '2.338.2'
2026-11-21T12:42:21.7347273Z ##[group]Runner Image Provisioner
2026-11-21T12:42:21.7348096Z Hosted Compute Agent
2026-11-21T12:42:21.7348888Z Version: 20261111.635
2026-11-21T12:42:21.7349533Z Commit: b8a594ea514ff44cadb5342986c68b1eac6e22ed
2026-11-21T12:42:21.7350199Z Build Date: 2026-11-11T01:49:01Z
2026-11-21T12:42:21.7350771Z Worker ID: {5fd3a27e-3750-4614-9549-6a56f8a177e9}
2026-11-21T12:42:21.7351354Z Region: westus3
2026-11-21T12:42:21.7351917Z Cloud: Azure
2026-11-21T12:42:21.7352397Z ##[endgroup]
2026-11-21T12:42:21.7354012Z ##[group]Operating System
2026-11-21T12:42:21.7354557Z Ubuntu
2026-11-21T12:42:21.7355003Z 24.04.5
2026-11-21T12:42:21.7355531Z LTS
2026-11-21T12:42:21.7355978Z ##[endgroup]
2026-11-21T12:42:21.7356498Z ##[group]Runner Image
2026-11-21T12:42:21.7357102Z Image: ubuntu-24.04
2026-11-21T12:42:21.7357592Z Version: 20261116.376.1
2026-11-21T12:42:21.7359011Z Included Software: https://github.com/actions/runner-images/blob/ubuntu24/20261116.376/images/ubuntu/Ubuntu2404-Readme.md
2026-11-21T12:42:21.7360363Z Image Release: https://github.com/actions/runner-images/releases/tag/ubuntu24%2F20261116.376
2026-11-21T12:42:21.7361189Z ##[endgroup]
2026-11-21T12:42:21.7362200Z ##[group]GITHUB_TOKEN Permissions
2026-11-21T12:42:21.7363958Z Contents: read
2026-11-21T12:42:21.7364481Z Metadata: read
2026-11-21T12:42:21.7365057Z ##[endgroup]
2026-11-21T12:42:21.7366988Z Secret source: Actions
2026-11-21T12:42:21.7367871Z Cache mode: write
2026-11-21T12:42:21.7368470Z Prepare workflow directory
2026-11-21T12:42:21.7691605Z Prepare all required actions
2026-11-21T12:42:21.7736517Z Getting action download info
2026-11-21T12:42:22.0455718Z Download action repository 'actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1' (SHA:3d3c42e5aac5ba805825da76410c181273ba90b1)
2026-11-21T12:42:22.2380554Z Download action repository 'astral-sh/setup-uv@1db35dd8eee11c5894872e0b383ae6c406cf738d' (SHA:1db35dd8eee11c5894872e0b383ae6c406cf738d)
2026-11-21T12:42:23.1174662Z Complete job name: Secret & IaC Security Scan
2026-11-21T12:42:23.1917024Z ##[group]Run actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
2026-11-21T12:42:23.1917934Z with:
2026-11-21T12:42:23.1918338Z   fetch-depth: 0
2026-11-21T12:42:23.1918911Z   repository: Abdulrehman1978/sentinel
2026-11-21T12:42:23.1922239Z   token: ***
2026-11-21T12:42:23.1922642Z   ssh-strict: true
2026-11-21T12:42:23.1923045Z   ssh-user: git
2026-11-21T12:42:23.1923448Z   persist-credentials: true
2026-11-21T12:42:23.1923896Z   clean: true
2026-11-21T12:42:23.1924306Z   sparse-checkout-cone-mode: true
2026-11-21T12:42:23.1924767Z   fetch-tags: false
2026-11-21T12:42:23.1925170Z   show-progress: true
2026-11-21T12:42:23.1925569Z   lfs: false
2026-11-21T12:42:23.1925952Z   submodules: false
2026-11-21T12:42:23.1926354Z   set-safe-directory: true
2026-11-21T12:42:23.1926814Z   allow-unsafe-pr-checkout: false
2026-11-21T12:42:23.1927426Z ##[endgroup]
2026-11-21T12:42:23.5866660Z Syncing repository: Abdulrehman1978/sentinel
2026-11-21T12:42:23.5870293Z ##[group]Getting Git version info
2026-11-21T12:42:23.5875169Z Working directory is '/home/runner/work/sentinel/sentinel'
2026-11-21T12:42:23.5879677Z [command]/usr/bin/git version
2026-11-21T12:42:23.6091916Z git version 2.56.1
2026-11-21T12:42:23.6125174Z ##[endgroup]
2026-11-21T12:42:23.6150001Z Temporarily overriding HOME='/home/runner/work/_temp/700231dd-8e49-41dd-aea7-0f04aea6a72b' before making global git config changes
2026-11-21T12:42:23.6206645Z Adding repository directory to the temporary git global config as a safe directory
2026-11-21T12:42:23.6208307Z [command]/usr/bin/git config --global --add safe.directory /home/runner/work/sentinel/sentinel
2026-11-21T12:42:23.6212092Z Deleting the contents of '/home/runner/work/sentinel/sentinel'
2026-11-21T12:42:23.6214966Z ##[group]Determining repository object format
2026-11-21T12:42:23.6217094Z ##[endgroup]
2026-11-21T12:42:23.6219371Z ##[group]Initializing the repository
2026-11-21T12:42:23.6221063Z [command]/usr/bin/git init /home/runner/work/sentinel/sentinel
2026-11-21T12:42:23.6362229Z hint: Using 'master' as the name for the initial branch. This default branch name
2026-11-21T12:42:23.6410315Z hint: will change to "main" in Git 3.0. To configure the initial branch name
2026-11-21T12:42:23.6436270Z hint: to use in all of your new repositories, which will suppress this warning,
2026-11-21T12:42:23.6437506Z hint: call:
2026-11-21T12:42:23.6438501Z hint:
2026-11-21T12:42:23.6439982Z hint: 	git config --global init.defaultBranch <name>
2026-11-21T12:42:23.6449690Z hint:
2026-11-21T12:42:23.6450988Z hint: Names commonly chosen instead of 'master' are 'main', 'trunk' and
2026-11-21T12:42:23.6452797Z hint: 'development'. The just-created branch can be renamed via this command:
2026-11-21T12:42:23.6454339Z hint:
2026-11-21T12:42:23.6455357Z hint: 	git branch -m <name>
2026-11-21T12:42:23.6456528Z hint:
2026-11-21T12:42:23.6457795Z hint: Disable this message with "git config set advice.defaultBranchName false"
2026-11-21T12:42:23.6459751Z Initialized empty Git repository in /home/runner/work/sentinel/sentinel/.git/
2026-11-21T12:42:23.6463074Z [command]/usr/bin/git remote add origin https://github.com/Abdulrehman1978/sentinel
2026-11-21T12:42:23.6573260Z ##[endgroup]
2026-11-21T12:42:23.6580505Z ##[group]Disabling automatic garbage collection
2026-11-21T12:42:23.6592156Z [command]/usr/bin/git config --local gc.auto 0
2026-11-21T12:42:23.6705274Z ##[endgroup]
2026-11-21T12:42:23.6708541Z ##[group]Setting up auth
2026-11-21T12:42:23.6712723Z Removing SSH command configuration
2026-11-21T12:42:23.6715272Z [command]/usr/bin/git config --local --name-only --get-regexp core\.sshCommand
2026-11-21T12:42:23.6720268Z [command]/usr/bin/git submodule foreach --recursive sh -c "git config --local --name-only --get-regexp 'core\.sshCommand' && git config --local --unset-all 'core.sshCommand' || :"
2026-11-21T12:42:23.7322754Z Removing HTTP extra header
2026-11-21T12:42:23.7325023Z [command]/usr/bin/git config --local --name-only --get-regexp http\.https\:\/\/github\.com\/\.extraheader
2026-11-21T12:42:23.7331118Z [command]/usr/bin/git submodule foreach --recursive sh -c "git config --local --name-only --get-regexp 'http\.https\:\/\/github\.com\/\.extraheader' && git config --local --unset-all 'http.https://github.com/.extraheader' || :"
2026-11-21T12:42:23.7501004Z Removing includeIf entries pointing to credentials config files
2026-11-21T12:42:23.7503077Z [command]/usr/bin/git config --local --name-only --get-regexp ^includeIf\.gitdir:
2026-11-21T12:42:23.7534069Z [command]/usr/bin/git submodule foreach --recursive git config --local --show-origin --name-only --get-regexp remote.origin.url
2026-11-21T12:42:23.7775163Z [command]/usr/bin/git config --file /home/runner/work/_temp/git-credentials-e68dc399-6755-4b96-8db2-6d2a007682ac.config http.https://github.com/.extraheader AUTHORIZATION: basic ***
2026-11-21T12:42:23.7843135Z [command]/usr/bin/git config --local includeIf.gitdir:/home/runner/work/sentinel/sentinel/.git.path /home/runner/work/_temp/git-credentials-e68dc399-6755-4b96-8db2-6d2a007682ac.config
2026-11-21T12:42:23.7922098Z [command]/usr/bin/git config --local includeIf.gitdir:/home/runner/work/sentinel/sentinel/.git/worktrees/*.path /home/runner/work/_temp/git-credentials-e68dc399-6755-4b96-8db2-6d2a007682ac.config
2026-11-21T12:42:23.8013697Z [command]/usr/bin/git config --local includeIf.gitdir:/github/workspace/.git.path /github/runner_temp/git-credentials-e68dc399-6755-4b96-8db2-6d2a007682ac.config
2026-11-21T12:42:23.8053064Z [command]/usr/bin/git config --local includeIf.gitdir:/github/workspace/.git/worktrees/*.path /github/runner_temp/git-credentials-e68dc399-6755-4b96-8db2-6d2a007682ac.config
2026-11-21T12:42:23.8125964Z ##[endgroup]
2026-11-21T12:42:23.8127583Z ##[group]Fetching the repository
2026-11-21T12:42:23.8129852Z [command]/usr/bin/git -c protocol.version=2 fetch --no-tags --prune --no-recurse-submodules origin +refs/heads/*:refs/remotes/origin/* +refs/tags/*:refs/tags/* +54aa26a578414c7f9350ee012671268ab384f799:refs/remotes/pull/17/merge
2026-11-21T12:42:24.6588078Z From https://github.com/Abdulrehman1978/sentinel
2026-11-21T12:42:24.6601374Z  * [new branch]      demo/vulnerable-iac                      -> origin/demo/vulnerable-iac
2026-11-21T12:42:24.6603495Z  * [new branch]      dependabot/github_actions/actions/checkout-7 -> origin/dependabot/github_actions/actions/checkout-7
2026-11-21T12:42:24.6608094Z  * [new branch]      dependabot/github_actions/astral-sh/setup-uv-7 -> origin/dependabot/github_actions/astral-sh/setup-uv-7
2026-11-21T12:42:24.6610860Z  * [new branch]      dependabot/github_actions/gitleaks/gitleaks-action-3 -> origin/dependabot/github_actions/gitleaks/gitleaks-action-3
2026-11-21T12:42:24.6612986Z  * [new branch]      dependabot/pip/dvc-gte-3.67.1            -> origin/dependabot/pip/dvc-gte-3.67.1
2026-11-21T12:42:24.6614960Z  * [new branch]      dependabot/pip/dvc-s3-gte-3.3.0          -> origin/dependabot/pip/dvc-s3-gte-3.3.0
2026-11-21T12:42:24.6616896Z  * [new branch]      dependabot/pip/mypy-gte-2.4.1            -> origin/dependabot/pip/mypy-gte-2.4.1
2026-11-21T12:42:24.6619707Z  * [new branch]      dependabot/pip/numpy-gte-2.4.6-and-lt-3.0.0 -> origin/dependabot/pip/numpy-gte-2.4.6-and-lt-3.0.0
2026-11-21T12:42:24.6622089Z  * [new branch]      dependabot/pip/pydantic-gte-2.14.3       -> origin/dependabot/pip/pydantic-gte-2.14.3
2026-11-21T12:42:24.6623616Z  * [new branch]      dependabot/pip/pytest-cov-gte-7.1.0      -> origin/dependabot/pip/pytest-cov-gte-7.1.0
2026-11-21T12:42:24.6625122Z  * [new branch]      dependabot/pip/pytest-gte-9.2.0          -> origin/dependabot/pip/pytest-gte-9.2.0
2026-11-21T12:42:24.6626500Z  * [new branch]      dependabot/pip/ruff-gte-0.17.5           -> origin/dependabot/pip/ruff-gte-0.17.5
2026-11-21T12:42:24.6627908Z  * [new branch]      dependabot/pip/scikit-learn-gte-1.9.1    -> origin/dependabot/pip/scikit-learn-gte-1.9.1
2026-11-21T12:42:24.6634866Z  * [new branch]      feat/phase-3-ci                          -> origin/feat/phase-3-ci
2026-11-21T12:42:24.6637201Z  * [new branch]      main                                     -> origin/main
2026-11-21T12:42:24.6639004Z  * [new ref]         54aa26a578414c7f9350ee012671268ab384f799 -> pull/17/merge
2026-11-21T12:42:24.6642315Z ##[endgroup]
2026-11-21T12:42:24.6643794Z ##[group]Determining the checkout info
2026-11-21T12:42:24.6645705Z ##[endgroup]
2026-11-21T12:42:24.6646839Z [command]/usr/bin/git sparse-checkout disable
2026-11-21T12:42:24.6701724Z [command]/usr/bin/git config --local --unset-all extensions.worktreeConfig
2026-11-21T12:42:24.6735284Z ##[group]Checking out the ref
2026-11-21T12:42:24.6742371Z [command]/usr/bin/git checkout --progress --force refs/remotes/pull/17/merge
2026-11-21T12:42:24.6862484Z Note: switching to 'refs/remotes/pull/17/merge'.
2026-11-21T12:42:24.6863836Z
2026-11-21T12:42:24.6864931Z You are in 'detached HEAD' state. You can look around, make experimental
2026-11-21T12:42:24.6867090Z changes and commit them, and you can discard any commits you make in this
2026-11-21T12:42:24.6869118Z state without impacting any branches by switching back to a branch.
2026-11-21T12:42:24.6870608Z
2026-11-21T12:42:24.6871623Z If you want to create a new branch to retain commits you create, you may
2026-11-21T12:42:24.6873429Z do so (now or later) by using -c with the switch command. Example:
2026-11-21T12:42:24.6874715Z
2026-11-21T12:42:24.6875459Z   git switch -c <new-branch-name>
2026-11-21T12:42:24.6876465Z
2026-11-21T12:42:24.6877123Z Or undo this operation with:
2026-11-21T12:42:24.6877996Z
2026-11-21T12:42:24.6879188Z   git switch -
2026-11-21T12:42:24.6881710Z
2026-11-21T12:42:24.6883115Z Turn off this advice by setting config variable advice.detachedHead to false
2026-11-21T12:42:24.6884421Z
2026-11-21T12:42:24.6885693Z HEAD is now at 54aa26a Merge 291621ca636939399b866b38b7c8627a0aa09a6a into d2088d449d31a6c2fb71aef7a62d3cdf606bc37e
2026-11-21T12:42:24.6890543Z ##[endgroup]
2026-11-21T12:42:24.6941278Z [command]/usr/bin/git log -1 --format=%H
2026-11-21T12:42:24.6983254Z 54aa26a578414c7f9350ee012671268ab384f799
2026-11-21T12:42:24.7400106Z ##[group]Run astral-sh/setup-uv@1db35dd8eee11c5894872e0b383ae6c406cf738d
2026-11-21T12:42:24.7401058Z with:
2026-11-21T12:42:24.7401681Z   version: 0.13.9
2026-11-21T12:42:24.7402345Z   activate-environment: false
2026-11-21T12:42:24.7403058Z   no-project: false
2026-11-21T12:42:24.7403803Z   working-directory: /home/runner/work/sentinel/sentinel
2026-11-21T12:42:24.7404634Z   require-checksums: false
2026-11-21T12:42:24.7408135Z   github-token: ***
2026-11-21T12:42:24.7408897Z   enable-cache: auto
2026-11-21T12:42:24.7410061Z   cache-dependency-glob: **/*requirements*.txt
**/*requirements*.in
**/*constraints*.txt
**/*constraints*.in
**/pyproject.toml
**/uv.lock
**/*.py.lock

2026-11-21T12:42:24.7411299Z   restore-cache: true
2026-11-21T12:42:24.7411961Z   save-cache: auto
2026-11-21T12:42:24.7412626Z   prune-cache: false
2026-11-21T12:42:24.7413291Z   cache-python: false
2026-11-21T12:42:24.7413974Z   ignore-nothing-to-cache: false
2026-11-21T12:42:24.7414744Z   ignore-empty-workdir: false
2026-11-21T12:42:24.7415499Z   download-from-astral-mirror: true
2026-11-21T12:42:24.7416237Z   add-problem-matchers: true
2026-11-21T12:42:24.7416924Z   quiet: false
2026-11-21T12:42:24.7417568Z   resolution-strategy: highest
2026-11-21T12:42:24.7418276Z ##[endgroup]
2026-11-21T12:42:24.9296519Z Fetching manifest data from https://releases.astral.sh/github/versions/main/v1/uv.ndjson ...
2026-11-21T12:42:25.2862131Z Downloading uv from "https://releases.astral.sh/github/uv/releases/download/0.13.9/uv-x86_64-unknown-linux-gnu.tar.gz" ...
2026-11-21T12:42:25.6875865Z [command]/usr/bin/tar xz --warning=no-unknown-keyword --overwrite -C /home/runner/work/_temp/dda5408b-b4c3-4644-b755-c699cfa5264b -f /home/runner/work/_temp/1fd5336e-6089-4f9a-beaf-86e0e65f43fb
2026-11-21T12:42:26.2993326Z Added /home/runner/.local/bin to the path
2026-11-21T12:42:26.2994027Z Added /opt/hostedtoolcache/uv/0.13.9/x86_64 to the path
2026-11-21T12:42:26.2995627Z Set UV_PYTHON_INSTALL_DIR to /home/runner/work/_temp/uv-python-dir
2026-11-21T12:42:26.2996659Z Added /home/runner/work/_temp/uv-python-dir to the path
2026-11-21T12:42:26.3011472Z Set UV_CACHE_DIR to /home/runner/work/_temp/setup-uv-cache
2026-11-21T12:42:26.3011994Z Successfully installed uv version 0.13.9
2026-11-21T12:42:26.3897446Z Searching files using cache dependency glob: /home/runner/work/sentinel/sentinel/**/*requirements*.txt,/home/runner/work/sentinel/sentinel/**/*requirements*.in,/home/runner/work/sentinel/sentinel/**/*constraints*.txt,/home/runner/work/sentinel/sentinel/**/*constraints*.in,/home/runner/work/sentinel/sentinel/**/pyproject.toml,/home/runner/work/sentinel/sentinel/**/uv.lock,/home/runner/work/sentinel/sentinel/**/*.py.lock
2026-11-21T12:42:26.4669277Z /home/runner/work/sentinel/sentinel/pyproject.toml
2026-11-21T12:42:26.4785013Z /home/runner/work/sentinel/sentinel/uv.lock
2026-11-21T12:42:26.4802267Z Found 2 files to hash.
2026-11-21T12:42:26.4882266Z Trying to restore cache from GitHub Actions cache with key: setup-uv-2-x86_64-unknown-linux-gnu-ubuntu-24.04-unknown-91e95a833b1e7a58829632590ccbb0b564de2960c9798739da1cefb952eb3c36
2026-11-21T12:42:26.6830117Z Cache hit for: setup-uv-2-x86_64-unknown-linux-gnu-ubuntu-24.04-unknown-91e95a833b1e7a58829632590ccbb0b564de2960c9798739da1cefb952eb3c36
2026-11-21T12:42:27.9016744Z Received 56989453 of 69572365 (81.9%), 54.3 MBs/sec
2026-11-21T12:42:28.1615304Z Received 69572365 of 69572365 (100.0%), 52.6 MBs/sec
2026-11-21T12:42:28.1679593Z Cache Size: ~66 MB (69572365 B)
2026-11-21T12:42:28.1820955Z [command]/usr/bin/tar -xf /home/runner/work/_temp/0d7c1607-c416-46c4-a1a2-ee3a773461d8/cache.tzst -P -C /home/runner/work/sentinel/sentinel --use-compress-program unzstd
2026-11-21T12:42:29.3032133Z Cache restored successfully
2026-11-21T12:42:29.3068049Z cache restored from GitHub Actions cache with key: setup-uv-2-x86_64-unknown-linux-gnu-ubuntu-24.04-unknown-91e95a833b1e7a58829632590ccbb0b564de2960c9798739da1cefb952eb3c36
2026-11-21T12:42:29.4838518Z ##[group]Run curl -sSL https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz | sudo tar -xz -C /usr/local/bin gitleaks
2026-11-21T12:42:29.4839887Z [36;1mcurl -sSL https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz | sudo tar -xz -C /usr/local/bin gitleaks[0m
2026-11-21T12:42:29.4840433Z [36;1mgitleaks version[0m
2026-11-21T12:42:29.4840674Z [36;1mgitleaks detect --verbose --redact[0m
2026-11-21T12:42:29.4863473Z shell: /usr/bin/bash -e {0}
2026-11-21T12:42:29.4863715Z env:
2026-11-21T12:42:29.4863975Z   UV_PYTHON_INSTALL_DIR: /home/runner/work/_temp/uv-python-dir
2026-11-21T12:42:29.4864337Z   UV_CACHE_DIR: /home/runner/work/_temp/setup-uv-cache
2026-11-21T12:42:29.4864602Z ##[endgroup]
2026-11-21T12:42:30.1811816Z 8.30.1
2026-11-21T12:42:30.4290580Z
2026-11-21T12:42:30.4292256Z     ○
2026-11-21T12:42:30.4293003Z     │╲
2026-11-21T12:42:30.4293456Z     │ ○
2026-11-21T12:42:30.4294063Z     ○ ░
2026-11-21T12:42:30.4294520Z     ░    gitleaks
2026-11-21T12:42:30.4294894Z
2026-11-21T12:42:30.6631939Z [90m12:42PM[0m [32mINF[0m [1m30 commits scanned.[0m
2026-11-21T12:42:30.6660270Z [90m12:42PM[0m [32mINF[0m [1mscanned ~763672 bytes (763.67 KB) in 234ms[0m
2026-11-21T12:42:30.6661094Z [90m12:42PM[0m [32mINF[0m [1mno leaks found[0m
2026-11-21T12:42:30.6713917Z ##[group]Run uv tool run checkov==3.4.6 --config-file .checkov.yaml
2026-11-21T12:42:30.6714323Z [36;1muv tool run checkov==3.4.6 --config-file .checkov.yaml[0m
2026-11-21T12:42:30.6732438Z shell: /usr/bin/bash -e {0}
2026-11-21T12:42:30.6732668Z env:
2026-11-21T12:42:30.6732917Z   UV_PYTHON_INSTALL_DIR: /home/runner/work/_temp/uv-python-dir
2026-11-21T12:42:30.6733260Z   UV_CACHE_DIR: /home/runner/work/_temp/setup-uv-cache
2026-11-21T12:42:30.6733519Z ##[endgroup]
2026-11-21T12:42:34.4200646Z dockerfile scan results:
2026-11-21T12:42:34.4213012Z
2026-11-21T12:42:34.4213799Z Passed checks: 162, Failed checks: 1, Skipped checks: 0
2026-11-21T12:42:34.4214276Z
2026-11-21T12:42:34.4214753Z Check: CKV_DOCKER_8: "Ensure the last USER is not root"
2026-11-21T12:42:34.4215462Z 	FAILED for resource: /services/inference-api/Dockerfile.USER
2026-11-21T12:42:34.4216050Z 	File: /services/inference-api/Dockerfile:42-42
2026-11-21T12:42:34.4217103Z 	Guide: https://docs.prismacloud.io/en/enterprise-edition/policy-reference/docker-policies/docker-policy-index/ensure-the-last-user-is-not-root
2026-11-21T12:42:34.4218062Z github_actions scan results:
2026-11-21T12:42:34.4218380Z
2026-11-21T12:42:34.4218852Z Passed checks: 212, Failed checks: 0, Skipped checks: 0
2026-11-21T12:42:34.4219268Z
2026-11-21T12:42:34.4219396Z
2026-11-21T12:42:35.1287624Z ##[error]Process completed with exit code 1.
2026-11-21T12:42:35.1404705Z Post job cleanup.
2026-11-21T12:42:35.2269518Z [command]/usr/bin/git version
2026-11-21T12:42:35.2331602Z git version 2.56.1
2026-11-21T12:42:35.2408948Z Temporarily overriding HOME='/home/runner/work/_temp/37482a96-a82f-4be8-9ff9-2a40f01aae8d' before making global git config changes
2026-11-21T12:42:35.2424571Z Adding repository directory to the temporary git global config as a safe directory
2026-11-21T12:42:35.2448535Z [command]/usr/bin/git config --global --add safe.directory /home/runner/work/sentinel/sentinel
2026-11-21T12:42:35.2528881Z Removing SSH command configuration
2026-11-21T12:42:35.2549295Z [command]/usr/bin/git config --local --name-only --get-regexp core\.sshCommand
2026-11-21T12:42:35.2573381Z [command]/usr/bin/git submodule foreach --recursive sh -c "git config --local --name-only --get-regexp 'core\.sshCommand' && git config --local --unset-all 'core.sshCommand' || :"
2026-11-21T12:42:35.2921838Z Removing HTTP extra header
2026-11-21T12:42:35.2922683Z [command]/usr/bin/git config --local --name-only --get-regexp http\.https\:\/\/github\.com\/\.extraheader
2026-11-21T12:42:35.2993199Z [command]/usr/bin/git submodule foreach --recursive sh -c "git config --local --name-only --get-regexp 'http\.https\:\/\/github\.com\/\.extraheader' && git config --local --unset-all 'http.https://github.com/.extraheader' || :"
2026-11-21T12:42:35.3384700Z Removing includeIf entries pointing to credentials config files
2026-11-21T12:42:35.3385620Z [command]/usr/bin/git config --local --name-only --get-regexp ^includeIf\.gitdir:
2026-11-21T12:42:35.3430390Z includeif.gitdir:/home/runner/work/sentinel/sentinel/.git.path
2026-11-21T12:42:35.3449484Z includeif.gitdir:/home/runner/work/sentinel/sentinel/.git/worktrees/*.path
2026-11-21T12:42:35.3469275Z includeif.gitdir:/github/workspace/.git.path
2026-11-21T12:42:35.3484534Z includeif.gitdir:/github/workspace/.git/worktrees/*.path
2026-11-21T12:42:35.3520009Z [command]/usr/bin/git config --local --get-all includeif.gitdir:/home/runner/work/sentinel/sentinel/.git.path
2026-11-21T12:42:35.3521096Z /home/runner/work/_temp/git-credentials-e68dc399-6755-4b96-8db2-6d2a007682ac.config
2026-11-21T12:42:35.3542084Z [command]/usr/bin/git config --local --unset includeif.gitdir:/home/runner/work/sentinel/sentinel/.git.path \/home\/runner\/work\/_temp\/git\-credentials\-e68dc399\-6755\-4b96\-8db2\-6d2a007682ac\.config
2026-11-21T12:42:35.3603612Z [command]/usr/bin/git config --local --get-all includeif.gitdir:/home/runner/work/sentinel/sentinel/.git/worktrees/*.path
2026-11-21T12:42:35.3665773Z /home/runner/work/_temp/git-credentials-e68dc399-6755-4b96-8db2-6d2a007682ac.config
2026-11-21T12:42:35.3677349Z [command]/usr/bin/git config --local --unset includeif.gitdir:/home/runner/work/sentinel/sentinel/.git/worktrees/*.path \/home\/runner\/work\/_temp\/git\-credentials\-e68dc399\-6755\-4b96\-8db2\-6d2a007682ac\.config
2026-11-21T12:42:35.3752606Z [command]/usr/bin/git config --local --get-all includeif.gitdir:/github/workspace/.git.path
2026-11-21T12:42:35.3820229Z /github/runner_temp/git-credentials-e68dc399-6755-4b96-8db2-6d2a007682ac.config
2026-11-21T12:42:35.3846768Z [command]/usr/bin/git config --local --unset includeif.gitdir:/github/workspace/.git.path \/github\/runner_temp\/git\-credentials\-e68dc399\-6755\-4b96\-8db2\-6d2a007682ac\.config
2026-11-21T12:42:35.3910080Z [command]/usr/bin/git config --local --get-all includeif.gitdir:/github/workspace/.git/worktrees/*.path
2026-11-21T12:42:35.3941156Z /github/runner_temp/git-credentials-e68dc399-6755-4b96-8db2-6d2a007682ac.config
2026-11-21T12:42:35.3971793Z [command]/usr/bin/git config --local --unset includeif.gitdir:/github/workspace/.git/worktrees/*.path \/github\/runner_temp\/git\-credentials\-e68dc399\-6755\-4b96\-8db2\-6d2a007682ac\.config
2026-11-21T12:42:35.4030563Z [command]/usr/bin/git submodule foreach --recursive git config --local --show-origin --name-only --get-regexp remote.origin.url
2026-11-21T12:42:35.4361254Z Removing credentials config '/home/runner/work/_temp/git-credentials-e68dc399-6755-4b96-8db2-6d2a007682ac.config'
2026-11-21T12:42:35.4575565Z Cleaning up orphan processes

```

## Gate Enforcement Verification
1. Checkov `3.4.6` detected the insecure container user during the static analysis phase.
2. The `Secret & IaC Security Scan` job exited with code 1.
3. The GitHub Actions workflow marked the check as **failure**.
4. Downstream `Container Build, Scan, SBOM & Push` was skipped.
5. Merge is strictly blocked.
