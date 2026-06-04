"""Hermetic tests for the in-house SMTP mailer's message assembly (pure part). The actual
SMTP send is I/O and not unit-tested."""
from app.mailer import _build_message


def test_build_message_sets_headers_and_html_alternative():
    msg = _build_message("to@x.com", "Your login link", "<p>hi <b>there</b></p>",
                         sender="Thout <from@x.com>", text="hi there")
    assert msg["To"] == "to@x.com"
    assert msg["From"] == "Thout <from@x.com>"
    assert msg["Subject"] == "Your login link"
    # both a text/plain and a text/html part exist
    types = {p.get_content_type() for p in msg.walk()}
    assert "text/plain" in types and "text/html" in types
    html_part = next(p for p in msg.walk() if p.get_content_type() == "text/html")
    assert "<b>there</b>" in html_part.get_content()


def test_build_message_attaches_pdf():
    msg = _build_message("to@x.com", "Your weekly", "<p>report</p>",
                         sender="from@x.com",
                         attachments=[("weekly.pdf", b"%PDF-bytes", "pdf")])
    atts = [p for p in msg.walk() if p.get_content_disposition() == "attachment"]
    assert len(atts) == 1
    assert atts[0].get_filename() == "weekly.pdf"
    assert atts[0].get_content_type() == "application/pdf"
    assert atts[0].get_payload(decode=True) == b"%PDF-bytes"
