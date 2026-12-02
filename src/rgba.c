/* RGBA pictures (version 9): load and draw. MIT licence. See LICENSE.
 *
 * A version 9 file draws whole colour pictures, one per scalar, into a
 * square design cell (1 x 1; x right, y down). Each picture has its own
 * grid of G x G latent vectors of C floats, node (i, j) at
 * x = i / (G - 1), y = j / (G - 1). A point's features are the bilinear
 * blend of the four nodes around it, then x * 2 - 1, y * 2 - 1, then for
 * each octave o < L: sin(2 pi 2^o x), sin(2 pi 2^o y), cos(2 pi 2^o x),
 * cos(2 pi 2^o y). Two hidden ReLU layers of width H and four outputs:
 * premultiplied R, G, B, A, each clamped to 0 .. 1, then R, G and B clamped
 * to at most A. A pixel is the mean of s x s points at the centres of an
 * even grid inside it. train/rgba_ref.py is the reference.
 *
 * Layout, little-endian:
 *   0   "NEURONTE"
 *   8   u32 9
 *   12  u32 P, pictures, 1 .. 65536
 *   16  u16 G, 2 .. 256      18  u16 C, 1 .. 64
 *   20  u16 H, 1 .. 1024     22  u16 L, 0 .. 16
 *   24  u32 grid format, 1: IEEE half floats
 *   28  P x u32 scalars, strictly increasing, each a Unicode scalar
 *   then P x G x G x C half floats (picture, row j, column i, channel),
 *   then zero bytes up to a multiple of 4,
 *   then f32: w1 (H x F, F = C + 2 + 4 L, row-major by output),
 *   b1 (H), w2 (H x H), b2 (H), w3 (4 x H), b3 (4).
 * Nothing follows. Every float must be finite.
 *
 * The first layer is split: the grid part per point, the x part once per
 * sample column and the y part once per sample row. Every layer is an axpy
 * over its outputs with the weights stored transposed, which skips inputs
 * that ReLU set to zero and vectorises without reordering any sum.
 */
#include "rgba.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#define RGBA_HEAD 28
#define MAX_P 65536u
#define MAX_G 256u
#define MAX_C 64u
#define MAX_RH 1024u
#define MAX_L 16u
#define MAX_RGBA_FILE (64u * 1024u * 1024u)

/* As in neuronte.c: on x86-64 ELF with GCC or Clang, the hot loop is built
 * plain and AVX2 and picked at run time. ISO C does not fuse multiply-adds,
 * so both round alike. */
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__)) && \
    !defined(NEURONTE_NO_CLONES) && defined(__ELF__)
#define HOT __attribute__((target_clones("avx2", "default")))
#else
#define HOT
#endif

