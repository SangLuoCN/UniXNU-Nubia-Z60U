/* Called immediately after XNU loads the original static trust cache.
 * A successful return with zero caches is possible on the no-runtime path.
 * Do not let this board's native-security profile continue in that state. */
{
    uint32_t nx_count = 0;
    TCCapabilities_t nx_first = 0, nx_second = 0;
    kern_return_t nx_status = static_trust_cache_capabilities(&nx_count, &nx_first, &nx_second);
    if (nx_status != KERN_SUCCESS || nx_count == 0) {
        panic("NX721J native static trust cache unavailable (status=%d count=%u)",
            nx_status, nx_count);
    }
}
