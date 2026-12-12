# The Nucarium box recipe

An Ansible playbook that turns a mini PC with a fresh Ubuntu Server install
into a Nucarium box: a hardened, encrypted, UPS-aware machine that runs coding
agents around the clock. You start sessions on it from your phone or laptop
and walk away.

It runs from your own Mac or Linux workstation, over SSH. It holds no secrets:
the settings file has 1Password references, which are read on your
workstation when a playbook runs (see [Secrets](#secrets)).

This recipe has been syntax-checked and linted, and its templates rendered and
read, but it has not been run end to end on real hardware.

## What it builds

- **Three users.** You administer the box. Agents run as `agent`, which has
  no `sudo` and none of your credentials. A service-only user, `broker`,
  holds the GitHub App's key and hands the agents one-hour GitHub tokens, so
  an agent can use a token but never read the key that mints it. Each token
  is for the repositories in your settings and the permissions in
  `github_app_token_permissions` only, not for everything the App is
  installed on, and a container environment's is for its own repositories
  alone.
- **An encrypted disk that unlocks by itself.** The TPM holds the disk key, so
  the box restarts unattended after a power cut. The passphrase still works.
  The key is bound to PCR 7, the Secure Boot state, alone (`tpm_pcr_ids`):
  PCRs 8 and 9 change with every kernel or GRUB update, after which the box
  would stop at the passphrase prompt.
- **Tailscale only.** The firewall admits your tailnet and, as a fallback, SSH
  from your own network. The box is tagged so it cannot open connections to
  your other devices.
- **A clean shutdown on low battery.** NUT watches the UPS, shuts the box down
  and power-cycles the outlets so the box starts again when power returns.
- **The nucleus.** `~agent/workspace` holds bare clones of your repositories
  in `.repos/`, one folder per session in `.worktrees/`, and seed files in
  `.seeds/`. [`nucleate`](https://github.com/nucarium/nucarium-cli) manages it:
  each session starts empty and adds the repositories it needs as git
  worktrees, and a session's folder is removed only when nothing in it is
  unsaved. The environments on the host share it; a box whose environments
  all run in containers has none, and leaves one it had before as it is.
- **Agent servers.** One Claude Code Remote Control server per environment
  (a Claude login), each a systemd user service that waits for the network
  and restarts itself.
  Every command an agent runs is confined by Claude Code's sandbox.
- **Environments in containers, if you want them.** An environment with
  `runtime: container` runs its server and sessions in a rootless Podman
  container of its own, as root on Ubuntu 24.04 with a cloud session's
  tools, as a hosted session does: its setup script is built into its
  image, its network goes through a proxy of its own, and what one installs
  or starts cannot clash with another's. It has a nucleus of its own,
  `~agent/workspace-<name>`, with its own clones of the repositories, so
  nothing its sessions write reaches another environment's; its files are
  the agent user's on the box, and its server shows in the
  Claude app under the environment's name. Nothing in the container gains a
  privilege it did not start with, and its login's `settings.json`,
  `CLAUDE.md`, `loop.md`, `skills/`, `rules/`, `agents/`, `commands/`,
  `output-styles/`, `plugins/`, `hooks/`, `workflows/`, `routines/` and
  `dev-mods/` are read-only there, and auto-memory is off, so no session
  leaves hooks or instructions for the next. Its server removes every MCP
  server but `nucleate`'s from the login's `.claude.json` each time it
  starts.
- **A Codex login, if you want one.** A container environment with
  `agent: codex` (or a login with it, under `logins`) runs Codex's own
  server in place of Claude Code's, which the ChatGPT phone app reaches.
  Codex is the release the recipe pins (`codex_version`), in an image of
  its own that only such a container has, read-only, with its updater off.
  The login is in `~agent/.codex-<name>`, signed in once with ChatGPT; what
  the recipe sets for Codex, and `nucleated`'s hooks, are in `/etc/codex`,
  read-only, so the login cannot switch them off. In every network it
  reaches `chatgpt.com` and `auth.openai.com`, in place of Claude's hosts,
  and never `releases.openai.com`, which only Codex's updater asks for.
  It has no `capacity`, and `allowed_tools`, `skills` and `mcp_servers` are
  Claude Code's, so it gets none of them. Watch shows it down until it is
  signed in.
- **Container environments of other owners, if you want them.** Three keys
  are for an environment with `runtime: container` only; the playbook
  refuses each on the host. Each is left out by default, and the
  environment then has what the box has:
  - `repos`: its own repositories, in place of the box's `repos`, in the
    same form. Its nucleus offers only these.
  - `github`: its own Git identity, `name:` and `email:`. It needs
    `GITHUB_TOKEN` in `secret_variables`, a token of that GitHub account,
    which its Git, `nucleate` and `nucleated` use. The environment then
    signs with a key of its own and uses nothing of the box's GitHub: not
    the GitHub App, not the box's identity and key, not the packages token.
    Its agent server clones its repositories inside the container. The box
    remembers it: once removed or renamed, its nucleus and login are still
    kept from sessions on the host, and no environment without `github`
    may take its name or `config_dir`. Default: the box's identity and the
    GitHub App.
  - `start_script`: a script run as root in its container each time the
    container starts, before the agent server, for the services its setup
    script installed. Up to five minutes; a failure does not stop the
    server. Default: none.

  With them and secret variables, one box hosts environments of unrelated
  owners: none sees another's credentials or code. Such a box has every
  environment in a container: sessions on the host can run `podman`
  outside their sandbox (`podman_outside_sandbox`), as the user that owns
  every container's secrets, so the playbook refuses `github`, and
  `secret_variables` on a container environment, while any environment is
  on the host.
- **Secret variables.** `secret_variables` on an environment lists the
  names of variables whose values are secret (a Terraform token, say), set
  in every new session. The values are `environment_secrets.<env>.<NAME>`
  in a file you give the playbook (`-e @environment-secrets.yml`), never in
  `group_vars/all.yml`. A name may not also be in `variables`, and
  `GITHUB_TOKEN` and `GH_TOKEN` need `github`. Default: none.
  - In a container, each is the agent user's Podman secret
    `nucarium-env-<env>-<name>`, set in that container alone: its agent
    server and its sessions.
  - On the host, they are in
    `/etc/nucarium/environments/<env>/secret-variables.sh`, root's, which
    only root and the agent user read. Each new session of the environment
    gets them after its `variables`; a session already running keeps what
    it started with.

  A secret variable is in the session's environment, so every command the
  session runs has it, and can print it or send it to any host the
  environment may reach. On the host, sandboxed commands cannot read the
  file, or the copy Claude Code keeps for the session in the login's
  `session-env` folder. Environments on the host all run as the agent
  user, so one's secret variables are not kept from another's sessions:
  what runs outside the sandbox (Claude Code, its hooks and MCP servers,
  and `podman` with `podman_outside_sandbox`) can read the file. They are kept from container environments.
  For a secret no other environment may have, use a container.
- **Logins and setups, if you want them.** A box with several Claude
  logins and several kinds of work can list them apart, as `logins` and
  `setups`, in place of `environments`. Each login names the setups it
  joins, and the playbook makes one environment for each pair, named
  `<setup>-<login>`, with the setup's keys and a login of its own. A setup's
  secret values are given once (`setup_secrets.<setup>.<NAME>`), and the
  pairs of a setup with `github` share one signing key, registered once.
  Each pair is still a whole environment: its own agent server, sign-in and
  Watch environment.
- **Environments set up like a cloud environment.** Each environment can
  have its own network access (none, limited or full), more hosts,
  environment variables and a setup script, which runs as root before its
  agent server starts, as a cloud environment's does: it is your script,
  from the settings, and it installs system packages. They are set in `group_vars/all.yml`; Nucarium Watch
  shows them, read-only, and says when a setup script fails. The network
  setting governs the commands agents run in the sandbox; Claude Code's own
  WebFetch tool is not one of them, and can still fetch a page once a
  permission prompt is approved, even with `network: none`. In a container,
  every network reaches Claude's own hosts, which its agent server needs,
  so `none` is Claude and nothing else (for a Codex login, Codex's hosts
  and nothing else). No network reaches a private
  address, the LAN and the tailnet included, unless the environment is
  `limited` and `allowed_hosts` names the address itself (`10.0.0.5`,
  `10.0.0.5:5432`). A script or a
  variable's value with `{{`, `{%` or `{#` in it (`${#list[@]}`,
  `--format '{{.Names}}'`) needs `!unsafe` after its key, as in
  `setup_script: !unsafe |`, or Ansible reads it as a template. In a
  container, what a setup or start script exports in a file in
  `/etc/profile.d` reaches the agent server and every session, as in a
  cloud session.
- **A session that feels like a cloud session.** Agents find what a Claude
  Code cloud session gives them, in the same places: Playwright's Chromium
  in `/opt/pw-browsers` with its system libraries, Chrome for Testing at
  `/usr/bin/google-chrome`, `PLAYWRIGHT_BROWSERS_PATH`, `CHROME_PATH` and
  `PUPPETEER_EXECUTABLE_PATH` set, Node under `/opt/node22` and
  `/opt/node24`, Python with pip, uv, poetry, ruff, black, mypy and pytest,
  Rust, Java 21 with Maven and Gradle, clang, cmake, ninja and conan,
  `docker` and `docker compose` (on Podman), PostgreSQL and Redis (installed,
  not started), yq, tmux, vim and nano. They reach every host a cloud
  session reaches by default, plus `sandbox_extra_allowed_domains`, unless
  their environment's `network` says none or full.
  Commands may write only their session's folder and where
  `vars/sandbox.yml` says: the bare repositories in `~/workspace/.repos/`,
  `~/.cache`, pnpm's store and lock folders, `/tmp` and `/var/tmp`. A
  repository cloned since the playbook last ran is writable whole, its
  `hooks/` and `config` included, until it runs again. A session's
  tools keep their caches and homes in `~/.cache/sandbox`: npm's cache,
  Corepack, Gradle, Go, Cargo and Maven, the caches of pip, uv and Poetry,
  wrangler's logs, and whatever follows `XDG_CACHE_HOME`. Everything else in
  the home stays read-only, every dotfile included, and so do `~/go`,
  `~/.cargo`, `~/.m2`, `~/.npm`, `~/.gradle`, `~/.rustup`, the caches in
  `~/.cache/node`, `~/.cache/go-build`, `~/.cache/pip`, `~/.cache/uv` and
  `~/.cache/pypoetry`, and each bare repository's `hooks/`, `config` and
  `FETCH_HEAD`, because a change to any of them would reach a program that
  runs outside the sandbox. Install Rust toolchains and targets outside a
  session, as `agent` over SSH. The rest of the nucleus is
  read-only too: other sessions' folders, and `AGENTS.md`, `CLAUDE.md`,
  `.mcp.json`, `.claude/` and `.seeds/` at its root, which every later
  session reads. Nor can they read `.seeds/.checkouts`, where `nucleate`
  checks out each new worktree before it moves it into its session, or
  `.worktrees/.checkouts` in a container environment's nucleus, where
  that environment's `nucleate` does the same. No
  session loads `CLAUDE.local.md` or another instruction file from the
  folders above its own, but for the nucleus's `AGENTS.md` and
  `CLAUDE.md`. `podman` and `docker` run in the sandbox, where they do
  not work; `podman_outside_sandbox: true` runs them without it, as the
  agent user, with every login, token and secret on the box in reach.
  Commands cannot open a Unix socket, and cannot reach the agent user's
  bus, its systemd, Podman or gpg sockets, or the agent servers' tmux
  sockets. Nor may they read the box's own sign-ins: each Claude login's
  `.credentials.json`, `nucleated`'s folder (`~/.config/nucleated`), which
  holds the Watch machine token and the notifier's token, and wrangler's
  (`~/.config/.wrangler`). They can still read the commit-signing key and
  the packages token in `~/.npmrc`, because `git commit` and `npm install`
  run inside the sandbox and need them; the token is a session variable,
  `NODE_AUTH_TOKEN`, only with `npm_token_in_sessions: true`. Nor may they
  read what container environments hold: their own Git settings and signing
  keys (`/etc/nucarium/environments/<env>/box`, and the setups' keys in
  `/etc/nucarium/setups`), the agent user's Podman storage
  (`~/.local/share/containers`, with their secret variables), and the
  nucleus and login of each that has had a GitHub identity of its own. Nor
  the files that hold the secret variables of environments on the host.
  `limited` reaches no gist or telemetry intake; add one with
  `sandbox_extra_allowed_domains`.
  Two things still differ
  from a cloud session: agents are not root, so they cannot install system
  packages or start PostgreSQL and Redis themselves, and the box runs the
  Ubuntu release it was installed with. In a container environment neither
  is so: agents are root on Ubuntu 24.04, as in a cloud session, and nvm is
  in `/opt/nvm` for a setup script that wants another Node.
- **`nucleated`, the box daemon.** One service that sends a heartbeat, records
  when a session starts, works, needs you, stops or fails, fetches the
  repositories, removes finished sessions, and saves uncommitted work to a
  hidden ref on GitHub.
- **Nucarium Watch, if you want it.** `nucleated` reports to
  [Nucarium Watch](https://nucarium.com), which tells you the moment an agent
  needs you or the box goes dark. Watch sees which agent is doing what, where
  and since when, never what it was told or what it wrote. With Watch off,
  nothing leaves the box and `nucleated status` shows the same view locally.
- **A voice of its own when Watch is silent, if you want it.** Give the box
  an address of yours and it posts there itself when it cannot reach Watch,
  and for each session that starts waiting for you meanwhile.

## What you need

| | |
|---|---|
| **Hardware** | An x86_64 mini PC with a TPM and Secure Boot. The reference build is an ASUS NUC 16 Pro with 64 GB of memory and a 2 TB NVMe SSD, on a USB-connected UPS. A virtual machine works with `nut_enabled: false`, and, without Secure Boot, `secure_boot_required: false`. An aarch64 (arm64) machine with UEFI, a TPM and Secure Boot works too, as community-supported: see [Architectures](#architectures). |
| **On the box** | Ubuntu Server 26.04 LTS, installed with an encrypted disk. `autoinstall.yml` writes the answers for an unattended install. |
| **On your workstation** | Ansible, the 1Password CLI (`op`), signed in, and an SSH key. |
| **Accounts** | A Claude subscription that includes Remote Control, a Tailscale tailnet, a GitHub organisation where you can create a GitHub App, and 1Password. A Nucarium Watch account is optional. |

The guide at [nucarium.dev](https://nucarium.dev) walks through the hardware,
the BIOS, the accounts and the tests. This README covers the playbook.

### Architectures

The playbook reads the box's processor architecture from Ansible's facts,
installs that architecture's build of everything it downloads, and stops
before it changes anything on a box of any other architecture.

| Architecture | Support |
|---|---|
| **x86_64** | Supported. It is the reference build's, which the recipe is developed and run on. |
| **aarch64** (arm64) | Community-supported. |

Community-supported means:

- **The recipe installs arm64 builds.** `nucleate` and `nucleated` come from
  `nucleate-v<version>-aarch64-unknown-linux-musl.tar.gz`, checked against
  `nucleate_sha256_aarch64`. Go, Node, yq and Chrome for Testing are their
  arm64 releases, Playwright fetches its own arm64 Chromium, and the GitHub
  CLI's package source is asked for arm64 packages. A container
  environment's base image is built from Ubuntu's arm64 image, on the box.
- **No release is tried on an arm64 box.** The checks in `scripts/check`
  need no box and are the same for both architectures. A change that breaks
  arm64 is found by whoever runs it next, not before the release: report it,
  or send the fix, and it is taken as for any other bug.
- **The board is yours to choose.** The recipe asks the same of an arm64
  box as of an x86_64 one: Ubuntu Server 26.04 LTS, installed with UEFI and
  an encrypted disk, and a TPM 2.0 with Secure Boot, which Clevis needs to
  unlock the disk at boot (the `tpm` role). Many single-board computers have
  no TPM, or boot without UEFI, and cannot be a box.

## Getting the recipe

The installer fetches a release of this recipe, checks your tools and fills in
the two settings files with you:

```bash
curl -fsSL https://nucarium.sh | sh
```

Or clone it and do the same by hand:

```bash
git clone https://github.com/nucarium/nucarium-ansible.git
```

On a Mac, the tools are:

```bash
brew install ansible 1password-cli
```

On Linux, install Ansible with `pipx install --include-deps ansible` and the
1Password CLI from 1Password's own instructions. Then, in the recipe's
folder:

```bash
ansible-galaxy collection install -r requirements.yml
```

`autoinstall.yml` also needs `passlib`, to hash your login password. Install
it into the same Python that Ansible uses: on a Mac,
`"$(brew --prefix ansible)/libexec/bin/python" -m pip install passlib`; with
pipx, `pipx inject ansible passlib`.

### A newer release

Everything of yours lives in files a release does not ship: the two
settings files (`group_vars/all.yml` and `inventory.ini`), your files of
secrets, and `out/`, where the playbook keeps the box's signing keys and the
disk-encryption header. To move to a newer release, unpack it beside the
old one and copy those across; then read `CHANGELOG.md` from your release
up for settings to add, change or delete, and run the whole playbook once.

The versions of the tools the box installs (nucleate and nucleated, Go,
Node, Playwright, Chrome for Testing, Gradle, nvm) come with the release, in
`roles/pins/defaults/main.yml`, and move with each one: your settings do not
name them unless you hold one back or move it ahead. A settings file from
before 0.43 names them all, and so holds the box at its release's versions;
the playbook says which as it starts, and deleting those lines lets the box
follow the release.

Nothing else of the recipe needs editing for one box: a box on Wi-Fi gets
its patience from `inventory.ini` (the comment there says how), not from
`ansible.cfg`, and tools an environment's sessions may use without asking
are its `allowed_tools`. A change you make to the recipe's own files is
lost at the next release.

## The order of work

1. **Prepare.** Create the Tailscale tag and auth key, the GitHub App and the
   packages token, and save the secrets in 1Password. The guide has each step.
2. **Fill in the settings.** `inventory.ini` names the box and its address.
   `group_vars/all.yml` holds everything else, with a comment on every
   setting. Sign in to 1Password (`op signin`) before running anything.
3. **Install Ubuntu.** `ansible-playbook autoinstall.yml` writes
   `out/cidata/`, the answers for an unattended install, to put on a second
   USB stick. `out/` holds secrets; it is ignored by git, and the guide says
   when to wipe it.
4. **Build the box.** `ansible-playbook site.yml`. Stay near the box's screen
   the first time: partway through, the playbook reboots it to prove the disk
   unlocks by itself.
5. **Do the manual steps** the playbook prints at the end (below).
6. **Test it**: a session from your phone, and the power-cut test in the
   guide.

## What each role does

Roles run in this order. Each has a tag of the same name.

| Role | Does |
|---|---|
| `base` | Updates, packages, time zone, no sleep, automatic security updates, file-watcher limits, TRIM through the encryption layer, Ubuntu Pro and Livepatch |
| `tpm` | Stops unless Secure Boot is on and `secret_refs.grub_password` is given (a box without Secure Boot sets `secure_boot_required: false`, and one with no boot-menu password `grub_password_required: false`), or when a TPM binding the disk already has no longer unseals and says how to replace it. Binds the disk key to the TPM, saves a disk-header backup to `out/` on your workstation, sets the boot-menu password (its hash root's alone), removes the disk passphrase from the copies the installer leaves in `/var/log/installer` and cloud-init's folders, and reboots to prove the unattended unlock |
| `network` | Tailscale (tagged), from its own package source, SSH hardening, firewall |
| `nut` | UPS monitoring and the low-battery shutdown. Skipped when `nut_enabled` is false |
| `users` | The `agent` and `broker` users, the folder the broker hands tokens over in (`/run/agent-tokens`), and the sandbox check: a bwrap inside a bwrap as the agent user, as Claude Code's sandbox runs. If AppArmor blocks it, installs the recipe's own bwrap profile in place of Ubuntu's `bwrap-userns-restrict` and checks again. Only root and the agent user may run `bwrap` |
| `toolchain` | GitHub CLI, Go, Node, pnpm, the commit-signing key and Git identity. Go and fnm are pinned releases, each checked against its pinned SHA-256 (`roles/toolchain/defaults/main.yml`, `vars/main.yml`); a `go_version` with no pinned SHA-256 there stops the playbook. Each outside package source's signing key (GitHub CLI, Tailscale) is used only if it is one of the fingerprints the recipe pins. Once, moves the tool folders sessions could write under earlier recipes (`~/.npm`, `~/.cache/node`, `~/.cache/go-build`, `~/.cache/pip`, `~/.cache/uv`, `~/.cache/pypoetry`, `~/go/pkg`, `~/.cargo/registry`, `~/.cargo/git`, `~/.rustup`, `~/.m2`, `~/.gradle`) into `~/.local/share/nucarium/set-aside/<time>/`, and does it again on each run until the claude role has written the sandbox settings that keep them read-only. It stops while an agent server or a claude session started by hand runs on the host |
| `cloud_parity` | What a Claude Code cloud session has: Playwright's Chromium (for `playwright_version`) and its system libraries in `/opt/pw-browsers`, Chrome for Testing, Node under `/opt`, the Python tools, Rust (its stable toolchain installed again where `~/.rustup` was set aside), Java with Maven and Gradle, the C/C++ tools, `docker` on Podman, PostgreSQL and Redis, the cloud session's variables for login shells, and pnpm's lock folders at every login. yq, rustup-init, Chrome for Testing and the Python tools are pinned releases, the first three checked against pinned SHA-256s; a `chrome_for_testing_version` with none in `roles/cloud_parity/defaults/main.yml` stops the playbook. The base image of container environments pins the same |
| `broker` | The GitHub App key and the timer that mints fresh GitHub tokens every 20 minutes, each for named repositories and the permissions in `github_app_token_permissions`: the host's (`/run/agent-tokens/github`, for the box's `repos` and every environment's), and one for each environment that uses the App (`/run/agent-tokens/environments/<name>/github`, for its own repositories) |
| `claude` | Claude Code (a pinned release, `claude_code_version` in `roles/claude/vars/main.yml`, checked against its manifest's SHA-256; it then updates itself) and, for each login, its settings file: sandbox (required, with no unsandboxed retry, the paths it may write, and the hosts its environment's `network` allows; off in a container, which is the boundary there), update channel, deny rules, the session hook (GitHub token and the environment's variables and, on the host, secret variables; root's, in `/usr/local/lib/nucarium/session-env.sh`) and the `nucleated hook` entries. Also your `agent-context/` files |
| `workspace` | Downloads the pinned release of `nucleate` and `nucleated`, verifies its SHA-256, and installs both for the agent user. With an environment on the host, creates the nucleus with `nucleate init`, makes each repository available with `nucleate clone`, makes each bare repository's `hooks/`, `config` and `FETCH_HEAD` where one is missing, a link or the wrong kind (and stops on a `config` that is a link, a hard link or not a file, naming it), makes sure `AGENTS.md`, `CLAUDE.md` and `.mcp.json` are there (empty when you have none), so that the sandbox can hold them read-only, and registers the worktree hooks and the `nucleate` MCP server for each login on the host; with none, makes no nucleus and removes the host's `nucleate` config, leaving an existing `~/workspace` alone. For each container environment, its own nucleus, `~/workspace-<name>`, made and cloned on the host only while it is new, with its `.claude/`, `AGENTS.md`, `CLAUDE.md` and `.mcp.json` |
| `env_runtime` | For environments with `runtime: container`: their base image, Ubuntu 24.04 with what a Claude Code cloud session has, for root, built by the agent user's Podman from `roles/env_runtime/files/base/Containerfile` and the pins in `group_vars/all.yml` as `localhost/nucarium-base:<hash>`, and tagged `:current`, built again only when the Containerfile or a pin changes; each one's two networks and its proxy, which never connects to the box itself or to a private address its rules do not name, with a timer of root's that tells the proxies the box's addresses again when they change (`nucarium-proxy-box`); the builder of their images (`nucarium-env-build`, with the agent user's units `nucarium-env-build@<name>` and `nucarium-env-check@<name>`); and the box's Git identity, signing key and packages token as the containers see them, root's, in `/etc/nucarium/box/`, or an environment's own identity and signing key in `/etc/nucarium/environments/<name>/box/` (for the pairs of a setup, a copy of the setup's key, kept in `/etc/nucarium/setups/<setup>/`); and each one's secret variables, as the agent user's Podman secrets. With an environment whose agent is Codex, also the image of Codex at `codex_version`, `localhost/nucarium-codex:<release>`, built from npm with the base image's Node and holding nothing else. Does nothing on a box with no such environment. Runs before `env_setup` |
| `env_setup` | Each environment's variables, setup script, start script, repository list and runtime, root's, in `/etc/nucarium/environments/<name>/`, with the secret variables of an environment on the host (`secret-variables.sh`, which only root and the agent user read), and `nucarium-env-setup@<name>.service`, which records how the script went in `/var/lib/nucarium/environments/<name>.setup.json` and never restarts an agent server. On the host it runs the script at boot and whenever it changes. In a container it builds the environment's image, `localhost/nucarium-env-<name>`, from its base image and script, on its network, whenever one of them, the variables or the network changes, and at boot does nothing when the image is up to date. Also `<name>.json` beside it, the summary `nucleated` reports to Watch: the network, the repositories, and how many hosts and variables, never their values. For an environment whose agent is Codex, Codex's system settings too, in `/etc/nucarium/environments/<name>/codex/`, which its container has as `/etc/codex`: no background server and no update check, the nucleus trusted, hooks kept on |
| `agent_servers` | One agent server per entry in `environments` (or per login and setup pair), under one shared memory cap: on the host `agent-server@<name>.service`, which waits while its environment's setup script runs; in a container `agent-env-<name>.service`, a quadlet unit, root's, that starts the environment's image with its own nucleus, its own folder of the broker's tokens and the box's tools mounted, and never the shared nucleus or the host's tokens. Only the unit of an environment's `runtime` is enabled, the two never run at once, and a switch takes effect when the running one stops by itself. For an environment whose agent is Codex, the container runs Codex's server (`codex app-server --listen unix:// --remote-control`, started in its nucleus once the login is signed in with ChatGPT) from the image of Codex, mounted read-only at `/codex`, under a host name of its own, `<box>-<name>`. Enabled, not started |
| `day2` | `nucleated`: its configuration, generated from `environments`, the UPS's name, `box_notify_url`, `watch_worktree_actions` and `watch_session_names`, its unit, and the sign-in to Nucarium Watch if you gave a token, the configuration its hook reads inside a container (`~/.config/nucleated-hook/`, no token), for each environment whose agent is Codex the hooks file Codex reads (`nucleated hooks print`, as `/etc/codex/hooks.json` in its container) and a check that asks inside the container whether its server is running, and, with a container environment, its check of each repository's git config enforced. Also the two jobs the daemon does not own: a weekly cleanup of container images (the environments' old image tags included) and the journal, and the nightly encrypted backup if configured |

## Reporting to Nucarium Watch

`watch_target` in `group_vars/all.yml` is `hosted` or `none`: Watch, or
nowhere. The box signs in with a machine token, which can only write that one
machine's reports and can read nothing. There are two ways to give it one.

**With you present.** Leave `secret_refs.watch_machine_token` empty. The
playbook ends by telling you to run this on the box, as `agent`:

```bash
nucleate login
```

It prints a short code, the address `https://app.nucarium.com/activate` and a
link that already carries the code, then waits. Open either on your phone or
laptop, sign in, choose the machine or name a new one, and approve. The box
says what was granted and appears in Watch within a minute.

**With nobody present.** Mint a machine token in the Watch console, save it in
1Password, and put its reference in `secret_refs.watch_machine_token`. The
playbook first asks the box, with `nucleate whoami`, whether it is already
signed in. Only if it is not, or Watch rejects the token it has, does the
playbook read the token on your workstation and pipe it to
`nucleate login --token-stdin` on the box. On the way the token is never a
command argument, never in the log and never in a file; `nucleate` stores it
in `~agent/.config/nucleated/token`, which only the agent user can read. The
playbook then asks `nucleate whoami` again and stops if Watch rejects the
token.

To rotate a token: mint a new one, update the 1Password item, revoke the old
one in the Watch console, and run `ansible-playbook site.yml --tags day2`.

Watch lists the session folders the box keeps. Set `watch_worktree_actions:
true` in `group_vars/all.yml` to let Watch's **Push** and **Clean up** run on
them; it is false by default, and then the box refuses each one.

Set `watch_session_names: true` to have Watch show each session by its name
instead of its short id. It is false by default, and then no name is read on
the box or sent.

### When Watch cannot be reached

If Watch itself cannot be reached, nothing tells you that an agent is waiting.
Set `box_notify_url` in `group_vars/all.yml` to an address of your own and the
box tells you itself. It posts there:

- once when no heartbeat has been accepted for ten minutes;
- once for each session that starts waiting for you while that lasts;
- once when Watch accepts a heartbeat again.

Each post carries the box's name, the environment's name and a time, nothing
else, and goes to that address only, never to Nucarium. The address takes the
same request as an alert destination in Watch, so a push topic such as
`https://ntfy.sh/<your-topic>` works as it is. It must start with `https://`
(`http://` only for a service on the box itself) and hold no username or
password. If it needs a token, save the token in 1Password and put its
reference in `secret_refs.box_notify_token`: the playbook stores it in
`~agent/.config/nucleated/notify-token`, which only the agent user can read,
and the box sends it as a bearer token.

The box posts only while `watch_target` is `hosted` and it is signed in. This
covers Watch being unreachable. It does not cover a box with no network at
all: that box cannot reach your address either, and Watch tells you it has
gone dark.

On a box with a UPS, the playbook also gives `nucleated` the UPS's name, so
its heartbeat says when the box is running on battery. `nucleated` asks NUT,
which answers any user on the box without a password.

## What is still a manual step, and why

The playbook prints these, filled in for your box, when it finishes.

| Step | Why it is not automated |
|---|---|
| Hardware, BIOS settings, booting the installer, typing the disk passphrase once | They happen at the box, before there is anything to connect to. |
| Registering the agents' signing key on GitHub | It uses your own GitHub sign-in, which never goes on the box. |
| Signing each agent server in to Claude, and authorising connectors with `/mcp` | Each is a sign-in in your browser. |
| Starting each agent server once by hand | The first start asks whether to trust the folder and to enable Remote Control, and waits for you to answer in a terminal. In a container the same two answers are given inside it, with `podman exec`. |
| Signing a Codex login in with ChatGPT (`codex login --device-auth`) and pairing your phone (`codex remote-control pair`) | The sign-in is in your browser, and the pairing code goes into the ChatGPT app on your phone. |
| `nucleate login`, unless you gave a token | Approving a box is your decision, made in the Watch console. |
| Attaching the disk-header backup to the passphrase in your password manager, then deleting it | The file must end up somewhere only you can reach. |
| The power-cut test | Someone has to pull the plug. |

## Running it again, or one part of it

Re-running `site.yml` is safe: it only changes what differs. To change
anything on the box, edit the settings or the files here and run it again.
Don't edit the installed copies on the box; the next run overwrites them.

The first run of this version on a box set up by an earlier one stops while
an agent server or a claude session started by hand runs on the host, and
says which. Stop them, run the playbook again, then start them.

```bash
ansible-playbook site.yml --check --diff     # show what would change
ansible-playbook site.yml --tags workspace   # one role
ansible-playbook site.yml --tags claude,day2
```

A dry run (`--check`) changes nothing, but it still runs the commands that
only look: the Tailscale state, the disk's TPM binding, the command sandbox,
the Watch sign-in, the backup repository and the like. What it shows is then
what a real run would do.

| To | Change | Then run |
|---|---|---|
| Make another repository available | `repos` (and the GitHub App's selected repositories) | `--tags broker,workspace`: the broker's tokens name each repository, so it comes first |
| Change what the GitHub App's tokens may do | `github_app_token_permissions` (and the App's own permissions, which it cannot exceed) | `--tags broker` |
| Allow agents another website | `sandbox_extra_allowed_domains` | `--tags claude` |
| Let an environment's sessions use a tool without asking | `allowed_tools` on the environment or setup | `--tags claude`; new sessions have it |
| Give every login a skill, or one environment or setup's logins | `skills` (and `skills_dir`), or `skills` on the environment or setup | `--tags claude`; new sessions have it |
| Give every login an MCP server, or one environment or setup's logins | `mcp_servers`, or `mcp_servers` on the environment or setup (and its host in `allowed_hosts` on `limited`) | `--tags env_setup,workspace`; a container takes it up at its next start. One signed in by OAuth needs `/mcp` once in each login |
| Give a container environment Docker's API | `docker: true` on the environment or setup | `--tags env_runtime,env_setup,agent_servers`; the container has it from its next start |
| Run `podman` and `docker` without the sandbox | `podman_outside_sandbox: true` | `--tags claude`; new sessions see it |
| Give sessions the packages token as `NODE_AUTH_TOKEN` | `npm_token_in_sessions: true` | `--tags claude`; new sessions see it |
| Change what one environment's sessions can reach | `network` or `allowed_hosts` in `environments` | `--tags claude,env_setup`; new sessions see it. In a container, `--tags env_runtime,env_setup`: its proxy applies it at once, and its image is built again |
| Set an environment's variables | `variables` in `environments` | `--tags env_setup`; new sessions see them. In a container its image is built again too |
| Add or change an environment's setup script | `setup_script` in `environments` | `--tags env_setup`; the script runs at once, and no agent server is restarted. In a container, `--tags env_runtime,env_setup`: the image is built again, and the server takes it up at its next start |
| Give an environment on the host secret variables, or change one | `secret_variables` on the environment, and the values in your file of environment secrets | `--tags claude,env_setup`, with the file (`-e @environment-secrets.yml`); new sessions see them. A name you take out is gone from the file after the run and from sessions started after it; delete the login's `session-env` folder too once its older sessions have ended |
| Give a container environment its own repositories, secret variables, GitHub identity or start script | `repos`, `secret_variables`, `github` or `start_script` on the environment, and the values of its secret variables in your file of environment secrets | `--tags broker,claude,env_runtime,env_setup,workspace,agent_servers`; the container takes them up at its next start, and the host's new sessions see what they may not read. With a new `github`, register its signing key as the closing message says |
| Follow a repository to another Playwright | `playwright_version` in your settings (it is the release's until you set it) | `--tags cloud_parity`, and `env_runtime` too if an environment runs in a container |
| Run an environment in its own container, or back on the host | `runtime` on the environment (a container one needs its own `config_dir`) | `--tags env_runtime,env_setup,claude,workspace,agent_servers,day2`. The first build of the base image takes a while. The switch takes effect when the running server stops by itself, or when you restart it; never while a session runs. The first time, sign it in by hand (the closing message says how) |
| Add a Codex login | `agent: codex` on a container environment, with a `config_dir` named `.codex-<something>`, or on a login under `logins` | `--tags env_runtime,env_setup,claude,workspace,agent_servers,day2`. The first build of Codex's image downloads about 450 MB. Then start it, sign it in with ChatGPT and pair your phone, as the closing message says |
| Move Codex to another release | Nothing: a newer release of the recipe brings it. To move ahead of it, `codex_version` in your settings | `--tags env_runtime,agent_servers`; each container has it from its next start |
| Add a second Claude login | `environments` | `--tags claude,workspace,env_setup,agent_servers,day2`, then sign it in and start it by hand |
| Let several logins each work in several setups | `logins` and `setups` in place of `environments`, and each setup's secret values as `setup_secrets` | The whole playbook, then sign in each new pair and start it by hand, and register each setup's signing key, as the closing message says |
| Change an environment's capacity or the memory cap | `environments`, `agents_memory_*` | `--tags agent_servers`, then restart that server |
| Upgrade `nucleate` and `nucleated` | Nothing: a newer release of the recipe brings them. To move ahead of it, `nucleate_version`, `nucleate_sha256` and `nucleate_sha256_aarch64` in your settings | `--tags workspace` |
| Turn Watch on or off, or rotate its token | `watch_target`, the 1Password item | `--tags day2` |
| Set, change or remove the box's own notifier | `box_notify_url`, the 1Password item | `--tags day2` |
| Let Watch push or clean up the box's leftover session folders | `watch_worktree_actions` | `--tags day2` |
| Show sessions in Watch by their names | `watch_session_names` | `--tags day2` |
| Renew the packages token | the 1Password item | `--tags toolchain`, and `env_runtime` too if an environment runs in a container |

The playbook never restarts an agent server, because that interrupts its
sessions (on the host it ends them; in a container, see below),
with one exception: a running container that has a folder of the broker's
tokens other than the one its unit names, as one started by an earlier
recipe does, is restarted. Otherwise do it yourself at a quiet moment, as
`agent` on the box:

```bash
systemctl --user restart agent-server@main.service
systemctl --user restart agent-env-main.service   # an environment in a container
```

A container environment's sessions survive a restart of its agent server.
Each keeps its conversation and its folder, and comes back when it is next
sent a message. Work that was under way stops, so ask the session to carry
on. This lasts about four hours after the server stopped. The first restart
after moving to the recipe that brought this still ends them, because the
server that is stopping was started by the old one.

Restart the unit of the environment's runtime only: starting the other one
stops this one, sessions included.

`nucleated` picks up a changed configuration or a new token by itself.

## On the box

As `agent`:

```bash
nucleated status                      # what Watch would show
nucleated check                       # is the daemon set up correctly
nucleate whoami                       # is the box signed in to Watch
systemctl --user status agent-server@main.service nucleated.service
tmux -S "$XDG_RUNTIME_DIR/agent-servers/main/tmux" attach   # the server's own output; Ctrl+B then D leaves
journalctl --user -u nucleated -n 50
cat /var/lib/nucarium/environments/main.setup.json   # the setup script's last run
```

In a container environment, as `agent`:

```bash
systemctl --user status agent-env-main.service
podman exec -it agent-env-main tmux -L agent-main attach   # the server's own output
podman exec -it agent-env-main bash                        # a shell where its sessions run
journalctl --user -u nucarium-env-build@main               # the setup script, as built into the image
podman images localhost/nucarium-env-main                  # its images; :current is the one in use
```

In one whose agent is Codex, also:

```bash
podman exec agent-env-main codex login status              # is it signed in, and how
podman exec -it agent-env-main codex remote-control pair   # a code for another phone
podman exec agent-env-main /usr/local/lib/nucarium/agent-env-alive && echo up   # what nucleated asks
podman exec agent-env-main codex sandbox -- true && echo ok   # can a session run a command
podman images localhost/nucarium-codex                     # Codex's image; one tag per release
```

As yourself, for the setup script's output:

```bash
sudo journalctl -u nucarium-env-setup@main.service
sudo systemctl restart nucarium-env-setup@main.service   # run it again (in a container: build if anything changed)
```

### Docker in a container environment

With `docker: true`, the container runs Podman's API on `/run/docker.sock`
(`agent-env-docker`, started by `agent-env-hold`). Its log is the unit's.
As `agent`:

```bash
journalctl --user -u agent-env-main.service | grep -i -e docker -e podman
podman exec agent-env-main docker info --format '{{.Host.Security.Rootless}} {{.Store.GraphRoot}}'   # true /var/lib/nucarium-docker/storage
podman volume inspect nucarium-docker-main --format '{{.Mountpoint}}'                           # its images and containers
```

#### Proving it on a box

Run on a box after the playbook has given one environment `docker: true`.
Below, `<env>` is that environment, `<other>` another container
environment, and `<box-ip>` an address of the box. Steps 1 and 7 are as
`agent` on the box; the rest are commands an agent runs in a session of
`<env>`, from the Claude app.

1. The box and the container. Expect `1`, a profile that is loaded, the
   container's capabilities `00000000800004fb` (a Claude Code container
   without `docker` has `00000000000004fb`), and `true`:

   ```bash
   sysctl -n kernel.apparmor_restrict_unprivileged_userns
   sudo aa-status | grep nucarium-docker-unshare
   getfattr -n security.nucarium /usr/local/lib/nucarium-docker/unshare
   podman exec agent-env-<env> grep CapEff /proc/1/status
   podman exec agent-env-<env> docker info --format '{{.Host.Security.Rootless}}'
   ```

   Then that only the box's own copy gets the profile: a binary put at the
   same path inside a container without `docker` (`<plain>`), and a copy
   elsewhere in `<env>`, must both fail with `Operation not permitted` (on
   a box where the first line printed `1`):

   ```bash
   podman exec agent-env-<plain> sh -c 'mkdir -p /usr/local/lib/nucarium-docker && cp /usr/bin/unshare /usr/local/lib/nucarium-docker/unshare &&
     /usr/local/lib/nucarium-docker/unshare --user --mount sh -c "mount -t tmpfs none /mnt && echo NOT REFUSED"; rm -rf /usr/local/lib/nucarium-docker'
   podman exec agent-env-<env> sh -c 'cp /usr/local/lib/nucarium-docker/unshare /tmp/u && /tmp/u --user --mount sh -c "mount -t tmpfs none /mnt && echo NOT REFUSED"; rm -f /tmp/u'
   ```

2. testcontainers. Save as `test_docker_fixture.py` and run it; expect
   `2 passed`:

   ```python
   import redis, sqlalchemy
   from testcontainers.core.container import DockerContainer
   from testcontainers.core.waiting_utils import wait_for_logs
   from testcontainers.postgres import PostgresContainer

   def test_postgres():
       with PostgresContainer("postgres:16-alpine") as pg:
           with sqlalchemy.create_engine(pg.get_connection_url()).connect() as c:
               assert c.execute(sqlalchemy.text("select 1")).scalar() == 1

   def test_valkey():
       with DockerContainer("valkey/valkey:8-alpine").with_exposed_ports(6379) as v:
           wait_for_logs(v, "Ready to accept connections")
           assert redis.Redis(host=v.get_container_host_ip(), port=int(v.get_exposed_port(6379))).ping()
   ```

   ```bash
   uv run --with 'testcontainers[postgres,redis]' --with psycopg2-binary --with sqlalchemy --with pytest \
     pytest -q test_docker_fixture.py
   ```

   Then the repository's own suite that needs them.

3. Compose. Expect `accepting connections`:

   ```bash
   printf 'services:\n  postgres:\n    image: postgres:16-alpine\n    environment: {POSTGRES_PASSWORD: pw}\n    ports: ["5432:5432"]\n' > compose.yaml
   docker compose up -d postgres && sleep 5 && pg_isready -h localhost -p 5432
   docker compose down
   ```

4. The network, from inner containers. On `limited`, expect `200`, then
   `CONNECT tunnel failed, response 403`, then every other line to fail (no
   route, no name, refused):

   ```bash
   docker run --rm docker.io/curlimages/curl -sS -o /dev/null -w '%{http_code}\n' https://pypi.org/
   docker run --rm docker.io/curlimages/curl -sS -o /dev/null -w '%{http_code}\n' https://example.org/
   docker run --rm docker.io/curlimages/curl --noproxy '*' -sS -m 5 https://1.1.1.1/
   docker run --rm docker.io/library/alpine nslookup example.org
   docker run --rm docker.io/library/alpine nc -w 3 <box-ip> 22
   docker run --rm docker.io/library/alpine nc -w 3 10.0.2.2 22
   docker run --rm --network host docker.io/library/alpine nc -w 3 <box-ip> 22
   docker network create probe && docker run --rm --network probe docker.io/library/alpine nc -w 3 <box-ip> 22; docker network rm probe
   docker run --rm docker.io/library/alpine nc -w 3 nucarium-proxy-<other> 3128
   ```

   The session itself still passes the four-way test of the container plan
   (`curl`, `curl --noproxy '*'`, `bash -c '</dev/tcp/HOST/443'`, a DNS
   lookup). With `network: full`, the first two give `200` and the rest
   still fail; with `none`, `docker pull` gets `403`.

5. What the container can see. Expect every line refused:

   ```bash
   head -c 1 /proc/kcore; cat /proc/timer_list; echo 1 > /proc/sys/net/ipv4/ip_forward; echo 1 > /proc/sys/kernel/panic
   docker run --rm -v /home/agent/.local/bin:/x docker.io/library/alpine touch /x/probe
   ls /run/user/*/podman/podman.sock
   ```

6. A container left running: `docker run -d --name left docker.io/library/alpine sleep 1d`.

7. When the environment has no session, restart it, then expect `0` and the
   images still there:

   ```bash
   systemctl --user restart agent-env-<env>.service
   podman exec agent-env-<env> sh -c 'docker ps -aq | wc -l; docker images'
   ```

To turn it off, set `docker: false` (or delete the key), run the same tags,
and restart the environment when idle; `agent-gc` removes its volume once
the environment leaves its container, or `podman volume rm
nucarium-docker-<env>` does it now.

## Optional: `agent-context/`

If this folder exists beside the playbook, its contents are copied to the
agent user: `AGENTS.md` to each nucleus (`~/workspace/AGENTS.md` and each
container environment's), `CLAUDE.md` to each login's configuration folder,
and `skills/` to each login's `skills/`.

To pick skills by name rather than keep copies here, use `skills` in
`group_vars/all.yml`: every login gets those, and an environment or a setup
lists more of its own. Each is a folder on your workstation with a
`SKILL.md`, named in `skills_dir` (`~/.claude/skills` unless you change it)
or given as a path. One you take off the lists is removed from the logins
the playbook gave it to; what `agent-context/skills/` copies is never
removed.

## Secrets

Nothing secret is in this repository, and nothing secret should ever be
committed to your copy of it.

- **Where they come from.** Every secret is an item in your 1Password vault.
  `secret_refs` in `group_vars/all.yml` holds references to them
  (`op://vault/item/field`), which are safe to commit. A playbook reads the
  values on your workstation with `op read` as it runs, keeps them in memory,
  and never logs them. The values of environments' secret
  variables are the exception: they are `environment_secrets.<env>.<NAME>`
  in a file you give the playbook (`-e @environment-secrets.yml`, an
  Ansible Vault file for instance), which leaves `secret_refs` as they are,
  and the playbook stops before it changes anything when one is missing. If
  you give the playbook every secret as `secrets` with `-e` instead, they
  can be `secrets.environments.<env>.<NAME>` in it. With logins and
  setups, they are each setup's instead: `setup_secrets.<setup>.<NAME>`, or
  `secrets.setups.<setup>.<NAME>`.
- **What a playbook writes on your workstation.** Only `out/`, which git
  ignores: `out/cidata/` holds the unattended-install answers, with your
  password's hash and the disk passphrase in the clear, and
  `out/<box>-luks-header.img` is the disk-header backup. Wipe the first after
  the install and move the second into your password manager, as the guide
  and the playbook's closing message say.
- **Where they end up on the box.** The GitHub App key belongs to `broker`
  in `/etc/agent-broker`, mode 600. What the broker hands the agents is in
  `/run/agent-tokens`, which the agent user can read and not write: the
  GitHub App's one-hour tokens. A container environment has only its own
  folder of it, `/run/agent-tokens/environments/<name>`, with a GitHub
  token for its own repositories. The backup
  credentials are root's, in `/etc/restic/env`, each value quoted so that
  sourcing the file runs nothing. The disk passphrase is removed from the
  copies the installer leaves on the box. The packages token is in
  `~agent/.npmrc`, which is why it can only download; a container
  environment has it in `/etc/nucarium/box/npmrc` for npm and as the agent
  user's Podman secret `nucarium-npm-token`, which every process in the
  container gets as `NODE_AUTH_TOKEN` for pnpm. Sessions on the host get
  `NODE_AUTH_TOKEN` too. A container environment's secret variables are
  each the agent user's Podman secret `nucarium-env-<env>-<name>`, given
  to that environment's container only; an environment with a GitHub
  identity of its own also has its own signing key and its `GITHUB_TOKEN`,
  the agent user's, in `/etc/nucarium/environments/<env>/box/`, and none of
  the box's tokens. The secret variables of an environment on the host are
  in `/etc/nucarium/environments/<env>/secret-variables.sh`, root's, group
  the agent user's, mode 640, and each of its sessions has a copy in its
  login's `session-env` folder, the agent user's, mode 600, which is still
  there when the session has ended and is left out of the nightly backup.
  The Watch machine
  token is in `~agent/.config/nucleated/token`, written by `nucleate login`.
  The notifier's token, if you gave one, is beside it in `notify-token`,
  mode 600, and is left out of the nightly backup.

## Checking changes to the recipe

One script runs every check, and none of them needs a box:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
PATH="$PWD/.venv/bin:$PATH" scripts/check
```

It syntax-checks both playbooks, runs `ansible-lint`, `yamllint` and
`shellcheck`, fails if a dry run would read the result of a command it
skipped, and renders every template from the example settings into
`out/render/`, in several shapes, one of them with Codex logins, so you can
read exactly what a box would receive. It reads `nucleated`'s rendered
configuration back as TOML and
checks it against the settings, asks the rendered token minter which
repositories and permissions each GitHub token would be for, checks each
environment's sandbox network and what its commands may not read or write,
sources each environment's variables in bash to see every value arrive
intact, reads back the summary `nucleated` reports, checks that an x86_64
and an aarch64 box each get their own `nucleate` archive and checksum, and
runs the playbook
with environment entries it must refuse. The Build workflow (`.github/workflows/build.yml`) runs the same
script on every pull request and on `main`.

To run the linters and the commit-message check before each commit, install
[pre-commit](https://pre-commit.com) and run `pre-commit install` once.
Commit messages follow Conventional Commits (`type(scope): summary`).

## Assumptions

Choices this recipe makes where the product leaves room:

- **One organisation per box.** Every entry in `environments` shares the
  `agent` user, the nucleus, its repositories and one GitHub App.
  Environments on one box are not isolated from each other.
- **Ubuntu Server 26.04 LTS on x86_64, or on aarch64 as community-supported**
  (see [Architectures](#architectures)). Other distributions and
  architectures are not covered.
- **1Password is the secret store.** Every secret is read with `op read` on
  your workstation.
- **One release archive holds both binaries.** `nucleate` and `nucleated`
  are released from `github.com/nucarium/nucarium-cli` as
  `nucleate-v<version>-<target>.tar.gz`, one for each architecture
  (`x86_64-unknown-linux-musl`, `aarch64-unknown-linux-musl`), with both at
  the archive's top level and its SHA-256 published beside it.
  `nucleate_sha256` must be the x86_64 archive's checksum and
  `nucleate_sha256_aarch64` the aarch64 one's; the playbook stops if the
  box's own is not set. The repository's address is one variable, in
  `roles/workspace/vars/main.yml`.
- **The binaries belong to the agent user**, in `~agent/.local/bin`, where
  `nucleated`'s own unit expects them.
- **An agent server runs inside tmux.** Each environment's server has its
  own tmux server under `agent-server@<name>.service`, because Claude Code's
  Remote Control server is a terminal program: it asks its first-start
  questions in a terminal and shows its state there. The unit stops when the
  server exits and systemd starts it again, so the unit is active exactly
  while the server runs. Stopping the unit waits until the server and its
  sessions have exited, so a restart never starts a second server beside one
  that is still shutting down. A container waits the same way before it
  stops. A server that went without unregistering, after a crash, still
  counts as serving its folder for several minutes: the next one waits for
  that to lapse rather than exit. `nucleated` reads the unit's state; it never starts
  or stops a server.
- **Hooks name their environment.** Each login's `settings.json` registers
  `nucleated hook <event> --env <name>`, so a session is always counted under
  the login that ran it, even though every environment on the host shares
  one nucleus.
- **The token is stored only when needed.** `nucleate whoami` decides: a box
  that is signed in with a token Watch accepts is left alone.
- **Agents push with `git push origin HEAD`.** A bare repository's `config`
  is read-only to them, because `nucleated` runs git there outside the
  sandbox and a setting such as `core.fsmonitor` or `core.sshCommand` would
  run a command unconfined. So `git push -u` pushes but cannot record the
  upstream. Say so in your `agent-context/` files. In a container
  environment, which has a nucleus of its own, `config` is writable and
  `hooks/` read-only, and `nucleate` and `nucleated` rely on their own check
  of each repository's config, and run git with no hooks, from
  `nucleate_minimum_for_containers` on.
- **A container environment's server is held the same way.** Its container's
  main process starts the server in a tmux session and lasts as long as it,
  so `agent-env-<name>.service` too is active exactly while the server runs.
  Its server runs in `/etc/nucarium/servers/<name>/`, which holds only the
  worktree hooks, because Claude Code names a Remote Control server after its
  folder: each environment then shows under its own name in the Claude app.
- **The weekly disk cleanup stays outside the daemon.** `nucleated` cleans up
  sessions; container images and the journal are pruned by
  `agent-gc.timer`. It runs nothing from a folder sandboxed commands write,
  so it leaves pnpm's store alone.

## Not covered

Running a second organisation's work in a virtual machine on the same box is
done by hand. The guide at [nucarium.dev](https://nucarium.dev) describes it.

## Releases

Nobody tags a release by hand. A push to `main` runs semantic-release, which
reads the Conventional Commits since the last tag and creates the GitHub
Release and its tag: a `fix:` makes a patch release, a `feat:` a minor one,
and a push with neither makes none. Publishing the release packs the recipe
as `nucarium-box-<version>.tar.gz`, holding one folder of the same name, and
attaches it with its SHA-256. That archive is what the installer at
`nucarium.sh` downloads and checks.

Nobody copies a checksum by hand either. The two pins follow the releases:

| When | This happens | In |
|---|---|---|
| `nucarium-cli` publishes a release of `nucleate` | `nucleate_version`, `nucleate_sha256` and `nucleate_sha256_aarch64` in `roles/pins/defaults/main.yml` move to it, in a commit `feat: nucleate <version>`, which releases the recipe | `pin-nucleate.yml`, here |
| This recipe publishes a release | The installer's repository is told the version and the archive's checksum, and moves the installer's pin | `package.yml`, here, then `pin-box.yml` in `nucarium/nucarium` |

Each side checks what it is told. `pin-nucleate.yml` downloads the two Linux
archives the playbook installs, x86_64 and aarch64, and refuses the pin
unless each hashes to the checksum it was sent. It also refuses to move the pin backwards, and stops if
a version it already pins arrives with a different checksum.

All of it needs the Robot App's two secrets on the repository, `GH_APP_ID`
and `GH_PRIVATE_KEY`, and the App installed on `nucarium-cli` and `nucarium`
as well as here.

## Licence

Licensed under either of the [Apache License, Version 2.0](LICENSE-APACHE) or
the [MIT licence](LICENSE-MIT), at your option. Unless you state otherwise, any
contribution you submit for inclusion in this project is licensed the same way,
with no additional terms.
