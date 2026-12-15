/* neuronte-say: draw a line of text with a Neuronte desktop face and show
 * it in the terminal, two pixel rows to a line of half blocks.
 *
 *   neuronte-say [-s SIZE] [-b] [-i | --atlas FAMILY] [-o OUT.pgm] [-d WEIGHTS_DIR] TEXT...
 *
 * SIZE is the em in pixels, 1 to 128 (default 16). Sizes to 16 use that
 * size's own net and sizes 17 to 32 one scalable net; both draw black and
 * white. Larger sizes use the large net and draw with grey edges, which
 * the terminal shows cut at half. -b is bold, -i italic (3 to 32; from 17
 * the upright letters sheared as they are drawn). -o also writes the pixels as a PGM
 * image. --atlas selects a Regular face from atlas/weights, with
 * fractional advances at every size. MIT licence. */
#include "neuronte.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int ink(const uint32_t *px, int w, int h, int x, int y)
{
    if (y >= h)
        return 0;
    return (px[(size_t)y * w + x] & 0xFF) < 128;
}

/* The catalogue's short names map directly to the drawing filenames. */
static int atlas_path(char *path, size_t cap, const char *dir, const char *family)
{
    char name[64];
    size_t i;
    int n;
    if (!*family || strlen(family) >= sizeof name)
        return 0;
    for (i = 0; family[i]; i++) {
        unsigned char c = (unsigned char)family[i];
        if (!isalnum(c))
            return 0;
        name[i] = (char)tolower(c);
    }
    name[i] = '\0';
    n = snprintf(path, cap, "%s/neuronte-atlas-%s-v1.nrt", dir, name);
    return n > 0 && (size_t)n < cap;
}

