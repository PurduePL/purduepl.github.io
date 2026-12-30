"""Regenerate _data/publications.json from OpenAlex.

Run this by hand when the publications page needs refreshing, then review the
diff of _data/publications.json and commit it. The site only ever reads that
committed file; nothing contacts OpenAlex when the site builds or is viewed.

Each faculty file in _professors/ lists its OpenAlex author IDs on an
`openalex:` line, as do former faculty in _alumni/ (with `degree: "Prof"`). A
file without that line is skipped. (DBLP would be the natural source, but it
answers scripts with a bot-check page.) OpenAlex splits some people into several author
records and merges others with unrelated people who share their name, so:

  * list every record that is really the faculty member, and
  * a paper counts only if that person's authorship on it names Purdue, or
    names no institution at all, is a computer science paper, and dates from
    after they joined (the `date:` in their faculty file).

Artifacts come from DataCite, which registers Zenodo and Figshare DOIs, and,
for ACM papers, from Crossref, which registers ACM-hosted artifacts: any
software or dataset whose title contains a listed paper's title can be its
artifact link. (Artifacts are often credited to students alone, so they can't
be found through the faculty.) An arXiv preprint with a paper's title becomes
its arXiv link. Searching is slow, so each run reuses the last run's artifacts
and searches only for new papers and recent ones that had none;
--refresh-artifacts searches for them all again.

Only papers at INCLUDED_VENUES, below, are listed. The script prints the venues
it left out, so a missing paper is easy to trace.

ACM's artifact badges have to be added by hand, as no public source lists them.
Hand-added links (artifacts, slides, video, awards, ACM badges) live in
_data/publication_extras.yml, which the page reads directly, so this script
never touches it.

Run from collections/:  python3 generate_publications.py [--since YEAR] [--refresh-artifacts]
Set OPENALEX_API_KEY to use your own OpenAlex key; without one, requests share
a small free daily budget with everyone on your network.
"""

import argparse
import datetime
import glob
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from utils import USER_AGENT

PURDUE = "I219193219"  # OpenAlex ID of Purdue University West Lafayette
FOUNDED = 2016  # PurPL's first year; the list starts here by default
API = "https://api.openalex.org/works"
OUTPUT = "../_data/publications.json"
FIELDS = (
    "id,doi,title,publication_year,publication_date,type,primary_location,"
    "locations,biblio,authorships,best_oa_location,primary_topic"
)
PAPER_TYPES = {"article", "conference-paper", "proceedings-article", "book-chapter"}

# The page lists only papers from these venues, by the short names venue_of()
# gives. SIGPLAN_VENUES is every venue on https://www.sigplan.org/Conferences/
# (except PLMW, a mentoring workshop); the page can show those alone.
SIGPLAN_VENUES = {
    "POPL", "PLDI", "OOPSLA", "ICFP", "ASPLOS", "SPLASH", "Onward!", "CC", "CGO",
    "DLS", "GPCE", "ISMM", "LCTES", "Haskell", "HOPL", "MPLR", "PPoPP", "VEE",
    "CPP", "‹Programming›", "AEiC",
}
INCLUDED_VENUES = SIGPLAN_VENUES | {
    # Other PL and verification venues the group chose to include
    "ECOOP", "APLAS", "CAV", "SAS", "TACAS", "TOPLAS", "JFP",
    # CSRankings software engineering
    "ICSE", "FSE", "ASE", "ISSTA",
}

