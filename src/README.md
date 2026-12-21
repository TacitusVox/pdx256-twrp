# Source map

These are the text sources from the public R5.35 archive for convenient review. For the runnable kit, test fixtures, checked manifest and NDK notices, use the [release ZIP](../pdx256-r535.zip) in the repository root.

| Component | Files |
| --- | --- |
| Standalone CPU and DRM/KMS source generation | export_kms535.py, kms528.py, kms526.py, native/graphics.cpp |
| Application and dependency checks | full533.py, reference534.py, abi528.py |
| Recovery assembly and exFAT profile | kit535.py, sd535.py, policy/ |
| In-memory installer exercise | zip535/ |
| Prior-result checks, confirmation and return workflow | local535.py, native535.py, session535.py |
| Incremental PC launcher | `__main__.py`, operator535.py, launch535.py |

The operator modules depend on the original project's private return kit. The public test, ZIP format inspection and renderer export work without it. See the [main guide](../README.md) for commands and scope.
