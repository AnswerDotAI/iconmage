"Command-line entry point for `iconmage` (`create`, `render`, `compile`, `install`, `verify`, `generate`)."
# - order: 3
# - title: Command-line interface

__all__ = ['main']

import argparse, asyncio, json
from pathlib import Path

from .agent import generate_icon
from .core import RENDITIONS, compile_icon, create_icon, install_icon, render_icon, verify_app


def _parser():
    parser = argparse.ArgumentParser(prog='iconmage', description='Create and compile Apple Icon Composer bundles')
    commands = parser.add_subparsers(dest='command', required=True)

    create = commands.add_parser('create', help='Create a .icon document from SVG artwork')
    create.add_argument('svg', type=Path)
    create.add_argument('icon')
    create.add_argument('--background', default='#fff2d5')
    create.add_argument('--overwrite', action='store_true')

    render = commands.add_parser('render', help='Render Icon Composer appearances')
    render.add_argument('icon')
    render.add_argument('output')
    render.add_argument('--rendition', action='append', choices=RENDITIONS)
    render.add_argument('--width', type=int, default=1024)
    render.add_argument('--height', type=int, default=1024)
    render.add_argument('--scale', type=int, default=1)

    compile_ = commands.add_parser('compile', help='Compile .icon into Assets.car and ICNS resources')
    compile_.add_argument('icon')
    compile_.add_argument('resources')
    compile_.add_argument('--target', default='14.0')

    install = commands.add_parser('install', help='Compile an icon into an app and optionally re-sign it')
    install.add_argument('icon')
    install.add_argument('app')
    install.add_argument('--target', default='14.0')
    install.add_argument('--identity')
    install.add_argument('--hardened', action='store_true')

    verify = commands.add_parser('verify', help='Verify icon resources, metadata, catalog, and signature')
    verify.add_argument('app')

    generate = commands.add_parser('generate', help='Generate and visually refine an icon with fastllm')
    generate.add_argument('prompt')
    generate.add_argument('icon')
    generate.add_argument('--background', default='#fff2d5')
    generate.add_argument('--model', default='codex/gpt-5.6-terra')
    generate.add_argument('--candidates', type=int, default=4)
    generate.add_argument('--rounds', type=int, default=2)
    generate.add_argument('--overwrite', action='store_true')
    return parser


def main(
    argv: list[str] | None = None, # CLI argument list (defaults to `sys.argv[1:]`)
) -> None:
    "Run the `iconmage` command-line interface (`create`, `render`, `compile`, `install`, `verify`, `generate`)."
    args = _parser().parse_args(argv)
    if args.command == 'create': print(create_icon(args.svg, args.icon, args.background, args.overwrite))
    elif args.command == 'render':
        renditions = args.rendition or RENDITIONS
        for name,path in render_icon(args.icon, args.output, renditions, args.width, args.height, args.scale).items(): print(f'{name}: {path}')
    elif args.command == 'compile': print(json.dumps(compile_icon(args.icon, args.resources, args.target), indent=2))
    elif args.command == 'install': print(install_icon(args.icon, args.app, args.target, args.identity, args.hardened))
    elif args.command == 'verify':
        report = verify_app(args.app)
        for key,value in report.items(): print(f'{key}: {value}')
    elif args.command == 'generate':
        result = asyncio.run(generate_icon(args.prompt, args.icon, args.background, args.model,
            args.candidates, args.rounds, args.overwrite))
        print(f'icon: {result.icon}')
        print(f'artwork: {result.candidate.name}')
        print(f'manifest: {result.manifest}')
        print(f'renders: {result.render_dir}')


if __name__ == '__main__': main()