# Proceedings that publish several conferences as issues of one journal.
ISSUE_VENUES = {
    "Proceedings of the ACM on Programming Languages",
    "Proceedings of the ACM on Software Engineering",
    "Proceedings of the ACM on Management of Data",
}
# Venue names OpenAlex spells out. Long names also match as a case-insensitive
# prefix of the venue name. Names that end in "(ABBR)" need no entry.
SHORT_NAMES = {
    "ACM Joint European Software Engineering Conference and Symposium on the Foundations of Software Engineering": "FSE",
    "Proceedings of the CGO": "CGO",
    "The Art, Science, and Engineering of Programming": "‹Programming›",
    "ACM SIGPLAN International Symposium on New Ideas, New Paradigms, and Reflections on Programming": "Onward!",
    "Proceedings of the ACM SIGPLAN Symposium on Haskell": "Haskell",
    "ACM SIGPLAN International Haskell Symposium": "Haskell",
    "Ada-Europe International Conference on Reliable Software Technologies": "AEiC",
    "neural information processing systems": "NeurIPS",
    "International Conference on Learning Representations": "ICLR",
    "International Conference on Machine Learning": "ICML",
    "USENIX Security Symposium": "USENIX Security",
    "Network and Distributed System Security Symposium": "NDSS",
    "CHI Conference on Human Factors in Computing Systems": "CHI",
    "International Conference on Supercomputing": "ICS",
    "Proceedings - International Symposium on Computer Architecture": "ISCA",
    "IEEE Computer Society Conference on Computer Vision and Pattern Recognition": "CVPR",
    "IEEE Winter Conference on Applications of Computer Vision": "WACV",
    "Findings of the Association for Computational Linguistics: EMNLP": "Findings of EMNLP",
    "Findings of the Association for Computational Linguistics: ACL": "Findings of ACL",
    "Proceedings - IEEE International Conference on Robotics and Automation": "ICRA",
    "IEEE Robotics and Automation Letters": "RA-L",
    "IEEE Transactions on Computer-Aided Design of Integrated Circuits and Systems": "TCAD",
    "IEEE Transactions on Information Forensics and Security": "TIFS",
    "ACM Transactions on Embedded Computing Systems": "TECS",
    "Journal of Systems and Software": "JSS",
    "Computer": "IEEE Computer",
    "European Conference on Computer Systems": "EuroSys",
    "ACM SIGPLAN Symposium on Principles and Practice of Parallel Programming": "PPoPP",
    "Proceedings of the conference - Association for Computational Linguistics": "ACL",
    "Proceedings of the AAAI Conference on Artificial Intelligence": "AAAI",
    "Annual Computer Security Applications Conference": "ACSAC",
    "Transactions on machine learning research": "TMLR",
    "Foundations and Trends® in Programming Languages": "FnT PL",
    "Journal of Functional Programming": "JFP",
    "Proceedings of the VLDB Endowment": "PVLDB",
    "ACM Transactions on Programming Languages and Systems": "TOPLAS",
    "ACM Transactions on Software Engineering and Methodology": "TOSEM",
    "IEEE Transactions on Software Engineering": "TSE",
    "Empirical Software Engineering": "EMSE",
    "Communications of the ACM": "CACM",
    "Lecture notes in computer science": "LNCS",
    "Lecture notes in computer science book series": "LNCS",
    "ACM SIGPLAN Notices": "SIGPLAN Notices",
}


def read_front_matter(path):
    text = open(path, encoding="utf-8").read()
    match = re.match(r"---\n(.*?)\n---", text, re.S)
    fields = {}
    for line in (match.group(1) if match else "").splitlines():
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip().strip('"')
    return fields


def load_people():
    """Faculty with OpenAlex IDs, and the names of current and former students.

    Former faculty are the alumni files with `degree: "Prof"`."""
    faculty, students = [], set()
    alumni = sorted(glob.glob("_alumni/*.markdown"))
    for path in sorted(glob.glob("_professors/*.markdown")) + alumni:
        fm = read_front_matter(path)
        former = path in alumni
        if former and not fm.get("degree", "").startswith("Prof"):
            students.add(fm.get("title", ""))
            continue
        ids = re.findall(r"A\d+", fm.get("openalex", ""))
        if not ids:
            print(f"note: {path} has no openalex: IDs; skipping", file=sys.stderr)
            continue
        faculty.append({
            "slug": os.path.splitext(os.path.basename(path))[0],
            "name": fm["title"],
            "ids": ids,
            "joined": int(fm.get("date", "1900")[:4]),
            "former": former,
        })
    for path in glob.glob("_students/*.markdown") + glob.glob("_undergrads/*.markdown"):
        students.add(read_front_matter(path).get("title", ""))
    return faculty, students


