# JalRakshak · GitHub Pages edition

Open [START-HERE.md](START-HERE.md) for the no-card public deployment steps. On Windows you can also double-click START-HERE.html after extracting the ZIP. GitHub Pages hosts the public dashboard. A scheduled GitHub Actions workflow builds a dated snapshot using the same source parsers as the local app. The browser creates single-site and filtered PDF reports. This version uses a public repository, one free account and no user-supplied tokens.

## Public site and local copy

- The packaged release covers 6,814 register entries. Public readings cover only a subset. Check field timestamps, units, quality flags and sources. Do not rely on this site for emergency decisions.
- The public workflow attempts to publish hourly and keeps a temporary cache of its last provider responses. It rotates station, archive and satellite checks. There is no always-on API. Dynamic profile lookups and a fast background scheduler are available when running the full local Python app.
- In the hosted website the update button reloads the latest snapshot. Maps, searchable registers, source histories, dated observations, news, CSV and PDF generation work without a hosted Python server. Published station model inputs may be sparse. The desktop build can also read a local CSV or request a provider file directly.
- For a local test of the public build install requirements-test.txt in Python 3.12, install Chromium with Playwright and run **python publish.py --offline** followed by **python check_pages.py --full**. The test serves the site under a repository subpath. Run **python -m http.server 8000 --bind 127.0.0.1 --directory dist** to inspect the generated website. Running publish.py without --offline also requests external data.
- The bundled browser PDF renderer uses pdf-lib and its dependencies. See publication/pdf-licenses.txt for credits.

## Local application and technical references

The remaining instructions apply to the full desktop version, including its local FastAPI routes and update intervals. Use START-HERE for the hosted schedule.

## Run on Windows

