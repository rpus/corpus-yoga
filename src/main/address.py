"""
address.py - a unit of the corpus named by its address in the layout, as a standing prints it
(issues/1272): <provider>/<surface>/<mechanism>/<id>, the path beneath data/input or
stage/data/input. An address cut short names everything beneath it - a mechanism's store, a
surface, a provider - and its last segment beneath a store may be a prefix of the one id it names;
a segment between may be *, as a pipeline's selection writes any name.

Which addresses a verb reaches is what it declares it writes (src/main/cli/<noun>/<verb>.json's w),
so no verb holds a rule of its own about them.
"""
import json
from dataclasses import dataclass
from pathlib import Path

CLI = Path(__file__).resolve().parent / 'cli'
INPUTS = ('stage/data/input/', 'data/input/')   # the input trees an address stands beneath, as rsc/layout.csv names them


class Unreached(ValueError):
    """An address the verb does not reach, with what it does."""


@dataclass(frozen=True)
class Address:
    said: str                     # as typed, without the input tree
    stores: tuple[Path, ...]      # the declared stores it reaches: the one it stands beneath, or each beneath it
    under: tuple[str, ...] = ()   # its segments beneath its one store; () where it names whole stores

    @property
    def provider(self) -> str:
        return self.stores[0].parts[0]

    @property
    def id(self) -> str | None:
        """The id, or the prefix of one, its last segment names; None where it names whole stores."""
        return self.under[-1] if self.under else None

    def names(self, unit: Path) -> bool:
        """Whether it names the unit: one beneath a store it names, each segment the unit's own or *,
        the last a prefix of the unit's."""
        if not self.under:
            return any(unit.is_relative_to(store) for store in self.stores)
        if not unit.is_relative_to(self.stores[0]):
            return False
        parts = unit.relative_to(self.stores[0]).parts
        return (len(parts) >= len(self.under) and all(said in ('*', part) for said, part in zip(self.under[:-1], parts))
                and parts[len(self.under) - 1].startswith(self.under[-1]))


def reached(noun: str, verb: str) -> list[Path]:
    """The stores a verb writes beneath an input tree, as its declaration states them."""
    written = json.loads((CLI / noun / f'{verb}.json').read_text()).get('w', [])
    return [Path(w.removeprefix(tree)) for w in written for tree in INPUTS if w.startswith(tree)]


def read(said: str, stores: list[Path], act: str) -> Address:
    """The address as typed, against the stores the act reaches; one it does not reach is refused,
    naming those it does."""
    bare = next((said.removeprefix(tree) for tree in INPUTS if said.startswith(tree)), said).strip('/')
    path = Path(bare)
    if bare:
        for store in stores:
            if path != store and path.is_relative_to(store):
                return Address(bare, (store,), path.relative_to(store).parts)
        beneath = tuple(store for store in stores if store.is_relative_to(path))
        if beneath:
            return Address(bare, beneath)
    raise Unreached(f'{said!r} is no address {act} reaches - it reaches {", ".join(sorted(store.as_posix() for store in stores))}, each with an id beneath it')


def of(noun: str, verb: str, said: str) -> Address:
    """The address a verb was given, or the refusal that ends the act."""
    try:
        return read(said, reached(noun, verb), f'corpus-yoga {noun} {verb}')
    except Unreached as refused:
        raise SystemExit(f'error: {refused}')
