"""Install or remove Custom Titan Forms and Tuning for Steam AoT2."""

import argparse
import csv
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib


FORMS = {
    "female": (260, 60, 2, 22),
    "attack": (262, 62, 4, 24),
    "armored": (259, 59, 1, 21),
    "colossal": (258, 58, 0, 20),
    "jaw": (263, 63, 5, 25),
    "beast": (261, 61, 3, 23),
}
GAME_HASH = "ae09a34d05555298d12b130cc762f12d20abc5be57697c4ae79e6601a0561bb5"
TABLE_HASH = "e01422068272447f1110faf94b2e2a5cc9941869611a9ab13997ae026c800da1"
MODEL_TABLE_SIZE = 1_740_688
MODEL_PACKED_SIZE = 33_752
MODEL_SLOT = 30
CUSTOM_ROWS = tuple(16 + model * 0x480 for model in (39, 40))
HEADER = struct.Struct("<4I")
WORD = struct.Struct("<I")

SECTION_RVA = 0x24B6000
SECTION_RAW_OFFSET = 0x2028A00
SECTION_HEADER_OFFSET = 0x3D8
BODY_FILE = Path(__file__).with_name("titan_hooks.bin")
DURATION_ENTRY_OFFSET = 0x1BE
SETTINGS_OFFSET = 0x3AC
SIGNAL_SITE = (0x9C7F82, bytes.fromhex("f781a4020000000000040f8626010000"))
DURATION_SITE = (0x993305, bytes.fromhex("f30f114a04488b8650020000"))
SPEED_SITES = (
    (0xA13A88, bytes.fromhex("f30f59b3c0020000"), 0x21C),
    (0xA137E3, bytes.fromhex("488b8238030000"), 0x2A2),
    (0xA13633, bytes.fromhex("488b8138030000"), 0x327),
)
SETTINGS = struct.Struct("<4H2f")
MULTIPLIER = struct.Struct("<f")
BODY_HASH = "1bb6bed504fcebea43825f8647022f1ed6bf076cf63196e31353236a05063748"


def sha256(blob):
    return hashlib.sha256(blob).hexdigest()


def align(size, boundary):
    return (size + boundary - 1) // boundary * boundary


def build_executable(stock, form, duration, speed):
    if sha256(stock) != GAME_HASH:
        raise ValueError("This preview supports only the verified Steam AOT2_EU.exe 2.0.5.0 build.")
    if form is None and duration == speed == 1:
        return stock

    body = bytearray(BODY_FILE.read_bytes())
    if len(body) != SETTINGS_OFFSET + SETTINGS.size or sha256(body) != BODY_HASH:
        raise ValueError("The mod code failed verification. Re-extract the preview ZIP.")
    SETTINGS.pack_into(body, SETTINGS_OFFSET, *FORMS[form or "female"], duration, speed)

    # The game's certificate applies to its original bytes. Leave the signed
    # backup untouched and build an unsigned patched copy.
    patched = bytearray(stock[:SECTION_RAW_OFFSET])
    raw_size = align(len(body), 0x200)
    patched.extend(body.ljust(raw_size, b"\0"))
    struct.pack_into("<H", patched, 0x16E, 10)
    struct.pack_into("<I", patched, 0x184, WORD.unpack_from(stock, 0x184)[0] + raw_size)
    struct.pack_into("<I", patched, 0x1B8, align(SECTION_RVA + len(body), 0x1000))
    struct.pack_into("<I", patched, 0x1C0, 0)
    struct.pack_into("<II", patched, 0x210, 0, 0)
    struct.pack_into(
        "<8s6I2HI", patched, SECTION_HEADER_OFFSET, b".aot2mod", len(body),
        SECTION_RVA, raw_size, SECTION_RAW_OFFSET, 0, 0, 0, 0, 0x60000020,
    )
    for enabled, (site, expected), entry in (
        (form is not None, SIGNAL_SITE, 0),
        (duration != 1, DURATION_SITE, DURATION_ENTRY_OFFSET),
        *((speed != 1, (site, expected), entry) for site, expected, entry in SPEED_SITES),
    ):
        if enabled:
            offset = site - 0xC00
            if stock[offset:offset + len(expected)] != expected:
                raise ValueError("The original game code did not match this preview.")
            displacement = SECTION_RVA + entry - site - 5
            branch = b"\xe9" + struct.pack("<i", displacement)
            patched[offset:offset + len(expected)] = branch.ljust(len(expected), b"\x90")
    return bytes(patched)


