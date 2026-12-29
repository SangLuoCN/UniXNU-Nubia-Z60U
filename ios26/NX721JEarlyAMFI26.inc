/* Included in OSKext::start after normal constructors and kmod start.
 * The prelinker supplies only the verified original initializer for this build.
 * Use the ordinary arm64e C++ calling convention and return the actual status. */
#if !CONFIG_MACF || !__has_feature(ptrauth_calls)
#error "Native AMFI needs MACF and authenticated arm64e calls"
#endif
if (result == KERN_SUCCESS) {
    const char *ident = getIdentifierCString();
    const bool isAMFI = ident && !strcmp(ident, "com.apple.driver.AppleMobileFileIntegrity");
    OSObject *property = getPropertyForHostArch("_NativePrelinkEarlySecurityInit");
    if (property && !isAMFI) {
        panic("NX721J unexpected security initializer");
    }
    if (isAMFI) {
        static const uint8_t expectedUUID[16] = {
            0x3d,0x3a,0xa5,0xe4,0xe7,0xe5,0x36,0x7c,0x9a,0xa1,0xa8,0x64,0x10,0x26,0xd9,0x73
        };
        auto identity = copyUUID();
        if (!identity || identity->getLength() != sizeof(expectedUUID) ||
            memcmp(identity->getBytesNoCopy(), expectedUUID, sizeof(expectedUUID))) {
            panic("NX721J wrong AMFI build");
        }
        OSNumber *entry = OSDynamicCast(OSNumber, property);
        uintptr_t target = 0;
        if (!entry || !isPrelinked() || mac_late ||
            getPropertyForHostArch(kAppleSecurityExtensionKey) != kOSBooleanTrue ||
            __builtin_add_overflow((uintptr_t)entry->unsigned64BitValue(),
                (uintptr_t)vm_kernel_slide, &target) || !target || (target & 3)) {
            panic("NX721J invalid AMFI initializer or lifecycle");
        }
        kernel_mach_header_t *header = (kernel_mach_header_t *)kmod_info->address;
        unsigned owners = 0;
        for (kernel_segment_command_t *seg = firstsegfromheader(header); seg;
             seg = nextsegfromheader(header, seg)) {
            if (seg->initprot == (VM_PROT_READ | VM_PROT_EXECUTE) &&
                !(seg->maxprot & VM_PROT_WRITE) && seg->filesize >= 4 &&
                seg->filesize <= seg->vmsize && target >= seg->vmaddr &&
                target - seg->vmaddr <= seg->filesize - 4) {
                ++owners;
            }
        }
        if (owners != 1) {
            panic("NX721J AMFI initializer outside original executable");
        }
        using Initializer = kern_return_t (*)(void);
        Initializer const initialize = reinterpret_cast<Initializer>(target);
        result = initialize();
    }
}
