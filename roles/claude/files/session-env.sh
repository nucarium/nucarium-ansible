#!/usr/bin/env bash
# SessionStart hook:
#
#   session-env.sh <environment> [--sandbox] [--npm-token]
#
# Adds to every new session of the environment the variables a session on
# this box needs, then the environment's own
# (variables in environments, group_vars/all.yml), which the env_setup role
# writes, shell-quoted and root-owned, to
# /etc/nucarium/environments/<name>/variables.sh. The same on the host and in
# a container environment, which has both folders mounted at their own paths
# and HOME=/root.
#
# Last, on the host, the environment's secret variables (secret_variables),
# from secret-variables.sh beside it, which only root and the agent user
# read. Claude Code runs what is in CLAUDE_ENV_FILE ahead of each command,
# having read it itself, so the values are copied into it, and the file is
# then the agent user's alone. Sandboxed commands may read neither file (the
# claude role's denyRead); each has the variables themselves. A container
# environment has no such file: its secret variables are its container's,
# from Podman secrets.
#
# --sandbox (sessions on the host, whose commands run in Claude Code's
# sandbox): the caches and homes of the session's package and build tools
# in folders of their own under ~/.cache/sandbox: npm's cache, Corepack's
# copies of pnpm, Gradle's, Go's, Cargo's and Maven's homes, the caches of
# pip, uv and Poetry, wrangler's logs, and any other tool's that follows
# XDG_CACHE_HOME. The usual ones (~/.npm, ~/.cache/node, ~/.gradle, ~/go,
# ~/.cargo, ~/.m2, ~/.cache/go-build, ~/.cache/pip, ~/.cache/uv,
# ~/.cache/pypoetry, ~/.config/.wrangler) are read-only to sandboxed
# commands (vars/sandbox.yml), since programs outside the sandbox run code
# from them: npx for an MCP server, and pnpm, gradle, cargo, go, mvn, pip or
# poetry run by a person on the box. Cargo still reads ~/.cargo/config.toml,
# which is in a folder above every session's.
#
# --npm-token: the GitHub Packages token in ~/.npmrc as NODE_AUTH_TOKEN too,
# for repositories whose own .npmrc names that variable
# (npm_token_in_sessions). Without it npm and pnpm still read the token from
# ~/.npmrc.
name=${1:-}
sandbox=
npm_token=
[ "$#" -gt 0 ] && shift
for option in "$@"; do
  case "$option" in
    --sandbox) sandbox=1 ;;
    --npm-token) npm_token=1 ;;
  esac
done
if [ -n "$CLAUDE_ENV_FILE" ]; then
  cat >> "$CLAUDE_ENV_FILE" <<'ENVEOF'
# The GitHub App's token when it can be read; else, in a container
# environment, its own GITHUB_TOKEN, a secret variable, as GH_TOKEN too.
if [ -r /run/agent-tokens/github ] || [ -z "${GITHUB_TOKEN:-}" ]; then
  export GH_TOKEN="$(cat /run/agent-tokens/github 2>/dev/null)"
  export GITHUB_TOKEN="$GH_TOKEN"
else
  export GH_TOKEN="$GITHUB_TOKEN"
fi
# As in a Claude Code cloud session (the cloud_parity role installs these).
export PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers
export CHROME_PATH=/usr/bin/google-chrome
export PUPPETEER_EXECUTABLE_PATH=/usr/bin/google-chrome
# Appended, and read-only to sandboxed commands (vars/sandbox.yml).
export PATH="$PATH:$HOME/go/bin:$HOME/.cargo/bin"
ENVEOF
  if [ -n "$sandbox" ]; then
    cat >> "$CLAUDE_ENV_FILE" <<'ENVEOF'
export XDG_CACHE_HOME="$HOME/.cache/sandbox"
export npm_config_cache="$HOME/.cache/sandbox/npm"
export COREPACK_HOME="$HOME/.cache/sandbox/corepack"
export GRADLE_USER_HOME="$HOME/.cache/sandbox/gradle"
export GOPATH="$HOME/.cache/sandbox/go"
export GOCACHE="$HOME/.cache/sandbox/go-build"
export CARGO_HOME="$HOME/.cache/sandbox/cargo"
export MAVEN_OPTS="-Dmaven.repo.local=$HOME/.cache/sandbox/m2/repository${MAVEN_OPTS:+ $MAVEN_OPTS}"
export MAVEN_USER_HOME="$HOME/.cache/sandbox/m2"
export PIP_CACHE_DIR="$HOME/.cache/sandbox/pip"
export UV_CACHE_DIR="$HOME/.cache/sandbox/uv"
export POETRY_CACHE_DIR="$HOME/.cache/sandbox/pypoetry"
export WRANGLER_LOG_PATH="$HOME/.cache/sandbox/wrangler/logs"
ENVEOF
  fi
  # GitHub Packages' token as NODE_AUTH_TOKEN, the name repositories' READMEs
  # give it in their ~/.npmrc line, so that such a line works here too. A
  # container environment has it already (a Podman secret); on the host it
  # is the token in the agent user's ~/.npmrc.
  if [ -n "$npm_token" ]; then
    cat >> "$CLAUDE_ENV_FILE" <<'ENVEOF'
if [ -z "${NODE_AUTH_TOKEN:-}" ]; then
  NODE_AUTH_TOKEN="$(sed -n 's#^//npm\.pkg\.github\.com/:_authToken=\([^$].*\)#\1#p' "$HOME/.npmrc" 2>/dev/null | head -n 1)"
  if [ -n "$NODE_AUTH_TOKEN" ]; then export NODE_AUTH_TOKEN; else unset NODE_AUTH_TOKEN; fi
fi
ENVEOF
  fi
  # An environment's name is lower-case letters, digits and hyphens.
  case "$name" in
    '' | *[!a-z0-9-]*) ;;
    *)
      variables="/etc/nucarium/environments/$name/variables.sh"
      if [ -r "$variables" ]; then
        cat "$variables" >> "$CLAUDE_ENV_FILE"
      fi
      secrets="/etc/nucarium/environments/$name/secret-variables.sh"
      if [ -r "$secrets" ]; then
        chmod 600 "$CLAUDE_ENV_FILE" && cat "$secrets" >> "$CLAUDE_ENV_FILE"
      fi
      ;;
  esac
fi
exit 0
