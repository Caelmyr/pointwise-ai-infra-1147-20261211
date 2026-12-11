"""Local command line for actual darkroom operations."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

from ..film import LabError, compare_set, read_file, receiver
from ..vault import Vault
from .actions import COMMANDS, COUNTS, DOCUMENTS, TEXT
from .rehearse import run_demo
from .web import serve
from .workbench import Workbench


def arguments():
    parser = argparse.ArgumentParser(prog='lanterndesk')
    parser.add_argument('--db', type=Path, default=Path('lantern.sqlite'))
    subs = parser.add_subparsers(dest='operation', required=True)
    for action in sorted(COMMANDS):
        cmd = subs.add_parser(action)
        cmd.add_argument('film')
        if action in DOCUMENTS:
            cmd.add_argument('value', type=Path)
        if action in COUNTS:
            cmd.add_argument('value', type=int)
        if action in TEXT:
            cmd.add_argument('value')
        if action == 'plan':
            cmd.add_argument('--format', choices=('preview', 'full'))
    subs.add_parser('read-image').add_argument('value', type=Path)
    subs.add_parser('compare-images').add_argument('value', type=Path)
    subs.add_parser('demo').add_argument('film', nargs='?', default='rehearsal')
    listen = subs.add_parser('serve')
    listen.add_argument('--host', default='127.0.0.1')
    listen.add_argument('--port', type=int, default=23370)
    return parser


def command(bench, args):
    if args.operation == 'demo':
        return run_demo(bench, args.film)
    if args.operation == 'read-image':
        return receiver(read_file(args.value))
    if args.operation == 'compare-images':
        return compare_set(read_file(args.value))
    data = getattr(args, 'value', None)
    if args.operation in DOCUMENTS:
        data = read_file(data)
    if args.operation == 'plan':
        data = args.format
    return bench.run(args.film, args.operation, data)


def main(argv=None):
    args = arguments().parse_args(argv)
    bench = Workbench(Vault(args.db))
    try:
        if args.operation == 'serve':
            with serve(bench, args.host, args.port) as server:
                server.serve_forever()
        else:
            print(json.dumps(command(bench, args), sort_keys=True))
    except KeyboardInterrupt:
        return 130
    except (LabError, OSError, sqlite3.Error, UnicodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0
