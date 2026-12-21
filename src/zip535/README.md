# R5.35 signed in-memory installer test

The recovery fixture contains one standard API 3 package, `pdx535.zip`, with a static ARM64 update-binary. Its test certificate is in `otacerts.zip`. A separate temporary signing key was generated on private tmpfs for this fixture and discarded. No private key is shipped.

Use TeamWin's ZIP signature verification for this test. The package contains a marker, the updater and a comment-only script. The updater opens its input ZIP read-only, checks the marker in memory and writes only to the installer status pipe. Success prints `PDX535 PASS`. This message establishes that the API 3 updater ran and read its marker. The signature result and the installer's final result are separate checks. The recovery itself can write logs and other state.

## Optional host checks

Run these commands from the extracted kit directory as an ordinary user. No phone connection is needed. The Android NDK argument is the root of r27c. The verification script needs Linux, g++, ASan, UBSan, zlib headers and OpenSSL 3 with development headers. The optional path to TeamWin must match the supplied source pins.

```bash
python3 -IB zip535/build535.py /path/to/android-ndk-r27c
python3 -IB zip535/verify535.py "$HOME/xperia-265/twrp-14.1/bootable/recovery/twrpinstall"
python3 -IB -m unittest discover -s tests -p 'test_zip535.py'
```

The first command compares the rebuilt ARM64 binary byte for byte. The second verifies the detached CMS signature, checks TeamWin's signature parser and certificate loader with host file adapters, then exercises the same updater source compiled for the host. Omit the TeamWin source argument to skip the upstream check. No ARM64 code runs during these checks.

A separate fixture can be generated in a new directory by adding `--new-fixtures /path/to/new-directory` to the first command. The disposable identity changes, so the newly signed fixture cannot replace this release's pinned inputs.
