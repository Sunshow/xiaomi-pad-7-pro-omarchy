/* SPDX-License-Identifier: MIT */
/* Private scratch and synthetic tests only. A strict subset of XBC, never
 * a replacement for the kernel parser. No strings are returned to a log. */
#ifndef MUYU_COPY_RECORD_H
#define MUYU_COPY_RECORD_H
#define MC_CFG 865U
#define MC_TOTAL (MC_CFG + 20U)
enum mc_status {
    MC_OK, MC_SPAN, MC_TRAILER, MC_SUM, MC_SYNTAX, MC_DUPLICATE,
    MC_SLOT, MC_MODE, MC_INPUT, MC_FIELDS, MC_DIFF
};

static int mc_equal(const unsigned char *a, const unsigned char *b, unsigned n)
{
    for (unsigned i = 0; i < n; ++i)
        if (a[i] != b[i])
            return 0;
    return 1;
}

static int mc_separate(unsigned long long a, unsigned na, unsigned long long b, unsigned nb)
{
    if (!a || !b || !na || !nb || a > ~0ULL - na || b > ~0ULL - nb)
        return 0;
    return a + na <= b || b + nb <= a;
}

static unsigned mc_read(const unsigned char *p)
{
    return p[0] | (unsigned)p[1] << 8 | (unsigned)p[2] << 16 | (unsigned)p[3] << 24;
}

static unsigned mc_sum(const unsigned char *p)
{
    unsigned sum = 0;
    for (unsigned i = 0; i < MC_CFG; ++i)
        sum += p[i];
    return sum;
}

static int mc_space(unsigned char x)
{
    return x == ' ' || x == '\t';
}

static int mc_name(unsigned char x)
{
    return (x >= 'a' && x <= 'z') || (x >= 'A' && x <= 'Z') ||
           (x >= '0' && x <= '9') || x == '_' || x == '-';
}

/* Value-free diagnostic class for the first duplicate key. Codes are local to
 * the reviewed Android boot fields. Unknown names use 15. No key bytes or
 * values are returned. */
static unsigned mc_key_class(const unsigned char *p, unsigned n)
{
#define MC_CLASS(name, code) if (n == sizeof(name)-1 && mc_equal(p, (const unsigned char *)(name), sizeof(name)-1)) return code
    MC_CLASS("slot_suffix", 1);
    MC_CLASS("force_normal_boot", 2);
    MC_CLASS("mode", 3);
    MC_CLASS("recovery", 4);
    MC_CLASS("bootmode", 5);
    MC_CLASS("android_dt_dir", 6);
    MC_CLASS("fstab_suffix", 7);
    MC_CLASS("hardware", 8);
    MC_CLASS("bootdevice", 9);
    MC_CLASS("boot_devices", 10);
    MC_CLASS("boot_device", 11);
    MC_CLASS("super_partition", 12);
    MC_CLASS("force_recovery", 13);
#undef MC_CLASS
    return 15;
}

/* Bits 0..3 and 4..7 are key classes, bits 8..13 and 14..19 are
 * zero-based ordinals, and bits 20..21 encode exact/left-parent/right-parent. */
static unsigned mc_duplicate_detail(unsigned left, unsigned right,
                                    unsigned left_index, unsigned right_index,
                                    unsigned relation)
{
    return (left & 15U) | ((right & 15U) << 4) |
           ((left_index & 63U) << 8) | ((right_index & 63U) << 14) |
           ((relation & 3U) << 20);
}

/* Only complete, flat androidboot.* assignments. Check duplicates for all
 * names, including other fields. Require exactly one plain slot leaf. */
