"""
missing_package.py <packages> <os> <architecture> - each package a platform needs of an npm install
that is not there, one name a line (issues/1442).

npm ci exits 0 without a package the lock file marks optional, whether another platform's build,
rightly absent, or this one's, without which the tool that wants it cannot run. So what is needed is
read as npm reads it: from the root of package-lock.json, each dependency, optional ones included,
found at the nearest node_modules above what asks for it, but for a build for another platform and
whatever only such a build asks for.
"""
import json
import sys
from pathlib import Path

CPU = {'amd64': 'x64'}   # npm's name for an architecture, where docker's differs


def fits(package: dict, system: str, cpu: str) -> bool:
    """Whether a package is for the platform: a node image is Debian's, so its libc is glibc."""
    for key, ours in (('os', system), ('cpu', cpu), ('libc', 'glibc')):
        named = package.get(key) or []
        if f'!{ours}' in named or (ours not in named and any(not name.startswith('!') for name in named)):
            return False
    return True


def found(name: str, asker: str, packages: dict) -> str | None:
    """Where the lock file places the package an asker's dependency names; None where it places none."""
    within = asker
    while True:
        place = f'{within}/node_modules/{name}' if within else f'node_modules/{name}'
        if place in packages:
            return place
        if not within:
            return None
        within = within.rpartition('/node_modules/')[0] if '/node_modules/' in within else ''


def missing(directory: Path, system: str, cpu: str) -> list[str]:
    packages = json.loads((directory / 'package-lock.json').read_text()).get('packages', {})
    needed, waiting = {''}, ['']
    while waiting:
        asker = waiting.pop()
        package = packages.get(asker, {})
        kinds = ('dependencies', 'optionalDependencies', 'peerDependencies', *(('devDependencies',) if not asker else ()))
        for name in {name for kind in kinds for name in package.get(kind, {})}:
            place = found(name, asker, packages)
            if place and place not in needed and fits(packages[place], system, cpu):
                needed.add(place)
                waiting.append(place)
    return sorted(place.rpartition('node_modules/')[2] for place in needed if place and not (directory / place).is_dir())


if __name__ == '__main__':
    at, os_name, architecture = sys.argv[1:]
    print('\n'.join(missing(Path(at), os_name, CPU.get(architecture, architecture))))
