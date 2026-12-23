# github-janitor contributor guidance

**Never commit code unless explicitly prompted by the user.**

**Always run `mise run check` after making changes.**

Keep tests offline with synthetic credentials, temporary directories and
fake curl. Leave the tracked `github-janitor.yaml` unchanged: its unsupported
settings are a regression case. Never execute its commands.

## Workflow

Run tasks from the repository root. Use `mise install` for Blood 0.0.19,
then run `mise exec -- blood pkg fetch` to download the locked dependencies.
Use `mise exec -- blood` for focused compiler commands. `mise.toml` configures
the Linux amd64 standard library workaround in `.blood/`.

- `mise run build` builds `./github-janitor` in release mode.
- `mise run run -- --help` builds and displays usage.
- `mise run test` uses automatic engine selection for non-replay tests, then
  reruns pure domain, planner and report tests on the VM. Keep CLI tests in the automatic
  run because `cli.Command` reaches host effects. Trace a VM failure with
  `mise run test:replay -- TOKEN`. Retain minimized failures as regressions.
- `mise run test:binary` builds the CLI and the native fake curl in
  `test/driver`, then runs offline replay tests. Keep this separate Blood
  package dependency-free.
- `mise run check` runs `typecheck`, `lint`, `test` and `test:binary`.
  Disable verdict caching for binary tests because
  they read files outside the compiler’s dependency graph.
- `mise run verify` runs `test`, `test:seeds`, `test:fuzz`, `test:dev`,
  `test:release` and `test:guard` serially.
  If blocked, run remaining supported tasks separately. Report failures,
  unsupported targets and skipped checks explicitly.

## Blood conventions

- Keep changes focused. Prefer `std` and existing dependencies. Review
  `package.blood` and `package.lock` together when dependencies change.
- Use `priv` for helpers and `pub` for module interfaces. Use `PascalCase`
  for types and `snake_case` for functions and fields. Follow nearby formatting.
- Borrow by default. Use `mut` for exclusive updates and `move` for ownership
  transfer. Treat YAML null as omitted for optional scalars only.
  Use `Option<T>` to distinguish omission from `false` and `""`.
  Prefer `get_view` or `get_cloned` for uncertain indices.
- Declare services in `needs` and typed failures in `fails`. Propagate with
  `?` and handle errors where they can be explained. Keep failures nonrecursive:
  wrap each `RequestError` once as `Failure.Request(operation, error)`.
- Keep the domain and pure planner together in `janitor.domain`, free of I/O.
  Use `SecurityGoal.from_options` to require alerts when enabling updates.
  Only the writer borrows desired fields for PATCH. Never clone them into
  a separate `Patch`.
- Use Blood’s `cli.Command` for parsing and help in `src/cli.blood` (`janitor.args`).
  Keep YAML validation in `config`, API encoding
  in `github`, HTTPS transport in `curl` and user-facing text in `report`.
  Validate before authentication. Send credentials to curl only via stdin.
  Never print credentials, raw configuration or transport dumps.

## Regression tests

Place `*_tests.blood` alongside the implementation. Assert ordered requests,
changes, stdout, stderr and exit status exactly. Tag binary replay tests
`@tag("replay")` and VM-only tape or fiber tests `@tag("vm")`. Use `verify`
for generated cases and models. Distinguish sampling from proof.

Preserve flag precedence, read-only previews, ordered writes, partial success
and continued processing after repository failures. Completed batches exit 0
even with repository errors. CLI usage errors exit 2. Command execution,
configuration and authentication failures exit 1. Update the README when behavior changes.