static unsigned mc_scan_detail(const unsigned char *p, unsigned n, unsigned char slot, unsigned *pos, unsigned *detail)
{
    unsigned short starts[48], sizes[48];
    unsigned at = 0, count = 0, fields = 0;
    const unsigned char prefix[] = "androidboot.";
    *pos = 0;
    if (detail) *detail = 0;
    if (!p || n != MC_TOTAL)
        return MC_SPAN;
    if (mc_read(p + MC_CFG) != MC_CFG ||
        !mc_equal(p + MC_CFG + 8, (const unsigned char *)"#BOOTCONFIG\n", 12))
        return MC_TRAILER;
    if (mc_read(p + MC_CFG + 4) != mc_sum(p))
        return MC_SUM;
    while (at < MC_CFG) {
        unsigned k, kn, v, vn;
        unsigned char quote = 0;
        while (at < MC_CFG && (mc_space(p[at]) || p[at] == '\n'))
            ++at;
        if (at == MC_CFG)
            break;
        if (MC_CFG - at <= sizeof(prefix) - 1 ||
            !mc_equal(p + at, prefix, sizeof(prefix) - 1) || count == 48)
            return MC_SYNTAX;
        k = at += sizeof(prefix) - 1;
        while (at < MC_CFG && (mc_name(p[at]) || p[at] == '.')) {
            if (p[at] == '.' && (at == k || p[at - 1] == '.'))
                return MC_SYNTAX;
            ++at;
        }
        kn = at - k;
        if (!kn || p[at - 1] == '.')
            return MC_SYNTAX;
        for (unsigned i = 0; i < count; ++i) {
            unsigned len = sizes[i] < kn ? sizes[i] : kn;
            if (mc_equal(p + starts[i], p + k, len) &&
                (sizes[i] == kn || (kn > len ? p[k + len] : p[starts[i] + len]) == '.')) {
                unsigned relation = sizes[i] == kn ? 1U : (sizes[i] < kn ? 2U : 3U);
                if (detail)
                    *detail = mc_duplicate_detail(mc_key_class(p + starts[i], sizes[i]),
                                                  mc_key_class(p + k, kn), i, count, relation);
                return MC_DUPLICATE;
            }
        }
        starts[count] = k;
        sizes[count++] = kn;
        while (at < MC_CFG && mc_space(p[at]))
            ++at;
        if (at == MC_CFG || p[at++] != '=')
            return MC_SYNTAX;
        while (at < MC_CFG && mc_space(p[at]))
            ++at;
        if (at < MC_CFG && (p[at] == '\'' || p[at] == '"'))
            quote = p[at++];
        v = at;
        while (at < MC_CFG && (mc_name(p[at]) || p[at] == '.' ||
               p[at] == '/' || p[at] == ':' || p[at] == '@'))
            ++at;
        vn = at - v;
        if (!vn || (quote && (at == MC_CFG || p[at++] != quote)))
            return MC_SYNTAX;
        while (at < MC_CFG && mc_space(p[at]))
            ++at;
        if (at < MC_CFG && p[at++] != '\n')
            return MC_SYNTAX;
#define MC_MATCH(start, size, literal) ((size) == sizeof(literal)-1 && \
        mc_equal(p + (start), (const unsigned char *)(literal), sizeof(literal)-1))
#define MC_KEY(x) MC_MATCH(k, kn, x)
#define MC_VAL(x) MC_MATCH(v, vn, x)
        if (MC_KEY("slot_suffix")) {
            if (vn != 2 || p[v] != '_' || p[v+1] != slot)
                return MC_SLOT;
            *pos = v + 1;
            fields |= 1;
        } else if (MC_KEY("force_normal_boot")) {
            if (!MC_VAL("0"))
                return MC_MODE;
            fields |= 2;
        } else if (MC_KEY("hardware")) {
            if (!MC_VAL("qcom"))
                return MC_INPUT;
            fields |= 4;
        } else if (MC_KEY("boot_devices")) {
            fields |= 8;
        } else if (MC_KEY("bootdevice")) {
            fields |= 16;
        } else if (MC_KEY("mode") || MC_KEY("recovery") || MC_KEY("bootmode")) {
            return MC_MODE;
        } else if (MC_KEY("slot") || MC_KEY("android_dt_dir") || MC_KEY("fstab_suffix") ||
                   MC_KEY("boot_device") || MC_KEY("super_partition") || MC_KEY("force_recovery")) {
            return MC_INPUT;
        }
#undef MC_VAL
#undef MC_KEY
#undef MC_MATCH
    }
    return fields == 31 ? MC_OK : MC_FIELDS;
}

static unsigned mc_scan(const unsigned char *p, unsigned n, unsigned char slot, unsigned *pos)
{
    return mc_scan_detail(p, n, slot, pos, 0);
}

/* Only modify the caller's distinct scratch copy. Compare every byte,
 * including multi-byte borrows in the little-endian additive sum. */
static unsigned mc_trial_detail(const unsigned char *p, unsigned n, unsigned char *q,
                                unsigned capacity, unsigned *detail)
{
    unsigned pos, next, sum, rc;
    if (n != MC_TOTAL || capacity != n ||
        !mc_separate((unsigned long long)p, n, (unsigned long long)q, capacity))
        return MC_SPAN;
    rc = mc_scan_detail(p, n, 'b', &pos, detail);
    if (rc)
        return rc;
    for (unsigned i = 0; i < n; ++i)
        q[i] = p[i];
    q[pos] = 'a';
    sum = mc_sum(q);
    for (unsigned i = 0; i < 4; ++i)
        q[MC_CFG + 4 + i] = (unsigned char)(sum >> (8 * i));
    if (mc_scan(q, n, 'a', &next) || pos != next || sum + 1 != mc_read(p + MC_CFG + 4))
        return MC_DIFF;
    for (unsigned i = 0; i < n; ++i)
        if (i != pos && (i < MC_CFG + 4 || i >= MC_CFG + 8) && p[i] != q[i])
            return MC_DIFF;
    return MC_OK;
}
#endif

static unsigned mc_trial(const unsigned char *p, unsigned n, unsigned char *q, unsigned capacity)
{
    return mc_trial_detail(p, n, q, capacity, 0);
}
