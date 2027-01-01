"""Makes the downloads of the country overview (/manifest/landen), in place:

    .venv/bin/python scripts/country_downloads.py

- Excel (nl, en): the columns Climate, Criminal Court and Tariff (I, J and K)
  after the existing ones, from app/data/landenlijst_data.json, and the names
  of the countries in the language of the file. The tariff is
  a formula on the scores, the thresholds in rows 3 and 4 and columns I and J.
  The rest of the file (scores, formulas, notes, colours) stays as it is. The
  results of all formulas are stored too, so a preview that does not calculate
  shows them.
- PDF (nl, en): made anew, with the text of the section Countries of the
  manifesto and the names of the countries in the language of the file.

Run it after a change of the data, of those texts or of a label
(docs/scorecard.md). For developers only: it needs openpyxl
(requirements-dev.txt) and Playwright (npm ci in tests/browser), and it works
on an empty temporary database. The app does not import it.
"""
import atexit
import html as html_lib
import importlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from copy import copy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(ROOT, 'app', 'static', 'brands', 'gu', 'downloads')
FIRST_ROW = 6
# What only the files say; every other label comes from the catalog.
TEXTS = {
    'nl': {
        'xlsx': 'bijlage_a_landenoverzicht_NL.xlsx', 'pdf': 'landenlijst.pdf',
        'title': 'Global Union: landenoverzicht', 'level': 'Niveau GU', 'invite': 'Uitnodigen',
        'yes': 'Ja',
        'sources': 'Bronnen: Economist Intelligence Unit, Democracy Index 2025; Transparency International, '
                   'Corruption Perceptions Index 2025; V-Dem (2026), verwerkt door Our World in Data, Human Rights '
                   'Index; NDC-register van de VN; VN-verdragenregister. Global Union Forum, {month}.',
        'notes': [
            ("Kolom 'Klimaat'", 'Klimaatoverleg (Akkoord van Parijs). {current}: lid, met een nieuw klimaatplan (NDC) '
             'in de huidige ronde, ingediend sinds november 2024. {outdated}: lid, zonder zo\'n plan. {na}: niet van '
             'toepassing (Taiwan, Kosovo). Bron: NDC-register van de VN, unfccc.int/NDCREG.'),
            ("Kolom 'Strafhof'", 'Internationaal Strafhof (ICC). {signed}: verdrag getekend, niet '
             'bekrachtigd. {none}: ook als het land zich terugtrok. {na}: niet van toepassing (Taiwan, Kosovo). '
             'Een land blijft lid tot zijn vertrek ingaat. Bron: ledenlijst van het Statuut van Rome, '
             'VN-verdragenregister, treaties.un.org.'),
            ('Peildatum', 'Klimaat en Strafhof: stand {date}.'),
            ("Kolom 'Tarief'", "Invoerrechten volgens de scorecard, voor landen die geen lid zijn van de GU. Vijf "
             "criteria tellen even zwaar mee, elk 0%, 2% of 4%, samen maximaal 20%. Per index: 0% vanaf de drempel in "
             "rij 4, 2% vanaf de drempel in rij 3, 4% daaronder. Klimaat: {current} 0%, {outdated} 2%, {none} 4%. "
             "Strafhof: {member} 0%, {signed} 2%, {none} 4%. {na} telt als 0%. Ontbreekt een van de drie indices, dan "
             "is er geen tarief ({na}). De kolom rekent mee als je een drempel aanpast."),
            ('Toeslag', 'De toeslag voor landen die een agressor steunen (5% of 10%) en uitsluitingen zijn niet '
             'meegeteld.'),
        ],
    },
    'en': {
        'xlsx': 'appendix_a_country_overview_EN.xlsx', 'pdf': 'country-list.pdf',
        'title': 'Global Union: country overview', 'level': 'GU level', 'invite': 'Invite',
        'yes': 'Yes',
        'sources': 'Sources: Economist Intelligence Unit, Democracy Index 2025; Transparency International, '
                   'Corruption Perceptions Index 2025; V-Dem (2026), processed by Our World in Data, Human Rights '
                   'Index; UN NDC registry; UN Treaty Collection. Global Union Forum, {month}.',
        'notes': [
            ("Column 'Climate'", 'Climate cooperation (Paris Agreement). {current}: member, with a new climate plan '
             '(NDC) in the current round, submitted since November 2024. {outdated}: member, without such a plan. '
             '{na}: not applicable (Taiwan, Kosovo). Source: UN NDC '
             'registry, unfccc.int/NDCREG.'),
            ("Column 'Criminal Court'", 'International Criminal Court (ICC). {signed}: treaty '
             'signed, not ratified. {none}: also when the country withdrew. {na}: not applicable '
             '(Taiwan, Kosovo). A country stays a member until its withdrawal takes effect. Source: list of parties '
             'to the Rome Statute, UN Treaty Collection, treaties.un.org.'),
            ('Reference date', 'Climate and Criminal Court: as of {date}.'),
            ("Column 'Tariff'", "Import duties according to the scorecard, for countries that are not members of the "
             "GU. Five criteria count equally, each 0%, 2% or 4%, up to 20% in total. Per index: 0% from the "
             "threshold in row 4, 2% from the threshold in row 3, 4% below that. Climate: {current} 0%, {outdated} "
             "2%, {none} 4%. Criminal Court: {member} 0%, {signed} 2%, {none} 4%. {na} counts as 0%. When one of the "
             "three indices is missing there is no tariff ({na}). The column recalculates when you change a "
             "threshold."),
            ('Surcharge', 'The surcharge for countries that support an aggressor (5% or 10%) and exclusions are not '
             'included.'),
        ],
    },
}


