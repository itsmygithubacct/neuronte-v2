/* Draw a Neuronte Atlas model using only the public Neuronte v2 C API.
 * Pass a model path. Write a binary PPM image to standard output.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "neuronte.h"

int main(int argc, char **argv)
{
    const char sample[] = "Neuronte  012345";
    const int em = 80, height = 2 * em, margin = em / 3;
    neuronte *face = NULL;
    if (argc != 2) {
        fputs("Pass one .nrt path and redirect stdout to a .ppm file.\n", stderr);
        return EXIT_FAILURE;
    }
    if (neuronte_open_file(argv[1], &face) != NEURONTE_OK) {
        fputs("Could not load the drawing.\n", stderr);
        return EXIT_FAILURE;
    }
    const int advance = neuronte_text_width_exact(face, sample, strlen(sample), 0, em);
    if (advance <= 0 || advance > 4096) {
        neuronte_close(face);
        return EXIT_FAILURE;
    }
    const int width = advance + 2 * margin;
    const size_t count = (size_t)width * height;
    uint32_t *image = malloc(count * sizeof *image);
    if (image == NULL) {
        neuronte_close(face);
        return EXIT_FAILURE;
    }
    for (size_t i = 0; i < count; ++i)
        image[i] = UINT32_C(0xfff8f6f0);
    const int drawn = neuronte_draw_text_exact(face, image, width, width, height,
        margin, 0, em, 0, sample, strlen(sample), UINT32_C(0xff191a18));
    neuronte_close(face);
    if (drawn != advance) {
        free(image);
        return EXIT_FAILURE;
    }
    printf("P6\n%d %d\n255\n", width, height);
    for (size_t i = 0; i < count; ++i) {
        unsigned char rgb[3] = {
            (unsigned char)(image[i] >> 16),
            (unsigned char)(image[i] >> 8),
            (unsigned char)image[i]
        };
        if (fwrite(rgb, 1, 3, stdout) != 3) {
            free(image);
            return EXIT_FAILURE;
        }
    }
    free(image);
    return fflush(stdout) == 0 ? EXIT_SUCCESS : EXIT_FAILURE;
}