def fetch_works(author_ids, since):
    """Every OpenAlex work by any of `author_ids` published since `since`."""
    works, per_page = [], 200
    filters = f"authorships.author.id:{'|'.join(author_ids)},from_publication_date:{since}-01-01"
    # Numbered pages, not cursor=: OpenAlex refuses cursor paging without an API key.
    for number in range(1, 50):
        params = {"filter": filters, "select": FIELDS, "per_page": per_page, "page": number}
        # Without a key, every caller on this IP shares one small daily budget.
        if os.environ.get("OPENALEX_API_KEY"):
            params["api_key"] = os.environ["OPENALEX_API_KEY"]
        page = get_json(f"{API}?{urllib.parse.urlencode(params)}", "OpenAlex request")
        if page is None:
            sys.exit("OpenAlex could not be reached; nothing was written.")
        works += page["results"]
        if len(page["results"]) < per_page:
            break
        time.sleep(0.2)  # stay well under OpenAlex's rate limit
    return works


def short_id(url):
    return (url or "").rsplit("/", 1)[-1]


LATEX = {r"\forall": "∀", r"\exists": "∃", r"\lambda": "λ", r"\to": "→", r"\times": "×"}


def clean_title(title):
    """Plain text: no HTML tags or entities, and inline TeX ($\forall$, \text{X}) rendered."""
    title = html.unescape(re.sub(r"<[^>]+>", "", title or ""))

    def untex(match):
        tex = re.sub(r"\\(?:text|mathrm|mathit|textsc)\{([^}]*)\}", r"\1", match.group(1))
        for command, symbol in LATEX.items():
            tex = tex.replace(command, symbol)
        return re.sub(r"[{}]", "", tex).replace(" ", "")

    title = re.sub(r"\$\$?(.+?)\$\$?", untex, title)
    return " ".join(title.split())


def title_key(title):
    """Normalize a title so a paper, its preprint, and its artifact compare equal."""
    key = re.sub(r"[^a-z0-9 ]", " ", clean_title(title).lower())
    key = re.sub(r"\b(technical report|extended version|full version)\b", " ", key)
    return " ".join(key.split())


def counts_for(work, person):
    """Whether `work` belongs on the page as `person`'s Purdue paper."""
    for authorship in work["authorships"]:
        if short_id(authorship["author"].get("id")) not in person["ids"]:
            continue
        institutions = {short_id(i.get("id")) for i in authorship.get("institutions", [])}
        if PURDUE in institutions:
            return True
        # Without dates for when former faculty left, only a named Purdue counts for them.
        if not institutions and not person["former"]:
            field = ((work.get("primary_topic") or {}).get("field") or {}).get("display_name")
            if field in (None, "Computer Science") and (work["publication_year"] or 0) >= person["joined"]:
                return True
    return False


def venue_of(work):
    source = (work.get("primary_location") or {}).get("source") or {}
    full = source.get("display_name") or ""
    issue = (work.get("biblio") or {}).get("issue") or ""
    if full in ISSUE_VENUES and re.fullmatch(r"[A-Z]+\d?", issue):
        return re.sub(r"\d$", "", issue), full
    if not full:
        return "Other", ""
    for name, short in SHORT_NAMES.items():
        # Short names like "Computer" must match whole; long ones may carry suffixes.
        if full == name or (len(name) > 20 and full.lower().startswith(name.lower())):
            return short, full
    match = re.search(r"\(([A-Z][\w/&+-]*(?:[ -][A-Z][\w/&+-]*)*)\)\s*$", full)
    return (match.group(1) if match else full.split("/")[0]), full


_crossref_cache = {}


def crossref(doi):
    """Crossref's record for `doi`, or None if Crossref can't be reached."""
    if doi not in _crossref_cache:
        found = get_json("https://api.crossref.org/works/" + urllib.parse.quote(doi), f"Crossref lookup of {doi}")
        _crossref_cache[doi] = (found or {}).get("message")
        time.sleep(0.1)
    return _crossref_cache[doi]


