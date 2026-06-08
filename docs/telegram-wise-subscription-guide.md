# Telegram Subscription via Wise — Manual Activation Guide

A complete, no-business, no-gateway way to sell a recurring subscription through your
Telegram bot, collecting payments into a **personal Wise account** and activating users
by hand.

---

## 1. The model in one paragraph

A user signs up in your Telegram bot and is shown a way to pay (PayNow QR or your Wise
details). They pay into your personal Wise account. Wise emails you that money arrived,
showing the **sender's name and the amount**. You match that against the alert your bot
sent you when the link went out, then tap **Activate** in Telegram. The bot adds the user
to your private channel and records when their access expires. You — not a webhook — are
the bridge between "they paid" and "they're activated."

---

## 2. Key design decisions

- **No business registration.** A personal Wise account can receive, hold, and pay out
  with only personal identity verification.
- **No webhook / no automation of payment detection.** Personal Wise has no API or
  webhooks, so payment confirmation is manual. You accepted this trade.
- **Match by name (with a fallback).** The Wise email gives the payer's name + amount.
  You eyeball it against the bot's "pending" alert. When a name doesn't line up, you fall
  back to a screenshot or a reference code.
- **Wise as the hub, not a processor.** Wise takes no percentage cut on receiving; you
  keep essentially the full amount.

---

## 3. What you'll need (prerequisites)

1. A **personal Wise account** (verified).
2. A **Telegram bot** (you already have this) — its bot token from @BotFather.
3. A **private Telegram channel or group** that holds the paid content/community.
4. The bot must be an **admin** of that private channel (so it can create invite links and
   remove members).
5. An **admin chat** — your own DM with the bot, or a private "control" group — where the
   bot sends you alerts and the Activate buttons.
6. A small **data store** — SQLite, or even a Google Sheet, to track users and statuses.

---

## 4. One-time setup

### 4.1 Wise
1. Sign up at wise.com / the app and complete identity verification (passport or NRIC; in
   Singapore you can verify via Singpass/Myinfo in ~1 minute; proof of address may be
   requested).
2. Open the currency balances you expect: **SGD** (for local payers) and **USD** (for
   overseas payers). Each gives you local account details.
3. For SGD, note your **PayNow details / QR** that Wise provides — this is the
   lowest-friction way for Singapore payers to send money.
4. In **Settings → Notifications**, make sure **email notifications for incoming money**
   are on. These emails include the sender's name, amount, and currency.

### 4.2 Telegram
1. Create the private channel/group for paid members if you haven't.
2. Add your bot as an **administrator** with permission to invite users and remove members.
3. Decide your **admin chat** (your DM with the bot, or a private control group) and record
   its chat ID — the bot posts alerts there.

### 4.3 Bot
1. Wire up `/start` to begin the signup flow.
2. Store your Wise PayNow QR image and/or your payment instructions so the bot can send them.
3. Connect your data store (table schema in section 5).

---

## 5. Data the bot tracks

| Field           | Example                  | Purpose                              |
|-----------------|--------------------------|--------------------------------------|
| `telegram_id`   | 84727…                   | Who to message / add / remove        |
| `handle`        | @coolguy99               | Human-readable identifier            |
| `email`         | john@email.com           | Collected at signup; shown in alert  |
| `status`        | pending / active / expired | Source of truth for access         |
| `price`         | SGD 20                   | Amount expected                      |
| `link_sent_at`  | 2026-06-07 14:32         | When the link went out               |
| `paid_at`       | 2026-06-07 14:40         | Set when you activate                |
| `expiry_date`   | 2026-07-07               | When access lapses                   |

**Always key access off `status`, never off live channel membership.**

---

## 6. The end-to-end workflow

```mermaid
flowchart TD
    A[User joins the bot, shares email] --> B[Bot sends payment link / PayNow QR]
    B --> C[Bot alerts you: handle, email, amount, PENDING]
    B --> D[User pays via Wise / PayNow]
    D --> E[Wise emails you: sender name + amount]
    E --> F[You cross-check the name vs the alert]
    F --> G[You tap Activate in Telegram]
    G --> H[Bot grants access: invite link + sets expiry]
    H --> I[User joins the private channel]
```

### Phase A — User signs up and pays
1. User opens the bot and taps **Start**.
2. Bot asks for their **email** and confirms their Telegram handle.
3. Bot creates a `pending` record and replies with the **payment instructions**:
   - Singapore payers: your **PayNow QR** (they scan it in their own banking app).
   - Overseas payers: your **Wise account details** for their currency (a normal bank
     transfer), or your Wise payment-request link.
   - Include the exact amount and an **"I've paid"** button.
4. User pays from whatever app they normally bank with. (They do **not** need a Wise account.)

### Phase B — You're alerted
5. The moment the link is sent, the bot posts to your **admin chat**:
   > Link sent · @coolguy99 · john@email.com · SGD 20 · 14:32 · **PENDING**
   with **[Activate]** and **[Cancel]** buttons beneath it.

### Phase C — You confirm and activate
6. Wise emails you: *"You received SGD 20 from [sender name]."*
7. Cross-check the sender name (and amount/timing) against the pending alert.
8. Tap **[Activate]**. The bot then:
   - sets `status = active`, `paid_at = now`, `expiry_date = now + 30 days`;
   - generates a **one-time invite link** to your private channel (member limit 1);
   - DMs the link to the user with a welcome message;
   - confirms back to you in the admin chat.

