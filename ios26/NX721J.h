/* NX721J single-CPU diagnostic configuration. Only describe architecture
 * features. Peripherals, memory and IRQ ranges must come from the board ADT. */
#pragma once
#define NX721J 1
#define __ARM_16K_PG__ 1
#define ARM_ARCH_TIMER 1
#define GENERIC_GIC_V3_IRQ 1
#define GENERIC_PSCI_SMP 1
#define NO_MONITOR 1
#define NO_ECORE 1
#define __ARM_PAN_AVAILABLE__ 1
#define __ARM_ARCH__ 8
#define __ARM_VMSA__ 8
#define __ARM_VFP__ 4
#define __ARM_COHERENT_CACHE__ 1
#define __ARM_DEBUG__ 7
#define __ARM64_PMAP_SUBPAGE_L1__ 1
#if defined(__arm64e__)
#define HAS_APPLE_PAC 1
#define HAS_STD_PAC 1
#endif
#define MAX_L2_CLINE 6
#define MAX_CPUS 8
#define MAX_CPU_CLUSTERS 1
#define CORE_NCTRS 8
#define MPIDR_CORETYPE_SHIFT 16
#define MPIDR_CORETYPE_WIDTH 3
#define MPIDR_CORETYPE_MASK ((1ULL << MPIDR_CORETYPE_WIDTH) - 1)
#define MPIDR_CORETYPE_ACC_E 0ULL
#define MPIDR_CORETYPE_ACC_P 1ULL
#define MPIDR_CORETYPE_ACC_M 4ULL
