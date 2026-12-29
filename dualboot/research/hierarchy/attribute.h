/* SPDX-License-Identifier: GPL-2.0-only */
/* Numeric observations only. Does not install or forward boot parameters. */
struct mx_result {
    unsigned status, seen, nested, matched, arrays, rows, alias;
    unsigned long long kinds;
};

/* Bit numbers 1..13 match mc_key_class. Class 0 is the legacy slot name.
 * A descendant is reported separately from an exact match. */
static unsigned __init mx_index(const char *name, unsigned *nested)
{
    const char *dot = strchr(name, '.');
    unsigned n = dot ? (unsigned)(dot - name) : strlen(name);
    *nested = !!dot;
    if (n == 4 && !memcmp(name, "slot", 4))
        return 0;
    if (n == 14 && !memcmp(name, "skip_initramfs", 14))
        return 14;
    return mc_key_class((const unsigned char *)name, n);
}

/* Literal classes only for these specific boot control keys. In particular,
 * never classify arbitrary device properties, identities or SKU values. */
static unsigned __init mx_kind(const char *value)
{
    static const char *const known[] = {
        "0", "1", "_a", "_b", "a", "b", "normal", "recovery",
        "charger", "qcom", "super", "default", "ufs", "true", "false"
    };
    for (unsigned i = 0; i < sizeof(known) / sizeof(*known); ++i)
        if (!strcmp(value, known[i]))
            return i + 1;
    return 0;
}

/* Independent sandbox projection. These exact labels are tested as ordinary
 * scalars, never as authorization. The strict #M29 result is always retained. */
static int __init mx_literal(const char *name, const char *val)
{
    return (!strcmp(name, "super_partition") && !strcmp(val, "super")) ||
           (!strcmp(name, "bootmode") && !strcmp(val, "normal")) ||
           (!strcmp(name, "fstab_suffix") &&
            (!strcmp(val, "default") || !strcmp(val, "ufs"))) ||
           (!strcmp(name, "force_recovery") && !strcmp(val, "0")) ||
           (!strcmp(name, "recovery") && !strcmp(val, "0"));
}

static void __init mx_survey(const unsigned char *src, struct mx_result *r)
{
    struct xbc_node *node;
    const char *val;
    char key[128];

    r->status = 1;
    if (xbc_init((const char *)src, MC_CFG, NULL, NULL) <= 0)
        return;
    r->status = 0;
    xbc_for_each_key_value(node, val) {
        unsigned nested, id, bit;
        const char *name;
        int n = xbc_node_compose_key(node, key, sizeof(key));
        if (n <= 0 || n >= (int)sizeof(key) || ++r->rows > 48) {
            r->status |= 2;
            break;
        }
        if (strncmp(key, "androidboot.", 12)) {
            r->status |= 4;
            continue;
        }
        name = key + 12;
        id = mx_index(name, &nested);
        if (id >= 15)
            continue;
        bit = 1U << id;
        if (nested) {
            r->nested |= bit;
            continue;
        }
        r->seen |= bit;
        if (!*val || xbc_node_is_array(xbc_node_get_child(node))) {
            r->arrays |= bit;
            continue;
        }
        unsigned kind = mx_kind(val);
        r->kinds |= (unsigned long long)kind << (4 * id);
        if (mx_literal(name, val))
            r->matched |= bit;
        if (id == 9 || id == 10 || id == 11) {
            unsigned i = id - 9;
            if (strstr(val, "1d84000.ufshc"))
                r->alias |= 1U << i;
            if (strstr(val, "_a") || strstr(val, "_b"))
                r->alias |= 1U << (i + 4);
        }
    }
    xbc_exit();
}
