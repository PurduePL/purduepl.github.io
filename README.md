# Purdue University's Programming Languages Group

Welcome!

## Adding/Updating Members

Open an issue! We have a template for adding new members to the website. If you want to update your information or add a picture, just open a normal issue or submit a pr.

### Resizing pictures

All images are displayed at a 120x120 ratio. To resize and center images:

```bash
magick image.jpg -resize 120x120^ -gravity center -extent 120x120 image_small.jpg
cwebp -m 6 -q 80 -mt -af -progress image_small.jpg -o image_small.webp
```

## Adding News

Open an issue! We have a [template](https://github.com/PurduePL/purduepl.github.io/issues/new?template=NEWS_POST.yml) for news posts: give it a title, a date, and the text, which can include links. This automatically creates a pull request with the post, which appears on the front page once a maintainer merges it. To fix a post before then, edit the issue.

## Adding/Updating Publications

Open an issue! We have a [template](https://github.com/PurduePL/purduepl.github.io/issues/new?template=PUBLICATION_LINK.yml) for adding a missing paper, fixing a wrong one, or linking an artifact, slides, a talk video, an award, or ACM badges.

Maintainers: the notes at the top of `collections/generate_publications.py` and `_data/publication_extras.yml` explain how to update the page.

## Testing the Website

Either:

- Install Ruby 3.3 (on Homebrew, `brew install ruby@3.3` and put `/opt/homebrew/opt/ruby@3.3/bin` first on `PATH`) and run `bundle install`. Then use `./serve` to preview, and `./check` to build and validate links the way CI does.
- Install Docker and run `docker run --rm --volume="${PWD}:/srv/jekyll" -p 4000:4000 -it jekyll/jekyll:3.8 jekyll serve --incremental --drafts --config _config.yml` from the root of this project

### Troubleshooting

You might run into an error when attempting to build the site. The first thing to check is `ruby -v` — the `Gemfile` requires 3.3 or a later 3.x, and a mismatch fails with a missing-bundler error that reads as unrelated. After that, check for a stale `Gemfile.lock` or `_site`.
