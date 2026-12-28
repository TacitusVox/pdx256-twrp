# The display files

TeamWin's own drawing code gets no picture onto the display of the Xperia 1 VII. These scripts make four changed source files for
`bootable/recovery/minuitwrp`. TWRP and OrangeFox for this phone are both built with them.

```bash
git clone https://github.com/TeamWin/android_bootable_recovery teamwin-recovery
git -C teamwin-recovery checkout 426b747737e7ce9e9e17da5b4d2ba883f296aec7
python3 -I src/export_kms535.py teamwin-recovery display
```

Run it from the root of this repository, with Python 3.11 or later. It only reads TeamWin's files, compares each with the sum it
expects, and writes the result to a new folder. It stops if the sources are another version. This is what it prints:

```
6845b1df3e96b6e385e7016e504d56f7dbac6c97b5c3b9c6c46de66cdcf421a0 minuitwrp/graphics.cpp
7471d044c62b21cecd541ed22108dca3e44a9042a1b95606b1b7ae7e7db1f00f minuitwrp/graphics_drm.cpp
2f9476ef3b0295a5d95bce915d245e76741dfdf5adba2cc920eb3961f8dd8919 minuitwrp/resources.cpp
7f924df9483c7dcc3fb53de7ba52320db251fda0633606300369bf770254d3d5 minuitwrp/truetype.cpp
Wrote 4 files. The TeamWin sources were not changed.
```

[recovery_stage1.py](../bringup/stage1/recovery_stage1.py) takes the folder with `--display display/minuitwrp`. It adds
"screen off" to `graphics_drm.cpp` when it copies the file into the tree. All steps are in
[bringup/stage1](../bringup/stage1/).

| File | What it does |
| --- | --- |
| [export_kms535.py](export_kms535.py) | The command: reads, checks and writes |
| [kms528.py](kms528.py) | Drawing by the processor alone, in `graphics.cpp`, `resources.cpp` and `truetype.cpp` |
| [kms526.py](kms526.py) | The way to the display: one surface in memory, shown through DRM/KMS |
| [native/graphics.cpp](native/graphics.cpp) | The KMS code of an earlier test program. `kms526.py` makes `graphics_drm.cpp` from it. It is not compiled itself. |

The numbers in the names are those of the test builds they come from. Those builds are no longer here. The history has them,
for example [the folder as it was at the
release](https://github.com/TacitusVox/pdx256-twrp/tree/e8e5bb48b59382a30a50f4cead39db58526b168a/src).
