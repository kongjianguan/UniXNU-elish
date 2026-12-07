# UniXNU Elish (Mac Workspace)

Standalone Mac-side workspace repository for Xiaomi Pad 5 Pro (`elish`) native iPadOS 17.7.11 (`21H461`) UniXNU porting documentation, specifications, preflight skills, and sprint patch/report records.

## Structure

- `AGENTS.md`: Hard safety, storage, preflight, and hardware constraints.
- `.agents/skills/elish-release-preflight/`: Three-stage release preflight skill.
- `.agents/notes/`: Architecture decision notes.
- `docs/`: Simplified Chinese architecture, cookbook, subsystem, and postmortem documentation.
- `notes/`: Research notes (`elish_unixnu_research.md`).
- `specs/`: Well-defined root-cause and engineering specifications.
- `sprints/20261130/`: Pure-text patches, design reports, ABI reports, and Stage 2 verdicts from the 2026-11-30 sprint.
- `archive/stage_a2/`: Early Stage A2 bring-up probe scripts.
- `.local/` (gitignored): Large binary artifacts, donor caches (`dsc-21H461`), and raw HIL logs migrated from `agentspace/.scratch/`.