1. Install [64-bit Python 3.12](https://www.python.org/downloads/). Python 3.11 also works with the declared package requirements. Include pip and the Python launcher during setup.
2. Extract the entire ZIP into a new folder. Open the extracted JalRakshak folder and double-click **Start.bat**.
3. Allow the first run to install packages in a project-only .venv folder. Keep the terminal open. If the browser does not open automatically, use the address it prints, usually [http://127.0.0.1:8000](http://127.0.0.1:8000). The launcher can choose a free port if 8000 is in use.
4. Stop the server with Ctrl+C. Run Start.bat again to reopen it. The bundled register, readings, maps and models remain usable without internet after successful setup.

The desktop launcher listens only on your computer. The website needs the local server. Opening the HTML file from Explorer will not load the APIs. You do not need an API key, a separate database, Node.js, Conda or a GPU to use the dashboard.

### Manual installation in Windows PowerShell

In the extracted folder containing day15.py, run

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe day15.py
```

### macOS and Linux

In the same project folder with Python 3.11 or 3.12 and venv installed, run

```sh
python3 start.py
```

For a manual start, run

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python day15.py
```

The manual command uses port 8000. Close an older server using that port first. If startup fails after copying the app, extract a fresh copy and run setup again. A virtual environment is machine-specific. Check the terminal for package errors and confirm that your computer has internet access and the correct local time.

## Find a site

- Search **Mettur** for all four measurement types. A state gauge in feet and a CWC water elevation in metres can use different vertical reference points.
- Search **Jawai** for a mapped reservoir and a satellite example. Try **Loktak Lake** for a mapped water body. Enter latitude and longitude such as **24.57, 93.82** for an unlisted site. Coordinate input accepts 6–38° N and 68–98° E, a rectangular regional search window. Only a satellite lookup is attempted at a supplied point.
- Open **Dams** and filter by **With readings**, **All four readings**, **CWC gauge link** or **Reservoir outline**. Saved readings are dated and can be old. Choose **All readings · CSV** for all 6,814 rows with available measurements, timestamps, units and sources. The register download contains the original structural specifications.
- Open **Sources and refresh times** on a site for the last check per provider. Use **Reading history** to switch quantities. A chart uses a single source, unit and measurement definition. The archive and model tests are separate from current observations.

## Explore, download and reopen

- On all location maps and the dam directory, use a wheel, trackpad scroll, pinch, double-click, drag or keyboard arrows and plus/minus. Choose the expand button below the zoom buttons, then Escape to return. The optional Street map layer needs internet. Natural Earth gives broad geographic context offline.
- Open a dam, station or water body. Choose **Download PDF** for a dated A4 summary. Select **Include history** to add tables and charts for series with two or more saved observations. The most recent 20 same-series points can be included. When a source is still checking, wait for it to finish to include the response.
- From **Dams**, set your filters and choose **Filtered readings · PDF**. The PDF includes every matching dam across all directory pages in the selected order. Each page holds up to 12 numbered entries. The header gives the range and total, and the footer shows the page number and page count. Available readings carry source links and dates. “No saved readings” keeps the dam visible when no measurements are on file. To export only sites with readings, select **With readings** first. An individual profile has additional release components and times. Both CSV downloads keep all 6,814 register IDs. Missing fields stay blank.
- On **Home**, open **Sources & ranking** to check background activity. The three leading profiles use Google News RSS headlines matched to registered dams in the past seven days. Matching requires a water-related headline, a recognised name and location checks when needed. Ambiguous matches are dropped. The ranking halves the weight of a report every three days and discounts repeat publishers. These are monitored news mentions. Coverage and matching can be incomplete. The publisher and article link identify each story.
- If you close only the browser, reopen the URL in the running terminal. If the terminal was closed too, launch Start.bat again. Closing the local server stops updates. A running hosted server continues independently of your computer.

## Coverage at release

| Category | Count |
| --- | ---: |
| Specified dams in the May 2026 national register | 6,814 |
| Dam profiles with a matched reporting feed | 396 |
| Dam profiles with at least one saved observation | 260 |
| Water level / storage / inflow / reported outflow | 258 / 234 / 134 / 41 |
| Dams with all four fields including reported outflow | 19 |
| Dams with level, storage, inflow and any release component | 113 |
| Dam profiles with a matched reference reservoir outline | 5,956 |
| Additional searchable geographic and monitoring records | 34,671 |
| Station archives | 771 |
| Bundled satellite examples | 22 |

These are counts of records, not a count of simultaneous or real-time readings. The source dates differ. A feed may have no data. Some entries describe the same reservoir, a different structure on that reservoir, or a gauge downstream. Separate station and water-body entries have their own identities. The name index is extensive but incomplete. Try a second spelling or coordinates if a place is missing.

**Accuracy and use.** No app can guarantee 100% accuracy from these inputs. Publication may be delayed, revised or discontinued. Current storage cannot be inferred from registered capacity, and gate discharge capacity is not actual outflow. A missing measurement stays blank. Estimates and historical data are unsuitable for directing dam operations or emergency decisions. Consult the responsible operator and [official flood advisories](https://ffs.india-water.gov.in/).

## How readings update

While the process is running, automatic checks continue with the browser closed. The scheduler rotates through linked CWC stations, checks eight shared feeds, checks news every 30 minutes and revisits recent dam satellite lookups. The hosted configuration also downloads large station files. A visible profile checks for new data every 15 minutes, subject to provider intervals. Internet access is required for new measurements. The app needs no paid API credentials. Check provider availability and terms. See [START-HERE.md](START-HERE.md) for the separate GitHub schedule and limits.

| Source | Values used | Normal minimum interval |
| --- | --- | --- |
| [Central Water Commission flood forecasting network](https://ffs.india-water.gov.in/) | Observed water level, inflow, river and canal outflows, where available | 15 min |
| [CWC weekly reservoir bulletins](https://rsms.cwc.gov.in/frameWork/web/bulletin-report-page) | Reported elevation and live storage for 178 matched sites | 12 h |
| [Tamil Nadu Agriculture](https://tnagriculture.in/ARS/home/reservoir/) and [Chennai Metro Water](https://cmwssb.tn.gov.in/lake-level) | Level, storage, inflow and outflow where reported | 2 h |
| [Kerala SDMA](https://sdma.kerala.gov.in/dam-water-level/) | Electricity board and irrigation reports for levels, storage and discharges | 3 h |
| [National Water Data Portal](https://nwdp.nwic.gov.in/) | Karnataka reservoir reports, Andhra Pradesh levels and storage | 8 h / 12 h |
| National Water Data Portal station files | Separate station readings. Use Check now on desktop for files that can exceed 50 MB. Hosted mode checks each group about every 22 hours | 6 h |
| [Earth Search](https://element84.com/earth-search/) | Sentinel-2 Level-2A surface classifications for the selected location | 6 h |

Report intervals and observation intervals differ. **Check now** attempts an earlier check, subject to a two-minute limit for repeat requests. Failed requests retain saved values. “Checked” means that the request ran, not that the measurement arrived recently. Timestamps without a timezone in Indian source data are interpreted as IST. A date-only report has no invented measurement hour. Weekly reports within eight days are classified as weekly. Daily means today or yesterday. Timed observations are recent up to six hours, delayed up to 24 hours, then older. Source links may go to a public station portal where a code must be selected.

Live storage is a technical name for usable storage. Gross storage and other reported storage are labelled separately. MCM is one million cubic metres. The app converts BCM by multiplying by 1,000, TMC by 28.316846592, million cubic feet by 0.028316846592, and cusecs to cubic metres per second by 0.028316846592. A river release, canal withdrawal or spillway value is labelled separately. These values are never automatically summed to infer a total.

The latest observation for each field uses its own date. Timed values precede day-only values on the same day. Cross-source level readings can refer to different zeros. Reports with missing headers or invalid dates can be skipped. New source station names and schema changes may require updates to the crosswalk in observatory/catalog.json or the parsers.

### Weekly CWC setup

The weekly index is a dynamic page. JalRakshak first looks for an installed Microsoft Edge or Google Chrome, then a local Playwright Chromium installation. A missing browser affects only bulletin discovery. If needed, install the optional browser once with `.venv\Scripts\python.exe -m playwright install chromium` on Windows, or `.venv/bin/python -m playwright install chromium` on macOS or Linux. On minimal Linux systems, Chromium may also require operating-system browser libraries.

When automatic discovery is unavailable, copy an official bulletin PDF link from the CWC index. Run the following command using the virtual environment's Python and replacing the example link with the desired PDF

```sh
python import_bulletin.py "https://rsms.cwc.gov.in/admin/storage/bulletins/bulletin-24-12-2026-136.pdf"
```

### Satellite interpretation and attribution

Contains modified Copernicus Sentinel data (2026 and later passes as retrieved). [Element 84 Earth Search](https://element84.com/earth-search/) provides a STAC search of Sentinel-2 L2A. The app reads the 20 m [scene classification layer](https://sentiwiki.copernicus.eu/web/s2-processing) from public cloud-optimised GeoTIFFs. It tries the three newest returned candidates and prefers the first usable local view. The pass timestamp is shown. Imagery may be days old. A 4 × 4 km sample contains 200 × 200 pixels. Class 6 is water, 4 vegetation and 5 non-vegetated land. Remaining pixels, including clouds, shadow and no-data areas, are treated as uncertain. A surface estimate requires at least 90% usable pixels. The displayed amount counts observed water pixels at 0.0004 km² each. It excludes unclassified pixels and may miss water, especially in mountain shadows.

The local window includes nearby water outside the reservoir. A separate estimate inside a simplified [NWDP reservoir outline](https://nwdp.nwic.gov.in/dataset/reservoir) is shown only where one tile contains the whole outline, it covers at least 100 pixels, the raster area is within 15% of the reference area and the classification threshold is met. The original outline coordinates were transformed to WGS 84. Dam identifiers, name checks and proximity to the boundary were used for matching. Simplification and georeferencing affect results. A reference outline may omit newly flooded areas and does not establish a current shoreline. Detected water area does not establish water level, stored volume, inflow or outflow. The app never fills these fields with satellite guesses.

Geographic search includes 34,248 selected water-feature records from [GeoNames](https://www.geonames.org/), filtered from the India download with added aliases and labels under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), and 423 additional source records. Some features have several names or point locations. River coordinates identify a single location. Maps use Natural Earth data and optional OpenStreetMap tiles. The animated dam and orbit in the header are illustrations.

### Local data and checks

The service saves source results in `~/.jalrakshak/water-v4.sqlite`. Set `JALRAKSHAK_CACHE` to choose another directory. To prevent observation refreshes, set `JALRAKSHAK_OFFLINE=1` before starting. Optional street maps, weather and the archive download are separate online actions. A satellite lookup sends a small bounding box around the chosen point to the search service. Gauge queries use the station code. Cached data is kept locally.

Run `python check_live.py` with the installed project environment. It checks all register keys, the 178 weekly level and storage pairs from 24 December 2026, 76 Tamil Nadu values from 25 December, missing values, incorrect station IDs, old and future dates, pixel counts, coverage thresholds and cache recovery. The 432 source-field checks validate parsing and conversion. They do not independently verify the original instruments or certify the platform for government operations.

Open [local API documentation](http://127.0.0.1:8000/docs) while running. Use `/api/observations/TN12HH0005?refresh=false` for a saved-only example or omit the query to start a background refresh. While checks are running, poll with `refresh=false`. Use the hosted entrypoint and persistent volume for a shared site. Before public deployment, review source licences, confirm station identities with operators, monitor data quality and provide production access controls.

## Search India’s dams

Open **Dams** or go directly to http://127.0.0.1:8000/#dams after starting the server. The search box on Home searches dam profiles, geographic records and archived stations. The label on each result tells you which you are opening.

The May 2026 National Register of Specified Dams covers 6,814 entries in 31 states and union territories. The register classifies 6,598 as completed and 216 as under construction. This edition supersedes the 2023 total of 6,281 for the dashboard. It covers the specified structures in this edition. Smaller unregistered dams, local check dams and historical structures outside the register can be absent.

- Search by name, project identification code (PIC), river, basin, owner, state or district. Common aliases such as KRS, Mullaperiyar and Banasura Sagar also work. Try **Jaswant Sagar** in Jodhpur or select **Rajasthan** to see all 316 entries there.
- Choose **Under construction** to see the 216 projects in that category. Results can be sorted by height, gross capacity, name or commission year. Use the page box to jump to any page.
- Select a map number to zoom in, then a dot to open a profile. On a phone, choose **Show map**. The map includes all filtered records. The profile shows the source page and reference coordinates. For example, http://127.0.0.1:8000/#dams/UA34VH0012 opens Tehri.
- Use **Dam register · CSV** for the full CSV, also included in `web/data/India-Dams-NRSD-2026.csv`. For definitions, source links and verification, see [register/README.md](register/README.md).

A dam profile lists specifications. Capacity is measured in million cubic metres and describes how much a reservoir can hold. The 771 station records report water levels at specific gauges. A nearby station may measure a different river. Open a station to see its archived readings and the date of the latest observation. No readings or forecasts were generated from dam specifications.

## Explore the station dashboard

Select a **Station** result to open its past readings. Use the info button on any number to see what it means for that station. Choose Model tests to see how the six-hour predictions compared with later measurements. Change the time group to see how well they worked when the water rose. The dam animation is an illustration. Use the pause control in its bottom right corner to stop the motion. It also respects reduced motion settings.

## Try a six-hour estimate

1. Open Akhuapada. Scroll below the chart to Try a six-hour prediction and select Try an example. Select Find this hour on the chart to compare it with the actual reading. The estimated reading for 4 July 2026 at 03:00 IST is 16.41 m. The later archive value was 16.50 m. This single example was chosen to show a rise.
2. Choose Check the latest file to request the official manual hourly basin file. If the necessary hours are missing, the computation stops. If the file is old, any calculation is historical. The server caches the successful file for 15 minutes. This leaves the fixed dashboard archive unchanged.
3. Alternatively expand How to use your own readings and select Download an example, then open a CSV with exactly the same three columns and real readings from the named gauges. The manual CWC file also works. The local browser reads selected files. Only Akhuapada and Anandpur have fitted new-input models. The former needs both gauges and the latter needs Anandpur only. Use each instrument's own reference in metres and local IST. Provide up to 168 hours ending at the latest hour. Core readings are required at 0, 1, 3 and 6 hours back for each gauge. The input and forecast range checks can withhold an unprecedented real event.
4. In Stations search Jodhpur to revisit Luni. The Model tests page shows the baseline, rising hours, delay experiments and two pilot crossing studies. The CSV downloads contain precomputed backtests. All six-hour forecasts refer to the hour six hours after the last input. The input may be older than the actual time of calculation.

## Record genuine forward tests locally

Use a separate environment for the optional model tools so the earlier setup stays intact.

    conda create -n jal-research python=3.11 -y
    conda activate jal-research
    python -m pip install -r training.txt
    python prospective.py

Each invocation checks the official pilot file once and exits. It writes prospective.sqlite and prospective_results.csv locally. It sends no alerts. Only readings at most two hours old can produce new entries. It records issue time, observation time and the actual target time. Available lead is six hours minus the age of the input. Later runs score the original estimate against the first matching target reading they find. Duplicated runs preserve the first prediction. No future predictions are bundled. If the archive never arrives promptly, the log will stay empty. Later source revisions may change observations.

## Validate and reproduce

In the research environment run

    python check_dams.py
    python check.py
    python test_prospective.py

The dam check verifies coverage, the CSV and the register API offline. The station check verifies both station errors on every released row and exercises the API. The prospective check uses historical fixtures in an in-memory database. With Node.js installed, node verify.js checks the browser examples plus missing, conflicting and future inputs. To check all 8,114 browser estimates against Python, pass web and the path to the CWC 004 manual 2026 CSV as the two arguments. A newly downloaded archive may have revisions.

The following optional commands rebuild the screened experiments using the supplied compressed source history. Run in a fresh copy to retain the original release. They use the CPU, up to five processes, and replace the local results. The dashboard runs without retraining.

    python model/train.py
    python model/crossings.py
    python model/pack.py
    python model/export.py
    python check.py

The training data are in model/data/history.npz. Each series has an hour index since 1 January 2021 and a level in metres. Exact-hour gaps are preserved. No raw 3 GB download is needed. The optional raw importer model/prepare.py uses the earlier Rajasthan and CWC metadata plus a separate input directory containing raj.csv and manual/ with the applicable resources in manual_urls.txt. To reconstruct using the same archive vintage, use

    python model/prepare.py INPUT_DIRECTORY 003 004 005 006 007 008 009 010 011 012 013 014 015 031 27 998

Files published later may differ. The supplied web/data/unfiltered.csv freezes the earlier, unscreened experiment. The dam register JSON and CSV are separate reference data. The remaining files in web/data are station results. The Sources section describes the chronological splits, model selection rule, possible leakage through reporting delays, range checks and underlying sources. No raw or forecast precipitation is mixed into the gauge models. Authoritative warnings should be checked with the Central Water Commission at https://ffs.india-water.gov.in/ and local authorities.

## Limits

The 771 station records include reservoirs and some gauges with limited or overlapping metadata. They cover part of India. A central limitation is the availability of timely gauge reports. The last archived date varies by station. Fixed reference levels at the two Odisha pilots come from the Odisha Water Resources bulletin of 27 October 2025. These levels should be rechecked before any future operational use. Observations are station-relative readings. A predicted reading cannot establish inundation, water depth on roads or evacuation needs.

The national mean pools station-hours. The screen was added after reviewing the first experiment and removed questionable readings from both inputs and outcomes. It may exclude genuine extremes. The two runs have different samples. The model comparisons are retrospective and exploratory. No claim of national warning accuracy, best-in-class performance or prospective reliability is supported. Independent testing on future high-water events and official review remain necessary.

The offline map uses Natural Earth physical features. Optional map tiles are credited to OpenStreetMap. Chart.js, Leaflet and Inter license notices are bundled under web/assets and web/fonts. PDF reports use DejaVu Sans with its licence in observatory/fonts. Station and series sources are linked in the dashboard and in model/data. Check the providers' terms before redistribution.
