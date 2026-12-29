// SPDX-License-Identifier: BSD-2-Clause-Patent
// NX721J Stage 1 only. Use the ABL tree transported by SEC, not the XNU ADT.
// The approved span is an upper bound. Both the live DRAM bank list and the
// UEFI GCD must independently cover the complete span on every boot.
#ifndef NX_HOST_TEST
#include <Uefi.h>
#include <Library/ArmMmuLib.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/DebugLib.h>
#include <Library/DxeServicesTableLib.h>
#include <Library/FdtLib.h>
#include <Library/HobLib.h>
#include "Nx721jMailbox.h"
// BaseFdtLib links libfdt/fdt_check.c but has no public wrapper for this check.
extern int fdt_check_full (const void *Fdt, UINTN Size);
#endif

#define NX_LOW  0x8C0000000ULL
#define NX_END  0xAE0000000ULL
#define NX_LEN  (NX_END - NX_LOW)
#define NX_RANGES 64
#define NX_MAX_DT 0x200000U
#define NX_FDT_NOTFOUND (-1)

typedef struct { UINT64 Start; UINT64 Limit; } NX_BANK;

STATIC UINT64
NxRead (CONST UINT8 *P, INT32 Bytes)
{
  UINT64 N = 0;
  while (Bytes-- > 0) N = (N << 8) | *P++;
  return N;
}

STATIC BOOLEAN
NxOverlaps (UINT64 Start, UINT64 Length)
{
  return Length != 0 && (Length > MAX_UINT64 - Start ||
         (Start < NX_END && Start + Length > NX_LOW));
}

STATIC BOOLEAN
NxCells (CONST VOID *Tree, INT32 Node)
{
  INT32 N;
  CONST UINT8 *P = FdtGetProp (Tree, Node, "#address-cells", &N);
  if (P == NULL || N != 4 || NxRead (P, 4) != 2) return FALSE;
  P = FdtGetProp (Tree, Node, "#size-cells", &N);
  return P != NULL && N == 4 && NxRead (P, 4) == 2;
}

STATIC BOOLEAN
NxBanks (CONST VOID *Tree)
{
  NX_BANK Banks[NX_RANGES];
  UINTN Count = 0;
  UINT64 Covered = NX_LOW;
  INT32 Node, N;
  CONST UINT8 *P;
  if (!NxCells (Tree, 0)) return FALSE;
  for (Node = FdtFirstSubnode (Tree, 0); Node >= 0; Node = FdtNextSubnode (Tree, Node)) {
    P = FdtGetProp (Tree, Node, "device_type", &N);
    if (!P || N != 7 || CompareMem (P, "memory", 7)) continue;
    P = FdtGetProp (Tree, Node, "status", &N);
    if (P && !((N == 5 && !CompareMem (P, "okay", 5)) ||
               (N == 3 && !CompareMem (P, "ok", 3)))) continue;
    if (FdtGetProp (Tree, Node, "linux,usable-memory", &N)) return FALSE;
    P = FdtGetProp (Tree, Node, "reg", &N);
    if (!P || N <= 0 || (N % 16)) return FALSE;
    for (; N > 0; P += 16, N -= 16) {
      UINT64 A = NxRead (P, 8), Size = NxRead (P + 8, 8);
      if (!Size) continue;
      if (Size > MAX_UINT64 - A) return FALSE;
      if (A >= NX_END || A + Size <= NX_LOW) continue;
      if (Count >= NX_RANGES) return FALSE;
      Banks[Count].Start = A;
      Banks[Count++].Limit = A + Size;
    }
  }
  if (Node != NX_FDT_NOTFOUND) return FALSE;
  // The phone describes its upper bank *before* its lower bank.
  // Permit touching intervals in either order, never fill even a one-page gap.
  for (UINTN Pass = 0; Pass < Count && Covered < NX_END; ++Pass) {
    UINT64 Old = Covered;
    for (UINTN I = 0; I < Count; ++I) {
      if (Banks[I].Start <= Covered && Banks[I].Limit > Covered) Covered = Banks[I].Limit;
    }
    if (Covered == Old) break;
  }
  return Covered >= NX_END;
}