def is_our_executable(current, stock):
    if current == stock:
        return True
    try:
        settings = SETTINGS.unpack_from(current, SECTION_RAW_OFFSET + SETTINGS_OFFSET)
    except struct.error:
        return False
    form = next((name for name, fields in FORMS.items() if tuple(settings[:4]) == fields), None)
    duration, speed = settings[4:]
    if form is None or not (0 < duration < float("inf") and 0 < speed < float("inf")):
        return False
    if current[SIGNAL_SITE[0] - 0xC00] != 0xE9:
        form = None
    return current == build_executable(stock, form, duration, speed)


def unpack_chunks(packed):
    if len(packed) != MODEL_PACKED_SIZE or WORD.unpack_from(packed)[0] != MODEL_TABLE_SIZE:
        raise ValueError("Unexpected ModelParam size.")
    cursor = WORD.size
    remaining = MODEL_TABLE_SIZE
    chunks = []
    while remaining:
        size = WORD.unpack_from(packed, cursor)[0]
        cursor += WORD.size
        block = packed[cursor:cursor + size]
        raw = zlib.decompress(block)
        if len(raw) != min(remaining, 32_768):
            raise ValueError("Unexpected ModelParam block size.")
        chunks.append((block, raw))
        cursor += size
        remaining -= len(raw)
    if packed[cursor:] != WORD.pack(0):
        raise ValueError("Unexpected ModelParam terminator.")
    return chunks


def model_bytes(chunks):
    return b"".join(raw for _, raw in chunks)


def assign_form(original, form):
    if form is None:
        return original
    result = bytearray(original)
    for model, row in zip((39, 40), CUSTOM_ROWS):
        if struct.unpack_from("<H", original, row + 0x7C)[0] != model:
            raise ValueError("The custom-character model rows could not be verified.")
        if original[row + 0x60:row + 0x66] != b"\xff" * 6 or original[row + 3] & 0x80:
            raise ValueError("The original model rows already have Titan assignments.")
        result[row + 3] |= 0x80
        struct.pack_into("<3H", result, row + 0x60, *FORMS[form][:3])
    return bytes(result)


def build_model_table(stock, form):
    if sha256(stock) != TABLE_HASH:
        raise ValueError("ModelParam does not match the verified Steam table.")
    if form is None:
        return stock

    chunks = unpack_chunks(stock)
    target = assign_form(model_bytes(chunks), form)
    # Keep the original table-of-contents slot and compressed size.
    choices = {0: ()}
    start = 0
    for index, (original, raw) in enumerate(chunks):
        after = target[start:start + len(raw)]
        start += len(raw)
        variants = {0: original} if raw == after else {}
        for memory in range(4, 10):
            for window in (14, 15):
                encoder = zlib.compressobj(9, wbits=window, memLevel=memory)
                packed = encoder.compress(after) + encoder.flush()
                variants.setdefault(len(packed) - len(original), packed)
        next_choices = {}
        for total, blocks in choices.items():
            for change, block in variants.items():
                next_choices.setdefault(total + change, blocks + (block,))
        choices = next_choices
        if start >= CUSTOM_ROWS[-1] + 0x66 and 0 in choices:
            blocks = choices[0] + tuple(old for old, _ in chunks[index + 1:])
            patched = WORD.pack(len(target))
            patched += b"".join(WORD.pack(len(block)) + block for block in blocks)
            patched += WORD.pack(0)
            if model_bytes(unpack_chunks(patched)) != target:
                raise ValueError("Rebuilt model table failed verification.")
            return patched
    raise ValueError("The configured form could not fit in the original archive slot.")