def make_app(folder):
    os.environ['DATABASE_URL'] = 'sqlite:///' + os.path.join(folder, 'downloads.sqlite3')
    os.environ['SECRET_KEY'] = os.environ['RESEND_API_KEY'] = 'country-downloads'   # required, not used
    os.environ['ANTHROPIC_API_KEY'] = ''
    os.environ.pop('MULTITENANT', None)
    sys.path.insert(0, ROOT)
    from app import create_app, metrics
    app = create_app()
    atexit.unregister(metrics._flush_at_exit)   # the temporary database is gone by then
    return app


def tariff_formula(n, labels, missing):
    """The scorecard of row n: 0, 2 or 4 percent per criterion."""
    index = '+'.join(f'IF({c}{n}>={c}$4,0,IF({c}{n}>={c}$3,2,4))'.replace(f'{c}$', f'${c}$') for c in 'BCD')
    climate = f'IF(I{n}="{labels["outdated"]}",2,IF(I{n}="{labels["none"]}",4,0))'
    icc = f'IF(J{n}="{labels["signed"]}",2,IF(J{n}="{labels["none"]}",4,0))'
    return f'=IF(OR(B{n}="",C{n}="",D{n}=""),"{missing}",({index}+{climate}+{icc})/100)'


def _style(target, source):
    for part in ('font', 'fill', 'border', 'alignment', 'protection'):
        setattr(target, part, copy(getattr(source, part)))


