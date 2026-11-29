"""Agent-assisted SVG ideation, visual critique, revision, and Icon Composer output.

`generate_icon` drafts multiple SVG candidates from a text brief, renders previews for visual critique, revises the strongest candidate across rounds, and returns an `IconResult` pointing to the `.icon` bundle, renders, and manifest.

```python
result = await generate_icon('A bold geometric weather icon', 'AppIcon.icon')
```

Invalid counts (`candidates < 2` or `rounds < 1`) or invalid SVG raise `ValueError`; existing destinations without `overwrite=True` raise `FileExistsError`; missing tool calls in model responses raise `RuntimeError`.
"""
# - order: 2
# - title: Agent icon generation

import json, tempfile
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path

from fastcore.utils import fenced_blocks, to_data_url
from fastllm.acomplete import acomplete
from aidialog.msg_parts import Completion, Msg, Text, InputImage

from .core import create_icon, render_icon, validate_svg

__all__ = ['Candidate', 'IconResult', 'generate_icon']

DESIGN_SYSTEM = '''You design production Apple app icons as flat vector artwork for Icon Composer.
Artwork must be a bold centered silhouette that remains identifiable at 32 px. Use a 1024×1024 viewBox,
simple filled geometry, no embedded raster images, no external resources, no text, and no effects outside
the artwork. Icon Composer supplies the background, glass, shadows, refraction, masks, and appearance variants.
Return complete standalone SVG, not prose or Markdown fences.'''


@dataclass
class Candidate:
    "One generated SVG icon candidate."
    name: str           # Short identifier for the candidate
    svg: str            # Validated 1024-square SVG source text
    rationale: str = '' # Designer notes explaining the visual concept


@dataclass
class IconResult:
    "Output bundle and metadata returned by `generate_icon`."
    brief: str           # Expanded design brief produced by the first round
    candidate: Candidate # Final winning `Candidate`
    feedback: list       # Per-round judge decisions and critique notes
    icon: Path           # Path to the final `.icon` document
    renders: dict        # `{rendition_name: png_path}` renders for the final icon
    render_dir: Path     # Directory containing the final PNG previews
    manifest: Path       # Path to the saved JSON generation manifest


def _tool(name, description, properties, required):
    params = dict(type='object', properties=properties, required=required)
    return dict(type='function', function=dict(name=name, description=description, parameters=params))


def _candidate_schema():
    properties = dict(name=dict(type='string'), svg=dict(type='string'), rationale=dict(type='string'))
    return dict(type='object', properties=properties, required=['name', 'svg', 'rationale'])


async def _call_tool(parts, model, tool, max_tokens=20000):
    msg = Msg(role='user', content=parts)
    stream = await acomplete([msg], model=model, system=DESIGN_SYSTEM, tools=[tool], tool_choice='required',
        max_tokens=max_tokens, stream=True)
    comp = None
    async for chunk in stream:
        if isinstance(chunk, Completion): comp = chunk
    if comp is None: raise ValueError('Model stream ended without a completion')
    calls = [o for o in comp.tool_calls if o.name == tool['function']['name']]
    if not calls: raise ValueError(f'Model did not call {tool["function"]["name"]}')
    return calls[0].arguments


def _clean_candidate(data):
    svg = data['svg'].strip()
    if svg.startswith('```') and (bs := fenced_blocks(svg)): svg = bs[0][1].strip()
    validate_svg(svg)
    return Candidate(data['name'], svg, data.get('rationale', ''))


async def _generate(prompt, model, count, background):
    candidate = dict(type='array', minItems=count, maxItems=count, items=_candidate_schema())
    properties = dict(brief=dict(type='string'), candidates=candidate)
    tool = _tool('submit_icon_candidates', 'Submit the structured brief and distinct SVG candidates', properties,
        ['brief', 'candidates'])
    text = (f'Create {count} genuinely distinct icon concepts for this request:\n\n{prompt}\n\n'
        f'The Icon Composer background will be {background}. Give each candidate a meaningful short name. Each SVG must '
        'use viewBox="0 0 1024 1024", occupy the central composition confidently, and remain simple enough for 32 px.')
    data = await _call_tool([Text(text)], model, tool)
    candidates = []
    for o in data['candidates']:
        try: candidates.append(_clean_candidate(o))
        except (ValueError, ET.ParseError): pass
    if len(candidates) < 2: raise ValueError(f'Only {len(candidates)} of {count} candidates were valid SVG')
    return data['brief'],candidates


