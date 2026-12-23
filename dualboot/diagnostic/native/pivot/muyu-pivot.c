/* SPDX-License-Identifier: MIT
 * Experimental PID 1 for the muyu 7.4 initramfs with rootfs on nullfs.
 * Run after mounting the real root and moving run, sys, proc and dev.
 * Match init/do_mounts.c. Never walk or unlink the old firmware tree.
 */
#include <nolibc.h>

#ifndef MNT_DETACH
#define MNT_DETACH 2
#endif

static int stop(const char *step)
{
    int error = errno;
    fprintf(stderr, "[muyu-pivot] %s failed, errno %d\n", step, error);
    return 1;
}

int main(int argc, char **argv, char **envp)
{
    char *const init_argv[] = { "/sbin/init", NULL };

    if (getpid() != 1 || argc != 1 || !argv[0])
        return 2;
    if (chdir("/mnt/newroot") < 0)
        return stop("chdir newroot");
    if (pivot_root(".", ".") < 0)
        return stop("pivot_root");
    /* The old root now sits on top of the new one at the current dot. */
    if (umount2(".", MNT_DETACH) < 0)
        return stop("detach old root");
    if (chdir("/") < 0)
        return stop("chdir /");
    execve(init_argv[0], init_argv, envp);
    return stop("exec /sbin/init");
}
