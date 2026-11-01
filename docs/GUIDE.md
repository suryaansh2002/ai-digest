# How Pocket Home works

Pocket Home is a tiny shared pixel room for exactly two people. You both live in the same room, decorate it, look after pets, and swap a photo every day. Everything you do earns or spends **coins** that you share.

## The big picture

- **One room, two people.** One of you creates the room and gets a 6-character invite code. The other joins with it. A third person can never join.
- **One shared wallet.** Coins belong to the room, not to either of you.
- **Five tabs:** Room, Quests, Feed, Pets and Shop. The gear in the top right opens Settings.
- **It's live.** When your partner walks, decorates, buys something, posts a photo or feeds a pet, you see it within a second or two.

## Everything you can do, at a glance

| Area | What you can do | Where |
|---|---|---|
| **Room** | Walk around together, see your partner live, tap pets | Room tab |
| **Decorate** | Move, flip and store furniture; change walls and floors | Room tab, Edit button |
| **Shop** | Buy furniture, decor, food and eggs with coins | Shop tab |
| **Daily photo** | Post photos from your day (anything goes, up to 5); your first one earns coins and grows your streak | Quests tab |
| **Feed** | Browse every photo, react with ❤️ 😂 😮 🥹 🔥, view full-screen | Feed tab |
| **Pets** | Hatch eggs, name pets, feed them, watch them wander | Pets tab |
| **Notifications** | Get a nudge when your partner posts, and a daily reminder | Settings |
| **Nudge** | Send your partner a sweet preset message like "thinking of you" | Room tab, Nudge button |
| **Make it yours** | Name, accent colour, character, sound, animations | Settings |
| **Offline** | Open a saved copy of your room with no signal | Automatic |
| **Install** | Put it on your home screen like an app | Settings |

### Every option in one place

| Option | Choices | Default | Where |
|---|---|---|---|
| Character | Luke, Max, Chloe, Ella | the one you picked at sign-up | Settings |
| Accent colour | 5 colours | the first | Settings |
| Display name | up to 40 characters | what you signed up with | Settings |
| Sound effects | on / off | **on** | Settings |
| Animations | follow my device / reduce / always animate | follow my device | Settings |
| Notifications | on / off, per device | off | Settings |
| Wall and floor | any you own (free) | the starter ones | Room tab, Edit |
| Photo caption | up to 200 characters, optional | none | Quests tab |

## Getting started

1. Open the app and tap **Create an account** (name, email, password).
2. First person: tap **Create our room**, then open **Settings** (the gear) and share the **invite code**.
3. Second person: create an account, enter the code under **Join with a code**, and tap **Join room**.
4. You both land in the same room. A green square in the top bar means your partner is online.
5. When you're both in, turn off public sign-ups in your Supabase dashboard (Settings reminds you).

## The Room tab

- **Walk around:** tap or click any free floor tile and your character walks there along a path. On a computer you can also use **W A S D** or the **arrow keys**.
- **Walls, furniture and the wall edge** block you. Rugs don't.
- **Your partner** appears as a second character with a name label and a coloured ring (their accent colour). If they close the app, their character disappears.
- **Pets** wander around by themselves. Tap one to open its details.
- **Top bar:** the room name, a green square when your partner is online, your coins, your streak and the gear for Settings.

## Coins: how to earn and spend

Every new room starts with **200 coins**.

| What you do | Coins |
|---|---|
| Post your first photo of the day | +10 |
| Post another photo the same day (up to 5 a day) | nothing, just for fun |
| Your partner also posts the same day | +20 extra (paid to whoever posts second, so that post earns 30) |
| Every 7th day in a row that you both post | +50 extra on top of that |
| Buy furniture, decor, food or an egg | spend the item's price |
| Change a wall or floor | free |
| Move, flip or store furniture | free |

Coins are only ever added or removed by the server, so nobody can cheat them, including you.

### A typical week

- Day 1: you post (+10). Your partner posts later (+30). Total +40 and your streak becomes **1**.
- Days 2 to 6: same again, +40 a day, streak climbs to 6.
- Day 7: you post (+10), your partner posts (+10 +20 +50 = +80). Total +90.
- If you skip a whole day, the streak shows 0 until the next day you both post. Your best streak is remembered.

