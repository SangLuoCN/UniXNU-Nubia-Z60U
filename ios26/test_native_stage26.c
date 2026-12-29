/* Host only. This tests the required security state before MAC lockdown. */
#include <assert.h>
#include <string.h>
#include <stdio.h>
#include "NX721JSecurity26.h"
int main(void) {
    assert(nx26_extension("com.apple.kext.CoreTrust")==NX_CORETRUST);
    assert(nx26_extension("com.apple.security.AppleImage4")==NX_IMAGE4);
    assert(nx26_extension("com.apple.driver.AppleMobileFileIntegrity")==NX_AMFI);
    assert(!nx26_extension("com.apple.driver.AppleMobileFileIntegrityUserClient"));
    assert(!nx26_extension("com.apple.driver.AppleMobileFileIntegrity.extra"));
    unsigned accepted=0, tries=0;
    for(unsigned loaded=0;loaded<16;loaded++)
        for(unsigned interfaces=0;interfaces<16;interfaces++)
            for(unsigned policies=0;policies<3;policies++)
                for(int late=0;late<2;late++){
                    int ok=nx26_ready(loaded,interfaces,policies,late);
                    assert(ok==(loaded==7 && interfaces==7 && policies==1 && !late));
                    accepted+=ok; tries++;
                }
    assert(accepted==1 && tries==1536);
    puts("PASS exact component names and 1536 combinations of startup state, policy count and phase.");
}
