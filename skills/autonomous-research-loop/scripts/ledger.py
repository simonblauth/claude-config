# /// script
# requires-python = ">=3.11"
# ///
"""Keep what paid runs cost under a limit that several sessions share.

    ledger.py init PATH --limit N --unit UNIT    create a ledger; refuses one that exists
    ledger.py reserve PATH AMOUNT --label TEXT   hold AMOUNT for a run and print the entry's id;
                                                 exit 1, recording nothing, when it does not fit
    ledger.py settle PATH ID ACTUAL              replace the entry's hold with what the run cost
    ledger.py status PATH                        limit, spent, reserved, left and the open entries, as JSON

Exit 2 is a refusal for any other reason. The limit changes only by editing the file.
"""
import argparse
import contextlib
import datetime
import fcntl
import json
import math
import os
from pathlib import Path
import sys


def amount(text, least):
    value = float(text)
    if not math.isfinite(value) or value < least:
        raise argparse.ArgumentTypeError(f'not an amount: {text}')
    return value


def positive(text):
    value = amount(text, 0)
    if value == 0:
        raise argparse.ArgumentTypeError('an amount to reserve is above 0')
    return value


def spent_or_zero(text):
    return amount(text, 0)


@contextlib.contextmanager
def locked(path):
    # The lock sits beside the ledger: the ledger itself is replaced on every write.
    with open(f'{path}.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def save(path, ledger):
    scratch = path.with_name(path.name + '.new')
    scratch.write_text(json.dumps(ledger, indent=2) + '\n')
    os.replace(scratch, path)


def totals(ledger):
    spent = sum(entry['spent'] for entry in ledger['entries'] if entry['spent'] is not None)
    reserved = sum(entry['reserved'] for entry in ledger['entries'] if entry['spent'] is None)
    return spent, reserved, ledger['limit'] - spent - reserved


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init')
    init.add_argument('path', type=Path)
    init.add_argument('--limit', type=positive, required=True)
    init.add_argument('--unit', required=True)
    reserve = commands.add_parser('reserve')
    reserve.add_argument('path', type=Path)
    reserve.add_argument('amount', type=positive)
    reserve.add_argument('--label', required=True)
    settle = commands.add_parser('settle')
    settle.add_argument('path', type=Path)
    settle.add_argument('id')
    settle.add_argument('actual', type=spent_or_zero)
    status = commands.add_parser('status')
    status.add_argument('path', type=Path)
    args = parser.parse_args()
    path = args.path

    if args.command != 'init' and not path.exists():
        sys.stderr.write(f'no ledger at {path}: its owner creates it with init\n')
        return 2
    with locked(path):
        if args.command == 'init':
            if path.exists():
                sys.stderr.write(f'{path} exists: a ledger is not replaced\n')
                return 2
            save(path, {'limit': args.limit, 'unit': args.unit, 'entries': []})
            return 0
        ledger = json.loads(path.read_text())
        spent, reserved, left = totals(ledger)
        if args.command == 'status':
            print(json.dumps({
                'limit': ledger['limit'], 'unit': ledger['unit'], 'spent': spent, 'reserved': reserved, 'left': left,
                'open': [{'id': entry['id'], 'label': entry['label'], 'reserved': entry['reserved']}
                         for entry in ledger['entries'] if entry['spent'] is None]}))
            return 0
        if args.command == 'reserve':
            if args.amount > left:
                sys.stderr.write(f"over budget: {args.amount:g} asked, {left:g} {ledger['unit']} left "
                                 f"of {ledger['limit']:g}\n")
                return 1
            entry = {'id': f"r{len(ledger['entries']) + 1}", 'label': args.label, 'reserved': args.amount,
                     'spent': None, 'at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}
            ledger['entries'].append(entry)
            save(path, ledger)
            print(entry['id'])
            return 0
        entry = next((entry for entry in ledger['entries'] if entry['id'] == args.id), None)
        if entry is None or entry['spent'] is not None:
            sys.stderr.write(f'{args.id}: ' + ('no such entry\n' if entry is None else 'already settled\n'))
            return 2
        entry['spent'] = args.actual
        save(path, ledger)
        return 0


if __name__ == '__main__':
    sys.exit(main())
