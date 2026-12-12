# Changelog

Every change to the settings in `group_vars/all.yml` and `inventory.ini` is
listed here, because the installer at `nucarium.sh` and your own copy of those
two files both depend on their names.

## Commands in a Codex session

This entry has no version number of its own: the release that carries it is
numbered when it is published.

A session of a Codex login could run no command, unless its environment had
`docker: true`: Codex's sandbox stopped with "bwrap: setting up uid map:
Operation not permitted". Now it can.

No setting is added, renamed or removed.

### Roles and tags

| Role | What changed |
|---|---|
| `agent_servers` | A Codex environment's container keeps the `SETFCAP` capability, as one with `docker: true` does. Run `--tags agent_servers`, then restart each Codex environment's server once: `systemctl --user restart agent-env-<name>.service`. |

## An agent for each login, with Codex

This entry has no version number of its own: the release that carries it is
numbered when it is published.

A login can now be a Codex login. A container environment with
`agent: codex`, or a login with it under `logins`, runs Codex's own server
in place of Claude Code's. The ChatGPT phone app reaches it, and Nucarium
Watch shows its sessions as it shows the others. Codex is the release the
recipe pins, in an image of its own that only such a container has,
read-only, with its updater off. Sign each one in once with ChatGPT and pair
your phone, as the closing message of the playbook says. A box with no Codex
login gets nothing new and downloads nothing.

### Settings added

| Setting | Default | What it is |
|---|---|---|
| `agent` on an environment or a login | `claude-code` | Which agent the login is: `claude-code` or `codex`. A Codex login needs `runtime: container`. Written under `environments` it needs a `config_dir` named `.codex-<something>`; under `logins` its folders are `.codex-<setup>-<login>`. |
| `codex_version` | the release's | The Codex release a Codex login runs. Set it only to hold it back or move ahead. |

The playbook stops, before it changes anything, on an agent it does not
know, and on a Codex login that is on the host, has a `capacity`, has a
`config_dir` not named `.codex-<something>` or longer than 64 characters,
has an `allowed_hosts` that would allow `releases.openai.com`, or has a
`nucleate_version` older than 0.15.0. `capacity`, `allowed_tools`, `skills`
and `mcp_servers` are Claude Code's: a Codex login gets none of them. Its
`variables` count from its server's next start. No setting is renamed or
removed.

### Roles and tags

| Role | What changed |
|---|---|
| `env_runtime` | With a Codex login, builds `localhost/nucarium-codex:<release>`, about 450 MB the first time. A Codex environment's proxy allows `chatgpt.com` and `auth.openai.com` in place of Claude Code's hosts, and refuses `releases.openai.com` in every network. |
| `env_setup` | Writes a Codex environment's `config.toml` and `requirements.toml` to `/etc/nucarium/environments/<name>/codex`, root's, which its container has read-only as `/etc/codex`. |
| `claude` | Creates each Codex login's folder, which sandboxed sessions on the host cannot read. A Codex login gets no Claude Code settings, skills or MCP servers. |
| `workspace` | Makes `.codex`, `.agents` and `AGENTS.override.md` in a Codex environment's nucleus. Its container has them read-only, the last as `AGENTS.md` itself, so a session cannot leave settings, skills or instructions there for the next. |
| `agent_servers` | A Codex environment's unit: Codex read-only at `/codex`, the login as `CODEX_HOME`, a host name of its own, and Codex's server in place of Claude Code's, started once the login is signed in with ChatGPT. |
| `day2` | Writes each Codex environment into `nucleated`'s configuration with `agent = "codex"` and a check of its server, and its hooks to `/etc/codex/hooks.json`. The backup saves a Codex login's folder without its sign-ins, and the weekly clean-up removes a Codex image no container has. |

To add a Codex login, run
`--tags env_runtime,env_setup,claude,workspace,agent_servers,day2`.

## Sessions that survive a restart

This entry has no version number of its own: the release that carries it is
numbered when it is published.

Restarting a container environment's agent server used to end every session
it was serving. Now they come back when they are next sent a message, with
their conversation and their folder, for about four hours after the server
stopped. Work that was under way stops; ask the session to carry on. Each
server also has one session of its own in the Claude app, which does not
count towards `capacity`.

The first restart on this release still ends the sessions, because the
server that is stopping was started by the earlier one. So pick a moment
with none running. On the host, a restart ends its sessions as before.

Going back to an earlier recipe is not smooth: once a server has kept its
sessions, one started the earlier way refuses to start in the same folder
("already served") for some time.

No setting is added, renamed or removed.

### Roles and tags

| Role | What changed |
|---|---|
| `agent_servers` | Starts a container's server so that Claude Code keeps its sessions, and has `nucleate` keep their folders while it stops. Run `--tags workspace,agent_servers`, then restart each container's server once, with no session in it. |

## MCP servers for the whole box or one setup

This entry has no version number of its own: the release that carries it is
numbered when it is published.

The box can give its Claude logins MCP servers beside nucleate's: some to
every login, some only to an environment's or a setup's. A server signs in
by OAuth once per login, or by a token in a header that names one of the
environment's secret variables. The same URL can be listed under several
names, each with its own account. Until now a container's agent server took
out every MCP server but nucleate's at each start, so the only others were
the login's claude.ai connectors.

### Settings added

| Setting | Default | What it is |
|---|---|---|
| `mcp_servers` | none | MCP servers every login gets: each `name:`, `url:` (http or https), optionally `type: sse` and `headers:`. A header may name the environment's own variable or secret variable as `${NAME}`, in a container only. |
| `mcp_servers` on an environment or a setup | none | Servers its logins get on top of the box's, in the same form; one of the same name takes the box's place. |

