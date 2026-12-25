# nbno — reading pages: text and images

Read this when the text from `nb_pages.py` is not enough, or Tesseract
misbehaves (it is referenced from `SKILL.md` Step 3).

## Where the text comes from

- **nb.no's own OCR** (`--ocr auto`, `nb`), when the item serves it. nb.no
  OCRed its scans with ABBYY and publishes the result page by page (ALTO).
  Public-domain items serve it to anyone; Bokhylla and FEIDE-licensed items
  answer 401 even with a login and an active loan (2026-09-29). It takes no
  time, and reads old type such as Fraktur better than Tesseract. It is the
  OCR nb.no's search uses, with the same errors (`§` often reads as `8`).
- **Tesseract** for everything else, and with `--ocr tesseract`. The language
  is `nor`, which covers both written forms: there is no Nynorsk model. For a
  book in another language pass `--ocr-langs eng` (or `deu`, `dan+nor` …).

The log says which was used. Both misread characters, so check wording that
matters against the image.

**A page number in the OCR text is no proof.** nb.no's own OCR can hold a
number that is not on the page: one page of Norsk Retstidende 1909 ends with
"429" in the text, and the image shows 411 (nb.no has replaced such numbers by
machine). Before you cite a page of a journal, read the number on the image.

## Looking at a page

The images are `page_0001.jpg` … in `<out>/<base>/`; the line above each
page's text names its file. Open it with the Read tool: a page at the default
half size (~1100 × 1600 px) fits as it is. The Read tool takes about 2000 px a
side, so a `--size full` page (~2300 × 3400 px) must be scaled down or cut up
first:

```python
from PIL import Image
im = Image.open("<image>")
im.crop((0, 0, im.width, im.height // 2)).save("<scratch>/top.png")
```

Reading the image is more reliable than OCR for tables, footnote numbers,
formulas, marginal notes and Fraktur without nb.no's own text. On the local
route the images are on the user's computer: see `SKILL.md` Step 3.

## Tesseract's language model

Cowork sandboxes have shipped with only `eng` and `osd`, and there is no root
to install more. `nb_pages.py` then fetches `nor.traineddata` from
`raw.githubusercontent.com/tesseract-ocr/tessdata_fast` (jsDelivr as
fallback) into `<out>/_tessdata/`, copies the system's models there, and sets
`TESSDATA_PREFIX` for itself. Later calls with the same `--out` reuse it. A
language that cannot be fetched is dropped with a warning; with none left it
falls back to `eng` (`falling back to eng` in the log), which reads Norwegian
poorly: say so, or read the images.

To run `tesseract` by hand with the fetched model:
`TESSDATA_PREFIX=<out>/_tessdata tesseract <image> stdout -l nor --psm 6`
(`--psm 6`, one uniform block, helps on a cropped column or table).

## Canvas numbers and printed pages

`--start`/`--stop` are positions in the manifest, covers included. The numbers
in the canvas names (`_0027`) are scan numbers, which often equal the printed
page, but not always. nb.no's manifest gives most canvases their printed page
number; `--pages` goes by that, and the text file shows it for every page.
Cite the printed number, and where the line says `no printed page number`,
work it out from the pages around it or from the image.
