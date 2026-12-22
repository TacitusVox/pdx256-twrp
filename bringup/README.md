# Recovery bring-up after R5.35

Engineering source and host tests for the Xperia 1 VII (pdx256), XQ-FS72 on Sony TW 71.1.A.2.265. This directory records the later changes to TeamWin and OrangeFox. The earlier R5.35 test is complete. No general installation release is available here.

## Results on the handset

| Stage | Observed | Remaining limitation |
| --- | --- | --- |
| TeamWin R5.35 | The RAM updater printed `PDX535 PASS` and the GUI reported success. | Storage settings, fstab, `/system_root` and `/data` errors persisted. The narrow test did not establish full mount or decryption support. |
| OrangeFox R5.37–R5.40 | The UI progressed from a nearly blank Files view to a visible confirmation path. The RAM updater reached `PDX540 PASS`. | Battery and card status were incompletely recorded. Treat both as unverified. |
| R5.65–R5.67 | Both recoveries ran the reference check. The paired install and return sequence reported success and the baseline was checked afterwards. | The kernel test used SAME. The kernel staged on disk was replaced before a cold boot. |
| TeamWin R5.70–R5.71 | The original super check stopped at E310, errno 16. With the dedicated installer changes the operator reached ZIP success and slot B was attempted. | Normal Lineage boot looped. A recovery pass cannot establish Android boot or shared data compatibility. |

## Review the changes

- [OrangeFox patch](orangefox-14.1.patch) was generated from four matching upstream source files with [the R5.50b transform](foxfix550.py). Target `bootable/recovery` on fox_14.1 at `1b01fbcbfa26fcc74443cfa78cc7bfd8b8bfdb77`. Three sites wrote the pointer size into the surface header. They now write the structure size, with a compile-time check for this 48-byte ABI. The broad block-unlock routine leaves read-only flags unchanged. This limits features that expect writable partitions.
- [R5.40 navigation](ui540.py) returns to native Files, adds a route to a signed RAM diagnostic, clears the queue before selecting it, and guards the confirmation controls. The older UI modules supply the original XML anchors. The legacy R5.38a full-kit verifier imports its original `zip538` dependency only on demand. Running that historical kit needs its own fixtures.
- [TeamWin super handling](holders571.py) preserves the exact R5.71 transform from `carrier570.py` in isolation. At E310, seven logical A mappings held super. The UI unmap failed. The dedicated variant skipped creation of the mappings before parsing fstab, used a card-only configuration, and omitted two global block-unlock calls. The exclusive-open requirement stayed in place. The transform checks byte ranges and whole-file digests and is specific to one build. For a new source build, implement the same behavior in the dedicated installer path of `Process_Fstab` and its post-flash handling. Keep normal recovery behavior separate.
- [TeamWin lock screen](screen571.py) makes locking visible and disables the blank timer in the dedicated UI. It does not switch off panel power. The original behavior left the last frame visible while input was locked. Persistent recovery requests in the bootloader message and the misleading “No OS installed” warning remain separate integration concerns.

## Host tests

From this directory run `python3 -B -m unittest discover`. The tests use synthetic inputs only. The extracted source functions use local digest and error helpers. Tests cover queue behavior, status labels, navigation, invalid inputs, branch targets and surface header edits. No phone connection, firmware, signing material or binary patch target is required. These checks do not execute a recovery or authorize a flash.
