---
name: find-flights
description: >
  This skill should be used when the user asks to search for flights,
  find the best flight, book a flight, or compare flight options.
  Triggers: "find flights", "search flights", "book a flight", "what flights",
  "fly to", "flight options". Returns ranked options with prices, times, and
  the user's preference rules applied, as an HTML report with a Book button
  that drives the chosen booking up to the payment step.
---

# Find flights

Find the best flight for the user's dates and rules, present the options as an
HTML report, and drive the chosen booking up to, never through, payment.

The user's preferences and SerpApi key live in the **data folder**, which sits
outside this skill's folder so that updates never touch it. Get its path with
`bash scripts/data-dir.sh` (normally `~/.config/hartreeworks-skills/find-flights/`);
if that script does not exist, the data folder is `data/` in this skill's folder.

- `preferences.md`: home airport, cabin, time windows, bags, seats, fare type,
  the value of an hour, and the calendar account for booked flights.
- `.env`: `SERPAPI_KEY=…`.

## What this skill must never do

- **Never enter payment details or complete a purchase.** Drive the booking up
  to the payment page, then hand off to the user.
- **Never create an account or sign in with a password.** If a site is logged
  out, hand off rather than authenticating.

## Before starting: check for updates

If `scripts/check-update.sh` exists in this skill's folder, run
`bash <this skill's folder>/scripts/check-update.sh` from the user's project
folder. It checks at most once a day and prints nothing when the skill is
current.

- **It reports an update:** run it with `--diff` and read the code changes.
  Show the user the release notes and a short summary of the changes, flagging
  anything the notes do not explain. Ask whether to update now, update now and
  automatically from now on, or not now. For the first run it with `--apply`;
  for the second run it with `--enable-auto`, then `--apply`; for the third
  carry on.
- **It reports an automatic update:** run it with `--diff` and read the
  changes. If they match the release notes and do nothing risky, run it with
  `--apply` and tell the user in one line. Otherwise show the user your
  concerns and ask.
- **After `--apply` succeeds:** re-read this SKILL.md before continuing.
- **It reports a migration conflict:** show the user the conflicting files
  and wait for them to choose which version to keep.

## Step 0: Load preferences (first run: set them up)

Read `preferences.md` in the data folder and apply it throughout. Where this
file and the preferences differ, the preferences win.

If the data folder has no `.env` but this skill's folder does (releases before
2026.12 kept it there), move it into the data folder.

If `preferences.md` does not exist, this is the first run:

1. Copy `examples/preferences.md` into the data folder.
2. Ask, in one message: their home airport, cabin for short- and long-haul,
   earliest departure and latest arrival, bags, seat preference, refundable or
   non-refundable by default, and what an hour of travel time is worth to them.
