import json
from unittest.mock import patch

from paperfinder import cli
from paperfinder.sources import (
    CORE,
    DOAJ,
    Arxiv,
    Crossref,
    EuropePMC,
    OpenAlex,
    SemanticScholar,
    Unpaywall,
)
from paperfinder.sources.arxiv import parse_arxiv_xml
from paperfinder.sources.core import parse_core_json
from paperfinder.sources.crossref import parse_crossref_json
from paperfinder.sources.doaj import parse_doaj_json
from paperfinder.sources.europepmc import parse_europepmc_json
from paperfinder.sources.openalex import parse_openalex_json
from paperfinder.sources.semanticscholar import parse_s2_json
from paperfinder.sources.unpaywall import parse_unpaywall_pdf


def test_parse_arxiv_xml():
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
      <entry>
        <id>http://arxiv.org/abs/2401.12345v1</id>
        <published>2024-01-10T00:00:00Z</published>
        <title>Bone Density in Spaceflight</title>
        <summary>Microgravity reduces bone mineral density across crew members during orbital missions.</summary>
        <link rel="related" type="application/pdf" title="pdf" href="http://arxiv.org/pdf/2401.12345v1"/>
        <arxiv:doi>10.1000/arxiv.1</arxiv:doi>
        <arxiv:journal_ref>Acta Astronautica</arxiv:journal_ref>
      </entry>
    </feed>"""
    rows = parse_arxiv_xml(xml)
    assert len(rows) == 1
    assert rows[0].title == "Bone Density in Spaceflight"
    assert rows[0].year == 2024
    assert rows[0].pdf_url == "http://arxiv.org/pdf/2401.12345v1"
    assert rows[0].doi == "10.1000/arxiv.1"
    assert rows[0].is_oa is True
    assert rows[0].citations is None


def test_parse_europepmc_json():
    payload = {
        "resultList": {
            "result": [
                {
                    "id": "123",
                    "source": "MED",
                    "title": "Spaceflight Bone Loss",
                    "abstractText": "<p>Abstract text here.</p>",
                    "pubYear": "2023",
                    "journalTitle": "npj Microgravity",
                    "doi": "10.1000/epmc.1",
                    "citedByCount": 14,
                    "language": "eng",
                    "isOpenAccess": "Y",
                    "pubTypeList": {"pubType": ["research-article"]},
                    "fullTextUrlList": {
                        "fullTextUrl": [
                            {"documentStyle": "pdf", "availabilityCode": "OA", "url": "https://europepmc.org/x.pdf"}
                        ]
                    },
                }
            ]
        }
    }
    rows = parse_europepmc_json(json.dumps(payload).encode())
    assert len(rows) == 1
    assert rows[0].abstract == "Abstract text here."
    assert rows[0].citations == 14
    assert rows[0].pdf_url == "https://europepmc.org/x.pdf"
    assert rows[0].is_oa is True


def test_parse_crossref_strips_jats():
    payload = {
        "message": {
            "items": [
                {
                    "title": ["Bone &amp; Microgravity"],
                    "abstract": "<jats:p>JATS &amp; XML <jats:italic>cleaned</jats:italic>.</jats:p>",
                    "issued": {"date-parts": [[2022, 5, 1]]},
                    "container-title": ["Space Bio"],
                    "DOI": "10.1000/CR.1",
                    "is-referenced-by-count": 7,
                    "type": "journal-article",
                    "license": [{"URL": "https://creativecommons.org/licenses/by/4.0/"}],
                    "link": [{"content-type": "application/pdf", "URL": "https://example.org/p.pdf"}],
                }
            ]
        }
    }
    rows = parse_crossref_json(json.dumps(payload).encode())
    assert len(rows) == 1
    assert rows[0].title == "Bone & Microgravity"
    assert rows[0].abstract == "JATS & XML cleaned ."
    assert rows[0].doi == "10.1000/cr.1"
    assert rows[0].is_oa is True
    assert rows[0].pdf_url == "https://example.org/p.pdf"


def test_parse_doaj_openalex_s2_core_unpaywall():
    doaj_raw = json.dumps({
        "results": [{
            "bibjson": {
                "title": "DOAJ Paper",
                "abstract": "Open access journal abstract.",
                "year": "2024",
                "journal": {"title": "OA Journal", "language": ["EN"]},
                "identifier": [{"type": "doi", "id": "10.1000/doaj.1"}],
                "link": [{"type": "fulltext", "content_type": "PDF", "url": "https://journal.org/a.pdf"}],
            }
        }]
    }).encode()
    assert parse_doaj_json(doaj_raw)[0].is_oa is True
    assert parse_doaj_json(doaj_raw)[0].pdf_url == "https://journal.org/a.pdf"

    oa_raw = json.dumps({
        "results": [{
            "display_name": "OpenAlex Paper",
            "abstract_inverted_index": {"Bone": [0], "density": [1], "declines": [2]},
            "publication_year": 2024,
            "doi": "https://doi.org/10.1000/oa.1",
            "cited_by_count": 21,
            "is_retracted": False,
            "type": "article",
            "language": "en",
            "open_access": {"is_oa": True},
            "best_oa_location": {"pdf_url": "https://oa.org/paper.pdf"},
            "primary_location": {"source": {"display_name": "Nature Space"}},
        }]
    }).encode()
    oa_rows = parse_openalex_json(oa_raw)
    assert oa_rows[0].abstract == "Bone density declines"
    assert oa_rows[0].pdf_url == "https://oa.org/paper.pdf"

    s2_raw = json.dumps({
        "data": [{
            "title": "S2 Paper",
            "abstract": "Graph models.",
            "year": 2023,
            "venue": "ICML",
            "externalIds": {"DOI": "10.1000/s2.1"},
            "citationCount": 9,
            "isOpenAccess": True,
            "openAccessPdf": {"url": "https://s2.org/p.pdf"},
            "publicationTypes": ["JournalArticle"],
        }]
    }).encode()
    assert parse_s2_json(s2_raw)[0].citations == 9

    core_raw = json.dumps({
        "results": [{
            "title": "CORE Paper",
            "abstract": "Aggregated OA.",
            "yearPublished": 2021,
            "journals": [{"title": "CORE J"}],
            "doi": "10.1000/core.1",
            "downloadUrl": "https://core.ac.uk/p.pdf",
            "language": {"code": "en"},
        }]
    }).encode()
    assert parse_core_json(core_raw)[0].pdf_url == "https://core.ac.uk/p.pdf"

    unpaywall_raw = json.dumps({
        "best_oa_location": {"url_for_pdf": "https://repo.org/open.pdf"},
        "oa_locations": [],
    }).encode()
    assert parse_unpaywall_pdf(unpaywall_raw) == "https://repo.org/open.pdf"


def test_unpaywall_rejects_placeholder_email():
    u = Unpaywall(email="user@example.com")
    with patch("paperfinder.sources.unpaywall.http_get_with_status") as mock_get:
        assert u.resolve("10.1000/abc") is None
        mock_get.assert_not_called()


def test_missing_api_keys_degrade_cleanly():
    for cls in (OpenAlex, SemanticScholar, CORE):
        src = cls(api_key=None)
        with patch.dict("os.environ", {}, clear=True):
            src.api_key = None
            assert src.search("bone density", 5) == []
            assert src.last_error == "missing api_key"


def test_source_cache_and_failure_never_raise(tmp_path):
    sample_json = json.dumps({
        "results": [{
            "bibjson": {
                "title": "Cached DOAJ",
                "abstract": "Abstract for caching test.",
                "year": "2024",
                "journal": {"title": "OA", "language": ["EN"]},
                "identifier": [{"type": "doi", "id": "10.1000/c.1"}],
                "link": [],
            }
        }]
    }).encode()
    src = DOAJ(use_cache=True, cache_dir=str(tmp_path))
    with patch("paperfinder.sources.base.http_get_with_status", return_value=(sample_json, None)) as m:
        first = src.search("bone", 5)
        assert len(first) == 1 and src.last_cached is False
        assert m.call_count == 1
        second = src.search("bone", 5)
        assert len(second) == 1 and src.last_cached is True
        assert m.call_count == 1  # served from disk cache

    # Dead source returns [] and sets last_error
    dead = EuropePMC(tries=1)
    with patch("paperfinder.sources.base.http_get_with_status", return_value=(None, "429")):
        assert dead.search("bone", 5) == []
        assert dead.last_error == "429"


def test_cli_exit_codes_and_calibrate():
    assert cli.main(["--topic", "   "]) == 2
    assert cli.main(["--topic", "bone", "--top", "0"]) == 2
    assert cli.main(["--calibrate", "--embedder", "tfidf"]) == 0
    with patch("paperfinder.sources.base.http_get_with_status", return_value=(None, "503")):
        assert cli.main(["--topic", "bone density", "--sources", "arxiv", "--quiet"]) == 3


def test_authors_parsing_across_sources():
    ax = parse_arxiv_xml(b"""<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
      <entry><id>http://arxiv.org/abs/2401.1</id><published>2024-01-01T00:00:00Z</published>
      <title>T</title><summary>S</summary>
      <author><name>Ada Lovelace</name></author><author><name>Alan Turing</name></author>
      </entry></feed>""")
    assert ax[0].authors == ["Ada Lovelace", "Alan Turing"]

    ep = parse_europepmc_json(json.dumps({
        "resultList": {"result": [{"title": "T", "authorString": "Zhang W, Smith J."}]}
    }).encode())
    assert ep[0].authors == ["Zhang W", "Smith J"]

    cr = parse_crossref_json(json.dumps({
        "message": {"items": [{"title": ["T"], "author": [{"given": "Grace", "family": "Hopper"}]}]}
    }).encode())
    assert cr[0].authors == ["Grace Hopper"]

    dj = parse_doaj_json(json.dumps({
        "results": [{"bibjson": {"title": "T", "author": [{"name": "Marie Curie"}]}}]
    }).encode())
    assert dj[0].authors == ["Marie Curie"]

    oa = parse_openalex_json(json.dumps({
        "results": [{"display_name": "T", "authorships": [{"author": {"display_name": "Katherine Johnson"}}]}]
    }).encode())
    assert oa[0].authors == ["Katherine Johnson"]

    s2 = parse_s2_json(json.dumps({
        "data": [{"title": "T", "authors": [{"name": "Linus Pauling"}]}]
    }).encode())
    assert s2[0].authors == ["Linus Pauling"]

    co = parse_core_json(json.dumps({
        "results": [{"title": "T", "authors": [{"name": "Rosalind Franklin"}]}]
    }).encode())
    assert co[0].authors == ["Rosalind Franklin"]
