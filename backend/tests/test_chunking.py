from app import ingestion

# What PDF extraction really returns: hard-wrapped lines, no blank lines between paragraphs.
PDF_LIKE = "\n".join(
    ["Acme Policy", "1. Leave", "Employees accrue 21 days of leave per year and may carry over 6 days into the next", "year. Requests longer than five days need 30 days notice."]
    + [f"{i}. Section {i}" + "\nThis section explains rule number " + str(i) + " in some detail. It applies to every employee. Exceptions need written approval from a director." for i in range(2, 20)]
)


def test_pdf_style_page_is_split_into_target_sized_chunks():
    assert "\n\n" not in PDF_LIKE and len(PDF_LIKE) > 2000
    chunks = ingestion.chunk_page(PDF_LIKE, target=900, overlap=150)
    assert len(chunks) >= 3
    assert max(len(c) for c in chunks) <= 900 + 150 + 200   # target + overlap tail + one sentence slack
    assert "21 days of leave per year and may carry over 6 days into the next year." in " ".join(" ".join(c.split()) for c in chunks)


def test_numbered_headings_stay_attached_to_their_text():
    chunks = ingestion.chunk_page(PDF_LIKE, target=300, overlap=0)
    assert not any(c.rstrip().endswith(("1.", "2.", "3.", "10.")) for c in chunks)


def test_no_text_is_lost_when_splitting():
    flat = " ".join(PDF_LIKE.split())
    joined = " ".join(" ".join(ingestion.chunk_page(PDF_LIKE, target=400, overlap=0)).split())
    assert joined == flat


def test_code_blocks_and_normal_paragraphs_are_unchanged():
    text = "Short paragraph one.\n\nShort paragraph two.\n\n```py\n" + "x = 1\n" * 200 + "```"
    chunks = ingestion.chunk_page(text, target=300, overlap=0)
    assert any(c.startswith("```py") and c.rstrip().endswith("```") for c in chunks)
    assert "Short paragraph one." in chunks[0]


def test_run_on_sentence_without_punctuation_is_still_bounded():
    chunks = ingestion.chunk_page("word " * 1000, target=500, overlap=0)
    assert max(len(c) for c in chunks) <= 500 * 1.5 + 5