int main(int argc, char **argv)
{
    const char *dir = NULL, *out = NULL, *atlas = NULL;
    char path[1024], text[4096];
    int em = 16, bold = 0, italic = 0, i, w, h, x, y, top, bottom, rc;
    size_t len = 0;
    int status = 1;
    uint32_t *px = NULL;
    neuronte *face, *slant = NULL;

    for (i = 1; i < argc && argv[i][0] == '-' && argv[i][1]; i++) {
        if (!strcmp(argv[i], "-b"))
            bold = 1;
        else if (!strcmp(argv[i], "-i"))
            italic = 1;
        else if (!strcmp(argv[i], "-s") && i + 1 < argc)
            em = atoi(argv[++i]);
        else if (!strcmp(argv[i], "-o") && i + 1 < argc)
            out = argv[++i];
        else if (!strcmp(argv[i], "-d") && i + 1 < argc)
            dir = argv[++i];
        else if (!strcmp(argv[i], "--atlas")) {
            if (++i == argc)
                break;
            atlas = argv[i];
        } else if (!strcmp(argv[i], "--")) {
            i++;
            break;
        } else
            break;
    }
    if (i >= argc || em < 1 || em > 128 || (italic && (atlas || em < 3 || em > 32))) {
        fprintf(stderr, "usage: %s [-s SIZE] [-b] [-i | --atlas FAMILY] [-o OUT.pgm] [-d WEIGHTS_DIR] TEXT...\n"
                        "SIZE is 1 to 128. Italic applies to the base faces at 3 to 32.\n"
                        "Use a short Atlas name such as Belfry, Shinobi or Sundown.\n", argv[0]);
        return 2;
    }
    text[0] = 0;
    for (; i < argc; i++) {
        size_t n = strlen(argv[i]);
        if (len + n + 2 > sizeof text) {
            fprintf(stderr, "text too long\n");
            return 2;
        }
        if (len)
            text[len++] = ' ';
        memcpy(text + len, argv[i], n + 1);
        len += n;
    }

    if (!dir)
        dir = atlas ? "atlas/weights" : "weights";
    if (atlas) {
        if (!atlas_path(path, sizeof path, dir, atlas)) {
            fprintf(stderr, "Invalid Atlas family or weights path. See atlas/CATALOGUE.md.\n");
            return 2;
        }
    } else if (em <= 16)
        snprintf(path, sizeof path, "%s/neuronte-ui%d%s-v2.nrt", dir, em, italic ? "-italic" : "");
    else if (em <= 32)
        snprintf(path, sizeof path, "%s/neuronte-ui-scaled-latin1-v1.nrt", dir);
    else
        snprintf(path, sizeof path, "%s/neuronte-ui-large-latin1-v2.nrt", dir);
    rc = neuronte_open_file(path, &face);
    if (rc != NEURONTE_OK) {
        fprintf(stderr, "%s: cannot open (%d). Run from the top of the tree or pass -d.\n", path, rc);
        return 1;
    }
    if (atlas) {
        size_t off = 0;
        while (off < len) {
            uint32_t scalar;
            off += neuronte_utf8_decode(text + off, len - off, &scalar);
            if (neuronte_untrained(face, scalar)) {
                fprintf(stderr, "%s has no glyph for U+%04X\n", atlas, (unsigned)scalar);
                goto done;
            }
        }
    } else if (em <= 32)
        neuronte_set_binary(face, 1);
    if (italic && em > 16) {
        /* The scalable net has no italic of its own: its letters are sheared,
         * and stepped by the italic's own table of advances. */
        snprintf(path, sizeof path, "%s/neuronte-ui-scaled-latin1-italic-advances-v1.nrt", dir);
        rc = neuronte_open_file(path, &slant);
        if (rc != NEURONTE_OK) {
            fprintf(stderr, "%s: cannot open (%d)\n", path, rc);
            goto done;
        }
    }

    /* Each letter's cell is em wide and two em high; leave an em at the right
     * for the last cell and for an italic's lean. */
    w = atlas ? neuronte_text_width_exact(face, text, len, bold, em)
              : neuronte_text_width(slant ? slant : face, text, len, bold, em);
    if (w < 0) {
        fprintf(stderr, "cannot measure the text\n");
        goto done;
    }
    w += em + 2;
    h = 2 * em;
    if (w < 1 || (px = malloc((size_t)w * h * sizeof *px)) == NULL) {
        fprintf(stderr, "cannot lay out the text\n");
        goto done;
    }
    for (i = 0; i < w * h; i++)
        px[i] = 0xFFFFFFFFu;
    if (slant) {
        size_t off = 0;
        int pen = 1;
        rc = 0;
        while (off < len && rc >= 0) {
            uint32_t c;
            off += neuronte_utf8_decode(text + off, len - off, &c);
            c = neuronte_advance_scalar(slant, c);
            rc = neuronte_draw_scalar_styled(face, px, w, w, h, pen, 0, em, 2 * em, c, 0xFF000000u,
                                             NEURONTE_STYLE_ITALIC | (bold ? NEURONTE_STYLE_BOLD : 0));
            pen += neuronte_advance(slant, c, bold, em);
        }
    } else if (atlas)
        rc = neuronte_draw_text_exact(face, px, w, w, h, 1, 0, em, bold, text, len, 0xFF000000u);
    else
        rc = neuronte_draw_text(face, px, w, w, h, 1, 0, em, bold, text, len, 0xFF000000u);
    if (rc < 0) {
        fprintf(stderr, "draw failed (%d)\n", rc);
        goto done;
    }

    /* Keep the rows that hold ink. */
    top = h;
    bottom = -1;
    for (y = 0; y < h; y++)
        for (x = 0; x < w; x++)
            if ((px[(size_t)y * w + x] & 0xFF) != 0xFF) {
                if (y < top)
                    top = y;
                bottom = y;
                break;
            }
    if (bottom < 0)
        top = bottom = 0;
    /* And the columns: stop one past the last inked one. */
    for (i = w - 1; i > 0; i--) {
        for (y = top; y <= bottom; y++)
            if ((px[(size_t)y * w + i] & 0xFF) != 0xFF)
                break;
        if (y <= bottom)
            break;
    }
    rc = i + 2 < w ? i + 2 : w;

    for (y = top; y <= bottom; y += 2) {
        for (x = 0; x < rc; x++) {
            int a = ink(px, w, bottom + 1, x, y), b = ink(px, w, bottom + 1, x, y + 1);
            fputs(a && b ? "\xe2\x96\x88" : a ? "\xe2\x96\x80" : b ? "\xe2\x96\x84" : " ", stdout);
        }
        putchar('\n');
    }

    if (out) {
        FILE *f = fopen(out, "wb");
        if (!f) {
            perror(out);
            goto done;
        }
        fprintf(f, "P5\n%d %d\n255\n", rc, bottom - top + 1);
        for (y = top; y <= bottom; y++)
            for (x = 0; x < rc; x++)
                fputc((int)(px[(size_t)y * w + x] & 0xFF), f);
        if (fclose(f) != 0) {
            perror(out);
            goto done;
        }
    }
    status = 0;
done:
    free(px);
    neuronte_close(face);
    if (slant)
        neuronte_close(slant);
    return status;
}