def model_slot(file):
    magic, count, _, _ = HEADER.unpack(file.read(HEADER.size))
    if magic != 0x00077DF9 or count <= MODEL_SLOT:
        raise ValueError("The LINKDATA archive header did not match.")
    file.seek((MODEL_SLOT + 1) * HEADER.size)
    sector, _, size, _ = HEADER.unpack(file.read(HEADER.size))
    position = sector * 256
    size_on_disk = file.seek(0, os.SEEK_END)
    if size != MODEL_PACKED_SIZE or not (count + 1) * HEADER.size <= position <= size_on_disk - size:
        raise ValueError("The LINKDATA ModelParam slot did not match.")
    file.seek(position)
    return position, file.read(size)


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".", delete=False) as temporary:
        staged = Path(temporary.name)
        try:
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary.close()
            os.replace(staged, path)
        finally:
            temporary.close()
            staged.unlink(missing_ok=True)


def check_closed():
    if os.name == "nt":
        result = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, check=True)
        for row in csv.reader(result.stdout.splitlines()):
            if row and row[0].lower() in ("aot2_eu.exe", "aot2_as.exe", "aot2_jp.exe"):
                raise ValueError("Close Attack on Titan 2 before changing mods.")


def model_versions(current, backup, old_backup, form):
    if backup.exists():
        saved = backup.read_bytes()
        expected_size = 3 * MODEL_PACKED_SIZE
    elif old_backup.exists():
        saved = old_backup.read_bytes()
        expected_size = 2 * MODEL_PACKED_SIZE
    else:
        saved = current
        expected_size = MODEL_PACKED_SIZE
    if len(saved) != expected_size:
        raise ValueError("The ModelParam backup has an unexpected size.")

    versions = tuple(saved[i:i + MODEL_PACKED_SIZE] for i in range(0, len(saved), MODEL_PACKED_SIZE))
    stock = versions[0]
    if sha256(stock) != TABLE_HASH:
        raise ValueError("The original ModelParam was not found. Restore the game's LINKDATA archive.")
    original_raw = model_bytes(unpack_chunks(stock))
    known_raw = tuple(assign_form(original_raw, name) for name in (None, *FORMS))
    for version in versions[1:]:
        if model_bytes(unpack_chunks(version)) not in known_raw:
            raise ValueError("ModelParam backup contains changes from another mod.")

    target = build_model_table(stock, form)
    if current in versions:
        previous = current
    elif expected_size == 3 * MODEL_PACKED_SIZE and all(
        byte in (before, after) for byte, before, after in zip(current, versions[1], versions[2])
    ):
        # A write interrupted after its journal was staged can be retried.
        previous = versions[1]
        if target != versions[2] and form is not None:
            raise ValueError("The previous install was interrupted. Retry those settings or select Remove.")
    else:
        raise ValueError("ModelParam has other changes. Restore the original table before using the preview.")
    return stock, previous, target


def validate_multiplier(value, name):
    try:
        stored_value, = MULTIPLIER.unpack(MULTIPLIER.pack(value))
    except OverflowError:
        stored_value = float("inf")
    if not 0 < stored_value < float("inf"):
        raise ValueError(f"Enter a positive {name} multiplier that fits the game's number format.")
    return stored_value