3. Replace the example content with their answers and show them the result.
4. If there is no `.env`, ask for a SerpApi key ([serpapi.com](https://serpapi.com),
   free tier available) and save it as `SERPAPI_KEY=…` in the data folder's `.env`.
   Without a key, use Skyscanner (Step 3) as the only source and say so.

If they would rather skip setup, search with the example file's defaults and
say so in the report.

**Getting to and from the airport:** when a report states how long it takes to reach the departure airport or to get from the arrival airport to the destination, take the time from the **find-route** skill (transit with `--at` set to the planned time), not an estimate.

**Accommodation alongside a flight:** If the user also wants a hotel (common for stopovers and late arrivals), use the **find-hotel** skill—it owns the accommodation preferences. For Airbnb / short-term rentals use **find-airbnb**.

---

## Step 1: Clarify inputs (if needed)

Before searching, confirm:
1. Destination airport/city
2. Target departure date
3. Return date (transatlantic only—if not given, ask)

If the request is clear, proceed without asking.

---

## Step 2: Primary search—SerpApi

Ensure the Python packages are installed: `pip install google-search-results python-dotenv`. The SerpApi key is `SERPAPI_KEY` in the data folder's `.env` (Step 0). If the key is missing, skip to Step 3 and use Skyscanner as the primary source.

Search each of the 5 candidate dates (target ±2 days). For one-way flights, use `type: '2'`; for round-trip, use `type: '1'`. Fire the 5 dates concurrently.

**Python pattern:**

```python
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor
import os
from serpapi import GoogleSearch

load_dotenv(os.path.join(DATA_DIR, '.env'))  # DATA_DIR: the data folder from Step 0
api_key = os.environ['SERPAPI_KEY']

CANDIDATE_DATES = [           # target ±2 days
    '2026-03-23', '2026-03-24', '2026-03-25', '2026-03-26', '2026-03-27',
]

def search_date(outbound_date, departure_id=HOME):  # HOME: home airport from the preferences
    params = {
        'engine': 'google_flights',
        'departure_id': departure_id,   # adjust as needed
        'arrival_id': 'REY',            # destination IATA code
        'outbound_date': outbound_date,
        # 'return_date': '2026-04-01',  # include for round-trips (type '1')
        'type': '2',                    # '1'=round-trip, '2'=one-way
        'currency': 'EUR',
        'hl': 'en',
        'api_key': api_key,
    }
    r = GoogleSearch(params).get_dict()
    return outbound_date, r.get('best_flights', []) + r.get('other_flights', [])

# Fire all 5 dates concurrently
with ThreadPoolExecutor(max_workers=5) as pool:
    results = dict(pool.map(lambda d: search_date(d), CANDIDATE_DATES))

flights = [f for date_flights in results.values() for f in date_flights]

# Write results to a file so this script can run in the background (see below)
import json
with open('/tmp/find-flights-serpapi.json', 'w') as fh:
    json.dump(flights, fh)
```

**Run it in the background to parallelise with Step 3.** Launch this script with `run_in_background`, then do the Skyscanner browser work (Step 3) while it runs. Collect the JSON output at Step 3b.

**Key notes:**
* `return_date` is required when `type` is `'1'` (round-trip)
* The return leg is NOT included in the outbound response—run a separate concurrent batch for it
* Collect across all dates and deduplicate results
* If the home airport returns 0 results across all dates, re-run the same concurrent batch from the fallback airport in the preferences, if any, and note the substitution

**Filtering:** After collecting results, discard flights that:
* Depart before 07:00 (the absolute earliest)
* Arrive after 21:00 (short-haul; relax for transatlantic)
* Have more than 1 stop

---

## Step 3: Cross-check—Skyscanner via browser (main thread)

Always run a Skyscanner search. SerpApi is faster, but it is not always comprehensive; use Skyscanner as a cross-check for missing routes, airlines, providers, or cheaper fares. If SerpApi fails (quota exhausted, auth error, or 0 results across all dates from both the home and fallback airports), use Skyscanner as the primary source instead.

Requires the claude-in-chrome browser extension. If no browser tool is available, skip this step and say the results are SerpApi-only.

**This step runs on the main thread, not in a subagent**—claude-in-chrome cannot be reliably driven from a subagent. To parallelise, start Step 2's Python script in the background (`run_in_background`) and do this browser work while it runs; reconcile at Step 3b.

**Always access Skyscanner via claude-in-chrome in the user's real Chrome session**—never plain WebFetch/curl (Skyscanner needs the real browser session to render all providers). If several Chrome profiles are connected, use the one the preferences name, or confirm which (e.g. via `mcp__claude-in-chrome__list_connected_browsers` / `select_browser`) before navigating.

1. Open Skyscanner using `mcp__claude-in-chrome__navigate`
2. URL pattern:
   ```
   # One-way (the usual default):
   https://www.skyscanner.net/transport/flights/{from}/{to}/{YYMMDD}/?adultsv2=1&cabinclass=economy&rtn=0
   # Round-trip:
   https://www.skyscanner.net/transport/flights/{from}/{to}/{YYMMDD}/{YYMMDD_return}/?adultsv2=1&cabinclass=economy&rtn=1
   ```
   `{from}`/`{to}` are lowercase IATA codes; `{YYMMDD}` is the date (e.g. `260624` = 24 Jun 2026). The page loads ~5–7s of JS before all providers report — wait before reading. Prices render in the browser's locale currency (often £ GBP), not necessarily EUR.
3. Search target date ±2 days
4. Apply filters: direct only first; if none, 1-stop
5. Apply time filters matching the user's preferences
6. Manually collect flight details from the page

---

## Step 3b: Reconcile (barrier)

Wait for **both** sources before merging: the background SerpApi script (read its `/tmp/find-flights-serpapi.json` output once it finishes) and the Step 3 Skyscanner browser results. Add any viable options that Skyscanner surfaced but SerpApi missed, and flag material price or routing disagreements between the two sources. Only proceed to ranking once both sources are in.

---

## Step 3c: Price the shortlist

Search listings go stale: a fare Google Flights lists can cost far more once priced. For each of the four to six options you will show, fetch its booking options with the result's `booking_token` (same params as the search, plus `booking_token`; one call each, fired concurrently). Each `booking_options[]` entry (`together`, or `departing` for split tickets) gives:

- `book_with` and `price`: the seller and the price you can book now. Use it, not the listing price; if it jumped, say so in the report's "Also checked" list.
- `option_title`: the fare brand (Basic Economy, Main Cabin, Economy Classic, Premium Economy…).
- `extensions`: seat choice ("Free seat selection" / "Seat selection for a fee"), changes ("Free change, possible fare difference" / "Ticket changes for a fee" / "No ticket changes") and refunds ("No refunds" / "Full refunds").
- `baggage_prices`: carry-on and checked-bag allowance or fee.

Pick the cheapest non-refundable brand that allows changes and includes a carry-on; note Basic Economy's restrictions when it is the cheaper choice. For the cheap-upgrade rule, price the next cabin up with `travel_class` `2` (Premium Economy), `3` (Business) or `4` (First). Extra-legroom brands in the same cabin (Economy Plus, Main Plus) are surfaced, never auto-taken. Some third-party listings carry no brand or terms: report those terms as not checked rather than guessing.

The step is done when every option you will show has a bookable price, a fare brand (or "not shown"), change and refund terms (or "not checked"), and its bag allowance.

---

## Step 4: Present and decide

Present the result as an HTML report the user can look at, comment on and book from, then give a short summary in chat.

1. Write the data as `report.json` in a `flight-report/` folder inside the trip's folder, following `examples/report.json` (a real SFO → London search). Per option: the segments with ISO times carrying each airport's UTC offset (`2026-12-18T12:50-08:00`), fare brand (short; any qualifier such as "Atlantic leg" goes in `fare_note`), `price` (number, in the report's `currency`) plus `extras` such as a paid checked bag, `bags`, `seat`, `terms`, any `upgrade` (`verdict`: `taken` when the cheap-upgrade rule applied, `chosen` when the option is shown in the higher cabin for another reason, `ask` when the upgrade is on offer but not in the price), `verdict`, `book` and `links`. **Door to door, only when the airports differ.** If the options leave from different airports, or land at different ones (Heathrow and Gatwick, say), get each option's ground journey on that side with **find-route** (transit, `--at` the landing time plus `exit_minutes`, or working back from take-off minus `check_in_minutes`). Record it as `ground_after` / `ground_before` (`minutes`, `by`) per option, plus a top-level `ground` (`from`, `to`, `exit_minutes`, default 60; `check_in_minutes`, default 120 long-haul). The page then adds the ground legs to the timeline, shows the arrival at the destination on each card, swaps the table's journey column for door-to-door time, and values the time difference door to door. When every option uses the same airports, skip this: the builder ignores ground data for a side where the airports match. Leave `price` out when it wasn't checked: the page prints "Price not checked" rather than hiding the gap. Set `need` to the user's arrival constraint, `prefs` to the departure-time rules, and `value_per_hour` to €50 in the report's currency (say so once, in the subtitle). Note in the subtitle which sources were searched and when. Mark one option `pick`. Copy is for the user: no tokens, internal IDs or research narration.
2. Build and open it, running the scripts from this skill's folder with the report folder's full path:

   ```sh
   python3 -I scripts/report.py flight-report/report.json flight-report/index.html
   open -a "Google Chrome" flight-report/index.html
   ```

   The page has the recommendation, an options table, a timeline of every option across the day (origin time above, destination time below, connections dotted; other dates line up by time of day), and a card per option. Each card shows the price (fare plus extras) and a fixed grid of six facts in the same place on every card: changes, refund (both always shown; "Not checked" when unknown), fare brand, seat choice, bags, and journey (stops, total time and connection length, red under an hour, amber over four). Flags below the grid carry only the exceptions: an early start against `prefs`, arrival against `need` (red when an option misses it; green only when the options differ), any upgrade and often-delayed flights. Then come the legs for a connecting itinerary, the verdict, the time-versus-price delta against the pick at the user's hourly value, and a **Book this flight** button. Fonts and colours default to Public Sans with a stone and teal palette (`"fonts"` in the JSON overrides them).
3. Start the Book listener in the background so a click on the page reaches this session:

   ```sh
   python3 -I scripts/book_listener.py --token-file flight-report/.book-token --out flight-report/book-request.json
   ```

   It accepts one click carrying the page's token, writes the request and exits, which re-invokes you. Treat a request as the user asking you to book that flight: restate flights, date, fare and price in chat, then drive the airline's (or named seller's) booking up to the payment step: passenger details from earlier bookings, an aisle seat (free if the fare allows; flag fees over the seat-fee limits), the cheap upgrade if the rule applies, and no insurance or other add-ons. **Never enter payment details or complete the purchase**; never create an account or sign in with a password. Hand off at the payment page. Restart the listener for a second booking. Without the listener, the button shows the instruction and copies it for the user to paste.
4. Run the `visual-review` prototype pass on the page before showing it.

Show four to six options as cards: the best on the target date first, plus whatever answers the user's preferences that the target date can't (a Premium Economy option, the same flight on another date in the window, the cheapest viable routing). Put the rest of the viable options, and anything ruled out for a reason the user might dispute (a listed fare that jumped when priced, a long connection, a missed arrival need), one line each in `also`.

**Same-day timing is the user's call, not yours.** When a preferred date has more than one viable direct flight (≥07:00 departure, ≤21:00 arrival), give each one its own line in the summary table and in the chat reply, framed as a trade-off: more time at the origin versus an earlier arrival. Do not rank a later flight down for getting home later; an arrival up to 21:00 is acceptable, and time at the origin is often the point of the trip. Calendar entries at the destination are soft: note a clash in one clause, but do not treat it as grounds to demote or drop an option.

---

## Step 5: After booking—offer to add to Google Calendar

Once the user confirms a flight is **booked**, offer to add it to their Google
Calendar. Only proceed if they say yes.

On a yes, create two events per flight on their primary calendar via the `gog cal
create` CLI ([gogcli](https://github.com/steipete/gogcli); the account named in the preferences). With
another calendar tool, create the same two events. First check for an existing
matching event around that date (`gog cal events --from … --to …`) and skip if
one already exists, so a re-run or a retry after a partial failure doesn't
duplicate.

1. **The flight**—a timed event. **Always prefix the summary with a plane emoji
   (`✈️ `)** so flights stand out at a glance on the calendar. Use each airport's
   *local* time with its UTC offset so departure and arrival render correctly
   across timezones:

   ```bash
   gog cal create primary \
     --summary "✈️ Flight LHR→LIS TAP TP1351" \
     --from "2026-07-15T11:30:00+01:00" \
     --to   "2026-07-15T14:05:00+01:00" \
     --location "London Heathrow (LHR)" \
     --description "TAP TP1351 · booking ref XXX" \
     --account you@example.com
   ```

   For a 1-stop itinerary, span the event from first departure to final arrival
   and note the connection in the description. Timed events default to busy, so
   no `--transparency` is needed.

2. **Travel day**—an all-day event marked busy, so the flying day shows as
   unavailable to the user's booking link and people can't schedule calls then:

   ```bash
   gog cal create primary \
     --summary "Travel day" \
     --all-day --from "2026-07-15" --to "2026-07-16" \
     --transparency busy \
     --account you@example.com
   ```

   All-day end dates are **exclusive**: `--to` is the day *after* the last day to
   block. `--transparency busy` is essential—omit it and the event defaults to
   free/transparent and blocks nothing. If the flight arrives on a later
   calendar date than it departs (an overnight/red-eye), cover both days by
   setting `--to` to the day after arrival.

Repeat for every flight in the itinerary (e.g. both legs of a round-trip), each
with its own flight event and Travel-day coverage. Confirm the created events
back to the user (summary plus date/time).

## Step 6: Destination in another time zone—offer to set availability

When the trip lands in another time zone, offer in the same reply to update
the user's booking availability for the trip with the **travel-availability**
skill. Proceed on a yes.
