# ASUS K3502ZA v10 source snapshot

This is the source used for the tested v10 build. Preserve the included LICENSE.
The complete src tree includes the existing machine-specific ASUS changes.
build/deps contains the already available MacKernelSDK and Lilu dependencies, so the build script does not need to download them.

Build on an Intel macOS system with Command Line Tools installed:

```sh
zsh build-nootedgreen.sh
```

The script replaces build/NootedGreen.kext inside this extracted project only. It does not install to EFI.
The archived tested binary has UUID 3784A38D-4E76-360E-AC99-5FDD9D8CA040. Rebuilding may produce a different UUID because debug paths/build environment affect the binary; a new build still requires identity and hardware validation before use.
The required experiment argument is -ngreenasuslinearcursor and the current implementation also requires -ngreenasuscursordiag for the image route.
