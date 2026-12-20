Frontiers-Native

Experimental native Android port of Sonic Frontiers ("01004AD014BF0000"), based on the Android compatibility work and runtime infrastructure of "nx2android" (https://github.com/shirai91/nx2android) and "nxnative" (https://github.com/seedds/nxnative).

This repository contains experimental source code, patches, game profiles, and supporting scripts for bringing Sonic Frontiers to Android devices.

«Bring your own legally dumped copy of Sonic Frontiers and the required system files.
This repository does not distribute copyrighted game assets, game dumps, firmware, encryption keys, or APK files.»

Project Status

Experimental / Work in Progress

The Android port is under development. Compatibility, performance, stability, and supported device configurations may vary.

Not every feature or optimization available in other native Android ports is necessarily implemented in this project.

Target Platform

- Platform: Android
- Architecture: ARM64 ("arm64-v8a")
- GPU API: Vulkan-based rendering infrastructure
- Game: Sonic Frontiers
- Title ID: "01004AD014BF0000"
- Target game version: v0 ("1.00")

Actual device requirements and compatibility limits are still being evaluated.

Repository Contents

- Source Code: Experimental Android port implementation.
- Patches: Modifications and compatibility work for the underlying runtime.
- Game Profiles: Android and game configuration profiles.
- Scripts: Supporting tools and automation scripts for development.

Game Information

Property| Value
Game| Sonic Frontiers
Title ID| "01004AD014BF0000"
Target Version| v0 ("1.00")
Platform| Nintendo Switch
Android Target| ARM64

Building and Installation

This repository is currently focused on the source code and development of the Android port.

A verified, user-ready APK release and a complete installation guide have not yet been documented.

Build instructions will be added once the Android build and packaging process has been verified.

Compatibility

Compatibility depends on several factors, including:

- Android device architecture.
- GPU and Vulkan driver support.
- Available system memory.
- Runtime compatibility.
- Device-specific graphics driver behavior.

Different GPUs may require separate compatibility fixes and optimizations.

Legal Notice

Sonic Frontiers and its original game assets are the property of their respective copyright holders.

This project is an independent, community-driven technical project and is not affiliated with or endorsed by SEGA.

Users are responsible for obtaining and using their own legally acquired game files.

Credits

- "nx2android" (https://github.com/shirai91/nx2android)
- "nxnative" (https://github.com/seedds/nxnative)
- Contributors and developers whose work supports the underlying Android runtime and compatibility infrastructure.
