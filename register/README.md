# India’s specified dams

The directory uses the National Dam Safety Authority (NDSA), Ministry of Jal Shakti, Government of India, [National Register of Specified Dams, May 2026](https://ndsa.gov.in/ndsa-backend/web/sites/default/files/2026-07/NATIONAL%20REGISTER%20OF%20SPECIFIED%20DAMS%202026_1.pdf) from the [NDSA reports catalogue](https://ndsa.gov.in/documents/reports). The PDF is about 212 MiB. JalRakshak stores the extracted facts locally, so only opening a source link requires the PDF. The [2023 state summary](https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=1989133&lang=1&reg=3) provides the earlier 6,138 completed and 143 under construction counts.

## Coverage and checks

The importer reads the 18 columns of the state tables on PDF pages 83–547, retaining each state serial and PDF page. State comes from the chapter, since the owner and dam safety organisation may be in another state. The importer leaves separate structures with the same name or a common reservoir as separate entries. Each entry has a unique project identification code (PIC).

The 6,814 rows match the 31 state and UT totals on printed page IV. Each state’s serials are contiguous. The 216 project codes under construction match the list on PDF pages 38–49. This list and the other special tables are used only for reference, so no dam is counted twice. A status of completed follows the register’s convention, which can include failed dams. It does not certify present operation, structural condition or safety. Use owner information for engineering decisions and official warnings for emergencies.

## Data fields

| Fields | Meaning |
|---|---|
| pic, name, state, district, state_serial | Project ID, name, geographic jurisdiction, district and printed serial |
| status, commissioned | Classification in May 2026 and year of commissioning. The year is empty for projects under construction. |
| type, purpose, river, basin | Structure, primary purpose, watercourse and basin. WFR and EFR denote west-flowing and east-flowing rivers. |
| owner, sdso | Dam owner and designated dam safety organisation |
| height_m, length_m | Height above the lowest foundation and length in metres |
| gross_mcm, effective_mcm | Gross and effective reservoir capacities in million cubic metres |
| shared_reservoir | A star in either published capacity marks a shared reservoir. Avoid summing repeated capacities. |
| spillway_m3_s, seismic_zone | Designed spillway capacity in cubic metres per second and the published zone |
| coordinates, lat, lon | Published coordinates and their decimal conversion for the map |
| pdf_page, source_edition, source_url | PDF viewer page and reference in the CSV. JSON stores the edition and base URL once. |
| aliases, notes | Extra search terms and cautions added by JalRakshak. Aliases can include related reservoir names and common spellings. |

A dash or empty cell in the source is stored as null in JSON and blank in the CSV. Two district cells, 82 river cells, two purpose cells and one safety organisation are unavailable. Gross capacity is absent for 12 records, effective capacity for 15 and numeric spillway capacity for 78. The notes retain four non-numeric NOF entries. The source flags 31 structures as sharing reservoirs. Effective storage exceeds gross storage at Salgara (D)St and Tisgaon. Their source values are retained with warnings. Decimal coordinates are for reference. Rollover at 60 minutes or seconds and unusual mixed notation are flagged.

Names are cleaned for line wrapping, punctuation and spacing. Irrig. and Hydro. are expanded to Irrigation and Hydropower. Some extra search terms are listed in [aliases.json](aliases.json). Examples of alternate naming can be found in the [KSEB Banasurasagar profile](https://dams.kseb.in/?p=1) and the [CWC reservoir compendium](https://www.cwc.gov.in/sites/default/files/compendium1122020.pdf). The register supplies no time series. The nearest three stations within 25 km are linked by straight-line distance only, using the coordinates in the separate archive. Do not attribute their readings to a dam without confirming that the instrument measures that reservoir.

## Local API and files

Start the project, then try these local routes.

- `/api/dams?q=Jawai` returns the edition, total matches, offset and results. Pagination defaults to 100 records. Set `limit` between 1 and 6814.
- `/api/dams?state=Maharashtra&status=under_construction&offset=0&limit=20` applies the state and status filters. The other status is `completed`.
- `/api/dams/RA11HH0039` returns a profile with its source link.
- `/data/dams.json` and `/data/India-Dams-NRSD-2026.csv` contain the full dataset.
- `/api/stations` and `/api/replay` remain dedicated to gauge data. An ID from the dam register is not a gauge ID.

## Optional verification and rebuild

From the project root, with the research dependencies installed, run `python check_dams.py`. Run `node register/verify.js` to check the browser index against every name and code and the listed aliases. Neither test requires network access.

Rebuilding is optional. Save the linked official PDF, install PyMuPDF 1.26.6 in a Python 3.11 or 3.12 environment, then run the following in a fresh copy of the project.

    python register/build.py "path/to/NRSD-2026.pdf"
    python check_dams.py
    node register/verify.js

The importer checks the source digest and is specific to this edition. A revised PDF can have different table coordinates, pagination, names and status totals. Review the new layout, summary and aliases before importing another edition.
