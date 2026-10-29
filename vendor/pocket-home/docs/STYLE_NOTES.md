# Style notes (mood reference only)

Source: 8 App Store screenshots of Peeps, saved locally in `docs/reference/` (git-ignored). Used only as a
mood and layout reference. Nothing from that app (art, text, icons, branding) is copied. I looked at
screenshots 01, 02, 05 and 06 closely (room, photo post, decorate sheet, character screen); the other four
(share life, widgets, mini-games, draw and guess) I only know by filename.

## Room and camera
- 3/4 top-down. Wall strip along the top with windows and wall decor, floor below, furniture seen slightly from above.
- Room is cropped to the phone width, so furniture looks large and chunky. Characters are ~2 tiles tall, rendered at a big integer zoom.
- A big round rug under the bed groups the furniture. Pets and teddies sit on it. Name labels are small dark rounded pills above avatars.
- Avatars have thick dark outlines, big heads, small bodies (chibi, about 1:1.5 head to body).

## HUD and navigation
- Top bar: round pill buttons (settings, camera) at the left, room name with a chevron in the centre, pills (history, chat) at the right.
- Below it, a row of friend avatars with a small score under each, plus an "Invite" tile with a code.
- Over the top of the room: translucent dark pills for currency and level (coin count, level, energy). Quest and Character shortcuts sit in a second row.
- No bottom tab bar in Peeps. We keep the spec's bottom tab bar, and borrow the pill-shaped HUD chips.

## Panels and sheets
- Bottom sheets with a drag handle, a round close button at the top left, a centred title, large radius (~24px).
- Shop/furniture sheet: search field, horizontally scrolling category chips (selected chip is dark navy with white text), 3-column grid of soft rounded cards with the sprite on top and a small label below.
- Decorate mode: X at the top left, check at the top right, centred title, sheet covers the lower half so the room stays visible.
- Photo post: photo in a rounded rectangle, caption pill overlaid on the bottom, coin reward shown above (+200 with a pixel coin), actions below (discard, send as a large round dark button, save).

## Colour (hex guesses)
- App chrome: pale lavender `#E4DCEF` / `#DDD3EC`. Text: deep indigo `#3A3A6A`. Active chip / primary button: `#3F3C73`.
- Marketing blue `#5B93FF`. Coin gold `#D9A21B` with `#8A5A12` shading. Wood furniture oranges and browns, soft cream floor `#E3C79A`.
- This is lighter and cooler than our `dusk` default. Our tokens stay as they are for now; we can add a light-lavender surface later if the app feels too dark.

## Type
- UI: rounded geometric sans (squarish, wide). Short labels, sentence case. Pixel font only for coin icons and big marketing text, not for body copy. This supports the spec's split: pixel display font for HUD numbers, readable sans elsewhere.

## Avatars and pets
- Avatars ~16x24 pixel sprites, layered customization (hat, face, outfit). v1 uses pre-made characters; layers are in the Backlog.
- Pets and companions are tiny, about 1 tile, on the rug.

## What we adopt
- Pill-shaped HUD chips floating over the room; room name in the top bar.
- Bottom sheets with a drag handle, round close button and category chips; 3-column soft cards in the shop.
- Photo post flow: caption overlay, big round send button, floating coin reward.
- Big chunky zoom on a small room so everything is readable on a phone.

## What we skip
- Levels, energy, gems, multiple currencies, chat, and friend lists. We are two people with one coin wallet.
- Their art, icons and wording. We use the packs in `docs/ASSETS.md`.
