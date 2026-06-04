import os
os.add_dll_directory(r"C:\msys64\mingw64\bin")
import asyncio
from app.config import settings, local_today
from app import telegram
from app.mailer import send_email
from app.profiles import SYNTHETIC_BUSINESS_PROFILES
from app.weekly import (collect_week_business, generate_weekly, render_weekly_email_cover,
                        render_weekly_pdf)
from app.weekly_qa import judge_report
from app.weekly_run import _bare_email


async def main():
    items = await collect_week_business()
    print("collected", len(items), "items")
    if not items:
        return
    report = await generate_weekly(SYNTHETIC_BUSINESS_PROFILES["founder_strategic"],
                                   items, profile_key="admin_preview")
    qa = await judge_report(report)
    print("QA passed:", qa["passed"], "| rubric:", qa["rubric"].get("scores"),
          "| grounding flags:", len(qa["grounding"].get("unsupported", [])))
    pdf = render_weekly_pdf(report)
    open("_weekly_preview.pdf", "wb").write(pdf)
    week_end = local_today().isoformat()
    fn = f"ai-weekly-{week_end}.pdf"
    to = _bare_email(settings.email_from)
    ok_e = await send_email(to, f"[Preview v2] Your Week in AI — {week_end}",
                            render_weekly_email_cover(report), attachments=[(fn, pdf, "pdf")])
    ok_t = await telegram.send_document(pdf, fn, caption=f"[Preview v2] Your Week in AI — {week_end}",
                                        chat_id=settings.telegram_chat_id)
    print(f"email -> {to}: {ok_e} | telegram: {ok_t} | pdf {len(pdf)}B")


asyncio.run(main())
