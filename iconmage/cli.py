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

    def command(name, help): return commands.add_parser(name, help=help, argument_default=argparse.SUPPRESS)

    create = command('create', 'Create a .icon document from SVG artwork')
    create.add_argument('svg', type=Path)

    render = command('render', 'Render Icon Composer appearances')
    render.add_argument('icon')
    render.add_argument('dest', metavar='output')
    render.add_argument('--rendition', dest='renditions', action='append', choices=RENDITIONS)
    for opt in ('--width', '--height', '--scale'): render.add_argument(opt, type=int)

    compile_ = command('compile', 'Compile .icon into Assets.car and ICNS resources')
    install = command('install', 'Compile an icon into an app and optionally re-sign it')
    for cmd in (compile_, install):
        cmd.add_argument('icon')
        cmd.add_argument('--target', dest='deployment_target', metavar='TARGET')
    compile_.add_argument('resources')
    install.add_argument('app')
    install.add_argument('--identity')
    install.add_argument('--hardened', action='store_true')

    verify = command('verify', 'Verify icon resources, metadata, catalog, and signature')
    verify.add_argument('app')

    generate = command('generate', 'Generate and visually refine an icon with fastllm')
    generate.add_argument('prompt')
    for cmd in (create, generate):
        cmd.add_argument('dest', metavar='icon')
        cmd.add_argument('--background')
        cmd.add_argument('--overwrite', action='store_true')
    generate.add_argument('--model')
    generate.add_argument('--candidates', type=int)
    generate.add_argument('--rounds', type=int)
    return parser


def main(
    argv: list[str] | None = None, # CLI argument list (defaults to `sys.argv[1:]`)
) -> None:
    "Run the `iconmage` command-line interface (`create`, `render`, `compile`, `install`, `verify`, `generate`)."
    args = vars(_parser().parse_args(argv))
    command = args.pop('command')
    if command == 'create': print(create_icon(**args))
    elif command == 'install': print(install_icon(**args))
    elif command == 'compile': print(json.dumps(compile_icon(**args), indent=2))
    elif command == 'generate':
        result = asyncio.run(generate_icon(**args))
        print(f'icon: {result.icon}')
        print(f'artwork: {result.candidate.name}')
        print(f'manifest: {result.manifest}')
        print(f'renders: {result.render_dir}')
    else:
        report = render_icon(**args) if command == 'render' else verify_app(**args)
        for key,value in report.items(): print(f'{key}: {value}')


if __name__ == '__main__': main()
