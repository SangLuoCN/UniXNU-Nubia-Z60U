/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* Called once before launchd, only after the 23G90 migration gates passed.
 * Unknown, missing or already updated preferences must never be replaced. */
#include "NX721JMigrationPolicy26.h"
#include "NX721JBuddyData26.h"

static int nx26_buddy_apply(const struct Nx26MigrationOps *ops, int *changed)
{
    unsigned char buf[sizeof(nx26BuddyBefore) + sizeof(nx26BuddyAfter)];
    size_t size = 0;
    *changed = 0;
    int error = ops->read(ops->cookie, nx26BuddyPath, buf, sizeof(buf), &size);
    if (error) return error;
    if (size == sizeof(nx26BuddyAfter) && !memcmp(buf, nx26BuddyAfter, size)) return 0;
    if (size != sizeof(nx26BuddyBefore) || memcmp(buf, nx26BuddyBefore, size)) return EAGAIN;

    error = ops->replace(ops->cookie, nx26BuddyPath, nx26BuddyAfter, sizeof(nx26BuddyAfter));
    if (error) return error;
    error = ops->read(ops->cookie, nx26BuddyPath, buf, sizeof(buf), &size);
    if (error) return error;
    if (size != sizeof(nx26BuddyAfter) || memcmp(buf, nx26BuddyAfter, size)) return EIO;
    *changed = 1;
    return 0;
}
