/* NX721J: materialize the signed bundle into a RAM-backed ramfs
 * directory and union-mount it over /System/Library/Extensions/NativeAdrenoMetal.bundle
 * before /sbin/launchd.ios starts, freeing any stale HFSX overlay file first. */
extern const unsigned char zorn_metal_plugin_start[];
extern const unsigned char zorn_metal_plugin_end[];
extern const unsigned char zorn_metal_turnip_start[];
extern const unsigned char zorn_metal_turnip_end[];
extern const unsigned char zorn_metal_plist_start[];
extern const unsigned char zorn_metal_plist_end[];
extern const unsigned char zorn_metal_buildjson_start[];
extern const unsigned char zorn_metal_buildjson_end[];
extern const unsigned char zorn_metal_coderes_start[];
extern const unsigned char zorn_metal_coderes_end[];
#ifdef ZORN_POSTER_INIT
extern const unsigned char zorn_poster_dylib_start[];
extern const unsigned char zorn_poster_dylib_end[];
#endif

extern int zorn_bindfs_inherit_devvp;
#include "NX721JMetalPolicy26.h"
volatile int32_t zorn_metal_mount_status = -1;

static int
zorn26_metal_mkdir(proc_t p, user_addr_t scratch, const char *path)
{
	size_t len = strlen(path) + 1;
	if (len > 256) return ENAMETOOLONG;
	int err = copyout(path, scratch, len);
	if (err) return err;
	struct mkdir_args req = { .path = scratch, .mode = 0755 };
	int32_t res = 0;
	err = mkdir(p, &req, &res);
	return (err == EEXIST) ? 0 : err;
}

static int
zorn26_metal_unlink(proc_t p, user_addr_t scratch, const char *path)
{
	size_t len = strlen(path) + 1;
	if (len > 256) return ENAMETOOLONG;
	int err = copyout(path, scratch, len);
	if (err) return err;
	struct unlink_args req = { .path = scratch };
	int32_t res = 0;
	return unlink(p, &req, &res);
}

static int
zorn26_metal_write_file_owner(proc_t p, vfs_context_t ctx, const char *path,
    const unsigned char *data, size_t size, mode_t mode, uid_t uid, gid_t gid)
{
	vnode_t vp = NULLVP;
	int err = vnode_open(path, O_CREAT | O_TRUNC | O_NOFOLLOW | FWRITE, (int)mode, 0, &vp, ctx);
	if (err || !vp) return err ? err : EIO;
	off_t off = 0;
	while ((size_t)off < size) {
		size_t remain = size - (size_t)off;
		int chunk = (int)(remain > 262144u ? 262144u : remain);
		int resid = 0;
		err = vn_rdwr(UIO_WRITE, vp, (caddr_t)(uintptr_t)(data + (size_t)off), chunk, off,
		    UIO_SYSSPACE, IO_NOAUTH, vfs_context_ucred(ctx), &resid, p);
		if (err || resid != 0) {
			if (!err) err = EIO;
			break;
		}
		off += chunk;
	}
	if (!err) {
		struct vnode_attr va;
		VATTR_INIT(&va);
		VATTR_SET(&va, va_uid, uid);
		VATTR_SET(&va, va_gid, gid);
		VATTR_SET(&va, va_mode, mode);
		(void)vnode_setattr(vp, &va, ctx);
	}
	int cerr = vnode_close(vp, FWRITE, ctx);
	return err ? err : cerr;
}

static int
zorn26_metal_write_file(proc_t p, vfs_context_t ctx, const char *path,
    const unsigned char *data, size_t size, mode_t mode)
{
	return zorn26_metal_write_file_owner(p, ctx, path, data, size, mode, 0, 0);
}

static int
nx26_metal_check_file(proc_t p, vfs_context_t ctx, const char *path,
    const unsigned char *expected, size_t size)
{
    if (!size || !expected) return EINVAL;
    vnode_t vp=NULLVP;
    int err=vnode_open(path,FREAD | O_NOFOLLOW,0,0,&vp,ctx);
    if (err || !vp) return err?err:EIO;
    struct vnode_attr va;
    VATTR_INIT(&va); VATTR_WANTED(&va,va_data_size);
    err=vnode_getattr(vp,&va,ctx);
    if (!err && (!VATTR_IS_SUPPORTED(&va,va_data_size) || va.va_data_size!=size)) err=EIO;
    unsigned char buffer[1024];
    for (size_t off=0; !err && off<size;) {
        int bytes=(int)((size-off)>sizeof(buffer)?sizeof(buffer):size-off),resid=0;
        err=vn_rdwr(UIO_READ,vp,(caddr_t)buffer,bytes,(off_t)off,UIO_SYSSPACE,
            IO_NOAUTH,vfs_context_ucred(ctx),&resid,p);
        if (!err && (resid || memcmp(buffer,expected+off,(size_t)bytes))) err=EIO;
        off+=(size_t)bytes;
    }
    int closed=vnode_close(vp,FREAD,ctx);
    return err?err:closed;
}

