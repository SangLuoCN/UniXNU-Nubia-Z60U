"""Host staging for the private, prearmed 23G90 firmware. Never changes the pinned sources."""

import runpy
import shutil

import firmware26 as fw
from firmware26 import require

K80_UEFI = "34a876667c8a895c2048f4dd93ef423dc65804e2"
RNG_GUID = "b981a835-6ee8-4f4c-ae0b-210aa0bfbf01"
RNG_INF = "SecurityPkg/RandomNumberGenerator/RngDxe/RngDxe.inf"


def once(path, before, after):
    text = path.read_text()
    require(text.count(before) == 1, f"Source contract changed in {path.name}: {before}")
    path.write_text(text.replace(before, after))


def install_rng(ws, pkg):
    # The general Silicium DxeRngLib is a protocol *consumer*, not a backend.
    # Bind only this producer to architectural RNDR and the ARM firmware TRNG.
    marker = "  nx721jPkg/Drivers/Nx721jBootMemoryDxe/Nx721jEmbeddedDxe.inf"
    once(
        pkg / "nx721j.dsc",
        marker,
        marker
        + "\n  "
        + RNG_INF
        + """ {
    <LibraryClasses>
      RngLib|MdePkg/Library/BaseRngLib/BaseRngLib.inf
      ArmTrngLib|ArmPkg/Library/ArmTrngLib/ArmTrngLib.inf
  }""",
    )
    for name in ("APRIORI_STAGE1.inc", "DXE_STAGE1.inc"):
        once(pkg / "Include" / name, "  INF" + marker[1:], "  INF" + marker[1:] + "\n  INF " + RNG_INF)
    # Mu's ResetSystemRuntimeDxe consumes HwResetSystemLib. Keep the identical
    # PSCI implementation, using a library instance with the correct class.
    inf = ws / "Mu_Basecore/ArmPkg/Library/ArmPsciResetSystemLib/ArmPsciResetSystemLib.inf"
    alias = inf.with_name("NxArmPsciHwReset.inf")
    shutil.copyfile(inf, alias)
    once(alias, "= ResetSystemLib\n", "= HwResetSystemLib\n")
    once(alias, "= ArmPsciResetSystemLib\n", "= NxArmPsciHwReset\n")
    once(alias, "31db596f-cc80-47fd-849f-e6be5e9f7560", "70394e45-d11e-44b2-9d87-317bd72c1a63")
    once(
        ws / "Silicon/Silicium/SiliciumPkg/SiliciumPkg.dsc.inc",
        "HwResetSystemLib|ArmPkg/Library/ArmPsciResetSystemLib/ArmPsciResetSystemLib.inf",
        "HwResetSystemLib|ArmPkg/Library/ArmPsciResetSystemLib/NxArmPsciHwReset.inf",
    )


def watchdog(zorn, pkg):
    # Only the upstream normal watchdog mode. Touch power, panel, UFS and
    # Xiaomi recovery storage never participate in this stage.
    path = zorn / "Platforms/Xiaomi/zornPkg/Drivers/ZornBootMemoryDxe/ZornBootMemoryDxe.c"
    text = path.read_text()
    begin = text.index("#define ZORN_WDT_MARKER_OFFSET")
    end = text.index("\ntypedef struct {", begin)
    original = text[begin:end]
    require(
        "ArmEarlyWatchdog" in original
        and "ArmCallSmc" in original
        and "60000" in original
        and "65000" in original,
        "Watchdog revision",
    )
    folder = pkg / "Drivers/Nx721jBootMemoryDxe"
    inf = folder / "Nx721jEmbeddedDxe.inf"
    main = folder / "Nx721jEmbeddedDxe.c"
    once(inf, "  BaseLib\n", "  BaseLib\n  ArmSmcLib\n")
    once(inf, "  NxHighRam26.c\n", "  NxHighRam26.c\n  NxEarlyWdt.h\n")
    (folder / "NxEarlyWdt.h").write_text(
        "// SPDX-License-Identifier: BSD-2-Clause-Patent\n"
        "// kerrinz/uefi-zorn 34a8766, ZornBootMemoryDxe.c\n#include <Library/ArmSmcLib.h>\n" + original
    )
    once(main, '#include "Nx721jMailbox.h"', '#include "Nx721jMailbox.h"\n#include "NxEarlyWdt.h"')
    once(
        main,
        "  Status = NxRegisterHighRam",
        """  // Refuse an accidental diagnostic stop mode or missing watchdog.
  CONST UINT8 *Sector = (CONST UINT8 *)(UINTN)Box.Address;
  if (CompareMem (Sector + ZORN_WDT_MARKER_OFFSET, "ZORNGHWD", 8) ||
      ReadUnaligned32 ((CONST UINT32 *)(Sector + ZORN_WDT_MARKER_OFFSET + 8)) != 1 ||
      ReadUnaligned32 ((CONST UINT32 *)(Sector + ZORN_WDT_MARKER_OFFSET + 12)) != 0xFFFFFFFEU) {
    Report (16, EFI_COMPROMISED_DATA);
    return EFI_COMPROMISED_DATA;
  }
  Status = ArmEarlyWatchdog (Sector);
  if (EFI_ERROR (Status)) {
    Report (16, Status);
    return Status;
  }
  Status = NxRegisterHighRam""",
    )
    once(main, "HorizontalResolution < 728", "HorizontalResolution < 776")


