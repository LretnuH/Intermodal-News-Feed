# Intermodal News Feed: IANA Daily Brief story picker

Every weekday morning this repository reads a list of industry news feeds,
drops anything off-topic, groups the same story from different outlets, and
publishes a review page. The team ticks the stories worth running, copies the
picks, and pastes them into Claude, which writes the email for HubSpot.

No Microsoft 365 or HubSpot connections are needed. Everything runs on GitHub's
free tier.

```
Every 3 hrs GitHub Action reads the feeds  →  review page updates
by 9:30     Team ticks 5–8 stories, marks a lead, adds notes
            "Copy Picks"  →  paste into Claude
            Claude returns the email HTML  →  paste into HubSpot, preview, send
```

## Set it up (about 10 minutes)

1. **Create the repository.** On GitHub, click **New repository**. Name it
   `Intermodal-News-Feed`, make it **Public**, and click **Create repository**.
   Public repositories get Actions and Pages for free, and this one only ever
   holds public headlines. If you can, create it under an IANA organization
   rather than a personal account, so it isn't tied to one person.
2. **Upload the files.** On the new repository's page, click **uploading an
   existing file**, drag in everything from this folder, then click **Commit
   changes**.
   - The `.github` folder is hidden on a Mac. In Finder, press
     **Cmd + Shift + .** to show it before dragging.
   - If `.github/workflows/collect.yml` still doesn't appear on GitHub, click
     **Add file → Create new file**, type `.github/workflows/collect.yml` as the
     name, paste in that file's contents, and commit.
3. **Turn on Pages.** Go to **Settings → Pages**. Under **Build and deployment**,
   set **Source** to **GitHub Actions**.
4. **Allow the workflow to save its state.** Go to **Settings → Actions →
   General**. Under **Workflow permissions**, choose **Read and write
   permissions**, then **Save**.
5. **Run it once.** Open the **Actions** tab, enable workflows if GitHub asks,
   click **Collect stories**, then **Run workflow**. It takes about a minute.
6. **Open the review page** at `https://<your-account>.github.io/Intermodal-News-Feed/`.
   Bookmark it and share the link with whoever picks stories.

From then on it runs on its own every 3 hours on weekdays. GitHub often starts scheduled jobs late, sometimes by hours, so the frequent runs make sure the page is fresh by morning. The page header shows when it last updated.

## Daily use

1. Open the review page. **New since** lists stories that arrived after 10 a.m.
   ET on the previous weekday, so Monday's list covers the weekend. Change the
   hour with `pick_hour_et` in `feeds.yaml`.
   **IANA in the news**, at the top, collects stories that mention IANA or the
   UIIA, or name IANA staff. Edit the names under `iana_people` in `feeds.yaml`.
2. Tick 5–8 stories. Mark one **Lead**, and add a note if a story needs an
   angle (for example "member impact" or "keep it to one line").
3. Click **Copy Picks** and paste into a chat with Claude.
4. Claude returns the email HTML. In HubSpot, open the Daily Brief email, click
   the rich text module, choose **Advanced → Source code**, paste, and save.
5. Preview, then send or schedule.

Picks are saved in your browser until the next day's list, so you can close the
tab and come back. They aren't shared between people: one person picks each day.

## Changing the feeds

Edit `feeds.yaml` on GitHub (open it and click the pencil icon). You can:

- add a source (a name and a feed URL),
- pause a source with `active: false`,
- give a broad source a `require_any` list, so only stories mentioning those words come through,
- change `exclude_keywords` and `highlight_keywords` for every source.
- tune the reader-interest `topics`: each has a weight and a keyword list.

**Topics** come from Real Magnet link-label clicks on past issues (December
2026). Every story is labeled with the topics it matches, and higher-weight
topics (Canada & Mexico cross-border, then trade policy, then Class I railroads,
freight demand and intermodal providers) sort first within each section. On the
review page, pick a topic from **All topics**, or click a topic label on any
story, to see only that topic. **No topic** shows the stories that matched none.

**Google News searches** supply most of the daily volume and need no login.
Copy one of the `news.google.com/rss/search?q=...` entries in `feeds.yaml` and
change the words after `q=`. The page shows each story's real publisher. Google
News links open the publisher's page through a Google redirect.

**Google Alerts** add volume with snippets and direct links. Five are set up (intermodal, IANA, drayage, chassis, Class I railroads); they only pick up stories published after they were created, so they fill in over the first few days. At google.com/alerts, create an
alert (for example `intermodal` or `drayage`). Under **Show options**, set
**Deliver to** to **RSS feed**. Then click the RSS icon next to the alert and
copy its address into `feeds.yaml`. Alerts need a Google login, so use a shared
IANA address. A site that blocks automated readers can often still be covered by
an alert like `site:railwayage.com intermodal`.

## When something looks wrong

| What you see | What to do |
| --- | --- |
| The page looks stale | Check the "Updated" time in the header. GitHub sometimes starts scheduled jobs hours late. Open **Actions → Collect stories → Run workflow** for a fresh run (about a minute). |
| "1 failed" in the header | Click it to see which feed failed and why. `HTTP 403` means the site blocks automated readers; cover it with a Google Alert instead. |
| A good story never shows up | Its source's `require_any` list is probably too narrow. Add the word that story used. |
| Lots of off-topic stories | Add a `require_any` list to the noisy source, or add words to `exclude_keywords`. |
| The schedule stopped after a quiet stretch | GitHub switches off schedules after 60 days with no repository activity. Each run saves a small state file, which counts as activity, so this shouldn't happen. If it does, re-enable the workflow on the Actions tab. |

## The email

- `email/template.html` is the content block Claude fills in. Your HubSpot
  email template supplies the logo header, footer and unsubscribe link around it.
  `email/sample-preview.png` shows the layout with fictional stories.
- `skill/SKILL.md` holds the rules Claude follows to write the brief: own words,
  only what the sources say, a mode-neutral IANA voice, and sources and
  paywalls named. Save it as a skill in Claude, and pasting the picks is enough
  to run it.

Set up the HubSpot side once: create an email called "Daily Brief" from your
standard template, with one rich text module where the stories go. Each day,
clone it and paste in the new HTML.

## How it works

- `collect.py` reads `feeds.yaml`, fetches each feed, and cleans the summaries.
  It applies the keyword rules, then groups headlines that describe the same
  story.
- `data/seen.json` remembers every story link for 30 days, so a story appears as
  "new" only once. `data/runs.json` logs each run.
- `site/index.html` is the review page. It reads `site/candidates.json`, which
  the collector writes on every run.
- `.github/workflows/collect.yml` runs the collector on a schedule, saves the
  state files, and publishes `site/` to GitHub Pages.

To test it offline with the sample feeds in `tests/fixtures`:

```
pip install -r requirements.txt
python collect.py --fixtures tests/fixtures --now 2026-12-04T11:00:00Z
python -m http.server --directory site 8000   # then open http://localhost:8000
```

The sample stories are fictional. Delete `data/` afterwards so your first real
run starts fresh.
