// BSD activity of PID 1 only. No userspace memory access or paths.
extern void nx6_emit(unsigned,int,uint64_t,uint64_t);
static unsigned nx6Calls, nx6Errors, nx6Spawn, nx6ExecSeen;
static void nx6_sys(unsigned code, int error, int returning)
{
    if (!returning) {
        unsigned n=__atomic_add_fetch(&nx6Calls,1u,__ATOMIC_RELAXED);
        if (n==1 || !(n&4095u)) nx6_emit(0x103,0,n,code);
        if (code==SYS_execve) __atomic_store_n(&nx6ExecSeen,1u,__ATOMIC_RELEASE);
    }
    if (returning && error && __atomic_add_fetch(&nx6Errors,1u,__ATOMIC_RELAXED)<=96)
        nx6_emit(0x104,error,code,__atomic_load_n(&nx6Calls,__ATOMIC_RELAXED));
    if (code==SYS_posix_spawn && __atomic_add_fetch(&nx6Spawn,1u,__ATOMIC_RELAXED)<=512)
        nx6_emit(returning?0x107:0x106,error,code,0);
    if (code==SYS_mount || code==SYS_fork || code==SYS_execve || code==SYS_exit ||
        (code==SYS_wait4 && !__atomic_load_n(&nx6ExecSeen,__ATOMIC_ACQUIRE)))
        nx6_emit(returning?0x109:0x108,error,code,0);
}
