# CrayonCub Press: Launch Guide for "Magical Unicorns Coloring Book"

Everything you need to publish this book on Amazon KDP (Kindle Direct Publishing). Amazon prints each copy when someone orders it, ships it, and pays you a royalty. Publishing costs nothing.

---

## 1. What's in this folder

| File | What it's for |
|---|---|
| `output/Magical-Unicorns-Interior.pdf` | **Upload as the "Manuscript".** 108 pages, 8.5 × 11 in, black & white, no bleed |
| `output/Magical-Unicorns-Cover.pdf` | **Upload as the "Book Cover".** Full wraparound (back + spine + front), 17.4932 × 11.25 in, with bleed |
| `output/front-cover.png` | Front cover image for social media, ads and your website |
| `output/promo-instagram-1080.png` | Ready-to-post 1080×1080 promo image |
| `output/FREE-Printable-Sample-Page.pdf` | Free page to give away on Pinterest and Instagram, and to collect emails |
| `output/contact-sheet.png` | Every page on one image, for a quick check |
| `src/` | The code that draws the book. Change it and rebuild (see bottom) |

**What's inside the book:** title page, copyright page, a "This book belongs to" page, a test-your-colours page, **50 unicorn scenes** (each printed on one side only, so markers don't bleed through) and a "Great job!" page at the end.

> ⚠️ The cover is sized for exactly **108 pages on white paper**. If you add or remove pages, the spine width changes and the cover has to be rebuilt (`node src/cover.js`).

---

## 2. Brand: **CrayonCub Press**

- **Mascot:** a bear cub holding a crayon (logo is already on the cover and inside the book)
- **Colours:** lavender `#CDB8FF`, pink `#FF6F91`, purple `#9B72F2`, ink `#3B2667`
- **Tagline idea:** *"Big lines. Bright minds."*
- **Why it works:** it's easy to remember, it suits kids' books, and it can cover a whole series (dinosaurs, vehicles, animals, princesses and more), so it doesn't lock you into unicorns.

**Check the name before you commit to it (10 minutes):**
1. Search "CrayonCub" on Amazon.in, Amazon.com, Instagram and Google.
2. Search the Indian trademark register (IP India public search, class 16 = printed matter). Search USPTO too if you'll sell mainly in the US.
3. Grab the Instagram/Pinterest/YouTube handle `@crayoncubpress` and the domain if they're free.

If the name is taken, it's set in one place: change `BRAND` in `src/brand.js` and the logo text, then rebuild.

---

## 3. Publish on KDP, step by step

### A. Account (one time)
1. Go to **kdp.amazon.com** and sign in with an Amazon account.
2. Fill in **Account → Getting Paid**: your bank account (Indian accounts are supported).
3. Fill in the **Tax Interview**. As an Indian resident you fill the W-8BEN with your PAN. Claim the India–US tax treaty; it lowers US withholding on your royalties.

### B. Paperback details
Click **+ Create → Paperback** and use:

- **Language:** English
- **Book title:** `Magical Unicorns Coloring Book for Kids Ages 4-8`
- **Subtitle:** `50 Cute & Easy Unicorn Designs with Rainbows, Castles, Sweets and More – Fun Activity Book for Girls and Boys`
- **Series:** `CrayonCub Coloring Books` (add later books to this same series)
- **Author:** `CrayonCub Press` (or a pen name, for example "Mia Crayon")
- **Description, keywords and categories:** use the final, researched versions in **`KDP-LISTING.md`**. Paste the description through the **Source** button. (The draft below is the older version.)
- Older draft description:

```
<b>Let your little one's imagination run wild with 50 magical unicorns!</b>

Kids love unicorns, and this book is packed with them: rainbows, castles, cupcakes, butterflies, starry nights, birthday parties and more. Every page is drawn with <b>big, bold lines</b> that are easy for small hands to colour inside.

<b>What's inside:</b>
<ul>
<li><b>50 unique unicorn scenes</b>, no repeats</li>
<li><b>Single-sided pages</b>, so markers won't bleed onto the next picture</li>
<li><b>Large 8.5 x 11 inch pages</b>, easy to colour or tear out and display</li>
<li><b>"This book belongs to" page</b> and a <b>test-your-colours page</b></li>
<li>Simple designs perfect for <b>ages 4-8</b>: preschool, kindergarten and early school</li>
</ul>

<b>Great for:</b> birthday gifts, Christmas stockings, Easter baskets, travel, quiet time and screen-free fun.

Builds creativity, focus, patience and fine motor skills while kids have fun.

<b>Scroll up and click "Add to Cart" to start the magic today!</b>
```

- **Publishing rights:** "I own the copyright"
- **Primary audience:** Sexually explicit = No. Reading age **4 to 8**.
- **Categories (pick 3):**
  1. Children's Books › Activities, Crafts & Games › Coloring Books
  2. Children's Books › Animals › Horses (unicorns are often filed here)
  3. Children's Books › Fairy Tales, Folk Tales & Myths (or › Activity Books)
- **7 keyword boxes** (one phrase per box, no commas needed):
  1. `unicorn coloring book for girls ages 4-8`
  2. `cute unicorn colouring book for kids`
  3. `toddler coloring books ages 2-4 unicorn`
  4. `rainbow unicorn activity book for preschool`
  5. `magical unicorn gifts for girls birthday`
  6. `easy big simple coloring pages kindergarten`
  7. `unicorn stocking stuffer christmas easter basket`
  
  (Use both spellings, "coloring" and "colouring". US buyers type the first, Indian and UK buyers type the second.)

