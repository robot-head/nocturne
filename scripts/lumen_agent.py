"""Read a top-level page without granting the document any shell authority."""
from contextlib import contextmanager
from struct import pack, unpack

from lumen_dom import MAX_NODES, render
from lumen_flow import printable
from lumen_frames import Loader
from lumen_origin import Denied
from semisolate import Layer
from wallet import RO, Wallet, Right


@contextmanager
def dry_run(wallet):
    """Even a writable parent only delegates a read-only directory snapshot."""
    if wallet.rights & RO != RO:
        yield Wallet()
        return
    with Layer(wallet._cwd.image) as layer:
        yield layer.delegate(wallet.project(RO, RO, RO))


def anchors(page):
    # One anchor may wrap across many lines and contain more than one span.
    result = {}
    for piece in page.fragments:
        if piece.anchor and piece.value:
            result.setdefault(piece.anchor, []).append(piece.value)
    return result


def follow(loader, site, ordinal, width):
    links = anchors(site.page)
    if type(ordinal) is not int or not 1 <= ordinal <= MAX_NODES or not links:
        raise Denied()
    rows = pack(f"<{len(links)}Q", *links)
    answer = render(3, len(links), site.session.surface, ordinal, rows, 8)
    slot, = unpack("<Q", answer)
    if ordinal > len(links) or slot != tuple(links)[ordinal-1]:
        raise Denied()
    head = site.page.head
    if head is not site.page.doc.head:
        raise Denied()
    href = head.get(head.ref(slot)).attr("href")
    # Resolve against the still-live document. Never reinterpret this text
    # as an address-bar input, even for a chain of same-origin links.
    route = loader.follow(site, href)
    if route.needs_intent:
        loader.discard(route)
        raise Denied()
    if href.startswith("#"):
        site.address = route.address
        site.scroll = site.page.anchor_y(href[1:])
        return site
    return loader.load(route, width)


def clean(text):
    return printable(text).replace("\r", "\n")


def browse(wallet, broker, address, steps=(), width=980, *, media=None, servo=None):
    if (broker.policy.origins and not wallet.rights & Right.NETWORK
            or len(steps) > 32 or not 160 <= width <= 4096):
        raise Denied()
    with dry_run(wallet) as isolated:
        loader = Loader(isolated, broker, media=media, servo=servo)
        site = loader.load(loader.direct(address), width)
        try:
            for ordinal in steps:
                previous = site
                site = follow(loader, previous, ordinal, width)
                if site is not previous:
                    previous.close()
            links = anchors(site.page)
            return dict(origin=site.origin, title=clean(site.page.title), untrusted=True,
                        text=clean(site.page.text()),
                        links=[dict(number=i, text=clean("".join(label))[:256])
                               for i, label in enumerate(links.values(), 1)])
        finally:
            site.close()


def guest(wallet, address, *, export=None, args=(), arch=None, fuel=None):
    """Only the address bar may explicitly select a local closed guest."""
    from wasm_native import HOST, Limits, run

    if not address.startswith("oxbow:") or wallet.rights & Right.NETWORK:
        raise Denied()
    with dry_run(wallet) as isolated:
        data = isolated.read(address[6:])
    result = run(data, export if export is not None else "main", args, arch or HOST,
                 Limits() if fuel is None else Limits(fuel=fuel))
    proof = result.receipt.evidence.closure
    return dict(status=result.status, value=result.value, fuel_remaining=result.remaining,
                arch=result.arch, module=result.module, image=result.image, untrusted=True,
                proof=dict(binding=result.receipt.binding, kernel=proof.kernel,
                           checked=proof.checked, controls=proof.controls,
                           roots=proof.roots, inventory=proof.inventory))
