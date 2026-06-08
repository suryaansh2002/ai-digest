# PAYMENTS.md — subscription billing & payment integration

How we charge for the product. **Status: BUILT (W1–W4) on branch `payments-wise-plan`; dormant
until `billing_enabled` is toggled ON.** Decided on **direct DBS PayNow** (no Wise intermediary) —
the bot shows a fixed-SGD-10 PayNow QR; payer pushes from their bank app; you confirm from the
DBS alert and tap Activate. Companion to [CLAUDE.md](../CLAUDE.md) and the reference
[telegram-wise-subscription-guide.md](telegram-wise-subscription-guide.md).

_Captured 2026-06-08; built 2026-06-09. Decision: PayNow-direct (DBS), not Wise._

**Built:** W1 config + `payments` collection + entitlement bypass (comp/admin/`COMP_CHAT_IDS`) +
`assets/paynow-10.jpeg` + `send_photo`; W2 onboarding pay step (QR + [✅ I've paid]); W3 admin
Activate/Cancel (admin-chat buttons + dashboard Payments tab) + `activate_subscription`; W4 daily
renewal/expiry job (`app/users/renewals.py`, on the scheduler — nudge before expiry, pause on lapse).
**To go live:** set `PAYNOW_ID` + `PAYNOW_PAYEE_NAME` + `ADMIN_KEY` in env, run `grandfather_existing()`
to comp current friends, then flip `billing_enabled` ON in the dashboard.

---

## 1. The decision in one paragraph
We sell a **$10/mo** (charged **SGD 10/mo**) subscription through the Telegram bot using **manual
Wise/PayNow** collection — **no payment gateway, no business registration, no webhook**. A user
finishes onboarding → the bot shows payment instructions (PayNow QR/VPA for SG; a Wise link for
overseas) + an **[✅ I've paid]** button → they push the payment from their own banking app → **Wise
emails you** "received SGD 10 from `<name>`" → you tap **Activate** (in your admin chat or the
dashboard) → the bot sets `paid.active` + a 30-day expiry → `is_entitled` turns true → the existing
daily + weekly deliveries flow to their DM. **You are the bridge between "they paid" and "they're
in."** Stripe is the documented upgrade for later (cards / international / volume).

---

## 2. Why this approach
- **Validation-stage, low volume.** Manual matching is fine for the first few dozen members; the
  guide's realistic ceiling is volume, not capability.
- **No business reg, ~zero fees.** A personal Wise account receives PayNow/bank transfers free; SGD
  10 lands as SGD 10. (Card via the Wise link costs ~1–3% — see §8.)
- **Fits what we already have.** "Activate" ≈ our existing `set_paid(chat_id, True)` + an expiry
  date; everything else (entitlement gating, delivery, dashboard, comp) is built.

---

## 3. Locked decisions
| Decision | Choice |
|---|---|
| Mechanism | **Manual Wise/PayNow** (push payment + manual Activate). No gateway/webhook. |
| Price | **SGD 10 / month**, 30-day period. |
| Access model | **DM-only**, entitlement-gated. **No private channel** (our value is DM digests + weekly PDF). |
| Activation surface | **Admin-chat alert with [Activate]/[Cancel]** + a dashboard **Payments** tab. |
| Trial | **Pay-first, no trial** (manual push has no card-on-file). A manual trial = a temporary `comp`. |
| Free users (you/admins/friends) | **`comp`** flag + a **`COMP_CHAT_IDS`** allowlist + **`admin:true`** auto-bypass. |
| Cards / international | **Not now** — Stripe later if demand shows (see §11). |

---

## 4. How it maps to the existing system
Most of the plumbing exists (on `main`):

| Concept | Already built |
|---|---|
| Source of truth for access | `accounts.status` + `is_entitled` (gates ALL delivery) |
| "Activate" a payer | `accounts.set_paid(chat_id, True)` + dashboard **Grant** |
| Billing on/off (live) | runtime **`billing_enabled`** flag (`app/runtime_flags.py`, dashboard Settings) |
| Free comps | **`comp`** flag (bypasses billing when ON) |
| Ban | **`disabled`** flag (blocked from bot, never entitled) |
| Admin alerts / control | admin chat (`telegram_chat_id`) + dashboard `/admin/ui` |
| Per-cycle payment record, pay step, expiry, renewals | **NEW — the work below** |

`is_entitled(account)` (current): not `disabled` · status `active` · (`paid.active` **or** `comp`)
when `billing_enabled()` is ON. The Wise flow is simply *how `paid.active` gets set* (manually).

**Key divergence from the reference guide:** it centres on a private channel (invite/remove). Our
value is delivered by **DM**, so "add/remove from channel" collapses to "`paid.active` →
`is_entitled` → they receive deliveries." No channel needed.

---

## 5. End-to-end flow
1. **Onboarding** (existing FSM): `/start` → editions → questionnaire → email → 6-digit code verify.
2. **Pay step** (NEW, only when `billing_enabled` ON): bot DMs PayNow QR/VPA (SG) + Wise link
   (overseas) + `SGD 10/mo` + **[✅ I've paid]**. Account → `pending_payment`. (No "pay later".)
3. **User pays** from their own bank/PayNow app → taps **✅ I've paid**.
4. **Bot alerts you** (admin chat) + writes a `pending` `payments` row:
   `PENDING · @handle · email · SGD 10 · 14:32` with **[Activate] [Cancel]**.
5. **You confirm:** Wise emails "received SGD 10 from `<name>`" → eyeball name/amount/time vs the
   alert → tap **[Activate]** (else **[Cancel]** / mark `unmatched`, ask for a screenshot).
6. **Bot activates:** `set_paid(active)`, `period_end = now+30d`, `paid_at`, payment→`active`,
   account→`active`, DMs the user "you're in — renews `<date>`", edits the alert to `ACTIVE ✓`.
7. **Delivery flows** (existing pipelines, unchanged): `is_entitled` true → daily routing
   (`deliver_daily`) includes them + the weekly PDF goes to DM + email.
8. **Renewal loop** (daily scheduler job, NEW): ~3 days before `period_end` → DM a fresh pay prompt
   + new pending alert; on lapse → `paid.active=false` (deliveries stop) + notify. **No auto-charge.**

---

## 6. Free / comp users (you, admins, friends)
Three mechanisms, all bypass billing even when ON:
- **`comp` flag** — per-account, one tap in the dashboard (**Make comp**). Best for ad-hoc friends.
- **`COMP_CHAT_IDS` allowlist** (env) — permanent internal users (you + co-founders); auto-entitled,
  **skip the pay step entirely**. *(to build)*
- **`admin:true`** — auto-bypass. *(to build: `is_entitled` treats admin as comp)*

⚠️ **Sequencing:** today `billing_enabled` is OFF so *everyone* is free. The moment you flip it ON,
only paid **+ comp/allowlist/admin** keep getting delivered — **comp your people *before* flipping it on.**

---

## 7. Data model
**New `payments` collection** — one row per billing cycle (the guide's §5 table):

| Field | Example | Purpose |
|---|---|---|
| `chat_id` | 84727… | who (account `_id`) |
| `handle` / `email` | @x / a@b.com | shown in the match alert |
| `amount` / `currency` | 10 / SGD | expected |
| `provider` | `wise` | keeps it provider-agnostic (Stripe later) |
| `status` | `pending\|active\|canceled\|unmatched` | cycle state |
| `link_sent_at` / `paid_at` / `period_end` | timestamps | timeline + expiry |

**Account additions:** new status **`pending_payment`** (between onboarded and active); reuse
`paid.active` + `paid.current_period_end` (= expiry). `comp`/`comp_note`/`disabled` already exist.

Everything is tracked in the DB and surfaced on the dashboard (pending queue, active subs,
expiring-soon, recent payments, revenue tally, per-user history). Nothing lives only in your head.

---

## 8. Wise / PayNow research findings (the important part)
Researched against Wise's own docs (sources below). Key conclusions:

### PayNow vs the Wise link — they are SEPARATE; the link does NOT offer PayNow
- **PayNow (direct):** share your **PayNow QR or VPA**; the SG payer pays **from their own banking
  app** ("any app that supports PayNow"). Works on a **personal** SGD account; they see "Wise
  Asia-Pacific Pte. Ltd." as recipient. **Lowest-friction for SG — free, instant.**
- **Wise request/payment link:** a non-Wise payer is offered **bank transfer + card only** — **PayNow
  is not a method on the link.** Personal accounts *can* make one (**Request money → "Anyone"**,
  includes a Wisetag QR; single-use links **expire in ~1 month**). The reusable "payment link"
  feature proper is **Wise Business**.
- ⇒ **To give SG users PayNow you MUST show the direct QR/VPA — it can't come from the link.**

### Card fees on the Wise link (corrected — no fat fixed fee)
Flat **% of the amount, no fixed per-transaction fee** on the link:
- **Domestic consumer card: ~1%** (Wise's own example: 100 GBP paid → 99 GBP arrives).
- **International consumer / business cards: ~2.9%**.
- The "**2.9% + $0.30**" figure floating around is a **different product** (US "Accept card payments"
  Business feature), **not** the request-money/payment link.

### Foreign payments via Wise
- Wise gives you **local account details per currency** (open USD/EUR/GBP/… balances) → an overseas
  payer makes a **domestic transfer in their currency**, lands in your Wise balance, no Wise account
  needed. Free for local-rail receipts.
- **SWIFT wire** (currencies w/o local details): small **fixed fee** + slow — **bad for a $10 charge.**
- **Conversion:** mid-market **+ ~0.4–0.7%**; you choose when to convert. SG personal **holding cap
  ~SGD 20k EOD** — sweep to your bank.
- **Wise still emails you on foreign receipts** → the manual Activate loop works identically.

### No API on personal Wise
Personal Wise has **no API/webhooks** — which is *why* confirmation is manual (by design). Wise's
Business API exists and is free to access (you pay normal transfer/FX fees), but needs a business
account; automating incoming-payment detection is really the **Stripe/HitPay** path.

### Net per-method on a SGD 10 charge
| Payer method | Fee | You net |
|---|---|---|
| PayNow (direct QR/VPA) | free | **SGD 10.00** |
| Bank transfer (via link) | free* | **SGD 10.00** |
| Card — domestic | ~1% | ~SGD 9.90 |
| Card — international/business | ~2.9% | ~SGD 9.71 |

\* except USD-wire / CAD-SWIFT. **Takeaway:** Wise manual is excellent for SG (PayNow, free, instant);
it does **not** scale to international micro-subscriptions — that's the Stripe boundary.

**Sources:**
[get paid with PayNow](https://wise.com/help/articles/3LvIisD8TEZoV2cgq4dgc4/how-do-i-get-paid-with-paynow) ·
[request money](https://wise.com/help/articles/2WvlZST6DiDMUBhyl1N4zM/how-do-i-request-money) ·
[paid by payment link](https://wise.com/help/articles/4qr3kkvIQlHNiD8BegEB4u/getting-paid-to-your-wise-business-by-payment-link) ·
[reusable payment links (card %)](https://wise.com/gb/blog/reusable-payments-links) ·
[receiving fees & limits](https://wise.com/help/articles/2978013/what-are-the-fees-and-limits-for-receiving-money) ·
[receive without sharing details](https://wise.com/help/articles/2978054/can-i-receive-money-without-sharing-my-wise-account-details)

---

## 9. Build plan
Config-driven so the pay step renders from whatever's set (PayNow and/or Wise link, both optional).

- **W1 — Config + data.** `sub_price`(10)/`sub_currency`("SGD")/`sub_period_days`(30); `paynow_id`
  (+ optional QR), `wise_link`/`wise_details`; `comp_chat_ids`. New **`payments`** collection;
  `pending_payment` status; `admin`-bypass in `is_entitled`.
- **W2 — Onboarding pay step** (gated by `billing_enabled` ON; OFF keeps today's free auto-activate):
  show instructions + **[✅ I've paid]** → create `pending` payment + admin alert.
- **W3 — Admin activation:** admin-chat **[Activate]/[Cancel]** (new `pay:` callback prefix; an
  admin-only notification, not a user command) → set_paid + expiry + DM user + edit alert. Mirror in
  the dashboard **Payments** tab.
- **W4 — Expiry + renewals:** daily scheduler job (warn T-3, lapse on expiry → stop delivery + notify).
- **W5 — Reconciliation fallbacks:** `unmatched` state + screenshot/reference; optional unique-amount.
- **W6 — Dashboard Payments view:** pending queue, expiring-soon, recent payments, revenue tally.

---

## 10. Provisioning needed (from the user)
- **PayNow ID** (the mobile/UEN Wise links to your SGD account) — required for the SG path. *(Confirm
  in the Wise app that PayNow **receiving** is enabled on the SGD balance, and use Wise's PayNow ID/QR
  — not a different bank's, or Wise won't be the one that emails you.)*
- *(optional)* PayNow **QR image** — bot upgrades text → photo when added.
- *(optional)* **Wise request link** and/or **Wise account details** — for overseas/bank/card.
- **SMTP** already provided (used for the 6-digit code + weekly PDF).
- **`ADMIN_KEY`** in Render env to use the dashboard (`/admin/ui`).

---

## 11. Upgrade path (when manual hurts)
Per the guide's §13: once manual matching + monthly re-collection get tedious (a few dozen members),
or you need **cards / reliable international / auto-renew**, add **Stripe** (or HitPay): hosted
Checkout (subscription + trial) + **webhooks** that auto-set `paid.active`. Keep the payment layer
**provider-agnostic** (`payments.provider`) so Stripe slots in as a second provider while Wise stays
the manual SG path — no rework of entitlement/delivery. Register a sole-proprietorship (~SGD 115 via
ACRA/BizFile) if the processor needs it.

---

## 12. To confirm
- Does a Wise **reusable** link exist on personal (vs single-use expiring monthly)? Affects whether
  one link can sit in config or must be re-minted.
- Exact current SG card % on the link (we have ~1% domestic / ~2.9% intl — verify at setup).
- Tax: subscription income is taxable regardless of business registration — declare it (guide §15).
