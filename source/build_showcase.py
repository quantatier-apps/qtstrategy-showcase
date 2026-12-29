"""Render both Showcase entry points from a checked-out Community repository."""
from argparse import ArgumentParser
from decimal import Decimal
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
from shutil import copyfile
from string import Template


# Use the existing Showcase URL layout. Only named, public Community assets may enter the output.
SOURCE = Path(__file__).resolve().parent
ROOT = SOURCE.parent
REPO = 'https://github.com/quantatier-apps/community'
WORKBENCH = 'docs/workbench/'
LANGUAGES = {'en': 'index.html', 'zh-CN': 'index_ZH.html'}


def read_field(pattern, source):
    """Require each public reference or measurement, failing before a stale example can ship."""
    match = re.search(pattern, source, re.M)
    if match is None:
        raise ValueError(f'Community document changed. Review the field matching {pattern!r}')
    return match.group(1)


def read_example(product):
    """Use the published two-run table, keeping signed values and precision from the CSV example."""
    # Workbench uses identical fills. Extract both columns and reject changes that invalidate the narrative.
    table = product.split('#### Same fill, different costs', 1)[1].split('\n\nOne extra point', 1)[0]
    rows = [[item.strip().strip('*') for item in line.strip('|').split('|')]
            for line in table.splitlines() if line.startswith('|')][2:]
    fill, gross, commission, slippage, net = rows
    if any(len(row) != 3 for row in rows) or not all(
        row[0].startswith(label) for row, label in zip(rows, (
            'Buy at ', 'Gross P&L', 'Commission', 'Slippage cost', 'Net P&L'
        ))
    ):
        raise ValueError('The two-run cost table has changed structure.')
    if fill[1] != fill[2] or gross[1] != gross[2] or commission[1] != commission[2]:
        raise ValueError('The two examples no longer isolate slippage.')
    size, price = fill[1].split(' at ')
    values = {'quantity': size, 'price': price, 'time': fill[0].split(' at ')[1]}
    # Verify the two recorded amounts rather than calculating a new strategy result in the browser.
    for column in (1, 2):
        g, fee, cost, result = [Decimal(row[column].replace('−', '-')) for row in (gross, commission, slippage, net)]
        if not all(value.is_finite() for value in (g, fee, cost, result)) or g - fee - cost != result:
            raise ValueError('Published cost reconciliation failed.')
        values[f'cost_{column}'] = format(cost.normalize(), 'f')
        values[f'net_{column}'] = net[column]
    if Decimal(values['cost_2']) != 2 * Decimal(values['cost_1']):
        raise ValueError('The slippage comparison has changed.')
    values.update(gross=gross[1], fee=commission[1], change=values['cost_1'])
    return values


def get_content(community):
    """Read the current README, worked example and report guide once for both language versions."""
    home = (community / 'README.md').read_text(encoding='utf-8')
    product = (community / WORKBENCH / 'README.md').read_text(encoding='utf-8')
    runs = (community / WORKBENCH / 'user_guide/backtests/run_range.md').read_text(encoding='utf-8')
    data = read_example(product)
    # Keep guide directories, updates and invitation targets bound to the links used by Community.
    for key, title in [('guides', 'U · User Guides'), ('articles', 'T · Technical Articles'),
                       ('updates', 'Product News & Updates'), ('issues', 'open a new issue')]:
        url = read_field(r'\[' + re.escape(title) + r'\]\(([^)]+)\)', home)
        suffix = r'/issues/new/choose' if key == 'issues' else r'/discussions/[1-9][0-9]*'
        if not re.fullmatch(re.escape(REPO) + suffix, url):
            raise ValueError(f'Unexpected Community destination for {title}.')
        data[key] = url
    if len({data['guides'], data['articles'], data['updates']}) != 3:
        raise ValueError('The two series and the announcements must have distinct destinations.')
    data['email'] = read_field(r'\(mailto:([\w.@+-]+)\)', home)
    data['version'] = read_field(r'Community ([\d.]+) is an invitation-only preview', product)
    data['platform'] = read_field(r'invitation-only preview for (Ubuntu .*? on amd64)\.', product).replace(' on ', ' · ')
    data['sessions'] = read_field(r'^## Run [\d,]+ minutes over ([\d,]+) sessions', runs)
    data['bars'] = read_field(r'^## Run ([\d,]+) minutes over', runs)
    data['short_bars'] = read_field(r'uses (\d+) synthetic one-minute bars for', product)
    data['repo'] = REPO
    data['product'] = REPO + '/blob/main/' + WORKBENCH + 'README.md'
    data['guide'] = REPO + '/blob/main/' + WORKBENCH + 'user_guide/'
    data['notices'] = REPO + '/blob/main/' + WORKBENCH + 'THIRD_PARTY_NOTICES.md'
    # Use the exact report and workflow images referenced by the public homepage, with local URLs.
    images = {}
    for key, filename in [('report', 'long_report.png'), ('diagram', 'research_workflow.png')]:
        path = read_field(r'\]\((docs/workbench/[\w/]*' + re.escape(filename) + r')\)', home)
        image = community / path
        if not image.resolve().is_relative_to(community) or image.is_symlink():
            raise ValueError(f'Image outside Community: {path}')
        images[key] = image.read_bytes()
        # Catch a partial transfer even if a browser can decode the first scanlines.
        if (not images[key].startswith(b'\x89PNG\r\n\x1a\n')
                or not images[key].endswith(b'\x00\x00\x00\x00IEND\xaeB`\x82')):
            raise ValueError(f'Expected a complete PNG in {path}')
        data[key] = 'assets/' + filename + '?v=' + sha256(images[key]).hexdigest()[:12]
    return data, images