def series_venue(doi, venue):
    """The conference behind a venue that names a publisher or series, not a conference.

    OpenAlex files these under the wrong or a generic name, so:
      * ECOOP and other LIPIcs proceedings have the conference in the DOI
        (10.4230/LIPIcs.ECOOP.2023.1);
      * an LNCS volume's subtitle names it ("20th Asian Symposium, APLAS 2022, ...");
      * OpenAlex puts main-track ICSE papers under ICSE's companion, but
        Crossref's proceedings title says "Companion" only for the companion.
    """
    doi = (doi or "").removeprefix("https://doi.org/")
    lipics = re.match(r"10\.4230/lipics\.([a-z]+)\.\d{4}\.", doi, re.I)
    if lipics:
        return lipics.group(1).upper()
    if venue == "LNCS" and re.match(r"10\.1007/.+_\d+$", doi):
        volume = crossref(doi.rsplit("_", 1)[0]) or {}
        match = re.search(r"\b([A-Z][A-Za-z]*[A-Z]) \d{4}\b", " ".join(volume.get("subtitle") or []))
        return match.group(1) if match else venue
    if venue == "ICSE-Companion" and doi:
        container = " ".join((crossref(doi) or {}).get("container-title") or [])
        if "Software Engineering" in container and "Companion" not in container:
            return "ICSE"
    return venue


def pdf_link(work, venue_full):
    """An open-access PDF for `work`: OpenAlex's, or else the ACM Digital Library's
    for PACMPL, which is open access but often reaches OpenAlex without a PDF."""
    pdf = (work.get("best_oa_location") or {}).get("pdf_url")
    if pdf and pdf != landing_url(work):
        return pdf
    doi = (work.get("doi") or "").removeprefix("https://doi.org/")
    if venue_full == "Proceedings of the ACM on Programming Languages" and doi.startswith("10.1145/"):
        return "https://dl.acm.org/doi/pdf/" + doi
    return None


# Words by which a record filed as an article or "other" says it is an artifact.
ARTIFACT_WORDS = re.compile(r"\b(artifacts?|artefacts?|reproduction|replication|"
                            r"reproducibility|supplementary|companion)\b")