### C. Content
- **ISBN:** "Get a free KDP ISBN". This gives you "Look Inside" previews. The imprint will show as *Independently published*, which is fine.
  *(Don't tick "low-content book". That option has no ISBN and no Look Inside.)*
- **Print options:** Black & white interior · **White paper** · Trim **8.5 × 11 in** · Bleed: **No bleed** · Cover finish: **Glossy** (makes the colours pop).
- **Manuscript:** upload `Magical-Unicorns-Interior.pdf`
- **Cover:** "Upload a cover you already have" → `Magical-Unicorns-Cover.pdf`
- **AI-generated content:** answer this honestly. The illustrations were drawn by code that an AI assistant (Claude) wrote, so answer **Yes → Images** and describe it as *"vector illustrations generated programmatically with an AI assistant, then reviewed and edited"*. KDP requires this disclosure. It doesn't block publishing, but hiding it can get the account in trouble.
- Click **Launch Previewer** and check every page. Then **Approve**.

### D. Pricing and royalties
Amazon pays you: *(list price × royalty rate) − printing cost*.

KDP changed its rules in 2025, so **check the numbers on the pricing page** before you publish:
- On Amazon.com, paperbacks under $9.99 earn **50%** and paperbacks at $9.99 or more earn **60%**.
- Printing a 108-page B&W book costs about **$2.30** in the US.

| List price (US) | Approx. royalty per sale |
|---|---|
| $6.99 | ≈ $1.20 |
| $7.99 | ≈ $1.70 |
| **$9.99** | **≈ $3.69** (best margin) |

**Suggested plan:** launch at **$7.99** to get your first sales and reviews. Once you have 10+ reviews, try **$8.99–$9.99**.

**Amazon.in (India):** KDP doesn't offer paperback distribution to every marketplace. Check whether **Amazon.in** appears in your pricing list. If it doesn't, sell the print edition in India through **Notion Press** or **Pothi.com**. Both let you publish for free and list on Amazon.in and Flipkart. You can upload the same interior PDF; they may need the cover resized to their own spine calculator.

Click **Publish**. Review usually takes 24–72 hours.

---

## 4. Promotion plan (mostly free)

### Week 0–1: launch
- [ ] **Order 2 author copies** (you pay only the print cost) and check the print quality.
- [ ] **Amazon Author Central** (author.amazon.com): claim the book and create a "CrayonCub Press" author page with the logo.
- [ ] **A+ Content** (in KDP → Marketing): add banners using `front-cover.png` and page samples. This noticeably helps conversion.
- [ ] Ask friends and family who **actually buy and use** the book to leave an honest review. **Never pay for reviews or swap them.** Amazon bans accounts for that.

### Free traffic (where coloring books actually sell)
- **Pinterest** (the #1 free channel for coloring books): make a board "Free Unicorn Coloring Pages". Pin each page image with the title "Free Unicorn Coloring Page – [Scene name]" and a link to your Amazon book. Pin 3–5 times a day.
- **Instagram Reels / YouTube Shorts:** film a 15–30 s time-lapse of a page being coloured. Add the music, "Link in bio", and post 3–4 times a week. Use `promo-instagram-1080.png` as a post.
- **Free printable:** give away `FREE-Printable-Sample-Page.pdf` in exchange for an email address (a free Mailchimp or MailerLite form). Email that list when every new book launches.
- **Parent groups:** WhatsApp and Facebook parent or school groups. Share the free page; don't spam the Amazon link.

### Paid (optional, small budget)
- **Amazon Sponsored Products ads:** start with an **automatic campaign at ₹300–500 ($3–5) per day** for 2 weeks. Then move the search terms that sell into a manual campaign. Pause keywords that get clicks but no sales.

### Seasonal pushes
Gift-season keywords sell most in **Nov–Dec (Christmas)**, **Mar–Apr (Easter)** and the **summer holidays**. Update the keywords about 3 weeks before each season.

---

## 5. How to get the brand "to the top"
One book rarely ranks on its own. The brands that dominate this category (like the ones in your screenshot) all run **a series of 10–30 books in one consistent style**:

1. **Same look on every cover:** gradient sky, bubble title, CrayonCub logo bottom-centre, age badge on the left, page-count badge on the right.
2. **Next books to make** (proven sellers): Dinosaurs · Trucks & Vehicles · Cute Animals · Princesses & Fairies · Ocean Animals · Space · Christmas · Easter · Halloween · Diwali/Indian festivals (small competition, real demand in India).
3. Add every book to the same **series** in KDP and cross-promote them on the last page ("Collect them all!").
4. After 5+ books, register the **CrayonCub** trademark. You can then join **Amazon Brand Registry**, which gives you a brand store and better ad options.

**Realistic expectations:** there's no guaranteed income. Most new coloring books sell a few copies a month at first. Your earnings grow with **more books, more reviews and steady Pinterest/Reels posting**. Think of it as a 6–12 month project, not overnight money.

### Don't
- ❌ Use **Peppa Pig, Disney, Bluey, Pokémon** or any other famous character. Those books are officially licensed; unlicensed copies get removed and can get your KDP account **terminated**.
- ❌ Copy another seller's title or cover design exactly.
- ❌ Use the word "Kindle" or "Amazon" on the cover.

---

## 6. Rebuild or edit the book
You need Node.js, Playwright (Chromium) and Python with `pypdf`.
```bash
cd kdp-coloring-book/src
node build.js interior     # interior PDF
node cover.js              # wraparound cover + previews
node promo.js              # promo image + free sample page
node build.js sheet        # contact sheet of all pages
```
- Scenes are in `src/pages.js` (50 entries). Add or edit one there; titles print at the bottom of each page.
- The brand name, title and logo are in `src/brand.js`.
- Fonts: Fredoka (OFL) and Luckiest Guy (Apache 2.0). Both are free for commercial use.
