# Lumen

## Origin capsules

The supervisor interns a canonical scheme, ASCII host and explicit port under
a random private epoch. Each navigation takes a fresh surface and arena number,
even at the same address. Opening 200 same-site pages still produces 200
different pairs. A full table refuses the next open. Closing a surface
invalidates its pending requests. The Vesper capsule transfers the origin
record under unique ownership and checks both epoch and surface on restore.
At this boundary the arena is an identifier, with storage owned by the
embedding host.

The host supervisor owns the origin table, HMAC key and approval callback.
Only a renderer's individual request data crosses into that supervisor.
The MAC covers the entire canonical destination, the session, the operation,
the request number, the body digest, any authorization value and the taint
flags. Pending requests are consumed under a lock before I/O. The Vesper
decision consumes separate linear grants for the origin and the action.
Actions can come from an exact declarative rule or a one-use trusted receipt
bound to the surface and authenticated request. Page requests start tainted.
Cross-origin page reads require an action even without a query. Frame loads
are opaque and HTTPS downgrades fail. A network grant never implies
permission to send a bearer token.

The host uses a conservative URL subset. Use an ASCII DNS name or literal
IP address. Omit user information and fragments. Non-default ports are
part of an origin. Only exact IPv4 and IPv6 loopback literals qualify for
the separate local grant. Neither wildcards nor a bare host grant access.
The Vesper ceiling applies to the compiled packages. Python adapters and
their callers run in a trusted host process.

Run the compiler, linearity, replay and host checks with
`sh scripts/test-lumen.sh` from the repository root.
