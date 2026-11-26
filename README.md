# Custom Titan Forms

Source code for the **Custom Titan Forms** preview for Attack on Titan 2: Final Battle. The mod targets the Windows Steam build of `AOT2_EU.exe` version 2.0.5.0. In offline solo missions it lets the custom character Titan shift with a Battle Alert Signal and provides a duration multiplier. The movement speed option is experimental.

The installer applies the patch to the player's own game files and keeps backups for its Remove option. The [Nexus Mods page](https://www.nexusmods.com/attackontitan2/mods/39?tab=files) hosts the release listing.

## Reproduce the compiled patch

On an x86-64 Linux system with GNU Binutils, run these commands in the repository directory. The build was verified with GNU Binutils 2.44 and uses only the assembly source and linker script from this repository.

```bash
as --64 -o titan_hooks.o titan_hooks.S
ld -T titan_hooks.ld -o titan_hooks.elf titan_hooks.o
objcopy --only-section=.text -O binary titan_hooks.elf titan_hooks.bin
sha256sum titan_hooks.bin
```

The result is a 956-byte `titan_hooks.bin`. Its SHA-256 matches the patch in `AoT2_Custom_Titan_Preview.zip`.

```text
1bb6bed504fcebea43825f8647022f1ed6bf076cf63196e31353236a05063748  titan_hooks.bin
```

## Source files

| File | Purpose |
| --- | --- |
| `aot2_custom_titan.py` | Python installer and rollback |
| `Install-or-Remove.cmd` | Windows launcher for the Python installer |
| `titan_hooks.S` | Assembly source for the compiled gameplay patch |
| `titan_hooks.ld` | Linker script used by the build above |

Generative AI produced the installer and patch code. Gameplay testing was done in-game.
