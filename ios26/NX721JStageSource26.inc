// Resolve the immutable lower directory while the original /private/var vnode
// is pinned by the mounted, separate Data filesystem. Never traverse back up.
static int nx6_stage_source(vnode_t data, vnode_t *out, vfs_context_t ctx)
{
    const int flags = VNODE_LOOKUP_NOFOLLOW | VNODE_LOOKUP_NOCROSSMOUNT | VNODE_LOOKUP_NOFOLLOW_ANY;
    vnode_t root = vfs_rootvnode(), lower = NULLVP, src = NULLVP;
    int error = EINVAL;
    uint64_t checked = 0;
    *out = NULLVP;
    if (!root || !vnode_isvroot(data) || !zorn26_writable_data_mount(vnode_mount(data))) goto done;
    lower = vfs_vnodecovered(vnode_mount(data));
    if (!lower || vnode_vtype(lower) != VDIR || vnode_mount(lower) != vnode_mount(root) ||
        !vfs_isrdonly(vnode_mount(root)) || vnode_mount(lower) == vnode_mount(data)) goto done;
    error = vnode_lookupat("staged_system_apps", flags, &src, ctx, lower);
    if (error) goto done;
    if (vnode_vtype(src)!=VDIR || vnode_mount(src)!=vnode_mount(root)) {
        error = EXDEV;
        goto done;
    }
    for (unsigned i=0; i<ZORN_STAGING_BUNDLE_COUNT; ++i) {
        vnode_t app = NULLVP;
        error = vnode_lookupat(zorn26StagedBundles[i],flags,&app,ctx,src);
        if (!error) {
            if (vnode_vtype(app)!=VDIR || vnode_mount(app)!=vnode_mount(root)) error = ENOTDIR;
            vnode_put(app);
        }
        if (error) {
            nx6_emit(0x111,error,i,checked);
            goto done;
        }
        checked |= UINT64_C(1)<<i;
    }
    *out = src;
    src = NULLVP;
done:
    if (src) vnode_put(src);
    if (lower) vnode_put(lower);
    if (root) vnode_put(root);
    nx6_emit(0x110,error,checked,ZORN_STAGING_BUNDLE_COUNT);
    return error;
}