// Size-only requests are allocated by Linux, not physical reservations.
// Only the two known high-address dynamic requests from this board are
// accepted. Their actual Recovery placements are outside the approved span.
STATIC BOOLEAN
NxDynamic (CONST VOID *Tree, INT32 Node)
{
  INT32 N;
  CONST UINT8 *P = FdtGetProp (Tree, Node, "size", &N);
  if (!P || N != 8) return FALSE;
  UINT64 Size = NxRead (P, 8);
  P = FdtGetProp (Tree, Node, "alloc-ranges", &N);
  if (!Size || !P || N != 16) return FALSE;
  UINT64 Start = NxRead (P, 8), Len = NxRead (P + 8, 8);
  if (Len < Size || Len > MAX_UINT64 - Start) return FALSE;
  if (!NxOverlaps (Start, Len)) return TRUE;
  CONST CHAR8 *Name = FdtGetName (Tree, Node, &N);
  if (!Name || Start + Len != MAX_UINT64) return FALSE;
  return (Start == 0 && Size == 4096 && !AsciiStrCmp (Name, "debug_kinfo_region")) ||
         (Start == 0x100000000ULL && Size == 0x1800000 && !AsciiStrCmp (Name, "mem_dump_region"));
}

STATIC BOOLEAN
NxReservedClear (CONST VOID *Tree)
{
  INT32 Node, N;
  INT32 R = FdtPathOffset (Tree, "/reserved-memory");
  if (R < 0 || !NxCells (Tree, R)) return FALSE;
  if (FdtGetProp (Tree, R, "ranges", &N) == NULL || N != 0) return FALSE;
  for (Node = FdtFirstSubnode (Tree, R); Node >= 0; Node = FdtNextSubnode (Tree, Node)) {
    CONST UINT8 *P = FdtGetProp (Tree, Node, "reg", &N);
    if (!P) {
      if (!NxDynamic (Tree, Node)) return FALSE;
      continue;
    }
    if (N <= 0 || N % 16) return FALSE;
    for (; N > 0; N -= 16, P += 16) {
      if (NxOverlaps (NxRead (P, 8), NxRead (P + 8, 8))) return FALSE;
    }
  }
  if (Node != NX_FDT_NOTFOUND) return FALSE;
  INTN Count = FdtGetNumberOfReserveMapEntries (Tree);
  if (Count < 0 || Count > 256) return FALSE;
  for (INTN I = 0; I < Count; ++I) {
    UINT64 A, Size;
    if (FdtGetReserveMapEntry (Tree, I, &A, &Size) || NxOverlaps (A, Size)) return FALSE;
  }
  INT32 Chosen = FdtPathOffset (Tree, "/chosen");
  if (Chosen < 0 || FdtGetProp (Tree, Chosen, "linux,usable-memory-range", &N)) return FALSE;
  INT32 AN, BN;
  CONST UINT8 *A = FdtGetProp (Tree, Chosen, "linux,initrd-start", &AN);
  CONST UINT8 *B = FdtGetProp (Tree, Chosen, "linux,initrd-end", &BN);
  if (!A && !B) return TRUE;
  if (!A || !B || AN != BN || (AN != 4 && AN != 8)) return FALSE;
  UINT64 Begin = NxRead (A, AN), End = NxRead (B, BN);
  return End >= Begin && !NxOverlaps (Begin, End - Begin);
}

STATIC BOOLEAN
NxTreeAllows (CONST VOID *Tree, UINTN Size)
{
  if (Size < 40 || Size > NX_MAX_DT || fdt_check_full (Tree, Size) != 0) return FALSE;
  INT32 Len;
  CONST UINT8 *Board = FdtGetProp (Tree, 0, "qcom,msm-id", &Len);
  if (!Board || Len < 8 || (Len % 8) || NxRead (Board, 4) != 0x22D) return FALSE;
  return NxBanks (Tree) && NxReservedClear (Tree);
}

