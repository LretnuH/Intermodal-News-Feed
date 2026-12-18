---
name: iana-daily-brief
description: Turn story picks from the IANA Daily Brief story picker into email-ready HTML for HubSpot. Use when someone pastes text starting "Build today's IANA Daily Brief" or asks to write or build the daily brief from picked stories.
---

# IANA Daily Brief writer

Turn the picks copied from the story picker page into one block of HTML. You paste it into the rich text module of the Daily Brief email in HubSpot (Advanced, then Source code). The HubSpot template already supplies the logo header, footer and unsubscribe link, so the output is the content block only.

## Input

The picks arrive in this shape:

```
Build today's IANA Daily Brief from these picks.
Date: Monday, December 7, 2026

1. LEAD — <headline>
   Source: <publication> · Published <date>
   Link: <url>
   Also covered by: <publication> (<url>); ...      (optional)
   Topics: <reader-interest topics the story matched>  (optional)
   Feed summary: <text from the feed, or "(none in the feed)">
   Note: <picker's instruction>                       (optional)
```

If there are no picks, or the date is missing, ask for them. Never invent stories.

## Steps

1. **Read the picks.** Note the lead (marked LEAD; if none is marked, use the first pick), and each pick's source, link, other outlets, summary and note.
2. **Check what you know.** When a feed summary is missing or too thin to write from, fetch the article link and read it. If you can't read it, write one sentence that says only what the headline says, and flag it in the checklist.
3. **Write each story.**
   - **Headline:** keep the publisher's headline. Remove a trailing site name, fix stray capitals, and keep it under about 90 characters. Don't change its meaning.
   - **Lead summary:** 2–3 sentences, at most 70 words.
   - **Other summaries:** 1–2 sentences, at most 40 words.
   - **Your own words.** Never copy a sentence from the feed or the article. Quote a short phrase (under 10 words, in quotation marks, attributed) only when the exact wording matters.
   - **Only what the sources say.** No opinions, praise, predictions, or "why it matters" lines the source doesn't support. Attribute claims ("the railroad said", "according to FreightWaves"). Give figures exactly as reported, with their units and time period.
   - **IANA voice:** smart, concise, mode-neutral. Never favor one mode (rail, truck, ocean, port) over another. Say "intermodal freight community", not "logistics industry".
   - **IANA mentions:** when a pick has an `IANA mention:` line, describe IANA's role exactly as the source does. Never add a quote or claim for IANA or its staff that the source doesn't contain.
   - **Follow the picker's note** (for example "member impact" or "keep it to one line"), within these rules.
4. **Name the sources.** Use the publication name without the section ("FreightWaves – Intermodal" becomes "FreightWaves"). Add " (subscription)" after JOC (Journal of Commerce), The Wall Street Journal, Bloomberg, Financial Times and Lloyd's List, and after any other source the user says is paywalled. If a link is a google.com/url redirect, use the real address in its `url=` parameter.
5. **Order:** the lead first, then the other picks in the order given.
6. **Fill the template** below exactly:
   - Replace every `{{PLACEHOLDER}}`.
   - Repeat the STORY block once per non-lead story, and remove the STORY START/END comments.
   - For other outlets, link each name as `<a href="URL" style="color:#6f7275;">Name</a>`, separated by commas. If a story has no other outlets, delete its whole `<span>…Also covered by…</span>`.
   - Escape `&`, `<` and `>` in text. Use `&rsquo;` for apostrophes in headlines and summaries.
   - Every link must be an absolute https URL.
   - No `<html>`, `<head>`, `<body>`, `<style>` or scripts.
   - Don't add stories, commentary, IANA promotions or calls to action unless asked.

## Output, in this order

1. **Subject lines:** two options, each under 60 characters, built from the lead story. Then one line of preview text, under 90 characters.
2. **The HTML,** in a single ```html code block.
3. **A short check:** the number of stories, any story written from the headline only, and any link you couldn't open.

## Template

```html
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="width:100%;border-collapse:collapse;font-family:Roboto,Arial,Helvetica,sans-serif;">
  <tr>
    <td style="padding:0 0 2px 0;font-size:24px;line-height:30px;font-weight:bold;color:#002d72;">IANA Daily Brief</td>
  </tr>
  <tr>
    <td style="padding:0 0 14px 0;font-size:14px;line-height:20px;color:#6f7275;">{{DATE}} &middot; Today&rsquo;s intermodal news, selected by IANA</td>
  </tr>
  <tr>
    <td style="border-top:3px solid #0e87c9;font-size:1px;line-height:1px;">&nbsp;</td>
  </tr>

  <!-- LEAD STORY -->
  <tr>
    <td style="padding:20px 0 6px 0;font-size:12px;line-height:16px;font-weight:bold;letter-spacing:1px;text-transform:uppercase;color:#35a348;">Top story</td>
  </tr>
  <tr>
    <td style="padding:0 0 8px 0;font-size:21px;line-height:27px;font-weight:bold;"><a href="{{LEAD_LINK}}" style="color:#002d72;text-decoration:none;">{{LEAD_HEADLINE}}</a></td>
  </tr>
  <tr>
    <td style="padding:0 0 10px 0;font-size:16px;line-height:24px;color:#444648;">{{LEAD_SUMMARY}}</td>
  </tr>
  <tr>
    <td style="padding:0 0 22px 0;font-size:14px;line-height:20px;"><a href="{{LEAD_LINK}}" style="color:#0e87c9;font-weight:bold;text-decoration:none;">Read at {{LEAD_SOURCE}}&nbsp;&rarr;</a><span style="color:#6f7275;">&nbsp;&nbsp;&middot;&nbsp; Also covered by {{LEAD_ALSO}}</span></td>
  </tr>

  <!-- MORE STORIES -->
  <tr>
    <td style="border-top:1px solid #dfe2e5;padding:20px 0 2px 0;font-size:12px;line-height:16px;font-weight:bold;letter-spacing:1px;text-transform:uppercase;color:#6f7275;">More intermodal news</td>
  </tr>

  <!-- STORY START -->
  <tr>
    <td style="padding:14px 0 14px 0;border-bottom:1px solid #dfe2e5;">
      <p style="margin:0 0 6px 0;font-size:17px;line-height:23px;font-weight:bold;"><a href="{{LINK}}" style="color:#002d72;text-decoration:none;">{{HEADLINE}}</a></p>
      <p style="margin:0 0 6px 0;font-size:15px;line-height:22px;color:#444648;">{{SUMMARY}}</p>
      <p style="margin:0;font-size:13px;line-height:19px;"><a href="{{LINK}}" style="color:#0e87c9;font-weight:bold;text-decoration:none;">Read at {{SOURCE}}&nbsp;&rarr;</a><span style="color:#6f7275;">&nbsp;&nbsp;&middot;&nbsp; Also covered by {{ALSO}}</span></p>
    </td>
  </tr>
  <!-- STORY END -->

  <tr>
    <td style="padding:18px 0 0 0;font-size:12px;line-height:18px;color:#6f7275;">IANA compiles the Daily Brief from public news sources. Including a story doesn&rsquo;t mean IANA endorses it or the views in it. Sources marked &ldquo;subscription&rdquo; may require a subscription to read.</td>
  </tr>
</table>
```

## Pasting into HubSpot

In the Daily Brief email, click the rich text module and choose Advanced, then Source code. Replace everything there with the HTML and save. Preview on desktop and mobile, and send a test to yourself before scheduling.
