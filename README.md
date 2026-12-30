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

## Updating the Publications Page

The publications page is built from `_data/publications.json`, a file committed to this repo. Nothing refreshes it automatically. To update it, run the crawler by hand, review what changed, and commit:

```bash
cd collections
python3 generate_publications.py
git diff ../_data/publications.json
```

The script reads each faculty member's OpenAlex author IDs from the `openalex:` line in their `collections/_professors/` file, or in their `collections/_alumni/` file (with `degree: "Prof"`) for former faculty. It lists papers from 2016, when PurPL began, onward (`--since YEAR` to change that). A paper counts only if the faculty member was at Purdue when it was written. A faculty file without an `openalex:` line is skipped.

Only papers at the venues in `INCLUDED_VENUES` in `collections/generate_publications.py` are listed: every conference on [SIGPLAN's list](https://www.sigplan.org/Conferences/), plus ICSE, FSE, ASE and ISSTA from [CSRankings](https://csrankings.org/)' software engineering area, and ECOOP, APLAS, CAV, SAS, TACAS, TOPLAS and JFP. The script prints the venues it left out, so a missing paper is easy to trace.

Artifact links are found automatically (Zenodo and Figshare via DataCite, and ACM-hosted artifacts via Crossref), but ACM's artifact badges can't be: no public source lists them. To show a paper's badges, add an `acm_badges` entry for it.

Artifact searches are slow, so each run reuses the last run's results and only searches for papers new to the list, plus recent papers that had no artifact yet. Run with `--refresh-artifacts` to search for every paper again (about 20 minutes).

To add slides, a video, an award or ACM badges to a paper, to replace its artifact link, or to hide a paper that isn't ours, edit `_data/publication_extras.yml`. The script never overwrites that file.

## Testing the Website

Either:

- Install Ruby 3.3 (on Homebrew, `brew install ruby@3.3` and put `/opt/homebrew/opt/ruby@3.3/bin` first on `PATH`) and run `bundle install`. Then use `./serve` to preview, and `./check` to build and validate links the way CI does.
- Install Docker and run `docker run --rm --volume="${PWD}:/srv/jekyll" -p 4000:4000 -it jekyll/jekyll:3.8 jekyll serve --incremental --drafts --config _config.yml` from the root of this project

### Troubleshooting

You might run into an error when attempting to build the site. The first thing to check is `ruby -v` — the `Gemfile` requires 3.3 or a later 3.x, and a mismatch fails with a missing-bundler error that reads as unrelated. After that, check for a stale `Gemfile.lock` or `_site`.