STATIC BOOLEAN
NxTreeLocation (UINT64 Address, UINT64 Size, UINT64 FatAddress, UINT64 FatSize)
{
  if ((Address & 7) || Address < NX_KERNEL_START || Address >= NX_KERNEL_END ||
      Size < 40 || Size > NX_MAX_DT || Size > NX_KERNEL_END - Address ||
      FatAddress < NX_KERNEL_START + NX_SHIM_BYTES + NX_FD_BYTES ||
      FatAddress >= NX_KERNEL_END || FatSize > NX_KERNEL_END - FatAddress) return FALSE;
  return Address + Size <= FatAddress - NX_SHIM_BYTES - NX_FD_BYTES ||
         Address >= FatAddress + FatSize;
}

STATIC EFI_STATUS
NxPublishRam (UINTN *Stage)
{
  EFI_GCD_MEMORY_SPACE_DESCRIPTOR D;
  EFI_STATUS Status;
  *Stage = 12;
  Status = gDS->GetMemorySpaceDescriptor (NX_LOW, &D);
  if (EFI_ERROR (Status)) return Status;
  // The complete span must be a GCD hole. No conversion of existing regions.
  if (D.GcdMemoryType != EfiGcdMemoryTypeNonExistent ||
      D.BaseAddress > NX_LOW || D.Length > MAX_UINT64 - D.BaseAddress ||
      D.BaseAddress + D.Length < NX_END) return EFI_ACCESS_DENIED;
  *Stage = 13;
  // As on zorn, install the identity map BEFORE DXE can allocate these pages.
  Status = ArmSetMemoryAttributes (NX_LOW, NX_LEN, EFI_MEMORY_WB, 0);
  if (EFI_ERROR (Status)) return Status;
  *Stage = 14;
  Status = gDS->AddMemorySpace (EfiGcdMemoryTypeSystemMemory, NX_LOW, NX_LEN,
                  EFI_MEMORY_UC | EFI_MEMORY_WC | EFI_MEMORY_WT | EFI_MEMORY_WB);
  if (EFI_ERROR (Status)) return Status;
  *Stage = 15;
  Status = gDS->SetMemorySpaceAttributes (NX_LOW, NX_LEN, EFI_MEMORY_WB);
  if (EFI_ERROR (Status)) return Status;
  Status = gDS->GetMemorySpaceDescriptor (NX_LOW, &D);
  if (EFI_ERROR (Status)) return Status;
  if (D.GcdMemoryType != EfiGcdMemoryTypeSystemMemory || !(D.Attributes & EFI_MEMORY_WB) ||
      D.BaseAddress > NX_LOW || D.Length < NX_END - D.BaseAddress) return EFI_DEVICE_ERROR;
  return EFI_SUCCESS;
}

#ifndef NX_HOST_TEST
EFI_STATUS
NxRegisterHighRam (UINT64 FatAddress, UINT64 FatSize, UINTN *Stage)
{
  *Stage = 10;
  EFI_HOB_GUID_TYPE *Hob = GetFirstGuidHob (&gSiliciumEntryArgHobGuid);
  if (!Hob || GET_GUID_HOB_DATA_SIZE (Hob) != sizeof (UINT64)) return EFI_NOT_FOUND;
  UINT64 Address = ReadUnaligned64 ((CONST UINT64 *)GET_GUID_HOB_DATA (Hob));
  if (!NxTreeLocation (Address, 40, FatAddress, FatSize)) return EFI_COMPROMISED_DATA;
  CONST VOID *Tree = (CONST VOID *)(UINTN)Address;
  UINTN Size = (UINTN)NxRead ((CONST UINT8 *)Tree + 4, 4);
  if (!NxTreeLocation (Address, Size, FatAddress, FatSize)) return EFI_COMPROMISED_DATA;
  *Stage = 11;
  if (!NxTreeAllows (Tree, Size)) return EFI_COMPROMISED_DATA;
  DEBUG ((DEBUG_INFO, "NX721J-HIRAM-v1: live FDT checked, mapping %lx..%lx\n", NX_LOW, NX_END));
  return NxPublishRam (Stage);
}
#endif
