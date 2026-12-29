/* SPDX-License-Identifier: GPL-2.0-only */
/* Independent read-only experiment. Include after summary.h and record_m28.h.
 * Linux and a bounded line reader must agree on every complete key and value.
 * No caller can use this observer to select a boot target. */
#ifndef MUYU_XBC_VIEW_H
#define MUYU_XBC_VIEW_H

struct mv_report {
    unsigned tail, rows, parents, children, original, candidate, status;
};

enum mv_status {
    MV_OK, MV_BUFFER, MV_LAYOUT, MV_INTERIOR, MV_XBC, MV_STRING,
    MV_NAME, MV_VALUE, MV_SOURCE, MV_MISSING, MV_DIFFERENCE, MV_PARENT
};

static unsigned __init mv_zero_tail(const unsigned char *p, struct mv_report *r)
{
    unsigned n = MC_CFG;
    while (n && !p[n - 1])
        --n;
    r->tail = MC_CFG - n;
    for (unsigned i = 0; i < n; ++i)
        if (!p[i])
            return MV_INTERIOR;
    return n ? MV_OK : MV_STRING;
}

/* Count all value-bearing parents. XBC can store both a value and subkeys.
 * A parent and a child are distinct paths. Their values must both match. */
static unsigned __init mv_lines(const unsigned char *p, unsigned n, unsigned char slot,
                                unsigned *pos, struct mv_report *r)
{
    struct xbc_node *node;
    const char *val;
    unsigned at = 0, raw = 0, fields = 0;
    const char prefix[] = "androidboot.";
    char key[128];

    xbc_for_each_key_value(node, val) {
        int len = xbc_node_compose_key(node, key, sizeof(key));
        if (len <= (int)sizeof(prefix) - 1 || len >= (int)sizeof(key) ||
            strncmp(key, prefix, sizeof(prefix) - 1))
            return MV_NAME;
        if (++r->rows > 48 || !*val || xbc_node_is_array(xbc_node_get_child(node)))
            return MV_VALUE;
        if (xbc_node_get_subkey(node)) {
            const char *part = key + sizeof(prefix) - 1;
            r->parents |= 1U << mc_key_class((const unsigned char *)part, strlen(part));
        }
        if (!strcmp(key, "androidboot.hardware.sku"))
            r->children |= 1;
        else if (!strcmp(key, "androidboot.hardware.revision"))
            r->children |= 2;
        else if (!strncmp(key, "androidboot.hardware.", sizeof("androidboot.hardware.") - 1))
            r->children |= 4;
    }
    /* Diagnostic only. Storage, slot and mode key hierarchies remain excluded. */
    if ((r->parents & ~(1U << 8)) ||
        ((r->children & 4) && !(r->parents & (1U << 8))))
        return MV_PARENT;

    while (at < n) {
        unsigned start, len, value, size;
        unsigned char quote = 0;
        struct xbc_node *vnode = NULL;
        const char *part;

        while (at < n && (mc_space(p[at]) || p[at] == '\n'))
            ++at;
        if (at == n)
            break;
        start = at;
        while (at < n && (mc_name(p[at]) || p[at] == '.'))
            ++at;
        len = at - start;
        if (len <= sizeof(prefix) - 1 || len >= sizeof(key) ||
            memcmp(p + start, prefix, sizeof(prefix) - 1))
            return MV_NAME;
        memcpy(key, p + start, len);
        key[len] = 0;
        part = key + sizeof(prefix) - 1;
        if (*part == '.' || key[len - 1] == '.' || strstr(part, ".."))
            return MV_NAME;
        while (at < n && mc_space(p[at]))
            ++at;
        if (at == n || p[at++] != '=')
            return MV_STRING;
        while (at < n && mc_space(p[at]))
            ++at;
        if (at < n && (p[at] == 39 || p[at] == '"'))
            quote = p[at++];
        value = at;
        while (at < n && (mc_name(p[at]) || p[at] == '.' || p[at] == '/' ||
                          p[at] == ':' || p[at] == '@'))
            ++at;
        size = at - value;
        if (!size || (quote && (at == n || p[at++] != quote)))
            return MV_STRING;
        while (at < n && mc_space(p[at]))
            ++at;
        if (at < n && p[at++] != '\n')
            return MV_STRING;

        val = xbc_find_value(key, &vnode);
        if (!val || !vnode || xbc_node_is_array(vnode) ||
            strlen(val) != size || memcmp(val, p + value, size))
            return MV_VALUE;
        ++raw;
        if (!strcmp(part, "slot_suffix")) {
            if (*pos || size != 2 || val[0] != '_' || val[1] != slot)
                return MV_SOURCE;
            *pos = value + 1;
            fields |= 1;
        } else if (!strcmp(part, "force_normal_boot")) {
            if (strcmp(val, "0"))
                return MV_SOURCE;
            fields |= 2;
        } else if (!strcmp(part, "hardware")) {
            if (strcmp(val, "qcom"))
                return MV_SOURCE;
            fields |= 4;
        } else if (!strcmp(part, "bootdevice")) {
            fields |= 8;
        } else if (!strcmp(part, "boot_devices")) {
            fields |= 16;
        } else if (strcmp(part, "hardware.sku") && strcmp(part, "hardware.revision")) {
            if (!strncmp(part, "hardware.", sizeof("hardware.") - 1)) {
                const char *leaf = part + sizeof("hardware.") - 1;

                if (!(r->parents & (1U << 8)) || !*leaf || strchr(leaf, '.'))
                    return MV_PARENT;
                continue;
            }
            static const char * const reserved[] = {
                "slot", "slot_suffix", "force_normal_boot", "mode", "recovery",
                "bootmode", "android_dt_dir", "fstab_suffix", "bootdevice",
                "boot_devices", "boot_device", "super_partition", "force_recovery",
                "skip_initramfs"
            };
            for (unsigned i = 0; i < sizeof(reserved) / sizeof(*reserved); ++i) {
                unsigned m = strlen(reserved[i]);
                if (!strncmp(part, reserved[i], m) && (!part[m] || part[m] == '.'))
                    return MV_SOURCE;
            }
        }
    }
    return fields == 31 && raw == r->rows ? MV_OK : MV_MISSING;
}