def get_json(url, what):
    """GET `url` as JSON, retrying server errors, rate limits and dropped
    connections; None (after a warning) if it still fails."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except (OSError, ValueError) as e:  # OSError covers HTTP errors and dropped connections
            if attempt == 3:
                print(f"warning: {what} failed ({e})", file=sys.stderr)
                return None
            # Back off longer each time; a rate limit (429) may say how long.
            wait = 5 * (attempt + 1)
            if isinstance(e, urllib.error.HTTPError) and (e.headers.get("Retry-After") or "").isdigit():
                wait = max(wait, int(e.headers["Retry-After"]))
            time.sleep(wait)


def person(name):
    """A name as a set of lowercased words, so "Bao, Yuyan" and "Yuyan Bao" compare equal."""
    return frozenset(title_key(name.replace(",", " ")).split())


def find_artifacts(title, key, year, doi, authors):
    """The artifact link, as a list of at most one, for the paper with this title.

    Candidates are ACM-hosted artifacts (Crossref datasets under 10.1145, for
    ACM papers) and Zenodo/Figshare records (DataCite). A candidate must
    contain the paper's whole title (or its main title, before the colon, when
    that is long enough to be distinctive: artifacts often drop the
    subtitle; such a match must also share an author with the paper,
    since a short main title can turn up in another paper's artifact), be
    dated from a year before the paper to two years after, and be filed as
    software or data or else
    call itself an artifact: uploaders sometimes file artifacts as articles,
    and a plain copy of the paper must not count. The page links one artifact: ACM's,
    since that is the one artifact evaluation reviewed, else the newest
    upload, by its "all versions" DOI."""
    if len(key) < 15:  # too short to match safely
        return []
    # Search by the main title, with straight apostrophes (a phrase search for
    # "We’ve" does not find "We've") and other punctuation dropped.
    main = clean_title(title).split(":")[0]
    main_key = title_key(main)
    if len(main_key) < 25 or len(main_key.split()) < 4:
        main, main_key = clean_title(title), key
    phrase = " ".join(re.sub(r"[^\w\s'-]", " ", main.replace("’", "'").replace("‘", "'")).split())
    candidates = []  # (rank, year, link)

    if (doi or "").startswith("10.1145/"):
        query = urllib.parse.urlencode({"query.bibliographic": phrase, "rows": 10,
                                        "filter": "prefix:10.1145,type:dataset",
                                        "select": "DOI,title,issued"})
        found = get_json(f"https://api.crossref.org/works?{query}", f"Crossref artifact search for {title!r}")
        for item in (found or {}).get("message", {}).get("items", []):
            issued = ((item.get("issued") or {}).get("date-parts") or [[None]])[0][0] or year
            if main_key in title_key(" ".join(item.get("title") or [])) and year - 1 <= issued <= year + 2:
                candidates.append((1, issued, "https://doi.org/" + item["DOI"].lower()))

    query = f'titles.title:"{phrase}"'
    found = get_json("https://api.datacite.org/dois?" + urllib.parse.urlencode({"query": query, "page[size]": 25}),
                     f"DataCite artifact search for {title!r}")
    for record in (found or {}).get("data", []):
        attributes = record["attributes"]
        record_title = title_key(" ".join(t.get("title", "") for t in attributes.get("titles", [])))
        if main_key not in record_title:
            continue
        if key not in record_title:  # main title only: confirm by author
            creators = {person(c.get("name", "")) for c in attributes.get("creators", [])}
            if not creators & {person(a) for a in authors}:
                continue
        kind = (attributes.get("types") or {}).get("resourceTypeGeneral")
        if kind not in ("Software", "Dataset") and not ARTIFACT_WORDS.search(record_title):
            continue
        published = attributes.get("publicationYear") or year
        if not year - 1 <= published <= year + 2:
            continue
        related = attributes.get("relatedIdentifiers") or []
        concept = next((r["relatedIdentifier"] for r in related if r.get("relationType") == "IsVersionOf"),
                       attributes["doi"])
        concept = re.sub(r"\.v\d+$", "", concept.lower().removeprefix("https://doi.org/"))  # Figshare versions
        candidates.append((0, published, "https://doi.org/" + concept))

    return [max(candidates)[2]] if candidates else []


def source_type(work):
    return (((work.get("primary_location") or {}).get("source")) or {}).get("type")


def landing_url(work):
    return work.get("doi") or (work.get("primary_location") or {}).get("landing_page_url")


def previous_artifacts():
    """Last run's papers, by DOI (or title key), for their artifact results."""
    try:
        with open(OUTPUT, encoding="utf-8") as f:
            papers = json.load(f)["papers"]
    except (OSError, ValueError, KeyError):
        return {}
    return {p.get("doi") or title_key(p["title"]): p for p in papers}


