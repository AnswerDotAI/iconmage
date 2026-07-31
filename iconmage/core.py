"Create, render, compile, install, and verify Apple Icon Composer bundles."

import json, plistlib, re, shutil, subprocess, tempfile
import xml.etree.ElementTree as ET
from functools import cache
from importlib.resources import files
from pathlib import Path

__all__ = ['RENDITIONS', 'ictool_path', 'validate_svg', 'create_icon', 'render_icon', 'compile_icon',
    'sign_app', 'install_icon', 'verify_app']

RENDITIONS = dict(Default='default', Dark='dark', TintedLight='tinted-light', TintedDark='tinted-dark',
    ClearLight='clear-light', ClearDark='clear-dark')


def _run(*args):
    args = [str(o) for o in args]
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f'{args[0]} failed ({result.returncode}): {detail}')
    return result


@cache
def ictool_path():
    "Return Icon Composer's bundled `ictool` executable."
    developer = Path(_run('xcode-select', '-p').stdout.strip())
    path = developer.parent/'Applications/Icon Composer.app/Contents/Executables/ictool'
    if not path.exists(): raise FileNotFoundError(f'Icon Composer ictool not found at {path}')
    return path


def validate_svg(
    svg, # Path to an SVG file, or SVG source text
):
    "Read and validate a 1024-square SVG, returning its text."
    is_path = isinstance(svg, Path) or isinstance(svg, str) and not svg.lstrip().startswith('<')
    text = Path(svg).read_text() if is_path else svg
    root = ET.fromstring(text)
    if root.tag.rsplit('}', 1)[-1] != 'svg': raise ValueError('Artwork root must be <svg>')
    box = re.split(r'[\s,]+', (root.attrib.get('viewBox') or '').strip())
    try: nums = [float(o) for o in box]
    except ValueError: nums = None
    if nums != [0, 0, 1024, 1024]: raise ValueError('Artwork viewBox must be "0 0 1024 1024"')
    return text


def _srgb(color):
    color = color.removeprefix('#')
    if len(color) == 3: color = ''.join(o*2 for o in color)
    if len(color) != 6: raise ValueError('Background must be #RGB or #RRGGBB')
    try: rgb = [int(color[i:i+2], 16)/255 for i in range(0, 6, 2)]
    except ValueError: raise ValueError('Background must be hexadecimal') from None
    return 'extended-srgb:' + ','.join(f'{o:.5f}' for o in [*rgb, 1])


def create_icon(
    svg, # Path to an SVG file, or SVG source text
    dest, # Path of the `.icon` document to create
    background='#fff2d5', # Icon Composer background, as `#RGB` or `#RRGGBB`
    overwrite=False, # Replace `dest` if it already exists?
):
    "Create an Icon Composer document from a flat 1024-square SVG."
    dest = Path(dest)
    if dest.exists():
        if not overwrite: raise FileExistsError(dest)
        shutil.rmtree(dest)
    template = Path(str(files('iconmage')/'templates/silhouette.icon'))
    shutil.copytree(template, dest)
    (dest/'Assets/artwork.svg').write_text(validate_svg(svg))
    config_path = dest/'icon.json'
    config = json.loads(config_path.read_text())
    config['fill']['automatic-gradient'] = _srgb(background)
    config_path.write_text(json.dumps(config, indent=2) + '\n')
    return dest


def render_icon(
    icon, # Path to a `.icon` document
    dest, # Directory to write the PNGs into
    renditions=RENDITIONS, # Rendition names to render, from `RENDITIONS`
    width=1024, # Width in points
    height=1024, # Height in points
    scale=1, # Pixel multiplier: width 1024 at scale 2 gives a 2048 px PNG
):
    "Render an Icon Composer document in each requested appearance."
    icon,dest = Path(icon),Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    rendered = {}
    for rendition in renditions:
        out = dest/f'{RENDITIONS[rendition]}.png'
        size = ['--width', width, '--height', height, '--scale', scale]
        _run(ictool_path(), icon, '--export-image', '--output-file', out, '--platform', 'macOS',
            '--rendition', rendition, *size)
        rendered[rendition] = out
    return rendered


def compile_icon(
    icon, # Path to a `.icon` document
    resources, # Directory to compile `Assets.car` and the ICNS fallback into
    deployment_target='14.0', # Oldest macOS the compiled resources must support
):
    "Compile an Icon Composer document into app resources and return its generated plist entries."
    if not deployment_target: raise ValueError('deployment_target is required')
    icon,resources = Path(icon),Path(resources)
    resources.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        partial = Path(tmp)/'assetcatalog-generated-info.plist'
        catalog = ['--compile', resources, '--app-icon', icon.stem, '--output-partial-info-plist', partial]
        target = ['--minimum-deployment-target', deployment_target, '--platform', 'macosx', '--target-device', 'mac']
        _run('xcrun', 'actool', icon, *catalog, *target, '--errors', '--warnings', '--notices',
            '--output-format', 'human-readable-text')
        return plistlib.loads(partial.read_bytes())


def sign_app(
    app, # Path to the `.app` bundle
    identity, # Signing identity, e.g. `-` for ad hoc or a Developer ID
    hardened=False, # Enable the hardened runtime?
):
    "Code-sign an app after its icon resources and metadata are final."
    opts = ['--options', 'runtime'] if hardened else []
    _run('codesign', '--force', '--sign', identity, *opts, app)
    return Path(app)


def install_icon(
    icon, # Path to a `.icon` document
    app, # Path to the `.app` bundle to install into
    deployment_target='14.0', # Oldest macOS the compiled resources must support
    identity=None, # Signing identity, e.g. `-` for ad hoc; skip signing if None
    hardened=False, # Enable the hardened runtime?
):
    "Compile an icon into an existing app, merge its plist entries, and optionally re-sign it."
    app = Path(app)
    info_path = app/'Contents/Info.plist'
    info = plistlib.loads(info_path.read_bytes())
    info.update(compile_icon(icon, app/'Contents/Resources', deployment_target))
    info_path.write_bytes(plistlib.dumps(info))
    if identity is not None: sign_app(app, identity, hardened)
    return app


def verify_app(app):
    "Verify an app's icon resources, asset catalog, metadata, and code signature."
    app = Path(app)
    info = plistlib.loads((app/'Contents/Info.plist').read_bytes())
    name,icon_file = info['CFBundleIconName'],info['CFBundleIconFile']
    resources = app/'Contents/Resources'
    icns = resources/(icon_file if icon_file.endswith('.icns') else f'{icon_file}.icns')
    catalog = resources/'Assets.car'
    if not icns.is_file(): raise FileNotFoundError(icns)
    if not catalog.is_file(): raise FileNotFoundError(catalog)
    assets = json.loads(_run('xcrun', 'assetutil', '--info', catalog).stdout)
    icons = [o for o in assets if o.get('AssetType') == 'Icon Image' and o.get('Name') == name]
    if not icons: raise ValueError(f'No Icon Image records named {name!r} in {catalog}')
    _run('codesign', '--verify', '--strict', app)
    requirement = _run('codesign', '-d', '-r-', app)
    return dict(app=app, icon=name, icon_images=len(icons), icns=icns, catalog=catalog,
        requirement=(requirement.stdout + requirement.stderr).strip())
