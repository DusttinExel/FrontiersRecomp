import sys
p = sys.argv[1]
s = open(p).read()
mark = '    if (!shadow && !sonic) {\n        LOG("[render] no verified'
add = '''    if (!shadow && !sonic && !strcmp(main->build_id, "432d4198d8c563c5e5c2f669410ea643")) {
        /* Frontiers, EXPERIMENTAL: candidate (width, height) instruction pairs; DM_SF_MASK picks which (bit per row) */
        static const uint32_t site[6][2] = {{0x1b09cc,0x1b09d8},{0x2402e8,0x2402ec},{0x123ee28,0x123ee2c},
                                            {0x1288314,0x1288318},{0x1522900,0x152290c},{0x15f2c24,0x15f2c28}};
        static int done; if (done) return; done = 1;
        const char *e = getenv("DM_SF_MASK"); unsigned mask = e ? (unsigned)strtoul(e, 0, 0) : 0x3f, n = 0;
        game_code_word w[12] = {0};
        for (unsigned i = 0; i < 6; i++) {
            if (!(mask >> i & 1)) continue;
            for (unsigned h = 0; h < 2; h++) {
                uint32_t old; memcpy(&old, main->base + site[i][h], 4);
                w[n].m = main; w[n].off = site[i][h]; w[n].was[0] = old;
                w[n].want = (old & ~(0xffffu << 5)) | ((uint32_t)(h ? height : width) << 5); n++;
            }
        }
        if (game_code_apply_words(w, n, height)) LOG("[render] Frontiers test patch %dx%d mask 0x%x", width, height, mask);
        return;
    }
'''
assert s.count(mark) == 1
open(p, 'w').write(s.replace(mark, add + mark))
print('ok')