The playbook stops, before it changes anything, on an entry that is not a
name and an http(s) URL, a name used twice in one list or that is
`nucleate`, a type other than `http` or `sse`, a key it does not know, a
`${NAME}` on the host, one in a container that is not the environment's own
variable or secret variable, or any other `$` in a URL or header. No setting
is renamed or removed.

### Roles and tags

| Role | What changed |
|---|---|
| `env_setup` | Writes each container environment's servers to `/etc/nucarium/environments/<name>/mcp-servers.json`, root's and read-only in its container. No secret is in it. |
| `agent_servers` | A container's unit sets `AGENT_SERVER_MCP` to that file. At every start its agent server sets those servers in the login's `.claude.json` exactly as listed, beside nucleate's, and still takes out any other; a session's change to a listed one is undone. A server's OAuth sign-in is kept in the login's credentials, which this does not touch. |
| `workspace` | For each login on the host, adds each server with `claude mcp add-json --scope user`, replaces one whose registration differs, and removes one it added before that the settings no longer list (it keeps their names in `.nucarium-mcp-servers` in the login's folder); one added by hand is left alone. |

## Skills by name, for the whole box or one setup

This entry has no version number of its own: the release that carries it is
numbered when it is published.

The box can give its Claude logins skills from your workstation by name:
some to every login, some only to an environment's or a setup's. Until now
`agent-context/skills/` gave the same copies to every login.

### Settings added

| Setting | Default | What it is |
|---|---|---|
| `skills_dir` | `~/.claude/skills` | Where, on your workstation, a skill named in `skills` is: `<skills_dir>/<name>/`, with a `SKILL.md` in it. |
| `skills` | none | Skills every login gets: each a name in `skills_dir`, or a path to a skill's folder (one with a `/`, or starting with `~`). Copied to each login's `skills/<name>/`. |
| `skills` on an environment or a setup | none | Skills its logins get on top of the box's, in the same form. A name on both lists is copied once. |

The playbook stops, before it changes anything, on a skill whose folder is
not there or has no `SKILL.md`, or on two folders with the same name for one
login. No setting is renamed or removed.

### Roles and tags

| Role | What changed |
|---|---|
| `claude` | Copies each login's skills to its `skills/<name>/`, after `agent-context/skills/` (a skill of the same name is the settings'), and keeps the names it copied in `skills/.nucarium-skills`. A skill taken off the settings is removed from the logins it was copied to; nothing else in `skills/` is. Run `--tags claude`; new sessions have them. A container gets them at once: its login's `skills/` is mounted from the box. |

## Tool versions that follow the release

This entry has no version number of its own: the release that carries it is
numbered when it is published.

The versions of the tools a box installs are the release's own and move
with it. Until now they were settings: a settings file carried across to a
new release kept its old versions, so a box stayed on an older `nucleate`
(and the rest) until someone edited it. Now they are defaults in
`roles/pins/defaults/main.yml`; your settings name one only to hold it back
or move it ahead, and the playbook says at the start of every run which ones
your settings hold back.

### Settings moved

| Setting | Default | What to do |
|---|---|---|
| `nucleate_version`, `nucleate_sha256`, `nucleate_sha256_aarch64`, `go_version`, `node_version`, `playwright_version`, `chrome_for_testing_version`, `gradle_version`, `nvm_version` | This release's, in `roles/pins/defaults/main.yml` | Delete them from your `group_vars/all.yml`, unless you mean to hold one. Left in, each keeps the value you have and the box stays on it; the playbook names them as it starts. The same names still work as settings: `nucleate_version` with both checksums, `playwright_version`, or `node_version` (22 or 24). |

No setting is renamed or removed.

### Roles and tags

| Role | What changed |
|---|---|
| `pins` (new) | Defaults only: the nine versions above. `site.yml` lists it first, for every tag. |
| (all) | A run starts by saying which of them your settings set to another value than the release's, and what each is. It changes nothing. |

## Container environments' agent servers start again

This entry has no version number of its own: the release that carries it is
numbered when it is published.

Since the security review of 29 November, the agent server of every
container environment stopped with status 1 a moment after it started, so
the container ended and its unit gave up after five tries. A container
that was already running kept going; one that started again, by itself
after its server went idle or because a run or an operator restarted it,
did not come back. The step that takes every MCP server but nucleate's out
of the login's `.claude.json` stopped the server when it succeeded rather
than when it failed (bash read `python3 ... || echo ... && exit 1` as
`(python3 ... || echo ...) && exit 1`).

### Settings

No setting is added, renamed or removed.

### Roles and tags

| Role | What changed |
|---|---|
| `agent_servers` | `~agent/.local/bin/agent-server` carries on after the step, and stops with its message only when the step fails. Run `--tags agent_servers`; then start any container environment whose unit gave up: `systemctl --user reset-failed agent-env-<name>.service` and `systemctl --user start agent-env-<name>.service`, as `agent`. Containers still running are not restarted. |

## Tools allowed without asking, and settings that survive a new release

This entry has no version number of its own: the release that carries it is
numbered when it is published.

An environment or a setup can list Claude Code permission rules its
sessions may use without asking, which before needed an edit to the
recipe's own files. And the README now says how to move to a newer
release, and where a box on Wi-Fi keeps its connection settings so that a
new release does not lose them.

### Settings added

| Setting | Default | What it is |
|---|---|---|
| `allowed_tools` on an environment or a setup | none | Claude Code permission rules, one per line, added after `mcp__nucleate` to `permissions.allow` in the login's `settings.json`: an MCP server's tools (`mcp__<server>` or `mcp__<server>__<tool>`, which may end in `*`) or a tool with what of it, as `Bash(npm run test:*)` or `WebFetch(domain:docs.example.com)`. On the host and in a container. The deny rules there still win, and on the host the sandbox still holds. The playbook refuses anything that is not a list of such rules. |