def diagnostics(loader, revision):
    require(revision in ("R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10"), "Unsupported trial revision")
    # Preserve the actual selector, PAC checks, and all error returns.
    # Only record states, never random data or PAC pointers.
    pac = loader / "DarwinPac.h"
    once(
        pac,
        "STATIC BOOLEAN DarwinPacHardwareEntropy",
        """STATIC CONST CHAR16 *mNxRng = L"not called";
STATIC CONST CHAR16 *mNxRndr = L"not called";
STATIC CONST CHAR16 *mNxSource = L"none";
STATIC BOOLEAN DarwinPacHardwareEntropy""",
    )
    once(
        pac,
        """  if (!EFI_ERROR(Status) && Rng && !EFI_ERROR(Rng->GetRNG(Rng, NULL, 80, (UINT8 *)Keys)))
    return TRUE;""",
        """  mNxRng = L"absent";
  if (!EFI_ERROR(Status) && Rng && Rng->GetRNG) {
    Status = Rng->GetRNG(Rng, NULL, 80, (UINT8 *)Keys);
    mNxRng = EFI_ERROR(Status) ? L"error" : L"ok";
    if (!EFI_ERROR(Status)) return TRUE;
  }""",
    )
    once(
        pac,
        "  if ((READ_SYSREG(id_aa64isar0_el1) >> 60) == 0) return FALSE;",
        """  mNxRndr = L"unavailable";
  if ((READ_SYSREG(id_aa64isar0_el1) >> 60) == 0) return FALSE;
  mNxRndr = L"failed";""",
    )
    once(
        pac,
        "  return TRUE;\n}\n\nSTATIC VOID DarwinPacReadKeys",
        """  mNxRndr = L"ok";
  return TRUE;
}

STATIC VOID DarwinPacReadKeys""",
    )
    once(
        pac,
        '  Print(L"HOUJI26 PAC: entropy=',
        """  mNxSource = UsedTrial ? L"single-use" : L"firmware";
  Print(L"HOUJI26 PAC: entropy=""",
    )
    c = loader / "DarwinBoot.c"
    once(
        c,
        '  Stage = L"kernel read";',
        """  mNxRng = mNxRndr = L"not called";
  mNxSource = L"none";
  BOOLEAN NxOwned = FALSE;
  BOOLEAN NxTrial = FALSE;
  Stage = L"kernel read";""",
    )
    once(c, "    CopyMem(TrialEntropy,", "    NxTrial = TRUE;\n    CopyMem(TrialEntropy,")
    once(
        c,
        "  Status = ReadFile (Root, TreePath, SIZE_16MB, &TrustCaches,",
        '  Stage = L"trust cache read";\n  Status = ReadFile (Root, TreePath, SIZE_16MB, &TrustCaches,',
    )
    once(
        c,
        "  UINTN ZapSlot = 0;",
        f"""  NxOwned = TRUE;
  DiagDraw (L"NX {revision}: WINDOW ALLOCATED", 0);
  UINTN ZapSlot = 0;""",
    )
    once(
        c,
        "    Status = DarwinPrepareZapHandoff (Tree,",
        '    Stage = L"optional ZAP";\n    Status = DarwinPrepareZapHandoff (Tree,',
    )
    once(
        c,
        '  Stage = L"firmware memory map";',
        """  {
    CHAR16 Ready[96];
    UnicodeSPrint(Ready, sizeof(Ready), L"NX @REV@: %u MiB PAC OK", (UINT32)(WindowSize >> 20));
    DiagDraw(Ready, 0);
    UnicodeSPrint(Ready, sizeof(Ready), L"RNG=%s RNDR=%s", mNxRng, mNxRndr);
    DiagDraw(Ready, 2);
    UnicodeSPrint(Ready, sizeof(Ready), L"PAC source=%s", mNxSource);
    DiagDraw(Ready, 3);
    gBS->Stall(1500000);
  }
  Stage = L"firmware memory map";""".replace("@REV@", revision),
    )
    once(
        c,
        "  DiagDraw(Failure, 0);\n  return Status;",
        f"""  DiagDraw(Failure, 0);
  UnicodeSPrint(Failure, sizeof(Failure), L"{revision} own=%u MB trial=%u",
    NxOwned ? (UINT32)(WindowSize >> 20) : 0U, (UINT32)NxTrial);
  DiagDraw(Failure, 2);
  UnicodeSPrint(Failure, sizeof(Failure), L"RNG=%s RNDR=%s", mNxRng, mNxRndr);
  DiagDraw(Failure, 3);
  UnicodeSPrint(Failure, sizeof(Failure), L"PAC source=%s", mNxSource);
  DiagDraw(Failure, 4);
  // Keep the failure visible before UniXNU redraws its return notice.
  gBS->Stall(8000000);
  return Status;""",
    )


def stage(ws, staged, core, ref, zorn, revision="R3"):
    require(fw.revision(zorn) == K80_UEFI, "Reference UEFI changed")
    for repo in (ref, zorn):
        fw.call("git", "-C", repo, "diff", "--quiet", "HEAD", "--")
    pkg = ws / "Platforms/ZTE/nx721jPkg"
    tools = runpy.run_path(str(ref / "scripts/build-zorn-ios26-uefi.py"))
    tools["stage_patched_unixnu_pkg"](core, staged / "package")
    install_rng(ws, pkg)
    watchdog(zorn, pkg)
    diagnostics(staged / "drivers/DarwinBoot/DarwinBootPkg/Driver",
                "R10" if revision in ("R10-host","R10-scanout") else revision)
    if revision == "R10-host":
        import fileset26
        fileset26.stage(staged / "drivers/DarwinBoot/DarwinBootPkg/Driver")

    if revision == "R10-scanout":
        import scanout_handoff26 as handoff
        consumer=staged/'nx-scanout'
        consumer.mkdir()
        handoff.stage(staged/'drivers/DarwinBoot/DarwinBootPkg/Driver', consumer,
                      handoff.BASE/'.local-build/nx26/gpu-live-20261230/live.dtb')