def make_excel(rows, lang, labels, headings, date_text):
    import openpyxl
    texts = TEXTS[lang]
    path = os.path.join(FOLDER, texts['xlsx'])
    book = openpyxl.load_workbook(path)
    sheet, notes = book.worksheets
    # The cached results: what Excel calculates, for a preview that does not.
    results = {}
    last = FIRST_ROW + len(rows) - 1
    for column, heading, width in zip('IJK', headings, (20, 16, 12)):
        sheet[f'{column}5'] = heading
        _style(sheet[f'{column}5'], sheet['G5'])
        sheet.column_dimensions[column].width = width
    for n, row in enumerate(rows, FIRST_ROW):
        if sheet[f'A{n}'].value not in (row['names']['en'], row['name']):
            raise SystemExit(f'{texts["xlsx"]} row {n}: {sheet[f"A{n}"].value} is not {row["name"]}')
        sheet[f'A{n}'] = row['name']
        sheet[f'I{n}'] = labels[row['climate']]
        sheet[f'J{n}'] = labels[row['icc']]
        sheet[f'K{n}'] = tariff_formula(n, labels, labels['na'])
        for column in 'IJK':
            _style(sheet[f'{column}{n}'], sheet[f'B{n}'])
        sheet[f'K{n}'].number_format = '0%'
        results[f'K{n}'] = labels['na'] if row['tariff'] is None else row['tariff'] / 100
        results[f'E{n}'] = str(labels[row['level_class']])
        invited = {'meets': texts['yes'], 'above': texts['yes'], 'below': labels['no'], 'insufficient': labels['na']}
        if str(sheet[f'G{n}'].value).startswith('='):
            results[f'G{n}'] = invited[row['level_class']]
        else:
            invited = {row['level_class']: sheet[f'G{n}'].value}
        row['invite_text'] = str(invited[row['level_class']])
    count = sum(row['invite_text'] == texts['yes'] for row in rows)
    results['G3'] = f'{count}' + sheet['G3'].value.split('& "')[1].rstrip('"')
    above = sum(row['level_class'] == 'above' for row in rows)
    results['G4'] = f'{above}' + sheet['G4'].value.split('& "')[1].rstrip('"')
    sheet.auto_filter.ref = f'A5:K{last}'

    # The second tab: after the last row, or over the rows of an earlier run.
    first = next((c.row for c in notes['A'] if c.value == texts['notes'][0][0]),
                 max(c.row for c in notes['A'] if c.value) + 2)
    for n, (subject, text) in enumerate(texts['notes'], first):
        notes[f'A{n}'], notes[f'B{n}'] = subject, text.format(date=date_text, **labels)
        for column in 'AB':
            _style(notes[f'{column}{n}'], notes[f'{column}19'])
    book.calculation.fullCalcOnLoad = True
    book.save(path)
    _store_results(path, results)


def _store_results(path, results):
    """Puts the result next to each formula of the first sheet (openpyxl writes only the formula)."""
    name = 'xl/worksheets/sheet1.xml'
    done = set()

    def fill(match):
        cell = match.group('cell')
        value = results[cell]
        done.add(cell)
        attributes = re.sub(r' t="[^"]*"', '', match.group('attributes'))
        if isinstance(value, str):
            attributes += ' t="str"'
        return (f'<c r="{cell}"{attributes}>{match.group("formula")}'
                f'<v>{html_lib.escape(str(value), quote=False)}</v></c>')

    with zipfile.ZipFile(path) as source, tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as out:
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as target:
            for item in source.infolist():
                data = source.read(item.filename)
                if item.filename == name:
                    text = re.sub(r'<c r="(?P<cell>[A-Z]+\d+)"(?P<attributes>[^>]*)>(?P<formula><f>[^<]*</f>)'
                                  r'<v\s*(?:/>|></v>)</c>', fill, data.decode('utf-8'))
                    data = text.encode('utf-8')
                target.writestr(item, data)
    if done != set(results):
        raise SystemExit(f'no place for the results of {sorted(set(results) - done)[:5]}')
    shutil.move(out.name, path)
    os.chmod(path, 0o644)


