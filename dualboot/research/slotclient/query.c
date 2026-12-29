// SPDX-License-Identifier: MIT
// Component test only, linked against the factory libraries inside the guest.
// Use just the exported query ABI. No HAL registration, slot edits or commands.
extern int dprintf(int, const char *, ...);
extern int getppid(void);
extern int strcmp(const char *, const char *);
extern int __system_property_get(const char *, char *);
extern _Bool init_control(void) __asm__("_Z16bootcontrol_initv");
extern unsigned count(void) __asm__("_Z16get_number_slotsv");
extern unsigned current(void) __asm__("_Z16get_current_slotv");
extern int active(void) __asm__("_Z20get_active_boot_slotv");
extern const char *suffix(unsigned) __asm__("_Z10get_suffixj");
extern int successful(unsigned) __asm__("_Z25is_slot_marked_successfulj");

static int query(int argc, char **argv, char **envp) {
    (void)envp;
    char property[256]={0}, board[256]={0};
    int n=__system_property_get("ro.boot.slot_suffix",property);
    if (argc!=2 || getppid()!=1 ||
        __system_property_get("ro.hardware",board)!=8 || strcmp(board,"muyu-lab") ||
        strcmp(argv[1],property) || n!=(property[0]?2:0)) return 91;
    dprintf(1,"CLIENT prop=%s\n",n?property:"none");
    int ok=init_control();
    dprintf(1,"CLIENT init=%d\n",ok);
    if (ok!=1) return 92;
    unsigned slots=count();
    dprintf(1,"CLIENT slots=%u\n",slots);
    if (slots!=2) return 93;
    const char *a=suffix(0), *b=suffix(1);
    if (!a || !b || strcmp(a,"_a") || strcmp(b,"_b")) return 94;
    unsigned now=current();
    int target=active();
    int sa=successful(0);
    int sb=successful(1);
    dprintf(1,"CLIENT suffix=%s,%s current=%u active=%d success=%d,%d\n",
            a,b,now,target,sa,sb);
    return 0;
}

// Bionic dynamic entry contract. This C executable has no constructors.
extern void __libc_init(void *, void *, int (*)(int,char **,char **), const void *)
    __attribute__((noreturn));
__attribute__((used)) static void start_client(void *args) {
    static const unsigned long empty[16]={0};
    __libc_init(args,0,query,empty);
}
__asm__(".text\n.global _start\n.type _start,%function\n_start:\n"
        "bti j\nmov x29,#0\nmov x30,#0\nmov x0,sp\nb start_client\n"
        ".size _start, .-_start\n");
