from filing_agent.answer import NOT_FOUND, Draft, resolve
from filing_agent.models import Chunk


def chunk(page: int) -> Chunk:
    return Chunk(
        id=f"c{page}",
        company="Infosys",
        year="FY2024-25",
        document="infosys_fy2025.pdf",
        page=page,
        section="",
        type="text",
        basis="unknown",
        text="made-up text",
    )


def test_pages_come_from_chunks_and_are_deduplicated() -> None:
    draft = Draft(found=True, answer="x", source_ids=["S2", "[S3]", "S99"])
    result = resolve(draft, [chunk(1), chunk(7), chunk(7)])

    assert result.found
    assert [c.page for c in result.citations] == [7]


def test_answer_without_a_valid_source_is_rejected() -> None:
    result = resolve(Draft(found=True, answer="x", source_ids=["S9"]), [chunk(1)])

    assert not result.found
    assert result.text == NOT_FOUND