def make_pdf(rows, lang, page_text, headings, note, month, folder):
    from babel.numbers import format_decimal
    from app import i18n
    texts = TEXTS[lang]
    locale = i18n.format_locale(lang)

    def number(value, pattern):
        return '-' if value is None else format_decimal(value, format=pattern, locale=locale)

    e = html_lib.escape
    lines = []
    for row in rows:
        cells = [row['name'], number(row['di'], '0.00'), number(row['cpi'], '0'),
                 number(row['hri'], '0.000'), row['climate_text'], row['icc_text'], row['tariff_text'],
                 row['level_text'], row['invite_text']]
        lines.append(f'<tr class="{row["level_class"]}"><th scope="row">{e(cells[0])}</th>'
                     + ''.join(f'<td>{e(str(c))}</td>' for c in cells[1:]) + '</tr>')
    head = ''.join(f'<th scope="col">{e(str(h))}</th>' for h in
                   [headings['country'], 'DI', 'CPI', 'HRI', headings['climate'], headings['icc'],
                    headings['tariff'], texts['level'], texts['invite']])
    # The colours of the earlier file (and of the Excel file).
    source = f'''<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8"><title>{e(texts["title"])}</title><style>
@page {{ size: A4; margin: 14mm 14mm; }}
body {{ font: 8pt/1.35 Arial, Helvetica, sans-serif; color: #1a1a1a; margin: 0; }}
h1 {{ font-size: 17pt; text-align: center; color: #1F3864; margin: 0 0 10pt; }}
p {{ font-size: 9pt; line-height: 1.45; margin: 0 0 6pt; }}
table {{ width: 100%; border-collapse: collapse; margin: 10pt 0; }}
thead th {{ background: #1F3864; color: #fff; }}
th, td {{ text-align: left; padding: 2.9pt 5pt; border: 0.4pt solid #c8ccd4; }}
tr {{ break-inside: avoid; }}
.meets {{ background: #C6EFCE; }} .above {{ background: #D9E2F3; }}
thead th, td {{ white-space: nowrap; }}
.small {{ font-size: 7.5pt; }}
</style></head><body><h1>{e(texts["title"])}</h1>{page_text}<p class="small">{e(note)}</p>
<table><thead><tr>{head}</tr></thead><tbody>{"".join(lines)}</tbody></table>
<p class="small">{e(texts["sources"].format(month=month))}</p></body></html>'''
    file = os.path.join(folder, f'{lang}.html')
    with open(file, 'w', encoding='utf-8') as f:
        f.write(source)
    subprocess.run(['node', os.path.join(ROOT, 'scripts', 'country_pdf.js'), file,
                    os.path.join(FOLDER, texts['pdf'])], check=True,
                   env={**os.environ, 'NODE_PATH': os.path.join(ROOT, 'tests', 'browser', 'node_modules')})


def main():
    with tempfile.TemporaryDirectory() as folder:
        app = make_app(folder)
        from flask_babel import force_locale, gettext
        from app import i18n
        main_routes = importlib.import_module('app.routes.main')
        for lang in TEXTS:
            client = app.test_client()
            client.get(f'/lang/{lang}', base_url='https://localhost')
            manifesto = client.get('/manifest', base_url='https://localhost').get_data(as_text=True)
            overview = client.get('/manifest/landen', base_url='https://localhost').get_data(as_text=True)
            section = manifesto.split('id="landen"')[1].split('</section>')[0]
            paragraphs = [p for p in re.findall(r'<p>.*?</p>', section, re.S) if '<a ' not in p]
            note = html_lib.unescape(re.search(r'gu-landen__note">(.*?)</p>', overview, re.S).group(1))
            with app.test_request_context(), force_locale(i18n.format_locale(lang)):
                labels = {code: str(label) for table in (main_routes.LEVEL_LABELS, main_routes.INVITE_LABELS,
                                                         main_routes.CLIMATE_LABELS, main_routes.ICC_LABELS)
                          for code, label in table.items()}
                headings = {'country': gettext('Country'), 'climate': gettext('Climate'),
                            'icc': gettext('Criminal Court'), 'tariff': gettext('Tariff')}
                rows = [dict(row) for row in main_routes._LANDEN_DATA]
                percent = app.jinja_env.filters['percent']
                for row in rows:
                    row['name'] = main_routes.country_name(row, lang)
                    row['climate_text'], row['icc_text'] = labels[row['climate']], labels[row['icc']]
                    row['level_text'] = labels[row['level_class']]
                    row['tariff_text'] = labels['na'] if row['tariff'] is None else percent(None, row['tariff'])
                date_text = i18n.format_date(main_routes.SCORECARD_DATE, 'long')
                month = i18n.format_date(main_routes.SCORECARD_DATE, 'MMMM y')
                make_excel(rows, lang, labels, [headings['climate'], headings['icc'], headings['tariff']], date_text)
                make_pdf(rows, lang, ''.join(paragraphs), headings, note, month, folder)
            print(lang, len(rows), 'countries')


if __name__ == '__main__':
    main()
