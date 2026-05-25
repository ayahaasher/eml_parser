"""Generates tests/fixtures/sample.zip with diverse mails. Run once to seed fixtures."""
from __future__ import annotations

import io
import zipfile
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path


FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"


def _eml_simple_zh() -> bytes:
    msg = EmailMessage()
    msg["From"] = "王经理 <wang@example.com>"
    msg["To"] = "张三 <zhang@example.com>, 李四 <li@example.com>"
    msg["Cc"] = "cfo@example.com"
    msg["Subject"] = "【季度报告】Q3 财务数据"
    msg["Date"] = formatdate(usegmt=True)
    msg["Message-ID"] = make_msgid(domain="example.com")
    msg.set_content("各位同事好，附件是 Q3 财务数据。\n\n— 王经理", charset="utf-8")
    return bytes(msg)


def _eml_html_inline() -> bytes:
    msg = EmailMessage()
    msg["From"] = "Mira <mira@example.com>"
    msg["To"] = "team@example.com"
    msg["Subject"] = "Q4 campaign — draft v0.3"
    msg["Date"] = formatdate(usegmt=True)
    msg["Message-ID"] = make_msgid(domain="example.com")
    msg.set_content("Plain fallback. See HTML.")
    msg.add_alternative(
        '<html><body><h1>Campaign</h1><p>Hi <b>team</b>,</p>'
        '<img src="cid:chart1"/></body></html>',
        subtype="html",
    )
    # tiny PNG (1x1 transparent)
    png = bytes.fromhex(
        "89504E470D0A1A0A0000000D49484452000000010000000108060000001F15C4"
        "890000000A49444154789C636000000000020001E5270A2C0000000049454E44AE426082"
    )
    msg.get_payload()[1].add_related(png, "image", "png", cid="<chart1>")
    return bytes(msg)


def _eml_japanese_attached() -> bytes:
    msg = EmailMessage()
    msg["From"] = "佐藤 <sato@example.jp>"
    msg["To"] = "山田 <yamada@example.jp>"
    msg["Subject"] = "会議の資料について"
    msg["Date"] = formatdate(usegmt=True)
    msg["Message-ID"] = make_msgid(domain="example.jp")
    msg.set_content("資料を添付します。よろしくお願いいたします。", charset="utf-8")
    msg.add_attachment(b"PDF stub bytes", maintype="application", subtype="pdf", filename="資料.pdf")
    return bytes(msg)


def _eml_plaintext_en() -> bytes:
    msg = EmailMessage()
    msg["From"] = "Jordan <jordan@example.com>"
    msg["To"] = "ops@example.com"
    msg["Subject"] = "Re: deployment plan v2"
    msg["Date"] = formatdate(usegmt=True)
    msg["Message-ID"] = make_msgid(domain="example.com")
    msg.set_content("LGTM, going to merge now.")
    return bytes(msg)


def _eml_minimal() -> bytes:
    msg = EmailMessage()
    msg["From"] = "noreply@aws.amazon"
    msg["To"] = "billing@example.com"
    msg["Subject"] = "AWS billing alert"
    msg["Date"] = formatdate(usegmt=True)
    msg["Message-ID"] = make_msgid(domain="aws.amazon")
    msg.set_content("80% of monthly budget used.")
    return bytes(msg)


def build_sample_zip(out: Path) -> Path:
    """sample.zip
       ├── inbox/
       │   ├── q3-report.eml         (Chinese, plain)
       │   ├── campaign.eml          (HTML + inline image)
       │   └── deploy.eml            (English plain)
       └── nested/
           └── jp-bundle.zip
               ├── meeting.eml       (Japanese + PDF attachment)
               └── billing.eml       (English minimal)
    """
    out.parent.mkdir(parents=True, exist_ok=True)

    # build nested zip in memory
    nested_buf = io.BytesIO()
    with zipfile.ZipFile(nested_buf, "w", zipfile.ZIP_DEFLATED) as nz:
        nz.writestr("meeting.eml", _eml_japanese_attached())
        nz.writestr("billing.eml", _eml_minimal())

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("inbox/q3-report.eml", _eml_simple_zh())
        zf.writestr("inbox/campaign.eml", _eml_html_inline())
        zf.writestr("inbox/deploy.eml", _eml_plaintext_en())
        zf.writestr("nested/jp-bundle.zip", nested_buf.getvalue())
    return out


if __name__ == "__main__":
    p = build_sample_zip(FIXTURE_DIR / "sample.zip")
    print(f"wrote {p} ({p.stat().st_size} bytes)")
