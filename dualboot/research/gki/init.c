// SPDX-License-Identifier: MIT
// PID 1 in a diskless test VM. No Android userspace or physical devices.
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <unistd.h>

static char cfg[65536], cmd[8192];

static int get_file(const char *name, char *data, size_t cap)
{
	int fd = open(name, O_RDONLY | O_CLOEXEC);
	ssize_t n;
	size_t used = 0;

	if (fd == -1)
		return 0;
	while (used < cap - 1 && (n = read(fd, data + used, cap - 1 - used)) > 0)
		used += n;
	close(fd);
	data[used] = 0;
	return used < cap - 1 && n == 0;
}

static int contains(const char *data, const char *token)
{
	const char *found = strstr(data, token);

	return found && !strstr(found + strlen(token), token);
}

int main(void)
{
	if (getpid() != 1)
		return 1;
	if (mount("proc", "/proc", "proc", MS_NODEV | MS_NOEXEC | MS_NOSUID, NULL) ||
	    !get_file("/proc/bootconfig", cfg, sizeof(cfg)) ||
	    !get_file("/proc/cmdline", cmd, sizeof(cmd))) {
		dprintf(1, "MUYU-LAB read failed\n");
	} else {
		dprintf(1, "MUYU-LAB cfgA=%d cfgB=%d cmdA=%d cmdB=%d normal=%d vendor=%d\n",
			contains(cfg, "androidboot.slot_suffix = \"_a\"\n"),
			contains(cfg, "androidboot.slot_suffix = \"_b\"\n"),
			contains(cmd, "androidboot.slot_suffix=_a"),
			contains(cmd, "androidboot.slot_suffix=_b"),
			contains(cfg, "androidboot.force_normal_boot = \"1\"\n"),
			access("/lab-vendor", F_OK) == 0);
	}
	for (;;)
		pause();
}
