/* Required before MAC policy lockdown in the native security build. */
#ifndef NX721J_SECURITY26_H
#define NX721J_SECURITY26_H
#define NX_CORETRUST 1u
#define NX_IMAGE4 2u
#define NX_AMFI 4u
#define NX_REQUIRED (NX_CORETRUST | NX_IMAGE4 | NX_AMFI)

static inline unsigned nx26_extension(const char *id) {
    if (!strcmp(id,"com.apple.kext.CoreTrust")) return NX_CORETRUST;
    if (!strcmp(id,"com.apple.security.AppleImage4")) return NX_IMAGE4;
    if (!strcmp(id,"com.apple.driver.AppleMobileFileIntegrity")) return NX_AMFI;
    return 0;
}

static inline int nx26_ready(unsigned started, unsigned interfaces,
                             unsigned amfi_policies, int late) {
    return !late && started==NX_REQUIRED && interfaces==NX_REQUIRED && amfi_policies==1;
}
#endif