static unsigned __init mv_parse(const unsigned char *p, unsigned char slot,
                                unsigned *pos, struct mv_report *r)
{
    unsigned ret = mv_zero_tail(p, r);
    if (ret)
        return ret;
    if (xbc_init((const char *)p, MC_CFG, NULL, NULL) <= 0)
        return MV_XBC;
    ret = mv_lines(p, MC_CFG - r->tail, slot, pos, r);
    xbc_exit();
    return ret;
}

/* Scratch only. The original record remains untouched. The caller clears
 * scratch again before logging. The result contains no bytes from either key. */
static unsigned __init mv_compare(const unsigned char *p, unsigned n,
                                  unsigned char *q, unsigned capacity,
                                  struct mv_report *r)
{
    struct mv_report after = {0};
    unsigned pos = 0, next = 0, sum, ret;

    if (n != MC_TOTAL || capacity != MC_TOTAL ||
        !mc_separate((unsigned long long)p, n, (unsigned long long)q, capacity))
        return MV_BUFFER;
    if (mc_read(p + MC_CFG) != MC_CFG || mc_read(p + MC_CFG + 4) != mc_sum(p) ||
        memcmp(p + MC_CFG + 8, "#BOOTCONFIG\n", 12))
        return MV_LAYOUT;
    r->original = muyu_summary((const char *)p, MC_CFG);
    ret = mv_parse(p, 'b', &pos, r);
    if (ret)
        return ret;
    if (r->original != 0x19a11 || !pos || p[pos] != 'b')
        return MV_SOURCE;
    memcpy(q, p, n);
    q[pos] = 'a';
    sum = mc_sum(q);
    for (unsigned i = 0; i < 4; ++i)
        q[MC_CFG + 4 + i] = (unsigned char)(sum >> (8 * i));
    for (unsigned i = 0; i < n; ++i)
        if (i != pos && (i < MC_CFG + 4 || i >= MC_CFG + 8) && q[i] != p[i])
            return MV_DIFFERENCE;
    if (mc_read(q + MC_CFG + 4) != sum || sum + 1 != mc_read(p + MC_CFG + 4) ||
        mv_parse(q, 'a', &next, &after) || next != pos || after.tail != r->tail ||
        after.rows != r->rows || after.parents != r->parents || after.children != r->children)
        return MV_DIFFERENCE;
    r->candidate = muyu_summary((const char *)q, MC_CFG);
    return r->candidate == 0x19a09 ? MV_OK : MV_DIFFERENCE;
}
#endif