def build(faculty, students, since, previous):
    by_id = {}  # OpenAlex work ID -> work, across all faculty
    owners = {}  # OpenAlex work ID -> faculty slugs it counts for
    author_role = {}  # OpenAlex author ID -> faculty slug
    for person in faculty:
        works = fetch_works(person["ids"], since)
        kept = 0
        for work in works:
            by_id[work["id"]] = work
            # Repositories hold preprints, except Dagstuhl's, which publishes LIPIcs (ECOOP).
            published = source_type(work) != "repository" or "10.4230/lipics." in (work.get("doi") or "").lower()
            if work["type"] in PAPER_TYPES and published and counts_for(work, person):
                owners.setdefault(work["id"], []).append(person["slug"])
                kept += 1
        for author_id in person["ids"]:
            author_role[author_id] = person["slug"]
        print(f"{person['name']}: {kept} papers of {len(works)} works", file=sys.stderr)

    papers = {}  # title key -> paper; merges duplicate records of one paper
    excluded = Counter()  # venue -> papers left off the page
    for work_id, slugs in owners.items():
        work = by_id[work_id]
        venue, venue_full = venue_of(work)
        venue = series_venue(work.get("doi"), venue)
        if venue not in INCLUDED_VENUES:
            # Name a conference found by series_venue(), else OpenAlex's full name.
            excluded[venue if venue not in ("LNCS", "Other") else venue_full or venue] += 1
            continue
        key = title_key(work["title"])
        if key in papers:  # keep the first record, but credit every faculty member
            papers[key]["faculty"] = sorted(set(papers[key]["faculty"]) | set(slugs))
            continue
        authors = []
        for authorship in work["authorships"]:
            name = authorship["author"].get("display_name") or ""
            role = (
                "faculty" if short_id(authorship["author"].get("id")) in author_role
                else "student" if name in students
                else None
            )
            authors.append({"name": name, "role": role} if role else {"name": name})
        oa = work.get("best_oa_location") or {}
        papers[key] = {
            "title": clean_title(work["title"]),
            "year": work["publication_year"],
            "date": work.get("publication_date"),
            "venue": venue,
            "venue_full": venue_full,
            "sigplan": venue in SIGPLAN_VENUES,
            "authors": authors,
            "faculty": sorted(slugs),
            "doi": (work.get("doi") or "").removeprefix("https://doi.org/") or None,
            "url": landing_url(work),
            "pdf": pdf_link(work, venue_full),
            "artifacts": [],
            "arxiv": None,
        }

    # Attach preprints to the papers they share a title with.
    for work in by_id.values():
        key = title_key(work["title"])
        if work["type"] == "preprint" and key in papers and "arxiv" in (work.get("doi") or ""):
            papers[key]["arxiv"] = work["doi"]

    # Artifact searches are slow (DataCite takes seconds each), so reuse the
    # last run's results. Search again only for papers new to the list, and
    # for recent ones that had no artifact yet, since artifacts are often
    # uploaded after publication.
    recent = datetime.date.today().year - 1
    to_search = []
    for key, paper in papers.items():
        before = previous.get(paper["doi"] or key)
        if before is not None and (before.get("artifacts") or paper["year"] < recent):
            paper["artifacts"] = before.get("artifacts", [])
        else:
            to_search.append((key, paper))
    print(f"looking up artifacts for {len(to_search)} of {len(papers)} papers on DataCite and Crossref "
          f"(the rest reuse the last run's)...", file=sys.stderr)
    with ThreadPoolExecutor(max_workers=4) as pool:
        found = pool.map(lambda item: find_artifacts(item[1]["title"], item[0], item[1]["year"],
                                                     item[1]["doi"], [a["name"] for a in item[1]["authors"]]),
                         to_search)
        for (key, paper), artifacts in zip(to_search, found):
            paper["artifacts"] = artifacts

    # Venues left off, so whoever runs this can spot one INCLUDED_VENUES should name.
    print(f"left off {sum(excluded.values())} papers from other venues:", file=sys.stderr)
    for venue, count in excluded.most_common():
        print(f"  {count:3} {venue}", file=sys.stderr)

    ordered = sorted(papers.values(), key=lambda p: (p["date"] or "", p["title"]), reverse=True)
    listed = {slug for p in ordered for slug in p["faculty"]}
    return {
        "updated": datetime.date.today().isoformat(),
        "since": since,
        "faculty": [
            {"slug": p["slug"], "name": p["name"], **({"former": True} if p["former"] else {})}
            for p in faculty if p["slug"] in listed
        ],
        "papers": [{k: v for k, v in p.items() if v not in (None, [], False)} for p in ordered],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--since", type=int, default=FOUNDED,
                        help=f"earliest publication year to list (default: {FOUNDED}, when PurPL began)")
    parser.add_argument("--refresh-artifacts", action="store_true",
                        help="search for every paper's artifacts again instead of reusing the "
                             "last run's (slow: about 20 minutes)")
    args = parser.parse_args()

    faculty, students = load_people()
    previous = {} if args.refresh_artifacts else previous_artifacts()
    data = build(faculty, students, args.since, previous)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"wrote {len(data['papers'])} papers to {OUTPUT}; review with: git diff {OUTPUT}",
          file=sys.stderr)


if __name__ == "__main__":
    main()
