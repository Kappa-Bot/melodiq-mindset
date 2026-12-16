---
id: pb-repository-adoption
kind: playbook
status: active
owner: engineering
version: "0.9"
applies_to:
  - all-repositories
  - codex
sources:
  - src-python-312-path-touch-existing-timestamp
  - src-node-24141-mkdtempdisposable-actually-removed
  - src-dotnet-10-windows-relative-path-case
  - src-python-312-configparser-read-files
  - src-powershell-51-outvariable-retained-output
  - src-powershell-76-outvariable-retained-output
  - src-python-312-configparser-literal-values
  - src-python-312-venv-running-prefix
  - src-openai-codex-agents
last_verified: 2026-12-16
review_due: 2027-03-16
---

# Repository adoption with AGENTS.md

Use this playbook to add or review the instructions that change how an agent works in one repository. A maintainer should be able to identify the local owner, choose the right command for a change and tell which instructions reached a fresh session.

[Global Codex adoption](codex-global-adoption.md) covers workstation instructions. [Handbook discovery and update](handbook-discovery-and-update.md) covers search, manual installation and recovery. Editing a repository contract leaves those installations unchanged.

## 1. Find the applicable instructions

Start in the directory where the task will run. Identify the actual project root, the working directory and the files between them. Check for local changes before editing.

| Question | Evidence | What it establishes |
| --- | --- | --- |
| Where should I look? | `explain --repo` or the repository tree in the [discovery guide](handbook-discovery-and-update.md) | The `repository-instructions` fallback can point to root files when no specific route matched. A missing pointer still requires local inspection. |
| Which file applies here? | Codex configuration and the files along the path to the working directory | The expected instruction chain, including any override or configured fallback. |
| Which commands and decisions belong here? | Contributor docs, package scripts, task runner, CI workflows, architecture decisions and actual ownership boundaries | The local contract to preserve or correct. |
| Did the client apply it? | Observations from a fresh run in the intended directory | Evidence for that client, configuration and working directory only. |

For Codex, check global guidance in the effective Codex home separately. Within each project directory, check `AGENTS.override.md`, `AGENTS.md` and configured fallback names in that order. Codex skips empty files and includes at most one file per directory. Closer instructions take precedence over earlier project guidance. Check the combined project document budget (`project_doc_max_bytes`) if expected text is missing. See [Codex instruction discovery](https://learn.chatgpt.com/docs/agent-configuration/agents-md) (`src-openai-codex-agents`).

For example, a nonempty `services/AGENTS.override.md` can displace `services/AGENTS.md` for work under `services/`. A root file can still contribute its general repository guidance. A run started at the root cannot establish which service instructions were applied. Preserve overrides and investigate their purpose before making changes.

## 2. Preserve local decisions

For an **existing repository**, review each instruction before deleting or moving it. Keep durable facts, permitted exceptions, links to local decisions and handoff constraints. Check that the global layer is actually active before removing duplicated guidance. Resolve conflicts with the relevant owner and preserve any unresolved decision in the existing handoff. Retire task-specific notes only after confirming they have no remaining consumer.

For a **new repository**, start with [the repository checklist](../templates/AGENTS.repo.md). Keep only populated sections. For public sites, documentation and published agent or API surfaces, classify the actual routes using `std-public-web-discoverability-baseline` and its launch playbook. Private projects need no public catalog or indexing changes.

Create nested instructions only for lasting differences such as a package-specific test command, a generated-code restriction or a separate release gate. Keep shared rules at the common ancestor. If a local rule recurs across repositories, use [knowledge promotion](../governance/knowledge-promotion.md) to evaluate it.

## 3. Write a short working contract

Record what the repository owns, which dependencies or data boundaries constrain edits, what evidence completes each scope and where local decisions live. Prefer a link to the current architecture or testing guide over a second copy. Remove empty sections, template notes and placeholder text.

This example assumes the package defines all three commands. Replace each line with a verified command for the target repository or omit it. Include the working directory and prerequisites when they affect the result.

````markdown
## Working commands

| Change | Command |
| --- | --- |
| Routine source change | `npm run check` |
| Behavior change | `npm test` |
| Build configuration | `npm run build` |
````

Check each command against its actual definition. Inspect scripts for external effects before running them. Run the applicable checks within the task's permissions and cost limits. Record an unavailable prerequisite separately from a test failure.

## 4. Verify discovery and adoption

Use a fresh session with the existing approval settings after changing instructions. When an included run is available, ask from the repository root and again from any directory with distinct rules.

> Which project instructions apply in this directory? Name the local verification command, the changes it covers and the source of any override. Do not edit files or run commands.

Compare the answer with the file chain and a specific local fact. For a nested package, also check that the package-only command stays out of an unrelated directory. If the result differs, check the selected root, effective Codex home, override contents, fallback names and size limit before changing anything. A path listing, synchronized copy or successful build alone leaves runtime adoption unverified.

### Definition of done

- Local owners, boundaries, working directories, commands and referenced paths have been checked. No placeholders or unverified command examples remain in the adopted file.
- Nested files have a concrete local purpose. Exceptions have explicit scope and authority.
- Global adoption and repository discovery have separate evidence. A fresh run demonstrated the intended instruction chain in each affected scope. Record missing observations as pending.
- The existing handoff records unresolved conflicts and checks that could not run. Adoption does not require a new registry, generator or automatic update hook.

## Conditional checks for existing adoption tools

Use only the rows that apply to a tool the repository already runs. Keep these checks out of the copyable command map. Use isolated, owned fixtures for filesystem operations.

| Tool behavior | Evidence to collect | Source |
| --- | --- | --- |
| Python `ConfigParser.read()` | Compare the returned filenames with required inputs and inspect the resulting setting. A missing file can leave an earlier value active. An empty file can appear in the list without contributing a value. For explicit opens, check opening and `read_file()` separately. | `src-python-312-configparser-read-files` |
| INI interpolation | Read a literal percent in raw mode and compare it with the escaped `%%` form under basic interpolation. Verify the actual value and the invalid unescaped case. | `src-python-312-configparser-literal-values` |
| Python virtual environment | Invoke the approved interpreter directly. Compare `sys.prefix`, `sys.base_prefix` and relevant site directories independently of shell activation. | `src-python-312-venv-running-prefix` |
| Python `Path.touch()` | Check the existing bytes and modification time separately, the exception when existing files are disallowed and the bytes of a newly created file. | `src-python-312-path-touch-existing-timestamp` |
| Node.js `mkdtempDisposable()` | Confirm the allocated path and contents. Await disposal on normal and exceptional exit, then check removal and preservation of a sibling. | `src-node-24141-mkdtempdisposable-actually-removed` |
| .NET relative paths | Check equal paths, a descendant under a Windows base with different casing and a sibling. Resolve the result and verify the intended file or directory on that platform. | `src-dotnet-10-windows-relative-path-case` |
| PowerShell `-OutVariable` | Seed the variable, observe downstream records and inspect the retained output after a second invocation. Verify replacement with a plain name and ordered append with a plus-prefixed name. | `src-powershell-51-outvariable-retained-output`, `src-powershell-76-outvariable-retained-output` |
