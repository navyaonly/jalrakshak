"""Import the May 2026 NDSA state tables. Optional rebuild only. See README."""
import bisect
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "web" / "data"
SOURCE = "https://ndsa.gov.in/ndsa-backend/web/sites/default/files/2026-07/NATIONAL%20REGISTER%20OF%20SPECIFIED%20DAMS%202026_1.pdf"
PDF_SHA = "ccc0c9923fbfecfd63ac3c681b06549ab2ad905abb0d618ad91f48e2ce1fcac5"
SUMMARY = json.loads((HERE / 'counts.json').read_text(encoding='utf-8'))
# State chapter starts, printed pages. PDF page 78 is printed page 1.
CHAPTERS = [3, 7, 21, 25, 29, 35, 53, 57, 97, 101, 107, 111, 119, 137, 145,
            149, 213, 357, 361, 365, 369, 373, 387, 391, 411, 415, 427, 445, 449, 459, 465]
# Table rules in PDF points, left to right. Use word centres so wrapped cells
# stay in their column even when text touches a neighbouring rule.
XS = [21.6, 41.04, 97.2, 146.88, 191.52, 234, 288, 329.76, 372.96, 409.5,
      455.04, 496.08, 534.24, 581.04, 614.16, 652.32, 695.52, 737.64, 771.12]
ALIASES = json.loads((HERE / 'aliases.json').read_text(encoding='utf-8'))

def read_table(words, rules, page):
    state = SUMMARY[bisect.bisect(CHAPTERS, page - 77) - 1][0]
    header = min(y for x, y, _, _, t, *_ in words if t == '01' and x < 40)
    ys = []
    for y in sorted(y for x, y, x2, _ in rules if x < 26 and x2 < 45 and y > header + .5):
        if not ys or y - ys[-1] > 1:
            ys.append(y)
    assert len(ys) >= 2, page
    grid = [[[] for _ in range(18)] for _ in range(len(ys)-1)]
    for x, y, x2, y2, t, *_ in words:
        j = bisect.bisect(XS, (x+x2)/2) - 1
        i = bisect.bisect(ys, (y+y2)/2) - 1
        if 0 <= i < len(grid) and 0 <= j < 18:
            grid[i][j].append((round(y, 1), x, t))
    for row in grid:
        cells = [' '.join(t for y, x, t in sorted(c)) for c in row]
        yield cells + [page, state]

def extract(path):
    import pymupdf
    with open(path, 'rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest() != PDF_SHA:
            raise ValueError('This importer requires the May 2026 edition and page layout. See '+SOURCE)
    with pymupdf.open(path) as doc:
        for n in range(83, 548):
            page = doc[n-1]
            words = page.get_text('words')
            if not any(w[4] == 'PIC' for w in words):
                continue
            rules = [d['rect'] for d in page.get_cdrawings()
                     if 70 < d['rect'][1] and d['rect'][3] < 570 and abs(d['rect'][1]-d['rect'][3]) < .1]
            yield from read_table(words, rules, n)

def clean(v):
    return v if v and v != '-' else None

def number(v):
    return float(v.rstrip('*')) if clean(v) else None

def convert(row):
    (serial, pic, name, sdso, owner, location, year, kind, basin, river, district,
     zone, height, length, gross, effective, spillway, purpose, page, state) = row
    assert re.fullmatch('[A-Z]{2}[0-9]+[A-Z]{2}[0-9]{4}', pic), pic
    assert year.isdigit() or year == 'Under Construction', (pic, year)
    a, b, c, d, e, f = map(float, re.findall(r'\d+(?:\.\d+)?', location))
    assert 'N' in location and 'E' in location and max(b,c,e,f) <= 60
    lat, lon = round(a+b/60+c/3600, 6), round(d+e/60+f/3600, 6)
    assert 6 < lat < 38 and 68 < lon < 98
    # Join words split at the end of a printed line.
    name = re.sub(' -(?=[a-z])', '', name).replace('- ', '-').replace(' -', ' -' if ' - ' in name else '-')
    name = name.replace('Honnamachana hally','Honnamachanahally').replace('Sheelavanthana koppa','Sheelavanthanakoppa')
    name = re.sub(r'(?<=[a-zA-Z])\(', ' (', name).strip(' ,.')
    gross_num, effective_num = number(gross), number(effective)
    notes = []
    if gross_num is not None and effective_num is not None and gross_num < effective_num:
        notes.append('The register lists effective storage above gross storage. Verify both figures with the owner.')
    if max(b,c,e,f) == 60 or (b%1 and c) or (e%1 and f):
        notes.append('The register uses unusual coordinate notation. Check the original location before use.')
    if spillway == 'NOF':
        notes.append('The register gives NOF in the spillway field.')
    return dict(pic=pic, name=name, state=state, district=clean(district), river=clean(river),
                basin=basin, status='Completed' if year.isdigit() else 'Under construction',
                commissioned=int(year) if year.isdigit() else None,
                type=kind.replace('/ ', '/'), purpose={'Irrig.':'Irrigation','Hydro.':'Hydropower'}.get(purpose,clean(purpose)),
                height_m=number(height), length_m=number(length), gross_mcm=gross_num,
                effective_mcm=effective_num, shared_reservoir='*' in gross+effective,
                spillway_m3_s=number(spillway) if spillway!='NOF' else None,
                seismic_zone=int(zone), owner=owner, sdso=clean(sdso), lat=lat, lon=lon,
                coordinates=location, state_serial=int(serial), pdf_page=page,
                aliases=ALIASES.get(pic,[]), notes=notes)

def validate(records):
    pics = {r['pic'] for r in records}
    assert len(pics) == len(records) == 6814
    assert set(ALIASES) <= pics, set(ALIASES) - pics
    assert all(r['name'] and r['height_m'] > 0 and r['length_m'] > 0 for r in records)
    assert all((r['status']=='Completed') == bool(r['commissioned']) for r in records)
    for state, total, done, building in SUMMARY:
        group = [r for r in records if r['state']==state]
        assert [r['state_serial'] for r in group] == list(range(1, total+1)), state
        assert sum(r['status']=='Under construction' for r in group) == building, state
        assert sum(r['status']=='Completed' for r in group) == done, state
    assert sum(r['status']=='Completed' for r in records)==6598
    assert sum(r['status']=='Under construction' for r in records)==216

def export(rows):
    records = list(map(convert, rows))
    validate(records)
    dataset = dict(edition='May 2026', source=SOURCE, records=records)
    (DATA/'dams.json').write_text(json.dumps(dataset, ensure_ascii=False, separators=(',',':')), encoding='utf-8')
    with (DATA/'India-Dams-NRSD-2026.csv').open('w', encoding='utf-8-sig', newline='') as f:
        file = csv.DictWriter(f,fieldnames=[*records[0], 'source_edition', 'source_url'])
        file.writeheader()
        for r in records:
            file.writerow({**r,'aliases':' | '.join(r['aliases']), 'notes':' '.join(r['notes']),
                           'source_edition':'NDSA NRSD May 2026','source_url':SOURCE+'#page='+str(r['pdf_page'])})
    print('Verified and exported', len(records), 'dams across',len(SUMMARY),'states and UTs.')

if __name__ == '__main__':
    export(extract(sys.argv[1]))
