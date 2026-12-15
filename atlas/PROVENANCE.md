# How Neuronte Atlas was made

Atlas 1.0.0 is a type collection tested with Neuronte v2.7.0. Its package version is separate from the rendering engine version. [Family list](CATALOGUE.md) · [Character list](CHARACTERS.txt) · [Measured results](checks.json)

## Drawings and training

The starting point was a set of 48 lettering concepts. AI image generation produced a registration sheet for each face with upper and lower case, digits, an ampersand and a question mark. Eight supplemental sheets supplied variants of Æ æ Œ œ ß Þ þ ð. The build uses 365 of those 384 supplemental cells. Where a cell was unsuitable, the prepared glyph was retained.

Handwritten geometry supplies accent positions, numerical spacing, special combinations and alternate constructions. Dotcom uses a regular grid of circular dots. Pocket uses hand-fitted square cells. The pen instructions and code masks came from the original Neuronte project at revision `ee0ed5ca87e2e958bb0dcd4666a200446007ef00`. The project MIT notice accompanies those components in the source repository and in the packaged engine sources. No installed typeface supplied outlines or training examples.

The training inputs are signed distance samples on 256 by 512 grids. Each fit learns several small networks. A character router selects the right network. A second training pass revisits selected characters and inserts the supplemental drawings. All 48 models were trained for this collection with PyTorch. Each model was checked against the training grids, the code masks and its recorded hashes.

The renderer reads a version 5 drawing with a version 2 bundle of version 1 networks and a version 4 advance table. Each character has an advance in thousandths of an em. The native engine renders the learned field. For desktop use, the exporter follows its zero contour, fits quadratic segments, and writes TrueType outlines. WOFF2 compresses the same outlines. The display fonts request grayscale rendering without automatic grid fitting to protect parallel lines and tiny decorative gaps. Font rasterizers differ in how they honor these requests.

## What the checks cover

- All 19,680 character entries were loaded through Neuronte v2.7.0. Normal and nonbreaking spaces were checked for empty ink. Other entries had visible ink. Each stored advance matched the desktop metric.
- The exported TrueType and WOFF2 files were compared for character maps, glyph coordinates, contour endpoints, metrics and pair positioning. Each family has 410 encoded characters plus the missing-glyph slot.
- At 32 pixels per em the mean absolute difference between native coverage and the sampled network prediction was 0.0001801 on a scale from zero to one. The native checks also cover blank spaces and representative nonempty glyphs at 9, 11, 13, 16, 24, 48 and 80 pixels.
- At 256 pixels per em, the average overlap between desktop coverage and the predicted field was 98.46%. The separate unhinted FreeType check with a fractional baseline measured 98.55%. Overlap is the sum of the lesser coverage at each pixel divided by the sum of the greater coverage.
- The average intersection over union of predicted ink and the final target was 99.30%. At this grid size, 557 characters showed a different count of connected regions or enclosed holes. This check is sensitive to narrow openings, brush grain and fine hatching. The affected characters are listed for each family in [checks.json](checks.json). Inspect the intended size before using a decorative face in small text.
- For 29 routed drawings we compared independently calculated ink masks on 1,558,446,080 grid positions. There were 4 differences in the sign of the prediction. The detailed measurements include the largest discrepancy in each family, in units of 1/2047 of the clipped field range.

These numbers measure agreement with the prepared designs and between renderers. Readability depends on text, size and display conditions. Each font covers the Latin repertoire and listed symbols only. The tester and the desktop proof use the regular outlines. Pair positioning can change line length compared with native advances.

## Native size options

The stock Bonanza bundle is 33,427,368 bytes with 91 networks. It preserves all required letter corrections and uses the best measured optional refinements that fit inside the engine's 32 MiB member limit. The collection includes a second native Bonanza bundle of 39,304,916 bytes with 107 networks. A separate reader allows a single version 2 bundle up to 48 MiB in a version 5 drawing. Both models have 410 entries and equal advances. The optional reader uses the same core as Neuronte v2.7.0 with the larger bundle limit enabled at compile time. The standard fonts work with an unchanged renderer.

## Build records

The catalogue records the SHA-256 hashes of the standard drawings and both desktop and web exports. The [source repository](https://github.com/itsmygithubacct/neuronte/tree/3fa2efb05f2c520b488ca48e8b1e29b123acc5ea/atlas/lab) includes the exact numerical grids used for the fits, the selected corrections, the training and export code and the contour samples for reproducing the font files. Repeating a fit on different hardware can shift the predictions slightly. The saved samples preserve the original crossings. See the [family list](CATALOGUE.md) for the scope of each design.

The project MIT notice applies to the original Neuronte components. This collection makes no separate licensing or name-clearance claim for the new designs.