No setting is renamed or removed. If you added `allowed_tools` to a copy of
the recipe by hand, delete your edits to `roles/claude/templates/settings.json.j2`,
`tasks/check-environments.yml` and `tasks/expand-setups.yml`: the key works
the same way here.

### Roles and tags

| Role | What changed |
|---|---|
| `claude` | Writes each environment's `allowed_tools` into its login's `settings.json`. Run `--tags claude`; new sessions have them. |

### Connection settings in `inventory.ini`

Nothing changes in `ansible.cfg`. If you edited yours for a box on a slow or
unreliable link (`timeout`, `retries`, `ssh_args`), put the same values on
the box's line in `inventory.ini` as `ansible_ssh_timeout`,
`ansible_ssh_retries` and `ansible_ssh_args` (the comment there has an
example), and use the release's `ansible.cfg` as it is.

## Docker in a container environment

This entry has no version number of its own: the release that carries it is
numbered when it is published.

A container environment can have a Docker-compatible API of its own, for
testcontainers, `docker` and `docker compose`: Podman's, run inside its
container in a user namespace of the container's own, never the agent
user's Podman on the box. Images are pulled through the environment's proxy,
and the containers it starts reach what its sessions reach and nothing
more. An environment without the new key is unchanged.

### Settings added

| Setting | Default | What it is |
|---|---|---|
| `docker` on an environment or a setup | `false` | `true` gives the environment's container Podman's API at `/run/docker.sock`, with `DOCKER_HOST` and `CONTAINER_HOST` set, `docker`, `docker compose` and `docker-compose`, and `TESTCONTAINERS_RYUK_DISABLED=true` and `TESTCONTAINERS_HOST_OVERRIDE=localhost`. Only with `runtime: container`: the playbook refuses it on the host, and refuses those variable names in `secret_variables`. Pulls need `network: limited` (Docker Hub and ghcr.io are on its list) or `full`. Inner containers publish their ports on the container's localhost, share its hostname, set no sysctls, cannot run `--privileged` and have no memory limit of their own. Their images and containers are on the agent user's Podman volume `nucarium-docker-<name>`, kept across starts; each start removes the containers the last one left. |

No setting is renamed or removed, and a settings file without it works as it
is.

### Roles and tags