def main():
    # No network, checkout, GitHub configuration or deployment. A separate destination enables local handoff.
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--community', type=Path, default=ROOT.parent / 'community_ubuntu_guide')
    parser.add_argument('--output', type=Path, default=ROOT / '_site')
    args = parser.parse_args()
    dest, community = args.output.resolve(), args.community.resolve()
    if dest.is_relative_to(community):
        raise ValueError('Do not write generated files into Community.')
    data, images = get_content(community)
    template = Template((SOURCE / 'page.html').read_text(encoding='utf-8'))
    result = Template((SOURCE / 'result.html').read_text(encoding='utf-8'))
    translations = json.loads((SOURCE / 'copy.json').read_text(encoding='utf-8'))
    # Reject incomplete translation pairs before touching any output files.
    for key, pair in translations.items():
        if (not isinstance(pair, list) or len(pair) != len(LANGUAGES)
                or not all(isinstance(text, str) and text.strip() for text in pair)):
            raise ValueError(f'Missing or invalid translation for {key}')
    # A single bilingual copy table and layout generate both documents. Escape all imported content.
    pages = {}
    for i, (lang, filename) in enumerate(LANGUAGES.items()):
        labels = {key: Template(pair[i]).substitute(data) for key, pair in translations.items()}
        context = {key: escape(value) for key, value in (data | labels).items()}
        runs = [
            result.substitute(context, run_id=run_id, button=button,
                              visibility='hidden' if num == 2 else '',
                              amount=context[f'cost_{num}'], pnl=context[f'net_{num}'])
            for num, (run_id, button) in enumerate([('run_one', 'first'), ('run_two', 'second')], 1)
        ]
        pages[filename] = template.substitute(context, lang=lang, runs=''.join(runs),
            en_current='aria-current="page"' if i == 0 else '',
            zh_current='aria-current="page"' if i == 1 else '')
    # Materialize just the referenced static resources so both file:// and a Pages subdirectory work.
    (dest / 'assets').mkdir(parents=True, exist_ok=True)
    # Preview assets stay separate from the last branch-published version in the repository root.
    for path in ['app.js', 'style.css']:
        copyfile(SOURCE / path, dest / path)
    if dest != ROOT:
        for path in ['assets/quantatier.svg', 'assets/favicon.svg']:
            copyfile(ROOT / path, dest / path)
    for key, blob in images.items():
        (dest / data[key].split('?')[0]).write_bytes(blob)
    for name, html in pages.items():
        (dest / name).write_text(html, encoding='utf-8')
    print(f'Workbench {data["version"]} · {data["sessions"]} sessions · {data["net_1"]} / {data["net_2"]}')
    print(dest / 'index.html', dest / 'index_ZH.html', sep='\n')


if __name__ == '__main__':
    main()
