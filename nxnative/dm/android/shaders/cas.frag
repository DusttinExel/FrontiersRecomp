#version 450
precision mediump int;
precision highp float;
layout(constant_id = 0) const int FSR_MODE = 0;
layout(set = 0, binding = 0) uniform sampler2D u_tex;
layout(push_constant) uniform PC {
    vec4 dst_ndc;
    vec4 uv_rect;
    vec4 src_params;
    vec4 uv_clamp;
    vec4 fsr_params; // x = sharp/mode-strength, y = mode, z = rot
} pc;
layout(location = 0) in highp vec2 v_uv;
layout(location = 0) out mediump vec4 o_col;

mediump vec3 sample_src(highp vec2 uv) {
    return texture(u_tex, clamp(uv, pc.uv_clamp.xy, pc.uv_clamp.zw)).rgb;
}

mediump float fsr_luma(mediump vec3 c) {
    return c.g * 0.5 + (c.r + c.b) * 0.25;
}

// True 5-tap RCAS operating at 1-texel spacing of u_tex (which is 1 screen px in FSR 1.0 Pass 2).
mediump vec3 apply_rcas(mediump vec3 e, mediump vec3 b, mediump vec3 d, mediump vec3 f, mediump vec3 h, mediump float sharp) {
    mediump float bL = fsr_luma(b), dL = fsr_luma(d), eL = fsr_luma(e), fL = fsr_luma(f), hL = fsr_luma(h);
    mediump float nz = 0.25 * (bL + dL + fL + hL) - eL;
    mediump float mxL = max(max(bL, dL), max(eL, max(fL, hL)));
    mediump float mnL = min(min(bL, dL), min(eL, min(fL, hL)));
    mediump float nzf = 1.0 - 0.5 * clamp(abs(nz) / max(mxL - mnL, 1e-4), 0.0, 1.0);
    mediump vec3 mn4 = min(min(b, d), min(f, h));
    mediump vec3 mx4 = max(max(b, d), max(f, h));
    mediump vec3 hitMin = min(mn4, e) / max(4.0 * mx4, vec3(1e-4));
    mediump vec3 hitMax = (1.0 - max(mx4, e)) / max(4.0 * (1.0 - mn4), vec3(1e-4));
    mediump float limit = min(min(min(hitMin.r, hitMin.g), hitMin.b), min(min(hitMax.r, hitMax.g), hitMax.b));
    limit = min(limit, 0.1875);
    mediump float w = -limit * sharp * nzf;
    return clamp((e + (b + d + f + h) * w) / (1.0 + 4.0 * w), 0.0, 1.0);
}

void easu_set(inout mediump vec2 dir, inout mediump float len, mediump float w, mediump float lU, mediump float lL, mediump float lC, mediump float lR, mediump float lD) {
    mediump float dirX = lR - lL;
    mediump float lenX = clamp(abs(dirX) / max(max(abs(lR - lC), abs(lC - lL)), 1e-4), 0.0, 1.0);
    lenX *= lenX;
    mediump float dirY = lD - lU;
    mediump float lenY = clamp(abs(dirY) / max(max(abs(lD - lC), abs(lC - lU)), 1e-4), 0.0, 1.0);
    lenY *= lenY;
    dir += vec2(dirX, dirY) * w;
    len += (lenX + lenY) * 0.5 * w;
}

void easu_tap(inout mediump vec3 aC, inout mediump float aW, mediump vec2 off, mediump vec2 f, mediump vec2 dir, mediump vec2 len2, mediump float lob, mediump float clp, mediump vec3 c) {
    mediump vec2 v = off - f;
    mediump vec2 rv = vec2(v.x * dir.x + v.y * dir.y, -v.x * dir.y + v.y * dir.x) * len2;
    mediump float d2 = min(dot(rv, rv), clp);
    mediump float wB = 0.4 * d2 - 1.0;
    mediump float wA = lob * d2 - 1.0;
    wB *= wB;
    wA *= wA;
    wB = (25.0 / 16.0) * wB - (25.0 / 16.0 - 1.0);
    mediump float w = wB * wA;
    aC += c * w;
    aW += w;
}