def _preview_parts(prompt, brief, candidates, root, background):
    intro = ('Choose the strongest production icon for the original request below. Judge concept fit, silhouette, balance, '
        'contrast across appearances, and recognition in the 32 px render. These renders show the full square canvas: macOS '
        'crops the shipped icon to an inset rounded rectangle, so treat corner content as lost and judge the centred mark. '
        f'Return specific revision guidance even for the winner.\n\nRequest: {prompt}\nBrief: {brief}')
    parts = [Text(intro)]
    for i,candidate in enumerate(candidates):
        base = root/f'candidate-{i}'
        icon = create_icon(candidate.svg, base/'AppIcon.icon', background)
        large = render_icon(icon, base/'large', ('Default', 'Dark', 'TintedLight'), width=256, height=256)
        small = render_icon(icon, base/'small', ('Default',), width=32, height=32)
        parts.append(Text(f'Candidate {i}: {candidate.name}. {candidate.rationale}'))
        for label,path in [*large.items(), ('Default at 32 px', small['Default'])]:
            parts.extend([Text(label), InputImage(to_data_url(path))])
    return parts


async def _judge(prompt, brief, candidates, root, background, model):
    selected = dict(type='integer', minimum=0, maximum=len(candidates)-1)
    properties = dict(selected=selected, critique=dict(type='string'), revision=dict(type='string'))
    tool = _tool('select_icon', 'Select the best candidate and explain how it should improve', properties,
        ['selected', 'critique', 'revision'])
    return await _call_tool(_preview_parts(prompt, brief, candidates, root, background), model, tool, max_tokens=4000)


async def _revise(prompt, candidate, decision, previews, model):
    tool = _tool('submit_revised_icon', 'Submit one revised SVG candidate', dict(candidate=_candidate_schema()), ['candidate'])
    text = ('Revise this selected candidate while preserving its strongest idea.'
        f'\n\nOriginal request: {prompt}\nCandidate: {candidate.name}'
        f'\nCurrent SVG:\n{candidate.svg}\nCritique: {decision["critique"]}'
        f'\nRequested revision: {decision["revision"]}')
    parts = [Text(text)]
    for label,path in previews: parts.extend([Text(label), InputImage(to_data_url(path))])
    data = await _call_tool(parts, model, tool)
    return _clean_candidate(data['candidate'])


async def generate_icon(
    prompt: str,                  # Natural-language brief for the icon
    dest: str | Path,             # Path of the `.icon` document to create
    background: str = '#fff2d5',  # Icon Composer background as `#RGB` or `#RRGGBB`
    model: str = 'codex/gpt-5.6-terra', # `fastllm` model string
    candidates: int = 4,          # SVG candidates to generate in the first round (at least 2)
    rounds: int = 2,              # Judge rounds (at least 1); each round before the last revises the winner
    overwrite: bool = False,      # Replace `dest` if it already exists?
) -> IconResult:                  # Final brief, winning `Candidate`, feedback, `.icon` path, renders, and manifest
    "Generate, visually critique, revise, and package an Apple icon from a natural-language brief."
    if candidates < 2: raise ValueError('candidates must be at least 2')
    if rounds < 1: raise ValueError('rounds must be at least 1')
    dest = Path(dest)
    if dest.exists() and not overwrite: raise FileExistsError(dest)
    brief,options = await _generate(prompt, model, candidates, background)
    feedback = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for round_idx in range(rounds):
            round_root = root/f'round-{round_idx}'
            decision = await _judge(prompt, brief, options, round_root, background, model)
            chosen = options[decision['selected']]
            feedback.append(dict(decision, candidate=chosen.name))
            if round_idx < rounds-1:
                base = round_root/f'candidate-{decision["selected"]}'
                previews = [('Default', base/'large/default.png'), ('Dark', base/'large/dark.png'),
                    ('Tinted Light', base/'large/tinted-light.png'), ('Default at 32 px', base/'small/default.png')]
                revised = await _revise(prompt, chosen, decision, previews, model)
                options = [chosen,revised]
        icon = create_icon(chosen.svg, dest, background, overwrite)
    render_dir = dest.parent/f'{dest.stem}-renders'
    renders = render_icon(icon, render_dir)
    manifest = dest.parent/f'{dest.stem}-generation.json'
    record = dict(prompt=prompt, brief=brief, model=model, background=background, candidate=asdict(chosen), feedback=feedback)
    manifest.write_text(json.dumps(record, indent=2) + '\n')
    return IconResult(brief, chosen, feedback, icon, renders, render_dir, manifest)
