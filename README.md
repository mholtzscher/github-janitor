# github-janitor

Preview and apply one set of GitHub settings across several repositories.

**The tracked `github-janitor.yaml` fails validation** because it contains
`settings.actions_secrets`. That key and `settings.branch_protection` are
unsupported even when empty or null. Manage these features separately.
The CLI never runs commands from YAML or resolves secret references.

## Build from source

Use mise, Blood 0.0.19, Clang 16+ and Bash.
Install HTTPS-capable curl on `PATH` (for example, `sudo apt install curl
ca-certificates` on Debian/Ubuntu, or use the system curl on macOS).

```sh
mise install
mise exec -- blood pkg fetch
mise run build
./github-janitor --help
```

Blood generates the CLI help. Use `--help` or `-h` for an overview,
`--help-all` for full help, and `apply --help` or `help apply` for a command.
`--version`, `-V` and `-v` print `github-janitor version X` and exit 0.

Linux amd64 requires x86-64-v3. Linux arm64 native builds require a matching
compiler archive and default to Armv8.2-A with dot product. Native macOS builds
require Apple Silicon and macOS 15+. Intel macOS requires cross-compilation
from Apple Silicon and verification on Intel hardware. Check availability
before relying on a prebuilt artifact for any target.

## Start fresh or migrate

```sh
export GITHUB_JANITOR_CONFIG=janitor-local.yaml
./github-janitor init
```

`init` creates the following example locally without credentials or curl.
It refuses to overwrite files. `--config PATH` (`-c`) takes precedence over
`GITHUB_JANITOR_CONFIG`, which defaults to `github-janitor.yaml`.

```yaml
repositories:
  - owner: example
    name: my-repo
settings:
  delete_branch_on_merge: true
  has_wiki: false
```

Replace the example repository. To migrate, copy your repository list and
only the supported settings into the new file. Keep the original for rollback.
Unknown keys, duplicate keys and invalid types fail before authentication.

## Authenticate and preview

Supply a GitHub personal access token via `GITHUB_TOKEN` using a secret
manager or CI secret store. Grant access to the repositories and operations
you need. `--token` (`-t`) overrides the environment and can expose the token
in process arguments. There is no `gh` fallback. For compatibility the login
report labels both sources `--token flag`.

```sh
./github-janitor validate
./github-janitor --no-color plan
```

Both commands contact GitHub. `validate` checks the configuration and calls
`GET /user` to verify identity. It cannot confirm repository write access.
`plan` and `apply --dry-run` read repository state without writing. After
reviewing the preview, run `./github-janitor apply` to read current state
again and make changes.

## Repository concurrency

Pass `--concurrency N` after `plan` or `apply`, including with `--dry-run`:

```sh
./github-janitor plan --concurrency 8
./github-janitor apply --dry-run --concurrency 2
./github-janitor apply --concurrency 1
```

By default, up to 4 repositories run at once. Choose an integer from 1 to 64.
Use 1 to process the entire list sequentially in file order. The limit caps
simultaneous repository work; it does not limit API requests per second.

Repeated entries for the same repository always run one at a time in file
order. The report lists all entries in file order even when different
repositories finish out of order.

## Supported settings

Omit fields to leave them unmanaged. For optional scalars, YAML `null`, `~`
or a blank value also means omitted. Quoted `"null"` is a string. Explicit
`false` and `""` count as values where their types are allowed. When a repository patch is needed, it includes all
configured scalar fields, including those already equal.

| Area | Keys under `settings` |
| --- | --- |
| Merging | `allow_merge_commit`, `allow_squash_merge`, `allow_rebase_merge`, `allow_auto_merge`, `allow_update_branch`, `delete_branch_on_merge` |
| Commit defaults | `merge_commit_title`, `merge_commit_message`, `squash_merge_commit_title`, `squash_merge_commit_message` |
| Features | `has_issues`, `has_projects`, `has_wiki`, `has_discussions`, `allow_forking`, `web_commit_signoff_required` |
| Repository | `visibility` (`public` or `private`), `archived`, `default_branch`, `description`, `homepage`, `topics` |
| Dependabot | `security.dependabot_alerts`, `security.dependabot_security_updates` |
| Pages | `github_pages.enabled` (manual changes only) |

An empty `topics` list does nothing. A nonempty list can appear as a change
on every run. To enable Dependabot security updates, explicitly enable alerts
in the same `security` mapping.

## Reading the report

**Completed batches exit 0 even with repository errors.** Inspect stdout for
skips and failures. A repository lookup returning 404 is skipped. An error
hides that repository's changes in the report. Other repositories continue.
A Pages mismatch replaces any earlier security error with a link to the
repository's Pages settings. Follow the link to make the change manually.

Successful writes persist after later failures. Restoring an earlier binary
and configuration cannot undo them. CLI usage errors exit 2. Command execution,
configuration and authentication failures exit 1. Both write diagnostics to stderr.

## Development checks

`mise run test` uses automatic engine selection for non-replay tests, then
reruns pure domain, planner and report tests on the VM. CLI tests use automatic
engine selection because Blood’s CLI parser needs host effects. `mise run check`
includes these tests, type checking, lint and offline binary tests.
`mise run test:binary` builds the CLI and a native fake curl from
`test/driver`, a dependency-free Blood package. `mise run verify` runs the
extended Blood VM and native tests, including `--guard`. See [AGENTS.md](AGENTS.md) for
individual tasks and replay instructions.