mediump float sgsr_lanczos2(mediump float x2) {
    mediump float a = 0.4 * x2 - 1.0;
    mediump float b = 0.5 * x2 - 1.0;
    a *= a;
    b *= b;
    return ((25.0 / 16.0) * a - (25.0 / 16.0 - 1.0)) * b;
}

// Single-pass Qualcomm Snapdragon Game Super Resolution (SGSR v1) style spatial upscale + edge sharpen.
mediump vec3 apply_sgsr(highp vec2 uv, mediump float sharp) {
    highp vec2 d = pc.src_params.zw;
    highp vec2 clamped_uv = clamp(uv, pc.uv_clamp.xy, pc.uv_clamp.zw);
    mediump vec3 c = texture(u_tex, clamped_uv).rgb;

    highp vec2 pp = clamped_uv * pc.src_params.xy - 0.5;
    highp vec2 fp = floor(pp);
    mediump vec2 pl = pp - fp;
    highp vec2 p0 = (fp + 0.5) * d;

    // 2x2 quad bilinear neighborhood + 4 cross cardinal neighbors using hardware gather for luma/G
    mediump vec3 s00 = sample_src(p0);
    mediump vec3 s10 = sample_src(p0 + vec2(d.x, 0.0));
    mediump vec3 s01 = sample_src(p0 + vec2(0.0, d.y));
    mediump vec3 s11 = sample_src(p0 + vec2(d.x, d.y));

    mediump vec4 gL = textureGather(u_tex, clamp(p0 + vec2(0.5 * d.x, 0.5 * d.y), pc.uv_clamp.xy, pc.uv_clamp.zw), 1);
    mediump vec4 gU = textureGather(u_tex, clamp(p0 + vec2(0.5 * d.x, -0.5 * d.y), pc.uv_clamp.xy, pc.uv_clamp.zw), 1);
    mediump vec4 gD = textureGather(u_tex, clamp(p0 + vec2(0.5 * d.x, 1.5 * d.y), pc.uv_clamp.xy, pc.uv_clamp.zw), 1);

    mediump float l_tl = gL.w, l_tr = gL.z, l_bl = gL.x, l_br = gL.y;
    mediump float l_top = mix(gU.w, gU.z, pl.x);
    mediump float l_bot = mix(gD.x, gD.y, pl.x);

    mediump vec4 gW = textureGather(u_tex, clamp(p0 + vec2(-0.5 * d.x, 0.5 * d.y), pc.uv_clamp.xy, pc.uv_clamp.zw), 1);
    mediump vec4 gE = textureGather(u_tex, clamp(p0 + vec2( 1.5 * d.x, 0.5 * d.y), pc.uv_clamp.xy, pc.uv_clamp.zw), 1);
    mediump float l_left  = mix(gW.w, gW.x, pl.y);
    mediump float l_right = mix(gE.z, gE.y, pl.y);

    mediump vec2 grad = vec2((l_tr + l_br) - (l_tl + l_bl), (l_bl + l_br) - (l_tl + l_tr));
    mediump float grad2 = dot(grad, grad);
    mediump float edge = clamp(sqrt(grad2) * 3.0, 0.0, 1.0);

    // Anisotropic directional weights compress kernel across detected edge normal for clean diagonals
    mediump vec2 dir = grad2 > 1e-4 ? grad * inversesqrt(grad2) : vec2(1.0, 0.0);
    mediump float perp_scale = 1.0 + 0.60 * edge;
    mediump vec2 v00 = vec2(0.0, 0.0) - pl, v10 = vec2(1.0, 0.0) - pl, v01 = vec2(0.0, 1.0) - pl, v11 = vec2(1.0, 1.0) - pl;
    mediump vec2 r00 = vec2(dot(v00, dir) * perp_scale, -v00.x * dir.y + v00.y * dir.x);
    mediump vec2 r10 = vec2(dot(v10, dir) * perp_scale, -v10.x * dir.y + v10.y * dir.x);
    mediump vec2 r01 = vec2(dot(v01, dir) * perp_scale, -v01.x * dir.y + v01.y * dir.x);
    mediump vec2 r11 = vec2(dot(v11, dir) * perp_scale, -v11.x * dir.y + v11.y * dir.x);
    mediump float w00 = sgsr_lanczos2(min(dot(r00, r00), 2.0));
    mediump float w10 = sgsr_lanczos2(min(dot(r10, r10), 2.0));
    mediump float w01 = sgsr_lanczos2(min(dot(r01, r01), 2.0));
    mediump float w11 = sgsr_lanczos2(min(dot(r11, r11), 2.0));

    mediump float wsum = max(w00 + w10 + w01 + w11, 1e-4);
    mediump vec3 base = (s00 * w00 + s10 * w10 + s01 * w01 + s11 * w11) / wsum;
    mediump vec3 mn4 = min(min(s00, s10), min(s01, s11));
    mediump vec3 mx4 = max(max(s00, s10), max(s01, s11));
    base = mix(c, clamp(base, mn4, mx4), 0.35 + 0.65 * edge);

    // SGSR local contrast sharpen gated by neighborhood bounds (no outer ringing halos)
    mediump float lc = base.g;
    mediump float avgN = 0.25 * (l_top + l_bot + l_left + l_right);
    mediump float maxN = max(max(l_top, l_bot), max(l_left, l_right));
    mediump float minN = min(min(l_top, l_bot), min(l_left, l_right));
    mediump float diff = lc - avgN;
    mediump float nzf = 1.0 - 0.5 * clamp(abs(diff) / max(maxN - minN, 1e-4), 0.0, 1.0);
    mediump float gain = sharp * 0.55 * nzf * (0.35 + 0.65 * edge);
    mediump vec3 sharpened = base + diff * gain;
    return clamp(sharpened, mn4, mx4);
}