static void
zorn26_metal_overlay_prepare(proc_t p)
{
	vfs_context_t ctx = vfs_context_current();
	vm_map_t map = get_task_map(current_task());
	mach_vm_address_t scratch = 0;
	if (mach_vm_allocate_kernel(map, &scratch, PAGE_SIZE, VM_MAP_KERNEL_FLAGS_ANYWHERE()) != KERN_SUCCESS) {
		zorn_metal_mount_status = -2;
		return;
	}

	const size_t plugin_len = (size_t)(zorn_metal_plugin_end - zorn_metal_plugin_start);
	const size_t turnip_len = (size_t)(zorn_metal_turnip_end - zorn_metal_turnip_start);
	const size_t plist_len = (size_t)(zorn_metal_plist_end - zorn_metal_plist_start);
	const size_t buildjson_len = (size_t)(zorn_metal_buildjson_end - zorn_metal_buildjson_start);
	const size_t coderes_len = (size_t)(zorn_metal_coderes_end - zorn_metal_coderes_start);

	int mg1 = -1, mg2 = -1;
	/* Reclaim any previous HFSX copy before mounting ramfs over /private/var/zorn/gpu. */
	(void)zorn26_metal_unlink(p, (user_addr_t)scratch, "/private/var/zorn/gpu/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib");
	(void)zorn26_metal_unlink(p, (user_addr_t)scratch, "/private/var/zorn/gpu/NativeAdrenoMetal.bundle/libzornposter26.dylib");
	(void)zorn26_metal_unlink(p, (user_addr_t)scratch, "/private/var/zorn/gpu/.turnip-sha256");
	/* Reclaim huge regenerable coresymbolicationd cache (~571 MB) to clear VeryLowDisk. */
	(void)zorn26_metal_unlink(p, (user_addr_t)scratch, "/private/var/root/Library/Caches/com.apple.coresymbolicationd/23G90");
	/* Clear stale P3 MobileGestalt cache so apps pick up ADT sRGB display gamut. */
	mg1 = zorn26_metal_unlink(p, (user_addr_t)scratch,
	    "/private/var/containers/Shared/SystemGroup/systemgroup.com.apple.mobilegestaltcache/Library/Caches/com.apple.MobileGestalt.plist");
	mg2 = zorn26_metal_unlink(p, (user_addr_t)scratch,
	    "/private/var/SystemGroup/systemgroup.com.apple.mobilegestaltcache/Library/Caches/com.apple.MobileGestalt.plist");
	/* Reset per-boot Metal diagnostics and seed non-compressed CA preferences. */
	zorn26_metal_unlink(p, (user_addr_t)scratch, "/private/var/tmp/k80-metal-problems.log");
	{
		static const char empty_log[] = "";
		(void)zorn26_metal_write_file_owner(p, ctx,
		    "/private/var/tmp/k80-metal-problems.log",
		    (const unsigned char *)empty_log, 0, 0666, 501, 501);
	}
	{
		static const char ca_plist[] =
		    "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
		    "<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" \"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">\n"
		    "<plist version=\"1.0\">\n"
		    "<dict>\n"
		    "\t<key>CAEnableDeepFramebuffer</key>\n"
		    "\t<false/>\n"
		    "\t<key>CAEnableFramebufferCompression</key>\n"
		    "\t<false/>\n"
		    "\t<key>CAEnableIOSurfaceCompression</key>\n"
		    "\t<false/>\n"
		    "</dict>\n"
		    "</plist>\n";
		const size_t ca_plist_len = sizeof(ca_plist) - 1;
		(void)zorn26_metal_mkdir(p, (user_addr_t)scratch, "/private/var/root/Library");
		(void)zorn26_metal_mkdir(p, (user_addr_t)scratch, "/private/var/root/Library/Preferences");
		(void)zorn26_metal_mkdir(p, (user_addr_t)scratch, "/private/var/mobile/Library");
		(void)zorn26_metal_mkdir(p, (user_addr_t)scratch, "/private/var/mobile/Library/Preferences");
		(void)zorn26_metal_write_file_owner(p, ctx,
		    "/private/var/root/Library/Preferences/.GlobalPreferences.plist",
		    (const unsigned char *)ca_plist, ca_plist_len, 0644, 0, 0);
		(void)zorn26_metal_write_file_owner(p, ctx,
		    "/private/var/root/Library/Preferences/backboardd.plist",
		    (const unsigned char *)ca_plist, ca_plist_len, 0644, 0, 0);
		(void)zorn26_metal_write_file_owner(p, ctx,
		    "/private/var/mobile/Library/Preferences/backboardd.plist",
		    (const unsigned char *)ca_plist, ca_plist_len, 0644, 501, 501);
		(void)zorn26_metal_write_file_owner(p, ctx,
		    "/private/var/mobile/Library/Preferences/com.apple.WebKit.GPU.plist",
		    (const unsigned char *)ca_plist, ca_plist_len, 0644, 501, 501);
		(void)zorn26_metal_write_file_owner(p, ctx,
		    "/private/var/mobile/Library/Preferences/com.apple.SpringBoard.SBRendererService.plist",
		    (const unsigned char *)ca_plist, ca_plist_len, 0644, 501, 501);
	}

	int err = zorn26_metal_mkdir(p, (user_addr_t)scratch, "/private/var/zorn");
	if (!err) err = zorn26_metal_mkdir(p, (user_addr_t)scratch, "/private/var/zorn/gpu");
	if (err) {
		zorn_metal_mount_status = 1000 + err;
		goto out;
	}

	static const char ramfs_type[] = "ramfs";
	static const char gpu_dir[] = "/private/var/zorn/gpu";
	const user_addr_t off = (user_addr_t)scratch + 0x200;
	struct mount_args rreq = {
		.type = off,
		.path = off + 0x20,
		.flags = 0,
		.data = 0,
	};
	int32_t res = 0;
	if ((err = copyout(ramfs_type, rreq.type, sizeof(ramfs_type))) ||
	    (err = copyout(gpu_dir, rreq.path, sizeof(gpu_dir)))) {
		zorn_metal_mount_status = 2000 + err;
		goto out;
	}
	err = mount(p, &rreq, &res);
	if (err) {
		zorn_metal_mount_status = 2500 + err;
		goto out;
	}

	err = zorn26_metal_mkdir(p, (user_addr_t)scratch, "/private/var/zorn/gpu/NativeAdrenoMetal.bundle");
	if (!err) err = zorn26_metal_mkdir(p, (user_addr_t)scratch, "/private/var/zorn/gpu/NativeAdrenoMetal.bundle/_CodeSignature");
	if (err) {
		zorn_metal_mount_status = 3000 + err;
		goto out;
	}

	if (!err) err = zorn26_metal_write_file(p, ctx, "/private/var/zorn/gpu/NativeAdrenoMetal.bundle/NativeAdrenoMetal",
	    zorn_metal_plugin_start, plugin_len, 0755);
	if (!err && turnip_len > 0) err = zorn26_metal_write_file(p, ctx, "/private/var/zorn/gpu/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib",
	    zorn_metal_turnip_start, turnip_len, 0755);
	if (!err) err = zorn26_metal_write_file(p, ctx, "/private/var/zorn/gpu/NativeAdrenoMetal.bundle/Info.plist",
	    zorn_metal_plist_start, plist_len, 0644);
	if (!err) err = zorn26_metal_write_file(p, ctx, "/private/var/zorn/gpu/NativeAdrenoMetal.bundle/gpu-build.json",
	    zorn_metal_buildjson_start, buildjson_len, 0644);
	if (!err) err = zorn26_metal_write_file(p, ctx, "/private/var/zorn/gpu/NativeAdrenoMetal.bundle/_CodeSignature/CodeResources",
	    zorn_metal_coderes_start, coderes_len, 0644);
#ifdef ZORN_POSTER_INIT
	if (!err && zorn_poster_dylib_end > zorn_poster_dylib_start) {
		err = zorn26_metal_write_file(p, ctx, "/private/var/zorn/gpu/NativeAdrenoMetal.bundle/libzornposter26.dylib",
		    zorn_poster_dylib_start, (size_t)(zorn_poster_dylib_end - zorn_poster_dylib_start), 0755);
	}
#endif
	if (err) {
		zorn_metal_mount_status = 3500 + err;
		goto out;
	}

	static const char fs_type[] = "bindfs";
	static const char bundle_target[] = "/System/Library/Extensions/NativeAdrenoMetal.bundle";
    static const char extensions_target[] = "/System/Library/Extensions";
    static const char bundle_source[] = "/private/var/zorn/gpu/NativeAdrenoMetal.bundle";
    vnode_t target_node = NULLVP;
    int lookup = vnode_lookup(bundle_target, 0, &target_node, ctx);
    if (target_node) vnode_put(target_node);
    int route = nx26_metal_mount_route(lookup, ENOENT);
    if (route < 0) { zorn_metal_mount_status = 4600 + lookup; goto out; }
    vnode_t sibling = NULLVP;
    static const char sibling_path[] = "/System/Library/Extensions/AGXMetalG18P.bundle/Info.plist";
    if (route) {
        err=vnode_lookup(sibling_path,0,&sibling,ctx);
        if (err || !sibling) { zorn_metal_mount_status=4700+(err?err:EIO); goto out; }
    }
    const char *target = route ? extensions_target : bundle_target;
    const char *source = route ? gpu_dir : bundle_source;
    printf("NX721J METAL mount route=%s target=%s\n",route?"extensions-union":"bundle",target);
	struct mount_args breq = {
		.type = off,
		.path = off + 0x40,
		.flags = MNT_RDONLY | MNT_UNION,
		.data = off + 0x100,
	};
	res = 0;
	if ((err = copyout(fs_type, breq.type, sizeof(fs_type))) ||
	    (err = copyout(target, breq.path, strlen(target)+1)) ||
	    (err = copyout(source, breq.data, strlen(source)+1))) {
        if (sibling) vnode_put(sibling);
		zorn_metal_mount_status = 4000 + err;
		goto out;
	}
	zorn_bindfs_inherit_devvp = 1;
	err = mount(p, &breq, &res);
	zorn_bindfs_inherit_devvp = 0;
	if (err) {
        if (sibling) vnode_put(sibling);
		zorn_metal_mount_status = 4500 + err;
		goto out;
	}

    if (sibling) {
        vnode_t after=NULLVP;
        err=vnode_lookup(sibling_path,0,&after,ctx);
        if (!err && after!=sibling) err=EIO;
        if (after) vnode_put(after);
        vnode_put(sibling);
        if (err) { zorn_metal_mount_status=4800+err; goto out; }
    }
    // Read back every embedded asset through its final public path. Route 3
    // has no Turnip library; a legacy nonempty Turnip payload is still checked.
    err = nx26_metal_check_file(p,ctx,"/System/Library/Extensions/NativeAdrenoMetal.bundle/NativeAdrenoMetal",
        zorn_metal_plugin_start,plugin_len);
    if (!err) err=nx26_metal_check_file(p,ctx,"/System/Library/Extensions/NativeAdrenoMetal.bundle/Info.plist",
        zorn_metal_plist_start,plist_len);
    if (!err) err=nx26_metal_check_file(p,ctx,"/System/Library/Extensions/NativeAdrenoMetal.bundle/_CodeSignature/CodeResources",
        zorn_metal_coderes_start,coderes_len);
    if (!err) err=nx26_metal_check_file(p,ctx,"/System/Library/Extensions/NativeAdrenoMetal.bundle/gpu-build.json",
        zorn_metal_buildjson_start,buildjson_len);
    if (!err && nx26_metal_needs_turnip(turnip_len))
        err=nx26_metal_check_file(p,ctx,"/System/Library/Extensions/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib",
            zorn_metal_turnip_start,turnip_len);
#ifdef ZORN_POSTER_INIT
    if (!err && zorn_poster_dylib_end > zorn_poster_dylib_start)
        err=nx26_metal_check_file(p,ctx,"/System/Library/Extensions/NativeAdrenoMetal.bundle/libzornposter26.dylib",
            zorn_poster_dylib_start,(size_t)(zorn_poster_dylib_end-zorn_poster_dylib_start));
#endif
    zorn_metal_mount_status=err?5000+err:0;
    printf("NX721J METAL asset-readback=%d native-bytes=%zu\n",err,plugin_len);

out:
	printf("K80 metal overlay status=%d plugin=%zu turnip=%zu mg=%d/%d\n",
	    zorn_metal_mount_status, plugin_len, turnip_len, mg1, mg2);
#ifdef ZORN_METAL_LOG_WIFI
	{
		extern void zorn_wifi_log_push(const char *line);
		char mmsg[128];
		snprintf(mmsg, sizeof(mmsg), "metal overlay status=%d plugin=%zu turnip=%zu mg=%d/%d",
		    zorn_metal_mount_status, plugin_len, turnip_len, mg1, mg2);
		zorn_wifi_log_push(mmsg);
	}
#endif
	mach_vm_deallocate_kernel(map, scratch, PAGE_SIZE);
}
