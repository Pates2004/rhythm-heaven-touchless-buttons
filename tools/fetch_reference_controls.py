from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


API = 'https://rhythmheaven.fandom.com/api.php'
CONTROL_KEYS = {
    'T': 'tap', 'Th': 'hold', 'Tr': 'release', 'F': 'flick',
    'S': 'slide', 'L': 'L', 'R': 'R',
    'At': 'tap', 'Aht': 'hold', 'Art': 'release',
    'Bt': 'tap', 'Bht': 'hold', 'Brt': 'release',
    'Dt': 'tap', 'Dht': 'hold', 'Drt': 'release',
    'AorDt': 'tap', 'AorDht': 'hold', 'AorDrt': 'release',
    'AorBt': 'tap', 'AorBht': 'hold', 'AorBrt': 'release',
}
REMIX_PAGE_ALIASES = {'Fillbots': 'Fillbots 2',
                      'Karate Man': 'Karate Man Kicks!'}


def source_page(title: str) -> tuple[str, str]:
    url = API + '?' + urlencode({
        'action': 'parse', 'page': title, 'prop': 'wikitext', 'format': 'json',
    })
    request = Request(url, headers={'User-Agent': 'RhythmButtonsActionAudit/1.0'})
    with urlopen(request, timeout=15) as response:
        payload = json.load(response)
    if 'error' in payload:
        raise ValueError('{}: {}'.format(title, payload['error']))
    page = payload['parse']
    return page['title'], page['wikitext']['*']


def game_pages(index: str) -> list[dict]:
    section = index.split('==[[Rhythm Games]]==', 1)[1].split(
        '==Official Websites==', 1
    )[0]
    rows = []
    for group in re.findall(r'<gallery[^>]*>(.*?)</gallery>', section, re.S):
        row = []
        for line in group.splitlines():
            match = re.search(r'^Prologue DS [^|]+\|\[\[([^]|]+)(?:\|([^]]+))?\]\]',
                              line.strip())
            if match:
                row.append({'page': match[1], 'name': match[2] or match[1]})
        if row:
            rows.append(row)
    if len(rows) != 11 or [len(row) for row in rows] != [5] * 6 + [1] + [5] * 4:
        raise ValueError('The game index changed; verify the 51-game list')
    return [dict(stage=stage, position=position, **game)
            for stage, row in enumerate(rows, 1)
            for position, game in enumerate(row, 1)]


def control_types(text: str) -> list[str]:
    match = re.search(r'==Controls==\s*(.*?)(?=\n==|\Z)', text, re.S)
    if not match:
        return []
    return sorted({CONTROL_KEYS.get(key, 'native button')
                   for key in re.findall(r'\|([A-Za-z+]+)=', match[1])})


def remix_components(text: str) -> list[str]:
    match = re.search(r'==\s*List of Games\s*==\s*(.*?)(?=\n==|\Z)', text, re.S)
    if not match:
        return []
    return list(dict.fromkeys(re.findall(
        r'^Screenshot[^\n|]*\|\[\[([^]|]+)', match[1], re.M,
    )))


def main() -> None:
    parser = argparse.ArgumentParser(
        description='List externally documented action types; not proof of ROM support.'
    )
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    _, index = source_page('Rhythm Heaven')
    entries = game_pages(index)
    remix_pages = {}
    for entry in entries:
        title, body = source_page(entry['page'])
        entry['wiki_title'] = title
        entry['wiki_url'] = 'https://rhythmheaven.fandom.com/wiki/' + (
            entry['page'].replace(' ', '_')
        )
        entry['documented_actions'] = control_types(body)
        entry['status'] = 'reference only; scored actions not verified'
        if entry['name'].startswith('Remix '):
            remix_pages[entry['page']] = remix_components(body)
        print('stage={} position={} {}: {}'.format(
            entry['stage'], entry['position'], entry['name'],
            entry['documented_actions'],
        ), flush=True)
    by_page = {entry['page']: entry for entry in entries}
    for entry in entries:
        if entry['page'] not in remix_pages:
            continue
        pages = [REMIX_PAGE_ALIASES.get(page, page)
                 for page in remix_pages[entry['page']]]
        unknown = set(pages) - set(by_page)
        if not pages or unknown:
            raise ValueError('Unmapped remix components in {}: {}'.format(
                entry['page'], unknown,
            ))
        entry['component_games'] = [by_page[page]['name'] for page in pages]
        entry['documented_actions'] = sorted({
            action for page in pages
            for action in by_page[page]['documented_actions']
        })
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(entries, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