## Daily photos (Quests tab)

- There's **no theme or prompt**. Each day, share **any photo from your day**: a random moment, your view, your lunch, anything.
- Tap **Take photo**. On a phone this opens the camera (or your photo library). Add an optional caption (up to 200 characters), then **Post**.
- You can post **up to 5 photos a day**. Only your **first** one earns coins and counts for the streak; extras are just for sharing. A day starts and ends at midnight in the room's timezone, not yours.
- Your photo is **shrunk on your phone** before upload (long edge 1600 pixels, about half a megabyte) and location data is removed.
- The Quests card shows who has posted and your **streak** (the flame).
- Photos are **private**. Only the two of you can see them, through links that expire after about an hour.

## The Feed tab

- All photos from both of you, newest day first, with the caption, who posted and when.
- Tap a photo to see it full-screen.
- **React** with one of five emoji: ❤️ 😂 😮 🥹 🔥. You get **one reaction per photo**. Tap a different one to switch, or tap the same one again to remove it. You **can't react to your own photos**, but you can see the reactions your partner leaves on them.
- **Post to peek:** your partner's photos from **today** stay hidden until you've posted your own. Earlier days are always visible. (This is the `REVEAL_AFTER_POSTING` setting in the code.)

## Decorating your room

1. Tap **Edit room** (bottom right of the Room tab). Walking is switched off while you edit.
2. **Place something new:** tap **Inventory**, pick an item, then tap or drag in the room to choose a spot. It glows **green** where it fits and **pink** where it doesn't, and tells you why. Tap **Place item**.
3. **Move something:** tap it (its name shows at the bottom as "Selected: ..."), then drag it. It snaps to the grid and saves when you let go.
4. **Flip** mirrors it. **Store** puts it back in your inventory.
5. Tap **Done** when you've finished.

Rules the room enforces:

- Floor furniture stays on the floor, and wall items (paintings, windows, mirrors) stay on the wall.
- Two things of the same kind can't overlap. Furniture can sit on **rugs**, and rugs never block walking.
- You can't put furniture on a character, and you can't seal off part of the floor, so nobody can ever get trapped.
- If you and your partner edit at once, the **last change wins**. If they move what you're dragging, your drag cancels.

**Walls and floors** are changed in the Shop (Walls and Floors tabs). They're free and change for both of you straight away.

## The Shop tab

Tabs: **Furniture, Decor, Walls, Floors, Food, Eggs**.

- Each card shows the price. **Buy** is greyed out if you can't afford it and says why.
- Bought furniture and decor goes into your **Inventory** (open it from Edit room). Food goes into the **Fridge** (Pets tab).
- Four starter pieces (a bed, a sofa, a table and a plant) are already in your room for free.

<!-- CATALOG:START -->
## Everything you can buy

### Furniture

| Item | Price | Size (tiles) |
|---|---|---|
| Cream bed | 90 | 3x2 |
| Red daybed | 80 | 2x2 |
| Tall cream bed | 110 | 2x3 |
| Tall blue bed | 130 | 3x3 |
| Cream sofa | 100 | 3x2 |
| Tan loveseat | 70 | 2x2 |
| Oak table | 60 | 3x2 |
| Long bench | 40 | 3x1 |
| Round stool | 15 | 1x1 |
| Bookshelf | 70 | 2x2 |
| Full bookshelf | 70 | 2x2 |
| Wardrobe | 120 | 2x2 |
| Small dresser | 50 | 2x1 |
| Wide dresser | 65 | 2x1 |
| Brick fireplace | 180 | 2x2 |

### Decor on the floor

| Item | Price | Size (tiles) |
|---|---|---|
| Small plant | 20 | 1x1 |
| Palm | 35 | 1x1 |
| Cream lamp | 25 | 1x1 |
| Blue lamp | 25 | 1x1 |
| Globe | 30 | 1x1 |
| Standing mirror | 45 | 1x1 |

### Rugs (you can walk over these)

| Item | Price | Size (tiles) |
|---|---|---|
| Blue and gold rug | 60 | 3x4 |
| Red and gold rug | 60 | 4x3 |
| Small blue rug | 25 | 2x1 |

