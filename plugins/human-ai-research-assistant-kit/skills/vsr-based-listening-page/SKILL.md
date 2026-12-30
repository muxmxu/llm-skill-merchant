---
name: vsr-based-listening-page
description: "suit-for-ai-research-assistant: Turn experiment audio into a listening comparison that opens in VSR and hand the human one link. Use whenever the human wants to hear or compare results by ear (A/B listening, replaying a pack, 试听, 试听对比, 试听页, 听一下合成结果), even if VSR is not named or the audio is on another machine. Not for scored tests (MOS), metrics alone, editing one recording or changing VSR code."
---

# VSR listening page

VSR (Visualized Speech Research) is the audio workbench whose listening mode plays the comparison. The human says which experiments they want to hear. You return a page that plays: already open in front of them, or one link when they are elsewhere. They should not have to sort WAV files, write a page or pick a port.

## Read two documents first

Each owns one kind of rule, so do not restate either of them in the pack or in the other.

- **How to compare and deliver.** Read `<listening-contract>` (`LISTENING.md`) completely. Resolve it as the research-assistant skill resolves a user-level contract: an explicit pointer in `RESEARCH-CONTEXT.md`, the workspace contract directory, the workspace root, then the user-level contract directory. It says what every condition must state, where packs live, which address each node uses and what to check before delivery.
- **How the tool works.** Take `<vsr-root>` from the contract and read `<vsr-root>/skills/vsr-listening/SKILL.md`. It holds the commands, the pack format and the page controls that match the installed version.

Without a contract, find the VSR checkout on this machine, follow its tool guide alone, keep the comparison local, and tell the human which project rules you could not find. If VSR is missing where the audio is, say so. A hand-written page is not a substitute, because the human would lose synchronized switching and the spectra.

## Carry out the request

1. **Fix the question.** State what the listener should notice and which conditions show it. Take this from the request and the project's records. Ask only when the named experiments cannot be identified, or when two readings would lead to different comparisons.
2. **Reuse before building.** If an existing pack already answers the question, open it unchanged. Otherwise collect the audio and its facts. Read models, data, losses and rendering from configs, logs and manifests rather than from memory. Write "unknown" with the reason where a source is missing. If audio still has to be rendered, follow the project's rules for running computation.
3. **Build the pack where the audio is.** Use a new directory and leave the source files alone. Match scenes, excerpts and timing across conditions, since switching sources is only fair when they line up. Record trimming and level changes, because they decide what the listener may conclude.
4. **Open it.** When the human sits at the machine that holds the audio, open the page for them with the local listening command, which also lets them move a sample into the editor. When they do not, or when you cannot tell, start the read-only shared service on that machine. The contract gives the address. The sharing command verifies the whole pack before it prints a link, so repair the pack when it refuses. Never expose the full workbench: its token can read and overwrite files.
5. **Listen as the human would.** Open the link yourself and check playback, switching, a looped selection, A/B, the spectrum and the next scene. If you cannot open it from here, say which checks are missing.
6. **Hand it over.** Give the link, or say that the page is open, with one or two sentences on what to listen for and any limit on what the comparison can show. The link carries an access token, so put it in the conversation only and record just the node and pack path in files.

Afterwards keep the human's impression, in their words, apart from measured values. One person's listening shows what is audible in these scenes; it does not prove a cause.
