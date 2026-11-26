"""PackagePreparer tests (offline). Fake writer, no network. Covers the file contract and that
nothing outside the artifacts folder is written."""

from gatekeeper.models import CandidateProfile
from gatekeeper.package import JOB_URL, prepare, render_package

PROFILE = CandidateProfile(resume_summary="AI architect", must_have_stack=["Python"])
JOB = {
    "id": 7,
    "linkedin_job_id": "4492129646",
    "title": "Enterprise AI & Automation Engineer",
    "company": "Bradken",
    "fit_score": 7,
    "rationale": "Strong agentic match.\nRate not stated.",
}


class FakeWriter:
    def __init__(self, text="Dear hiring team, I build agent systems."):
        self.text = text
        self.calls = []

    def draft(self, listing_text, profile):
        self.calls.append(listing_text)
        return self.text


def test_package_has_link_score_rationale_and_cover_note():
    md = render_package(JOB, "Cover body.")
    assert JOB_URL.format(job_id="4492129646") in md
    assert "Fit: 7/10" in md
    assert "Strong agentic match. Rate not stated." in md
    assert md.rstrip().endswith("Cover body.")


def test_prepare_writes_package_under_artifacts_per_job(tmp_path):
    writer = FakeWriter()
    path = prepare(job=JOB, description="Python, LangGraph.", profile=PROFILE,
                   writer=writer, artifacts_dir=tmp_path)
    assert path == tmp_path / "7" / "package.md"
    assert "Dear hiring team" in path.read_text(encoding="utf-8")
    assert writer.calls == ["Python, LangGraph."]


def test_prepare_writes_nothing_outside_artifacts_dir(tmp_path):
    prepare(job=JOB, description="x", profile=PROFILE, writer=FakeWriter(),
            artifacts_dir=tmp_path / "artifacts")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["artifacts"]


def test_cover_note_is_plain_text_without_placeholders():
    md = render_package(JOB, "Hello, I am a fit.")
    assert "[Name]" not in md and "[Company]" not in md


def test_ledger_packager_builds_package_from_ledger_row(ledger, make_raw, good_fit, tmp_path):
    """Graph seam: prepare(job_id) reads the ledger row and returns the written package path."""
    from gatekeeper.packager import LedgerPackager

    jid = ledger.insert_discovered(make_raw("PKG-1"))
    ledger.record_score(jid, good_fit, shortlisted=True)
    packager = LedgerPackager(ledger=ledger, writer=FakeWriter("Tailored note."),
                              profile=PROFILE, artifacts_dir=tmp_path)
    path = packager.prepare(jid)
    text = (tmp_path / str(jid) / "package.md").read_text(encoding="utf-8")
    assert path == str(tmp_path / str(jid) / "package.md")
    assert "Tailored note." in text
    assert "Fit: 9/10" in text
    assert JOB_URL.format(job_id="PKG-1") in text
