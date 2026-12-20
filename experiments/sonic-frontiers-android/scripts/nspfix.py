import re, sys
p = sys.argv[1]; s = open(p).read()
def rep(a, b, n=1):
    global s
    assert s.count(a) == n, (a[:60], s.count(a)); s = s.replace(a, b)
rep('#define TITLE_SONIC  0x01005EA01C0FC001ULL\n',
    '#define TITLE_SONIC  0x01005EA01C0FC001ULL\n#define TITLE_FRONTIERS 0x01004AD014BF0000ULL   // Sonic Frontiers (Switch): ONE Program NCA, ExeFS = main + sdk\n')
rep('    static const char *const mods[3] = {"main", "subsdk0", "sdk"};\n    for (int mi = 0; mi < 3; mi++) {\n',
    '    static const char *const mods_sxsg[3] = {"main", "subsdk0", "sdk"};\n    static const char *const mods_sf[2] = {"main", "sdk"};\n'
    '    const int is_sf = rd64(prog->hdr + 0x210) == TITLE_FRONTIERS;\n'
    '    const char *const *mods = is_sf ? mods_sf : mods_sxsg;\n    const int nmods = is_sf ? 2 : 3;\n    for (int mi = 0; mi < nmods; mi++) {\n')
rep('int pidx = (tid == TITLE_SHADOW) ? 0 : (tid == TITLE_SONIC) ? 1 : -1;',
    'int pidx = (tid == TITLE_SHADOW || tid == TITLE_FRONTIERS) ? 0 : (tid == TITLE_SONIC) ? 1 : -1;')
rep('    if (!progs[0].found || !progs[1].found) {\n',
    '    const int sf_mode = progs[0].found && rd64(progs[0].hdr + 0x210) == TITLE_FRONTIERS;\n    if (!progs[0].found || (!sf_mode && !progs[1].found)) {\n')
rep('"Missing Sonic X Shadow Generations Program NCA(s) in NSP/XCI (%s%s%s).",',
    '"Missing Sonic Frontiers or Sonic X Shadow Generations Program NCA(s) in NSP/XCI (%s%s%s).",')
rep('    for (int p = 0; p < 2; p++) {\n        if (decrypt_nca_ctr_key(',
    '    for (int p = 0; p < (sf_mode ? 1 : 2); p++) {\n        if (decrypt_nca_ctr_key(')
rep('    snprintf(pdir, sizeof(pdir), "%s/program1/mods", out_dir);\n    if (extract_program_exefs(nsp_fd, &progs[1], &sxmp, pdir, err_buf, err_cap) != 0) {',
    '    snprintf(pdir, sizeof(pdir), "%s/program1/mods", out_dir);\n    if (!sf_mode && extract_program_exefs(nsp_fd, &progs[1], &sxmp, pdir, err_buf, err_cap) != 0) {')
rep('    snprintf(pdir, sizeof(pdir), "%s/program1/RomFS", out_dir);\n    if (extract_program_romfs(',
    '    snprintf(pdir, sizeof(pdir), "%s/program1/RomFS", out_dir);\n    if (!sf_mode && extract_program_romfs(')
open(p, 'w').write(s); print('ok')