### Wall decor

| Item | Price | Size (tiles) |
|---|---|---|
| Sunset painting | 30 | 2x1 |
| Lake painting | 30 | 2x1 |
| Forest painting | 25 | 1x1 |
| Goldfish picture | 25 | 1x1 |
| Aquarium picture | 25 | 1x1 |
| Curtain window | 60 | 2x2 |
| Red window | 40 | 2x1 |
| White window | 40 | 2x1 |
| Gold mirror | 30 | 1x1 |

### Food

| Item | Price | Fills a pet by |
|---|---|---|
| Berry treat | 5 | 25% |
| Bread roll | 5 | 25% |
| Cookie | 8 | 35% |
| Cake slice | 12 | 50% |

### Eggs

| Item | Price | Hatches in |
|---|---|---|
| Forest egg | 50 | 30 minutes |

### Walls and floors (free)

Walls: Terracotta wall, Sunny wall, Mint wall, Wood panel wall.

Floors: Cream tiles, Red brick, Teal tiles, Grey stone.

Starter pieces (free, already in your room): Cozy bed, Little sofa, Small table, Leafy plant.
<!-- CATALOG:END -->

## Pets

### Getting a pet

1. Buy a **Forest egg** in the Shop (50 coins).
2. It appears in the **Nursery** on the Pets tab with a **30 minute** countdown. Both of you can see it.
3. When it's ready, tap **Hatch**. The **server** picks the pet at random, so nobody can rig it.
4. A reveal shows your new pet and how rare it is. If your partner has the app open they see it too.

### The pets and their odds

| Pet | Rarity | Chance per egg |
|---|---|---|
| Dog | common | 22% |
| Fox | common | 16% |
| Squirrel | common | 12% |
| Frog | common | 10% |
| Doe | common | 10% |
| Owl | uncommon | 10% |
| Snow fox | uncommon | 5% |
| Blue frog | uncommon | 5% |
| Grey squirrel | uncommon | 5% |
| Golden doe | rare | 2% |
| Midnight owl | rare | 2% |
| Shadow fox | rare | 1% |

You can have several pets, including more than one of the same kind.

### Looking after them

- Each pet has a **fullness** bar. It drops about **4% an hour** (one point every 15 minutes).
- **Happy** at 60% or more, **fine** from 30% to 59%, **hungry** below 30%. A hungry pet shows a 🍖 above it in the room.
- **Pets never die or run away.** Hunger only changes their mood.
- **Feed** a pet by tapping it (in the room or on the Pets tab) and choosing food from your Fridge. Fullness goes up by the food's value (maximum 100%).
- Tap a pet's name to **rename** it. You both see the new name.
- Pets wander, pause, and sometimes curl up with a 💤. They avoid furniture. If you place furniture on one, it hops to a free tile.

## Settings

Open it with the gear in the top right.

- **Room:** the name, the invite code (with a Copy button) and who is in it.
- **Your profile:** your display name, your **accent colour** (the glowing ring under your character, your name tag in the room, and your name tag and the edge of your cards in the Feed) and your **character** (Luke, Max, Chloe or Ella). Your partner sees changes live.
- **Sound:** short sound effects for coins, buying, placing things and hatching. They are **on by default**. Switch them off any time here. On iPhone, sound starts after your first tap.
- **Motion:** follow your device setting, always reduce animations, or always allow them.
- **Notifications:** turn push notifications on or off for this device (see below).
- **Install this app:** how a PWA gets onto your home screen, with the iPhone steps (Share, Add to Home Screen, Add).
- **About:** the app version and art credits.

## Notifications

Pocket Home can send you three kinds of notification:

