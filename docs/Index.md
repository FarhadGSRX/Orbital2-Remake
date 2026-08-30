# Orbital2-Remake — docs

Written for someone who just cloned this and wants to understand it before changing it.

| I want to… | → |
|---|---|
| understand the system | `Architecture.md` (structure) · `How-It-Works.md` (runtime) |
| know where things live | `File-System.md` |
| know **why** it's built this way | `Decisions.md` |
| know what's planned | `Roadmap.md` |
| install / run / tune it | `../README.md` · `../Guide.md` |
| know what the device sends on the wire | `../_refs/protocol.md` |

`_refs/` holds material about things *outside* this codebase — chiefly `protocol.md`, the
reverse-engineered Orbital2 wire protocol. It documents the device, not our code, and would stay
true if this project were deleted. `docs/` is the opposite: everything here is about *this* code
and changes with it.

**Start with `../_refs/protocol.md` if you are here for the hardware**, and with `Architecture.md`
if you are here for the program.
