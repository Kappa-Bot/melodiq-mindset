# <Repository Name> — Repository Instructions

<!-- Use playbooks/repository-adoption.md in the Handbook to verify the effective
     instructions before editing. Remove template notes and unused sections.
     Keep local facts here and package-specific guidance in its own scope. -->

## Repository purpose

<One short paragraph describing what this repository owns, who/what consumes it, and what is explicitly outside its responsibility.>

## Architecture boundaries

Record only boundaries that materially constrain changes.

- <Primary package/service/domain boundary>
- <Allowed or forbidden dependency/coupling>
- <Provider/runtime/data ownership constraint>

Remove this section if the repository has no meaningful local boundary beyond what its code already makes obvious.

## Working commands

<!-- Verify each command against its definition. Specify its working directory,
     prerequisites and applicable scope. Remove every unverified example. -->

```text
bootstrap: <command>
dev:       <command>
check:     <command>
test:      <command>
build:     <command>
```

## Local Definition of Done

Describe only repository-specific gates beyond the universal truthfulness requirement in `pol-verification-definition-of-done`.

- <fast check required for most code changes>
- <scope-dependent test/build/typecheck/lint rule>
- <review or release evidence required for specific areas>

If the repository already has a canonical contributor/testing document, reference it instead of duplicating it.

<!-- For public surfaces, link the actual route/discovery contract and the
     adopted std-public-web-discoverability-baseline §8 verification command.
     Delete this comment for private-only repos; never copy default endpoints. -->

## Local decisions and exceptions

- <Path/link to architecture decisions or other canonical repo-local docs>
- <Any explicitly permitted handbook exception and its exact scope>

Remove this section when there are no material local decisions to surface.

## Handoff notes

Document persistent repository-specific handoff expectations only when they differ from the global operating model.

<Optional local requirement; remove this section if none exists.>