void main() {
    if (FSR_MODE == 0) {
        o_col = vec4(sample_src(v_uv), 1.0);
        return;
    }
    highp vec2 d = pc.src_params.zw;
    mediump float sharp = pc.fsr_params.x;
    if (FSR_MODE == 1) {
        mediump vec3 e = sample_src(v_uv);
        mediump vec3 b = sample_src(v_uv + vec2(0.0, -d.y));
        mediump vec3 l = sample_src(v_uv + vec2(-d.x, 0.0));
        mediump vec3 r = sample_src(v_uv + vec2( d.x, 0.0));
        mediump vec3 h = sample_src(v_uv + vec2(0.0,  d.y));
        o_col = vec4(apply_rcas(e, b, l, r, h, sharp), 1.0);
        return;
    }
    if (FSR_MODE == 3) {
        o_col = vec4(apply_sgsr(v_uv, sharp), 1.0);
        return;
    }
    // FSR_MODE == 2: Pure 12-tap EASU Pass 1 (anti-ringing clamped to 2x2 core, followed by 1-px RCAS in Pass 2).
    highp vec2 pp = v_uv * pc.src_params.xy - 0.5;
    highp vec2 fp = floor(pp);
    mediump vec2 f = pp - fp;
    highp vec2 p0 = (fp + 0.5) * d;

    mediump vec3 cb = sample_src(p0 + vec2( 0.0, -d.y));
    mediump vec3 cc = sample_src(p0 + vec2( d.x, -d.y));
    mediump vec3 ce = sample_src(p0 + vec2(-d.x,  0.0));
    mediump vec3 cf = sample_src(p0);
    mediump vec3 cg = sample_src(p0 + vec2( d.x,  0.0));
    mediump vec3 ch = sample_src(p0 + vec2(2.0 * d.x, 0.0));
    mediump vec3 ci = sample_src(p0 + vec2(-d.x,  d.y));
    mediump vec3 cj = sample_src(p0 + vec2( 0.0,  d.y));
    mediump vec3 ck = sample_src(p0 + vec2( d.x,  d.y));
    mediump vec3 cl = sample_src(p0 + vec2(2.0 * d.x, d.y));
    mediump vec3 cn = sample_src(p0 + vec2( 0.0, 2.0 * d.y));
    mediump vec3 co = sample_src(p0 + vec2( d.x, 2.0 * d.y));

    mediump float bL = fsr_luma(cb), cL = fsr_luma(cc), eL = fsr_luma(ce), fL = fsr_luma(cf);
    mediump float gL = fsr_luma(cg), hL = fsr_luma(ch), iL = fsr_luma(ci), jL = fsr_luma(cj);
    mediump float kL = fsr_luma(ck), lL = fsr_luma(cl), nL = fsr_luma(cn), oL = fsr_luma(co);

    mediump vec2 dir = vec2(0.0);
    mediump float len = 0.0;
    easu_set(dir, len, (1.0 - f.x) * (1.0 - f.y), bL, eL, fL, gL, jL);
    easu_set(dir, len,        f.x  * (1.0 - f.y), cL, fL, gL, hL, kL);
    easu_set(dir, len, (1.0 - f.x) *        f.y , fL, iL, jL, kL, nL);
    easu_set(dir, len,        f.x  *        f.y , gL, jL, kL, lL, oL);

    mediump float dir2 = dot(dir, dir);
    bool z = dir2 < 1e-4;
    dir = z ? vec2(1.0, 0.0) : dir * inversesqrt(dir2);
    len = z ? 0.0 : len * len;
    mediump float stretch = 1.0 / max(max(abs(dir.x), abs(dir.y)), 1e-4);
    mediump vec2 len2 = vec2(1.0 + (stretch - 1.0) * len, 1.0 - 0.5 * len);
    mediump float lob = 0.5 - 0.29 * len;
    mediump float clp = 1.0 / lob;

    mediump vec3 aC = vec3(0.0);
    mediump float aW = 0.0;
    easu_tap(aC, aW, vec2( 0.0, -1.0), f, dir, len2, lob, clp, cb);
    easu_tap(aC, aW, vec2( 1.0, -1.0), f, dir, len2, lob, clp, cc);
    easu_tap(aC, aW, vec2(-1.0,  0.0), f, dir, len2, lob, clp, ce);
    easu_tap(aC, aW, vec2( 0.0,  0.0), f, dir, len2, lob, clp, cf);
    easu_tap(aC, aW, vec2( 1.0,  0.0), f, dir, len2, lob, clp, cg);
    easu_tap(aC, aW, vec2( 2.0,  0.0), f, dir, len2, lob, clp, ch);
    easu_tap(aC, aW, vec2(-1.0,  1.0), f, dir, len2, lob, clp, ci);
    easu_tap(aC, aW, vec2( 0.0,  1.0), f, dir, len2, lob, clp, cj);
    easu_tap(aC, aW, vec2( 1.0,  1.0), f, dir, len2, lob, clp, ck);
    easu_tap(aC, aW, vec2( 2.0,  1.0), f, dir, len2, lob, clp, cl);
    easu_tap(aC, aW, vec2( 0.0,  2.0), f, dir, len2, lob, clp, cn);
    easu_tap(aC, aW, vec2( 1.0,  2.0), f, dir, len2, lob, clp, co);

    mediump vec3 mn4 = min(min(cf, cg), min(cj, ck));
    mediump vec3 mx4 = max(max(cf, cg), max(cj, ck));
    o_col = vec4(clamp(aC / max(aW, 1e-4), mn4, mx4), 1.0);
}
