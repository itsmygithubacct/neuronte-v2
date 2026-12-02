/* RGBA pictures (version 9), inside the library. MIT licence. */
#ifndef NEURONTE_RGBA_INTERNAL_H
#define NEURONTE_RGBA_INTERNAL_H

#include <stddef.h>
#include <stdint.h>

#include "neuronte.h"

struct rgba {
    size_t p;           /* pictures */
    int g, c, h, l, f;  /* grid side, channels, hidden width, octaves, first-layer inputs */
    uint32_t *scalars;  /* p, increasing */
    float *grids;       /* p x g x g x c */
    float *dec;         /* w1 .. b3 */
    const float *w1, *b1, *w2, *b2, *w3, *b3;
    float *t;                         /* the transposed copies below */
    const float *w1t, *w2t, *w3t;     /* grid part of w1 (c x h), w2 (h x h), w3 (h x 4), input-major */
};

/* The whole file's length from its first 28 bytes, or 0 for a bad header. */
size_t nrt_rgba_len(const unsigned char *head);
int nrt_rgba_open(const unsigned char *p, size_t len, struct rgba **out);
void nrt_rgba_free(struct rgba *r);
/* The picture index of scalar, or -1. */
long nrt_rgba_index(const struct rgba *r, uint32_t scalar);
/* Premultiplied RGBA floats, cell_h x cell_w x 4, ss x ss points a pixel. */
int nrt_rgba_render(const struct rgba *r, long index, int cell_w, int cell_h, int ss, float *out);

#endif