static uint32_t rd32(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static uint32_t rd16(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8;
}

static float half_to_float(uint32_t h)
{
    uint32_t sign = (h >> 15) & 1, exp = (h >> 10) & 31, man = h & 1023;
    float v;
    if (exp == 0)
        v = ldexpf((float)man, -24);
    else if (exp == 31)
        v = man ? NAN : INFINITY;
    else
        v = ldexpf((float)(man | 1024), (int)exp - 25);
    return sign ? -v : v;
}

static size_t sizes(uint32_t p, uint32_t g, uint32_t c, uint32_t h, uint32_t l,
                    size_t *grid_at, size_t *dec_at, size_t *dec_floats)
{
    size_t f = (size_t)c + 2 + 4 * (size_t)l;
    size_t grid_bytes = (size_t)p * g * g * c * 2;
    size_t floats = (size_t)h * f + h + (size_t)h * h + h + 4 * (size_t)h + 4;
    size_t at = RGBA_HEAD + 4 * (size_t)p;
    *grid_at = at;
    at += grid_bytes;
    at = (at + 3) & ~(size_t)3;
    *dec_at = at;
    *dec_floats = floats;
    return at + 4 * floats;
}

size_t nrt_rgba_len(const unsigned char *head)
{
    uint32_t p = rd32(head + 12), g = rd16(head + 16), c = rd16(head + 18);
    uint32_t h = rd16(head + 20), l = rd16(head + 22);
    size_t a, b, n, len;
    if (memcmp(head, "NEURONTE", 8) != 0 || rd32(head + 8) != 9 || p < 1 || p > MAX_P ||
        g < 2 || g > MAX_G || c < 1 || c > MAX_C || h < 1 || h > MAX_RH || l > MAX_L ||
        rd32(head + 24) != 1)
        return 0;
    len = sizes(p, g, c, h, l, &a, &b, &n);
    return len <= MAX_RGBA_FILE ? len : 0;
}

void nrt_rgba_free(struct rgba *r)
{
    if (!r)
        return;
    free(r->scalars);
    free(r->grids);
    free(r->dec);
    free(r->t);
    free(r);
}

int nrt_rgba_open(const unsigned char *p, size_t len, struct rgba **out)
{
    struct rgba *r;
    size_t want, grid_at, dec_at, nf, i, cells;
    *out = NULL;
    if (len < RGBA_HEAD)
        return NEURONTE_ERR_FORMAT;
    want = nrt_rgba_len(p);
    if (want == 0 || len != want)
        return NEURONTE_ERR_FORMAT;
    r = calloc(1, sizeof *r);
    if (!r)
        return NEURONTE_ERR_NOMEM;
    r->p = rd32(p + 12);
    r->g = (int)rd16(p + 16);
    r->c = (int)rd16(p + 18);
    r->h = (int)rd16(p + 20);
    r->l = (int)rd16(p + 22);
    r->f = r->c + 2 + 4 * r->l;
    sizes(r->p, (uint32_t)r->g, (uint32_t)r->c, (uint32_t)r->h, (uint32_t)r->l, &grid_at, &dec_at, &nf);
    cells = (size_t)r->p * r->g * r->g * r->c;
    r->scalars = malloc(4 * (size_t)r->p);
    r->grids = malloc(sizeof(float) * cells);
    r->dec = malloc(sizeof(float) * nf);
    if (!r->scalars || !r->grids || !r->dec) {
        nrt_rgba_free(r);
        return NEURONTE_ERR_NOMEM;
    }
    for (i = 0; i < r->p; i++) {
        uint32_t s = rd32(p + RGBA_HEAD + 4 * i);
        if (s > 0x10FFFF || (s >= 0xD800 && s <= 0xDFFF) || (i && s <= r->scalars[i - 1])) {
            nrt_rgba_free(r);
            return NEURONTE_ERR_FORMAT;
        }
        r->scalars[i] = s;
    }
    for (i = 0; i < cells; i++) {
        float v = half_to_float(rd16(p + grid_at + 2 * i));
        if (!isfinite(v)) {
            nrt_rgba_free(r);
            return NEURONTE_ERR_FORMAT;
        }
        r->grids[i] = v;
    }
    for (i = grid_at + 2 * cells; i < dec_at; i++)
        if (p[i] != 0) {
            nrt_rgba_free(r);
            return NEURONTE_ERR_FORMAT;
        }
    for (i = 0; i < nf; i++) {
        uint32_t bits = rd32(p + dec_at + 4 * i);
        float v;
        memcpy(&v, &bits, 4);
        if (!isfinite(v)) {
            nrt_rgba_free(r);
            return NEURONTE_ERR_FORMAT;
        }
        r->dec[i] = v;
    }
    r->w1 = r->dec;
    r->b1 = r->w1 + (size_t)r->h * r->f;
    r->w2 = r->b1 + r->h;
    r->b2 = r->w2 + (size_t)r->h * r->h;
    r->w3 = r->b2 + r->h;
    r->b3 = r->w3 + 4 * (size_t)r->h;
    /* Transposed copies for the axpy loops: input-major. */
    r->t = malloc(sizeof(float) * ((size_t)r->c * r->h + (size_t)r->h * r->h + 4 * (size_t)r->h));
    if (!r->t) {
        nrt_rgba_free(r);
        return NEURONTE_ERR_NOMEM;
    }
    r->w1t = r->t;
    r->w2t = r->w1t + (size_t)r->c * r->h;
    r->w3t = r->w2t + (size_t)r->h * r->h;
    {
        float *w1t = r->t, *w2t = w1t + (size_t)r->c * r->h, *w3t = w2t + (size_t)r->h * r->h;
        int k, m;
        for (k = 0; k < r->h; k++)
            for (m = 0; m < r->c; m++)
                w1t[(size_t)m * r->h + k] = r->w1[(size_t)k * r->f + m];
        for (k = 0; k < r->h; k++)
            for (m = 0; m < r->h; m++)
                w2t[(size_t)m * r->h + k] = r->w2[(size_t)k * r->h + m];
        for (k = 0; k < 4; k++)
            for (m = 0; m < r->h; m++)
                w3t[(size_t)m * 4 + k] = r->w3[(size_t)k * r->h + m];
    }
    *out = r;
    return NEURONTE_OK;
}

long nrt_rgba_index(const struct rgba *r, uint32_t scalar)
{
    size_t lo = 0, hi;
    if (!r)
        return -1;
    hi = r->p;
    while (lo < hi) {
        size_t mid = lo + (hi - lo) / 2;
        if (r->scalars[mid] < scalar)
            lo = mid + 1;
        else
            hi = mid;
    }
    return lo < r->p && r->scalars[lo] == scalar ? (long)lo : -1;
}

/* Position features of one axis at t: the coordinate, then sin and cos of
 * each octave. Out: 1 + 2 L floats, in the order the first layer wants
 * them split (coordinate, sin o, cos o). */
static void axis_part(const struct rgba *r, int axis, double t, float *acc)
{
    /* acc[h] = sum over this axis's features of w1 * feature */
    const int c = r->c, f = r->f, h = r->h;
    float t32 = (float)t;
    float coord = t32 * 2.0f - 1.0f;
    int o, k;
    for (k = 0; k < h; k++)
        acc[k] = r->w1[(size_t)k * f + c + axis] * coord;
    for (o = 0; o < r->l; o++) {
        float w = (float)(2.0 * 3.14159265358979323846 * ldexp(1.0, o));
        float s = sinf(w * t32), co = cosf(w * t32);
        int si = c + 2 + 4 * o + axis, ci = c + 2 + 4 * o + 2 + axis;
        for (k = 0; k < h; k++)
            acc[k] += r->w1[(size_t)k * f + si] * s + r->w1[(size_t)k * f + ci] * co;
    }
}

/* One point: lat (c), its column's x part (h) and its row's y part plus
 * the first bias (h) to four clamped outputs. */
HOT static void point(const struct rgba *r, const float *lat, const float *xp, const float *yb,
                      float *h1, float *h2, float *o4)
{
    const int c = r->c, h = r->h;
    int k, m;
    for (k = 0; k < h; k++)
        h1[k] = xp[k] + yb[k];
    for (m = 0; m < c; m++) {
        const float *w = r->w1t + (size_t)m * h;
        const float v = lat[m];
        for (k = 0; k < h; k++)
            h1[k] += w[k] * v;
    }
    for (k = 0; k < h; k++) {
        h1[k] = h1[k] > 0 ? h1[k] : 0;
        h2[k] = r->b2[k];
    }
    for (m = 0; m < h; m++) {
        const float *w = r->w2t + (size_t)m * h;
        const float v = h1[m];
        if (v == 0)
            continue;
        for (k = 0; k < h; k++)
            h2[k] += w[k] * v;
    }
    for (k = 0; k < 4; k++)
        o4[k] = r->b3[k];
    for (m = 0; m < h; m++) {
        const float *w = r->w3t + (size_t)m * 4;
        const float v = h2[m] > 0 ? h2[m] : 0;
        if (v == 0)
            continue;
        for (k = 0; k < 4; k++)
            o4[k] += w[k] * v;
    }
    for (k = 0; k < 4; k++)
        o4[k] = o4[k] < 0 ? 0 : o4[k] > 1 ? 1 : o4[k];
}

int nrt_rgba_render(const struct rgba *r, long index, int cell_w, int cell_h, int ss, float *out)
{
    const int g = r->g, c = r->c, h = r->h;
    const float *grid = r->grids + (size_t)index * g * g * c;
    int nx = cell_w * ss, ny = cell_h * ss;
    float *xpart = malloc(sizeof(float) * (size_t)nx * h);
    float *ypart = malloc(sizeof(float) * (size_t)h);
    float *lat = malloc(sizeof(float) * (size_t)c);
    float *h1 = malloc(sizeof(float) * (size_t)h);
    float *h2 = malloc(sizeof(float) * (size_t)h);
    float *yb = malloc(sizeof(float) * (size_t)h);
    int i, j, k, px, py;
    if (!xpart || !ypart || !lat || !h1 || !h2 || !yb) {
        free(xpart); free(ypart); free(lat); free(h1); free(h2); free(yb);
        return NEURONTE_ERR_NOMEM;
    }
    for (i = 0; i < nx; i++)
        axis_part(r, 0, (i + 0.5) / nx, xpart + (size_t)i * h);
    memset(out, 0, sizeof(float) * 4 * (size_t)cell_w * cell_h);
    for (j = 0; j < ny; j++) {
        double y = (j + 0.5) / ny;
        double v = (y < 0 ? 0 : y > 1 ? 1 : y) * (g - 1);
        int j0 = (int)floor(v);
        float fv;
        if (j0 > g - 2)
            j0 = g - 2;
        fv = (float)(v - j0);
        axis_part(r, 1, y, ypart);
        for (k = 0; k < h; k++)
            yb[k] = ypart[k] + r->b1[k];
        py = j / ss;
        for (i = 0; i < nx; i++) {
            double x = (i + 0.5) / nx;
            double u = (x < 0 ? 0 : x > 1 ? 1 : x) * (g - 1);
            int i0 = (int)floor(u);
            float fu, o4[4];
            const float *a, *b, *cc, *d;
            if (i0 > g - 2)
                i0 = g - 2;
            fu = (float)(u - i0);
            a = grid + ((size_t)j0 * g + i0) * c;
            b = a + c;
            cc = a + (size_t)g * c;
            d = cc + c;
            for (k = 0; k < c; k++)
                lat[k] = a[k] * (1 - fu) * (1 - fv) + b[k] * fu * (1 - fv) +
                         cc[k] * (1 - fu) * fv + d[k] * fu * fv;
            point(r, lat, xpart + (size_t)i * h, yb, h1, h2, o4);
            for (k = 0; k < 3; k++)
                if (o4[k] > o4[3])
                    o4[k] = o4[3];
            px = i / ss;
            for (k = 0; k < 4; k++)
                out[((size_t)py * cell_w + px) * 4 + k] += o4[k];
        }
    }
    {
        float inv = 1.0f / (float)(ss * ss);
        size_t n = 4 * (size_t)cell_w * cell_h, q;
        for (q = 0; q < n; q++)
            out[q] *= inv;
    }
    free(xpart); free(ypart); free(lat); free(h1); free(h2); free(yb);
    return NEURONTE_OK;
}