| Role | What changed |
|---|---|
| `env_runtime` | The base image adds Ubuntu's `podman`, `podman-docker`, `docker-compose-v2`, `slirp4netns`, `uidmap`, `netavark`, `aardvark-dns`, `iptables`, `crun`, `conmon` and `catatonit`, with Podman set up for the API (`/etc/containers/containers.conf.d/nucarium-docker.conf`, `/etc/containers/storage.conf`). Every environment's image has them; only an environment with `docker: true` starts the API. The base image, and so every container environment's image, is built again at the next run. |
| `agent_servers` | Installs `agent-env-docker` in `/usr/local/lib/nucarium`, which `agent-env-hold` keeps running in an environment with `docker: true`. While any environment has it, copies `/usr/bin/unshare` to `/usr/local/lib/nucarium-docker/unshare` (root, the agent user's group, mode 750, as bwrap) with an AppArmor profile, `nucarium-docker-unshare`, that lets it make user namespaces, and checks it does. The profile attaches only to a file there with the extended attribute `security.nucarium=docker-unshare`, which the role sets (installing `attr`) and nothing in a container can, so a binary a session puts at that path in its own container is not covered; with none, unloads and removes both. That environment's unit keeps `CAP_SETFCAP`, adds `/dev/net/tun` and `Unmask=/proc/*`, mounts the volume and the `nucarium-docker` folder, and sets the variables above. No capability is added and `NoNewPrivileges` stays. A running container takes the change at its next start. |
| `day2` | `agent-gc` removes the volume `nucarium-docker-<name>` of an environment that no longer runs in a container, or is gone. |

### A box built with an earlier copy of the recipe

Nothing to do: no environment has the API until you set `docker: true`. To
turn it on for one, set it and run
`ansible-playbook site.yml --tags env_runtime,env_setup,agent_servers`; the
container has the API from its next start.

## Narrower tokens, a tighter sandbox on the host, secret variables on the host, and no Terraform token

This entry has no version number of its own: the release that carries it is
numbered when it is published.

Fixes from a security review of the recipe. The GitHub tokens the broker
mints are for named repositories and named permissions, where each was for
everything the GitHub App is installed on. A container environment has a
token for its own repositories only. The recipe no longer installs Terraform
or handles a Terraform token; an environment on the host can have secret
variables instead, as a container environment can. Sandboxed commands on
the host can no longer read the Claude logins' sign-ins or `nucleated`'s
tokens, or write the nucleus's `AGENTS.md`, `CLAUDE.md`, `.mcp.json`,
`.claude/` and `.seeds/`.
And no task runs as root on a path in the agent user's home.

### Settings added

| Setting | Default | What it is |
|---|---|---|
| `github_app_token_permissions` | `contents: write`, `pull_requests: write`, `checks: read`, `metadata: read` | What the GitHub App's tokens may do, as GitHub names the App's repository permissions, each `read` or `write`. GitHub refuses a token that asks for one the App does not have. If your agents use issues, workflow dispatches or the Workflows permission, and the App has them, add `issues: write`, `actions: write` or `workflows: write`: until then their tokens no longer carry them. |

### Settings removed

| Setting | What to do |
|---|---|
| `hcp_mode` | Delete it. The playbook stops, changing nothing, while it is `file` or `vault`; `none` is ignored. |
| `secret_refs.hcp_token`, `secret_refs.vault_read_token` | Delete them. They are no longer read. |

No setting is renamed.

### Settings changed

| Setting | What changed |
|---|---|
| `secret_variables` on an environment or a setup | Taken on the host too, where the playbook refused it, with the same rules for the names and the values in the same place: `environment_secrets.<env>.<NAME>` (or `setup_secrets.<setup>.<NAME>`) in your file of environment secrets. Each new session of the environment gets them. They are kept in `/etc/nucarium/environments/<env>/secret-variables.sh`, which only root and the agent user read and sandboxed commands cannot. Every command of the session has the variables themselves, and they are not kept from the other environments on the host, which run as the same user. A container environment with `github` or `secret_variables` still needs every environment on the box in a container. |

### Roles and tags

| Role | What changed |
|---|---|
| `env_setup` | Writes the secret variables of each environment on the host to `secret-variables.sh` in its folder (root's, group the agent user's, mode 640), and removes the file when the environment lists none or moves into a container. |
| `broker` | Mints `/run/agent-tokens/github` for the box's `repos` and every App-using environment's `repos`, and `/run/agent-tokens/environments/<name>/github` for each such environment's own. Only `github_org`'s repositories are named: one installation's token never reached another owner's. A changed `repos` now needs `--tags broker` before `workspace`. `agent-github-token --show` prints what each token is asked for. No longer fetches a Terraform token, and removes the one a box has: `agent-hcp-token.timer` and `.service`, `/usr/local/sbin/agent-hcp-token`, `/etc/agent-broker/hcp-token` and `vault-read-token`, and every `hcp` file in `/run/agent-tokens`. |
| `toolchain` | No longer installs Terraform, the 1Password CLI or their package sources. |
| `agent_servers` | A container mounts `/run/agent-tokens/environments/<name>` where it mounted all of `/run/agent-tokens`, and the role declares and makes that folder. A running container keeps the old mount until it next starts. |
| `claude` | No longer installs the Terraform credentials helper, and removes the one a box has: `~agent/.terraform.d/plugins/terraform-credentials-agentvault` and its block in `~agent/.terraformrc` (the file too, when nothing else is in it). Each host login's sandbox settings deny reading every login's `.credentials.json` and `~/.config/nucleated`, and deny writing the five files and folders at the nucleus's root. New sessions have them. `nucleated status` and `nucleate whoami` no longer answer from inside a session's command. The session hook adds the secret variables of an environment on the host to each new session, and the sandbox settings deny reading the files that hold them: `/etc/nucarium/environments/*/secret-variables.sh`, and the `session-env` folder of each such environment's login. |
| `workspace` | Makes `AGENTS.md`, `CLAUDE.md` and `.mcp.json` in the host's nucleus when they are missing, empty, so that the sandbox can hold them read-only. |
| `users`, `cloud_parity` | The agent user's `.ssh`, its `authorized_keys`, and the folders sandboxed commands write are made as the agent user, not as root. |
| `env_runtime` | The box's commit-signing key is read as the agent user and written by root to `/etc/nucarium/box`. |
| `day2` | The nightly backup leaves out each login's `session-env` folder, which holds a session's variables while it runs. |

### A box built with an earlier copy of the recipe

Run the whole playbook once: the token folders, the units and the sandbox
settings change together. Before you do, check two things on GitHub, or the
broker mints no token and says why in `journalctl -u agent-github-token`:

- every repository in `repos` that belongs to `github_org` is one the App is
  installed on (one it is not installed on now fails the whole token, where
  before only that clone failed);
- the App has Contents, Pull requests and Checks, as the guide sets it up,
  or `github_app_token_permissions` lists only what it has.

Restart each container environment's agent server at a quiet moment to give
it its own token folder.

If the box had `hcp_mode` `file` or `vault`:

- Delete `hcp_mode`, `secret_refs.hcp_token` and
  `secret_refs.vault_read_token` from `group_vars/all.yml`. The playbook
  stops until `hcp_mode` is gone or `none`.
- The next run removes the token, its timer and the credentials helper from
  the box, as the table above lists. Sessions lose the token at once.
- The `terraform` and `1password-cli` packages and their package sources
  stay installed, and still get security updates. The recipe no longer
  manages them: remove them with `apt` if you do not want them.
- To give an environment the token again, on the host or in a container,
  name the variable Terraform reads in its `secret_variables`:

  ```yaml
  environments:
    - name: main
      secret_variables:
        - TF_TOKEN_app_terraform_io
  ```

  and put the value in your file of environment secrets
  (`-e @environment-secrets.yml`):

  ```yaml
  environment_secrets:
    main:
      TF_TOKEN_app_terraform_io: "..."
  ```

  Run `--tags claude,env_setup` with that file; new sessions have the
  token. On the host, the other environments' sessions can reach it too.

## Session names in Watch

This entry has no version number of its own: the release that carries it is
numbered when it is published.

Watch can show each session by its name, as the agent or the tool that runs it
has it, in place of its short id. A box sends names only when its settings say
so.

### Settings added

| Setting | Default | What it is |
|---|---|---|
| `watch_session_names` | `false` | Whether each session's name is sent to Watch. `true` writes `session_names = true` into `nucleated`'s configuration and into the configuration its hook reads in a container; `false` writes nothing, and no name is read on the box or sent. `true` needs a `nucleated` that knows the setting: an older one refuses its configuration. |

No setting is renamed or removed, and a settings file without it works as it
is.

### Roles and tags

| Role | What changed |
|---|---|
| `day2` | Writes `session_names = true` into both of `nucleated`'s configurations when `watch_session_names` is true. |

### A box built with an earlier copy of the recipe

Nothing to do: the setting is off unless you turn it on. To turn it on, set
`watch_session_names: true` and run `ansible-playbook site.yml --tags day2`.

## A spool per container, and a proxy that never reaches the box

This entry has no version number of its own: the release that carries it is
numbered when it is published.

Two changes to every box with a container environment. Each container
writes a spool folder of its own, so no container can read or write
another's waiting events. And no environment's proxy connects to the box
itself, in any network mode, `full` included: not to an address on the
box's interfaces (its tailnet and LAN addresses), its gateways, loopback,
link-local addresses or Tailscale's resolver, and not to a name that
resolves to one. A box with no container environment is unchanged.

### Settings changed

No key is added, renamed or removed.

| Setting | What changed |
|---|---|
| `nucleate_version` | A container environment needs `nucleate` 0.14.0 or later, the first whose `nucleated` reads each container's own spool folder. The playbook asks the box's `nucleated`, and stops on an older one before it changes any container's unit. |

### Roles and tags

| Role | What changed |
|---|---|
| `agent_servers` | Makes `~/.local/state/nucleated/spools/<name>/` (the agent user's, mode 700) for each container environment and mounts it in its container where the shared spool was. A container keeps the shared one until it next starts, and `nucleated` reads both. Stops first when the box's `nucleated` does not read them. |
| `env_runtime` | Writes the box's addresses, from its network facts read during the run, to `box.json` beside each proxy's rules in `/etc/nucarium/proxy/<name>/`, root's. The proxy reads it again when it changes. It looks a name up once, as it connects, refuses it when any of its addresses is the box's, and otherwise connects to the address it found. It refuses everything while `box.json` cannot be read. The proxy image is built again. A new LAN address takes effect at the next run of the role; it builds no environment image. |

## Logins and setups

This entry has no version number of its own: the release that carries it is
numbered when it is published.

A box with several Claude logins and several kinds of work can list them
apart, as `logins` and `setups`, in place of `environments`. Each login
names the setups it joins, and the playbook makes one environment for each,
named `<setup>-<login>`, with the setup's keys, the login's capacity and
the config folder `/home/agent/.claude-<setup>-<login>`. A box without
`setups` works exactly as before.

### Settings added

| Setting | Default | What it is |
|---|---|---|
| `setups` | none | A list of setups. Each has a `name` (lower-case letters, digits and hyphens) and any of the keys an environment takes except `name`, `config_dir` and `capacity`: `runtime`, `network`, `allowed_hosts`, `variables`, `setup_script`, `repos`, `secret_variables`, `github`, `start_script`. Needs `logins`. |
| `logins` | none | A list of logins. Each has a `name`, an optional `capacity`, and `setups`, the setups it joins (at least one, each once). Needs `setups`. Delete the `environments:` block when you add these: the playbook stops while `environments` is anything other than the shipped `main` entry. |
| `setup_secrets` | none | The values of each setup's `secret_variables`, as `setup_secrets.<setup>.<NAME>`, in your file of environment secrets (`-e @environment-secrets.yml`), or as `secrets.setups.<setup>.<NAME>` in a whole `secrets` given with `-e`; `setup_secrets` wins where both name one. Every environment of the setup gets them. With setups, `environment_secrets` and `secrets.environments` are not read, and the playbook stops while they hold values. |

Each pair is a whole environment: its own agent server, container, nucleus,
Watch environment and sign-in. The pairs of a setup with `github` share one
commit-signing key, the setup's, made once on the box in
`/etc/nucarium/setups/<setup>/` (root's, and out of reach of sandboxed
commands on the host) and copied into each pair's folder on every run. The
playbook copies its public half to `out/<box>-<setup>-signing.pub`, and the
closing message asks for it to be registered once. A setup whose pairs no
longer have `github` loses its key.

### Settings changed

| Setting | What changed |
|---|---|
| `environments` | An environment's `name` may be at most 48 characters: its proxy's host name, `nucarium-proxy-<name>`, must fit in one 63-character DNS label. The playbook stops on a longer one. |

### Roles and tags

| Role | What changed |
|---|---|
| `env_runtime` | Makes each setup's signing key, copies it into its pairs' folders, fetches its public half once, and removes the keys of setups that no longer have `github`. |
| `claude` | Sandboxed commands on the host may not read `/etc/nucarium/setups`. |

The playbook makes the environments of logins and setups before anything
else, on every run, `--tags` runs included.

### A box built with an earlier copy of the recipe

Nothing to do. To move a box to logins and setups, replace its
`environments:` block with `setups:` and `logins:` and run the whole
playbook. The environments that leave the list are removed as they always
are, when their servers are idle; each new pair needs one sign-in by hand,
listed in the closing message.

## Watch's actions on leftover session folders

This entry has no version number of its own: the release that carries it is
numbered when it is published.

Watch lists the session folders a box keeps, with **Push** and **Clean up**
on each. A box runs them only when its settings say so.

### Settings added

| Setting | Default | What it is |
|---|---|---|
| `watch_worktree_actions` | `false` | Whether the box does what Watch asks with a leftover session folder: Push, and Clean up. `true` writes `worktree_actions = true` into `nucleated`'s configuration; `false` writes nothing, and the box refuses every such action. `true` needs a `nucleated` that knows the setting: an older one refuses its configuration. |

No setting is renamed or removed, and a settings file without it works as it
is.

### Roles and tags

| Role | What changed |
|---|---|
| `day2` | Writes `worktree_actions = true` into `nucleated`'s configuration when `watch_worktree_actions` is true. |

### A box built with an earlier copy of the recipe

Nothing to do: the setting is off unless you turn it on. To turn it on, set
`watch_worktree_actions: true` and run `ansible-playbook site.yml --tags day2`.

## Environments in their own container

This entry has no version number of its own: the release that carries it is
numbered when it is published.

`runtime: container` now does what it says: the environment's agent server
and every session it starts run in a rootless Podman container of the
environment's own, as root on Ubuntu 24.04 with what a Claude Code cloud
session has. Its setup script is built into the container's image once, as
a cloud environment's is, and its network goes through its own proxy. It
works in a nucleus of its own, `~agent/workspace-<name>`, with its own
clones of the repositories, so nothing its sessions write reaches the
sessions of another environment or what the host's agent servers read. An
environment on the host runs exactly as before.

### Settings changed

No key is added, renamed or removed.

| Setting | What changed |
|---|---|
| `runtime` | `container` runs the environment in its container (it used to build the base image only). It needs a `config_dir` of the environment's own, directly in the agent user's home and named `.claude-<something>`, shared with no other environment: left out, `~/.claude` or anything else, the playbook stops and says so. A container can write its login's folder (its MCP servers and hooks), so a `config_dir` that has been a container environment's is never used on the host again: the playbook refuses `runtime: host` for it, and an environment moved back needs a new `config_dir` and a new sign-in (the record is in `/etc/nucarium/container-logins/`, root's). It also needs `nucleate_version` at `nucleate_minimum_for_containers` (in `vars/runtime.yml`, 0.7.0 for now) or later, the first release in which `nucleate` and `nucleated` check a repository's git config, and run no hook, before they run git there; the playbook stops on an older one, and writes `vetting = "enforce"` under `[git]` in `nucleated`'s configuration on a box with a container environment. Switching takes effect when the environment's agent server next stops by itself (after about ten minutes with no session) or when you restart it, never mid-session, and the box never runs two servers for one login. |

### Roles and tags

| Role | What changed |
|---|---|
| `env_runtime` | Now runs before `env_setup`. Also installs the image builder for container environments (`~/.local/bin/nucarium-env-build`, with the agent user's units `nucarium-env-build@<name>` and `nucarium-env-check@<name>`), and writes the box's Git identity, commit signing (a copy of the box's signing key) and GitHub credential helper, and the packages token, root's, in `/etc/nucarium/box/`, which every container mounts read-only. |
| `env_setup` | Writes each environment's `runtime` beside its variables, and for a container environment its base image (`image.env`), its proxy's variables (`network.env`), the `nucleate` configuration for its own nucleus (`nucleate.toml`) and the repositories it offers (`repos`), all of which its container reads. `nucarium-env-setup@<name>` runs for every container environment, script or not: it builds `localhost/nucarium-env-<name>:<hash>` from the base image, the script, the variables and the network, in the agent user's own manager, tags it `:current`, and records the build in `<name>.setup.json` as before. A boot with nothing changed builds nothing; a failed build keeps the previous image. |
| `agent_servers` | A quadlet unit per container environment, root's, in `/etc/containers/systemd/users/<uid>/agent-env-<name>.container`, giving `agent-env-<name>.service` in `agents.slice`. `agent-server@.service` conflicts with it, starts only while its environment is on the host, and hands over to it when it stops; the playbook enables the unit of each environment's runtime and disables the other without stopping it. The helpers both run are root's, in `/usr/local/lib/nucarium/`. Each container's server runs in `/etc/nucarium/servers/<name>/`, so the Claude app names it after its environment. A container mounts only its environment's own nucleus, never the shared one, and writes it, but not its `.claude/` (with the worktree hooks), `.mcp.json`, `AGENTS.md`, `CLAUDE.md`, `.seeds/` or any repository's `hooks/`, which are mounted read-only; the container does not start while one of the first five is missing, a link, or not a folder or file as it should be. The bare repositories' `config` stays writable, and the host's `nucleate` and `nucleated` check it before they run git there. A repository added to `repos` later is cloned by the container's agent server, inside the container, at its next start. A container registers nucleate's MCP server for its own login, inside itself, at every start; the playbook never runs `claude` on the host with a container's login. |
| `claude` | The session-environment hook moved from `~/.claude/hooks/session-env.sh`, which the agent user could rewrite, to `/usr/local/lib/nucarium/session-env.sh`, root's, for every environment; the old copy is removed. A container environment's settings turn Claude Code's sandbox off, the container being the boundary, and name `nucleated` by its full path. |
| `day2` | `nucleated`'s configuration names `agent-env-<name>.service` as a container environment's unit. A tokenless copy of the environments for the hook inside containers, `~/.config/nucleated-hook/config.toml`. With a container environment, `[git] vetting = "enforce"`. `agent-gc` also removes the environments' image tags that nothing uses: of the base image and of each container environment's, all but the one `:current` names, and every tag of an environment no longer in a container. |
| `workspace` | Makes each container environment's own nucleus, `~/workspace-<name>`, with `nucleate init` and `nucleate clone` on the host, only while it is new (before any container has run there); after that the host runs no git in it but `nucleated`'s. Gives it its `.claude/`, `.seeds/`, empty `AGENTS.md`, `CLAUDE.md` and `.mcp.json` where there are none, and `AGENTS.md` from `agent-context/`, written in place so a running container's read-only mount stays on it. Registers nucleate's MCP server for the logins on the host only. The shared nucleus is unchanged. |
| `toolchain` | The GitHub credential helper is the one shared with the containers; its value is unchanged. |

### A box built with an earlier copy of the recipe

Nothing to do for an environment on the host. The next run moves the
session hook to `/usr/local/lib/nucarium/` and rewrites each login's
settings to name it.

To move an environment into its container, give it its own `config_dir`
(`/home/agent/.claude-<name>`) if it has none, set `runtime: container` and run `ansible-playbook site.yml
--tags env_runtime,env_setup,claude,workspace,agent_servers,day2`. Then sign
it in by hand, once, as the closing message says:

```bash
systemctl --user start agent-env-<name>.service
podman exec -it agent-env-<name> claude                         # sign in, trust the folder, /mcp, /exit
podman exec -it agent-env-<name> tmux -L agent-<name> attach    # answer y to enable Remote Control
```

The first login (`~/.claude`) stays on the host. To move it too, make a new
`config_dir` for it from a copy of `~/.claude` and `~/.claude.json` first.

## The base image of container environments

This entry has no version number of its own: the release that carries it is
numbered when it is published.

The first step towards running each environment in its own container. An
environment can now say `runtime: container`, and the playbook then builds
the image such environments start from: Ubuntu 24.04 with what a Claude Code
cloud session has, for root. The environment itself still runs on the host
until a later release.

### Settings added

One optional key in each entry of `environments`:

| Setting | Default | What it is |
|---|---|---|
| `runtime` | `host` | Where the environment runs: `host` (on the box as the agent user, as before) or `container`, which is being built and for now only builds the base image. |

No setting is renamed or removed, and a settings file without `runtime`
works as it is. A value other than `host` or `container` stops the
playbook. The image is built from the existing pins: `go_version`,
`node_version`, `playwright_version`, `chrome_for_testing_version` and
`gradle_version`.

### Roles and tags

| Role | What changed |
|---|---|
| `env_runtime` | New, tag `env_runtime`. With at least one environment set to `runtime: container`, builds `localhost/nucarium-base:<hash>` in the agent user's Podman from `roles/env_runtime/files/base/Containerfile` and tags it `:current`; the hash is of the Containerfile, what it copies and the pins, so it is built again only when one of them changes. With none, it does nothing. |
| `cloud_parity` | `pw-install` can run Playwright with another Node's `npx` (`PW_INSTALL_NPX`); on the box it still uses `/opt/node24`. |

### A box built with an earlier copy of the recipe

Nothing to do: with no environment set to `runtime: container`, nothing
changes. To build the base image, set it on an environment and run
`ansible-playbook site.yml --tags env_runtime`. The first build downloads
and installs several gigabytes and takes a while; it touches no agent server
or session.

## Environments set up like a cloud environment

This entry has no version number of its own: the release that carries it is
numbered when it is published.

Each environment can now have what a Claude Code cloud environment has: its
own network access, more hosts, environment variables and a setup script.
They are set on the box, and `nucleated` reports a summary to Nucarium Watch,
which shows it and says when a setup script fails.

### Settings added

Four optional keys in each entry of `environments`:

| Setting | Default | What it is |
|---|---|---|
| `network` | `limited` | What commands in the environment's sessions may reach: `none`, `limited` (the hosts a cloud session reaches by default, plus `sandbox_extra_allowed_domains`) or `full` (any host). |
| `allowed_hosts` | `[]` | More hosts for `limited`, on top of that list. |
| `variables` | `{}` | `NAME: value` lines set in every new session of the environment. Not secret. |
| `setup_script` | none | A bash script run as root in `/root` (the nucleus's path is in `NUCLEUS_ROOT`) before the agent server starts: at every boot, and again whenever it changes. |

No setting is renamed or removed. A settings file from before these existed
works as it is, and each environment keeps the network it had. A key the
recipe does not know in an entry of `environments` now stops the playbook,
where before it was ignored.

Every value in `variables` must be quoted text, and the playbook refuses one
that is not: unquoted, YAML turns `3.10` into `3.1` and `0755` into `493`. A
script or a value with `{{`, `{%` or `{#` in it, such as `${#list[@]}` or
`docker ps --format '{{.Names}}'`, needs `!unsafe` after its key
(`setup_script: !unsafe |`), or Ansible reads it as a template; the playbook
then stops and names the environment and the key.

`network` governs the commands agents run in the sandbox. Claude Code's own
WebFetch tool is not one of them: even with `none`, it can fetch a page once
a permission prompt is approved.

### Roles and tags

| Role | What changed |
|---|---|
| `claude` | Each login's sandbox network follows its environment's `network` and `allowed_hosts`. The session hook also adds the environment's variables. |
| `env_setup` | New, tag `env_setup`. Writes each environment's variables and setup script under `/etc/nucarium/environments/<name>/`, installs `nucarium-env-setup@.service`, which runs the script at boot and when it changes, and writes `/var/lib/nucarium/environments/<name>.json`, the summary `nucleated` reports. |
| `agent_servers` | An agent server waits while its environment's setup script runs, and starts whether it succeeded or not. |

### A box built with an earlier copy of the recipe

Run `ansible-playbook site.yml --tags claude,env_setup,agent_servers`.
Nothing is restarted. New sessions get the new settings, and each agent
server waits for its setup script from its next restart on. Watch shows the
summary once `nucleated` is a release that reports it.

## The UPS state and the box's own notifier

This entry has no version number of its own: the release that carries it is
numbered when it is published.

`nucleated` now reports when the box is running on battery, and can tell you
itself when it cannot reach Nucarium Watch.

### Settings added

| Setting | Default | What it is |
|---|---|---|
| `box_notify_url` | `""` | An address of your own that the box posts to when it cannot reach Watch: once after ten minutes, once for each session that starts waiting for you while that lasts, and once when Watch answers again. `https://`, or `http://` for a service on the box itself, with no username or password. Empty means the box posts nowhere. |
| `secret_refs.box_notify_token` | `""` | A 1Password reference to the token for that address, sent as a bearer token. Empty means none is sent. |

No setting is renamed or removed. A settings file from before these two
existed works as it is: both read as empty.

### Roles and tags

| Role | What changed |
|---|---|
| `day2` | `nucleated`'s configuration gains `[ups]`, with the UPS's name, when `nut_enabled` is true, and `[notify]` when `box_notify_url` is set. The notifier's token is stored in `~agent/.config/nucleated/notify-token`, readable only by the agent user, left out of the nightly backup, and removed when the address or its reference is emptied. |

### A box built with an earlier copy of the recipe

Run `ansible-playbook site.yml --tags day2`. Nothing is restarted:
`nucleated` reads its changed configuration by itself. Both sections need a
release of `nucleated` that knows them; an earlier one ignores them, so
upgrade it first (`--tags workspace`).

## 0.1.0

The recipe is rebuilt around the two binaries that now do the work on the box:
`nucleate`, the workspace CLI, and `nucleated`, the box daemon. Reporting goes
to Nucarium Watch or nowhere.

### Settings added

| Setting | Default | What it is |
|---|---|---|
| `environments` | one entry, `name: main`, `capacity: 12` | A list with one entry per Claude login. Each entry has a `name`, an optional `config_dir` (a full path; left out, it is `~/.claude` in the agent user's home) and an optional `capacity` (left out, 12). |
| `watch_target` | `hosted` | Where the box reports: `hosted` is Nucarium Watch, `none` is nowhere. There is no address setting, because Watch is hosted only. |
| `nucleate_version` | `"0.1.0"` | The release of `nucleate` and `nucleated` to install. |
| `nucleate_sha256` | the published checksum of 0.1.0 | The SHA-256 of that release's x86_64 Linux archive. The download is refused unless it matches. A value of all zeros stops the playbook, unless `nucleate_local_archive` is set. |
| `nucleate_local_archive` | `""` | A `.tar.gz` on your workstation to install instead of the release, for testing. |
| `secret_refs.watch_machine_token` | `""` | A 1Password reference to a Nucarium Watch machine token. Empty means you run `nucleate login` on the box. |

### Settings renamed or moved

| Before | Now | Note |
|---|---|---|
| `agents_capacity` | `environments[].capacity` | Capacity is set per environment. |
| inventory group `[nucs]` | `[boxes]` | In `inventory.ini`. Both playbooks use `hosts: boxes`. |
| `secret_refs.github_app_pem: op://Infra/nuc-agent-app/private-key.pem` | `op://Infra/agentbox/github-app-private-key.pem` | Only the example value changed, so that every example reference sits under the box's own item. |

A value in `repos` may now be written `owner/name` for a repository outside
`github_org`. A bare name still means a repository in `github_org`.

### Settings removed

| Setting | Why |
|---|---|
| `company` | It only titled the push notifications, which are gone. Watch groups boxes by account. |
| `push_url`, `secret_refs.push_token` | The notify hook is replaced by `nucleated hook`, and alerts come from Watch. |
| `heartbeat_url`, `secret_refs.heartbeat_token` | The heartbeat script and timer are replaced by `nucleated`, which reports to Watch. |

### Settings unchanged

`operator_user`, `agent_user`, `timezone`, `lan_ssh_cidr`, `tailscale_tag`,
`git_user_name`, `git_user_email`, `github_org`, `repos`,
`github_app_client_id`, `github_app_installation_id`, `agents_memory_high`,
`agents_memory_max`, `nut_enabled`, `ups_name`, `ups_description`,
`ups_charge_low`, `ups_runtime_low`, `ups_offdelay`, `ups_ondelay`,
`go_version`, `node_version`, `hcp_mode`, and in `secret_refs`:
`become_password`, `luks_passphrase`, `grub_password`, `tailscale_auth_key`,
`ubuntu_pro_token`, `npm_token`, `hcp_token`, `vault_read_token`,
`restic_repository`, `restic_password`, `restic_access_key_id`,
`restic_secret_access_key`.

### Roles and tags

The roles and their tags keep their names.

| Role | What changed |
|---|---|
| `workspace` | It installs the pinned release of `nucleate` and `nucleated` for the agent user, with the checksum verified, in place of the Python script. It creates the nucleus with `nucleate init` and adds each repository with `nucleate clone`. |
| `agent_servers` | It installs one `agent-server@<name>.service` per entry in `environments`, under a shared memory cap (`agents.slice`), in place of the single `nucleated.service` supervisor. Each server still runs inside tmux, now in a tmux server of its own. |
| `claude` | It writes one `settings.json` per login, with `nucleated hook` registered in place of `notify.sh`. |
| `day2` | It installs `nucleated`, its configuration and its unit, and signs the box in to Watch. It keeps the weekly disk cleanup of container images, the pnpm store and the journal, and the nightly backup. The refresh, snapshot and heartbeat timers are gone. |

### On the box

| Before | Now |
|---|---|
| `~/.local/bin/nucleate`, a Python script, with its MCP server in a virtual environment | `~/.local/bin/nucleate`, the Rust binary. Sessions see each repository under its GitHub name (`your-org/web`), not `workspace/web`. |
| `nucleated.service`, a tmux supervisor for the Remote Control server, started by `~/bin/start-agents` | `agent-server@main.service`, one per environment, running `~/.local/bin/agent-server`. Look at a server with `tmux -L agent-main attach`. |
| `heartbeat.timer` and `~/.local/bin/heartbeat` | `nucleated.service`, the daemon. |
| `nucleate-refresh.timer` | `nucleated`'s `refresh` job. |
| `wip-snapshot.timer` and `~/.local/bin/wip-snapshot` | `nucleated`'s `snapshot` job. |
| The worktree half of `agent-gc` | `nucleated`'s `cleanup` job. |
| `~/.claude/hooks/notify.sh` and `push-token` | `nucleated hook`, registered in each login's `settings.json`. |

### A box built with an earlier copy of the recipe

Run `ansible-playbook site.yml` once, at a quiet moment. The playbook stops
and removes the timers, scripts and tokens in the left-hand column above, and
replaces the old `nucleated.service`. Replacing it stops the tmux session
that unit supervised, which ends the sessions running in it. Then start each
agent server under its new unit:

```bash
systemctl --user start agent-server@main.service
```

The work in those sessions is not lost: session folders stay in the nucleus
until everything in them is pushed.
