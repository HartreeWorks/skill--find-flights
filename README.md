# Find flights

A skill that finds the best flight for you. Your agent searches five days around your target date, checks Google Flights (via SerpApi) against Skyscanner, and ranks the options against your own rules for times, cabin, baggage, seats and how much an hour saved is worth. Once you've booked, it can add the flight and a busy "Travel day" to Google Calendar.

![A flight report for San Francisco to London: a recommendation, an options table, a timeline of each option across the day, and a card for the recommended United nonstop with a grid of its change and refund terms, fare, seat choice, bags and journey](./assets/report.png)

The result arrives as a page like this: a recommendation, the options side by side, a timeline showing when each one leaves, connects and lands, and a card for each option. Every card carries a price (with any bag fee added), the change and refund terms, the fare type, whether you can choose your seat for free, the bag allowance, connection length, journey time, whether it lands in time, and any upgrade worth knowing about. Each card shows the price and time difference against the recommended option, valued at your price for an hour. A Book button hands your choice back to your agent, which takes the booking up to the payment step; you enter card details yourself.

## Requirements

- A [SerpApi](https://serpapi.com) key (free tier available), plus Python with `google-search-results` and `python-dotenv`.
- Optional: the claude-in-chrome extension for the Skyscanner cross-check, and the [gogcli](https://github.com/steipete/gogcli) CLI for adding flights to Google Calendar.

## Installation

```bash
npx skills add HartreeWorks/skill--find-flights
```

On first run the skill asks for your SerpApi key and a few preferences (home airport, cabin, time windows, bags, seats, what an hour of travel time is worth) and saves them to `~/.config/hartreeworks-skills/find-flights/`, outside the skill folder, so updates never touch them. Edit `preferences.md` there at any time.

**Upgrading from a release before December 2026?** Those kept your `.env` inside the skill folder and your preferences in `SKILL.md`. Before updating, copy your `.env` to `~/.config/hartreeworks-skills/find-flights/.env` and save your edited preferences section somewhere; the first run of the new version asks for them again.

## Updates

At most once a day, the skill checks for a new release. When there is one, your agent shows what changed, reviews the code changes, and asks whether to update now, update automatically from now on, or not now. Automatic updates wait three days after a release first appears. To stop the checks, ask your agent to run `scripts/check-update.sh --off`.

## Try it

Ask your agent:

```text
Find me a flight to Lisbon around 12 March.
```

Your agent searches one-way flights from your home airport for 10–14 March, prices the best four to six, and opens the report in Chrome with its recommendation at the top. Other viable flights, and any it ruled out, are listed at the foot of the page.

## Documentation

See [SKILL.md](./SKILL.md) for complete documentation and usage instructions.

## About

Created by [Peter Hartree](https://x.com/peterhartree) of [AI Wow](https://wow.pjh.is).

Find more skills at [HartreeWorks/skills](https://github.com/HartreeWorks/skills).