def configure(folder, mode, form, duration, speed):
    check_closed()
    exe = folder / "AOT2_EU.exe"
    exe_backup = folder / "AOT2_EU.exe.custom-titan-original"
    archive = folder / "LINKDATA" / "PATCH" / "LINKDATA_PATCH_000.BIN"
    model_backup = archive.with_suffix(".custom-titan-backup")
    legacy_backup = archive.with_suffix(".female-titan-backup")

    current_exe = exe.read_bytes()
    if exe_backup.exists():
        stock_exe = exe_backup.read_bytes()
    elif sha256(current_exe) == GAME_HASH:
        stock_exe = current_exe
    elif (folder / "AOT2_EU.exe.female-titan-original").exists():
        raise ValueError("Run remove with the earlier Female Titan installer, then run this preview again.")
    else:
        raise ValueError("The installed executable is a different build or already has another patch.")

    if sha256(stock_exe) != GAME_HASH or not is_our_executable(current_exe, stock_exe):
        raise ValueError("The executable or its backup differs from this preview's validated files.")
    if mode == "remove":
        form, duration, speed = None, 1, 1
    next_exe = build_executable(stock_exe, form, duration, speed)

    if form is not None or model_backup.exists() or legacy_backup.exists():
        with archive.open("r+b") as source:
            position, current = model_slot(source)
            stock, previous, target = model_versions(current, model_backup, legacy_backup, form)
            check_closed()
            if next_exe != stock_exe and not exe_backup.exists():
                atomic_write(exe_backup, stock_exe)
            if current != target:
                atomic_write(model_backup, stock + previous + target)
                source.seek(position)
                if source.read(MODEL_PACKED_SIZE) != current:
                    raise ValueError("ModelParam changed during installation. Close other mod tools and retry.")
                source.seek(position)
                source.write(target)
                source.flush()
                os.fsync(source.fileno())
                source.seek(position)
                if source.read(MODEL_PACKED_SIZE) != target:
                    raise OSError("ModelParam write failed verification. Retry or select Remove.")
    elif next_exe != stock_exe and not exe_backup.exists():
        atomic_write(exe_backup, stock_exe)

    if current_exe != next_exe:
        if exe.read_bytes() != current_exe:
            raise ValueError("The executable changed during installation. Close other mod tools and retry.")
        atomic_write(exe, next_exe)
    if mode == "remove":
        print("Original game files restored.")
    else:
        print(f"Installed. Form {form or 'off'}, duration {duration:.4g}x, movement speed {speed:.4g}x.")
        print("Launch the game normally through Steam and play an offline solo mission.")


def interactive():
    folder = Path(input("Paste the Steam AoT2 game folder path: ").strip().strip('"'))
    action = input("Enter I to install or change settings, or R to remove [I]: ").strip().lower()
    if action == "r":
        configure(folder, "remove", None, 1, 1)
        return
    if action not in ("", "i"):
        raise ValueError("Enter I to install or R to remove.")
    print("Forms: female, attack, armored, colossal, jaw, beast, off")
    form = input("Custom-character Titan form [female]: ").strip().lower() or "female"
    if form not in (*FORMS, "off"):
        raise ValueError("Choose a form from the list.")
    duration = float(input("Titan duration multiplier [1]: ").strip() or "1")
    speed = float(input("Titan movement-speed multiplier [1]: ").strip() or "1")
    configure(
        folder, "install", None if form == "off" else form,
        validate_multiplier(duration, "duration"), validate_multiplier(speed, "movement speed"),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="mode")
    apply = subcommands.add_parser("install", help="Install or reconfigure the preview")
    apply.add_argument("game_folder", type=Path)
    apply.add_argument("--form", choices=(*FORMS, "off"), default="female")
    apply.add_argument("--duration", type=float, default=1, help="Positive duration multiplier (default 1)")
    apply.add_argument("--speed", type=float, default=1, help="Positive movement-speed multiplier (default 1)")
    remove = subcommands.add_parser("remove", help="Restore the original game files")
    remove.add_argument("game_folder", type=Path)
    args = parser.parse_args()
    try:
        if args.mode is None:
            interactive()
        elif args.mode == "install":
            configure(
                args.game_folder, "install", None if args.form == "off" else args.form,
                validate_multiplier(args.duration, "duration"),
                validate_multiplier(args.speed, "movement speed"),
            )
        else:
            configure(args.game_folder, "remove", None, 1, 1)
    except (EOFError, OSError, ValueError, struct.error, zlib.error, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