---

## 7. The admin alert format

Keep everything needed for a one-glance match in a single line, plus action buttons:

```
Link sent · @handle · email · amount · time · PENDING
[ Activate ]   [ Cancel ]
```

On activation, the bot edits the same message to:

```
ACTIVE ✓ · @handle · email · paid 14:40 · expires 2026-07-07
```

---

## 8. How payers pay (and why they don't need Wise)

- **Singapore subscribers** → PayNow to your Wise SGD details. They scan the QR in their
  existing banking app. Instant, free, no new account. This will be most of your users.
- **Overseas subscribers** → ordinary bank transfer to your Wise local account details in
  their currency. Still no Wise account required. A Wise payment link, when opened by a
  non-Wise person, simply shows them the amount and the bank details to send to.

A user only needs Wise if you send a Wise-to-Wise request to a Wise contact — so don't use
that path; use PayNow / account details / the "Anyone" link instead.

---

## 9. Matching and reconciliation

- **Default:** match the **name** in the Wise email to the handle/email in the pending alert.
- **Fallback when the name doesn't line up** (paid from a differently-named or family
  account, or two identical amounts arrive close together):
  - Have the bot ask that user for a **payment screenshot**, or
  - Ask them to include a **short reference code** (their handle) in the transfer, or
  - As a last resort, assign that user a **unique amount** (e.g. SGD 20.07) so the deposit
    itself identifies them.
- Park any payment you can't immediately match as `unmatched` and resolve by hand.

---

## 10. Fees, limits, and money handling

- **Receiving:** free for PayNow and local-currency bank transfers. No percentage is
  skimmed — your SGD 20 lands as SGD 20.
- **Exceptions:** receiving **USD wire / SWIFT** carries a small fixed fee.
- **Conversion:** converting between currencies costs the mid-market rate **plus ~0.6–0.7%**.
- **Holding limit:** a Singapore personal Wise account can't hold more than about
  **SGD 20,000 equivalent at end of day** — sweep balances to your bank as they build.
- **INR note:** you can hold and pay out INR, but you **cannot receive INR into Wise**. INR
  is a payout currency only.

---

## 11. Edge cases to handle

- **Payment you can't match** → mark `unmatched`, prompt the user for a screenshot.
- **Wrong amount paid** → activate manually after a quick check; note the discrepancy.
- **User pays twice** → refund or extend their expiry; record it.
- **User leaves the channel then wants back in** → re-issue an invite based on their
  `status`, not on whether they're currently in the channel.
- **Activation missed** → the persistent `pending` alert + an admin `/pending` command are
  your safety net.

---

## 12. Renewals

1. A few days before `expiry_date`, the bot DMs the user a fresh payment link and posts a new
   `pending` alert to you.
2. On payment, you tap **Activate** again, which extends `expiry_date` by another period.
3. If it lapses, the bot removes the user from the private channel (or flags it for you).

Remember: there is **no auto-charge** with PayNow/Wise. Every renewal is a fresh push payment
and a fresh manual activation.

---

## 13. Limitations and when to upgrade

This setup is built for a lean, low-volume start. The realistic ceiling is **volume**: once
manual matching and monthly re-collection get tedious (typically a few dozen members), upgrade:

- **Register a sole proprietorship** (~SGD 115 via ACRA/BizFile — registering a name, not
  incorporating a company; you can keep using a personal bank account).
- Switch to **PayNow with auto-confirmation** via **HitPay** or **Stripe**, which give you a
  unique QR per payment, instant confirmation, **webhooks**, and recurring card billing.
- Your Telegram flow stays largely the same — only the "detect payment" step becomes automatic.

---

## 14. Optional: closing the loop (level-2 automation)

If you later want to remove even the manual tap without registering a business, you can
semi-automate using the **unique-amount** trick plus email parsing:

1. The bot assigns each pending user a unique amount (SGD 20.01, 20.02, …).
2. A Gmail filter forwards Wise "money received" emails to a small script (or Zapier/Make).
3. The script extracts the amount and calls your bot; the bot matches amount → pending user
   and auto-activates.

This is fragile (it breaks if Wise changes the email format), so keep the manual Activate
button as a backup.

---

## 15. Tax and compliance note

Registering or not does **not** change that subscription income is taxable wherever you're
resident — declare it. A personal account taking a steady stream of incoming business
payments can also eventually be flagged by your bank as business activity. This guide is
practical, not legal/tax advice; confirm specifics for your situation.

---

## 16. Build checklist

- [ ] Wise personal account verified; SGD + USD balances open; PayNow details noted.
- [ ] Email notifications for incoming money turned on.
- [ ] Private channel created; bot added as admin with invite + remove permissions.
- [ ] Admin chat chosen; chat ID recorded.
- [ ] Bot `/start` → collect email → send payment instructions + "I've paid" button.
- [ ] Bot posts pending alert with Activate / Cancel buttons.
- [ ] Activate handler: set status, expiry, one-time invite link, DM user, confirm to admin.
- [ ] Data store with the fields from section 5.
- [ ] `/pending` and `/active` admin commands.
- [ ] Expiry job: warn before expiry, remove on lapse, prompt renewal.
- [ ] Fallback path for unmatched payments (screenshot / reference / unique amount).
