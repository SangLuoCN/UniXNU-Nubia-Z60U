"""Stage the NX721J arm64e fileset parser on top of an isolated DarwinBoot26 copy."""

import shutil
from pathlib import Path

from firmware26 import require

HERE = Path(__file__).resolve().parent


def replace(text, before, after, expected=1):
    require(
        text.count(before) == expected, "DarwinBoot26 source drift " + repr(before[:40])
    )
    return text.replace(before, after)


def stage(folder):
    original = folder / "DarwinBootImage.h"
    fixup = folder / "DarwinPacFixups.h"
    main = folder / "DarwinBoot.c"
    img = original.read_text()
    dpa = fixup.read_text()
    fw = main.read_text()
    prefix = '#include "NX721JFileset26.h"\n'
    img = replace(
        img, "(U32 (Data + 12) != 2)", "(U32 (Data + 12) != 2 && U32 (Data + 12) != 12)"
    )
    img = replace(
        img,
        "  if (U32 (Data + 20) > Size - 32)",
        """  if (U32 (Data + 12) == 12) {
    NxCollection Fs;
    if (!NxInspect(Data, Size, &Fs)) return EFI_LOAD_ERROR;
  }
  if (U32 (Data + 20) > Size - 32)""",
    )
    fw = replace(
        fw,
        "Request->KernelPath, SIZE_128MB, &Image, &ImageSize);",
        "Request->KernelPath, WINDOW_SIZE - SIZE_2MB, &Image, &ImageSize);",
    )
    fw = replace(
        fw,
        "  Status = ParseKernel (Image, ImageSize, &Kernel);",
        """  if (ImageSize > SIZE_128MB && U32((CONST UINT8 *)Image + 12) != 12) {
    Status = EFI_LOAD_ERROR; goto Fail;
  }
  Status = ParseKernel (Image, ImageSize, &Kernel);""",
    )
    # Collection roots carry the fixup table. Only com.apple.kernel supplies
    # key storage and the policy record. Both parsers use the identical walk.
    dpa = replace(
        dpa,
        "  DpaSegment segments[DPA_MAX_SEGMENTS];",
        "  NxCollection fs = {0};\n  DpaSegment segments[DPA_MAX_SEGMENTS];",
    )
    dpa = replace(
        dpa,
        "DpaRead32(file + 12) != 2 || loadBytes",
        "(DpaRead32(file + 12) != 2 && DpaRead32(file + 12) != 12) || loadBytes",
    )
    dpa = replace(
        dpa,
        "  commands = DpaRead32(file + 16);",
        """  if (DpaRead32(file + 12) == 12) {
    if (!NxInspect(file, bytes, &fs) || fs.keys <= loadVa ||
        !DpaRange(fs.keys - loadVa, 80, loadBytes)) return DPA_IMAGE;
    parsed.KeysOffset = keys = fs.keys - loadVa;
    config = fs.config;
  }
  commands = DpaRead32(file + 16);""",
    )
    dpa = replace(
        dpa,
        "  if (!keys) return DPA_KEYS;",
        """  if (fs.kernel && (imageBase != fs.root || count != fs.segments ||
      fixups != fs.fixups || fixupBytes != fs.length)) return DPA_IMAGE;
  if (!keys) return DPA_KEYS;""",
    )
    dpa = replace(
        dpa,
        "void *cookie, DpaReport *report) {",
        "void *cookie, DpaReport *report, const NxCollection *collection) {",
        3,
    )
    dpa = replace(
        dpa,
        "DpaU8 *loaded, DpaSigner sign, void *cookie, DpaReport *report, const NxCollection *collection) {",
        "DpaU8 *loaded, DpaSigner sign, void *cookie, DpaReport *report) {",
    )
    dpa = replace(
        dpa, "sign, cookie, report);", "sign, cookie, report, collection);", 2
    )
    dpa = replace(dpa, ", &parsed);", ", &parsed, &fs);", 2)
    dpa = replace(
        dpa,
        "  if (segCount > count ||",
        "  if ((collection->kernel && segCount != count) || segCount > count ||",
    )
    dpa = replace(
        dpa,
        "    if ((pageSize != 4096 && pageSize != 16384) || DpaRead16(blob + info + 6) != 7) return DPA_FORMAT;",
        """    if (collection->kernel) {
      if (pageSize != 16384 || DpaRead16(blob + info + 6) != 8 ||
          DpaRead32(blob + info + 16) != 0) return DPA_FORMAT;
    } else if ((pageSize != 4096 && pageSize != 16384) ||
               DpaRead16(blob + info + 6) != 7) return DPA_FORMAT;""",
    )
    dpa = replace(
        dpa,
        "      if (start & 0x8000) {",
        """      if (collection->kernel && (start & 0x8000)) return DPA_CHAIN;
      if (start & 0x8000) {""",
    )
    # Format 8 differs in its offset, cache level and next-field widths. Leave
    # Apple's address diversity, key selection and hardware signer path intact.
    dpa = replace(
        dpa,
        """    next = (raw >> 51) & 0x7ff;
    if ((raw >> 62) & 1) return DPA_IMPORT;""",
        """    if (collection->kernel) {
      if ((raw >> 30) & 3) return DPA_IMPORT;
      if (va < collection->configVa + 32 && va + 8 > collection->configVa) return DPA_CONFIG;
      next = (raw >> 51) & 0xfff;
      if (next && next < 2) return DPA_CHAIN;
      target = raw & 0x3fffffffULL;
    } else {
      next = (raw >> 51) & 0x7ff;
      if ((raw >> 62) & 1) return DPA_IMPORT;
      target = raw & ((raw >> 63) ? 0xffffffffULL : ((1ULL << 43) - 1));
    }""",
    )
    dpa = replace(
        dpa,
        """    target = raw & ((raw >> 63) ? 0xffffffffULL : ((1ULL << 43) - 1));
    if (target >""",
        """    if (target >""",
    )
    dpa = replace(
        dpa,
        """  if (loaded) {
    if (!sign)""",
        """  if (fs.kernel && !parsed.Authenticated) return DPA_FIXUPS;
  if (loaded) {
    if (!sign)""",
    )
    require('#include "NX721JFileset26.h"' not in img, "already staged")
    shutil.copyfile(HERE / "NX721JFileset26.h", folder / "NX721JFileset26.h")
    original.write_text(prefix + img)
    fixup.write_text(prefix + dpa)
    main.write_text(fw)
