# /// script
# requires-python = ">=3.11"
# ///
"""Keep what paid runs cost under a limit that several sessions share.

    ledger.py init PATH --limit N --unit UNIT    create a ledger; refuses one that exists
    ledger.py reserve PATH AMOUNT --label TEXT   hold AMOUNT for a run and print the entry's id;
                                                 exit 1, recording nothing, when it does not fit
    ledger.py settle PATH ID ACTUAL              replace the entry's hold with what the run cost
    ledger.py status PATH                        limit, spent, reserved, left and the open entries, as JSON

Exit 2 is a refusal for any other reason, a ledger that cannot be read or locked included. The limit
changes only by editing the file.
"""
import argparse
import contextlib
import datetime
import decimal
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


class Unusable(Exception):
    """The ledger cannot be read, locked or written: no statement about the budget."""


def exact(value):
    # Amounts are decimal money: in binary floats 10 - 9.9 leaves less than 0.1, so an amount that fits is refused.
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise Unusable(f'not an amount: {value!r}')
    return decimal.Decimal(repr(value))


def read(path):
    try:
        ledger = json.loads(path.read_text())
        if not isinstance(ledger, dict) or not isinstance(ledger['entries'], list):
            raise Unusable('a ledger is an object with a list of entries')
        for entry in ledger['entries']:
            if not isinstance(entry['id'], str) or not isinstance(entry['label'], str):
                raise Unusable('an entry needs a text id and label')
            exact(entry['reserved'])
            if entry['spent'] is not None:
                exact(entry['spent'])
        exact(ledger['limit'])
        if not isinstance(ledger['unit'], str):
            raise Unusable('the unit is text')
    except Unusable:
        raise
    except Exception as error:
        raise Unusable(f'{type(error).__name__}: {error}') from error
    return ledger


def totals(ledger):
    zero = decimal.Decimal(0)
    spent = sum((exact(entry['spent']) for entry in ledger['entries'] if entry['spent'] is not None), zero)
    reserved = sum((exact(entry['reserved']) for entry in ledger['entries'] if entry['spent'] is None), zero)
    return spent, reserved, exact(ledger['limit']) - spent - reserved


def main():
    try:
        return run()
    except Exception as error:
        # Exit 1 means "does not fit" and nothing else: no failure of the script may leave with it.
        sys.stderr.write(f'the ledger cannot be used: {type(error).__name__}: {error}\n')
        return 2


def run():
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
        ledger = read(path)
        spent, reserved, left = totals(ledger)
        if args.command == 'status':
            print(json.dumps({
                'limit': ledger['limit'], 'unit': ledger['unit'], 'spent': float(spent),
                'reserved': float(reserved), 'left': float(left),
                'open': [{'id': entry['id'], 'label': entry['label'], 'reserved': entry['reserved']}
                         for entry in ledger['entries'] if entry['spent'] is None]}))
            return 0
        if args.command == 'reserve':
            if exact(args.amount) > left:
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
