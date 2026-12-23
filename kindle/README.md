# Kindle edition

Build an EPUB of the compendium for a Kindle (tuned for the Paperwhite).

Kindles draw TeX math badly. This build draws every equation with MathJax, the
engine the website uses, and puts it in the book as a sharp image. Inline math
sits on the text line and grows with your font size. Diagrams become greyscale
PNGs. The whole book (26 chapters, about 4,700 equations) is about 19 MB and
builds in about a minute.

## Setup

You need Python 3.9+, Node.js 18+, [pandoc](https://pandoc.org),
`rsvg-convert` (librsvg) and [pngquant](https://pngquant.org).

macOS:

```sh
brew install pandoc librsvg pngquant node
```

Debian / Ubuntu:

```sh
sudo apt install pandoc librsvg2-bin pngquant nodejs npm
```

Then, from the repo root:

```sh
cd kindle && npm install
```

## Build

```sh
python3 kindle/build.py
```

This writes `kindle/intelligent-systems-compendium.epub`.

To build only some chapters, pass a regex that matches the chapter folders:

```sh
python3 kindle/build.py --chapters 'chapter 0[1-5] ' -o maths.epub
```

Drawn equations are cached in `kindle/build/`, so a second build is fast.
Delete that folder to start fresh.

## Send it to your Kindle

- **Send to Kindle app or web page** (<https://www.amazon.com/sendtokindle>):
  drag the EPUB in.
- **Email**: send the EPUB as an attachment to your Kindle's
  `@kindle.com` address (Kindle settings → Your Account). Your sender address
  must be on your Amazon approved list. The limit is 50 MB.
- **USB**: Amazon's Send to Kindle converts EPUB for you. To copy the file
  over USB yourself, convert it to AZW3 first, for example with Calibre.

## Other Kindles

The sizes at the top of `build.py` are for a 300 ppi Paperwhite.
`PX_PER_EX` sets how sharp the equations are: raise it for a Scribe, lower it
for a smaller file. `MAX_DISPLAY_EM` sets when a wide equation is scaled down
to the screen width.

## Known limits

- An equation wider than the screen is scaled down to fit, not wrapped. With a
  very large font size, these become small.
- Long code lines wrap.
- Interactive Python cells on the website are plain code blocks in the book.