- **Your partner posted:** a few seconds after they post their first photo of the day (extra photos don't send one). Tapping it opens the Feed.
- **Daily reminder:** once a day, **only if you haven't posted yet**. Tapping it opens the Quests tab. If you've already posted, you won't get one.
- **A nudge from your partner:** a short sweet message they chose on purpose (see below). Tapping it opens the room.

**Sending a nudge:** on the Room tab, tap **Nudge** (bottom left) and pick one of four messages: *Thinking of you*, *Miss you*, *Sending a hug* or *You've got this*. You can't type your own. Your partner gets it as a notification if they turned notifications on; if they haven't, nothing happens and you won't be told. The button needs a connection and the notification server, so if it can't send you'll see a short message and can try again.

**Turning them on:** Settings → Notifications → **Turn notifications on**, then allow when your phone asks. It's per device, and you can turn it off the same way any time.

- **iPhone:** notifications only work in the **installed** app (see below), not in a Safari tab. Open Pocket Home from its home-screen icon first. Delivery on iPhone is **best-effort**: iOS can delay or drop a notification, so the Feed is always the real source of truth.
- **If the app is open and in view**, you won't get a notification. You'll see the in-app message instead.
- **Your photos are never in a notification**, only the words.
- **Posting never depends on notifications.** If the notification server is asleep or down, your post still goes through and you earn your coins. Only the nudge is lost.

## Using it without a connection

- If you open the app with no signal, it shows the **last saved copy** of your room, pets and photos list.
- A banner says you're offline. Anything that needs the network (buying, posting, feeding, editing) is switched off until you're back.
- Photos themselves aren't saved offline, only the list.
- When the connection returns, the app refreshes by itself.

## Putting it on your phone (iPhone)

Pocket Home is a **PWA** (progressive web app), so there is no App Store. The browser does the install. You get a home-screen icon that opens the app full-screen, with no browser bars.

**On iPhone (Safari only):**

1. Open the app's address in **Safari**.
2. Tap the **Share** button, then **Add to Home Screen**, then **Add**.
3. Open it from the new icon on your home screen.
4. You need to **sign in again** inside the installed app, because it keeps its own storage, separate from Safari.

iOS has no automatic "Install" prompt, which is why Settings and a hint in the app show these steps. On Android, Chrome offers **Install app** in its menu.

**Good to know**

- It needs the **deployed address** (HTTPS). Your phones can't install it from a `localhost` development server.
- Notifications only work in the installed app on iPhone.
- When a new version is available a bar appears: **Update available. Tap to refresh.**

## Privacy and limits

- Only the two of you can see your room, photos and pets. Row-level security in the database enforces it.
- Photos live in a private storage bucket. Free-tier limits: about **1 GB of photos**, **5 GB of traffic a month**. At roughly half a megabyte a photo, two photos a day last around two to three years.
- A free Supabase project **pauses after a week without activity**. Opening the app wakes it.
- There is no way to delete a post yet.

## Quick reference: what results in what

| You do this | This happens |
|---|---|
| Post your first photo of the day | +10 coins; your partner gets a notification (if they turned them on) |
| Post more photos the same day (up to 5) | they show in the Feed; no coins and no extra notification |
| You both post the same day | the second poster gets +20 more; the streak grows by 1 |
| Reach a 7-day streak (and every 7th day) | +50 extra |
| Miss a day | the streak shows 0 until you both post again |
| Buy an item | coins drop at once; it goes to your Inventory or Fridge |
| Place an item somewhere invalid | it won't place, and the reason appears |
| Buy an egg | a 30 minute timer starts in the Nursery |
| Hatch an egg | the server picks a pet by the odds above |
| Wait a few hours | pets get hungrier (4% an hour) |
| Feed a pet | its fullness rises by the food's value |
| Change wall or floor | both rooms update at once, free |
| Turn notifications on | your partner's posts, nudges and a daily reminder reach this device |
| Tap Nudge and pick a message | your partner gets that message as a notification |
| Go offline | you see the saved copy; actions switch off |
| Change character or colour | your partner sees it live |

## Frequently asked questions

**Can we have more than two people?** No. A room holds exactly two.

**Do coins ever expire?** No.

**Can I get coins back from something I bought?** Not currently. Choose carefully, but furniture can always be stored again for free.

**What if the day rolls over while I'm posting?** The app tells you the day changed. Reload and post again.

**Why doesn't my partner see me?** They appear only while the app is open on their side. If they have the Room tab closed, they can still see you the next time they open it.

**Do pets keep moving when nobody is in the Room tab?** No. Pets only walk while at least one of you has the Room tab open.

**Is my data safe?** Your data is stored in Supabase with strict per-room access rules. Don't share your invite code once you're both in.
