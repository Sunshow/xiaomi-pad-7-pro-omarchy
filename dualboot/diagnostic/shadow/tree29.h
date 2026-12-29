/* SPDX-License-Identifier: GPL-2.0-only */
/* Original validated tree. Count declared banks and reservations, never
 * follow reg entries. Report an incomplete walk separately from no hits. */
static u64 mw_read64(const u8 *p)
{
    u64 v = 0;
    for (unsigned int i = 0; i < 8; ++i)
        v = (v << 8) | p[i];
    return v;
}

static int mw_cells(const void *tree, int node)
{
    int n;
    const fdt32_t *v = fdt_getprop(tree, node, "#address-cells", &n);
    if (!v || n != 4 || fdt32_to_cpu(*v) != 2)
        return 0;
    v = fdt_getprop(tree, node, "#size-cells", &n);
    return v && n == 4 && fdt32_to_cpu(*v) == 2;
}

static void mw_tree(const void *tree, int chosen, u64 *a)
{
    u32 rows = 0, fixed = 0, dynamic = 0, zeros = 0, flags = 0;
    u32 memory = 0, covered = 0, excluded = 0, unused = 0, nodes = 0;
    u64 bytes = 0, wanted = 0;
    int node, n;
    const u8 *p;

    p = fdt_getprop(tree, chosen, "linux,initrd-start", &n);
    if (p && n == 8 && mw_read64(p) == a[3])
        flags |= 1;
    p = fdt_getprop(tree, chosen, "linux,initrd-end", &n);
    if (p && n == 8 && mw_read64(p) == a[3] + a[4])
        flags |= 2;
    if (fdt_getprop(tree, chosen, "linux,usable-memory-range", &n))
        flags |= 4;
    if (fdt_getprop(tree, chosen, "linux,uefi-system-table", &n))
        flags |= 8;
    for (int pass = 0; pass < 2; ++pass) {
        int parent = pass ? fdt_path_offset(tree, "/reserved-memory") : 0;
        if (parent < 0 || !mw_cells(tree, parent))
            goto done;
        fdt_for_each_subnode(node, tree, parent) {
            if (++nodes > 512)
                goto done;
            if (!pass) {
                p = fdt_getprop(tree, node, "device_type", &n);
                if (!p || n != 7 || !rd_eq(p, "memory", 7))
                    continue;
            }
            p = fdt_getprop(tree, node, "status", &n);
            if (p && !((n == 5 && rd_eq(p, "okay", 5)) ||
                       (n == 3 && rd_eq(p, "ok", 3))))
                continue;
            p = fdt_getprop(tree, node, "reg", &n);
            if (!p && pass && n == -FDT_ERR_NOTFOUND) {
                p = fdt_getprop(tree, node, "size", &n);
                if (!p || n != 8 || mw_read64(p) > U64_MAX - wanted) {
                    flags |= 16;
                    continue;
                }
                wanted += mw_read64(p);
                ++dynamic;
                continue;
            }
            if (!p || n <= 0 || n % 16 || n > 4096)
                goto done;
            for (int i = 0; i < n; i += 16) {
                u64 base = mw_read64(p + i), len = mw_read64(p + i + 8);
                if (!len) {
                    ++zeros;
                    continue;
                }
                if (len > U64_MAX - base || rows + fixed >= 1024)
                    goto done;
                if (pass) {
                    ++fixed;
                    excluded |= mw_intersect(base, base + len, &unused);
                } else {
                    if (len > U64_MAX - bytes)
                        goto done;
                    ++rows;
                    bytes += len;
                    memory |= mw_intersect(base, base + len, &covered);
                }
            }
        }
        if (node != -FDT_ERR_NOTFOUND)
            goto done;
        flags |= (32U << pass);
    }
done:
    a[252] = flags | ((u64)memory << 8) | ((u64)covered << 12) | ((u64)excluded << 16);
    a[253] = rows | ((u64)fixed << 16) | ((u64)dynamic << 32) | ((u64)zeros << 48);
    a[254] = bytes;
    a[255] = wanted;
}
