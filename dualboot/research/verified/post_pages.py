# SPDX-License-Identifier: MIT
# Product prefix through the end of its startup files (aligned to 512 pages).
# Exclude all previously included product pages.
POST = {'product': [(1024, 3270), (3273, 16062), (16102, 16103), (16224, 16225), (16237, 16248),
             (16328, 16334), (16339, 16525), (16541, 16896)]}

def post_pages(entry,k):
    return {i for a,b in POST.get(k,()) for i in range(a,b)}
